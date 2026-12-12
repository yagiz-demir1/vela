"""Topluluk taramalarının göstergeleri (G-600, 12.12): OTT, HOTT/LOTT, Tillson T3, MavilimW, RVI, MACD-DEMA.

Yağız'ın Matriks tarama dosyalarındaki (.mex/.mib) göstergeler. Hepsi sadece geçmiş mumlara bakar:
- OTT (Anıl Özekşi): VAR ortalaması (CMO ile hızlanan üssel ortalama) + yüzde bantlı iz süren stop. Yaygın tanımdaki
  gibi OTT çizgisi 2 mum geriden gelir (`ott[t] = hesap[t-2]`); bu geleceğe bakmak değil, gecikmedir.
- HOTT/LOTT (Kıvanç Özbilgiç): OTT'nin son `hl` mumun en yükseğine / en düşüğüne uygulanmışı.
- T3 (Tim Tillson): (Y + D + 2K)/4 fiyatının 6 kat üssel ortalamasından ağırlıklı toplam.
- MavilimW (Kıvanç): Fibonacci uzunluklu (3, 5, 8, 13, 21, 34) iç içe ağırlıklı ortalamalar.
- RVI (Relative Vigor): (K − A)'nın toplamının (Y − D)'nin toplamına oranı, 1-2-2-1 ağırlıklı.
- MACD-DEMA: MACD'nin üssel ortalamalar yerine DEMA ile hesaplanmışı.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.indicators.extra import wma
from vela.indicators.moving_averages import ema


def _check(window: int, least: int = 1) -> None:
    if window < least:
        raise ValueError(f"window değeri {least}'den küçük olamaz.")


def var_ma(source: pd.Series, window: int = 2) -> pd.Series:
    """VAR (değişken üssel) ortalama: alfa = 2/(n+1) · |CMO(9)|. Ani hareketlerde hızlanır, yatayda yavaşlar."""
    _check(window)
    alpha = 2.0 / (window + 1)
    diff = source.diff()
    up = diff.clip(lower=0).rolling(9, min_periods=1).sum().to_numpy(dtype=float)
    down = (-diff).clip(lower=0).rolling(9, min_periods=1).sum().to_numpy(dtype=float)
    values = source.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    previous = 0.0
    for i, value in enumerate(values):
        if np.isnan(value):
            previous = 0.0
            continue
        total = up[i] + down[i]
        cmo = abs((up[i] - down[i]) / total) if total > 0 else 0.0
        previous = alpha * cmo * value + (1 - alpha * cmo) * previous
        out[i] = previous
    return pd.Series(out, index=source.index)


def ott(source: pd.Series, window: int = 2, percent: float = 1.4) -> pd.DataFrame:
    """OTT: `mavg` VAR ortalaması, `ott` 2 mum geriden gelen iz süren stop çizgisi."""
    _check(window)
    if percent <= 0:
        raise ValueError("percent 0'dan büyük olmalı.")
    mavg = var_ma(source, window)
    values = mavg.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    long_stop = short_stop = np.nan
    direction = 1
    for i, m in enumerate(values):
        if np.isnan(m):
            long_stop = short_stop = np.nan
            direction = 1
            continue
        band = m * percent / 100
        new_long, new_short = m - band, m + band
        if not np.isnan(long_stop) and m > long_stop:
            new_long = max(new_long, long_stop)
        if not np.isnan(short_stop) and m < short_stop:
            new_short = min(new_short, short_stop)
        if direction == -1 and not np.isnan(short_stop) and m > short_stop:
            direction = 1
        elif direction == 1 and not np.isnan(long_stop) and m < long_stop:
            direction = -1
        long_stop, short_stop = new_long, new_short
        stop = long_stop if direction == 1 else short_stop
        out[i] = stop * (200 + percent) / 200 if m > stop else stop * (200 - percent) / 200
    line = pd.Series(out, index=source.index).shift(2)
    return pd.DataFrame({"ott": line, "mavg": mavg}, index=source.index)


def t3(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 8, vfactor: float = 0.7) -> pd.Series:
    """Tillson T3: (Y + D + 2K)/4'ün 6 kat EMA'sından c1·e6 + c2·e5 + c3·e4 + c4·e3."""
    _check(window)
    a = vfactor
    e1 = ema((high + low + 2 * close) / 4, window)
    e2 = ema(e1, window)
    e3 = ema(e2, window)
    e4 = ema(e3, window)
    e5 = ema(e4, window)
    e6 = ema(e5, window)
    c1 = -a ** 3
    c2 = 3 * a * a + 3 * a ** 3
    c3 = -6 * a * a - 3 * a - 3 * a ** 3
    c4 = 1 + 3 * a + a ** 3 + 3 * a * a
    return c1 * e6 + c2 * e5 + c3 * e4 + c4 * e3


def mavilim(close: pd.Series, fast: int = 3, slow: int = 5) -> pd.Series:
    """MavilimW: uzunlukları fast, slow, ve her biri öncekilerin toplamı olan 6 iç içe WMA (3, 5, 8, 13, 21, 34)."""
    _check(fast)
    _check(slow)
    lengths = [fast, slow]
    while len(lengths) < 6:
        lengths.append(lengths[-1] + lengths[-2])
    line = close
    for length in lengths:
        line = wma(line, length)
    return line


def _swma(series: pd.Series) -> pd.Series:
    """1-2-2-1 ağırlıklı 4 mumluk ortalama."""
    return (series + 2 * series.shift(1) + 2 * series.shift(2) + series.shift(3)) / 6


def rvi(open_: pd.Series, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 10) -> pd.DataFrame:
    """Relative Vigor: Σ swma(K − A) / Σ swma(Y − D); sinyal RVI'nin 1-2-2-1 ortalaması."""
    _check(window)
    rng = _swma(high - low).rolling(window).sum()
    line = _swma(close - open_).rolling(window).sum() / rng.where(rng != 0)
    return pd.DataFrame({"rvi": line, "signal": _swma(line)}, index=close.index)


def _dema(series: pd.Series, window: int) -> pd.Series:
    first = ema(series, window)
    return 2 * first - ema(first, window)


def macd_dema(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """DEMA(fast) − DEMA(slow); sinyal çizgisi de DEMA."""
    _check(fast)
    _check(slow, 2)
    _check(signal)
    if fast >= slow:
        raise ValueError("fast, slow'dan küçük olmalı.")
    line = _dema(close, fast) - _dema(close, slow)
    return pd.DataFrame({"macd": line, "signal": _dema(line, signal)}, index=close.index)
