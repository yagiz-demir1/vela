"""Londra'da dolar ya da euro ile fiyatlanan hisseler peni sayılmaz (G-1068)."""

import numpy as np
import pandas as pd
import pytest

from vela.data import chart_currency
from vela.data.fundamentals_pit import price_scale
from vela.data.rates import currency_of
from vela.data.symbols import get_symbol, select_symbols
from vela.engine.market_rules import cost_profile, liquidity_slippage
from vela.web.assumptions import liquidity_cost, symbol_currency

FOREIGN = {"CPG.L": "USD", "IHG.L": "USD", "MTLN.L": "EUR"}
DAYS = pd.bdate_range("2026-01-01", periods=120)


def fx(symbol):
    rate = {"GBPUSD=X": 1.33, "EURUSD=X": 1.10, "USDTRY=X": 40.0}[symbol]
    return pd.DataFrame({"close": rate}, index=DAYS)


@pytest.mark.parametrize("symbol, currency", FOREIGN.items())
def test_price_currency_is_the_one_the_stock_trades_in(symbol, currency):
    assert get_symbol(symbol)["currency"] == symbol_currency(symbol) == currency_of(symbol) == currency
    assert chart_currency.price_scale(get_symbol(symbol)) == 1.0
    assert price_scale(symbol, None, currency) == price_scale(symbol, {"financial": currency}, None) == 1.0  # bilanço da aynı para biriminde: oranlar hesaplanır


def test_chart_shows_the_dollar_price_as_it_is():
    assert chart_currency.daily_factor(get_symbol("CPG.L"), "USD", fx) is None  # 36,75 $ → 36,75 $ (önce 0,49)
    assert chart_currency.daily_factor(get_symbol("MTLN.L"), "USD", fx).iloc[-1] == pytest.approx(1.10)
    assert chart_currency.daily_factor(get_symbol("BARC.L"), "USD", fx).iloc[-1] == pytest.approx(0.0133)


def test_volume_cost_does_not_divide_the_euro_price_by_100():
    rng = np.random.default_rng(0)
    prices = pd.DataFrame({"close": 40 + rng.normal(0, 1, 120), "volume": rng.integers(2_000, 9_000, 120) * 1.0}, index=DAYS)
    profile = cost_profile("MTLN.L")
    rate = pd.Series(1.10, index=DAYS)
    want = liquidity_slippage(prices["close"], prices["volume"], rate, float(profile["slippage"]))
    got = liquidity_cost("MTLN.L", prices, symbol_currency("MTLN.L"), fx) - profile["commission"] - profile.get("tax", 0.0)
    pd.testing.assert_series_equal(got, want, check_names=False)
    pence = liquidity_cost("BARC.L", prices, "GBP", fx) - cost_profile("BARC.L")["commission"] - cost_profile("BARC.L").get("tax", 0.0)
    pd.testing.assert_series_equal(pence, liquidity_slippage(prices["close"], prices["volume"], pd.Series(0.0133, index=DAYS),
                                                             float(profile["slippage"])), check_names=False)


def test_every_other_london_stock_is_still_in_pence():
    others = [s for s in select_symbols(index="FTSE100") if s not in FOREIGN]
    assert len(others) >= 97
    for symbol in others:
        assert get_symbol(symbol)["currency"] == "GBP" and currency_of(symbol) == "GBP", symbol
        assert chart_currency.price_scale(get_symbol(symbol)) == 0.01 and price_scale(symbol, None, "GBP") == 0.01
