"""G-2279: çevrilen ve faizli ölçümde açığa satışın teminatı hissenin parasında durur; sonuç = yerel sonuç × kur."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.engine.orders import emir, prepared_orders
from vela.engine.portfolio import run_portfolio
from vela.metrics.trades import hit_rate, net_trade_returns, profit_factor, without_best_trades
from vela.research.evaluate import symbol_breakdown
from vela.ui import watchlists
from vela.ui.workshop import add_excursions, excursion_values, measured_bars, trade_list
from vela.web.app import create_app
from vela.web.assumptions import Assumptions
from vela.web.portfolio_api import pooled_profit_factor
from vela.web.portfolio_measure import evaluate_universe

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
DAYS = pd.bdate_range("2019-01-02", "2021-12-31", name="date")
N = len(DAYS)
RNG = np.random.default_rng(11)


def walk(seed: int, drift: float = 0.0, noise: float = 0.012) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(drift, noise, N)))


def days(values) -> pd.Series:
    return pd.Series(np.asarray(values, dtype=float), index=DAYS)


FX = days(walk(1, 0.0008, 0.008) / 10)
MOVE = FX / FX.shift(1).fillna(FX.iloc[0]) - 1
LOCAL_CASH = days(np.r_[0, np.full(N - 1, 0.0001)])
CASH = (1 + LOCAL_CASH) * (1 + MOVE) - 1
CLOSE, OTHER = days(walk(2)), days(walk(3))
OPEN = days(np.r_[CLOSE.iloc[0], CLOSE.to_numpy()[:-1]] * np.exp(RNG.normal(0, 0.005, N)))
POSITIONS = days(np.repeat(np.random.default_rng(4).choice([-1, -0.5, 0, 0.6, 1], N // 10 + 1), 10)[:N])
GROWN = FX / FX.iloc[0]


@pytest.mark.parametrize("futures", [True, False])
@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_single_symbol_result_is_the_local_result_times_the_rate(execution, futures):
    options = {"execution": execution, "cost_bps": 10, "borrow_bps": 50, "short_interest": futures}
    opens = (lambda rate: {"open_prices": OPEN * rate}) if execution == "next_open" else lambda rate: {}
    local = run_backtest(CLOSE, POSITIONS, cash_returns=LOCAL_CASH, **opens(1), **options)["equity"]
    measured = run_backtest(CLOSE * FX, POSITIONS, cash_returns=CASH, fx=FX, **opens(FX), **options)
    np.testing.assert_allclose(measured["equity"], local * GROWN, rtol=1e-9)
    np.testing.assert_allclose(measured["returns"].iloc[1:], measured["equity"].pct_change().iloc[1:], atol=1e-12)


@pytest.mark.parametrize("columns", [["A"], ["A", "B"]])
@pytest.mark.parametrize("futures", [(), ("A",)])
def test_portfolio_result_is_the_local_result_times_the_rate(columns, futures):
    closes = pd.DataFrame({"A": CLOSE, "B": OTHER})[columns]
    weights = pd.DataFrame({"A": POSITIONS, "B": -POSITIONS.shift(7).fillna(0)})[columns] / len(columns)
    table = pd.DataFrame({name: FX for name in columns})
    local = run_portfolio(closes, weights, cost_bps=10, cash_returns=LOCAL_CASH, short_interest=futures)["equity"]
    measured = run_portfolio(closes.mul(FX, axis=0), weights, cost_bps=10, cash_returns=CASH, short_interest=futures, fx=table)["equity"]
    np.testing.assert_allclose(measured, local * GROWN, rtol=1e-9)


def test_price_moving_only_with_the_rate_costs_no_rebalancing():
    flat = pd.DataFrame(100.0, index=DAYS, columns=["A", "B"])
    held = pd.DataFrame({"A": 0.25, "B": -0.75}, index=DAYS)
    table = pd.DataFrame({name: FX for name in held})
    earned = net_trade_returns(flat.mul(FX, axis=0), held, 0.01, fx=table)
    free = net_trade_returns(flat.mul(FX, axis=0), held, 0.0, fx=table)
    assert np.log1p(free) - np.log1p(earned) == pytest.approx([0.25 * 0.01, 0.75 * 0.01])  # yalnız giriş
    assert pooled_profit_factor(flat.mul(FX, axis=0), [held], 100, table) == pytest.approx(profit_factor(earned))


@pytest.mark.parametrize("cash", [0.0, 0.01])
def test_symbol_row_keeps_the_waiting_money_when_half_a_short_loses_more_than_it_has(cash):
    index = DAYS[:2]
    closes, rate = pd.DataFrame({"A": [100.0, 290.0]}, index), pd.Series([1.0, 2.0], index)
    held, idle = pd.Series([-0.5, 0.0], index), pd.Series([0.0, (1 + cash) * 2 - 1], index)
    [row] = symbol_breakdown(closes.mul(rate, axis=0), {"A": held}, cash=idle, fx=rate.to_frame("A"))
    assert 1 + row["strategy"] == pytest.approx(2 * (0.05 + 0.5 * cash))


def test_symbol_row_never_loses_more_than_everything():
    """Yerelde neredeyse her şeyini kaybeden açığa satışta eksi faiz sonucu −%100'ün altına indirmez."""
    index = DAYS[:2]
    closes, rate = pd.DataFrame({"A": [100.0, 299.9999]}, index), pd.Series([1.0, 2.0], index)
    idle = pd.Series([0.0, (1 - 0.001) * 2 - 1], index)
    [row] = symbol_breakdown(closes.mul(rate, axis=0), {"A": pd.Series([-0.5, 0.0], index)}, cash=idle, fx=rate.to_frame("A"))
    assert row["strategy"] == -1.0


@pytest.mark.parametrize("futures", [(), ("A",)])
def test_symbol_rows_are_the_local_rows_times_the_rate(futures):
    table = pd.DataFrame({"A": FX})
    [local] = symbol_breakdown(CLOSE.to_frame("A"), {"A": POSITIONS}, cash=LOCAL_CASH, short_interest=futures)
    [measured] = symbol_breakdown((CLOSE * FX).to_frame("A"), {"A": POSITIONS}, cash=CASH, short_interest=futures, fx=table)
    assert 1 + measured["strategy"] == pytest.approx((1 + local["strategy"]) * GROWN.iloc[-1])


def test_short_trade_earns_the_local_gain_times_the_rate():
    held = days(np.where((np.arange(N) >= 50) & (np.arange(N) < 200), -1.0, 0.0))
    expected = (2 - CLOSE.iloc[200] / CLOSE.iloc[50]) * FX.iloc[200] / FX.iloc[50] - 1
    closes, table = (CLOSE * FX).to_frame("A"), FX.to_frame("A")
    assert net_trade_returns(closes, held.to_frame("A"), fx=table) == pytest.approx([expected])
    assert hit_rate(CLOSE * FX, held, fx=FX) == float(expected > 0)
    bars = pd.DataFrame({"open": OPEN, "high": CLOSE * 1.01, "low": CLOSE * 0.99, "close": CLOSE})
    shown = measured_bars(bars, CLOSE * FX, fx=FX)
    [trade] = add_excursions(trade_list(shown, held), shown, held).to_dict("records")
    assert trade["getiri"] == pytest.approx(expected)
    inside = slice(51, 201)
    paths = [(2 - bars[key].iloc[inside] / CLOSE.iloc[50]) * FX.iloc[inside] / FX.iloc[50] - 1 for key in ("high", "low")]
    assert trade["en_kotu"] == pytest.approx(min(paths[0].min(), expected, 0))
    assert trade["en_iyi"] == pytest.approx(max(paths[1].max(), expected, 0))
    worst, best = excursion_values(shown, held)
    assert (worst[0], best[0]) == (trade["en_kotu"], trade["en_iyi"])


def test_best_trade_is_chosen_as_in_the_local_measure():
    closes, held = CLOSE.to_frame("A"), POSITIONS.clip(upper=0).to_frame("A")
    for futures in ((), ("A",)):
        local, _ = without_best_trades(closes, held, 1, cash=LOCAL_CASH, short_interest=futures)
        measured, _ = without_best_trades(closes.mul(FX, axis=0), held, 1, cash=CASH, short_interest=futures, fx=FX.to_frame("A"))
        pd.testing.assert_frame_equal(measured, local)


def test_result_without_interest_data_has_no_collateral_gain(monkeypatch):
    """Faiz dosyası okunamazsa boştaki para da kur farkı kazanmaz: sonuç faizsiz ölçümünkidir."""
    def broken(*args, **kwargs):
        raise ValueError("bozuk")
    frames, held = {"AAPL": frame("AAPL")}, {"AAPL": POSITIONS}
    plain = evaluate_universe(frames, held, 10, Assumptions(currency="TRY", cash="none"), frame)
    monkeypatch.setattr("vela.web.portfolio_measure.cash_series", broken)
    assert evaluate_universe(frames, held, 10, Assumptions(currency="TRY", cash="rate"), frame)["metrics"]["total_return"] == plain["metrics"]["total_return"]


def frame(ticker, start=None, end=None):
    close = {"USDTRY=X": FX, "AAPL": CLOSE, "MSFT": OTHER}[ticker].to_numpy()
    opens = np.r_[close[0], close[:-1]] * (1 if ticker == "USDTRY=X" else 1.002)
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.01, "low": np.minimum(opens, close) * 0.99,
                         "close": close, "volume": 1e6}, index=DAYS)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    watchlists.save_watchlist("İkili", ["AAPL", "MSFT"])
    return TestClient(create_app(source=frame, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite"), base_url=BASE)


SHORT = '@strateji(ad="Açığa", yon="kisa")\ndef s(f, g, p):\n    return f.close < g.sma(20), f.close > g.sma(20)\n'
STOPS = SHORT.replace("f.close > g.sma(20)", "f.close > g.sma(20), emir(stop=4, kar_al=5)")
AT_OPEN = '@strateji(ad="Açılış", yon="kisa", zaman="acilis")\ndef s(f, g, p):\n    return f.dun.close < f.dun.open, f.dun.close > f.dun.open\n'
GROWTH = FX.iloc[-1] / FX.iloc[0]


def post(client, path, currency, execution="close", **body):
    response = client.post(f"/api/strategy/{path}", headers=OWN, json={
        "cost_bps": 10, "assumptions": {"currency": currency, "execution": execution, "cash": "rate"}, **body})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(("code", "execution"), [(SHORT, "close"), (SHORT, "next_open"), (STOPS, "close"), (AT_OPEN, "close")])
def test_screen_test_is_the_local_test_times_the_rate(client, code, execution):
    local, lira = (post(client, "test", currency, execution, code=code, symbol="AAPL") for currency in ("local", "TRY"))
    assert 1 + lira["metrics"]["total_return"] == pytest.approx((1 + local["metrics"]["total_return"]) * GROWTH, rel=1e-6)
    shorts = [(here, there) for here, there in zip(local["trades"], lira["trades"]) if here["yon"] == "kisa" and here["cikis_tarihi"]]
    assert len(shorts) > 5
    for here, there in shorts:
        rate = FX[there["cikis_tarihi"]] / FX[there["giris_tarihi"]]
        assert 1 + there["getiri"] == pytest.approx((1 + here["getiri"]) * rate)
        assert 1 + there["net_getiri"] == pytest.approx((1 + here["net_getiri"]) * rate, rel=1e-6)
        assert there["en_kotu"] <= min(there["getiri"], 0) + 1e-12 and there["en_iyi"] >= max(there["getiri"], 0) - 1e-12
    assert 1 + lira["without_best"]["total_return"] == pytest.approx((1 + local["without_best"]["total_return"]) * GROWTH, rel=1e-6)


@pytest.mark.parametrize("code", [SHORT, STOPS])
def test_list_test_is_the_local_test_times_the_rate(client, code):
    local, lira = (post(client, "batch", currency, code=code, universe="İkili") for currency in ("local", "TRY"))
    assert [row["symbol"] for row in local["rows"]] == [row["symbol"] for row in lira["rows"]] and len(local["rows"]) == 2
    for here, there in zip(local["rows"], lira["rows"]):
        assert 1 + there["total_return"] == pytest.approx((1 + here["total_return"]) * GROWTH, rel=1e-6)
    here, there = local["summary"]["portfolio"], lira["summary"]["portfolio"]
    assert 1 + there["total_return"] == pytest.approx((1 + here["total_return"]) * GROWTH, rel=1e-6)


def test_mixed_portfolio_is_the_local_one_times_the_rate(client):
    sleeves = [{"code": SHORT, "universe": "İkili"}, {"code": STOPS, "symbol": "AAPL"}]
    for chosen in (sleeves, [sleeves[0], {"code": SHORT, "symbol": "AAPL"}]):
        local, lira = (post(client, "portfolio", currency, sleeves=chosen) for currency in ("local", "TRY"))
        pairs = [(local["portfolio"], lira["portfolio"]), *((here["metrics"], there["metrics"]) for here, there in zip(local["sleeves"], lira["sleeves"]))]
        for here, there in pairs:
            assert 1 + there["total_return"] == pytest.approx((1 + here["total_return"]) * GROWTH, rel=1e-6)


@pytest.mark.parametrize("execution", ["close", "next_open"])
@pytest.mark.parametrize("symbols", [["AAPL"], ["AAPL", "MSFT"]])
def test_research_is_the_local_research_times_the_rate(symbols, execution):
    held = {symbol: POSITIONS * sign for symbol, sign in zip(symbols, (1, -1))}
    frames = {symbol: frame(symbol) for symbol in symbols}
    local, lira = (evaluate_universe(frames, held, 10, Assumptions(currency=currency, cash="rate", execution=execution), frame,
                                     compare_cash=True) for currency in ("local", "TRY"))
    assert 1 + lira["metrics"]["total_return"] == pytest.approx((1 + local["metrics"]["total_return"]) * GROWTH, rel=1e-6)
    for here, there in zip(local["details"]["symbols"], lira["details"]["symbols"]):
        assert 1 + there["strategy"] == pytest.approx((1 + here["strategy"]) * GROWTH, rel=1e-6)
    plain = evaluate_universe(frames, held, 10, Assumptions(currency="TRY", cash="none", execution=execution), frame, compare_cash=True)
    assert plain["metrics"] == pytest.approx(lira["alt"]["metrics"]) and plain["alt"]["metrics"] == pytest.approx(lira["metrics"])


@pytest.mark.parametrize("cash, other", [("rate", "none"), ("none", "rate")])
def test_other_cash_choice_of_a_test_with_orders_is_its_own_measure(cash, other):
    frames = {symbol: frame(symbol) for symbol in ("AAPL", "MSFT")}
    held = {"AAPL": POSITIONS.abs(), "MSFT": (POSITIONS > 0).astype(float)}
    orders = {symbol: prepared_orders(emir(stop=stop), DAYS) for symbol, stop in (("AAPL", 2), ("MSFT", 3))}
    both, alone = (evaluate_universe(frames, held, 10, Assumptions(currency="TRY", cash=choice), frame, compare_cash=compare, orders=orders)
                   for choice, compare in ((cash, True), (other, False)))
    # pytest 9.2 boş (None) ölçüyü `rel` ile karşılaştırmaz: boş olan öteki tarafta da boş olmalı.
    assert both["alt"]["metrics"] == {name: value if value is None else pytest.approx(value, rel=1e-12) for name, value in alone["metrics"].items()}
