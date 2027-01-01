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

BATCH = 4096  # Oto Trend: tek tabloda hesaplanan mum sayısı (bellek: BATCH × pencere kadar sayı)
NEAR = 1e-9  # Oto Trend: kapanış çizgiye göreli olarak bu kadar yakınsa mum tek başına hesaplanır


def _pivots(values: np.ndarray, k: int, high: bool) -> np.ndarray:
    """Doğrulanmış tepe/dip konumları: iki yanındaki k mumdan büyük (tepe) ya da küçük (dip). Doğrulama i + k'da.

    Bütün pencereler tek seferde karşılaştırılır (G-1080); içinde boş değer olan pencere sayılmaz.
    """
    if len(values) < 2 * k + 1:
        return np.array([], dtype=int)
    windows = np.lib.stride_tricks.sliding_window_view(values, 2 * k + 1)
    clean = ~np.isnan(windows).any(axis=1)
    centre, others = windows[:, k], np.delete(windows, k, axis=1)
    with np.errstate(invalid="ignore"):
        found = centre > others.max(axis=1) if high else centre < others.min(axis=1)
    return np.flatnonzero(clean & found) + k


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
        # Bir mumda geçerli çizgi o mumdaki son doğrulanmış tepeye (p2) bağlıdır: her p2 için çizgi bir kez kurulur ve
        # p2'nin "son tepe" olduğu mumlara yazılır (G-1080; eskiden her mumda yeniden aranıyordu).
        for j in range(1, len(pivots)):
            p2 = int(pivots[j])
            first = p2 + pivot  # p2 bu mumda doğrulanır
            # p1: p2'den en az gap mum önceki, daha yüksek (yükselen çizgide daha düşük) en yeni tepe. İlk mumda
            # pencereden çıkmış olanlar sonraki mumlarda da dışarıdadır.
            older = pivots[np.searchsorted(pivots, first - window):j]
            fits = (p2 - older >= gap) & ((values[older] > values[p2]) if falling else (values[older] < values[p2]))
            if not fits.any():
                continue
            p1 = int(older[np.flatnonzero(fits)[-1]])
            v1, v2 = values[p1], values[p2]
            # Son mum: verinin sonu, p1'in pencereden çıkışı ya da sonraki tepenin doğrulanmasından bir önceki mum.
            last = min(n - 1, p1 + window, int(pivots[j + 1]) + pivot - 1 if j + 1 < len(pivots) else n - 1)
            if last < first:
                continue
            # t mumunda p1 + 1 … t − 1 kapanışları çizginin doğru yanında olmalı: ilk bozan mumdan sonrası geçersiz.
            span = np.arange(p1 + 1, last)
            line = _line_at(p1, v1, p2, v2, span)
            wrong = ~(c[p1 + 1:last] <= line) if falling else ~(c[p1 + 1:last] >= line)
            if wrong.any():
                last = min(last, int(span[np.argmax(wrong)]))
                if last < first:
                    continue
            t = np.arange(first, last + 1)
            now, before = _line_at(p1, v1, p2, v2, t), _line_at(p1, v1, p2, v2, t - 1)
            result[side][t] = now
            if falling:
                broke[flag][t] = ((c[t] > now) & (c[t - 1] <= before)).astype(float)
            else:
                broke[flag][t] = ((c[t] < now) & (c[t - 1] >= before)).astype(float)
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

    def one_bar(t: int) -> None:
        """Tek mumun hesabı (G-1080 öncesindeki döngünün gövdesi, aynen)."""
        end = t - lag  # regresyonun son mumu
        start = end - window + 1
        sample = c[start:end + 1]
        if np.isnan(sample).any():
            return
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

    # Bütün mumların regresyonu tek tabloda, kapalı formülle hesaplanır (G-1080; eskiden mum başına bir np.polyfit).
    # Formül np.polyfit'ten son basamaklarda ayrılabilir (ölçülen en büyük göreli fark 3e-14). Kırılım bir
    # karşılaştırmadır: kapanış çizgiye NEAR kadar yakınsa o mum eski yöntemle tek başına hesaplanır, böylece
    # işaretler her zaman eskisiyle aynıdır. Her satır kendi başına hesaplanır (np.polyfit'e tabloyu topluca vermek
    # bir mumun son basamağını tablodaki öteki mumlara bağlar; geleceğe bakmama testi bunu kabul etmez).
    x_mean = x.mean()
    x_var = ((x - x_mean) ** 2).sum()
    todo = np.arange(window + 2 * lag, n)
    for begin in range(0, len(todo), BATCH):
        t = todo[begin:begin + BATCH]
        start = t - lag - window + 1
        samples = np.lib.stride_tricks.sliding_window_view(c, window)[start]
        alone = ~np.isfinite(samples).all(axis=1)  # boş değerli pencere atlanır; sonsuz değer eski yola gider
        if not alone.all():
            t, start, samples = t[~alone], start[~alone], samples[~alone]
            mean = samples.mean(axis=1)
            slope = np.vecdot(x - x_mean, samples - mean[:, None]) / x_var
            intercept = mean - slope * x_mean
            line = intercept[:, None] + slope[:, None] * np.arange(window + lag, dtype=float)
            shifted = np.lib.stride_tricks.sliding_window_view(c, window + lag)[start - lag]
            with np.errstate(invalid="ignore"):
                top = np.maximum(0.0, np.nanmax(shifted - line, axis=1))
                bottom = np.maximum(0.0, np.nanmax(line - shifted, axis=1))
            mid_now, mid_before = line[:, -1], line[:, -2]
            cols["orta"][t], cols["ust"][t], cols["alt"][t] = mid_now, mid_now + top, mid_now - bottom
            with np.errstate(invalid="ignore"):
                up[t] = ((c[t] > mid_now + top) & (c[t - 1] <= mid_before + top)).astype(float)
                down[t] = ((c[t] < mid_now - bottom) & (c[t - 1] >= mid_before - bottom)).astype(float)
                near = np.zeros(len(t), dtype=bool)
                for price, level in ((c[t], mid_now + top), (c[t - 1], mid_before + top),
                                     (c[t], mid_now - bottom), (c[t - 1], mid_before - bottom)):
                    near |= ~(np.abs(price - level) > NEAR * np.maximum(np.abs(price), np.abs(level)))
            alone_bars = np.concatenate((todo[begin:begin + BATCH][alone], t[near]))
        else:
            alone_bars = t
        for bar in alone_bars:
            one_bar(int(bar))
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
    if len(lows) >= 2:
        # Her mumda o ana kadar doğrulanmış son iki dip, bütün mumlar için tek seferde (G-1080).
        t = np.arange(n)
        known = np.searchsorted(lows + pivot, t, side="right")  # t'de doğrulanmış dip sayısı
        ready = known >= 2
        p2, p1 = lows[np.where(ready, known - 1, 1)], lows[np.where(ready, known - 2, 0)]
        ready &= (p1 >= t - window) & (t - p2 < recent) & (p2 - p1 > apart)
        # %2 yüksek: eksi değerli göstergelerde (MACD, DI farkı, CCI, OBV) de yukarı yönde
        with np.errstate(invalid="ignore"):
            found = (c[p2] < c[p1] * 0.98) & (values[p2] > values[p1] + np.abs(values[p1]) * 0.02)
        out = (ready & found).astype(float)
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

