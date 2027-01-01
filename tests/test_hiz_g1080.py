"""G-1080: ağırlıklı ortalamalar, regresyon ve topluluk göstergeleri mum başına Python işi yapmaz; sonuç eskisiyle aynı.

Eski hesaplar bu dosyada referans olarak durur (`reference_*`): her pencere ya da her mum için ayrı Python çağrısı
yapıyorlardı (25 yıllık veride 124 göstergenin süresinin yarısından fazlası). Yenileri bütün pencereleri tek seferde
hesaplar. Karşılaştırma son basamağa kadardır (`check_exact`); tek istisna Oto Trend'in çizgileridir: regresyon
`np.polyfit` yerine kapalı formülle hesaplandığından son basamaklar oynayabilir, kırılım işaretleri yine birebir
aynıdır.

Hız süreyle değil yapılan işle ölçülür (`python_calls`, G-670): makineye ve yüke göre değişmez.
"""

import math

import numpy as np
import pandas as pd
import pytest

from tests.test_hiz_g670 import daily_frame, python_calls
from vela.indicators import extra
from vela.indicators import topluluk_yaklasik as topluluk
from vela.indicators.macd import macd
from vela.indicators.rsi import rsi


# ---------- Eski hesaplar (G-1080 öncesi kod, aynen) ----------

def reference_wma(series: pd.Series, window: int) -> pd.Series:
    weights = np.arange(1, window + 1, dtype=float)
    total = weights.sum()
    return series.rolling(window).apply(lambda values: float(np.dot(values, weights) / total), raw=True)


def reference_alma(close: pd.Series, window: int, offset: float = 0.85, sigma: float = 6.0) -> pd.Series:
    center, width = offset * (window - 1), window / sigma
    weights = np.exp(-((np.arange(window) - center) ** 2) / (2 * width * width))
    weights /= weights.sum()
    return close.rolling(window).apply(lambda values: float(np.dot(values, weights)), raw=True)


def reference_linreg_end(series: pd.Series, window: int) -> tuple[pd.Series, pd.Series]:
    x = np.arange(window, dtype=float)
    x_mean = x.mean()
    x_var = ((x - x_mean) ** 2).sum()

    def end(values):
        slope = np.dot(x - x_mean, values - values.mean()) / x_var
        return values.mean() + slope * (x[-1] - x_mean)

    def resid_std(values):
        slope = np.dot(x - x_mean, values - values.mean()) / x_var
        fitted = values.mean() + slope * (x - x_mean)
        return float(np.sqrt(np.mean((values - fitted) ** 2)))

    rolling = series.rolling(window)
    return rolling.apply(end, raw=True), rolling.apply(resid_std, raw=True)


def reference_fisher(high: pd.Series, low: pd.Series, window: int) -> pd.DataFrame:
    median = (high + low) / 2
    highest = median.rolling(window).max().to_numpy(dtype=float)
    lowest = median.rolling(window).min().to_numpy(dtype=float)
    values = median.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    level = fish = 0.0
    for i in range(len(values)):
        if np.isnan(highest[i]) or np.isnan(values[i]):
            level = fish = 0.0  # boşluktan sonra baştan başlar
            continue
        spread = highest[i] - lowest[i]
        position = (values[i] - lowest[i]) / spread if spread > 0 else 0.5
        level = min(max(0.66 * (position - 0.5) + 0.67 * level, -0.999), 0.999)
        fish = 0.5 * math.log((1 + level) / (1 - level)) + 0.5 * fish
        out[i] = fish
    line = pd.Series(out, index=high.index)
    return pd.DataFrame({"fisher": line, "trigger": line.shift(1)}, index=high.index)


def reference_pivots(values: np.ndarray, k: int, high: bool) -> np.ndarray:
    n = len(values)
    out = []
    for i in range(k, n - k):
        window = values[i - k:i + k + 1]
        if np.isnan(window).any():
            continue
        centre = values[i]
        others = np.delete(window, k)
        if (high and centre > others.max()) or (not high and centre < others.min()):
            out.append(i)
    return np.array(out, dtype=int)


def _line_at(p1, v1, p2, v2, x):
    return v1 + (v2 - v1) / (p2 - p1) * (np.asarray(x) - p1)


def reference_trend_lines(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 200, pivot: int = 5,
                          gap: int = 10) -> pd.DataFrame:
    h, lo, c = (s.to_numpy(dtype=float) for s in (high, low, close))
    n = len(c)
    result = {name: np.full(n, np.nan) for name in ("dusen", "yukselen")}
    broke = {name: np.zeros(n) for name in ("dusen_kirdi", "yukselen_kirdi")}
    for values, side, flag, falling in ((h, "dusen", "dusen_kirdi", True), (lo, "yukselen", "yukselen_kirdi", False)):
        pivots = reference_pivots(values, pivot, high=falling)
        confirmed_at = pivots + pivot
        for t in range(n):
            known = pivots[(confirmed_at <= t) & (pivots >= t - window)]
            if len(known) < 2:
                continue
            p2 = known[-1]
            older = [p for p in known[:-1] if p2 - p >= gap
                     and (values[p] > values[p2] if falling else values[p] < values[p2])]
            if not older:
                continue
            p1 = older[-1]
            span = np.arange(p1 + 1, t)
            line = _line_at(p1, values[p1], p2, values[p2], span)
            closes = c[p1 + 1:t]
            valid = np.all(closes <= line) if falling else np.all(closes >= line)
            if not valid:
                continue
            now = _line_at(p1, values[p1], p2, values[p2], t)
            before = _line_at(p1, values[p1], p2, values[p2], t - 1)
            result[side][t] = now
            if falling:
                broke[flag][t] = float(c[t] > now and c[t - 1] <= before)
            else:
                broke[flag][t] = float(c[t] < now and c[t - 1] >= before)
    return pd.DataFrame({**result, **broke}, index=close.index)


def reference_oto_trend(close: pd.Series, window: int = 144, lag: int = 5) -> pd.DataFrame:
    c = close.to_numpy(dtype=float)
    n = len(c)
    cols = {name: np.full(n, np.nan) for name in ("ust", "orta", "alt")}
    up, down = np.zeros(n), np.zeros(n)
    x = np.arange(window, dtype=float)
    for t in range(window + 2 * lag, n):
        end = t - lag  # regresyonun son mumu
        start = end - window + 1
        sample = c[start:end + 1]
        if np.isnan(sample).any():
            continue
        slope, intercept = np.polyfit(x, sample, 1)
        bars = np.arange(start, t + 1)
        line = intercept + slope * (bars - start)
        shifted = c[bars - lag]
        top = max(0.0, float(np.nanmax(shifted - line)))
        bottom = max(0.0, float(np.nanmax(line - shifted)))
        mid_now, mid_before = line[-1], line[-2]
        cols["orta"][t], cols["ust"][t], cols["alt"][t] = mid_now, mid_now + top, mid_now - bottom
        up[t] = float(c[t] > mid_now + top and c[t - 1] <= mid_before + top)
        down[t] = float(c[t] < mid_now - bottom and c[t - 1] >= mid_before - bottom)
    return pd.DataFrame({**cols, "yukari_kirdi": up, "asagi_kirdi": down}, index=close.index)


def reference_positive_divergence(indicator: pd.Series, close: pd.Series, pivot: int = 2, recent: int = 10,
                                  apart: int = 10, window: int = 50) -> pd.Series:
    values = indicator.to_numpy(dtype=float)
    c = close.to_numpy(dtype=float)
    n = len(values)
    out = np.zeros(n)
    lows = reference_pivots(values, pivot, high=False)
    confirmed_at = lows + pivot
    for t in range(n):
        known = lows[(confirmed_at <= t) & (lows >= t - window)]
        if len(known) < 2:
            continue
        p2, p1 = known[-1], known[-2]
        if t - p2 >= recent or p2 - p1 <= apart:
            continue
        out[t] = float(c[p2] < c[p1] * 0.98 and values[p2] > values[p1] + abs(values[p1]) * 0.02)
    return pd.Series(out, index=close.index)


# ---------- Deneme verisi ----------

KINDS = ("duz", "bosluklu", "kisa", "kurus", "sonsuz")


def bars(kind: str, seed: int, days: int = 900) -> pd.DataFrame:
    """Rastgele mumlar. bosluklu: boş günler; kisa: birkaç mum; kurus: kuruşa yuvarlı ve hiç oynamayan dönemli
    (eşit tepeler, düz pencereler); sonsuz: bir değer sonsuz (pandas'ın kayan penceresi onu boş sayar)."""
    rng = np.random.default_rng(seed)
    if kind == "kisa":
        days = int(rng.integers(0, 40))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, days)))
    frame = pd.DataFrame({"open": close * (1 + rng.normal(0, 0.004, days)),
                          "high": close * (1 + np.abs(rng.normal(0, 0.01, days))),
                          "low": close * (1 - np.abs(rng.normal(0, 0.01, days))), "close": close,
                          "volume": rng.integers(1_000, 9_000, days).astype(float)},
                         index=pd.bdate_range("2015-01-01", periods=days, name="date"))
    if kind == "bosluklu":
        frame.iloc[rng.choice(days, 25, replace=False)] = np.nan
    if kind == "kurus":
        frame = frame.round(2)
        still = int(rng.integers(100, days - 250))
        frame.iloc[still:still + 220, :4] = frame["close"].iloc[still]
    if kind == "sonsuz":
        frame.iloc[int(rng.integers(50, days - 50)), :4] = np.inf
    return frame


def all_bars():
    return [(kind, seed, bars(kind, 10 * seed + number)) for number, kind in enumerate(KINDS) for seed in range(3)]


def same(new, old) -> None:
    """Son basamağa kadar aynı: değerler, boşlar, sıra, adlar."""
    if isinstance(new, pd.Series):
        pd.testing.assert_series_equal(new, old, check_exact=True)
    else:
        pd.testing.assert_frame_equal(new, old, check_exact=True)


# ---------- Sonuç eskisiyle aynı ----------

@pytest.mark.parametrize("window", [1, 2, 9, 20, 55])
def test_weighted_averages_equal_the_per_window_calculation_to_the_last_digit(window):
    for kind, seed, frame in all_bars():
        close = frame["close"].rename("kapanis")  # serinin adı da korunur
        same(extra.wma(close, window), reference_wma(close, window))
        same(extra.alma(close, window), reference_alma(close, window))
        same(extra.alma(close, window, offset=0.3, sigma=2.5), reference_alma(close, window, 0.3, 2.5))


def test_indicators_built_on_the_weighted_average_do_not_change():
    """Hull ve Coppock ağırlıklı ortalamanın üstüne kurulu; Coppock'un girdisinde sonsuz değer de olabilir (ROC)."""
    for kind, seed, frame in all_bars():
        close = frame["close"]
        half, full = reference_wma(close, 10), reference_wma(close, 20)
        same(extra.hma(close, 20), reference_wma(2 * half - full, 4))
        same(extra.coppock(close, 14, 11, 10), reference_wma(extra.roc(close, 14) + extra.roc(close, 11), 10))


@pytest.mark.parametrize("window", [2, 5, 50, 200])
def test_regression_channel_equals_the_per_window_calculation_to_the_last_digit(window):
    for kind, seed, frame in all_bars():
        close = frame["close"]
        mid, spread = reference_linreg_end(close, window)
        same(extra.linreg(close, window, 2.0),
             pd.DataFrame({"mid": mid, "upper": mid + 2.0 * spread, "lower": mid - 2.0 * spread}, index=close.index))
        end, none = extra._linreg_end(close, window, spread=False)
        same(end, mid)
        assert none is None


@pytest.mark.parametrize("window", [1, 9, 10, 55])
def test_fisher_equals_the_old_loop_to_the_last_digit(window):
    for kind, seed, frame in all_bars():
        same(extra.fisher(frame["high"], frame["low"], window), reference_fisher(frame["high"], frame["low"], window))


def test_window_must_still_be_a_whole_number():
    """pandas'ın kayan penceresi 20.0 ya da 20.5'i reddediyordu; aynı ret sürer."""
    close = bars("duz", 1, 80)["close"]
    for call in (lambda: extra.wma(close, 20.0), lambda: extra.alma(close, 9.5), lambda: extra.linreg(close, 50.0),
                 lambda: extra.wma(close, 0)):
        with pytest.raises(ValueError):
            call()


@pytest.mark.parametrize("k", [1, 2, 5, 9])
def test_pivots_equal_the_bar_by_bar_search(k):
    for kind, seed, frame in all_bars():
        for column, high in (("high", True), ("low", False), ("close", True)):
            values = frame[column].to_numpy(dtype=float)
            found = topluluk._pivots(values, k, high=high)
            assert found.dtype == reference_pivots(values, k, high).dtype
            assert np.array_equal(found, reference_pivots(values, k, high))


@pytest.mark.parametrize("window, pivot, gap", [(200, 5, 10), (60, 2, 10), (20, 1, 10), (300, 8, 10), (40, 3, 4)])
def test_trend_lines_equal_the_bar_by_bar_calculation_to_the_last_digit(window, pivot, gap):
    for kind, seed, frame in all_bars():
        new = topluluk.trend_lines(frame["high"], frame["low"], frame["close"], window, pivot, gap)
        same(new, reference_trend_lines(frame["high"], frame["low"], frame["close"], window, pivot, gap))


def test_trend_lines_are_really_drawn_and_broken_in_the_test_data():
    """Karşılaştırma boş tabloları karşılaştırmıyor: çizgi de kırılım da var."""
    table = topluluk.trend_lines(*(bars("duz", 3)[k] for k in ("high", "low", "close")), window=60, pivot=2)
    assert table["dusen"].notna().sum() > 50 and table["yukselen"].notna().sum() > 50
    assert table["dusen_kirdi"].sum() > 0 and table["yukselen_kirdi"].sum() > 0


@pytest.mark.parametrize("settings", [{}, {"pivot": 1, "recent": 5, "apart": 3, "window": 30},
                                      {"pivot": 3, "recent": 25, "apart": 0, "window": 400}])
def test_positive_divergence_equals_the_bar_by_bar_calculation(settings):
    hits = 0
    for kind, seed, frame in all_bars():
        close = frame["close"]
        for line in (rsi(close, 14), macd(close, 12, 26, 9)["macd"], 100 * close / close.shift(9)):
            new = topluluk.positive_divergence(line, close, **settings)
            same(new, reference_positive_divergence(line, close, **settings))
            hits += int(new.sum())
    assert hits > 0  # uyumsuzluk gerçekten bulunuyor


def test_divergence_table_keeps_its_columns_and_total():
    frame = bars("duz", 5)
    table = topluluk.divergence_table(frame)
    assert list(table.columns) == ["toplam", "rsi", "cci", "mfi", "macd", "di", "karma", "obv", "ult", "mo"]
    same(table["rsi"].rename(None), reference_positive_divergence(rsi(frame["close"], 14), frame["close"]))
    assert table["toplam"].equals(table.drop(columns="toplam").sum(axis=1))


@pytest.mark.parametrize("window, lag", [(144, 5), (20, 1), (3, 2), (50, 12)])
def test_oto_trend_breakouts_are_identical_and_lines_agree_to_twelve_digits(window, lag):
    lines, flags = ["ust", "orta", "alt"], ["yukari_kirdi", "asagi_kirdi"]
    breaks = 0
    for kind, seed, frame in all_bars():
        close = frame["close"]
        new, old = topluluk.oto_trend(close, window, lag), reference_oto_trend(close, window, lag)
        same(new[flags], old[flags])
        assert new[lines].isna().equals(old[lines].isna())
        pd.testing.assert_frame_equal(new[lines], old[lines], check_exact=False, rtol=1e-12, atol=0)
        breaks += int(new[flags].to_numpy().sum())
    assert breaks > 0


def test_oto_trend_on_a_price_that_does_not_move_decides_like_the_old_loop():
    """Hiç oynamayan fiyatta kapanış tam çizginin üstündedir: kırılımı son basamak belirler. Kapanışın çizgiye
    değdiği mumlar eski yöntemle (mum başına regresyon) hesaplanır: orada çizgiler de son basamağa kadar aynıdır."""
    lines, flags = ["ust", "orta", "alt"], ["yukari_kirdi", "asagi_kirdi"]
    touching = 0
    for step, level in enumerate((7.25, 13.37, 1042.6)):
        rng = np.random.default_rng(step)
        moving = pd.Series(np.concatenate([level + rng.normal(0, 0.3, 40), np.full(120, level),
                                           level + np.cumsum(rng.normal(0, 0.2, 60)), np.full(90, level + 1.01)]))
        for close, window, lag in ((moving, 20, 3), (moving.round(1), 30, 5)):
            new, old = topluluk.oto_trend(close, window, lag), reference_oto_trend(close, window, lag)
            same(new[flags], old[flags])
            pd.testing.assert_frame_equal(new[lines], old[lines], check_exact=False, rtol=1e-12, atol=0)
            on_a_line = ((close - old["ust"]).abs() <= 1e-12 * close) | ((close - old["alt"]).abs() <= 1e-12 * close)
            same(new[on_a_line], old[on_a_line])
            touching += int(on_a_line.sum())
    assert touching > 300


def test_oto_trend_with_an_infinite_close_gives_what_the_old_loop_gave():
    """Sonsuz kapanışlı pencerede regresyon boş çıkar; o mumlar eski yöntemle hesaplanır."""
    close = bars("sonsuz", 2)["close"]
    new, old = topluluk.oto_trend(close, 20, 3), reference_oto_trend(close, 20, 3)
    same(new[["yukari_kirdi", "asagi_kirdi"]], old[["yukari_kirdi", "asagi_kirdi"]])
    pd.testing.assert_frame_equal(new, old, check_exact=False, rtol=1e-12, atol=0)
    assert old["orta"].iloc[23:].isna().sum() > 20  # sonsuz değerin girdiği pencereler


# ---------- Mum başına Python işi yok ----------

def test_weighted_averages_and_regression_do_no_python_work_per_window():
    close = daily_frame()["close"]  # 6.457 mum; eski sayılar aynı veride ölçüldü
    assert python_calls(extra.wma, close, 20) < 400  # eski: 12.980 (pencere başına 2 çağrı)
    assert python_calls(extra.alma, close, 9) < 400  # eski: 13.002
    assert python_calls(extra.hma, close, 20) < 1_500  # eski: üç ağırlıklı ortalama, ~39.000
    assert python_calls(extra.linreg, close, 50) < 1_500  # eski: 102.723


def test_community_indicators_do_no_python_work_per_bar():
    frame = daily_frame()
    high, low, close = frame["high"], frame["low"], frame["close"]
    values = close.to_numpy(dtype=float)
    assert python_calls(topluluk._pivots, values, 5, True) < 200  # eski: 25.790
    assert python_calls(topluluk.positive_divergence, rsi(close, 14), close) < 1_000  # eski: ~27.000
    assert python_calls(topluluk.oto_trend, close) < 5_000  # eski: 176.722 (mum başına bir regresyon)
    # Trend çizgisinde iş mum sayısıyla değil tepe/dip sayısıyla artar (25 yılda birkaç yüz).
    assert python_calls(topluluk.trend_lines, high, low, close) < 20_000  # eski: 108.142
