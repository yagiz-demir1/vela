"""G-1470: hafta sonu da işlem gören piyasada (kripto) yıl 365 gün sayılır; öteki piyasalarda 252 kalır."""

import math

import numpy as np
import pandas as pd
import pytest

from vela.engine.layers import layer_report, prepared_legs, run_layers, spot
from vela.metrics import annual_return, annual_volatility, equity_metrics, sharpe, sortino
from vela.metrics.regime import UP, regime_breakdown
from vela.metrics.year import days_per_year
from vela.validation.sharpe_test import sharpe_diff_test
from vela.web.tax_settings import TaxSettings, after_costs


def curve(index, seed=1):
    steps = np.random.default_rng(seed).normal(0.0005, 0.02, len(index))
    steps[0] = 0.0
    return pd.Series(np.cumprod(1 + steps), index=index)


EVERY_DAY = pd.date_range("2018-01-01", "2020-12-31", freq="D")
WEEKDAYS = pd.bdate_range("2018-01-01", "2020-12-31")


def test_market_open_every_day_has_365_days():
    assert days_per_year(EVERY_DAY) == 365
    assert days_per_year(EVERY_DAY.tz_localize("UTC")) == 365
    assert days_per_year(EVERY_DAY.delete([100, 101, 400])) == 365  # borsanın birkaç kapalı günü yılı değiştirmez


def test_weekday_market_keeps_252_in_every_window():
    for start in range(7):
        for length in [*range(0, 80), 250, 700]:
            assert days_per_year(WEEKDAYS[start:start + length]) == 252, (start, length)


@pytest.mark.parametrize("index", [
    pd.RangeIndex(500), pd.Index([]), pd.date_range("2018-01-01", periods=300, freq="W"),
    pd.date_range("2018-01-01", periods=300, freq="MS"), pd.date_range("2018-01-01", periods=3000, freq="h"),
    EVERY_DAY[::-1], pd.DatetimeIndex(["2018-01-01"] * 40),
])
def test_other_indexes_keep_252(index):
    assert days_per_year(index) == 252


def test_stock_history_joined_by_crypto_uses_the_steps_of_the_curve():
    # Hisse 2010'dan, kripto 2018'den: eğride yılda 252 de 365 de adım yok, ikisinin arası var.
    days = pd.bdate_range("2010-01-01", "2017-12-31").append(EVERY_DAY)
    expected = 365 * (len(days) - 1) / (days[-1] - days[0]).days
    assert 252 < expected < 365
    assert days_per_year(days) == pytest.approx(expected)


def test_doubling_in_one_calendar_year_is_100_percent_a_year():
    # 366 mum = 365 gün; eski hesap (252) aynı eğriye %61 derdi.
    equity = pd.Series(np.linspace(1.0, 2.0, 366), index=pd.date_range("2019-01-01", periods=366))
    assert annual_return(equity) == pytest.approx(1.0)
    assert equity_metrics(equity)["annual_return"] == pytest.approx(1.0)


def test_ratios_scale_with_the_root_of_365():
    equity = curve(EVERY_DAY)
    daily = equity.pct_change().dropna()
    assert annual_volatility(equity) == pytest.approx(daily.std() * math.sqrt(365))
    assert sharpe(equity) == pytest.approx(daily.mean() / daily.std() * math.sqrt(365))
    assert sharpe(equity, risk_free=0.0365) == pytest.approx((daily.mean() - 0.0001) / daily.std() * math.sqrt(365))
    downside = math.sqrt((np.minimum(daily, 0) ** 2).mean())
    assert sortino(equity) == pytest.approx(daily.mean() / downside * math.sqrt(365))


def test_fast_path_equals_the_separate_measures():
    for days in (EVERY_DAY, WEEKDAYS, pd.bdate_range("2010-01-01", "2017-12-31").append(EVERY_DAY)):
        equity = curve(days)
        cash = pd.Series(0.0001, index=days)
        fast = equity_metrics(equity, cash)
        assert fast["annual_return"] == annual_return(equity)
        assert fast["annual_volatility"] == annual_volatility(equity)
        assert fast["sharpe"] == pytest.approx(sharpe(equity, cash_returns=cash), rel=1e-14)


def test_sharpe_difference_matches_the_two_sharpes():
    a, b = curve(EVERY_DAY, 1), curve(EVERY_DAY, 2)
    test = sharpe_diff_test(a.pct_change().dropna(), b.pct_change().dropna(), n_boot=50)
    assert test["diff"] == pytest.approx(sharpe(a) - sharpe(b))


@pytest.mark.parametrize("days, year", [(EVERY_DAY, 365), (WEEKDAYS, 252)])
def test_regime_and_layer_reports_use_the_same_year(days, year):
    equity = curve(days)
    regimes = pd.Series(UP, index=days, dtype=object)
    row = regime_breakdown(equity, equity, regimes, pd.Series(1.0, index=days))[0]
    assert row["annual_strategy"] == pytest.approx((1 + row["strategy_return"]) ** (year / row["days"]) - 1)

    legs = prepared_legs([spot(1.0)], days)
    result = run_layers(equity * 100, legs, 5, None)
    contribution = layer_report(result, legs)[0]["contribution"]
    assert contribution == pytest.approx(result.contributions[:, 0].sum() / ((len(days) - 1) / year))


@pytest.mark.parametrize("days", [EVERY_DAY, WEEKDAYS])
def test_after_tax_return_uses_the_same_year_as_the_main_result(days):
    equity, held = curve(days), pd.Series(1.0, index=days)
    result = after_costs(TaxSettings(tax_pct=1e-9), equity, held, equity, True)
    assert result["annual_return"] == pytest.approx(annual_return(equity))
    assert result["benchmark_annual_return"] == pytest.approx(annual_return(equity))
