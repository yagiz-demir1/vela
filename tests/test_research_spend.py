"""G-813: Gemini harcama defteri. Haber taraması ve Wikipedia kaydı her çalışmanın belirteçlerini ve tahmini maliyetini
deftere yazar; ayın toplamı harcama sınırıyla karşılaştırılır ve sınırın %80'inde uyarı çıkar. Fiyat tablosu sahte."""

import pytest

from vela.research import cost, spend

STAMP = "2026-12-19T08:00:00Z"


@pytest.fixture(autouse=True)
def prices(monkeypatch):
    """Girdi 1 $, çıktı (cevap + düşünme) 4 $ / 1M belirteç."""
    monkeypatch.setattr(cost, "PRICES", {"m-fiyatli": [(None, 1.0, 4.0)]})


def _tokens(model="m-fiyatli", requests=10, sent=1_000_000, answer=150_000, thoughts=100_000, paid=False):
    return {model: {"model": model, "paid": paid, "requests": requests, "input": sent, "output": answer,
                    "thoughts": thoughts}}


def test_rows_price_the_run_as_billed_whatever_the_key_is_called():
    # tarama anahtarı `GEMINI_API_KEY` adıyla okunur (istemci onu "ücretsiz" sayar) ama projesi faturalıdır (18.12)
    assert spend.rows([_tokens()], "haber", STAMP) == [{
        "time": STAMP, "job": "haber", "model": "m-fiyatli", "tier": "standart", "requests": 10, "input": 1_000_000,
        "output": 150_000, "thoughts": 100_000, "usd": 2.0}]  # 1M × 1 $ + 250 bin × 4 $


def test_rows_add_up_the_workers_of_one_run_and_skip_a_run_without_answers():
    # Wikipedia kaydında her işçinin kendi istemcisi vardır: aynı modelin belirteçleri tek satırda toplanır
    rows = spend.rows([_tokens(requests=3, sent=300_000, answer=0, thoughts=0), _tokens(requests=2, sent=200_000, answer=0,
                                                                                         thoughts=0), {}], "wikipedia", STAMP)
    assert [(row["requests"], row["input"], row["usd"]) for row in rows] == [(5, 500_000, 0.5)]
    assert spend.rows([{}], "haber", STAMP) == [] and spend.rows([], "haber", STAMP) == []


def test_month_adds_up_this_months_rows_of_every_ledger(tmp_path):
    news, wiki = tmp_path / spend.NEWS_FILE, tmp_path / spend.WIKI_FILE
    spend.record(news, spend.rows([_tokens()], "haber", "2026-11-30T23:00:00Z"))  # geçen ay: sayılmaz
    spend.record(news, spend.rows([_tokens()], "haber", "2026-12-01T03:00:00Z"))
    spend.record(news, spend.rows([_tokens(requests=4)], "haber", STAMP))
    spend.record(wiki, spend.rows([_tokens(requests=100, sent=2_000_000, answer=0, thoughts=0)], "wikipedia", STAMP))
    assert news.read_text(encoding="utf-8").splitlines()[0] == ",".join(spend.COLUMNS)
    assert len(news.read_text(encoding="utf-8").splitlines()) == 4  # başlık + üç çalışma: eklenir, üzerine yazılmaz
    total = spend.month([news, wiki, tmp_path / "yok.csv"], STAMP)  # olmayan defter atlanır
    assert total == {"month": "2026-12", "requests": 114, "input": 4_000_000, "output": 300_000, "thoughts": 200_000,
                     "usd": 6.0, "unknown": 0}
    assert spend.month([tmp_path / "yok.csv"], STAMP)["usd"] == 0.0


def test_warning_starts_at_80_percent_of_the_cap(tmp_path):
    ledger = tmp_path / spend.NEWS_FILE
    spend.record(ledger, spend.rows([_tokens()], "haber", STAMP))  # 2 $
    assert "warning" not in spend.month([ledger], STAMP, cap=10)
    calm = spend.month([ledger], STAMP, cap=2.51)  # %79,7
    assert calm["cap"] == 2.51 and calm["share"] == 0.8 and "warning" not in calm  # pay yuvarlanır, eşik yuvarlanmaz
    at = spend.month([ledger], STAMP, cap=2.5)  # tam %80
    assert at["share"] == 0.8 and "2.00 $" in at["warning"] and "2.50 $" in at["warning"] and "%80" in at["warning"]
    over = spend.month([ledger], STAMP, cap=1)
    assert over["share"] == 2.0 and "%200" in over["warning"]
    assert "cap" not in spend.month([ledger], STAMP) and "warning" not in spend.month([ledger], STAMP)  # sınır verilmedi


def test_model_without_a_price_is_not_counted_as_free(tmp_path, monkeypatch):
    ledger = tmp_path / spend.NEWS_FILE
    spend.record(ledger, spend.rows([_tokens(), _tokens("m-yeni", requests=7)], "haber", STAMP))
    blind = spend.month([ledger], STAMP, cap=100)
    assert blind["usd"] == 2.0 and blind["unknown"] == 7  # bilinen kısım; 7 isteğin fiyatı yok
    assert "m-yeni" in blind["warning"] and "fiyat" in blind["warning"]  # tahmin eksik: sessiz kalmaz
    # fiyat tabloya eklenince eski satırlar da fiyatlanır (defterde belirteçler durur)
    monkeypatch.setitem(cost.PRICES, "m-yeni", [(None, 2.0, 8.0)])
    fixed = spend.month([ledger], STAMP, cap=100)
    assert fixed["usd"] == 6.0 and fixed["unknown"] == 0 and "warning" not in fixed


def test_ledger_trouble_is_reported_and_never_stops_the_run(tmp_path):
    """Defter yüzünden çalışmanın özeti ve günlüğü kaybolmamalı (kod incelemesi, 19.12): bozuk satır atlanır ve söylenir,
    var olan içerik yeniden yazılmaz, yazılamayan defter hata yükseltmez."""
    ledger = tmp_path / spend.NEWS_FILE
    spend.record(ledger, spend.rows([_tokens()], "haber", STAMP))
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(f"{STAMP},haber,m-fiyatli,standart,üç,x,y,z,çok\n")  # elle bozulmuş satır
    spend.record(ledger, spend.rows([_tokens()], "haber", STAMP))
    assert "üç,x,y,z,çok" in ledger.read_text(encoding="utf-8")  # sona eklenir; eski satırlara dokunulmaz
    state = spend.month([ledger], STAMP, cap=100)
    assert state["usd"] == 4.0 and state["requests"] == 20 and "1 defter satırı okunamadı" in state["warning"]
    (tmp_path / "klasor.csv").mkdir()  # defterin yerinde klasör var: yazılamaz
    result = spend.account(tmp_path / "klasor.csv", "haber", [_tokens()], STAMP, cap=100)
    assert result["tokens"]["usd"] == 2.0 and "işlenemedi" in result["spend"]["warning"]


# --- Katman (G-814): Flex standart fiyatın yarısıdır; çarpan fiyat tablosunda ------------------------------------

def test_tier_factor_is_in_the_price_table_with_its_source():
    import inspect

    assert cost.TIERS["standart"] == 1.0 and cost.TIERS["flex"] == 0.5
    assert "https://ai.google.dev/gemini-api/docs/flex-inference" in inspect.getsource(cost)  # kaynak tablonun yanında
    assert cost.request_usd("m-fiyatli", True, 1_000_000, 250_000, tier="flex") == 1.0  # standart 2 $'ın yarısı
    assert cost.request_usd("m-fiyatli", True, 1_000_000, 250_000) == 2.0  # katman verilmezse standart
    assert cost.request_usd("m-fiyatli", True, 1_000_000, 250_000, tier="yeni-katman") is None  # bilinmiyor, sıfır değil


def test_rows_keep_the_tier_of_the_requests_and_price_them_with_its_factor(tmp_path, monkeypatch):
    cheap = {"m-fiyatli": {**_tokens()["m-fiyatli"], "tier": "flex"}}
    rows = spend.rows([cheap, _tokens(requests=2, sent=1_000_000, answer=0, thoughts=0)], "haber", STAMP)
    assert [(row["tier"], row["requests"], row["usd"]) for row in rows] == [("flex", 10, 1.0), ("standart", 2, 1.0)]
    assert spend.total(rows)["usd"] == 2.0
    # fiyatı sonradan gelen modelin Flex satırı da okunurken yarı fiyatla sayılır
    ledger = tmp_path / spend.NEWS_FILE
    spend.record(ledger, spend.rows([{"m-yeni": {**_tokens("m-yeni")["m-yeni"], "tier": "flex"}}], "haber", STAMP))
    assert spend.month([ledger], STAMP)["unknown"] == 10
    monkeypatch.setitem(cost.PRICES, "m-yeni", [(None, 1.0, 4.0)])
    assert spend.month([ledger], STAMP)["usd"] == 1.0
