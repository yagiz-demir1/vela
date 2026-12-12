"""Topluluk taramalarının yaklaşık göstergeleri (G-602, 12.12): trend çizgileri, Oto Trend, pozitif uyumsuzluk.

Matriks dosyaları TREND(), DataTrend() ve LASTVALUE() kullanır: çizgi bütün veriye bakılarak çizilir (geçmiş mumlarda
geleceği görür) ve TREND()'in yöntemi belgeli değil. Burada her mumdaki değer sadece o muma kadarki verilerle kurulur:

- Trend çizgisi: son `window` mum içinde, iki yanında `pivot` mum daha düşük olan (doğrulanmış) tepelerden en yenisi ile
  ondan önceki daha yüksek tepe birleştirilir (en az 10 mum arayla); aradaki kapanışlar çizginin altında kalmışsa
  çizgi geçerlidir. Yükselen çizgi diplerle aynı şekilde. Matriks'in çizgisiyle aynı olmayabilir.
- Oto Trend (Ufuk): Matriks formülü her mum "son mum" sayılarak aynen hesaplanır; taramada (son mum) Matriks'le aynı
  sonucu verir, grafikte çizgiler geçmişe uzatılmaz.
- Pozitif uyumsuzluk: göstergenin son iki doğrulanmış dibi (Matriks'te DataTrend dokunuşları): yeni dip son 10 mumda,
  aralarında 10 mumdan fazla, fiyat %2 daha düşük, gösterge %2 daha yüksek.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _pivots(values: np.ndarray, k: int, high: bool) -> np.ndarray:
    """Doğrulanmış tepe/dip konumları: iki yanındaki k mumdan büyük (tepe) ya da küçük (dip). Doğrulama i + k'da."""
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


def _line_at(p1: int, v1: float, p2: int, v2: float, x: np.ndarray | int) -> np.ndarray | float:
    return v1 + (v2 - v1) / (p2 - p1) * (np.asarray(x) - p1)


def trend_lines(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 200, pivot: int = 5,
                gap: int = 10) -> pd.DataFrame:
    """Her mumda geçerli düşen (tepelerden) ve yükselen (diplerden) trend çizgisinin değeri ve o mumda kırılıp
    kırılmadığı (önceki kapanış çizginin bir yanında, bugünkü öbür yanında; ikisi de aynı çizgiyle)."""
    if window < 2 * gap or pivot < 1:
        raise ValueError("window en az 20, pivot en az 1 olmalı.")
    h, lo, c = (s.to_numpy(dtype=float) for s in (high, low, close))
    n = len(c)
    result = {name: np.full(n, np.nan) for name in ("dusen", "yukselen")}
    broke = {name: np.zeros(n) for name in ("dusen_kirdi", "yukselen_kirdi")}
    for values, side, flag, falling in ((h, "dusen", "dusen_kirdi", True), (lo, "yukselen", "yukselen_kirdi", False)):
        pivots = _pivots(values, pivot, high=falling)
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
    frame = pd.DataFrame({**result, **broke}, index=close.index)
    return frame


def oto_trend(close: pd.Series, window: int = 144, lag: int = 5) -> pd.DataFrame:
    """Ufuk'un Oto Trend kanalı, her mum son mum sayılarak (Matriks formülü aynen):

    U(i) = son `window` mumun (son `lag` mum hariç) kapanışlarının doğrusal regresyonunun i'deki değeri;
    üst = U + en büyük (K[i−lag] − U(i)), alt = U − en büyük (U(i) − K[i−lag]) (pencere + son lag mum, en az 0).
    `yukari_kirdi`: kapanış üst çizgiyi bu mumda yukarı kesti (önceki mum aynı kanalla); `asagi_kirdi` alt çizgiyi.
    """
    if window < 3 or lag < 1:
        raise ValueError("window en az 3, lag en az 1 olmalı.")  # lag 0'da bugünkü kapanış sapmaya girer, kırılım olmaz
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


def positive_divergence(indicator: pd.Series, close: pd.Series, pivot: int = 2, recent: int = 10,
                        apart: int = 10, window: int = 50) -> pd.Series:
    """1: göstergenin son doğrulanmış dibi son `recent` mumda, bir önceki dipten `apart` mumdan uzak ve en çok `window`
    mum önce; o diplerde fiyat %2 daha düşük ama gösterge %2 daha yüksek (Matriks dosyasındaki sayılar)."""
    values = indicator.to_numpy(dtype=float)
    c = close.to_numpy(dtype=float)
    n = len(values)
    out = np.zeros(n)
    lows = _pivots(values, pivot, high=False)
    confirmed_at = lows + pivot
    for t in range(n):
        known = lows[(confirmed_at <= t) & (lows >= t - window)]
        if len(known) < 2:
            continue
        p2, p1 = known[-1], known[-2]
        if t - p2 >= recent or p2 - p1 <= apart:
            continue
        # %2 yüksek: eksi değerli göstergelerde (MACD, DI farkı, CCI, OBV) de yukarı yönde
        out[t] = float(c[p2] < c[p1] * 0.98 and values[p2] > values[p1] + abs(values[p1]) * 0.02)
    return pd.Series(out, index=close.index)


def divergence_table(prices: pd.DataFrame) -> pd.DataFrame:
    """Pozitif Uyumsuzluk COMBO'nun 9 göstergesi (RSI, CCI, MFI, MACD, DI farkı, karma, OBV, Ultimate, momentum)."""
    from vela.indicators import extra
    from vela.indicators.macd import macd
    from vela.indicators.oscillators import cci, stochastic, williams_r
    from vela.indicators.rsi import rsi
    from vela.indicators.trend import adx
    from vela.indicators.volume import obv

    h, lo, c, v = (prices[k] for k in ("high", "low", "close", "volume"))
    mfi_line = extra.mfi(h, lo, c, v, 14)
    ult = extra.ultimate(h, lo, c, 7, 14, 28)
    directional = adx(h, lo, c, 14)
    stoch_k = stochastic(h, lo, c, 14, 3)["k"]
    willr = williams_r(h, lo, c, 14)
    cci_line = cci(h, lo, c, 14)
    rsi_line = rsi(c, 14)
    mixed = (stoch_k + rsi_line + mfi_line + cci_line + willr + 100 * c / c.shift(14) + ult) / 7
    sources = {
        "rsi": rsi_line, "cci": cci_line, "mfi": mfi_line, "macd": macd(c, 12, 26, 9)["macd"],
        "di": directional["plus_di"] - directional["minus_di"], "karma": mixed, "obv": obv(c, v),
        "ult": ult, "mo": 100 * c / c.shift(9),
    }
    table = pd.DataFrame({name: positive_divergence(line, c) for name, line in sources.items()}, index=c.index)
    table["toplam"] = table.sum(axis=1)
    return table[["toplam", *sources]]  # ilk sütun = outputs[0]: strateji kodu da ilk sütunu okur

