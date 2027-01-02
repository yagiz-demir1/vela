"""G-1770…G-1773: strateji mumunu yanında taşır. Haftalık strateji tekli, toplu, karma ve karşılaştırma testinde, kâğıt
takipte ve alarmda kendi mumunda çalışır; saatlik strateji ölçülemediği yerde günlüğe dönmez, reddedilir. Hiçbir gün o
günden sonrası bilinmez. Ağa çıkılmaz."""

from datetime import UTC, datetime
from functools import partial

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from test_mum_boyu import ABOVE, BY_HAND, close_to, daily_candles, measure
from test_mum_boyu import client as workshop_client  # noqa: F401  (hazır istemci)
from test_saatlik_test import FAST, PEEK
from vela.forward import paper
from vela.indicators import companions, relative
from vela.indicators.companions import StrictLoader
from vela.research import bars
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many
from vela.ui import alarms, saved_strategies, watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
WEEKLY = "# Mum: 1w\n" + ABOVE
HOURLY = "# Mum: 4h\n" + ABOVE
HOLIDAY_FRIDAYS = [pd.Timestamp(day) for day in ("2024-03-29", "2024-05-10", "2024-07-05")]


@pytest.fixture
def client(workshop_client):  # noqa: F811
    watchlists.save_watchlist("Metaller", ["GC=F", "SI=F"])
    return workshop_client


def ask(client, path, **body):
    url = final_url(client) if (path, body.get("period")) == ("test", "final") else f"/api/strategy/{path}"
    return client.post(url, headers=OWN, json={"cost_bps": 12, **body})


def answer(client, path, **body):
    response = ask(client, path, **body)
    assert response.status_code == 200, response.text
    return response.json()


def test_bar_is_read_only_from_the_opening_comments():
    assert bars.bar_of(WEEKLY) == "1w" and bars.bar_of(ABOVE) is None
    assert bars.bar_of("# Keşif listesi: A | B\n# Mum: 4h\n" + ABOVE) == "4h"
    assert bars.bar_of(ABOVE + "# Mum: 1w\n") is None
    assert bars.bar_of("# Mum: hafta sonu bakarım\n" + ABOVE) is None
    assert [bars.chosen(None, WEEKLY), bars.chosen("1d", WEEKLY), bars.chosen(None, ABOVE)] == ["1w", "1d", "1d"]


# --- Tekli test ------------------------------------------------------------------------


@pytest.mark.parametrize("assumptions", [{}, {"execution": "next_open", "cash": "rate"}])
@pytest.mark.parametrize("period", ["gelistirme", "final"])
def test_weekly_single_test_equals_the_rule_decided_on_the_last_day_of_the_week(client, assumptions, period):
    common = {"symbol": "GC=F", "assumptions": assumptions, "period": period}
    weekly = answer(client, "test", code=ABOVE, timeframe="1w", **common)
    by_hand = answer(client, "test", code=BY_HAND, **common)
    assert weekly["metrics"]["trades"] > 5
    close_to(weekly["metrics"], by_hand["metrics"])
    assert weekly["trades"] == by_hand["trades"] and weekly["equity"] == by_hand["equity"]
    assert weekly["timeframe"] == "1w" and by_hand["timeframe"] == "1d"
    assert any("Haftalık mum" in note for note in weekly["notes"])
    row = client.get(f"/api/history/{weekly['history_id']}").json()
    assert row["assumptions"]["timeframe"] == "1w"


def test_weekly_single_test_equals_the_workshop(client):
    single = answer(client, "test", code=ABOVE, symbol="GC=F", timeframe="1w")
    _, candidate = measure(client, timeframe="1w")
    close_to(single["metrics"], candidate["result"]["metrics"])


def test_saved_bar_is_used_unless_another_one_is_asked(client):
    results = [answer(client, "test", symbol="GC=F", **body)["metrics"] for body in (
        {"code": WEEKLY}, {"code": ABOVE, "timeframe": "1w"}, {"code": WEEKLY, "timeframe": "1d"}, {"code": ABOVE})]
    assert results[0] == results[1] and results[2] == results[3] and results[0] != results[2]


def test_workshop_reads_the_saved_bar(client):
    data, _ = measure(client, WEEKLY)
    assert data["session"]["timeframe"] == "1w"


def test_today_row_of_a_weekly_strategy(client):
    today = answer(client, "today", code=WEEKLY, symbol="GC=F")
    prices = daily_candles(sum(map(ord, "GC=F")))
    held = bars.weekly_single(run_strategy_code)(ABOVE, prices)["positions"]
    assert today["as_of"] == "2025-12-31" and len(today["trades"]) == int(held.iloc[-1] != 0)


@pytest.mark.parametrize("timeframe", ["2h", "4h"])
def test_two_and_four_hour_single_test_equals_the_workshop(client, timeframe):
    single = answer(client, "test", code=FAST, symbol="BTCUSDT", timeframe=timeframe)
    _, candidate = measure(client, FAST, ["BTCUSDT"], timeframe=timeframe)
    assert single["timeframe"] == timeframe and single["assumptions"]["execution_label"] == "sonraki mumun açılışı"
    close_to(single["metrics"], candidate["result"]["metrics"], 1e-6)


def test_weekly_test_refuses_what_it_cannot_measure(client):
    orders = '@strateji(ad="A")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0, emir(stop=5)\n'
    refused = ask(client, "test", code=orders, symbol="GC=F", timeframe="1w")
    assert refused.status_code == 400 and "emir" in refused.json()["detail"]
    assert ask(client, "test", code=ABOVE, symbol="GC=F", timeframe="3w").status_code == 400
    assert answer(client, "test", code=PEEK, symbol="GC=F", timeframe="1w")["lookahead"]


# Koşul hafta içinde de sürer: stoptan sonra yeniden giriş, koşul bozulup yeniden sağlanınca
HELD_BY_HAND = ('@strateji(ad="Elle")\ndef o(f, g, p):\n    cuma = f.close[f.close.index.dayofweek == 4]\n'
                '    ust = (cuma > cuma.rolling(4).mean()).astype(float).reindex(f.close.index).ffill()\n    return ust == 1, ust == 0\n')


@pytest.mark.parametrize("risk", [{"stop_pct": 4}, {"stop_pct": 4, "stop_fill": "intraday"}])
def test_risk_rules_run_on_daily_candles_under_a_weekly_strategy(client, risk):
    weekly = answer(client, "test", code=ABOVE, symbol="GC=F", timeframe="1w", risk=risk)
    by_hand = answer(client, "test", code=HELD_BY_HAND, symbol="GC=F", risk=risk)
    plain = answer(client, "test", code=ABOVE, symbol="GC=F", timeframe="1w")
    assert weekly["metrics"]["total_return"] != plain["metrics"]["total_return"]
    assert weekly["risk"]["stops"] > 0 and weekly["risk"] == by_hand["risk"]
    close_to(weekly["metrics"], by_hand["metrics"])


# --- Toplu, çapraz, karma, karşılaştırma -------------------------------------------------


@pytest.mark.parametrize("cross", [False, True])
def test_batch_rows_equal_the_single_tests(client, cross):
    batch = answer(client, "batch", code=WEEKLY, universe="Metaller", cross=cross)
    assert batch["timeframe"] == "1w" and batch["assumptions"]["timeframe"] == "1w" and "Haftalık mum" in batch["notes"][0]
    for row in batch["rows"]:
        single = answer(client, "test", code=WEEKLY, symbol=row["symbol"])
        for key in ("total_return", "sharpe", "max_drawdown", "trades", "profit_factor"):
            assert row[key] == pytest.approx(single["metrics"][key]), key
    daily = answer(client, "batch", code=WEEKLY, universe="Metaller", cross=cross, timeframe="1d")
    assert daily["timeframe"] == "1d" and daily["rows"][0]["trades"] > batch["rows"][0]["trades"]


def test_portfolio_and_comparison_run_each_strategy_on_its_own_bar(client):
    def account(code):
        return answer(client, "portfolio", sleeves=[{"code": code, "symbol": "GC=F"}, {"code": ABOVE, "symbol": "SI=F"}])
    weekly, by_hand = account(WEEKLY), account(BY_HAND)
    assert weekly["portfolio"]["total_return"] == pytest.approx(by_hand["portfolio"]["total_return"])
    assert any("1. strateji haftalık mumla" in note for note in weekly["notes"])
    rows = answer(client, "compare", symbol="GC=F", strategies=[{"code": WEEKLY}, {"code": BY_HAND}, {"code": ABOVE}, {"code": HOURLY}])["rows"]
    returns = [row["metrics"]["total_return"] for row in rows if not row.get("error")]
    assert len(set(returns)) == 2 and "4 saatlik" in rows[-1]["error"]


@pytest.mark.parametrize("path, body", [
    ("batch", {"code": HOURLY, "universe": "Metaller"}),
    ("batch", {"code": ABOVE, "universe": "Metaller", "timeframe": "1h"}),
    ("portfolio", {"sleeves": [{"code": HOURLY, "symbol": "GC=F"}, {"code": ABOVE, "symbol": "SI=F"}]}),
])
def test_hourly_strategy_is_refused_instead_of_running_daily(client, path, body):
    refused = ask(client, path, **body)
    assert refused.status_code == 400 and "saatlik mumla" in refused.json()["detail"]


def test_refusal_is_told_before_the_test(client):
    layered = '# Mum: 1w\n@strateji(ad="A")\ndef k(f, g, p):\n    return [spot(1.0)]\n'
    for code, reason in ((HOURLY, "4 saatlik"), (layered, "Katmanlı"), (WEEKLY, None)):
        refused = answer(client, "support", code=code, section="capraz")["refused"]
        assert (refused is None) if reason is None else reason in refused


# --- Geleceği görmeme --------------------------------------------------------------------


def holiday_candles(seed=7, end="2024-09-30"):
    return daily_candles(seed, start="2024-01-01", end=end).drop(HOLIDAY_FRIDAYS)


def test_no_day_uses_a_later_day():
    """Her gün veri o günde kesilir: o günün pozisyonu bütün veriyle hesaplananla aynıdır, tatille kısalan haftada da."""
    prices = holiday_candles()
    rule = '@strateji(ad="K")\ndef k(f, g, p):\n    ust = f.close > f.close.shift(1)\n    return ust, ~ust\n'
    frames = {f"AAPL|{day:%Y-%m-%d}": prices.loc[:day] for day in prices.index[20:]}
    run = partial(run_strategy_code_many, lookahead_symbols=0)
    cut = bars.weekly_runner(run, live=True)(rule, frames)["positions"]
    whole = bars.weekly_runner(run, live=True)(rule, {"AAPL": prices})["positions"]["AAPL"]
    assert whole.diff().abs().sum() > 10
    assert [held.iloc[-1] for held in cut.values()] == list(whole.iloc[20:])


def test_test_decides_only_on_the_last_trading_day_of_the_week():
    prices = holiday_candles()
    rule = '@strateji(ad="K")\ndef k(f, g, p):\n    ust = f.close > f.close.shift(1)\n    return ust, ~ust\n'
    held = bars.weekly_single(run_strategy_code)(rule, prices)["positions"]
    changed = held.index[held.diff().abs() > 0]
    week = prices.index.to_period("W")
    last_days = prices.index[~week.duplicated(keep="last")]
    assert len(changed) > 10 and set(changed) <= set(last_days)
    altered = prices.copy()
    altered.loc["2024-06-10":] *= 3.0  # sonrası değişince önceki kararlar değişmez
    again = bars.weekly_single(run_strategy_code)(rule, altered)["positions"]
    pd.testing.assert_series_equal(held[:"2024-06-09"], again[:"2024-06-09"])


# --- Kâğıt takip ve alarm ------------------------------------------------------------------


@pytest.fixture
def live(tmp_path):
    clock = {"now": datetime(2024, 3, 4, 12, tzinfo=UTC)}
    prices = holiday_candles()
    app = create_app(source=lambda ticker, start, end: prices[prices.index <= pd.Timestamp(clock["now"].date())],
                     store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite", paper_clock=lambda: clock["now"])
    made = TestClient(app, base_url=BASE)
    made.clock, made.prices = clock, prices
    return made


UP = '# Mum: 1w\n@strateji(ad="Haftalık yön")\ndef k(f, g, p):\n    ust = f.close > f.close.shift(1)\n    return ust, ~ust\n'


def test_paper_record_of_a_weekly_strategy_matches_its_backtest(live):
    saved = saved_strategies.save_strategy(UP)
    started = live.post("/api/paper", json={"strategy": saved["file"], "symbol": "AAPL"}, headers=OWN)
    assert started.status_code == 200, started.text
    live.clock["now"] = datetime(2024, 9, 30, 23, tzinfo=UTC)
    tracking = paper.get_tracking(started.json()["id"])
    runner = bars.tracking_runner(partial(run_strategy_code_many, lookahead_symbols=0, orders=True))
    paper.record_tracking(tracking, lambda symbol: live.prices, runner, now=live.clock["now"], budget=500)
    detail = paper.compare(tracking, lambda symbol: live.prices, runner)
    assert detail["days"] > 100 and len(detail["trades"]) > 5
    assert detail["mismatch_days"] == 0
    rows = paper.read_journal(tracking["id"])
    changed = pd.to_datetime(rows["date"][rows["position"].diff().abs() > 0])
    assert set(changed.dt.dayofweek) <= {0, 4}  # cuma ya da tatilden sonraki pazartesi


def test_hourly_or_ordered_strategy_is_not_tracked(live):
    hourly = saved_strategies.save_strategy(HOURLY)["file"]
    ordered = saved_strategies.save_strategy(
        '# Mum: 1w\n@strateji(ad="Emirli")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0, emir(stop=5)\n')["file"]
    for file, reason in ((hourly, "4 saatlik"), (ordered, "emir")):
        for path, body in (("paper", {}), ("alarms", {"kind": "strateji"})):
            refused = live.post(f"/api/{path}", json={"strategy": file, "symbol": "AAPL", **body}, headers=OWN)
            assert refused.status_code == 400 and reason in refused.json()["detail"], refused.text


def test_alarm_checked_every_day_rings_for_every_weekly_change():
    """Tatille kısalan haftanın değişimi kaybolmaz: karar ertesi işlem gününde belli olur, alarm o gün çalar."""
    prices = holiday_candles()
    run = bars.weekly_single(run_strategy_code, live=True)
    whole = run(UP, prices, live=True)["positions"]
    wanted = [f"{day:%Y-%m-%d}" for day in whole.index[whole.diff().abs() > 0] if day >= pd.Timestamp("2024-03-01")]
    assert {"2024-04-01", "2024-05-13", "2024-07-08"} & set(wanted)
    alarm = alarms.add_alarm({"kind": "strateji", "symbol": "AAPL", "strategy": "haftalik-yon", "strategy_name": "Haftalık yön"}, now=datetime(2024, 2, 29, tzinfo=UTC))
    rung = []
    for day in prices.loc["2024-03-01":].index:
        seen = prices.loc[:day]
        current = next(a for a in alarms.list_alarms() if a["id"] == alarm["id"])
        found = alarms.trigger_dates(current, seen, bars.weekly_single(_quick, live=True)(UP, seen)["positions"])
        alarms.record_check(alarm["id"], f"{day:%Y-%m-%d}", found)
        rung += found
    assert rung == wanted


def _quick(code, prices, **options):
    """Aynı kural, alt süreç açmadan (her gün için ayrı çalışır)."""
    up = (prices["close"] > prices["close"].shift(1)).astype(float)
    return {"positions": up, "fresh": None}


def test_weekly_record_waits_for_the_index_close_of_its_own_week():
    """Endeksin cuma kapanışı gelmeden cuma kararı yazılmaz: yazılan gün sonradan düzelmez."""
    weeks = bars.weekly_bars(daily_candles(1, start="2024-01-01", end="2024-06-28"))
    weeks.attrs.update(symbol="THYAO.IS", timeframe="1w")
    index = daily_candles(2, start="2024-01-01", end="2024-06-28")
    with relative.use_loader(StrictLoader({"XU100.IS": index}, fresh=True, own_bars=True)):
        assert np.isfinite(relative.aligned_close(weeks, "XU100.IS", "BIST 100").iloc[-1])
    with relative.use_loader(StrictLoader({"XU100.IS": index.iloc[:-1]}, fresh=True, own_bars=True)):
        with pytest.raises(ValueError, match="28.06.2024"):
            relative.aligned_close(weeks, "XU100.IS", "BIST 100")


def test_holiday_of_another_market_at_the_end_of_the_week_does_not_block_the_record():
    """S&P 500 cuma tatildi: sonraki günü gelince kripto stratejisi perşembe kapanışıyla karar verir, bir hafta beklemez."""
    days = pd.date_range("2024-01-01", "2024-03-31", name="date")
    weeks = bars.weekly_bars(daily_candles(1, start="2024-01-01", end="2024-03-31").reindex(days).ffill())
    weeks.attrs.update(symbol="BTCUSDT", timeframe="1w")
    foreign = daily_candles(2, start="2024-01-01", end="2024-04-01").drop(pd.Timestamp("2024-03-29"))
    code = "goreli_guc"

    def last(read):
        closes = companions.collect(code, ["BTCUSDT"], weeks.index[-1], read)
        with relative.use_loader(StrictLoader(closes, fresh=True, own_bars=True)):
            return relative.aligned_close(weeks, "^GSPC", "S&P 500").iloc[-1]

    assert last(lambda ticker: foreign) == foreign["close"]["2024-03-28"]
    with pytest.raises(ValueError, match="29.03.2024"):
        last(lambda ticker: foreign.iloc[:-1])


def test_short_first_week_of_a_new_symbol_does_not_end_the_next_week_early():
    days = pd.bdate_range("2024-03-25", "2024-04-04").drop(pd.Timestamp("2024-03-29"))
    prices = daily_candles(1, start="2024-03-25", end="2024-04-04").loc[days]
    assert list(bars.weekly_bars(prices).index) == [pd.Timestamp("2024-03-28")]
