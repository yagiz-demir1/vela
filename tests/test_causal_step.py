"""G-140: nedensellik tek adım motoru (X → Y koşullu olasılık)."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import step


def _panel(n=1500, seed=0, link=0.0):
    """İki sembol: B'nin ertesi gün getirisi A'nın bugünkü getirisine `link` ile bağlı."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2010-01-04", periods=n)
    ra = rng.normal(0, 0.01, n)
    rb = rng.normal(0, 0.01, n)
    rb[1:] += link * ra[:-1]
    flag = np.zeros(n)
    flag[::50] = 1.0
    return pd.DataFrame({"close:A": 100 * np.cumprod(1 + ra), "close:B": 100 * np.cumprod(1 + rb),
                         "olay:X": flag}, index=days)


def test_event_uses_only_past_data():
    panel = _panel()
    cut = panel.index[900]
    full = step.event(panel, "close:A", direction="down", quantile=0.1, window=252)
    changed = panel.copy()
    changed.loc[changed.index > cut, "close:A"] *= 3.0
    partial = step.event(changed, "close:A", direction="down", quantile=0.1, window=252)
    pd.testing.assert_series_equal(full.loc[:cut], partial.loc[:cut])


def test_event_needs_full_window_and_hits_about_the_quantile():
    panel = _panel()
    ev = step.event(panel, "close:A", direction="down", quantile=0.1, window=252)
    assert ev.iloc[:252].isna().all()
    rate = ev.dropna().mean()
    assert 0.06 < rate < 0.14


def test_calendar_event_column_is_its_flag():
    panel = _panel()
    ev = step.event(panel, "olay:X")
    assert ev.sum() == panel["olay:X"].sum()


def test_outcome_lag_must_be_at_least_one_day():
    with pytest.raises(ValueError):
        step.outcome(_panel(), "B", lag=(0, 1))


def test_outcome_is_forward_return_sign():
    panel = _panel()
    out = step.outcome(panel, "B", lag=(1, 3), direction="up")
    close = panel["close:B"]
    expected = (close.shift(-3) / close - 1) > 0
    day = panel.index[100]
    assert bool(out[day]) == bool(expected[day])
    assert out.iloc[-3:].isna().all()


def test_market_adjusted_outcome_subtracts_index():
    panel = _panel()
    panel["close:B"] = panel["close:A"] * 1.0  # B = piyasa ile aynı → arındırılmış getiri 0
    out = step.outcome(panel, "B", lag=(1, 1), direction="up", market="A")
    assert out.dropna().sum() == 0


def test_strong_link_is_detected_with_small_p_value():
    panel = _panel(link=0.8, seed=1)
    res = step.run_step(panel, "close:A", "B", direction="down", quantile=0.1, lag=(1, 1), outcome_direction="down")
    assert res["n"] >= 80
    assert res["p_cond"] > res["base_rate"] + 0.15
    assert res["ci"][0] <= res["p_cond"] <= res["ci"][1]
    assert res["p_value"] < 0.01


def test_no_link_is_not_significant():
    panel = _panel(link=0.0, seed=2)
    res = step.run_step(panel, "close:A", "B", direction="down", quantile=0.1, lag=(1, 1), outcome_direction="down")
    assert res["p_value"] > 0.05
    assert abs(res["lift"]) < 0.15


def test_overlapping_windows_are_not_double_counted():
    panel = _panel()
    ev = pd.Series(1.0, index=panel.index)  # her gün olay
    res = step.stats(ev, step.outcome(panel, "B", lag=(1, 5)))
    assert res["n"] <= len(panel) // 5 + 1


def test_small_sample_is_flagged():
    panel = _panel(n=400)
    res = step.run_step(panel, "olay:X", "B", lag=(1, 1))
    assert res["n"] < 30
    assert res["yetersiz"] is True


def test_wilson_interval_known_value():
    low, high = step.wilson(50, 100)
    assert low == pytest.approx(0.4038, abs=1e-3)
    assert high == pytest.approx(0.5962, abs=1e-3)


def test_level_columns_are_refused_for_prices():
    with pytest.raises(ValueError):
        step.event(_panel(), "close:A", kind="level")


def test_holiday_at_window_end_gives_no_outcome():
    panel = _panel()
    holiday = panel.index[200]
    panel.loc[holiday, "close:B"] = np.nan
    out = step.outcome(panel, "B", lag=(1, 1))
    assert np.isnan(out[panel.index[199]])
    assert not np.isnan(out[panel.index[198]])


def test_analytic_p_value_is_always_reported_and_used_when_no_permutations():
    """G-143: tarama ve FDR için normal yaklaşımı; kaydırma testi ayrıca."""
    panel = _panel(link=0.8, seed=1)
    ev = step.event(panel, "close:A", direction="down")
    out = step.outcome(panel, "B", direction="down")
    full = step.stats(ev, out)
    fast = step.stats(ev, out, permutations=0)
    assert 0 <= full["p_analytic"] <= 1 and full["p_analytic"] < 0.01
    assert fast["p_value"] == fast["p_analytic"] == full["p_analytic"]


def _clustered_null(seed: int, *, n: int = 3000, persistence: float = 0.8) -> tuple[pd.Series, pd.Series]:
    """G-147: X ile Y arasında bağ yok, ama olaylar kümelenir (15 günlük patlamalar) ve sonuç kalıcıdır (faiz gibi
    uzun artış/indirim dönemleri). Kümelenmeyi saymayan p-değeri burada sahte bağ bulur."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2005-01-03", periods=n)
    flag = np.zeros(n)
    for start in np.flatnonzero(rng.random(n) < 0.01):
        flag[start:start + 15] = rng.random(len(flag[start:start + 15])) < 0.5
    regime = np.sign(np.sin(np.arange(n) / rng.uniform(40, 90) + rng.uniform(0, 6)))
    rate = np.cumsum(np.where(rng.random(n) < persistence, regime * 0.25, 0.0))
    panel = pd.DataFrame({"olay:E": flag, "faiz:Y": rate}, index=days)
    return step.event(panel, "olay:E"), step.outcome(panel, "faiz:Y", lag=(1, 1), direction="up")


def test_analytic_p_value_keeps_false_alarm_rate_when_events_cluster_and_outcome_persists():
    """G-147: bağ yokken p < 0,05 oranı %5 civarında kalmalı (FDR'ye giren p bu). Eski normal yaklaşımı ~%35 veriyordu."""
    false_alarms = sum(step.stats(*_clustered_null(seed), permutations=0)["p_analytic"] < 0.05 for seed in range(60))
    assert false_alarms / 60 <= 0.10


def test_design_effect_is_reported_and_close_to_one_for_independent_outcomes():
    """G-147: kümelenme düzeltmesi bağımsız sonuçta neredeyse hiç ceza kesmez (gerçek bağ yine bulunur)."""
    panel = _panel(link=0.8, seed=1)
    res = step.stats(step.event(panel, "close:A", direction="down"), step.outcome(panel, "B", direction="down"),
                     permutations=0)
    assert 1.0 <= res["design_effect"] < 1.3
    assert res["p_analytic"] < 0.01
    clustered = step.stats(*_clustered_null(3), permutations=0)
    assert clustered["design_effect"] > 2  # kalıcı sonuç + kümelenmiş olay: etkin örnek sayısı çok daha küçük


def _reference_shift_extremes(e, o, spacing, shifts, base, observed):
    """G-150: kaydırma testinin eski (yavaş, döngülü) hâli; yeni hızlı hâl bununla birebir aynı sayıyı vermeli."""
    extreme = 0
    for shift in shifts:
        picked = step._spaced(np.flatnonzero(np.roll(e, shift)), spacing)
        if len(picked) and abs(o[picked].mean() - base) >= observed - 1e-12:
            extreme += 1
    return extreme


@pytest.mark.parametrize("density,spacing", [(0.1, 1), (0.1, 3), (0.5, 3), (0.9, 5), (0.02, 20), (1.0, 2)])
def test_fast_shift_test_matches_the_reference_loop(density, spacing):
    rng = np.random.default_rng(int(density * 100) + spacing)
    days = 1500
    e = rng.random(days) < density
    o = rng.random(days) < 0.45
    base = float(o.mean())
    chosen = step._spaced(np.flatnonzero(e), spacing)
    observed = abs(o[chosen].mean() - base)
    shifts = rng.integers(spacing, days - spacing, size=300)
    fast = step._shift_extremes(e, o, spacing, shifts, base, observed)
    assert fast == _reference_shift_extremes(e, o, spacing, shifts, base, observed)


def test_shift_test_on_dense_events_is_fast():
    """G-150: zincirin ara adımlarında olay günlerin yarısı olabilir; 7000 gün, 1000 kaydırma < 0,3 sn (eskisi ~0,6 sn)."""
    import time

    rng = np.random.default_rng(0)
    days = pd.bdate_range("2000-01-03", periods=7000)
    ev = pd.Series((rng.random(7000) < 0.5).astype(float), index=days)
    out = pd.Series((rng.random(7000) < 0.5).astype(float), index=days)
    began = time.perf_counter()
    step.stats(ev, out, spacing=3)
    assert time.perf_counter() - began < 0.3


def test_design_effect_matches_the_pairwise_sum():
    """G-150: hızlı (FFT ile çift sayma) kümelenme katsayısı, çiftler üzerinden doğrudan toplamla aynı."""
    rng = np.random.default_rng(5)
    o = np.cumsum(rng.normal(size=2000)) > 0  # kalıcı sonuç
    chosen = step._spaced(np.flatnonzero(rng.random(2000) < 0.2), 3)
    x = o - o.mean()
    acf = np.array([x[: len(x) - k] @ x[k:] for k in range(step.MAX_LAG + 1)]) / (x @ x)
    acf *= 1 - np.arange(step.MAX_LAG + 1) / (step.MAX_LAG + 1)
    total = sum(acf[b - a] for i, a in enumerate(chosen) for b in chosen[i + 1:] if b - a <= step.MAX_LAG)
    assert step.design_effect(o, chosen) == pytest.approx(max(1.0, 1 + 2 * total / len(chosen)), rel=1e-9)


def test_step_like_series_count_only_days_the_value_really_moved():
    """G-476: faiz gibi çoğu gün değişmeyen seride eşik sıfır çıkar; değişmeyen gün "sert düşüş" sayılmamalı
    (gerçek tabloda TCMB faizinin 2.983 gününün 2.965'i olay sayılıyordu)."""
    days = pd.bdate_range("2015-01-01", periods=1000)
    rate = pd.Series(10.0, index=days)
    for position, change in ((300, -0.5), (400, 1.0), (500, -0.5), (600, 1.0), (700, -0.5)):
        rate.iloc[position:] += change
    panel = pd.DataFrame({"faiz:TRY": rate})
    down = step.event(panel, "faiz:TRY", direction="down")
    up = step.event(panel, "faiz:TRY", direction="up")
    assert list(days[(down > 0.5).to_numpy()]) == [days[300], days[500], days[700]]  # sadece indirim günleri
    assert list(days[(up > 0.5).to_numpy()]) == [days[400], days[600]]  # sadece artırım günleri
    assert down.iloc[:252].isna().all() and down.iloc[260] == 0.0  # eşik yine dolu pencere ister


def test_price_events_are_unchanged_by_the_real_move_rule():
    """Fiyat serisinde uç dilimin eşiği zaten sıfırdan uzaktır: olay günleri eski tanımla aynıdır."""
    rng = np.random.default_rng(4)
    days = pd.bdate_range("2015-01-01", periods=1500)
    close = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, len(days))), index=days)
    panel = pd.DataFrame({"close:A": close})
    ret = close / close.shift(1) - 1
    for direction, q in (("down", 0.1), ("up", 0.9)):
        threshold = ret.dropna().rolling(252, min_periods=252).quantile(q).shift(1).reindex(days)
        old = (ret <= threshold) if direction == "down" else (ret >= threshold)
        new = step.event(panel, "close:A", direction=direction) > 0.5
        assert new.equals(old) and int(new.sum()) > 100
