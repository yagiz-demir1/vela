"""G-2153: sanal takip, başlatıldığı testin varsayımlarını saklar ve sonucu onlarla hesaplar.

Bitme şartı:
- Takip, aynı günlerde aynı varsayımlı tekli testle aynı getiriyi verir (maliyet, nakit faizi, ödünç, açığa satış, tavan/taban).
- Varsayımsız eski takibin sonucu değişmez; eski günlük dosyası yeni sütunla okunur.
- Takibin hesaplayamadığı seçim (ertesi açılış, başka para birimi) sessizce geçilmez, cevapta adıyla döner.
Fiyat sahte, kod gerçek kum havuzunda çalışır, final dönemi açılmaz.
"""

from datetime import UTC, datetime

import pandas as pd
import pytest

from test_ayni_sonuc import FIXED, PLAIN, SCREEN, client, clock, post  # noqa: F401 (fixture'lar)
from test_paper import runner, utc
from vela.data.rates import _REPO_RATES_DIR
from vela.forward import paper, scorecard
from vela.ui import saved_strategies

SHORTS = '@strateji(ad="Ortalama altı", yon="kisa")\ndef k(f, g, p):\n    return f.close < g.sma(20), f.close > g.sma(20)\n'
ALWAYS = '@strateji(ad="Hep al")\ndef h(f, g, p):\n    return f.close > 0, f.close < 0\n'


def follow(client, clock, code=PLAIN, symbol="AAPL", **body):  # noqa: F811
    saved_strategies.save_strategy(code)
    made = post(client, "/api/paper", strategy=saved_strategies.list_strategies()[0]["file"], symbol=symbol, **body)
    clock["now"] = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    while post(client, "/api/paper/check")["remaining"]:
        pass
    return client.get(f"/api/paper/{made['id']}").json()


def single_return(client, detail, code=PLAIN, symbol="AAPL", **body):  # noqa: F811
    return post(client, "/api/strategy/test", symbol=symbol, code=code, start=detail["first"], end=detail["last"], **body)["metrics"]["total_return"]


@pytest.mark.parametrize(("code", "assumptions", "cost"), [
    (PLAIN, SCREEN, 10), (PLAIN, FIXED, 25), (PLAIN, SCREEN | {"costs": "liquidity"}, 10),
    (SHORTS, SCREEN | {"shorts": "allow", "borrow_bps": 300}, 10)], ids=["ekran", "sabit", "hacme göre", "ödünçle açığa satış"])
def test_tracking_equals_the_single_test_with_the_same_assumptions(client, clock, code, assumptions, cost):  # noqa: F811
    body = {"assumptions": assumptions, "cost_bps": cost}
    detail = follow(client, clock, code, **body)
    assert detail["days"] > 140 and detail["mismatch_days"] == 0 and detail["errors"] == {}
    # Tekli testin toplam getirisi ilk günün sonundan ölçülür: o gün alınan pozisyonun giriş maliyetini saymaz, takip sayar.
    first = paper.read_journal(detail["id"]).iloc[0]
    expected = (1 + single_return(client, detail, code, **body)) * (1 - first["cost_bps"] / 10_000 * abs(first["position"])) - 1
    assert detail["paper_return"] == pytest.approx(expected, rel=1e-9)
    assert detail["backtest_return"] == pytest.approx(expected, rel=1e-9)


def test_assumptions_change_the_result_and_are_returned(client, clock):  # noqa: F811
    detail = follow(client, clock, assumptions=FIXED, cost_bps=25)
    assert detail["assumptions"]["costs"] == "fixed" and detail["assumptions"]["cost_bps"] == 25 and detail["assumptions"]["cash"] == "none"
    assert detail["paper_return"] != pytest.approx(single_return(client, detail, assumptions=SCREEN, cost_bps=10), rel=1e-3)
    assert detail["not_followed"] == []


def test_choice_the_tracking_cannot_follow_is_named(client, clock):  # noqa: F811
    detail = follow(client, clock, assumptions=SCREEN | {"execution": "next_open", "currency": "EUR"}, cost_bps=10)
    assert detail["not_followed"] == ["execution", "currency"]
    assert detail["assumptions"]["execution"] == "close" and detail["assumptions"]["currency"] == "local"
    same = follow(client, clock, ALWAYS, symbol="MSFT", assumptions=SCREEN | {"currency": "USD"}, cost_bps=10)
    assert same["not_followed"] == []  # hisse zaten dolarla


INDEX = pd.bdate_range("2026-10-01", "2026-12-07", name="date")


def limit_up(ticker="THYAO.IS"):
    """5 Kasım'da tavanda kapanır: o gün alım yapılamaz, ertesi gün yapılır."""
    close = pd.Series(100.0, INDEX)
    close[INDEX >= "2026-11-05"] = 110.0
    close[INDEX >= "2026-11-06"] = 112.0
    close[INDEX >= "2026-11-20"] = 120.0
    return pd.DataFrame({"open": close, "high": close, "low": close * 0.99, "close": close, "volume": 1.0}, index=INDEX)


JUMP = '@strateji(ad="Sıçrama")\ndef s(f, g, p):\n    return f.close > 105, f.close < 50\n'


def started(**assumptions):
    return paper.add_tracking(strategy_file="s", name="S", code=JUMP, symbols=["THYAO.IS"], source="THYAO.IS", now=utc("2026-11-02 08:00"),
                              **({"assumptions": {**paper.UNTESTED, **assumptions}} if assumptions else {}))


@pytest.mark.parametrize(("limits", "bought"), [("market", "2026-11-06"), ("none", "2026-11-05")])
def test_locked_day_delays_the_paper_trade_like_the_test(limits, bought):
    tracking = started(limits=limits)
    for day in ("2026-11-05", "2026-11-10", "2026-12-07"):  # gün gün ve topluca yazılan günler aynı kurala uyar
        assert paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc(f"{day} 23:00"))["errors"] == {}
    assert [trade["date"] for trade in paper.trades(paper.read_journal(tracking["id"]))] == [bought]
    assert paper.compare(tracking, lambda s: limit_up(), runner)["mismatch_days"] == 0


def test_tracking_without_assumptions_keeps_its_old_result():
    tracking = started()
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-12-07 23:00"))
    item = paper.summary(tracking)
    assert item["paper_return"] == pytest.approx(120 / 110 * (1 - 0.002) - 1)  # faizsiz, tavan kuralı yok, BIST maliyeti
    assert item["assumptions"] is None and paper.read_journal()["cost_bps"].isna().all()


def test_two_versions_old_journal_is_still_read():
    tracking = started()
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-11-10 23:00"))
    path, before = paper._journal_path(), paper.summary(tracking)
    path.write_text("".join(line.rsplit(",", 2)[0] + "\n" for line in path.read_text(encoding="utf-8").splitlines()), encoding="utf-8")
    assert paper.summary(tracking) == before
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-12-07 23:00"))
    assert path.read_text(encoding="utf-8").startswith(",".join(paper.COLUMNS) + "\n")
    assert paper.summary(tracking)["paper_return"] == pytest.approx(120 / 110 * (1 - 0.002) - 1)


def test_paused_gap_earns_no_interest(monkeypatch):
    monkeypatch.setenv("VELA_FAIZ_DIR", str(_REPO_RATES_DIR))
    tracking = started(cash="rate")
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-11-03 23:00"))  # nakitte
    before = paper.summary(tracking)["paper_return"]
    assert before > 0
    paper.set_active(tracking["id"], False, now=utc("2026-11-03 23:30"))
    tracking = paper.set_active(tracking["id"], True, now=utc("2026-12-07 08:00"))
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-12-07 23:00"))
    assert paper.summary(tracking)["paper_return"] == pytest.approx((1 + before) * (1 - 0.002) - 1)


def test_scorecard_uses_the_same_result():
    tracking = started(costs="fixed", cost_bps=50, cash="rate")
    paper.record_tracking(tracking, lambda s: limit_up(), runner, now=utc("2026-12-07 23:00"))
    line = scorecard.paper_lines([tracking], paper.read_journal())[0]
    assert line["strat_return"] == pytest.approx(paper.summary(tracking)["paper_return"])


def test_old_screen_request_without_assumptions_still_starts(client, clock):  # noqa: F811
    assert follow(client, clock)["assumptions"] is None
