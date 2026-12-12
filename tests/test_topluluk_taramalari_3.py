"""G-602 (12.12, Yağız): Topluluk taramaları 3. parça (yaklaşık).

Matriks'in TREND(), DataTrend() ve LASTVALUE()'su bütün veriye bakar; burada her mumdaki değer sadece o muma kadarki
verilerle kurulur. Geleceğe bakmama testi (test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar;
hazır taramaların doğru/yanlış vermesi ve çevirileri test_topluluk_taramalari.py'de bütün grup için denetlenir.
"""

import numpy as np
import pandas as pd
import pytest

from vela.indicators import registry
from vela.indicators.formula import evaluate
from vela.indicators.topluluk_yaklasik import oto_trend, positive_divergence, trend_lines
from vela.scan import presets

NEW = ["trend_cizgisi", "trend_kirilimi", "oto_trend", "oto_trend_kirilimi", "pozitif_uyumsuzluk"]


def _frame(close):
    close = pd.Series(np.asarray(close, dtype=float), index=pd.bdate_range("2024-01-01", periods=len(close)))
    return pd.DataFrame({"open": close, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1e6})


def _falling_peaks_then_breakout():
    """Tepeler 20 (120), 45 (110), 70 (100); dipler 32, 57 (90), 82 (88); sonra 100'e doğrusal çıkış."""
    points = [(0, 100), (20, 120), (32, 90), (45, 110), (57, 90), (70, 100), (82, 88), (110, 106)]
    xs, ys = zip(*points)
    return np.interp(np.arange(111), xs, ys)


def test_falling_trend_line_joins_last_two_peaks_and_flags_the_break_bar():
    frame = _frame(_falling_peaks_then_breakout())
    table = trend_lines(frame["high"], frame["low"], frame["close"], window=200, pivot=5)
    # 75. mumda 70'teki tepe doğrulanır: çizgi 45 (110.5) ile 70 (100.5) tepelerinden geçer
    line = 110.5 + (100.5 - 110.5) / 25 * (np.arange(111) - 45)
    assert table["dusen"].iloc[80] == pytest.approx(line[80])
    breaks = np.flatnonzero(table["dusen_kirdi"].to_numpy())
    assert len(breaks) == 1
    t = int(breaks[0])
    assert frame["close"].iloc[t] > line[t] and frame["close"].iloc[t - 1] <= line[t - 1]
    assert table["yukselen_kirdi"].sum() == 0
    # kırılımdan sonra kapanışlar çizginin üstünde: çizgi artık geçerli değil
    assert table["dusen"].iloc[t + 2:].isna().all()


def test_trend_line_is_not_drawn_before_the_second_peak_is_confirmed():
    frame = _frame(_falling_peaks_then_breakout())
    table = trend_lines(frame["high"], frame["low"], frame["close"], window=200, pivot=5)
    assert table["dusen"].iloc[:50].isna().all()  # 45'teki tepe 50'de doğrulanır
    assert table["dusen"].iloc[50:52].notna().all()


def test_rising_trend_line_from_higher_troughs():
    close = 200 - _falling_peaks_then_breakout()  # ayna görüntüsü: yükselen dipler, sonra aşağı kırılım
    frame = _frame(close)
    table = trend_lines(frame["high"], frame["low"], frame["close"], window=200, pivot=5)
    assert table["yukselen_kirdi"].sum() == 1 and table["dusen_kirdi"].sum() == 0


def test_bad_trend_line_parameters_are_rejected():
    frame = _frame(_falling_peaks_then_breakout())
    with pytest.raises(ValueError):
        trend_lines(frame["high"], frame["low"], frame["close"], window=10, pivot=5)


def _matriks_oto_trend_last_bar(close, window, lag):
    """Matriks formülü, son mum için birebir: regresyon `lag` mum öncesinde biter, sapmalar K[i−lag]'den."""
    c = np.asarray(close, dtype=float)
    n = len(c)
    end = n - 1 - lag
    xs = np.arange(end - window + 1, end + 1)
    slope, intercept = np.polyfit(xs, c[xs], 1)
    bars = np.arange(end - window + 1, n)
    line = intercept + slope * bars
    top = max(0.0, np.max(c[bars - lag] - line))
    bottom = max(0.0, np.max(line - c[bars - lag]))
    return line[-1] + top, line[-1], line[-1] - bottom


def test_oto_trend_matches_matriks_formula_on_every_last_bar():
    rng = np.random.default_rng(7)
    close = 100 + np.cumsum(rng.normal(0, 1, 260))
    table = oto_trend(pd.Series(close), window=144, lag=5)
    for n in (160, 200, 260):
        upper, middle, lower = _matriks_oto_trend_last_bar(close[:n], 144, 5)
        assert table["ust"].iloc[n - 1] == pytest.approx(upper)
        assert table["orta"].iloc[n - 1] == pytest.approx(middle)
        assert table["alt"].iloc[n - 1] == pytest.approx(lower)
    assert table["ust"].iloc[:144 + 10].isna().all()


def test_oto_trend_flags_close_above_upper_line():
    rng = np.random.default_rng(3)
    close = np.concatenate([100 + rng.normal(0, 0.5, 200), [100.0, 130.0]])
    table = oto_trend(pd.Series(close), window=144, lag=5)
    assert table["yukari_kirdi"].iloc[-1] == 1 and table["asagi_kirdi"].iloc[-1] == 0
    assert table["yukari_kirdi"].iloc[-2] == 0


def _divergence_example(second_close):
    """Göstergenin dipleri 20 (30) ve 35 (40); fiyat aynı mumlarda 100 ve `second_close`."""
    n = 40
    indicator = np.full(n, 60.0)
    indicator[18:23] = [50, 40, 30, 40, 50]
    indicator[33:38] = [55, 48, 40, 48, 55]
    close = np.full(n, 110.0)
    close[20], close[35] = 100.0, second_close
    index = pd.bdate_range("2024-01-01", periods=n)
    return positive_divergence(pd.Series(indicator, index=index), pd.Series(close, index=index))


def test_positive_divergence_needs_lower_price_and_higher_indicator_trough():
    found = _divergence_example(95.0)
    assert found.iloc[36] == 0  # 35'teki dip 37'de doğrulanır
    assert found.iloc[37] == 1 and found.iloc[39] == 1
    assert _divergence_example(99.0).iloc[37] == 0  # fiyat %2 daha düşük değil


def test_new_indicators_are_registered_with_titles_and_break_flags_in_a_panel():
    for name in NEW:
        assert registry.get(name).title
    assert registry.get("trend_cizgisi").display == registry.get("oto_trend").display == "fiyat"
    assert registry.get("trend_kirilimi").display == registry.get("oto_trend_kirilimi").display == "panel"


def test_divergence_total_is_sum_of_nine_indicators():
    rng = np.random.default_rng(11)
    frame = _frame(100 + np.cumsum(rng.normal(0, 1, 300)))
    table = registry.compute("pozitif_uyumsuzluk", frame)
    parts = ["rsi", "cci", "mfi", "macd", "di", "karma", "obv", "ult", "mo"]
    assert (table["toplam"] == table[parts].sum(axis=1)).all()
    assert table["toplam"].max() <= 9


def test_part_three_scans_are_in_the_community_group_and_breakout_scan_uses_flag():
    ids = {item["id"] for group in presets.catalog() for item in group["items"]}
    assert {"tt_duseni_kiranlar", "tt_yukseleni_kiranlar", "tt_ucgen", "tt_oto_trend_yukari", "tt_oto_trend_asagi",
            "tt_pozitif_uyumsuzluk"} <= ids
    frame = _frame(_falling_peaks_then_breakout())
    flags = registry.compute("trend_kirilimi", frame)["dusen_kirdi"].to_numpy()
    t = int(np.flatnonzero(flags)[0])
    scan = presets.render("tt_duseni_kiranlar", [3])
    assert evaluate(scan, frame.iloc[:t + 1]).iloc[-1]
    assert evaluate(scan, frame.iloc[:t + 3]).iloc[-1]
    assert not evaluate(scan, frame.iloc[:t + 4]).iloc[-1]
    assert not evaluate(scan, frame.iloc[:t]).iloc[-1]


def test_divergence_on_negative_indicator_needs_a_higher_trough():
    n = 40
    index = pd.bdate_range("2024-01-01", periods=n)
    close = np.full(n, 110.0)
    close[20], close[35] = 100.0, 95.0
    for second, expected in ((-102.0, 0), (-90.0, 1)):  # daha düşük dip uyumsuzluk değil; −90 > −101 + %2
        indicator = np.full(n, 0.0)
        indicator[18:23] = [-80, -90, -101, -90, -80]
        indicator[33:38] = [-80, -85, second, -85, -80]
        found = positive_divergence(pd.Series(indicator, index=index), pd.Series(close, index=index))
        assert found.iloc[37] == expected


def test_divergence_total_is_the_first_column_for_strategy_code():
    rng = np.random.default_rng(5)
    table = registry.compute("pozitif_uyumsuzluk", _frame(100 + np.cumsum(rng.normal(0, 1, 120))))
    assert list(table.columns) == registry.get("pozitif_uyumsuzluk").outputs


def test_oto_trend_scan_window_and_lag_have_safe_minimums():
    with pytest.raises(ValueError):
        presets.render("tt_oto_trend_yukari", [2])
    assert presets.render("tt_oto_trend_yukari", [3])
    with pytest.raises(ValueError):
        oto_trend(pd.Series(np.arange(200.0)), window=144, lag=0)
