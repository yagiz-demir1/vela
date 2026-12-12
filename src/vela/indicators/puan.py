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


def _cross(a: pd.Series, b) -> pd.Series:
    b = b if isinstance(b, pd.Series) else pd.Series(float(b), index=a.index)
    return (a > b) & (a.shift(1) <= b.shift(1))


def _bars_since(cond: pd.Series) -> pd.Series:
    flags = cond.fillna(False).to_numpy(dtype=bool)
    positions = np.arange(len(flags), dtype=float)
    last = pd.Series(np.where(flags, positions, np.nan)).ffill().to_numpy()
    return pd.Series(positions - last, index=cond.index)


def conditions(prices: pd.DataFrame) -> pd.DataFrame:
    """70 koşulun her mumdaki değeri (sütun "k1"…"k70", True/False). K10 hep False."""
    from vela.indicators import extra
    from vela.indicators.bollinger import bollinger
    from vela.indicators.macd import macd
    from vela.indicators.oscillators import cci, williams_r
    from vela.indicators.rsi import rsi
    from vela.indicators.trend import adx, ichimoku

    o, h, lo, c, v = (prices[k].astype(float) for k in ("open", "high", "low", "close", "volume"))

    def ref(series, n):
        return series.shift(n)

    r = rsi(c, 14)
    r_ema = ema(r.dropna(), 50).reindex(c.index)
    md = macd(c, 12, 26, 9)
    m, trig = md["macd"], md["signal"]
    osc = oscp(c, 5, 22)
    st553, st583 = slow_stochastic(h, lo, c, 5, 5, 3), slow_stochastic(h, lo, c, 5, 8, 3)
    sm = smi(h, lo, c, 5, 3, 3)
    sm_ema = ema(sm.dropna(), 3).reindex(c.index)
    mixed = (sma(_fast_k(h, lo, c, 14), 6) + r + extra.mfi(h, lo, c, v, 14) + cci(h, lo, c, 14)
             + williams_r(h, lo, c, 14) + 100 * c / ref(c, 14) + extra.ultimate(h, lo, c, 7, 14, 28)) / 7
    mixed_ema = ema(mixed.dropna(), 21).reindex(c.index)
    pm = pmo(c, 35, 20, 10)
    ichi = ichimoku(h, lo, c)
    tk, kj = ichi["tenkan"], ichi["kijun"]
    sa, sb = ichi["senkou_a"].shift(26), ichi["senkou_b"].shift(26)  # o güne çizilmiş bulut
    directional = adx(h, lo, c, 14)
    pdi, mdi = directional["plus_di"], directional["minus_di"]
    aroon = extra.aroon(h, lo, 14)
    up, down = aroon["aroon_up"], aroon["aroon_down"]
    bands = bollinger(c, 20, 2.0)
    s5, s14, s21, s22 = sma(c, 5), sma(c, 14), sma(c, 21), sma(c, 22)
    s50, s60, s200, s500 = sma(c, 50), sma(c, 60), sma(c, 200), sma(c, 500)
    e10, e21, e50, e89 = ema(c, 10), ema(c, 21), ema(c, 50), ema(c, 89)
    known = v.where(v > 0)  # hacmi 0 ya da boş gün (endeks, döviz) artış/oran sayılmaz
    rising = (known > ref(known, 1)).astype(float)
    ratio = known / ref(known, 1)

    def between(x, a, b):
        return ((x > a) & (x < b)) | ((x < a) & (x > b))

    tk_in_cloud, kj_in_cloud = between(tk, sa, sb), between(kj, sa, sb)
    o1, c1, h1, l1 = ref(o, 1), ref(c, 1), ref(h, 1), ref(lo, 1)
    o2, c2, h2, l2 = ref(o, 2), ref(c, 2), ref(h, 2), ref(lo, 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        hammer = ((h == c) & (h > o) & ((o - lo) / (h - o) >= 2) & (l1 > o) & (l2 > o)) | (
            (h == o) & (h > c) & ((o - c) / (c - lo) <= 0.5) & (l1 > c) & (l2 > c))
    small1 = (o1 - c1).abs()
    k = {
        1: _cross(r, r_ema) & (r < 75),
        2: (r > r_ema) & (r > 30) & (r < 75),
        3: _cross(r, 30) & (v >= 1.5 * ref(v, 1)),
        4: s5 > s22,
        5: _bars_since(_cross(r, 30)) < _bars_since(_cross(pd.Series(70.0, index=c.index), r)),
        6: m > trig,
        7: osc > sma(osc, 5),
        8: st553["k"] > st553["d"],
        9: (c >= e21) & (c < e21 * 1.02) & (c <= c1),
        10: pd.Series(False, index=c.index),
        11: _cross(sm, sm_ema),
        12: sm > sm_ema,
        13: _cross(mixed, mixed_ema),
        14: mixed > mixed_ema,
        15: _cross(pm["pmo"], pm["sinyal"]),
        16: pm["pmo"] > pm["sinyal"],
        17: rising.rolling(4).sum() == 4,
        18: rising.rolling(3).sum() == 3,
        19: rising.rolling(2).sum() == 2,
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
        35: _cross(extra.ultimate(h, lo, c, 7, 14, 28), 30),
        36: _cross(c, e89),
        37: _cross(m, trig),
        38: _cross(st583["k"], st583["d"]) & (st583["d"] >= 20) & (st583["d"] <= 30),
        39: _cross(pdi, mdi),
        40: pdi > mdi,
        41: _cross(up, down) & (up < 40),
        42: (up > down) & (up < 40),
        43: _cross(c, extra.dema(c, 50)),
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
            & (ichi["senkou_a"] > ichi["senkou_b"]) & (tk < c) & (kj < c),
        55: c * 0.004 >= (bands["upper"] - c).abs(),
        56: (tk == kj) & (tk > sa) & (tk > sb) & (c > ref(c, 26)),
        57: (bands["upper"] - bands["lower"]) * 100 / bands["lower"] <= 3,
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
    return pd.DataFrame({f"k{n}": k[n].fillna(False).astype(bool) for n in range(1, 71)}, index=c.index)


def score(prices: pd.DataFrame) -> pd.DataFrame:
    """Puan (0–69) ve grupların payı. İlk 78 mum boş; 500 günlük ortalama koşulu (K44) 500 mumdan kısa veride 0."""
    table = conditions(prices).astype(float)
    parts = {name: table[[f"k{n}" for n in numbers]].sum(axis=1) for name, numbers in GROUPS.items()}
    total = sum(parts.values())
    total[prices["close"].isna()] = np.nan
    total.iloc[:WARMUP] = np.nan  # Ichimoku bulutu (52+26) ve PMO ısınmadan puan anlamsız
    return pd.DataFrame({"puan": total, **parts}, index=prices.index)
