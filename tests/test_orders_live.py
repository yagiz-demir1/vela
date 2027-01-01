"""G-1451, G-1452: gün içi emirler sanal portföyde ve alarmlarda. Günlük veriyle bilinebilen, bilinebildiği gün yazılır.

Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.orders import emir, prepared_orders, run_orders
from vela.forward import paper
from vela.forward.scorecard import paper_lines
from vela.strategies.python_strategy import compile_strategy
from vela.ui import alarms, saved_strategies
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2026-08-03", "2026-12-07", name="date")
CODE = ('@strateji(ad="Dalga")\ndef d(f, g, p):\n    ust = f.close > g.sma(5)\n    return ust, ~ust, emir(stop=2, kar_al=4{})\n')
STOP, LIMIT = CODE.format(""), CODE.format(", limit=1, limit_gun=3")
COST = 0.0005


def frame(ticker="AAPL", end=None):
    rng = np.random.default_rng(5)
    close = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.018, len(INDEX))))
    opens = np.concatenate([[100.0], close[:-1]]) * (1 + rng.normal(0, 0.006, len(INDEX)))
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.01, "low": np.minimum(opens, close) * 0.99,
                         "close": close, "volume": 1000.0}, index=INDEX).loc[:end]


def runner(code, frames, **kwargs):
    done = {key: compile_strategy(code).outcome(prices) for key, prices in frames.items()}
    return {"positions": {key: item.positions for key, item in done.items()}, "errors": {},
            "orders": {key: item.orders for key, item in done.items() if item.orders is not None} or None,
            "fresh": {key: item.fresh for key, item in done.items()}}


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def track(code=STOP, created="2026-09-01 12:00", file="s"):
    return paper.add_tracking(strategy_file=file, name="S", code=code, symbols=["AAPL"], source="AAPL", now=utc(created))


def record(tracking, now, prices=frame):
    result = paper.record_tracking(tracking, lambda s: prices(s), runner, now=utc(now))
    assert result["errors"] == {}
    return result


def simple_run(code, first, last="2026-12-07"):
    """Tek testin yaptığı: emirler `first` gününden, sonraki bütün veriyi bilerek."""
    prices = frame().loc[:last]
    done = compile_strategy(code).outcome(prices)
    window = prices.loc[first:]
    orders = prepared_orders(emir(stop=2, kar_al=4, **({"limit": 1, "limit_gun": 3} if "limit" in code else {})), window.index)
    return run_orders(window, done.positions.loc[first:], orders, fresh=done.fresh, history=prices)


@pytest.mark.parametrize("code", [STOP, LIMIT])
def test_paper_recorded_day_by_day_equals_the_backtest_from_the_same_day(code):
    tracking = track(code)
    for day in INDEX[INDEX >= "2026-09-01"]:  # her akşam bir kontrol: o gün o güne kadarki veriyle yazılır
        record(tracking, f"{day.date()} 23:00", lambda s, day=day: frame(s, day))
    run = simple_run(code, "2026-09-01")
    steps = 1 + run.positions.shift(1).fillna(0) * run.steps["close"].pct_change().fillna(0)
    expected = np.prod(steps * (1 - COST * run.positions.diff().abs().fillna(run.positions.iloc[0]))) - 1
    item = paper.summary(tracking)
    from vela.engine.market_rules import trade_cost_bps
    assert trade_cost_bps("AAPL") == pytest.approx(COST * 10_000)
    assert item["paper_return"] == pytest.approx(expected)
    reasons = [trade["reason"] for trade in paper.trades(paper.read_journal(tracking["id"]))]
    assert reasons.count("zarar kes") == run.count("zarar kes") > 0
    assert reasons.count("kâr al") == run.count("kâr al") > 0
    assert reasons.count("limit") == run.filled and (run.filled > 0) == ("limit" in code)
    detail = paper.compare(tracking, lambda s: frame(s), runner)
    assert detail["mismatch_days"] == 0 and detail["backtest_return"] == pytest.approx(item["paper_return"])
    line = paper_lines([tracking], paper.read_journal())[0]
    assert line["strat_return"] == pytest.approx(item["paper_return"])


def test_stop_fills_at_its_level_and_is_listed_with_its_price():
    tracking = track()
    record(tracking, "2026-12-07 23:00")
    run = simple_run(STOP, "2026-09-01")
    stops = [price for price, reason in zip(run.exit_prices, run.reasons) if reason == "zarar kes"]
    listed = [trade for trade in paper.trades(paper.read_journal(tracking["id"])) if trade["reason"] == "zarar kes"]
    assert [trade["price"] for trade in reversed(listed)] == pytest.approx(stops)
    assert all(trade["from"] == 1 and trade["to"] == 0 for trade in listed)


def test_revised_history_does_not_invent_a_fill():
    """Kayıtta pozisyon varken yeni veri stopun dün çalıştığını söylüyorsa çıkış bugünün kapanışındadır; fark görünür."""
    wide = STOP.replace("stop=2, kar_al=4", "stop=15, kar_al=25")  # sahte fiyatta kendiliğinden çalışmaz
    tracking, signal = track(wide), compile_strategy(wide).outcome(frame()).positions
    k = next(k for k in range(INDEX.get_loc("2026-09-02"), len(INDEX)) if signal.iloc[k - 1] == 0 and signal.iloc[k:k + 3].all())
    held, inside = INDEX[k], INDEX[k + 1]
    record(tracking, f"{inside.date()} 23:00", lambda s: frame(s, inside))
    after = INDEX[INDEX.get_loc(inside) + 1]
    revised = frame(end=after)
    revised.loc[inside, "low"] = revised.at[held, "close"] * 0.8
    record(tracking, f"{after.date()} 23:00", lambda s: revised)
    rows = paper.read_journal(tracking["id"])
    assert rows["position"].tolist()[-2:] == [1.0, 0.0] and rows["fills"].iloc[-1] == ""
    detail = paper.compare(tracking, lambda s: revised, runner)
    assert detail["mismatch_days"] >= 1 and detail["mismatches"][-1]["backtest_fills"] == ["zarar kes"]


def test_restarted_tracking_begins_its_orders_again():
    tracking = track()
    record(tracking, "2026-10-01 23:00")
    paper.set_active(tracking["id"], False, now=utc("2026-10-02 08:00"))
    tracking = paper.set_active(tracking["id"], True, now=utc("2026-11-02 12:00"))
    record(tracking, "2026-12-07 23:00")
    detail = paper.compare(tracking, lambda s: frame(s), runner)
    assert detail["mismatch_days"] == 0 and detail["backtest_return"] == pytest.approx(detail["paper_return"])
    first = paper.read_journal(tracking["id"]).query("date >= '2026-11-02'").iloc[0]
    assert first["fills"] == "" and first["position"] == simple_run(STOP, "2026-11-02").positions.iloc[0]


def test_old_journal_gets_the_new_column_and_keeps_its_rows():
    plain = track(CODE.replace(", emir(stop=2, kar_al=4{})", ""), file="sade")
    record(plain, "2026-10-01 23:00")
    before = paper.summary(plain)
    path = paper._journal_path()
    old = "".join(line.rsplit(",", 1)[0] + "\n" for line in path.read_text(encoding="utf-8").splitlines())
    path.write_text(old, encoding="utf-8")  # eski sürümün yazdığı dosya
    assert paper.summary(plain) == before
    tracking = track(created="2026-10-01 12:00")
    record(tracking, "2026-12-07 23:00")
    text = path.read_text(encoding="utf-8")
    assert text.startswith(",".join(paper.COLUMNS) + "\n") and old.split("\n", 1)[1] in text
    assert paper.summary(plain) == before
    assert paper.read_journal(tracking["id"])["fills"].ne("").any()


def test_pause_between_two_closes_keeps_the_stop_of_the_open_position():
    """İki kapanış arasında durdurulup açılan takipte gün atlanmaz: eski pozisyonun stopu o gün de geçerlidir."""
    tracking, run = track(), simple_run(STOP, "2026-09-01")
    entry, day = next((entry, left) for entry, left, reason in zip(run.entry_days, run.exit_days, run.reasons)
                      if reason == "zarar kes" and left > entry)
    before = INDEX[INDEX.get_loc(day) - 1]
    record(tracking, f"{before.date()} 23:00", lambda s: frame(s, before))
    paper.set_active(tracking["id"], False, now=utc(f"{day.date()} 08:00"))
    tracking = paper.set_active(tracking["id"], True, now=utc(f"{day.date()} 08:05"))
    record(tracking, "2026-12-07 23:00")
    rows = paper.read_journal(tracking["id"])
    assert "zarar kes" in rows.loc[rows["date"] == f"{day.date()}", "fills"].iloc[0]
    assert rows["position"].tolist() == run.positions.groupby(run.positions.index.normalize()).last().tolist()
    detail = paper.compare(tracking, lambda s: frame(s), runner)
    assert detail["mismatch_days"] == 0 and detail["backtest_return"] == pytest.approx(detail["paper_return"])


# --- alarmlar ---


def test_alarm_tells_levels_at_the_signal_and_the_fill_after_the_close():
    index = pd.bdate_range("2026-11-02", periods=6, name="date")
    prices = pd.DataFrame([(100, 101, 99, 100), (100, 101, 99.5, 100), (100, 100, 98, 99), (99, 100, 98, 99), (98, 98, 90, 91),
                           (91, 92, 90, 91)], index=index, columns=["open", "high", "low", "close"], dtype=float).assign(volume=1.0)
    signal = pd.Series([0, 1, 1, 1, 1, 1.0], index=index)
    limit = alarms.strategy_events(prices, signal, prepared_orders(emir(limit=1, stop=5, kar_al=10), index), None, "AAPL")
    assert limit == {
        "2026-11-03": "limitli alım emri 99,00 · 5 işlem günü bekler · dolarsa zarar kes 94,05 · dolarsa kâr al 108,90",
        "2026-11-04": "limitli alım doldu 99,00 · zarar kes 94,05 · kâr al 108,90",
        "2026-11-06": "zarar kes çalıştı 94,05"}
    trail = alarms.strategy_events(prices, signal, prepared_orders(emir(takip=2.5), index), None, "AAPL")
    assert trail["2026-11-03"] == "kapanışta alım 100,00 · takip eden stop %2,5"
    assert trail["2026-11-06"].startswith("takip eden stop çalıştı")
    gone = alarms.strategy_events(prices, signal.where(signal.index < index[2], 0.0),
                                  prepared_orders(emir(limit=3), index), None, "AAPL")
    assert gone["2026-11-04"] == "bekleyen limitli emir iptal"


@pytest.fixture
def client(tmp_path):
    day = {"end": "2026-10-30"}
    app = create_app(source=lambda ticker, start, end: frame(ticker, day["end"]), store_root=tmp_path / "d",
                     results_db=tmp_path / "s.sqlite")
    page = TestClient(app, base_url=BASE)
    page.day = day
    return page


def test_saved_order_strategy_rings_once_per_event_and_can_be_tracked(client):
    file = saved_strategies.save_strategy(STOP)["file"]
    made = client.post("/api/alarms", headers=OWN, json={"kind": "strateji", "symbol": "AAPL", "strategy": file,
                                                         "created": "2026-10-01"})
    assert made.status_code == 200, made.text
    checked = client.post("/api/alarms/check", headers=OWN).json()
    assert checked["errors"] == {} and checked["new_events"] > 0
    events = client.get("/api/alarms/events").json()
    done = compile_strategy(STOP).outcome(frame(end="2026-10-30"))
    expected = {day: text for day, text in alarms.strategy_events(frame(end="2026-10-30"), done.positions, done.orders, done.fresh, "AAPL").items()
                if day > "2026-10-01"}
    assert {event["date"]: event["text"] for event in events} == {
        day: f"AAPL: Dalga stratejisi · {text}" for day, text in expected.items()}
    assert any("çalıştı" in event["text"] for event in events)
    assert client.post("/api/alarms/check", headers=OWN).json()["new_events"] == 0
    started = client.post("/api/paper", headers=OWN, json={"strategy": file, "symbol": "AAPL"})
    assert started.status_code == 200, started.text
    assert client.get(f"/api/paper/{started.json()['id']}").json()["order_note"]


def test_alarm_does_not_announce_a_short_that_cannot_be_opened(client):
    """BIST'te açığa satılamayan hissede kısa sinyal nakittir: alarm da sanal portföy gibi açığa satış yazmaz."""
    code = STOP.replace('ad="Dalga"', 'ad="Dalga", yon="kisa"')
    file = saved_strategies.save_strategy(code)["file"]
    for symbol in ("THYAO.IS", "AAPL"):
        assert client.post("/api/alarms", headers=OWN, json={"kind": "strateji", "symbol": symbol, "strategy": file,
                                                             "created": "2026-09-01"}).status_code == 200
    assert client.post("/api/alarms/check", headers=OWN).json()["errors"] == {}
    texts = [event["text"] for event in client.get("/api/alarms/events?limit=200").json()]
    assert not any(text.startswith("THYAO") for text in texts)
    assert any("açığa satış" in text for text in texts if text.startswith("AAPL"))
