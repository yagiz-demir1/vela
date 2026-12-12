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


def _trailing_stop(mavg: pd.Series, percent: float) -> tuple[np.ndarray, np.ndarray]:
    """Özekşi'nin yüzde bantlı iz süren stopu: (stop, ortalamanın stopun üstünde olup olmadığı)."""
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
        out[i] = long_stop if direction == 1 else short_stop
    return out, values > out


def ott(source: pd.Series, window: int = 2, percent: float = 1.4) -> pd.DataFrame:
    """OTT: `mavg` VAR ortalaması, `ott` 2 mum geriden gelen iz süren stop çizgisi."""
    _check(window)
    if percent <= 0:
        raise ValueError("percent 0'dan büyük olmalı.")
    mavg = var_ma(source, window)
    stop, above = _trailing_stop(mavg, percent)
    line = np.where(above, stop * (200 + percent) / 200, stop * (200 - percent) / 200)
    return pd.DataFrame({"ott": pd.Series(line, index=source.index).shift(2), "mavg": mavg}, index=source.index)


def most(source: pd.Series, window: int = 3, percent: float = 2.0) -> pd.DataFrame:
    """MOST (Moving Stop Loss, Anıl Özekşi): üssel ortalama + OTT'deki iz süren stop (kaydırma ve ±yüzde yok)."""
    _check(window)
    if percent <= 0:
        raise ValueError("percent 0'dan büyük olmalı.")
    average = ema(source, window)
    stop, _ = _trailing_stop(average, percent)
    return pd.DataFrame({"most": stop, "exmov": average}, index=source.index)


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


# --- G-601: Boğa mum formasyonları (@fr3762 Kıvanç'ın Matriks formülleri, aynen) ------------------------------------

def _flag(value) -> np.ndarray:
    return np.asarray(value, dtype=bool)


def bull_candles(o: pd.Series, h: pd.Series, l: pd.Series, c: pd.Series) -> pd.DataFrame:  # noqa: E741
    """6 boğa formasyonu, her biri 1/0. Matriks'teki gibi `x >= (a AND b)`: sağ taraf 1 ya da 0'dır."""
    o1, h1, l1, c1 = o.shift(1), h.shift(1), l.shift(1), c.shift(1)
    o2, h2, l2, c2 = o.shift(2), h.shift(2), l.shift(2), c.shift(2)
    c3, c4 = c.shift(3), c.shift(4)
    both = lambda a, b: ((a != 0) & (b != 0)).astype(float)  # noqa: E731  Matriks: (a AND b) → 1/0
    morning = ((o2 > c2) & ((o2 - c2) / 2 >= both(h2 - o2, c2 - l2)) & (h1 < c2)
               & ((h1 - l1) / 1.25 >= (o1 - c1).abs()) & ((o2 - c2) / 2 >= (o1 - c1).abs())
               & ((c - o) / 2 >= (o1 - c1).abs()) & (o < c) & ((c - o) / 2 >= both(h - c, o - l))
               & (c >= (o2 + c2) / 2) & (o >= np.minimum(o1, c1)))
    # Dosyadaki "C >= (ref(O,-2) - MIN(ref(O,-1), ref(C,-1))) / 2" fiyat ne olursa olsun doğruydu (yarım fark);
    # niyeti olan "ilk kırmızı gövdenin ortasının üstünde kapanış" yazıldı (G-601 inceleme)
    hammer_up = (h == c) & (h > o) & ((o - l) / (h - o) >= 2) & (l1 > o) & (l2 > o)
    hammer_down = (h == o) & (h > c) & ((o - c) / (c - l) <= 0.5) & (l1 > c) & (l2 > c)
    harami = ((c1 < o1) & (c > o) & (c1 <= o) & (c <= o1) & ((c - o) < (o1 - c1)) & ((o1 - c1) * 100 / c1 >= 0.5))
    harami_doji = (c1 < o1) & (c == o) & (c1 <= l) & (h <= o1)
    soldier = (c1 < o1) & (c > o) & (c2 > c1) & (c > o1) & (o > c1) & (c3 > c2) & (c4 > c3)
    engulfing = ((c1 <= o1) & (c > o) & (c1 >= o) & (c >= o1) & ((c - o) > (o1 - c1)) & ((c - o) * 100 / o >= 1))
    table = pd.DataFrame({
        "sabah_yildizi": _flag(morning), "cekic": _flag(hammer_up | hammer_down), "harami": _flag(harami),
        "harami_doji": _flag(harami_doji), "beyaz_asker": _flag(soldier), "yutan_boga": _flag(engulfing),
    }, index=c.index).astype(float)
    table["toplam"] = table.sum(axis=1)
    return table


# --- G-601: Ekosistem puanı (Matriks EKOSİSTEM.mex; PD(C) parçası yok: en çok 95) --------------------------------

def _bars_since(flags: np.ndarray) -> np.ndarray:
    positions = np.arange(len(flags), dtype=float)
    last = pd.Series(np.where(flags, positions, np.nan)).ffill().to_numpy()
    return positions - last


def _volume_growth(volume: np.ndarray, cumulative: np.ndarray, bars: np.ndarray) -> np.ndarray:
    """Her mumda: son K mumun hacim ortalaması ≥ ondan önceki K mumunkinin 1,25 katı mı (K o muma göre değişir)."""
    out = np.zeros(len(volume), dtype=bool)
    for i, k in enumerate(bars):
        if np.isnan(k) or k < 1 or i - 2 * k + 1 < 0:
            continue
        k = int(k)
        recent = (cumulative[i + 1] - cumulative[i - k + 1]) / k
        before = (cumulative[i - k + 1] - cumulative[i - 2 * k + 1]) / k
        out[i] = recent >= before * 1.25
    return out


def ecosystem(close: pd.Series, high: pd.Series, low: pd.Series, volume: pd.Series) -> pd.DataFrame:
    """Ortalama dizilimi 20, hacim 30, MACD+momentum 15, RSI 15 (PD 5 yok), Bollinger 15 puan."""
    from vela.indicators.bollinger import bollinger
    from vela.indicators.macd import macd
    from vela.indicators.moving_averages import sma
    from vela.indicators.rsi import rsi

    m50, m100, m200 = sma(close, 50), sma(close, 100), sma(close, 200)
    order = (close > m50) & (m50 > m100) & (m100 > m200)
    ho = np.where(order, 20.0, 0.0)
    crosses = [((close.shift(1) <= m.shift(1)) & (close > m)).to_numpy() for m in (m50, m100, m200)]
    k1, k2, k3 = (_bars_since(flags) for flags in crosses)
    vol = volume.to_numpy(dtype=float)
    cumulative = np.concatenate([[0.0], np.nancumsum(vol)])
    grow = [_volume_growth(vol, cumulative, k) for k in (k1, k2, k3)]
    with np.errstate(invalid="ignore"):
        h1 = (k1 <= k2) & (k1 <= k3) & order.to_numpy() & grow[0]
        h2 = (k2 <= k1) & (k2 <= k3) & order.to_numpy() & grow[1]
        h3 = (k3 <= k2) & (k1 >= k3) & order.to_numpy() & grow[2]
    hacim = np.where(h1 | h2 | h3, 30.0, 0.0)
    macd_line = macd(close, 12, 26, 9)["macd"]
    mo = 100 * close / close.shift(9)
    macd_mom = (np.where(macd_line > 0, 10.0, 0.0)
                + np.where((mo <= 110) & (mo >= 90) & (mo > mo.shift(1)), 5.0, 0.0))
    r = rsi(close, 14)
    rsi_part = np.where((r >= 40) & (r > r.shift(1)), 15.0, 0.0)
    bands = bollinger(close, 20, 2)
    boll = np.where((close >= bands["lower"]) & (close <= bands["upper"]), 15.0, 0.0)
    table = pd.DataFrame({"ortalama": ho, "hacim": hacim, "macd_mom": macd_mom, "rsi": rsi_part, "bollinger": boll},
                         index=close.index)
    table["toplam"] = table.sum(axis=1)
    return table
