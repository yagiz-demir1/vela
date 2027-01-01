"""G-2249: tek sembolde kısmi pozisyonu (ör. %50) her gün hedefe geri çekmek maliyet öder, portföydeki gibi (G-2129)."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.portfolio import run_portfolio
from vela.forward.paper import daily_growth, order_growth
from vela.metrics.trades import net_trade_returns

COST = 20.0


def prices(days=400, seed=1, vol=0.02):
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, vol, days))), pd.bdate_range("2015-01-01", periods=days))


def level(close, value):
    return pd.Series(float(value), close.index)


def account(close, targets, rate, cash=None):
    """Adet ve nakit tutan ayrı hesap: her kapanışta hedefe alır ya da satar, alıp sattığı tutar üzerinden öder."""
    capital, money, units, curve = 1.0, 1.0, 0.0, []
    for day, (price, target) in enumerate(zip(close, targets)):
        money *= 1.0 + (0.0 if cash is None or not day else cash.iloc[day])
        capital = money + units * price
        capital *= 1.0 - rate * abs(target - units * price / capital)
        units = target * capital / price
        money = capital - units * price
        curve.append(capital)
    return curve


def test_a_half_position_pays_to_stay_at_half():
    """%50 pozisyonda fiyat +%10: pay %52,38 olur; %2,38'lik satış maliyet öder."""
    close = pd.Series([100.0, 110.0], pd.bdate_range("2020-01-01", periods=2))
    result = run_backtest(close, level(close, 0.5), COST)["equity"]
    assert result.iloc[1] == pytest.approx((1 - 0.5 * 0.002) * 1.05 * (1 - 0.002 * (0.55 / 1.05 - 0.5)), rel=1e-12)


@pytest.mark.parametrize("seed", range(4))
def test_equals_an_account_that_counts_shares(seed):
    close = prices(seed=seed)
    targets = pd.Series(np.random.default_rng(seed).choice([0.0, 0.3, 0.5, 1.0], 20).repeat(20), close.index)
    cash = level(close, 0.0001)
    for idle in (None, cash):
        result = run_backtest(close, targets, COST, cash_returns=idle)["equity"]
        np.testing.assert_allclose(result, account(close, targets, COST / 1e4, idle), rtol=1e-12)


@pytest.mark.parametrize("cash", [None, 0.0001])
def test_portfolio_of_one_asset_and_paper_tracking_pay_the_same(cash):
    close = prices()
    targets = pd.Series(np.tile([0.5, 0.5, 0.25, 0.0, 1.0, -0.5, -0.5, 0.7], 50), close.index)
    idle = None if cash is None else level(close, cash)
    single = run_backtest(close, targets, COST, cash_returns=idle)["equity"]
    np.testing.assert_allclose(run_portfolio(close.to_frame("A"), targets.to_frame("A"), COST, idle)["equity"], single, rtol=1e-12)
    if cash is None:
        paper = np.cumprod(daily_growth(targets.to_numpy(), close.pct_change().fillna(0.0).to_numpy(), COST / 1e4))
        np.testing.assert_allclose(paper, single, rtol=1e-12)


def test_full_empty_and_short_positions_pay_only_when_they_change():
    """Tam alım ve sabit adetli açığa satış kaymaz: maliyet yalnız açılışta."""
    close = prices()
    for value in (1.0, -0.5, -1.0):
        free, paid = (run_backtest(close, level(close, value), cost)["equity"] for cost in (0.0, COST))
        np.testing.assert_allclose(paid / free, 1 - abs(value) * COST / 1e4, rtol=1e-12)


def test_steps_inside_the_day_are_balanced_once_at_the_close():
    close = prices(days=200)
    hours = pd.DatetimeIndex([day + pd.Timedelta(hours=hour) for day in close.index for hour in (10, 12, 14, 16)])
    steps = pd.Series(close.to_numpy().repeat(4), hours)
    steps.iloc[1::4] *= 1.05  # gün ortasında gidip gelen fiyat dengelemeyi çoğaltmaz
    ratio = run_backtest(steps, level(steps, 0.5), COST)["equity"].iloc[-1] / run_backtest(steps, level(steps, 0.5))["equity"].iloc[-1]
    daily = run_backtest(close, level(close, 0.5), COST)["equity"].iloc[-1] / run_backtest(close, level(close, 0.5))["equity"].iloc[-1]
    assert np.log(ratio) == pytest.approx(np.log(daily), rel=0.05)


def test_next_open_pays_the_drift_since_the_last_open():
    """Açılış ile kapanış aynıysa ertesi açılıştaki işlem, bir gün sonra başlayan kapanış işlemiyle aynı eğriyi verir."""
    close = prices()
    opened = run_backtest(close, level(close, 0.5), COST, open_prices=close, execution="next_open")["equity"]
    later = close.iloc[1:]
    np.testing.assert_allclose(opened.iloc[1:], run_backtest(later, level(later, 0.5), COST)["equity"], rtol=1e-12)


def test_hourly_next_open_is_balanced_once_a_day():
    """Saatlik mumda gün içi gidip gelme işlem doğurmaz: bütün oynama bir günün içindeyse maliyet yalnız açılıştadır."""
    hours = pd.DatetimeIndex([day + pd.Timedelta(hours=hour) for day in pd.bdate_range("2020-01-01", periods=50) for hour in range(9, 15)])
    steps = pd.Series(np.tile([100.0, 100.0, 110.0, 95.0, 100.0, 100.0], 50), hours)
    paid, free = (run_backtest(steps, level(steps, 0.5), cost, open_prices=steps, execution="next_open")["equity"].iloc[-1]
                  for cost in (COST, 0.0))
    assert np.log(free / paid) < 0.001 + 50 * 0.002 * 0.01


def test_trade_return_includes_the_balancing():
    close = prices().to_frame("A")
    held = pd.DataFrame(0.5, close.index, close.columns)
    gross, net = (net_trade_returns(close, held, rate)[0] for rate in (0.0, COST / 1e4))
    curve = run_backtest(close["A"], held["A"], COST)["equity"].iloc[-1]
    assert np.log1p(net) == pytest.approx(np.log(curve), abs=1e-5) and np.log1p(gross) - np.log1p(net) > 0.003


def test_paper_day_with_fills_is_balanced_once():
    """Gün içi dolum payı değiştirmiyorsa o gün de tek dengeleme vardır."""
    close = prices(days=60)
    returns = close.pct_change().fillna(0.0).to_numpy()
    held = np.full(60, 0.5)
    fills = [[] for _ in held]
    fills[30] = [["x", close.iloc[29] * 1.04, 0.5, "x"]]
    plain = np.prod(daily_growth(held, returns, COST / 1e4))
    filled = np.prod(order_growth(held, returns, close.to_numpy(), fills, COST / 1e4))
    gross = np.prod(order_growth(held, returns, close.to_numpy(), fills, 0.0)) / np.prod(daily_growth(held, returns, 0.0))
    assert filled / gross == pytest.approx(plain, rel=2e-5)
