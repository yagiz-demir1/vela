"""G-1221: tahmini opsiyon primi ve oynaklık kaynağı."""

import numpy as np
import pandas as pd
import pytest

from vela.data.option_vol import option_vol, source_name
from vela.engine.options import ATM_SHARE, option_price, strike_vol


def test_textbook_black_scholes_values():
    """Hull'un örneği: S=42, K=40, r=%10, σ=%20, yarım yıl → alım 4,76, satım 0,81."""
    assert option_price(True, 42, 40, 182.5, 0.2, 0.1) == pytest.approx(4.7594, abs=1e-3)
    assert option_price(False, 42, 40, 182.5, 0.2, 0.1) == pytest.approx(0.8086, abs=1e-3)


def test_put_call_parity_with_dividend():
    call, put = (option_price(kind, 100, 95, 30, 0.25, 0.04, 0.02) for kind in (True, False))
    years = 30 / 365
    assert call - put == pytest.approx(100 * np.exp(-0.02 * years) - 95 * np.exp(-0.04 * years))


def test_expired_option_is_worth_its_intrinsic_value():
    assert option_price(False, 90, 95, 0, 0.2, 0.05) == 5 and option_price(True, 90, 95, 0, 0.2, 0.05) == 0


def test_low_strikes_are_dearer_than_the_index_says():
    at_money, low, high = (strike_vol(0.20, 100, strike, 30) for strike in (100, 95, 105))
    assert at_money == pytest.approx(ATM_SHARE * 0.20)
    assert low > at_money > high > 0


def prices(values, start="2020-01-01"):
    return pd.DataFrame({"close": np.asarray(values, dtype=float)}, index=pd.bdate_range(start, periods=len(values)))


def test_volatility_index_fills_holidays_but_not_the_years_before_it():
    close = prices([100.0] * 10)["close"]
    vix = prices(range(20, 27), "2020-01-03").drop(pd.Timestamp("2020-01-08"))
    asked = []
    found = option_vol("^NDX", close, lambda symbol: asked.append(symbol) or vix)
    assert asked == ["^VXN"]
    assert found.isna().tolist()[:3] == [True, True, False]
    assert found.loc["2020-01-08"] == found.loc["2020-01-07"] == 22


def test_dax_uses_yesterdays_vix_and_its_own_volatility():
    rng = np.random.default_rng(1)
    close = prices(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 60))))["close"]
    vix = prices(np.arange(60) + 10.0)
    found = option_vol("^GDAXI", close, lambda symbol: vix)
    own = 100 * np.log(close).diff().rolling(20).std() * np.sqrt(252)
    assert found.iloc[:20].isna().all()
    assert found.iloc[40] == pytest.approx(0.76 * (40 + 10 - 1) + 0.33 * own.iloc[40])


def test_symbols_without_an_index_return_none_and_errors_are_explained():
    def broken(symbol):
        raise OSError("bağlantı yok")

    close = prices([1.0, 2.0])["close"]
    assert option_vol("AAPL", close, broken) is None and source_name("AAPL") is None
    with pytest.raises(ValueError, match=r"\^VIX"):
        option_vol("^GSPC", close, broken)
