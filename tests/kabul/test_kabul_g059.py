"""G-059 kabul testi: çok varlıklı portföy motoru (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.engine.portfolio as portfolio

from vela.engine.backtest import run_backtest  # noqa: E402

DAYS = pd.bdate_range("2025-01-06", periods=5, name="date")  # pazartesi … cuma


def frame(closes, index):
    closes = pd.Series(closes, index=index, dtype=float)
    return pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes, "volume": 1.0})


def random_close(seed, n=300):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2023-01-02", periods=n, name="date")
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=index)


def test_example_from_task():
    closes = pd.DataFrame({"A": [100.0, 110.0], "B": [100.0, 90.0]}, index=DAYS[:2])
    weights = pd.DataFrame(0.5, index=closes.index, columns=closes.columns)
    result = portfolio.run_portfolio(closes, weights)
    assert set(result.columns) >= {"returns", "equity"}
    np.testing.assert_allclose(result["equity"].to_numpy(), [1.0, 1.0], rtol=1e-12)


def test_three_days_two_assets_with_costs_by_hand():
    closes = pd.DataFrame({"A": [100.0, 110.0, 121.0], "B": [50.0, 55.0, 44.0]}, index=DAYS[:3])
    weights = pd.DataFrame({"A": [1.0, 0.5, 0.0], "B": [0.0, -0.5, 0.0]}, index=closes.index)
    result = portfolio.run_portfolio(closes, weights, cost_bps=10.0)
    c = 0.001
    day0 = 1 - c * 1.0                       # nakitten A'ya
    day1 = day0 * (1 + 1.0 * 0.10) * (1 - c * 1.0)   # A +%10 (dünün ağırlığıyla), sonra |−0.5| + |−0.5| değişim
    # G-2129: satılan tutar fiyatla kaymış paydır: A 0,5 → 0,55, B −0,5 → −0,40; sermaye 1,15 katına çıktı
    day2 = day1 * (1 + 0.5 * 0.10 + (-0.5) * (-0.20)) * (1 - c * (0.55 + 0.40) / 1.15)
    np.testing.assert_allclose(result["equity"].to_numpy(), [day0, day1, day2], rtol=1e-12)
    np.testing.assert_allclose(result["returns"].iloc[1:].to_numpy(),
                               result["equity"].pct_change().iloc[1:].to_numpy(), rtol=1e-12)


@pytest.mark.parametrize("seed", [1, 2])
def test_single_asset_equals_run_backtest(seed):
    close = random_close(seed)
    rng = np.random.default_rng(seed + 100)
    positions = pd.Series(rng.choice([-1.0, -0.5, 0.0, 0.5, 1.0], len(close)), index=close.index)
    for pos in (pd.Series(1.0, index=close.index), positions):
        expected = run_backtest(close, pos, cost_bps=7.0)
        result = portfolio.run_portfolio(close.to_frame("A"), pos.to_frame("A"), cost_bps=7.0)
        np.testing.assert_allclose(result["equity"].to_numpy(), expected["equity"].to_numpy(), rtol=1e-12)


def test_align_closes_fills_holidays_forward_and_keeps_late_start_nan():
    a = frame([100, 101, 102, 103, 104], DAYS)
    b = frame([50, 51, 52, 53], DAYS.delete(2))           # çarşamba tatil
    c = frame([10, 11], DAYS[3:])                          # perşembe başlıyor
    closes = portfolio.align_closes({"A": a, "B": b, "C": c})
    assert list(closes.index) == list(DAYS)
    assert list(closes.columns) == ["A", "B", "C"]
    assert closes.loc[DAYS[2], "B"] == 51.0                 # önceki kapanış
    assert closes["C"].iloc[:3].isna().all()                # geriye doldurma yok
    assert closes.loc[DAYS[3], "C"] == 10.0


def test_holiday_and_late_start_give_no_nan_and_zero_return():
    a = frame([100, 101, 102, 103, 104], DAYS)
    b = frame([50, 51, 52, 53], DAYS.delete(2))
    c = frame([10, 11], DAYS[3:])
    closes = portfolio.align_closes({"A": a, "B": b, "C": c})
    weights = portfolio.equal_weight(closes)
    assert not weights.isna().any().any()
    assert (weights["C"].iloc[:3] == 0).all()               # başlamadan ağırlık yok
    np.testing.assert_allclose(weights.sum(axis=1).to_numpy(), 1.0, rtol=1e-12)
    np.testing.assert_allclose(weights.iloc[0].to_numpy(), [0.5, 0.5, 0.0])
    np.testing.assert_allclose(weights.iloc[4].to_numpy(), [1 / 3, 1 / 3, 1 / 3])
    result = portfolio.run_portfolio(closes, weights)
    assert not result["equity"].isna().any()
    # Çarşamba: A %0,99 yükseldi, B tatilde (getiri 0) → portföy 0,5 · 1/101 kazanır
    day2_return = result["equity"].iloc[2] / result["equity"].iloc[1] - 1
    assert day2_return == pytest.approx(0.5 * (102 / 101 - 1), rel=1e-12)


def test_equal_weight_of_same_asset_twice_equals_buy_and_hold():
    close = random_close(3)
    closes = pd.DataFrame({"A": close, "B": close})
    result = portfolio.run_portfolio(closes, portfolio.equal_weight(closes))
    expected = run_backtest(close, pd.Series(1.0, index=close.index))
    np.testing.assert_allclose(result["equity"].to_numpy(), expected["equity"].to_numpy(), rtol=1e-12)


@pytest.mark.parametrize("bad", [
    {"A": [0.7, 0.7], "B": [0.7, 0.7]},    # Σ|w| > 1
    {"A": [1.5, 1.5], "B": [0.0, 0.0]},    # 1'den büyük
    {"A": [-1.2, 0.0], "B": [0.0, 0.0]},   # −1'den küçük
])
def test_invalid_weights_raise(bad):
    closes = pd.DataFrame({"A": [100.0, 101.0], "B": [50.0, 51.0]}, index=DAYS[:2])
    with pytest.raises(ValueError):
        portfolio.run_portfolio(closes, pd.DataFrame(bad, index=closes.index))


def test_weight_on_asset_without_price_raises():
    closes = pd.DataFrame({"A": [100.0, 101.0], "B": [np.nan, 50.0]}, index=DAYS[:2])
    ok = pd.DataFrame({"A": [0.5, 0.5], "B": [0.0, 0.5]}, index=closes.index)
    assert not portfolio.run_portfolio(closes, ok)["equity"].isna().any()
    bad = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=closes.index)  # B'nin ilk günü fiyatı yok
    with pytest.raises(ValueError):
        portfolio.run_portfolio(closes, bad)
