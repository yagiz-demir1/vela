"""Dördüncü gösterge paketi (24.12, Yağız; G-1440): bilinen 20 klasik gösterge.

Trend: SMMA, Alligator, ortalama zarfı, EMA şeridi, ATR takip eden stop, fraktal seviyeleri.
Momentum: Schaff trend döngüsü (STC), TSI, KST, Chande (CMO), WaveTrend, verimlilik oranı.
Hacim: göreli hacim, Ease of Movement, PVT, Klinger.
Oynaklık: ATR yüzdesi, Yang-Zhang, Mass endeksi, zirveden düşüş.

Hepsi sadece geçmiş mumlara bakar. Grafikte ileri kaydırılan (Alligator) ya da geriye çizilen (fraktal) göstergeler
burada bilindikleri mumdan itibaren değer alır. Kayıt dosyanın sonunda.
"""

import math

import numpy as np
import pandas as pd

from vela.indicators.atr import atr
from vela.indicators.extra import bars_per_year_each, roc
from vela.indicators.moving_averages import ema, sma
from vela.indicators.definitions import IndicatorDef, register

EOM_SCALE = 1e8  # Ease of Movement'ta hacim böleni (StockCharts ölçeği)


def _check(*windows: int) -> None:
    if min(windows) < 1:
        raise ValueError("Uzunluk 1'den küçük olamaz.")


def _check_order(fast: int, slow: int) -> None:
    _check(fast, slow)
    if fast >= slow:
        raise ValueError("Hızlı uzunluk yavaştan küçük olmalı.")


# --- Trend -------------------------------------------------------------------------------------------------

def smma(series: pd.Series, window: int = 14) -> pd.Series:
    """Yumuşatılmış (Wilder) ortalama: ilk değer basit ortalama, sonra (önceki · (n − 1) + yeni) / n."""
    _check(window)
    filled = series.dropna()
    if len(filled) < window:
        return pd.Series(np.nan, index=series.index)
    seeded = filled.iloc[window - 1:].astype(float).copy()
    seeded.iloc[0] = filled.iloc[:window].mean()
    return seeded.ewm(alpha=1 / window, adjust=False).mean().reindex(series.index)


def alligator(high: pd.Series, low: pd.Series, jaw: int = 13, teeth: int = 8, lips: int = 5) -> pd.DataFrame:
    """Williams Alligator: orta fiyatın üç SMMA'sı; çene 8, diş 5, dudak 3 mum ileri kaydırılır (eski değer görünür)."""
    middle = (high + low) / 2
    return pd.DataFrame({"cene": smma(middle, jaw).shift(8), "dis": smma(middle, teeth).shift(5),
                         "dudak": smma(middle, lips).shift(3)}, index=high.index)


def envelope(close: pd.Series, window: int = 20, percent: float = 2.5) -> pd.DataFrame:
    """Ortalama zarfı: basit ortalama ve onun yüzde kaç üstü/altı."""
    mid = sma(close, window)
    return pd.DataFrame({"mid": mid, "upper": mid * (1 + percent / 100), "lower": mid * (1 - percent / 100)},
                        index=close.index)


def atr_stop(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 10, mult: float = 3.0) -> pd.Series:
    """ATR takip eden stop: kapanışın mult·ATR gerisinden gelir, sadece trend yönünde ilerler; kapanış geçince döner."""
    _check(window)
    closes = close.to_numpy(dtype=float).tolist()
    widths = (mult * atr(high, low, close, window)).to_numpy(dtype=float).tolist()
    out = [math.nan] * len(closes)
    stop = before = math.nan
    for i, (price, width) in enumerate(zip(closes, widths)):
        if price != price or width != width:  # boş (NaN) kendine eşit değildir
            continue
        if stop != stop:
            stop = price - width
        elif price > stop:
            stop = max(stop, price - width) if before > stop else price - width
        else:
            stop = min(stop, price + width) if before < stop else price + width
        out[i], before = stop, price
    return pd.Series(out, index=close.index, dtype=float)


def fractal_points(high: pd.Series, low: pd.Series, pivot: int = 2) -> pd.DataFrame:
    """İki yanındaki `pivot` mumdan yüksek tepe (alçak dip); fiyatı, onaylandığı mumda (`pivot` mum sonra) yazar."""
    _check(pivot)

    def confirmed(series, extreme):
        center = series.shift(pivot)
        before = getattr(series.shift(pivot + 1).rolling(pivot), extreme)()
        after = getattr(series.rolling(pivot), extreme)()
        found = (center > before) & (center > after) if extreme == "max" else (center < before) & (center < after)
        return center.where(found)

    return pd.DataFrame({"ust": confirmed(high, "max"), "alt": confirmed(low, "min")}, index=high.index)


def fractal(high: pd.Series, low: pd.Series, pivot: int = 2) -> pd.DataFrame:
    """Williams fraktalı: onaylandığı mumdan itibaren son tepenin ve son dibin seviyesi."""
    return fractal_points(high, low, pivot).ffill()


# --- Momentum ----------------------------------------------------------------------------------------------

def _stoch_smooth(series: pd.Series, window: int) -> pd.Series:
    """Serinin son window mumdaki yeri (0–100), 0,5 katsayıyla düzeltilmiş. Aralık 0 ise önceki değer sürer."""
    lowest = series.rolling(window).min()
    spread = series.rolling(window).max() - lowest
    place = (100 * (series - lowest) / spread.where(spread > 0)).ffill()
    return place.ewm(alpha=0.5, adjust=False).mean()


def schaff(close: pd.Series, fast: int = 23, slow: int = 50, window: int = 10) -> pd.Series:
    """Schaff trend döngüsü (0–100): MACD çizgisine iki kez düzeltilmiş stokastik uygulanır."""
    _check_order(fast, slow)
    _check(window)
    line = (ema(close, fast) - ema(close, slow)).where(close.notna().cumsum() >= slow)
    return _stoch_smooth(_stoch_smooth(line, window), window)


def tsi(close: pd.Series, long: int = 25, short: int = 13, signal: int = 13) -> pd.DataFrame:
    """Gerçek güç endeksi (TSI, −100…100): iki kez düzeltilmiş değişim / iki kez düzeltilmiş mutlak değişim."""
    _check(long, short, signal)
    change = close.diff()
    size = ema(ema(change.abs(), long), short)
    line = 100 * ema(ema(change, long), short) / size.where(size > 0)
    return pd.DataFrame({"tsi": line, "signal": ema(line, signal)}, index=close.index)


def kst(close: pd.Series, signal: int = 9) -> pd.DataFrame:
    """KST (Pring): 10, 15, 20 ve 30 mumluk değişimlerin ortalamaları, 1-2-3-4 ağırlıkla toplanır."""
    _check(signal)
    parts = ((10, 10, 1), (15, 10, 2), (20, 10, 3), (30, 15, 4))
    line = sum(weight * sma(roc(close, length), window) for length, window, weight in parts)
    return pd.DataFrame({"kst": line, "signal": sma(line, signal)}, index=close.index)


def cmo(close: pd.Series, window: int = 14) -> pd.Series:
    """Chande momentum osilatörü (−100…100): (yükselişler − düşüşler) / (yükselişler + düşüşler)."""
    _check(window)
    change = close.diff()
    total = change.abs().rolling(window).sum()
    return 100 * change.rolling(window).sum() / total.where(total > 0)


def wavetrend(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 10, long: int = 21) -> pd.DataFrame:
    """WaveTrend: tipik fiyatın kendi ortalamasından uzaklığı, ortalama sapmaya bölünmüş ve düzeltilmiş."""
    _check(window, long)
    typical = (high + low + close) / 3
    base = ema(typical, window)
    deviation = 0.015 * ema((typical - base).abs(), window)
    line = ema((typical - base) / deviation.where(deviation > 0), long)
    return pd.DataFrame({"wt1": line, "wt2": sma(line, 4)}, index=close.index)


def efficiency(close: pd.Series, window: int = 10) -> pd.Series:
    """Kaufman verimlilik oranı (0–1): net yol / gidilen yol. 1 düz trend, 0 yönsüz gürültü."""
    _check(window)
    path = close.diff().abs().rolling(window).sum()
    return (close - close.shift(window)).abs() / path.where(path > 0)


# --- Hacim -------------------------------------------------------------------------------------------------

def relative_volume(volume: pd.Series, window: int = 20) -> pd.Series:
    """Göreli hacim: bu mumun hacmi / önceki window mumun ortalama hacmi (2 = ortalamanın iki katı)."""
    _check(window)
    usual = volume.shift(1).rolling(window).mean()
    return volume / usual.where(usual > 0)


def ease_of_movement(high: pd.Series, low: pd.Series, volume: pd.Series, window: int = 14) -> pd.Series:
    """Ease of Movement: orta fiyatın değişimi, hacim başına. Yüksekse fiyat az hacimle kolay yükseliyor demektir."""
    _check(window)
    raw = ((high + low) / 2).diff() * (high - low) * EOM_SCALE / volume.where(volume > 0)
    return raw.rolling(window).mean()


def price_volume_trend(close: pd.Series, volume: pd.Series) -> pd.Series:
    """Fiyat-hacim trendi: hacim · yüzde değişim toplamı (OBV'nin değişim büyüklüğüne duyarlı hali)."""
    return (close.pct_change(fill_method=None) * volume).fillna(0.0).cumsum()


def klinger(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, fast: int = 34, slow: int = 55,
            signal: int = 13) -> pd.DataFrame:
    """Klinger osilatörü: tipik fiyat yükselince artı, düşünce eksi sayılan hacmin hızlı ve yavaş EMA farkı."""
    _check_order(fast, slow)
    _check(signal)
    change = ((high + low + close) / 3).diff()
    signed = volume.where(change >= 0, -volume).where(change.notna())
    line = ema(signed, fast) - ema(signed, slow)
    return pd.DataFrame({"klinger": line, "signal": ema(line, signal)}, index=close.index)


# --- Oynaklık ----------------------------------------------------------------------------------------------

def atr_percent(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    """ATR, kapanışın yüzdesi olarak: farklı fiyatlı sembollerin oynaklığı karşılaştırılabilir."""
    return 100 * atr(high, low, close, window) / close.where(close > 0)


def yang_zhang(prices: pd.DataFrame, window: int = 20, annual: float = 0) -> pd.Series:
    """Yang-Zhang oynaklığı (yıllık %): gece boşluğu, açılış-kapanış ve gün içi aralık birlikte.

    annual 0 ise yıldaki mum sayısı mum aralığından bulunur (tarihsel oynaklıkla aynı kural).
    """
    if window < 2:
        raise ValueError("Uzunluk 2'den küçük olamaz.")
    log = np.log(prices[["open", "high", "low", "close"]].where(lambda t: t > 0))
    up, down, body = (log[c] - log["open"] for c in ("high", "low", "close"))
    gap = log["open"] - log["close"].shift(1)
    inside = up * (up - body) + down * (down - body)
    k = 0.34 / (1.34 + (window + 1) / (window - 1))
    variance = (gap.rolling(window).var() + k * body.rolling(window).var()
                + (1 - k) * inside.rolling(window).mean().where(body.rolling(window).count() == window))
    factor = annual if annual else bars_per_year_each(prices.index)
    return 100 * np.sqrt(variance.clip(lower=0) * factor)


def mass_index(high: pd.Series, low: pd.Series, window: int = 25, smooth: int = 9) -> pd.Series:
    """Mass endeksi: mum aralığının EMA'sı / EMA'nın EMA'sı, window mum toplamı. 27'yi aşıp 26,5 altına inmesi dönüş sayılır."""
    _check(window, smooth)
    single = ema(high - low, smooth)
    double = ema(single, smooth)
    return (single / double.where(double > 0)).rolling(window).sum()


def drawdown(close: pd.Series, window: int = 252) -> pd.Series:
    """Zirveden düşüş (%): son window mumun en yüksek kapanışına uzaklık; 0 zirvede. window 0 ise bütün geçmiş."""
    if window < 0:
        raise ValueError("Uzunluk 0'dan küçük olamaz.")
    peak = close.rolling(window, min_periods=1).max() if window else close.cummax()
    return 100 * (close / peak.where(peak > 0) - 1)


# --- Kayıt -------------------------------------------------------------------------------------------------

def _int(default: int, least: int = 1, most: int = 500) -> dict:
    return {"type": "int", "min": least, "max": most, "step": 1, "default": default}


def _float(default: float, least: float = 0.1, most: float = 20.0) -> dict:
    return {"type": "float", "min": least, "max": most, "step": 0.1, "default": default}


def _add(name, title, func, outputs, params=None, display="panel", levels=()) -> None:
    register(IndicatorDef(name=name, func=func, param_specs=params or {}, outputs=outputs, display=display,
                          levels=levels, title=title))


RIBBON = (8, 13, 21, 34, 55)

_add("smma", "Yumuşatılmış Ortalama (SMMA)", lambda p, window=14: smma(p["close"], window), ["smma"],
     {"window": _int(14)}, "fiyat")
_add("alligator", "Williams Alligator",
     lambda p, jaw=13, teeth=8, lips=5: alligator(p["high"], p["low"], jaw, teeth, lips), ["cene", "dis", "dudak"],
     {"jaw": _int(13), "teeth": _int(8), "lips": _int(5)}, "fiyat")
_add("zarf", "Ortalama zarfı", lambda p, window=20, percent=2.5: envelope(p["close"], window, percent),
     ["mid", "upper", "lower"], {"window": _int(20), "percent": _float(2.5, 0.1, 50.0)}, "fiyat")
_add("ema_serit", "EMA şeridi (5 ortalama)",
     lambda p, **windows: pd.DataFrame({f"e{i}": ema(p["close"], windows.get(f"n{i}", n))
                                        for i, n in enumerate(RIBBON, 1)}),
     [f"e{i}" for i in range(1, 6)], {f"n{i}": _int(n) for i, n in enumerate(RIBBON, 1)}, "fiyat")
_add("atr_stop", "ATR takip eden stop",
     lambda p, window=10, mult=3.0: atr_stop(p["high"], p["low"], p["close"], window, mult), ["atr_stop"],
     {"window": _int(10, 1, 200), "mult": _float(3.0)}, "fiyat")
_add("fraktal", "Fraktal seviyeleri", lambda p, pivot=2: fractal(p["high"], p["low"], pivot), ["ust", "alt"],
     {"pivot": _int(2, 1, 50)}, "fiyat")

_add("stc", "Schaff trend döngüsü (STC)",
     lambda p, fast=23, slow=50, window=10: schaff(p["close"], fast, slow, window), ["stc"],
     {"fast": _int(23, 1, 200), "slow": _int(50, 2), "window": _int(10, 2, 200)}, levels=(25, 75))
_add("tsi", "Gerçek Güç Endeksi (TSI)",
     lambda p, long=25, short=13, signal=13: tsi(p["close"], long, short, signal), ["tsi", "signal"],
     {"long": _int(25, 1, 200), "short": _int(13, 1, 200), "signal": _int(13, 1, 200)}, levels=(0,))
_add("kst", "KST (Pring)", lambda p, signal=9: kst(p["close"], signal), ["kst", "signal"],
     {"signal": _int(9, 1, 200)}, levels=(0,))
_add("cmo", "Chande Momentum Osilatörü (CMO)", lambda p, window=14: cmo(p["close"], window), ["cmo"],
     {"window": _int(14, 1, 200)}, levels=(-50, 50))
_add("wavetrend", "WaveTrend",
     lambda p, window=10, long=21: wavetrend(p["high"], p["low"], p["close"], window, long), ["wt1", "wt2"],
     {"window": _int(10, 1, 200), "long": _int(21, 1, 200)}, levels=(-53, 53))
_add("verimlilik", "Verimlilik oranı (Kaufman)", lambda p, window=10: efficiency(p["close"], window), ["verimlilik"],
     {"window": _int(10, 1, 200)})

_add("goreli_hacim", "Göreli hacim (ortalamanın katı)",
     lambda p, window=20: relative_volume(p["volume"], window), ["goreli_hacim"], {"window": _int(20)}, levels=(1,))
_add("eom", "Ease of Movement", lambda p, window=14: ease_of_movement(p["high"], p["low"], p["volume"], window),
     ["eom"], {"window": _int(14, 1, 200)}, levels=(0,))
_add("pvt", "Fiyat-hacim trendi (PVT)", lambda p: price_volume_trend(p["close"], p["volume"]), ["pvt"])
_add("klinger", "Klinger osilatörü",
     lambda p, fast=34, slow=55, signal=13: klinger(p["high"], p["low"], p["close"], p["volume"], fast, slow, signal),
     ["klinger", "signal"], {"fast": _int(34, 1, 200), "slow": _int(55, 2), "signal": _int(13, 1, 200)}, levels=(0,))

_add("atr_yuzde", "ATR yüzdesi", lambda p, window=14: atr_percent(p["high"], p["low"], p["close"], window),
     ["atr_yuzde"], {"window": _int(14, 1, 200)})
_add("yang_zhang", "Yang-Zhang oynaklığı (yıllık %)", lambda p, window=20, annual=0: yang_zhang(p, window, annual),
     ["yang_zhang"], {"window": _int(20, 2), "annual": _int(0, 0, 10000)})
_add("mass", "Mass endeksi", lambda p, window=25, smooth=9: mass_index(p["high"], p["low"], window, smooth), ["mass"],
     {"window": _int(25, 1, 200), "smooth": _int(9, 1, 200)}, levels=(26.5, 27))
_add("dusus", "Zirveden düşüş (%)", lambda p, window=252: drawdown(p["close"], window), ["dusus"],
     {"window": _int(252, 0, 5000)}, levels=(0,))
