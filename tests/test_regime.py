"""Piyasa rejimi (07.12): yükseliş, düşüş, yatay; geleceğe bakmadan, sonucu elle bilinen serilerle."""

import numpy as np
import pandas as pd
import pytest

from vela.metrics.regime import (
    DOWN, FLAT, UP, market_regime, raw_regime, regime_breakdown,
)

INDEX = pd.bdate_range("2020-01-01", periods=600, name="date")


def line(start: float, daily: float, n: int = 600) -> pd.Series:
    """Her gün sabit oranla değişen fiyat (daily=0.001 → günde %0,1)."""
    return pd.Series(start * (1 + daily) ** np.arange(n), index=INDEX[:n])


def test_steady_rise_is_up_after_warmup():
    regimes = market_regime(line(100, 0.001))
    # 200 günlük ortalama ve 20 günlük eğimi için 219 gün gerekir; öncesi rejimsiz.
    assert regimes.iloc[:219].isna().all()
    assert (regimes.iloc[230:] == UP).all()


def test_steady_fall_is_down():
    assert (market_regime(line(100, -0.001)).iloc[230:] == DOWN).all()


def test_flat_price_is_sideways():
    assert (market_regime(line(100, 0.0)).iloc[230:] == FLAT).all()


def test_price_above_but_average_flat_is_sideways():
    # Ortalama düz (eğim %1'in altında), fiyat üstünde: trend yok sayılır.
    close = line(100, 0.0)
    close.iloc[-30:] = 103.0
    raw = raw_regime(close)
    assert raw.iloc[-1] == FLAT


def test_no_lookahead_future_change_does_not_alter_past():
    close = line(100, 0.001)
    before = market_regime(close)
    changed = close.copy()
    changed.iloc[400:] = changed.iloc[400:] * 0.3  # gelecekte çöküş
    after = market_regime(changed)
    pd.testing.assert_series_equal(before.iloc[:400], after.iloc[:400])


def test_switch_needs_five_confirming_days():
    # Ham rejim 4 gün değişip geri dönerse rejim değişmez; 5 gün sürerse 5. gün değişir.
    raw = pd.Series([UP] * 10 + [DOWN] * 4 + [UP] * 5 + [DOWN] * 6, index=INDEX[:25], dtype=object)
    from vela.metrics.regime import confirmed
    result = confirmed(raw, days=5)
    assert list(result.iloc[:19]) == [UP] * 19
    assert list(result.iloc[19:23]) == [UP] * 4  # 4 gün: henüz onaylanmadı
    assert list(result.iloc[23:]) == [DOWN] * 2  # 5. günden itibaren düşüş


def test_breakdown_returns_per_regime():
    index = INDEX[:7]
    regimes = pd.Series([UP, UP, UP, DOWN, DOWN, FLAT, FLAT], index=index, dtype=object)
    equity = pd.Series([1.0, 1.1, 1.21, 1.21, 1.21, 1.1495, 1.1495], index=index)
    benchmark = pd.Series([1.0, 1.05, 1.05, 0.945, 0.8505, 0.8505, 0.8505], index=index)
    positions = pd.Series([1, 1, 1, 0, 0, 1, 0], index=index)
    rows = {row["regime"]: row for row in regime_breakdown(equity, benchmark, regimes, positions)}
    # Bir günün getirisi, o günden önceki kapanışta bilinen rejime yazılır (geleceğe bakmaz):
    # 2.–4. günün getirisi yükselişe (1.–3. gün yükseliş), 5.–6. gününki düşüşe, 7. gününki yataya.
    assert rows[UP]["days"] == 3
    assert rows[UP]["strategy_return"] == pytest.approx(0.21)
    assert rows[UP]["benchmark_return"] == pytest.approx(1.05 * 0.9 - 1)
    assert rows[DOWN]["days"] == 2
    assert rows[DOWN]["strategy_return"] == pytest.approx(-0.05)
    assert rows[DOWN]["benchmark_return"] == pytest.approx(-0.1)
    assert rows[FLAT]["days"] == 1
    assert rows[FLAT]["strategy_return"] == pytest.approx(0.0)
    # Pozisyonda geçen günlerin payı (günün başındaki pozisyon).
    assert rows[UP]["in_market"] == pytest.approx(1.0)
    assert rows[DOWN]["in_market"] == pytest.approx(0.0)
    assert rows[FLAT]["in_market"] == pytest.approx(1.0)
    assert sum(row["share"] for row in rows.values()) == pytest.approx(1.0)


def test_breakdown_lists_all_three_regimes_in_order_even_if_missing():
    index = INDEX[:3]
    regimes = pd.Series([UP, UP, UP], index=index, dtype=object)
    equity = pd.Series([1.0, 1.1, 1.2], index=index)
    rows = regime_breakdown(equity, equity, regimes, pd.Series(1, index=index))
    assert [row["regime"] for row in rows] == [UP, DOWN, FLAT]
    assert rows[1]["days"] == 0 and rows[1]["strategy_return"] is None


# G-330 (Yağız 11.12): rejim tablosunda yıllık getiri, en büyük düşüş, "yetersiz" etiketi, şans testi ve
# oynaklık ekseni.

from vela.metrics.regime import (  # noqa: E402
    HIGH_VOL, LOW_VOL, MIN_DAYS, VOL_ORDER, excess_p_value, volatility_regime,
)


def _breakdown_case(up_days: int, down_days: int, strategy_daily: float, benchmark_daily: float, seed: int = 1):
    """Getirisi yükselişe yazılan up_days gün, sonra düşüşe yazılan down_days gün; getiriler gürültülü sabit."""
    n = up_days + down_days + 1
    index = pd.bdate_range("2021-01-01", periods=n)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 0.01, n)
    strategy = pd.Series(np.cumprod(1 + strategy_daily + noise), index=index)
    benchmark = pd.Series(np.cumprod(1 + benchmark_daily + noise), index=index)
    regimes = pd.Series([UP] * up_days + [DOWN] * (down_days + 1), index=index, dtype=object)
    return strategy, benchmark, regimes, pd.Series(1, index=index)


def test_breakdown_annualizes_and_marks_short_regimes_insufficient():
    equity, benchmark, regimes, positions = _breakdown_case(200, 22, 0.001, 0.0)
    rows = {row["regime"]: row for row in regime_breakdown(equity, benchmark, regimes, positions)}
    assert MIN_DAYS == 63
    up, down = rows[UP], rows[DOWN]
    assert up["days"] == 200 and up["enough"] is True
    assert up["annual_strategy"] == pytest.approx((1 + up["strategy_return"]) ** (252 / 200) - 1)
    assert up["annual_benchmark"] == pytest.approx((1 + up["benchmark_return"]) ** (252 / 200) - 1)
    assert down["days"] == 22 and down["enough"] is False
    # Az günlü rejimde yıllık getiri ve şans testi yok (22 günü yıllığa çevirmek yanıltır).
    assert down["annual_strategy"] is None and down["p_value"] is None and down["significant"] is None
    assert rows[FLAT]["enough"] is False and rows[FLAT]["max_drawdown"] is None


def test_breakdown_max_drawdown_uses_only_regime_days():
    index = pd.bdate_range("2021-01-01", periods=6)
    regimes = pd.Series([UP, UP, DOWN, DOWN, UP, UP], index=index, dtype=object)
    # Yükseliş günlerinin getirileri: +%10, −%50 (gün 2'nin rejimi önceki kapanışta UP), sonra +%20, …
    equity = pd.Series([1.0, 1.1, 0.55, 0.55, 0.55, 0.66], index=index)
    rows = {row["regime"]: row for row in regime_breakdown(equity, equity, regimes, pd.Series(1, index=index))}
    # UP günleri: 1→1.1 (+10%), 1.1→0.55 (−50%), 0.55→0.66 (+20%, gün 5 UP) → zincir 1.1, 0.55, 0.66 → düşüş −50%
    assert rows[UP]["max_drawdown"] == pytest.approx(-0.5)
    assert rows[DOWN]["max_drawdown"] == pytest.approx(0.0)


def test_excess_p_value_detects_clear_edge_and_not_noise():
    rng = np.random.default_rng(3)
    noise = rng.normal(0, 0.01, 500)
    assert excess_p_value(noise + 0.005) < 0.01  # günde +%0,5 fark, 500 gün: şansla açıklanamaz
    assert excess_p_value(rng.normal(0, 0.01, 500)) > 0.05
    assert excess_p_value(np.zeros(100)) == 1.0  # strateji = al-tut
    assert excess_p_value(np.full(10, 0.01)) is None  # az gün
    # Sabit tohum: aynı girdi aynı p.
    assert excess_p_value(noise) == excess_p_value(noise)


def test_breakdown_significance_is_bonferroni_corrected():
    equity, benchmark, regimes, positions = _breakdown_case(300, 300, 0.004, 0.0)
    rows = {row["regime"]: row for row in regime_breakdown(equity, benchmark, regimes, positions)}
    assert rows[UP]["p_value"] < 0.01 and rows[UP]["significant"] is True
    # İki rejimde test var: düzeltilmiş eşik 0,05 / 2.
    assert rows[DOWN]["p_value"] < 0.025 and rows[DOWN]["significant"] is True
    flat_equity, flat_bench, flat_regimes, flat_pos = _breakdown_case(300, 300, 0.0, 0.0)
    flat_rows = regime_breakdown(flat_equity, flat_bench, flat_regimes, flat_pos)
    assert all(row["significant"] in (False, None) for row in flat_rows)


def test_volatility_regime_splits_calm_and_wild_periods_without_lookahead():
    rng = np.random.default_rng(0)
    n = 700
    daily = np.where(np.arange(n) < 450, rng.normal(0, 0.005, n), rng.normal(0, 0.03, n))
    close = pd.Series(100 * np.exp(np.cumsum(daily)), index=pd.bdate_range("2020-01-01", periods=n))
    regimes = volatility_regime(close)
    # 20 günlük oynaklık + 252 günlük ortanca: 271 gün rejimsiz.
    assert regimes.iloc[:271].isna().all()
    assert regimes.iloc[300:440].isin([LOW_VOL, HIGH_VOL]).all()
    assert (regimes.iloc[480:600] == HIGH_VOL).all()
    assert set(VOL_ORDER) == {HIGH_VOL, LOW_VOL}
    changed = close.copy()
    changed.iloc[500:] *= 0.2
    pd.testing.assert_series_equal(regimes.iloc[:500], volatility_regime(changed).iloc[:500])


def test_breakdown_accepts_volatility_axis():
    rng = np.random.default_rng(0)
    n = 700
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=pd.bdate_range("2020-01-01", periods=n))
    regimes = volatility_regime(close)
    rows = regime_breakdown(close, close, regimes, pd.Series(1, index=close.index), order=VOL_ORDER)
    assert [row["regime"] for row in rows] == list(VOL_ORDER)
    assert [row["name"] for row in rows] == ["Yüksek", "Düşük"]
    assert sum(row["days"] for row in rows) == int(regimes.shift(1).iloc[1:].notna().sum())


def test_volatility_regime_survives_a_missing_close():
    # Tek eksik kapanış oynaklık rejimini bir yıl dondurmasın.
    rng = np.random.default_rng(0)
    n = 700
    daily = np.where(np.arange(n) < 450, rng.normal(0, 0.005, n), rng.normal(0, 0.03, n))
    close = pd.Series(100 * np.exp(np.cumsum(daily)), index=pd.bdate_range("2020-01-01", periods=n))
    gap = close.copy()
    gap.iloc[400] = np.nan
    regimes = volatility_regime(gap)
    assert (regimes.iloc[480:600] == HIGH_VOL).all()


def test_constant_nonzero_excess_has_bootstrap_floor():
    assert excess_p_value(np.full(100, 0.001)) == pytest.approx(1 / 1001)
