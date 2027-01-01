"""Faktör portföy testi API'si (G-390): endeks üyelerini finansal orana göre sıralayıp en iyi / en kötü N hisse.

Fiyatlar ve finansal tablolar sahte (ağa çıkılmaz). Dört banka: ROE'si yüksek olanın fiyatı da hızlı yükselir; böylece
"en yüksek ROE" portföyü, eşit ağırlıklı listeyi ve "en düşük ROE" portföyünü geçmeli.
"""

import sqlite3
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fundamentals_pit as pit
from vela.results.db import count_trials
from vela.ui import watchlists
from vela.web import factor_api
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
SYMBOLS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS"]
DRIFT = {"GARAN.IS": 0.0012, "AKBNK.IS": 0.0006, "ISCTR.IS": 0.0, "YKBNK.IS": -0.0006}  # günlük
NET = {"GARAN.IS": 40.0, "AKBNK.IS": 30.0, "ISCTR.IS": 20.0, "YKBNK.IS": 10.0}  # çeyreklik net kâr (özkaynak 1000)
QUARTERS = pd.date_range("2018-03-31", "2023-12-31", freq="QE")
ENDS: dict[str, str] = {}  # sembol → verinin bittiği gün (borsadan çıkış; testler doldurur)
LOSS_FROM: dict[str, str] = {}  # sembol → bu çeyrekten itibaren zarar (testler doldurur)
GROSS: dict[str, float] = {}  # sembol → çeyrek brüt kârı (varlık 2000)


def prices(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(DRIFT.get(ticker, 0.0003) + rng.normal(0, 0.004, len(index))))
    frame = pd.DataFrame({"open": close, "high": close * 1.002, "low": close * 0.998, "close": close,
                          "volume": 1e6, "raw_close": close}, index=index)
    return frame[frame.index <= ENDS[ticker]] if ticker in ENDS else frame


def fundamentals(symbol, first):
    net = [NET.get(symbol, 25.0) if symbol not in LOSS_FROM or end < pd.Timestamp(LOSS_FROM[symbol]) else -10.0
           for end in QUARTERS]
    income = pd.DataFrame([[400.0] * len(QUARTERS), net], index=["Total Revenue", "Net Income"], columns=QUARTERS)
    balance = pd.DataFrame([[1000.0] * len(QUARTERS), [100.0] * len(QUARTERS)],
                           index=["Stockholders Equity", "Ordinary Shares Number"], columns=QUARTERS)
    if symbol in GROSS:
        income.loc["Gross Profit"], balance.loc["Total Assets"] = GROSS[symbol], 2000.0
    return {"income_quarterly": income, "balance_quarterly": balance, "source": "Sahte"}, []


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    ENDS.clear()
    LOSS_FROM.clear()
    watchlists.save_watchlist("Bankalar", SYMBOLS)

    def _make(lists=None):
        if lists is not None:
            monkeypatch.setattr(watchlists, "load_watchlists", lambda: lists)
        db = tmp_path / "sonuc.sqlite"
        app = create_app(source=prices, store_root=tmp_path / "depo", results_db=db,
                         fundamentals_pit_source=fundamentals)
        return TestClient(app, base_url=BASE), db

    return _make


def post(client, **body):
    payload = {"universe": "Bankalar", "factor": "roe", "n": 1, "every": "ay", "cost_bps": 10, **body}
    return client.post("/api/strategy/factor", json=payload, headers=OWN)


def first_known_day() -> date:
    """İlk TTM ROE'si: dört çeyrek bilinince (2018 4. çeyrek, BIST yasal süresinden sonra)."""
    return pit.bist_available(date(2018, 12, 31))


def test_ratio_list_has_titles_and_default_direction(make):
    client, _ = make()
    ratios = {item["key"]: item for item in client.get("/api/factor/ratios").json()}
    scores = {key for key, item in ratios.items() if item.get("only_test")}  # G-948: puanlar sadece portföy testinde
    assert scores == {"puan_toplam", "puan_temel", "puan_teknik"} and set(ratios) - scores == set(pit.RATIOS)
    assert ratios["fk"]["lower_better"] is True and ratios["pddd"]["lower_better"] is True
    assert ratios["roe"]["lower_better"] is False and ratios["roe"]["title"] == pit.RATIOS["roe"][0]


def test_best_beats_equal_weight_beats_worst_starts_after_ratio_is_public_and_warns_about_membership(make):
    client, db = make()
    response = post(client)
    assert response.status_code == 200, response.text
    body = response.json()
    best, worst, everyone = body["best"], body["worst"], body["all"]
    assert best["metrics"]["total_return"] > everyone["metrics"]["total_return"] > worst["metrics"]["total_return"]
    assert body["latest"]["best"] == ["GARAN.IS"] and body["latest"]["worst"] == ["YKBNK.IS"]
    assert body["latest"]["values"]["GARAN.IS"] == pytest.approx(16.0)  # 4 × 40 / 1000
    assert body["direction"] == "yuksek" and body["n"] == 1 and body["every"] == "ay"
    for part in (best, worst, everyone):
        assert {"total_return", "annual_return", "sharpe", "max_drawdown"} <= set(part["metrics"])
        assert len(part["curve"]) > 50
    periods = body["periods"]
    assert periods["count"] > 20 and periods["best_wins"] >= periods["count"] * 0.6
    assert 0 <= periods["chance"] < 0.05
    assert body["rebalances"] == periods["count"]  # son dönem bugüne kadar
    assert best["turnover"] == pytest.approx(0.0)  # hep aynı hisse: alım-satım yok
    assert 0 < everyone["turnover"] < 0.2  # eşit ağırlığa geri çekmek için küçük alım-satım
    assert body["period"] == "gelistirme" and body["end"] < "2024-01-01"
    assert count_trials(db, "gelistirme", source="ekran") == 1
    # Geleceğe bakmaz: test, oranın kamuya açıklandığı günden sonra başlar (aynı istek; 13.12'de birleştirildi).
    assert date.fromisoformat(body["start"]) >= first_known_day()
    assert any("finansal" in note.lower() for note in body["notes"])
    # Kendi listesinde üyelik geçmişi yok: sonuç bunu söyler.
    assert body["survivorship"] and "bugünkü" in body["survivorship"]


def test_lower_is_better_flips_the_selection(make):
    client, _ = make()
    body = post(client, direction="dusuk").json()
    assert body["latest"]["best"] == ["YKBNK.IS"] and body["latest"]["worst"] == ["GARAN.IS"]
    assert body["best"]["metrics"]["total_return"] < body["worst"]["metrics"]["total_return"]


def test_index_list_uses_point_in_time_membership(make, tmp_path, monkeypatch):
    events = tmp_path / "uyelik.csv"
    events.write_text("date,index,symbol,change\n2021-06-01,BIST30,GARAN.IS,cikis\n"
                      "2021-06-01,BIST30,YOKTU.IS,cikis\n", encoding="utf-8")  # fiyatı olmayan eski üye
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))
    client, _ = make({"BIST30": ["AKBNK.IS", "ISCTR.IS", "YKBNK.IS"]})
    body = post(client, universe="BIST30").json()
    assert body["symbols"] == 4  # eski üye GARAN.IS de sıralamaya girer (üye olduğu günlerde)
    assert body["latest"]["best"] == ["AKBNK.IS"]  # GARAN 2021'de çıktı: sonra seçilmez
    assert body["history"][0]["best"] == ["GARAN.IS"]
    assert "BIST30" in body["survivorship"] and "YOKTU.IS" in body["survivorship"]


def test_errors_unknown_ratio_empty_list_and_not_enough_data(make):
    client, _ = make()
    assert post(client, factor="yok").status_code == 400
    assert post(client, universe="Olmayan").status_code == 400
    too_many = post(client, n=5)
    assert too_many.status_code == 400 and "5" in too_many.json()["detail"]
    assert client.post("/api/strategy/factor", json={"universe": "Bankalar", "factor": "roe"},
                       headers={"Origin": "http://baska.site"}).status_code == 403


def test_market_index_and_usd_measurement(make):
    client, _ = make()
    local = post(client).json()
    assert local["index"]["symbol"] == "XU100.IS" and len(local["index"]["curve"]) > 50
    usd = post(client, assumptions={"currency": "USD", "costs": "liquidity"})
    assert usd.status_code == 200, usd.text
    body = usd.json()
    assert body["assumptions"]["currency"] == "USD" and any("USD bazında" in note for note in body["notes"])
    assert body["latest"]["best"] == local["latest"]["best"]  # sıralama yerel oranla, para birimi değiştirmez
    assert body["best"]["metrics"]["total_return"] != pytest.approx(local["best"]["metrics"]["total_return"])


def test_loss_making_company_leaves_the_pe_ranking_instead_of_keeping_its_old_value(make):
    LOSS_FROM["YKBNK.IS"] = "2021-03-31"
    client, _ = make()
    body = post(client, factor="fk", n=3).json()
    public = pit.bist_available(date(2021, 6, 30)).isoformat()  # son 4 çeyrek toplamı 2021 Ç2'de ≤ 0
    before = [row for row in body["history"] if row["day"] < "2021-03-01"]
    after = [row for row in body["history"] if row["day"] >= public]
    assert before and all(row["eligible"] == 4 for row in before)
    assert after and all(row["eligible"] == 3 and "YKBNK.IS" not in row["best"] + row["worst"] for row in after)
    assert any("Zarar eden" in note for note in body["notes"])


def test_next_day_execution_does_not_buy_a_stock_whose_data_ended_on_the_ranking_day(make):
    ENDS["ISCTR.IS"] = "2021-06-01"  # haziranın ilk işlem günü
    client, _ = make()
    same_day = {row["day"]: row for row in post(client, n=3).json()["history"]}
    next_day = {row["day"]: row for row in post(client, n=3, assumptions={"execution": "next_open"}).json()["history"]}
    assert same_day["2021-06-01"]["eligible"] == 4  # aynı kapanışta alınabilir (son gün)
    assert next_day["2021-06-01"]["eligible"] == 3  # ertesi gün işlem yok: sıralamaya girmez
    assert "ISCTR.IS" not in next_day["2021-06-01"]["best"] + next_day["2021-06-01"]["worst"]


# --- G-840 (Yağız 19.12: "aynı parametrelere rağmen farklı sonuçlar alıyoruz") -------------------------------------

def no_key(monkeypatch, key: bool = False):
    from vela.data import pack_sync
    monkeypatch.setattr(pack_sync, "status", lambda *a, **k: {"anahtar": key, "tarih": "2026-12-19" if key else None})


def test_result_names_the_data_sources_and_signs_the_data_so_two_computers_can_compare(make, monkeypatch):
    no_key(monkeypatch, key=True)
    client, _ = make()
    first, second = post(client).json(), post(client).json()
    data = first["veri"]
    assert data["finansal"] == {"Sahte": 4} and data["yahoo"] == [] and data["eksik"] == []
    assert data["paket"] == {"anahtar": True, "tarih": "2026-12-19"}
    assert len(data["imza"]["fiyat"]) == 8 and len(data["imza"]["finansal"]) == 8
    assert second["veri"]["imza"] == data["imza"]  # aynı veri → aynı imza
    assert any(data["imza"]["fiyat"] in note and data["imza"]["finansal"] in note for note in first["notes"])
    assert not any("veri paketine bağlı değil" in note for note in first["notes"])


def test_signature_changes_with_the_prices_but_not_the_financial_part(make, monkeypatch, tmp_path):
    no_key(monkeypatch, key=True)
    client, _ = make()
    before = post(client).json()["veri"]["imza"]
    monkeypatch.setitem(DRIFT, "ISCTR.IS", 0.0002)  # başka bir bilgisayardaki biraz farklı fiyatlar
    (tmp_path / "onbellek2").mkdir()
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek2"))
    other = create_app(source=prices, store_root=tmp_path / "depo2", results_db=tmp_path / "s2.sqlite",
                       fundamentals_pit_source=fundamentals)
    after = post(TestClient(other, base_url=BASE)).json()["veri"]["imza"]
    assert after["fiyat"] != before["fiyat"] and after["finansal"] == before["finansal"]


def test_missing_data_key_and_short_yahoo_financials_are_warned(make, monkeypatch, tmp_path):
    no_key(monkeypatch, key=False)

    def mixed(symbol, first):
        tables, dates = fundamentals(symbol, first)
        return {**tables, "source": "Yahoo" if symbol == "YKBNK.IS" else "İş Yatırım"}, dates

    make()  # liste ve sınır
    app = create_app(source=prices, store_root=tmp_path / "depo3", results_db=tmp_path / "s3.sqlite",
                     fundamentals_pit_source=mixed)
    result = post(TestClient(app, base_url=BASE)).json()
    data = result["veri"]
    assert data["finansal"] == {"İş Yatırım": 3, "Yahoo": 1} and data["yahoo"] == ["YKBNK.IS"]
    assert data["paket"]["anahtar"] is False
    notes = " ".join(result["notes"])
    assert "veri paketine bağlı değil" in notes and "YKBNK.IS" in notes and "Yahoo" in notes
# --- G-841 (Yağız 19.12: "faktör testinde tarihi nereden değiştireceğiz … değiştirilebilir yapalım") --------------

def test_chosen_start_and_end_limit_the_test(make):
    client, _ = make()
    body = post(client, start="2020-01-01", end="2022-06-30").json()
    assert "2020-01-01" <= body["start"] <= "2020-01-10" and "2022-06-20" <= body["end"] <= "2022-06-30"
    assert all("2020-01-01" <= row["day"] <= "2022-06-30" for row in body["history"])
    assert body["range"] == {"start": "2020-01-01", "end": "2022-06-30"}
    whole = post(client).json()
    assert whole["start"] < body["start"] and whole["end"] > body["end"] and whole["range"] == {"start": None, "end": None}


def test_end_after_the_final_boundary_is_clipped_and_bad_ranges_are_refused(make):
    client, _ = make()
    clipped = post(client, start="2021-01-01", end="2025-06-30")
    assert clipped.status_code == 200, clipped.text
    body = clipped.json()
    assert body["end"] < "2024-01-01" and body["period"] == "gelistirme"
    assert any("final" in note.lower() and "kırpıldı" in note for note in body["notes"])
    assert post(client, start="2022-01-01", end="2021-01-01").status_code == 400
    assert post(client, start="2024-06-01").status_code == 400  # geliştirme döneminde veri yok


# --- G-850 (Yağız 19.12: "daha çok güncel olana göre sonuç istiyorum, geriye dönük olmasın") ----------------------

def current(client, **body):
    payload = {"universe": "Bankalar", "factor": "roe", "n": 2, **body}
    return client.post("/api/factor/current", json=payload, headers=OWN)


def test_day_is_a_close_only_after_the_market_closed():
    """G-2114: New York seansı sürerken "28 Aralık kapanışı" yazıyordu."""
    today, before = pd.Timestamp("2026-12-28"), pd.Timestamp("2026-12-24")
    frames = {"AAPL": pd.DataFrame({"close": [1.0]}, index=[today]), "SAP.DE": pd.DataFrame({"close": [1.0]}, index=[before])}
    assert not factor_api.day_closed(frames, today, datetime(2026, 12, 28, 16, 50, tzinfo=UTC))
    assert factor_api.day_closed(frames, today, datetime(2026, 12, 28, 22, 0, tzinfo=UTC))


def test_current_ranking_uses_todays_ratio_and_is_not_a_backtest(make, tmp_path):
    client, db = make()
    response = current(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["best"] == ["GARAN.IS", "AKBNK.IS"] and body["worst"] == ["YKBNK.IS", "ISCTR.IS"]
    rows = body["rows"]
    assert [row["symbol"] for row in rows] == ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS"]  # iyiden kötüye
    assert [row["rank"] for row in rows] == [1, 2, 3, 4]
    assert rows[0]["name"] == "Garanti BBVA"
    assert rows[0]["value"] == pytest.approx(16.0) and rows[0]["day"] == "2025-12-31"  # verinin son günü
    assert rows[0]["close"] > 0 and body["day"] == "2025-12-31" and body["direction"] == "yuksek"
    assert rows[0]["period"] == "2023-12-31"  # sahte tabloların son çeyreği (açıklanmış)
    assert "veri" in body and len(body["veri"]["imza"]["finansal"]) == 8
    assert count_trials(db, "gelistirme", source="ekran") == 0  # test değil: deneme sayılmaz
    low = current(client, direction="dusuk").json()
    assert low["best"] == ["YKBNK.IS", "ISCTR.IS"]


def test_current_ranking_leaves_out_stocks_without_ratio_or_with_old_data(make):
    LOSS_FROM["YKBNK.IS"] = "2023-03-31"  # son 4 çeyrek zarar: F/K yok
    ENDS["ISCTR.IS"] = "2024-06-03"  # borsadan çıktı: verisi eski
    client, _ = make()
    body = current(client, factor="fk").json()
    symbols = [row["symbol"] for row in body["rows"]]
    assert "YKBNK.IS" not in symbols and "ISCTR.IS" not in symbols
    assert body["missing"]["YKBNK.IS"] and "2024-06-03" in body["missing"]["ISCTR.IS"]
    assert current(client, factor="yok").status_code == 400
    assert client.post("/api/factor/current", json={"universe": "Bankalar", "factor": "roe"},
                       headers={"Origin": "http://baska.site"}).status_code == 403


def test_banks_are_ranked_among_themselves_when_the_list_has_other_bist_stocks(make):
    """G-952: bankalar enflasyon muhasebesi yapmaz; karışık listede kendi aralarında sıralanır ve not düşülür."""
    client, _ = make({"Karışık": [*SYMBOLS, "THYAO.IS", "BIMAS.IS"], "Bankalar": SYMBOLS})
    body = current(client, universe="Karışık").json()
    # ROE: GARAN 16, AKBNK 12, diğer ikisi 10. Yerler: GARAN 1/8, BIMAS 1/4, AKBNK 3/8, ISCTR 5/8, THYAO 3/4, YKBNK 7/8
    assert [row["symbol"] for row in body["rows"]] == ["GARAN.IS", "BIMAS.IS", "AKBNK.IS", "ISCTR.IS", "THYAO.IS", "YKBNK.IS"]
    assert {row["symbol"] for row in body["rows"] if row["group"] == "Banka"} == set(SYMBOLS)
    assert body["worst"] == ["YKBNK.IS", "BIMAS.IS"]  # BIMAS ve THYAO eşit: ad sırası
    assert any("(4 banka, 2 diğer hisse)" in note for note in body["notes"])
    assert not any("kendi aralarında" in note for note in current(client).json()["notes"])  # sadece banka: ayırma yok
    test = post(client, universe="Karışık").json()
    assert any("(4 banka, 2 diğer hisse)" in note for note in test["notes"])
    client, _ = make({"Tek banka": ["GARAN.IS", "THYAO.IS", "BIMAS.IS"]})
    single = current(client, universe="Tek banka").json()
    assert single["best"][0] == "GARAN.IS" and not any("kendi aralarında" in note for note in single["notes"])


# --- G-871 (Yağız 19.12: "girdileri de gösterelim, PD/DD oranındaki defter değeri gibi; öbür seçeneklerde de") ----

def test_current_ranking_shows_the_inputs_each_ratio_is_computed_from(make):
    client, _ = make()
    roe = {row["symbol"]: row for row in current(client).json()["rows"]}
    inputs = {item["key"]: item for item in roe["GARAN.IS"]["inputs"]}
    assert inputs["net_kar"]["value"] == pytest.approx(160.0)  # son 4 çeyrek: 4 × 40
    assert inputs["ozkaynak"]["value"] == pytest.approx(1000.0) and inputs["ozkaynak"]["title"]
    pddd = {row["symbol"]: row for row in current(client, factor="pddd").json()["rows"]}["GARAN.IS"]
    parts = {item["key"]: item["value"] for item in pddd["inputs"]}
    assert set(parts) == {"piyasa_degeri", "ozkaynak"}
    assert parts["piyasa_degeri"] / parts["ozkaynak"] == pytest.approx(pddd["value"], rel=1e-9)


def test_every_ratio_names_its_inputs():
    for name in pit.RATIOS:
        keys = pit.RATIO_INPUTS[name]
        assert keys and all(key in pit.INPUT_TITLES for key in keys), name


# --- G-931 (Yağız 22.12: "teknik temel puanlama … ikisini ayrı ayrı görelim") --------------------------------------

SCORED = [*SYMBOLS, "VAKBN.IS", "HALKB.IS"]  # altı banka: sektör içinde karşılaştırılır (en az 5)


def score(client, name="Altılı"):
    return client.post("/api/factor/score", json={"universe": name}, headers=OWN)


def test_score_shows_fundamental_and_technical_parts_that_add_up_to_the_total(make):
    client, db = make({"Altılı": SCORED})
    response = score(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["max"] == {"toplam": 69, "temel": 46, "teknik": 23}
    rows = body["rows"]
    assert {row["symbol"] for row in rows} == set(SCORED)
    for row in rows:
        assert row["toplam"] == pytest.approx(row["temel"] + row["teknik"], abs=0.11)  # 1 basamağa yuvarlı
        assert row["temel"] == pytest.approx(row["ucuzluk"] + row["kalite"], abs=0.11)
        assert 0 <= row["temel"] <= 46 and 0 <= row["teknik"] <= 23
        assert row["sector"] == "Banka" and row["sektor_ici"] == 1
        assert [item["key"] for item in row["measures"]][0] == "fk"
    assert [row["toplam"] for row in rows] == sorted((row["toplam"] for row in rows), reverse=True)
    assert body["day"] == "2025-12-31" and len(body["veri"]["imza"]["finansal"]) == 8
    assert count_trials(db, "gelistirme", source="ekran") == 0  # test değil: deneme sayılmaz
    assert any(note.startswith("Piotroski: puanlanan 6 hissenin 6 tanesinde veri yok") for note in body["notes"])


def test_score_shows_gross_profit_to_assets_but_not_for_financial_companies(make, monkeypatch):
    """G-1013: brüt kâr / varlık kalite ölçüsüdür; bankada kullanılmaz, tabloda boş görünür ve nedeni yazılır."""
    monkeypatch.setitem(globals(), "GROSS", {"GARAN.IS": 90.0, "THYAO.IS": 60.0, "MPARK.IS": 90.0})
    client, _ = make({"Altılı": [*SYMBOLS, "THYAO.IS", "BIMAS.IS"], "Eksik": [*SYMBOLS, "BIMAS.IS", "TUPRS.IS"],
                       "Sağlık": [*SYMBOLS, "MPARK.IS", "THYAO.IS"]})
    body = score(client).json()
    shown = {row["symbol"]: {item["key"]: item for item in row["measures"]}["brut_varlik"] for row in body["rows"]}
    assert shown["THYAO.IS"]["value"] == pytest.approx(4 * 60 / 2000 * 100) and shown["THYAO.IS"]["group"] == "kalite"
    assert shown["GARAN.IS"]["value"] is None and shown["BIMAS.IS"]["value"] is None
    assert any("finans şirketlerinde Brüt kâr/varlık kullanılmadı" in note for note in body["notes"])
    assert not any(note.startswith("Brüt kâr/varlık: puanlanan") for note in body["notes"])
    notes = score(client, "Eksik").json()["notes"]  # sayım finans dışındaki hisselerde yapılır
    assert any(note.startswith("Brüt kâr/varlık: puanlanan 2 hissenin 2 tanesinde veri yok") for note in notes)
    assert not any(note.startswith("Hastane") for note in notes)
    health = score(client, "Sağlık").json()  # hastanede brüt kâr şişkin: kullanılmaz
    hospital = next(row for row in health["rows"] if row["symbol"] == "MPARK.IS")
    assert {item["key"]: item["value"] for item in hospital["measures"]}["brut_varlik"] is None
    assert any(note.startswith("Hastane, sağlık sigortası") for note in health["notes"])


def test_score_lists_unscored_stocks_with_the_reason_and_needs_five_stocks(make):
    ENDS["ISCTR.IS"] = "2024-06-03"  # verisi eski
    client, _ = make({"Altılı": SCORED, "Dörtlü": SYMBOLS})
    body = score(client).json()
    assert "ISCTR.IS" not in {row["symbol"] for row in body["rows"]}
    assert "2024-06-03" in body["missing"]["ISCTR.IS"]
    small = score(client, "Dörtlü")
    assert small.status_code == 400 and "en az 5" in small.json()["detail"]
    assert client.post("/api/factor/score", json={"universe": "Altılı"},
                       headers={"Origin": "http://baska.site"}).status_code == 403


def test_score_warns_when_the_list_mixes_currencies(make):
    client, _ = make({"Altılı": SCORED, "Karışık": [*SCORED, "AAPL"]})
    assert any("TRY, USD" in note for note in score(client, "Karışık").json()["notes"])
    assert not any("para birimleri" in note for note in score(client).json()["notes"])


def test_score_backtest_ranks_by_the_score_known_that_day_and_starts_with_enough_data(make, monkeypatch):
    """G-948: 69 puan geçmişte test edilir; toplam, temel ve teknik ayrı seçilir."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2025-01-01")  # yıllık farkın aralığı için en az beş yıl
    client, db = make({"Altılı": SCORED})
    bodies = {part: post(client, universe="Altılı", factor=f"puan_{part}").json() for part in ("toplam", "temel", "teknik")}
    total = bodies["toplam"]
    assert total["title"] == "69 puan: toplam" and total["direction"] == "yuksek"
    assert date.fromisoformat(total["start"]) >= first_known_day() and total["end"] < "2025-01-01"
    assert {body["start"] for body in bodies.values()} == {total["start"]}  # üç parça aynı günleri ve hisseleri ölçer
    assert all(0 <= value <= 69 for value in total["latest"]["values"].values())
    assert all(0 <= value <= 23 for value in bodies["teknik"]["latest"]["values"].values())
    edge = total["periods"]["edge"]
    assert edge["low"] <= edge["annual"] <= edge["high"]
    assert count_trials(db, "gelistirme", source="ekran") == 3
    assert client.post("/api/factor/current", json={"universe": "Altılı", "factor": "puan_toplam"},
                       headers=OWN).status_code == 400


def test_chosen_start_does_not_shorten_the_history_behind_the_score(make):
    client, _ = make({"Altılı": SCORED})
    late = post(client, universe="Altılı", factor="puan_teknik", start="2021-01-01").json()
    assert late["periods"]["edge"] is None  # üç yıl: şans aralığı verilmez
    whole = post(client, universe="Altılı", factor="puan_teknik").json()
    assert late["start"] <= "2021-01-08"  # bir yıllık momentum geçmişi aralığın öncesinden okunur
    by_day = {row["day"]: row["best"] for row in whole["history"]}
    assert all(by_day[row["day"]] == row["best"] for row in late["history"] if row["day"] in by_day)


def test_finished_result_is_shown_even_if_the_trial_cannot_be_written(make, monkeypatch):
    """G-1396: sonuç dosyası kilitliyken biten faktör testi kaybolmaz; sayılamadığı not düşülür."""
    from vela.results import db as results

    client, _ = make()
    assert post(client).json()["trials"] == 1

    def refuse(path):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(results, "_get_connection", refuse)
    response = post(client)
    assert response.status_code == 200, response.text
    assert response.json()["trials"] is None and results.UNCOUNTED_NOTE in response.json()["notes"]
