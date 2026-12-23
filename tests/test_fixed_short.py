"""G-1070: açığa satışta satılan adet sabittir; toplam getiri işlem listesiyle aynıdır."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.engine.portfolio import run_portfolio
from vela.engine.market_rules import trade_cost_bps
from vela.forward import paper, scorecard
from vela.forward.paper import _chain
from vela.metrics.trades import hit_rate, without_best_trades
from vela.research.evaluate import evaluate_candidate, symbol_breakdown
from vela.strategies.python_strategy import compile_strategy
from vela.ui.workshop import trade_list
from vela.web.app import create_app


def series(values):
    return pd.Series(np.asarray(values, dtype=float), index=pd.bdate_range("2024-01-01", periods=len(values)))


def random_case(seed, n=500):
    rng = np.random.default_rng(seed)
    close = series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, n))))
    opens = close.shift(1).fillna(100.0) * np.exp(rng.normal(0, 0.005, n))
    blocks = np.repeat(rng.choice([-1.0, 0.0, 1.0], n // 10), 10)
    return close, opens, pd.Series(blocks, index=close.index)


def account(marks, targets, cost, opens=None):
    """Bağımsız hesap defteri: nakit ve adet. İşlem kapanışta (opens yoksa) ya da ertesi açılışta; sermayeye oran hedef."""
    cash, shares, held, equity = 1.0, 0.0, 0.0, []
    for i, close in enumerate(marks):
        price, target = (close, targets[i]) if opens is None else (opens[i], targets[i - 1] if i else 0.0)
        if target != held:
            capital = cash + shares * price
            before = shares * price / capital
            capital *= 1 - cost * abs(target - before)
            shares, held = target * capital / price, target
            cash = capital - shares * price
        equity.append(cash + shares * close)
    return equity


def test_short_example_by_hand():
    # 100'den sat, 80'e insin, 120'ye çıksın, 90'da kapat: 1 adet açık → sermaye 1,2 · 0,8 · 1,1
    result = run_backtest(series([100, 80, 120, 90]), series([-1, -1, -1, 0]))
    np.testing.assert_allclose(result["equity"], [1.0, 1.2, 0.8, 1.1], rtol=1e-12)


def test_exit_cost_is_paid_on_the_real_size():
    # Girişte 1, çıkışta 0,8 / 1,2 oranında işlem
    result = run_backtest(series([100, 80]), series([-1, 0]), cost_bps=100)
    assert result["equity"].iloc[-1] == pytest.approx(0.99 * 1.2 * (1 - 0.01 * 0.8 / 1.2), rel=1e-12)


def test_no_cost_while_the_target_is_unchanged():
    result = run_backtest(series([100, 80, 120]), series([-1, -1, -1]), cost_bps=100)
    np.testing.assert_allclose(result["equity"], [0.99, 0.99 * 1.2, 0.99 * 0.8], rtol=1e-12)


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("cost_bps", [0.0, 10.0])
def test_engine_matches_a_cash_and_shares_account(seed, cost_bps):
    close, opens, positions = random_case(seed)
    at_close = run_backtest(close, positions, cost_bps=cost_bps)["equity"]
    np.testing.assert_allclose(at_close, account(close.to_numpy(), positions.to_numpy(), cost_bps / 1e4), rtol=1e-9)
    at_open = run_backtest(close, positions, cost_bps=cost_bps, open_prices=opens, execution="next_open")["equity"]
    expected = account(close.to_numpy(), positions.to_numpy(), cost_bps / 1e4, opens.to_numpy())
    np.testing.assert_allclose(at_open, expected, rtol=1e-9)


@pytest.mark.parametrize("seed", range(5))
def test_total_return_equals_the_trade_list(seed):
    close, _, positions = random_case(seed)
    trades = trade_list(close.to_frame("close"), positions)
    product = float((1 + trades["getiri"]).prod())
    assert run_backtest(close, positions)["equity"].iloc[-1] == pytest.approx(product, rel=1e-9)
    row = symbol_breakdown(close.to_frame("A"), {"A": positions})[0]
    assert row["strategy"] == pytest.approx(product - 1, rel=1e-9)
    done = positions.iloc[-1] == 0 or trades["gun"].iloc[-1] > 0
    assert done and hit_rate(close, positions) == pytest.approx(float((trades["getiri"] > 0).mean()))


def test_single_symbol_portfolio_and_paper_match_the_engine():
    close, _, positions = random_case(3)
    expected = run_backtest(close, positions, cost_bps=10)["equity"]
    alone = run_portfolio(close.to_frame("A"), positions.to_frame("A"), cost_bps=10)["equity"]
    np.testing.assert_allclose(alone, expected, rtol=1e-12)
    returns = close.pct_change().fillna(0.0).to_numpy()
    assert _chain(positions.to_numpy(), returns, 0.001) == pytest.approx(expected.iloc[-1] - 1, rel=1e-9)


def test_several_symbols_still_rebalance_daily():
    closes = pd.DataFrame({"A": [100.0, 80.0, 120.0], "B": [100.0, 100.0, 100.0]}, index=series([0, 0, 0]).index)
    weights = pd.DataFrame({"A": [-0.5] * 3, "B": [0.5] * 3}, index=closes.index)
    assert run_portfolio(closes, weights)["equity"].iloc[-1] == pytest.approx(1.1 * 0.75, rel=1e-12)


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_loss_beyond_capital_stops_at_zero(execution):
    close = series([100, 100, 150, 210, 90, 50])
    cash = pd.Series(0.01, index=close.index)
    positions = series([-0.99999, -0.99999, -0.99999, -0.99999, 1, 1])
    result = run_backtest(close, positions, cost_bps=10, cash_returns=cash, open_prices=close, execution=execution)
    assert (result["equity"].iloc[3:] == 0).all() and (result["equity"].iloc[:3] > 0).all()
    assert not result.isna().any().any()
    if execution == "close":
        same = run_portfolio(close.to_frame("A"), positions.to_frame("A"), cost_bps=10, cash_returns=cash)
        np.testing.assert_allclose(same["equity"], result["equity"], rtol=1e-12)


def test_best_trade_removal_never_improves_the_result():
    close, _, positions = random_case(4)
    left, _ = without_best_trades(close.to_frame("A"), positions.to_frame("A"), 3, cost_rate=0.001)
    full = run_backtest(close, positions, cost_bps=10)["equity"].iloc[-1]
    assert run_backtest(close, left["A"], cost_bps=10)["equity"].iloc[-1] <= full


def test_costs_near_ruin_cannot_make_capital_negative():
    close = series([100, 199.99, 199.99, 150])
    result = run_backtest(close, series([-1, -1, 0, 0]), cost_bps=10)["equity"]
    assert (result.iloc[2:] == 0).all()
    assert _chain(np.array([-1.0, -1, 0, 0]), close.pct_change().fillna(0).to_numpy(), 0.001) == -1.0
    for execution in ("close", "next_open"):
        held = run_backtest(close, series([-1] * 4), borrow_bps=1000, open_prices=close, execution=execution)["equity"]
        assert (held >= 0).all() and (execution == "next_open" or held.iloc[-1] == 0)


def test_hit_rate_scores_each_trade_on_its_own():
    close = series([100, 250, 100, 120, 130])  # kısa işlem sermayeyi bitirir, sonraki alım kazanır
    assert hit_rate(close, series([-1, 0, 1, 0, 0])) == 0.5


def test_scorecard_uses_the_same_rule():
    rows = pd.DataFrame({"symbol": "AAPL", "date": ["2026-12-01", "2026-12-02", "2026-12-03"], "close": [100.0, 80, 120],
                         "position": [-1.0, -1, -1], "prev_date": ["", "2026-12-01", "2026-12-02"],
                         "prev_close": [None, 100.0, 80]})
    daily = scorecard._paper_daily(rows)["strat_return"]
    positions, returns = paper.paper_series(rows)
    assert (1 + daily).prod() - 1 == pytest.approx(_chain(positions, returns, trade_cost_bps("AAPL") / 1e4), rel=1e-12)
    assert (1 + daily.iloc[1:]).prod() == pytest.approx(0.8, rel=1e-12)


def test_ruined_single_symbol_candidate_is_json_ready():
    close = series(100 * np.exp(np.linspace(0, 1.5, 1500)))
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
    result = evaluate_candidate({"A": frame}, {"A": pd.Series(-1.0, index=close.index)}, 10)
    json.dumps(result, allow_nan=False)
    assert result["metrics"]["total_return"] == -1.0 and result["windows"][-1]["strategy"] == 0.0


SHORT = '@strateji(ad="k", yon="kisa")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0\n'
OWN = {"origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    index = pd.bdate_range("2019-01-01", periods=1500, name="date")

    def source(ticker, start, end):
        end_level = 1.5 if ticker == "AAPL" else 0.4
        close = 100 * np.exp(np.linspace(0, end_level, 1500) + 0.02 * np.sin(np.arange(1500)))
        return pd.DataFrame({"open": close, "high": close * 1.001, "low": close * 0.999, "close": close, "volume": 1e3},
                            index=index)

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {}, "lookahead": {}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite", research_runner=runner)
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_strategy_test_shows_a_ruined_short_as_minus_100_percent(client):
    answer = client.post("/api/strategy/test", headers=OWN, json={"symbol": "AAPL", "code": SHORT, "cost_bps": 10})
    assert answer.status_code == 200, answer.text
    assert answer.json()["metrics"]["total_return"] == -1.0


def test_sleeve_alone_equals_its_single_test(client):
    single = client.post("/api/strategy/test", headers=OWN, json={"symbol": "MSFT", "code": SHORT, "cost_bps": 10}).json()
    sleeves = [{"code": SHORT, "symbol": "MSFT"}, {"code": SHORT.replace('"kisa"', '"uzun"'), "symbol": "KO"}]
    mix = client.post("/api/strategy/portfolio", headers=OWN, json={"sleeves": sleeves, "cost_bps": 10})
    assert mix.status_code == 200, mix.text
    alone = mix.json()["sleeves"][0]["metrics"]["total_return"]
    assert alone == pytest.approx(single["metrics"]["total_return"], rel=1e-9)
