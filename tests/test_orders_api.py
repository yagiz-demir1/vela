"""G-1411, G-1412: gün içi emirler uygulamada: kodda `emir(...)` ve Risk penceresi; tek test, araştırma, parametre arama, toplu.

Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.orders import emir, prepared_orders
from vela.strategies.sandbox import run_strategy_code
from vela.ui import saved_strategies, watchlists
from vela.web.app import create_app
from vela.web.assumptions import Assumptions
from vela.web.order_measure import IN_CODE_AND_WINDOW, order_steps
from vela.web.risk_settings import RiskSettings

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
TREND = '@strateji(ad="Trend", parametreler={"s": 5.0})\ndef t(f, g, p):\n    ust = f.close > g.sma(20)\n    return ust, ~ust'
STOPPED = TREND + ", emir(stop=p.s, kar_al=8)\n"
PLAIN = TREND + "\n"
ALWAYS = '@strateji(ad="Hep")\ndef t(f, g, p):\n    return g.sma(20) > 0, None, emir(stop=5)\n'


def frame(ticker):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.018, len(INDEX))))
    opens = np.concatenate([[100.0], close[:-1]]) * (1 + rng.normal(0, 0.006, len(INDEX)))
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.006,
                         "low": np.minimum(opens, close) * 0.994, "close": close, "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    return TestClient(create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "d",
                                 results_db=tmp_path / "s.sqlite"), base_url=BASE)


def single(client, code=STOPPED, **body):
    return client.post("/api/strategy/test", headers=OWN, json={"symbol": "AAPL", "code": code, "cost_bps": 5, **body})


def result_of(client, code=STOPPED, **body):
    answer = single(client, code, **body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def batch(client, code=STOPPED, **body):
    answer = client.post("/api/strategy/batch", headers=OWN, json={"code": code, "universe": "İkili", "cost_bps": 5, **body})
    assert answer.status_code == 200, answer.text
    return answer.json()


def research(client, **body):
    started = client.post("/api/research/start", headers=OWN, json={
        "symbols": ["AAPL"], "source": "kendi", "code": STOPPED, "cost_bps": 5, **body})
    assert started.status_code == 200, started.text
    for _ in range(900):
        data = client.get(f"/api/research/{started.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            return data["candidates"]
        time.sleep(0.05)
    raise AssertionError("araştırma bitmedi")


@pytest.fixture
def pair(client):
    watchlists.save_watchlist("İkili", ["AAPL", "MSFT"])


def test_single_stop_in_code_matches_a_hand_calculation(client):
    data = result_of(client, ALWAYS)
    prices = frame("AAPL").loc[:"2021-12-31"]
    entry = prices["close"].iloc[19]  # 20 günlük ortalamanın ilk günü
    level = 0.95 * entry
    day = prices.index[(prices["low"] <= level) & (prices.index > prices.index[19])][0]
    price = min(level, prices.at[day, "open"])
    assert len(data["trades"]) == 1  # koşul hep doğru: çıkıştan sonra yeni sinyal gelmez
    trade = data["trades"][0]
    assert trade["neden"] == "zarar kes" and trade["cikis_tarihi"] == day.date().isoformat()
    assert trade["cikis_fiyati"] == pytest.approx(price)
    assert data["metrics"]["total_return"] == pytest.approx(price / entry * (1 - 0.0005) ** 2 - 1)
    assert data["orders"]["stops"] == 1


def test_window_orders_equal_the_same_orders_in_code(client):
    code = result_of(client, params={"s": 5.0})
    window = result_of(client, PLAIN, risk={"stop_pct": 5, "take_pct": 8, "stop_fill": "intraday"})
    assert window["metrics"] == code["metrics"] and window["trades"] == code["trades"]
    assert window["orders"] == code["orders"] and code["risk"] is None
    assert window["risk"]["stops"] == code["orders"]["stops"] > 0
    assert window["risk"]["without"]["total_return"] == pytest.approx(result_of(client, PLAIN)["metrics"]["total_return"])


def test_unknown_order_of_a_day_is_shown_with_the_better_result(client):
    data = result_of(client, TREND + ", emir(stop=1, kar_al=1)\n")
    assert data["orders"]["unclear"] > 0
    assert data["orders"]["best_return"] > data["metrics"]["total_return"]
    assert any("Sırası bilinmeyen" in note for note in data["notes"])


def test_results_without_orders_stay_as_they_were(client):
    plain = result_of(client, PLAIN)
    assert plain["orders"] is None and "neden" not in plain["trades"][0]
    closing = result_of(client, PLAIN, risk={"stop_pct": 2})
    assert closing["orders"] is None and closing["risk"]["stops"] > 0
    assert not any("gün içinde gerçekleşti" in note for note in closing["notes"])


def test_orders_fill_with_the_other_trade_times(client):
    later = result_of(client, assumptions={"execution": "next_open"})
    opened = {row["giris_tarihi"]: row["giris_fiyati"] for row in later["trades"]}
    prices = frame("AAPL")
    assert all(price == pytest.approx(prices.at[pd.Timestamp(day), "open"]) for day, price in opened.items())
    morning = result_of(client, '@strateji(ad="Sabah", zaman="gun_ici")\ndef s(f, g, p):\n'
                             '    return f.open < f.dun.close, emir(stop=1)\n')
    assert {row["neden"] for row in morning["trades"]} == {"zarar kes", "gün sonu"}
    assert all(row["gun"] == 0 for row in morning["trades"])


def test_code_and_window_orders_together_are_refused(client, pair):
    answer = single(client, risk={"take_pct": 5})
    assert answer.status_code == 400 and answer.json()["detail"] == IN_CODE_AND_WINDOW
    many = client.post("/api/strategy/batch", headers=OWN, json={"code": STOPPED, "universe": "İkili", "risk": {"trail_pct": 5}})
    assert many.status_code == 400 and many.json()["detail"] == IN_CODE_AND_WINDOW


def test_workshop_equals_the_single_test_and_opens_its_final(client):
    candidate = research(client)[0]
    assert candidate["error"] is None, candidate["error"]
    found, alone = candidate["result"], result_of(client)
    assert found["metrics"]["total_return"] == pytest.approx(alone["metrics"]["total_return"])
    assert found["metrics"]["max_drawdown"] == pytest.approx(alone["metrics"]["max_drawdown"])
    assert found["metrics"]["trades"] == alone["metrics"]["trades"]
    assert {key: found["orders"][key] for key in ("stops", "takes", "unclear")} == {
        key: alone["orders"][key] for key in ("stops", "takes", "unclear")}
    held = found["details"]["symbols"][0]
    assert 0 < held["exposure"] < 1 and held["days_held"] <= len(frame("AAPL").loc[:"2021-12-31"])
    assert any("Emirler gün içinde" in note for note in found["notes"])
    final = client.post(f"/api/research/candidates/{candidate['id']}/final", headers=OWN)
    assert final.status_code == 200, final.text
    assert final.json()["first_date"] >= "2022-01-01" and final.json()["orders"]


def test_param_search_changes_the_stop(client):
    rows = research(client, source="parametre", ranges={"s": {"start": 2, "stop": 6, "step": 2}})
    assert [row["error"] for row in rows] == [None] * 3
    stops = {row["result"]["params"]["s"]: row["result"]["orders"]["stops"] for row in rows}
    assert stops[2] > stops[4] > stops[6]


def test_batch_rows_equal_single_tests(client, pair):
    data = batch(client)
    rows = {row["symbol"]: row for row in data["rows"]}
    for symbol in ("AAPL", "MSFT"):
        alone = result_of(client, symbol=symbol)
        assert rows[symbol]["total_return"] == pytest.approx(alone["metrics"]["total_return"])
        assert rows[symbol]["trades"] == alone["metrics"]["trades"]
        for key in ("sortino", "profit_factor", "hit_rate", "avg_worst", "avg_best"):  # G-1460
            assert rows[symbol][key] == pytest.approx(alone["metrics"][key]), key
    assert data["orders"]["stops"] > 0 and any("Emirler gün içinde" in note for note in data["notes"])
    window = batch(client, PLAIN, risk={"stop_pct": 5, "take_pct": 8, "stop_fill": "intraday"})
    assert window["rows"] == data["rows"] and window["summary"] == data["summary"]
    assert window["risk"]["stops"] == data["orders"]["stops"]
    assert batch(client, PLAIN)["orders"] is None


def test_workshop_list_equals_the_batch_portfolio(client, pair):
    found = research(client, symbols=["AAPL", "MSFT"])[0]["result"]
    portfolio = batch(client)["summary"]["portfolio"]
    assert found["metrics"]["total_return"] == pytest.approx(portfolio["total_return"])


def test_drawdown_limit_stops_the_portfolio_and_keeps_code_orders_in_the_comparison(client, pair):
    free = batch(client)["summary"]["portfolio"]
    limited = batch(client, risk={"max_drawdown_pct": 5})
    assert limited["risk"]["halted"] is not None
    assert limited["summary"]["portfolio"]["max_drawdown"] > free["max_drawdown"]
    assert limited["risk"]["without"]["total_return"] == pytest.approx(free["total_return"])
    alone = result_of(client, risk={"max_drawdown_pct": 5})
    assert alone["risk"]["halted"] is not None
    assert alone["risk"]["without"]["total_return"] == pytest.approx(result_of(client)["metrics"]["total_return"])


def test_mix_paper_and_alarm_accept_orders_and_the_rest_still_refuse(client):
    """G-1450…1452: karma, sanal portföy ve alarm artık emirleri çalıştırıyor (önceden üçü de reddediyordu); bunu açıkça
    istemeyen bölüm hâlâ sessizce yanlış ölçmek yerine nedeniyle reddeder. Risk penceresindeki emirler de karmada geçerli."""
    saved = saved_strategies.save_strategy(STOPPED)["file"]
    paper = client.post("/api/paper", headers=OWN, json={"strategy": saved, "symbol": "AAPL"})
    alarm = client.post("/api/alarms", headers=OWN, json={"kind": "strateji", "symbol": "AAPL", "strategy": saved})
    mix = client.post("/api/strategy/portfolio", headers=OWN, json={
        "sleeves": [{"code": STOPPED, "symbol": "AAPL", "weight": 50}, {"code": PLAIN, "symbol": "MSFT", "weight": 50}]})
    window = client.post("/api/strategy/portfolio", headers=OWN, json={
        "sleeves": [{"code": PLAIN, "symbol": "AAPL", "weight": 50}, {"code": PLAIN, "symbol": "MSFT", "weight": 50}],
        "risk": {"take_pct": 5}})
    for answer in (paper, alarm, mix, window):
        assert answer.status_code == 200, answer.text
    assert mix.json()["orders"]["trades"] > 0 and window.json()["orders"]["takes"] > 0
    with pytest.raises(ValueError, match="gün içi emir"):
        run_strategy_code(STOPPED, frame("AAPL"))


@pytest.mark.parametrize("ending, message", [
    ("return ust, None", "Çıkış"),
    ("return ust, None, emir(limit=1)", "stop, kar_al ya da takip"),
    ("return ust, ~ust, emir(stop=f.close.shift(-1) / f.close)", "gelecek"),
    ("return emir(stop=5)", "tek başına"),
])
def test_wrong_code_is_explained_or_flagged(client, ending, message):
    code = '@strateji(ad="Yanlış")\ndef t(f, g, p):\n    ust = f.close > g.sma(20)\n    ' + ending + "\n"
    answer = single(client, code)
    if message == "gelecek":
        assert answer.status_code == 400 or answer.json()["lookahead"], answer.text
    else:
        assert answer.status_code == 400 and message in answer.json()["detail"], answer.text


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_idle_cash_earns_interest_the_same_way_everywhere(client, pair, execution):
    (Path(os.environ["VELA_FAIZ_DIR"]) / "USD.csv").write_text("date,annual_pct\n2010-01-01,6\n", encoding="utf-8")
    choice = {"cash": "rate", "execution": execution}
    alone, found = result_of(client, assumptions=choice), research(client, assumptions=choice)[0]["result"]
    row = next(row for row in batch(client, assumptions=choice)["rows"] if row["symbol"] == "AAPL")
    assert alone["metrics"]["total_return"] > result_of(client, assumptions={**choice, "cash": "none"})["metrics"]["total_return"]
    for other in (found["metrics"], row):
        assert other["total_return"] == pytest.approx(alone["metrics"]["total_return"])
        assert other["sharpe"] == pytest.approx(alone["metrics"]["sharpe"])
    assert found["alt"]["cash"] == "none" and found["alt"]["metrics"]["total_return"] < found["metrics"]["total_return"]


@pytest.mark.parametrize("extra", [{}, {"assumptions": {"execution": "next_open"}},
                                   {"code": TREND + ", emir(takip=4, limit=0.5, kar_al=6)\n"}])
def test_trade_returns_multiply_to_the_total_and_keep_their_extremes(client, extra):  # G-1420 ile birlikte
    data = result_of(client, **extra)
    net = np.array([row["net_getiri"] for row in data["trades"]])
    assert np.prod(1 + net) - 1 == pytest.approx(data["metrics"]["total_return"], abs=1e-3)
    assert data["metrics"]["profit_factor"] == pytest.approx(net[net > 0].sum() / -net[net < 0].sum())
    prices = frame("AAPL")
    for row in data["trades"]:
        assert row["en_kotu"] <= min(row["getiri"], 0) + 1e-12 and row["en_iyi"] >= max(row["getiri"], 0) - 1e-12
        if row["neden"] == "zarar kes" and prices.at[pd.Timestamp(row["cikis_tarihi"]), "open"] > row["cikis_fiyati"]:
            assert row["en_kotu"] == pytest.approx(row["getiri"])  # stoptan sonraki düşüş sayılmaz
        if row["neden"] == "kâr al":
            assert row["en_iyi"] == pytest.approx(row["getiri"])


def test_extremes_of_partial_days_count_only_what_was_surely_seen():
    index = pd.bdate_range("2024-01-01", periods=5, name="date")
    prices = pd.DataFrame([(100, 101, 99, 100), (101, 109, 95, 103), (104, 106, 102, 105), (103, 130, 90, 91), (90, 92, 85, 90)],
                          index=index, columns=["open", "high", "low", "close"], dtype=float).assign(volume=1.0)
    signal = pd.Series(1.0, index=index)

    def extremes(**orders):
        steps = order_steps(prices, prices["close"], signal, "AAPL", prepared_orders(emir(**orders), index), None, "kapanis",
                            Assumptions(), prices)
        row = steps.trades(prices).iloc[0]
        return row["neden"], row["en_kotu"], row["en_iyi"]

    # Limitle 98'den alış: o günün en düşüğü (95) sonradan görüldü, en yükseği (109) önce de olabilir. 4. gün stop 93,1:
    # o günün en yükseği (130) stoptan sonra da olabilir.
    assert extremes(limit=2, stop=5) == ("zarar kes", pytest.approx(93.1 / 98 - 1), pytest.approx(106 / 98 - 1))
    # Kapanıştan alış, stop 92: 95 ve 109 bütün gün taşınan günden
    assert extremes(stop=8) == ("zarar kes", pytest.approx(-0.08), pytest.approx(0.09))


@pytest.mark.parametrize("symbol", ["AAPL", "THYAO.IS"])
@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_an_order_that_never_fires_changes_nothing(client, symbol, execution):
    """Oynaklık hedefi ve tavan/taban emirli yolda da emirsiz yoldaki gibi uygulanır; toplu testte karşılaştırma aynı fiyattan."""
    choice = {"symbol": symbol, "assumptions": {"execution": execution, "limits": "market"}}
    plain = result_of(client, PLAIN, risk={"vol_target_pct": 20}, **choice)
    never = result_of(client, PLAIN, risk={"vol_target_pct": 20, "take_pct": 1000}, **choice)
    assert plain["risk"]["avg_size"] < 1
    assert never["metrics"]["total_return"] == pytest.approx(plain["metrics"]["total_return"])
    watchlists.save_watchlist("İkili", [symbol, "MSFT"])
    row = batch(client, PLAIN, risk={"take_pct": 1000}, assumptions=choice["assumptions"])
    assert row["risk"]["without"]["total_return"] == pytest.approx(row["summary"]["portfolio"]["total_return"])


def test_rules_of_the_window_do_not_see_the_rest_of_the_day_at_the_open():
    history = frame("AAPL").iloc[:80]
    day = history.index[60]
    jump = history.copy()
    jump.loc[day, ["high", "low", "close"]] = history.loc[day, "open"] * np.array([1.3, 0.99, 1.2])
    risk = RiskSettings(stop_atr=1, stop_fill="intraday", risk_pct=1, vol_target_pct=15)
    signal = pd.Series(np.where(history.index == day, 1.0, 0.0), index=history.index)
    sizes = [order_steps(prices, prices["close"], signal, "AAPL", risk.orders(prices, at_open=True), None, "acilis", Assumptions(),
                         prices, risk).run.sizes for prices in (history, jump)]
    assert sizes[0] == pytest.approx(sizes[1]) and sizes[0]


def test_close_outside_the_days_range_is_read_with_a_widened_range(tmp_path, monkeypatch):
    # G-1590: eski vadeli ve kur verisinde kapanış günün aralığının dışında olabiliyor; emirler genişletilmiş aralığı görür.
    def broken(ticker, start, end):
        df = frame(ticker).copy()
        df.iloc[50, df.columns.get_loc("high")] = df["close"].iloc[50] * 0.99
        df.iloc[50, df.columns.get_loc("low")] = df["close"].iloc[50] * 0.97
        return df[(df.index >= start) & (df.index < end)]

    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))
    app = TestClient(create_app(source=broken, store_root=str(tmp_path / "depo"), results_db=str(tmp_path / "s.sqlite")),
                     base_url="http://127.0.0.1")
    candles = app.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).json()
    candles = candles["candles"] if isinstance(candles, dict) else candles
    assert len(candles) > 50 and all(c["low"] <= min(c["open"], c["close"]) and max(c["open"], c["close"]) <= c["high"] for c in candles)
