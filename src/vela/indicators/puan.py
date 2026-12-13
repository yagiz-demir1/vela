"""Kıvanç'ın "puan sistemi" taraması (G-603, 12.12): 70 koşul, her biri 1 puan.

Matriks dosyası (KIVANÇPUANLAMA, puan sistemi.mex) birebir çevrildi; farklar:
- K10 `TEMV()`: Matriks'e özel, belgesi yok → sayılmaz (en çok 69 puan).
- K44/K54/K56 `LASTVALUE`: geleceğe bakar → o günün değeri (Chikou koşulu = kapanış 26 mum önceki kapanıştan büyük).
- K17–K19 `sum(v > ref(v,-1), n) = -n`: Matriks'te doğru −1 sayılır → "hacim n mumdur art arda arttı".
- K65/K67 orta nokta: dosyadaki ifade hep doğruydu → ilk gövdenin ortası (G-601'deki sabah yıldızı düzeltmesi gibi).
- K65 `x >= (a AND b)`: "x hem a'dan hem b'den büyük ya da eşit" olarak; K68 `ref(c-1)` → önceki kapanış.
- Ichimoku bulutu (Senkou A/B) o güne çizilmiş bulut: 26 mum kaydırılmış (G-600 kararı).

Yeni göstergeler: OSCP (fiyat osilatörü, puan), yavaş stokastik, Stokastik Momentum Endeksi (SMI), PMO.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.indicators.moving_averages import ema, sma

# Koşulların grupları (grafikte ve tabloda puanın nereden geldiği görülsün).
GROUPS = {
    "osilator": [1, 2, 3, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16, 35, 37, 38, 39, 40, 41, 42, 52, 53],
    "ortalama": [4, 9, 20, 33, 34, 36, 43, 44, 45, 46, 47, 55, 57, 58],
    "ichimoku": [21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 54, 56],
    "hacim": [17, 18, 19, 48, 49, 50, 51],
    "mum": [59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70],
}
SKIPPED = (10,)  # TEMV()
MAX_SCORE = 70 - len(SKIPPED)
WARMUP = 78


def oscp(close: pd.Series, fast: int = 5, slow: int = 22) -> pd.Series:
    """Fiyat osilatörü (puan): kısa basit ortalama − uzun basit ortalama (Matriks OSCP(..,S,$))."""
    if not 1 <= fast < slow:
        raise ValueError("Fiyat osilatöründe 1 ≤ kısa < uzun olmalı.")
    return sma(close, fast) - sma(close, slow)


def _fast_k(high: pd.Series, low: pd.Series, close: pd.Series, window: int) -> pd.Series:
    highest, lowest = high.rolling(window).max(), low.rolling(window).min()
    span = (highest - lowest).where(lambda s: s > 0)
    return 100 * (close - lowest) / span


def slow_stochastic(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 5, slowing: int = 5,
                    d: int = 3) -> pd.DataFrame:
    """Yavaş stokastik (Matriks STOSK/STOSD): %K = hızlı %K'nin `slowing` basit ortalaması, %D = %K'nin `d` ortalaması."""
    if min(window, slowing, d) < 1:
        raise ValueError("Stokastik uzunlukları en az 1 olmalı.")
    k = sma(_fast_k(high, low, close, window), slowing)
    return pd.DataFrame({"k": k, "d": sma(k, d)}, index=close.index)


def smi(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 5, smooth: int = 3,
        double: int = 3) -> pd.Series:
    """Stokastik Momentum Endeksi (Blau; Matriks STOCHMOMENTUM): kapanışın aralık ortasına uzaklığı, iki kez üstel
    düzeltilmiş, yarım aralığa bölünmüş (−100…100)."""
    if min(window, smooth, double) < 1:
        raise ValueError("SMI uzunlukları en az 1 olmalı.")
    highest, lowest = high.rolling(window).max(), low.rolling(window).min()
    distance = ema(ema((close - (highest + lowest) / 2).dropna(), smooth), double)
    span = ema(ema((highest - lowest).dropna(), smooth), double)
    return (100 * distance / (span / 2).where(lambda s: s > 0)).reindex(close.index)


def _csf(series: pd.Series, window: int) -> pd.Series:
    """DecisionPoint özel düzeltmesi: katsayı 2/n (EMA'nın 2/(n+1)'i değil)."""
    return series.dropna().ewm(alpha=2 / window, adjust=False).mean().reindex(series.index)


def pmo(close: pd.Series, first: int = 35, second: int = 20, signal: int = 10) -> pd.DataFrame:
    """Fiyat Momentum Osilatörü (DecisionPoint PMO): günlük % değişimin 2/n katsayılı iki düzeltmesi ×10;
    sinyal = PMO'nun `signal` mumluk üstel ortalaması."""
    if min(first, second) < 2 or signal < 1:
        raise ValueError("PMO uzunlukları en az 2, sinyal en az 1 olmalı.")
    change = 100 * (close / close.shift(1) - 1)
    line = _csf(10 * _csf(change, first), second)
    return pd.DataFrame({"pmo": line, "sinyal": line.dropna().ewm(span=signal, adjust=False).mean()
                         .reindex(close.index)}, index=close.index)


# Koşullar sayı dizileriyle (numpy) hesaplanır (G-670): 70 koşul ~600 karşılaştırma demek; her biri pandas serisi
# olunca 1000 mumda 55 ms sürüyordu (taramada sembol başına). Sonuç aynı: boş (NaN) değerle karşılaştırma pandas'ta
# da numpy'da da yanlıştır.

def _ref(x, n: int):
    """`n` mum önceki değer (ilk `n` mum boş); sabit sayı verilirse kendisi."""
    if not isinstance(x, np.ndarray):
        return x
    out = np.full(len(x), np.nan)
    if n < len(x):
        out[n:] = x[:len(x) - n]
    return out


def _cross(a, b) -> np.ndarray:
    """`a`, `b`'yi yukarı kesti: bugün üstünde, dün değildi (ikisinden biri sabit sayı olabilir)."""
    return (a > b) & (_ref(a, 1) <= _ref(b, 1))


def _bars_since(flags: np.ndarray) -> np.ndarray:
    """Koşulun son doğru olduğu mumdan beri geçen mum sayısı; henüz hiç olmadıysa boş."""
    positions = np.arange(len(flags), dtype=float)
    last = np.maximum.accumulate(np.where(flags, positions, -1.0)) if len(flags) else positions
    return positions - np.where(last < 0, np.nan, last)


def conditions(prices: pd.DataFrame) -> pd.DataFrame:
    """70 koşulun her mumdaki değeri (sütun "k1"…"k70", True/False). K10 hep False."""
    from vela.indicators import extra
    from vela.indicators.bollinger import bollinger
    from vela.indicators.macd import macd
    from vela.indicators.oscillators import cci, williams_r
    from vela.indicators.rsi import rsi
    from vela.indicators.trend import adx, ichimoku

    # Göstergeler eskisi gibi seriyle hesaplanır; sonra hepsi mum sırasındaki sayı dizisine çevrilir.
    opens, highs, lows, closes, volumes = (prices[k].astype(float) for k in ("open", "high", "low", "close", "volume"))

    def arr(series) -> np.ndarray:
        return series.to_numpy(dtype=float)

    def smoothed(series, window) -> np.ndarray:  # serinin dolu kısmının üstel ortalaması, mumlara geri yazılmış
        return arr(ema(series.dropna(), window).reindex(closes.index))

    rsi14 = rsi(closes, 14)
    md = macd(closes, 12, 26, 9)
    oscillator = oscp(closes, 5, 22)
    st553 = slow_stochastic(highs, lows, closes, 5, 5, 3)
    st583 = slow_stochastic(highs, lows, closes, 5, 8, 3)
    momentum = smi(highs, lows, closes, 5, 3, 3)
    ultimate = extra.ultimate(highs, lows, closes, 7, 14, 28)
    blend = (sma(_fast_k(highs, lows, closes, 14), 6) + rsi14 + extra.mfi(highs, lows, closes, volumes, 14)
             + cci(highs, lows, closes, 14) + williams_r(highs, lows, closes, 14) + 100 * closes / closes.shift(14)
             + ultimate) / 7
    pmo_lines = pmo(closes, 35, 20, 10)
    ichi = ichimoku(highs, lows, closes)
    directional = adx(highs, lows, closes, 14)
    aroon = extra.aroon(highs, lows, 14)
    bands = bollinger(closes, 20, 2.0)
    traded = volumes.where(volumes > 0)  # hacmi 0 ya da boş gün (endeks, döviz) artış/oran sayılmaz
    rising = (traded > traded.shift(1)).astype(float)

    ref = _ref
    o, h, lo, c, v = arr(opens), arr(highs), arr(lows), arr(closes), arr(volumes)
    r, r_ema = arr(rsi14), smoothed(rsi14, 50)
    m, trig = arr(md["macd"]), arr(md["signal"])
    osc, osc_sma = arr(oscillator), arr(sma(oscillator, 5))
    k553, d553, k583, d583 = arr(st553["k"]), arr(st553["d"]), arr(st583["k"]), arr(st583["d"])
    sm, sm_ema = arr(momentum), smoothed(momentum, 3)
    mixed, mixed_ema = arr(blend), smoothed(blend, 21)
    ult = arr(ultimate)
    pm, pm_signal = arr(pmo_lines["pmo"]), arr(pmo_lines["sinyal"])
    tk, kj = arr(ichi["tenkan"]), arr(ichi["kijun"])
    span_a, span_b = arr(ichi["senkou_a"]), arr(ichi["senkou_b"])
    sa, sb = ref(span_a, 26), ref(span_b, 26)  # o güne çizilmiş bulut
    pdi, mdi = arr(directional["plus_di"]), arr(directional["minus_di"])
    up, down = arr(aroon["aroon_up"]), arr(aroon["aroon_down"])
    upper, lower = arr(bands["upper"]), arr(bands["lower"])
    s5, s14, s21, s22 = (arr(sma(closes, n)) for n in (5, 14, 21, 22))
    s50, s60, s200, s500 = (arr(sma(closes, n)) for n in (50, 60, 200, 500))
    e10, e21, e50, e89 = (arr(ema(closes, n)) for n in (10, 21, 50, 89))
    dema50 = arr(extra.dema(closes, 50))
    rising4, rising3, rising2 = (arr(rising.rolling(n).sum()) == n for n in (4, 3, 2))
    known = arr(traded)

    def between(x, a, b):
        return ((x > a) & (x < b)) | ((x < a) & (x > b))

    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = known / ref(known, 1)
        tk_in_cloud, kj_in_cloud = between(tk, sa, sb), between(kj, sa, sb)
        o1, c1, h1, l1 = ref(o, 1), ref(c, 1), ref(h, 1), ref(lo, 1)
        o2, c2, h2, l2 = ref(o, 2), ref(c, 2), ref(h, 2), ref(lo, 2)
        hammer = ((h == c) & (h > o) & ((o - lo) / (h - o) >= 2) & (l1 > o) & (l2 > o)) | (
            (h == o) & (h > c) & ((o - c) / (c - lo) <= 0.5) & (l1 > c) & (l2 > c))
        small1 = np.abs(o1 - c1)
        k = {
            1: _cross(r, r_ema) & (r < 75),
            2: (r > r_ema) & (r > 30) & (r < 75),
            3: _cross(r, 30) & (v >= 1.5 * ref(v, 1)),
            4: s5 > s22,
            5: _bars_since(_cross(r, 30)) < _bars_since(_cross(70.0, r)),
            6: m > trig,
            7: osc > osc_sma,
            8: k553 > d553,
            9: (c >= e21) & (c < e21 * 1.02) & (c <= c1),
            10: np.zeros(len(c), dtype=bool),
            11: _cross(sm, sm_ema),
            12: sm > sm_ema,
            13: _cross(mixed, mixed_ema),
            14: mixed > mixed_ema,
            15: _cross(pm, pm_signal),
            16: pm > pm_signal,
            17: rising4,
            18: rising3,
            19: rising2,
            20: _cross(c, s60),
            21: _cross(tk, kj),
            22: _cross(tk, kj) & (kj > sa) & (kj > sb),
            23: _cross(tk, kj) & tk_in_cloud & kj_in_cloud,
            24: (tk > kj) & tk_in_cloud & kj_in_cloud,
            25: tk > kj,
            26: (tk > kj) & (kj > sa) & (kj > sb),
            27: _cross(tk, kj) & (tk < sa) & (tk < sb),
            28: (tk > kj) & (tk < sa) & (tk < sb),
            29: _cross(tk, kj) & (tk > sa) & (tk > sb),
            30: (tk > kj) & (tk > sa) & (tk > sb),
            31: _cross(c, sb),
            32: c > sb,
            33: _cross(s50, s200),
            34: s50 > s200,
            35: _cross(ult, 30),
            36: _cross(c, e89),
            37: _cross(m, trig),
            38: _cross(k583, d583) & (d583 >= 20) & (d583 <= 30),
            39: _cross(pdi, mdi),
            40: pdi > mdi,
            41: _cross(up, down) & (up < 40),
            42: (up > down) & (up < 40),
            43: _cross(c, dema50),
            44: _cross(c, s500),
            45: _cross(e10, e50),
            46: e10 > e50,
            47: (s50 > ref(s50, 1)) & (s200 * 0.995 < s50) & (s200 > s50),
            48: ratio >= 1.25,
            49: ratio >= 2,
            50: ratio >= 3,
            51: ratio >= 4,
            52: _cross(osc, 0),
            53: (trig <= ref(trig, 1)) & (m > ref(m, 1)) & (trig <= 0) & (m <= 0) & (r > ref(r, 1)) & (r < 65),
            54: (tk > kj) & (tk > sa) & (tk > sb) & (kj > sa) & (kj > sb) & (c > ref(c, 26))
                & (span_a > span_b) & (tk < c) & (kj < c),
            55: c * 0.004 >= np.abs(upper - c),
            56: (tk == kj) & (tk > sa) & (tk > sb) & (c > ref(c, 26)),
            57: (upper - lower) * 100 / lower <= 3,
            58: _cross(s5, s14) & _cross(s5, s21),
            59: (c > o) & (c > c1) & (o > o1) & (o < c1) & (c1 > c2) & (o1 > o2) & (o1 < c2),
            60: (c1 < o1) & (c > o) & (c2 > c1) & (c > o1) & (o > c1) & (ref(c, 3) > c2) & (ref(c, 4) > ref(c, 3)),
            61: hammer,
            62: (c1 <= o1 * 0.995) & (o < c) & (o < l1) & (c > (o1 + c1) / 2) & (c < o1),
            63: (c1 < o1) & (c > o) & (c1 <= o) & (c <= o1) & ((c - o) < (o1 - c1)) & ((o1 - c1) * 100 / c1 >= 0.5),
            64: (c1 < o1) & (c == o) & (c1 <= lo) & (h <= o1),
            65: (o2 > c2) & ((o2 - c2) / 2 >= h2 - o2) & ((o2 - c2) / 2 >= c2 - l2) & (h1 < c2)
                & ((h1 - l1) / 1.25 >= small1) & ((o2 - c2) / 2 >= small1) & ((c - o) / 2 >= small1) & (o < c)
                & ((c - o) / 2 >= h - c) & ((c - o) / 2 >= o - lo) & (c >= (o2 + c2) / 2)
                & (o >= np.minimum(o1, c1)),
            66: (c1 < o1) & (o < c) & (lo > h1),
            67: (o2 > c2) & (h1 < l2) & (c1 == o1) & (h1 < lo) & (o < c) & (c >= (o2 + c2) / 2) & (c < o2),
            68: (c2 <= o2) & (c1 > o1) & (c2 >= o1) & (c1 >= o2) & ((c1 - o1) > (o2 - c2)) & ((c1 - o1) * 100 / o1 >= 1)
                & (c > c1) & (c > o),
            69: (c2 < o2) & (c1 >= o1) & (c2 <= o1) & (c1 <= o2) & ((c1 - o1) < (o2 - c2)) & ((o2 - c2) * 100 / c2 >= 0.5)
                & (c > o) & (c > c1),
            70: (c1 <= o1) & (c > o) & (c1 >= o) & (c >= o1) & ((c - o) > (o1 - c1)) & ((c - o) * 100 / o >= 1),
        }
    table = np.column_stack([k[n] for n in range(1, 71)]) if len(c) else np.empty((0, 70), dtype=bool)
    return pd.DataFrame(table, index=closes.index, columns=[f"k{n}" for n in range(1, 71)])


def score(prices: pd.DataFrame) -> pd.DataFrame:
    """Puan (0–69) ve grupların payı. İlk 78 mum boş; 500 günlük ortalama koşulu (K44) 500 mumdan kısa veride 0."""
    table = conditions(prices).to_numpy(dtype=float)
    parts = {name: pd.Series(table[:, [n - 1 for n in numbers]].sum(axis=1), index=prices.index)
             for name, numbers in GROUPS.items()}
    total = sum(parts.values())
    total[prices["close"].isna()] = np.nan
    total.iloc[:WARMUP] = np.nan  # Ichimoku bulutu (52+26) ve PMO ısınmadan puan anlamsız
    return pd.DataFrame({"puan": total, **parts}, index=prices.index)
