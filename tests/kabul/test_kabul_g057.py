"""G-057 kabul testi: açığa satış ödünç maliyeti (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest


DATES = pd.bdate_range("2023-01-02", "2024-01-02")  # 365 takvim günü, iş günleri (hafta sonu 3 gün)


def flat(dates=DATES):
    return pd.Series(100.0, index=dates)


def expected_borrow_equity(positions: pd.Series, borrow_bps: float) -> np.ndarray:
    """Düz fiyatta (fiyat getirisi 0, maliyet 0) beklenen sermaye: gün i'de taşınan p_{i-1} için çarpan."""
    days = np.diff(positions.index.to_numpy()).astype("timedelta64[D]").astype(float)
    short = np.maximum(-positions.to_numpy()[:-1], 0.0)
    factors = 1.0 - short * borrow_bps / 10000.0 * days / 365.0
    return np.concatenate(([1.0], np.cumprod(factors)))


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_full_short_on_flat_price_pays_borrow_by_calendar_days(execution):
    close = flat()
    positions = pd.Series(-1.0, index=DATES)
    result = run_backtest(close, positions, borrow_bps=50.0, open_prices=close, execution=execution)
    expected = expected_borrow_equity(positions, 50.0)
    np.testing.assert_allclose(result["equity"].to_numpy(), expected, rtol=1e-12)
    assert result["equity"].iloc[-1] < 1.0
    # 365 takvim günü, yıllık 50 bp → yaklaşık %0,5 kayıp (bileşik)
    assert result["equity"].iloc[-1] == pytest.approx(1 - 0.005, abs=2e-4)


def test_weekend_counts_three_days():
    dates = pd.DatetimeIndex(["2024-01-05", "2024-01-08"])  # cuma → pazartesi
    result = run_backtest(flat(dates), pd.Series(-1.0, index=dates), borrow_bps=365.0)
    assert result["equity"].iloc[-1] == pytest.approx(1 - 0.0365 * 3 / 365, rel=1e-12)


def test_partial_short_pays_proportionally():
    positions = pd.Series(-0.5, index=DATES)
    result = run_backtest(flat(), positions, borrow_bps=100.0)
    np.testing.assert_allclose(result["equity"].to_numpy(), expected_borrow_equity(positions, 100.0), rtol=1e-12)


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_long_and_flat_positions_are_not_charged(execution):
    rng = np.random.default_rng(57)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(DATES)))), index=DATES)
    opens = close.shift(1).fillna(close.iloc[0]) * (1 + rng.normal(0, 0.002, len(DATES)))
    positions = pd.Series(rng.choice([0.0, 0.5, 1.0], len(DATES)), index=DATES)
    with_borrow = run_backtest(close, positions, cost_bps=5, open_prices=opens, execution=execution, borrow_bps=500.0)
    without = run_backtest(close, positions, cost_bps=5, open_prices=opens, execution=execution)
    pd.testing.assert_frame_equal(with_borrow, without, check_exact=True)


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_zero_borrow_is_bit_identical(execution):
    rng = np.random.default_rng(570)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(DATES)))), index=DATES)
    opens = close.shift(1).fillna(close.iloc[0]) * (1 + rng.normal(0, 0.002, len(DATES)))
    positions = pd.Series(rng.choice([-1.0, -0.3, 0.0, 1.0], len(DATES)), index=DATES)
    cash = pd.Series(0.0001, index=DATES)
    kwargs = dict(cost_bps=5, cash_returns=cash, open_prices=opens, execution=execution)
    pd.testing.assert_frame_equal(run_backtest(close, positions, borrow_bps=0.0, **kwargs),
                                  run_backtest(close, positions, **kwargs), check_exact=True)


def test_short_with_borrow_is_below_short_without():
    rng = np.random.default_rng(5700)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(DATES)))), index=DATES)
    positions = pd.Series(-1.0, index=DATES)
    with_borrow = run_backtest(close, positions, borrow_bps=100.0)["equity"]
    without = run_backtest(close, positions)["equity"]
    assert (with_borrow.iloc[1:] < without.iloc[1:]).all()


def test_negative_borrow_raises():
    with pytest.raises(ValueError):
        run_backtest(flat(), pd.Series(-1.0, index=DATES), borrow_bps=-1.0)


def test_experiment_spec_has_execution_and_borrow_defaults():
    from vela.experiments.spec import validate_spec

    spec = validate_spec({"asset": "AAPL", "strategy": {"name": "macd"}})
    assert spec["execution"] == "close"
    assert spec["borrow_bps"] == 0.0
    spec = validate_spec({"asset": "AAPL", "strategy": {"name": "macd"}, "execution": "next_open", "borrow_bps": 50})
    assert (spec["execution"], spec["borrow_bps"]) == ("next_open", 50.0)
    for bad in ({"execution": "yarin"}, {"borrow_bps": -5}):
        with pytest.raises(ValueError):
            validate_spec({"asset": "AAPL", "strategy": {"name": "macd"}, **bad})
