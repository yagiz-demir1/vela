"""G-1070: açığa satışta satılan adet sabittir; toplam getiri işlem listesiyle aynıdır."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.portfolio import run_portfolio
from vela.forward.paper import _chain
from vela.metrics.trades import hit_rate, without_best_trades
from vela.research.evaluate import symbol_breakdown
from vela.ui.workshop import trade_list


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
