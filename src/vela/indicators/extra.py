"""Ek göstergeler (08.12, Yağız: "daha fazla indikatör").

Hepsi sadece geçmiş mumlara bakar (geleceğe bakmama testi kayıttaki her göstergeyi denetler).
Hareketli ortalamalar: WMA, Hull, DEMA, TEMA, VWMA. Trend: Parabolik SAR, Supertrend, Aroon.
Momentum: ROC, Momentum, Stokastik RSI, Awesome Oscillator. Hacim: MFI, Chaikin Para Akışı. Oynaklık: standart sapma.
11.12: ikinci (G-200) ve üçüncü (G-230) paketler dosyanın sonunda.
"""

import math

import numpy as np
import pandas as pd

from vela.indicators.atr import atr
from vela.indicators.moving_averages import ema
from vela.indicators.rsi import rsi
from vela.metrics.year import days_per_year_each


def _check_window(window: int, least: int = 1) -> None:
    if window < least:
        raise ValueError(f"window değeri {least}'den küçük olamaz.")


def _full_windows(values: np.ndarray, window: int) -> np.ndarray:
    """Her kayan pencere için: içinde boş ya da sonsuz değer yok mu? (pandas'ın kayan penceresi ikisini de boş sayar)"""
    if not isinstance(window, (int, np.integer)):  # pandas'ın kayan penceresinin verdiği ret (G-1080 öncesiyle aynı)
        raise ValueError("window must be an integer 0 or greater")
    bad = np.concatenate(([0], np.cumsum(~np.isfinite(values))))
    return bad[window:] == bad[:-window]


def _rolling_dot(series: pd.Series, window: int, weights: np.ndarray) -> pd.Series:
    """Her pencerenin ağırlıklarla çarpımlarının toplamı; bütün pencereler tek seferde (G-1080; eskiden pencere başına
    bir Python çağrısı). `np.vecdot` her pencereyi `np.dot` ile aynı sırayla toplar: sonuç son basamağa kadar aynıdır
    (`@` ve `einsum` aynı değildir)."""
    values = series.to_numpy(dtype=float)
    full = _full_windows(values, window)
    out = np.full(len(values), np.nan)
    if len(values) >= window:
        with np.errstate(invalid="ignore", over="ignore"):
            dots = np.vecdot(np.lib.stride_tricks.sliding_window_view(values, window), weights)
        out[window - 1:] = np.where(full, dots, np.nan)
    return pd.Series(out, index=series.index, name=series.name)


def wma(series: pd.Series, window: int = 20) -> pd.Series:
    """Ağırlıklı hareketli ortalama: en yeni fiyatın ağırlığı window, en eskinin 1."""
    _check_window(window)
    weights = np.arange(1, window + 1, dtype=float)
    return _rolling_dot(series, window, weights) / weights.sum()


def hma(series: pd.Series, window: int = 20) -> pd.Series:
    """Hull hareketli ortalaması: WMA(2·WMA(n/2) − WMA(n), √n). Gecikmesi az, yine de yumuşak."""
    _check_window(window, 2)
    half = wma(series, max(1, window // 2))
    full = wma(series, window)
    return wma(2 * half - full, max(1, int(math.sqrt(window))))


def dema(series: pd.Series, window: int = 20) -> pd.Series:
    """Çift üstel ortalama: 2·EMA − EMA(EMA)."""
    first = ema(series, window)
    return 2 * first - ema(first, window)


def tema(series: pd.Series, window: int = 20) -> pd.Series:
    """Üçlü üstel ortalama: 3·EMA − 3·EMA(EMA) + EMA(EMA(EMA))."""
    first = ema(series, window)
    second = ema(first, window)
    return 3 * first - 3 * second + ema(second, window)


def vwma(close: pd.Series, volume: pd.Series, window: int = 20) -> pd.Series:
    """Hacim ağırlıklı hareketli ortalama: Σ(kapanış·hacim) / Σhacim. Hacim yoksa NaN."""
    _check_window(window)
    volume_sum = volume.rolling(window).sum()
    return (close * volume).rolling(window).sum() / volume_sum.where(volume_sum > 0)


def stddev(series: pd.Series, window: int = 20) -> pd.Series:
    """Standart sapma (anakütle, TradingView'deki gibi)."""
    _check_window(window, 2)
    return series.rolling(window).std(ddof=0)


def roc(series: pd.Series, window: int = 12) -> pd.Series:
    """Değişim oranı (%): bugünkü kapanışın window mum önceki kapanışa göre yüzde değişimi."""
    _check_window(window)
    previous = series.shift(window)
    return 100 * (series / previous.where(previous != 0) - 1)


def momentum(series: pd.Series, window: int = 10) -> pd.Series:
    """Momentum: bugünkü kapanış − window mum önceki kapanış."""
    _check_window(window)
    return series - series.shift(window)


def mfi(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int = 14) -> pd.Series:
    """Para Akışı Endeksi (0–100): hacimle ağırlıklı RSI. Tipik fiyat yükseldiği günlerin akışı pozitif sayılır."""
    _check_window(window)
    typical = (high + low + close) / 3
    flow = typical * volume
    change = typical.diff()
    positive = flow.where(change > 0, 0.0).rolling(window).sum()
    negative = flow.where(change < 0, 0.0).rolling(window).sum()
    total = positive + negative
    result = 100 * positive / total.where(total > 0)
    result.iloc[:window] = np.nan  # ilk değişim ikinci mumda: pencere window+1 mum ister
    return result


def cmf(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int = 20) -> pd.Series:
    """Chaikin Para Akışı (−1…1): kapanışın gün içi aralıktaki yeriyle ağırlıklı hacim, pencere toplamına bölünür."""
    _check_window(window)
    spread = high - low
    multiplier = ((close - low) - (high - close)) / spread.where(spread > 0)
    flow = multiplier.fillna(0.0) * volume
    volume_sum = volume.rolling(window).sum()
    return flow.rolling(window).sum() / volume_sum.where(volume_sum > 0)


def stoch_rsi(close: pd.Series, window: int = 14, stoch_window: int = 14, k: int = 3, d: int = 3) -> pd.DataFrame:
    """Stokastik RSI (0–100): RSI'ın son stoch_window mumdaki yerine stokastik uygulanır; %K ve %D yumuşatılır."""
    _check_window(stoch_window)
    _check_window(k)
    _check_window(d)
    strength = rsi(close, window)
    lowest = strength.rolling(stoch_window).min()
    highest = strength.rolling(stoch_window).max()
    spread = highest - lowest
    raw = 100 * (strength - lowest) / spread.where(spread > 0)
    percent_k = raw.rolling(k).mean()
    return pd.DataFrame({"k": percent_k, "d": percent_k.rolling(d).mean()}, index=close.index)


def aroon(high: pd.Series, low: pd.Series, window: int = 25) -> pd.DataFrame:
    """Aroon yukarı/aşağı (0–100): son window+1 mumdaki en yüksek/en düşük fiyattan bu yana geçen mum sayısı."""
    _check_window(window)
    if not isinstance(window, (int, np.integer)):  # pandas'ın kayan penceresinin verdiği ret (G-670 öncesiyle aynı)
        raise ValueError("window must be an integer 0 or greater")
    span = window + 1

    def bars_since(series: pd.Series, pick) -> pd.Series:
        # Bütün pencereler tek seferde (G-670; eskiden pencere başına bir Python çağrısı). İçinde boş ya da sonsuz
        # değer olan pencere boş kalır (pandas'ın kayan penceresi gibi).
        values = series.to_numpy(dtype=float)
        out = np.full(len(values), np.nan)
        if len(values) >= span:
            windows = np.lib.stride_tricks.sliding_window_view(values, span)
            full = np.isfinite(windows).all(axis=1)
            out[span - 1:][full] = span - 1 - pick(windows[full], axis=1)
        return pd.Series(out, index=series.index)

    since_high, since_low = bars_since(high, np.argmax), bars_since(low, np.argmin)
    return pd.DataFrame({"aroon_up": 100 * (window - since_high) / window,
                         "aroon_down": 100 * (window - since_low) / window}, index=high.index)


def awesome(high: pd.Series, low: pd.Series, fast: int = 5, slow: int = 34) -> pd.Series:
    """Awesome Oscillator: orta fiyatın (yüksek+düşük)/2 fast ve slow mumluk basit ortalamalarının farkı."""
    _check_window(fast)
    _check_window(slow)
    median = (high + low) / 2
    return median.rolling(fast).mean() - median.rolling(slow).mean()


def psar(high: pd.Series, low: pd.Series, step: float = 0.02, max_step: float = 0.2) -> pd.Series:
    """Parabolik SAR (Wilder): yükselişte fiyatın altında, düşüşte üstünde ilerleyen durdurma noktası.

    Başlangıç yönü ikinci mumun kapanışı yerine yüksek fiyatların karşılaştırmasıyla seçilir; SAR hiçbir zaman
    önceki iki mumun aralığının içine girmez. Fiyat SAR'ı geçince yön döner, SAR o dönemin uç noktasına atlar.
    """
    if not 0 < step <= max_step:
        raise ValueError("step 0'dan büyük ve max_step'ten küçük ya da eşit olmalı.")
    highs = high.to_numpy(dtype=float)
    lows = low.to_numpy(dtype=float)
    result = np.full(len(highs), np.nan)
    if len(highs) < 2:
        return pd.Series(result, index=high.index)
    rising = highs[1] >= highs[0]
    sar = lows[0] if rising else highs[0]
    extreme = highs[1] if rising else lows[1]
    factor = step
    result[1] = sar
    for i in range(2, len(highs)):
        sar = sar + factor * (extreme - sar)
        if rising:
            sar = min(sar, lows[i - 1], lows[i - 2])
            if lows[i] < sar:  # yön döner
                rising, sar, extreme, factor = False, extreme, lows[i], step
            elif highs[i] > extreme:
                extreme, factor = highs[i], min(factor + step, max_step)
        else:
            sar = max(sar, highs[i - 1], highs[i - 2])
            if highs[i] > sar:
                rising, sar, extreme, factor = True, extreme, highs[i], step
            elif lows[i] < extreme:
                extreme, factor = lows[i], min(factor + step, max_step)
        result[i] = sar
    return pd.Series(result, index=high.index)


def supertrend(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 10, mult: float = 3.0) -> pd.Series:
    """Supertrend: orta fiyat ± mult·ATR bantları; yükselişte alt bant, düşüşte üst bant gösterilir.

    Bantlar sadece trend yönünde sıkılaşır (alt bant düşmez, üst bant yükselmez); kapanış karşı bandı geçince yön döner.
    """
    if mult <= 0:
        raise ValueError("mult 0'dan büyük olmalı.")
    middle = ((high + low) / 2).to_numpy(dtype=float)
    width = mult * atr(high, low, close, window).to_numpy(dtype=float)
    closes = close.to_numpy(dtype=float)
    result = np.full(len(closes), np.nan)
    upper = lower = None
    rising = True
    for i in range(len(closes)):
        if np.isnan(width[i]):
            continue
        basic_upper, basic_lower = middle[i] + width[i], middle[i] - width[i]
        if upper is None:
            upper, lower = basic_upper, basic_lower
            rising = closes[i] >= middle[i]
        else:
            upper = basic_upper if basic_upper < upper or closes[i - 1] > upper else upper
            lower = basic_lower if basic_lower > lower or closes[i - 1] < lower else lower
            if rising and closes[i] < lower:
                rising = False
            elif not rising and closes[i] > upper:
                rising = True
        result[i] = lower if rising else upper
    return pd.Series(result, index=close.index)


# --- 11.12 (Yağız, G-200): ikinci paket ------------------------------------------------------------------
# VWAP, Pivot, Bollinger %B ve bant genişliği, Chandelier çıkışı, Sıkışma, Tarihsel oynaklık, KAMA, Z-skor,
# Doğrusal regresyon kanalı, A/D çizgisi. Hepsi sadece geçmiş mumlara bakar.

# Dönem kodu (VWAP ve Pivot): 0 gün, 1 hafta, 2 ay, 3 yıl. Ayar penceresi sayı aldığı için kod sayıdır.
PERIOD_NAMES = {0: "gün", 1: "hafta", 2: "ay", 3: "yıl"}


_KEY_SPAN = 10 ** 7  # anahtar = etkin dönem · _KEY_SPAN + _KEY_SHIFT + dönem içi sayı (dönemler çakışmaz)
_KEY_SHIFT = 4 * 10 ** 6  # 1970 öncesi günler eksi sayıdır; kaydırınca dönem kodu anahtardan doğru okunur


def _bar_periods(index: pd.DatetimeIndex) -> np.ndarray:
    """Mumun kendi dönem kodu: −1 gün içi (ya da bilinmiyor), 0 gün, 1 hafta, 2 ay ve üstü.

    O ana kadarki en kısa mum aralığından bulunur (sadece geçmiş). En kısa aralık hafta sonu ve tatillerden etkilenmez
    ve sadece küçülebilir: verinin ilk mumlarında iri sanılan mum sonra inceltilebilir, tersi olmaz.
    """
    seconds = pd.Series(index.values.astype("datetime64[s]").astype(np.int64), dtype="float64").diff()
    steps = seconds.where(seconds > 0).expanding().min().to_numpy()
    day = 86400.0
    out = np.full(len(index), -1)
    with np.errstate(invalid="ignore"):
        out[steps >= 20 * 3600] = 0
        out[steps >= 5 * day] = 1
        out[steps >= 25 * day] = 2
    return out


def _period_keys(index, period: int, longer: bool = False) -> np.ndarray:
    """Her mumun ait olduğu dönemin anahtarı (aynı gün/hafta/ay/yıl → aynı sayı).

    11.12 (G-232): istenen dönem mumdan kısaysa (ör. aylık grafikte haftalık) mumun kendi dönemi kullanılır; yoksa
    pivot hiç çizilmezdi. `longer`: dönem mumdan uzun olmalı (VWAP: mumla aynı dönemde her mumda sıfırlanıp tipik
    fiyata eşit kalırdı); o zaman bir üst dönem kullanılır (aylık grafikte yıl).
    """
    if period != int(period) or int(period) not in PERIOD_NAMES:
        raise ValueError("period 0 (gün), 1 (hafta), 2 (ay) ya da 3 (yıl) olmalıdır.")
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError("Dönemli göstergeler tarih sıralı mum ister.")
    if index.tz is not None:
        index = index.tz_localize(None)
    bar = _bar_periods(index)
    effective = np.maximum(int(period), bar + 1 if longer else bar)
    if len(effective) > 1:
        effective[0] = effective[1]  # ilk mumun aralığı bilinmez; ikinci mumla aynı dönem (ilk mumun değeri değişmez)
    days = np.asarray(index.values.astype("datetime64[D]").astype(np.int64))  # 1970'ten beri gün
    by_period = {0: days, 1: days - np.asarray(index.weekday),  # haftanın pazartesisi
                 2: np.asarray(index.year * 12 + index.month), 3: np.asarray(index.year)}
    keys = np.choose(effective, [by_period[0], by_period[1], by_period[2], by_period[3]])
    return effective * _KEY_SPAN + _KEY_SHIFT + keys


def vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 1) -> pd.Series:
    """Hacim ağırlıklı ortalama fiyat; her dönemin (gün/hafta/ay/yıl) ilk mumunda sıfırlanır. Tipik fiyat kullanılır.

    Dönem mumdan uzun olmalıdır: değilse bir üst dönem kullanılır (günlük grafikte "gün" → hafta, haftalıkta "hafta" → ay).
    """
    keys = _period_keys(close.index, period, longer=True)
    typical = (high + low + close) / 3
    weighted = (typical * volume).groupby(keys).cumsum()
    total = volume.groupby(keys).cumsum()
    result = weighted / total.where(total != 0)
    result.index = close.index
    return result


def _previous_key(key: int) -> int:
    """Takvimde hemen önceki dönemin anahtarı (_period_keys biçiminde; dönem anahtarın içinde)."""
    if key // _KEY_SPAN == 1:
        return key - 7
    return key - 1  # gün, ay (yıl·12 + ay) ve yıl


def previous_period(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 1) -> tuple[np.ndarray, ...]:
    """Her mum için takvimde hemen önceki dönemin en yükseği, en düşüğü ve son kapanışı (pivot ve önceki dönem seviyeleri).

    Dönem mumdan kısaysa mumun kendi dönemi kullanılır (aylık grafikte "hafta" → önceki ay).
    Verideki ilk dönem yarım olabilir: onun değerleri kullanılmaz. Önceki dönemde hiç mum yoksa (tatil haftası,
    gün dönemi için hafta sonu sonrası pazartesi hariç) değer boştur; gün döneminde önceki **işlem** günü esas alınır.
    """
    period = int(period) if period == int(period) else period
    keys = pd.Series(_period_keys(close.index, period), index=close.index)
    frame = pd.DataFrame({"high": high, "low": low, "close": close, "key": keys})
    stats = frame.groupby("key", sort=False).agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    previous = stats.shift(1)  # her dönem bir öncekinin değerlerini kullanır
    previous.iloc[:1] = np.nan  # ilk dönemin öncesi yok
    if len(stats) > 1:
        previous.iloc[1:2] = np.nan  # ilk dönem yarım olabilir: ondan pivot üretilmez
    # Gün dönemi hariç: önceki dönem takvimde hemen önceki olmalı (boşluk varsa değer yok).
    keys_arr = stats.index.to_numpy()
    gap = np.r_[True, keys_arr[:-1] != np.array([_previous_key(k) for k in keys_arr[1:]], dtype=keys_arr.dtype)]
    gap &= keys_arr // _KEY_SPAN != 0
    previous.loc[gap] = np.nan
    rows = previous.loc[keys.to_numpy()]
    return rows["high"].to_numpy(), rows["low"].to_numpy(), rows["close"].to_numpy()


def pivot(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 1) -> pd.DataFrame:
    """Klasik pivot noktaları: önceki dönemin en yüksek, en düşük ve son kapanışından (`previous_period`).

    P = (Y + D + K) / 3, R1 = 2P − D, S1 = 2P − Y, R2 = P + (Y − D), S2 = P − (Y − D).
    """
    h, lo, c = previous_period(high, low, close, period)
    p = (h + lo + c) / 3
    return pd.DataFrame({"p": p, "r1": 2 * p - lo, "s1": 2 * p - h, "r2": p + (h - lo), "s2": p - (h - lo)},
                        index=close.index)


def _bands(close: pd.Series, window: int, k: float) -> tuple[pd.Series, pd.Series, pd.Series]:
    _check_window(window)
    mid = close.rolling(window).mean()
    std = close.rolling(window).std(ddof=0)
    return mid, mid + k * std, mid - k * std


def bollinger_b(close: pd.Series, window: int = 20, k: float = 2.0) -> pd.Series:
    """Bollinger %B: fiyat alt bantta 0, üst bantta 1."""
    _mid, upper, lower = _bands(close, window, k)
    width = upper - lower
    return (close - lower) / width.where(width != 0)


def bollinger_width(close: pd.Series, window: int = 20, k: float = 2.0) -> pd.Series:
    """Bollinger bant genişliği: (üst − alt) / orta, yüzde."""
    mid, upper, lower = _bands(close, window, k)
    return 100 * (upper - lower) / mid.where(mid != 0)


def chandelier(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 22, mult: float = 3.0) -> pd.DataFrame:
    """Chandelier çıkışı: uzun için en yüksek − mult·ATR, kısa için en düşük + mult·ATR."""
    _check_window(window)
    band = mult * atr(high, low, close, window=window)
    return pd.DataFrame({"long": high.rolling(window).max() - band, "short": low.rolling(window).min() + band},
                        index=close.index)


def _linreg_end(series: pd.Series, window: int, spread: bool = True) -> tuple[pd.Series, pd.Series | None]:
    """Son window mumdan geçen en küçük kareler doğrusunun son mumdaki değeri ve (spread ise) artıkların std'si.

    Bütün pencereler tek tabloda hesaplanır (G-1080; eskiden pencere başına iki Python çağrısı). Tablo satır satır
    bitişik bellekte durur: numpy her satırı tek pencereyle aynı sırayla toplar, sonuç son basamağa kadar aynıdır.
    """
    x = np.arange(window, dtype=float)
    x_mean = x.mean()
    x_var = ((x - x_mean) ** 2).sum()
    values = series.to_numpy(dtype=float)
    full = _full_windows(values, window)
    end, std = np.full(len(values), np.nan), np.full(len(values), np.nan)
    if full.any():
        rows = np.ascontiguousarray(np.lib.stride_tricks.sliding_window_view(values, window)[full])
        mean = rows.mean(axis=1)
        slope = np.vecdot(x - x_mean, rows - mean[:, None]) / x_var
        end[window - 1:][full] = mean + slope * (x[-1] - x_mean)
        if spread:
            fitted = mean[:, None] + slope[:, None] * (x - x_mean)
            std[window - 1:][full] = np.sqrt(np.mean((rows - fitted) ** 2, axis=1))
    return (pd.Series(end, index=series.index, name=series.name),
            pd.Series(std, index=series.index, name=series.name) if spread else None)


def linreg(close: pd.Series, window: int = 50, mult: float = 2.0) -> pd.DataFrame:
    """Doğrusal regresyon kanalı: son window mumun doğrusu (son noktası) ± mult · artıkların standart sapması."""
    _check_window(window, 2)
    mid, spread = _linreg_end(close, window)
    return pd.DataFrame({"mid": mid, "upper": mid + mult * spread, "lower": mid - mult * spread}, index=close.index)


def squeeze(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20, k: float = 2.0,
            mult: float = 1.5) -> pd.DataFrame:
    """Sıkışma: Bollinger bandı (k) Keltner kanalının (SMA ± mult·ATR) içindeyse `sikisma` 1, değilse 0.

    `hist`: kapanışın (Donchian ortası + SMA) / 2'den farkının doğrusal regresyon değeri; yön için.
    """
    _check_window(window, 2)
    mid, upper, lower = _bands(close, window, k)
    band = mult * atr(high, low, close, window=window)
    inside = (upper < mid + band) & (lower > mid - band)
    on = inside.astype(float).where(mid.notna() & band.notna())
    base = ((high.rolling(window).max() + low.rolling(window).min()) / 2 + mid) / 2
    hist, _ = _linreg_end(close - base, window, spread=False)
    return pd.DataFrame({"hist": hist, "sikisma": on}, index=close.index)


def bars_per_day_each(index: pd.DatetimeIndex) -> np.ndarray:
    """Her gün içi mum için günlük mum sayısı, sadece o muma kadarki veriden (`bars_per_year_each`)."""
    days = pd.Series(index.normalize(), index=range(len(index)))
    counts = days.groupby(days, sort=False).size()
    finished = counts.iloc[1:].expanding().median().shift(1)  # ilk gün hariç, o günden önce biten günler
    per_day = days.map(finished).to_numpy(dtype=float)
    so_far = days.groupby(days, sort=False).cumcount().to_numpy() + 1.0
    return np.where(np.isnan(per_day), np.maximum(so_far, float(counts.iloc[0])), per_day)


def bars_per_year_each(index) -> np.ndarray:
    """Her mum için yıldaki mum sayısı: günlük 252, haftalık 52, aylık 12; gün içinde günlük mum sayısı × 252.
    Hafta sonu da işlem gören piyasada (kripto) 252 yerine 365 (G-1471).

    11.12 (G-232): sadece o muma kadarki veriden bulunur (eskiden bütün serinin medyanıydı; yarım kalan son gün geçmiş
    değerleri değiştiriyordu). Gün içinde günlük mum sayısı, verinin ilk günü hariç biten günlerin medyanıdır (ilk gün
    çoğu zaman yarımdır); biten gün yoksa ilk günün mum sayısı ile bugünkü sayının büyüğü.
    """
    if not isinstance(index, pd.DatetimeIndex) or len(index) < 2:
        return np.full(len(index), 252.0)
    if index.tz is not None:
        index = index.tz_localize(None)
    periods = _bar_periods(index)
    periods[0] = periods[1]
    days = pd.Series(index.normalize(), index=range(len(index)))
    unique = pd.DatetimeIndex(days.drop_duplicates())
    year = days.map(pd.Series(days_per_year_each(unique), index=unique)).to_numpy()
    out = np.select([periods == 2, periods == 1], [12.0, 52.0], year)
    intraday = periods == -1
    if intraday.any():
        out = np.where(intraday, year * bars_per_day_each(index), out)
    return out


def hist_vol(close: pd.Series, window: int = 20, annual: float = 0) -> pd.Series:
    """Tarihsel oynaklık: log getirilerin standart sapması (ddof=1) × √annual, yüzde.

    annual 0 ise yıldaki mum sayısı mum aralığından bulunur (`bars_per_year_each`, her mum için sadece geçmişten); haftalık grafikte √52 kullanılır.
    """
    _check_window(window, 2)
    factor = math.sqrt(annual) if annual else np.sqrt(bars_per_year_each(close.index))
    returns = np.log(close / close.shift(1))
    return returns.rolling(window).std(ddof=1) * factor * 100


def kama(close: pd.Series, window: int = 10, fast: int = 2, slow: int = 30) -> pd.Series:
    """Kaufman uyarlanabilir ortalaması: trendde hızlı (fast), gürültüde yavaş (slow) EMA gibi davranır."""
    _check_window(window)
    _check_window(fast)
    _check_window(slow)
    if fast >= slow:
        raise ValueError("fast, slow'dan küçük olmalıdır.")
    values = close.to_numpy(dtype=float)
    change = np.abs(close - close.shift(window)).to_numpy()
    noise = close.diff().abs().rolling(window).sum().to_numpy()
    fast_sc, slow_sc = 2 / (fast + 1), 2 / (slow + 1)
    out = np.full(len(values), np.nan)
    previous = np.nan
    for i in range(len(values)):
        if i < window - 1 or np.isnan(values[i]):
            continue
        if np.isnan(previous):
            previous = values[i]  # ilk değer: kapanış
        else:
            er = change[i] / noise[i] if noise[i] > 0 else 0.0
            if np.isnan(er):
                er = 0.0
            sc = (er * (fast_sc - slow_sc) + slow_sc) ** 2
            previous = previous + sc * (values[i] - previous)
        out[i] = previous
    return pd.Series(out, index=close.index)


def zscore(close: pd.Series, window: int = 20) -> pd.Series:
    """Z-skor: kapanışın ortalamadan kaç standart sapma (ddof=0) uzakta olduğu."""
    _check_window(window, 2)
    std = close.rolling(window).std(ddof=0)
    return (close - close.rolling(window).mean()) / std.where(std != 0)


def ad_line(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series) -> pd.Series:
    """Birikim/Dağıtım (A/D) çizgisi: ((K − D) − (Y − K)) / (Y − D) · hacim toplamı. Aralık 0 ise katkı 0."""
    span = high - low
    flow = ((close - low) - (high - close)) / span.where(span != 0)
    return (flow.fillna(0.0) * volume).cumsum()


# --- 11.12 (Yağız, G-230): üçüncü paket ------------------------------------------------------------------
# PPO, TRIX, Ultimate, Vortex, Chaikin osilatörü, Force, Choppiness, Ulcer, Coppock, Fisher, Elder Ray, Connors RSI,
# ALMA, ZLEMA, McGinley. Hepsi sadece geçmiş mumlara bakar.


def _check_fast_slow(fast: int, slow: int) -> None:
    _check_window(fast)
    _check_window(slow)
    if fast >= slow:
        raise ValueError("fast, slow'dan küçük olmalıdır.")


def _true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """Gerçek aralık: max(Y, önceki K) − min(D, önceki K). İlk mumda önceki kapanış yok: boş."""
    previous = close.shift(1)
    return np.maximum(high, previous) - np.minimum(low, previous)


def ppo(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """Yüzde fiyat osilatörü: 100 · (EMA hızlı − EMA yavaş) / EMA yavaş; sinyal ve histogram MACD gibi."""
    _check_fast_slow(fast, slow)
    _check_window(signal)
    slow_line = ema(close, slow)
    line = 100 * (ema(close, fast) - slow_line) / slow_line.where(slow_line != 0)
    signal_line = ema(line, signal)
    return pd.DataFrame({"ppo": line, "signal": signal_line, "hist": line - signal_line}, index=close.index)


def trix(close: pd.Series, window: int = 15, signal: int = 9) -> pd.DataFrame:
    """TRIX: üçlü üstel ortalamanın bir mumluk yüzde değişimi; sinyal onun EMA'sı."""
    _check_window(window)
    _check_window(signal)
    triple = ema(ema(ema(close, window), window), window)
    previous = triple.shift(1)
    line = 100 * (triple / previous.where(previous != 0) - 1)
    return pd.DataFrame({"trix": line, "signal": ema(line, signal)}, index=close.index)


def ultimate(high: pd.Series, low: pd.Series, close: pd.Series, short: int = 7, mid: int = 14,
             long: int = 28) -> pd.Series:
    """Ultimate osilatör (0–100): alım baskısının gerçek aralığa oranı; 3 pencerenin 4:2:1 ağırlıklı ortalaması."""
    for window in (short, mid, long):
        _check_window(window)
    if not short < mid < long:
        raise ValueError("Ultimate osilatörde kısa < orta < uzun olmalıdır.")
    previous = close.shift(1)
    pressure = close - np.minimum(low, previous)
    span = _true_range(high, low, close)

    def average(window):
        total = span.rolling(window).sum()
        return pressure.rolling(window).sum() / total.where(total > 0)

    return 100 * (4 * average(short) + 2 * average(mid) + average(long)) / 7


def vortex(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.DataFrame:
    """Vortex: VI+ = Σ|Y − önceki D| / Σ gerçek aralık, VI− = Σ|D − önceki Y| / Σ gerçek aralık."""
    _check_window(window)
    total = _true_range(high, low, close).rolling(window).sum()
    total = total.where(total > 0)
    plus = (high - low.shift(1)).abs().rolling(window).sum()
    minus = (low - high.shift(1)).abs().rolling(window).sum()
    return pd.DataFrame({"vi_plus": plus / total, "vi_minus": minus / total}, index=close.index)


def chaikin_osc(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, fast: int = 3,
                slow: int = 10) -> pd.Series:
    """Chaikin osilatörü: A/D çizgisinin hızlı ve yavaş EMA'larının farkı."""
    _check_fast_slow(fast, slow)
    line = ad_line(high, low, close, volume)
    return ema(line, fast) - ema(line, slow)


def force_index(close: pd.Series, volume: pd.Series, window: int = 13) -> pd.Series:
    """Force endeksi (Elder): (kapanış değişimi · hacim)'in EMA'sı."""
    _check_window(window)
    return ema(close.diff() * volume, window)


def choppiness(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    """Choppiness endeksi (0–100): 100 · log10(Σ gerçek aralık / (en yüksek − en düşük)) / log10(window).

    Yüksek (61,8 üstü) yatay ve dalgalı piyasa, düşük (38,2 altı) trend demektir.
    """
    _check_window(window, 2)
    total = _true_range(high, low, close).rolling(window).sum()
    spread = high.rolling(window).max() - low.rolling(window).min()
    return 100 * np.log10(total / spread.where(spread > 0)) / math.log10(window)


def ulcer(close: pd.Series, window: int = 14) -> pd.Series:
    """Ulcer endeksi: son window mumdaki tepeden yüzde düşüşlerin karelerinin ortalamasının karekökü."""
    _check_window(window)
    peak = close.rolling(window).max()
    drawdown = 100 * (close - peak) / peak.where(peak != 0)
    return np.sqrt((drawdown ** 2).rolling(window).mean())


def coppock(close: pd.Series, long: int = 14, short: int = 11, window: int = 10) -> pd.Series:
    """Coppock eğrisi: iki değişim oranının (uzun ve kısa ROC) toplamının ağırlıklı hareketli ortalaması.

    İki ROC toplandığı için sıraları sonucu değiştirmez; sıra şartı yok.
    """
    _check_window(long)
    _check_window(short)
    return wma(roc(close, long) + roc(close, short), window)


def fisher(high: pd.Series, low: pd.Series, window: int = 9) -> pd.DataFrame:
    """Fisher dönüşümü (Ehlers): orta fiyatın son window mumdaki yeri −1…1'e ölçeklenip Fisher ile açılır.

    `trigger` bir önceki mumun Fisher değeridir.
    """
    _check_window(window)
    median = (high + low) / 2
    # Döngü düz Python sayılarıyla döner (G-1080): mum başına numpy çağrısı yok, işlemler ve sıraları aynı.
    highest = median.rolling(window).max().to_numpy(dtype=float).tolist()
    lowest = median.rolling(window).min().to_numpy(dtype=float).tolist()
    values = median.to_numpy(dtype=float).tolist()
    out = [math.nan] * len(values)
    level = fish = 0.0
    for i, value in enumerate(values):
        top = highest[i]
        if top != top or value != value:  # boş (NaN) kendine eşit değildir
            level = fish = 0.0  # boşluktan sonra baştan başlar
            continue
        spread = top - lowest[i]
        position = (value - lowest[i]) / spread if spread > 0 else 0.5
        level = min(max(0.66 * (position - 0.5) + 0.67 * level, -0.999), 0.999)
        fish = 0.5 * math.log((1 + level) / (1 - level)) + 0.5 * fish
        out[i] = fish
    line = pd.Series(out, index=high.index, dtype=float)
    return pd.DataFrame({"fisher": line, "trigger": line.shift(1)}, index=high.index)


def elder_ray(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 13) -> pd.DataFrame:
    """Elder Ray: boğa gücü = en yüksek − EMA, ayı gücü = en düşük − EMA."""
    base = ema(close, window)
    return pd.DataFrame({"bull": high - base, "bear": low - base}, index=close.index)


def _streak(close: pd.Series) -> pd.Series:
    """Üst üste yükselen (+) ya da düşen (−) mum sayısı; değişmeyen mumda 0."""
    values = close.to_numpy(dtype=float)
    out = np.zeros(len(values))
    for i in range(1, len(values)):
        if values[i] > values[i - 1]:
            out[i] = out[i - 1] + 1 if out[i - 1] > 0 else 1
        elif values[i] < values[i - 1]:
            out[i] = out[i - 1] - 1 if out[i - 1] < 0 else -1
    return pd.Series(out, index=close.index)


def connors_rsi(close: pd.Series, window: int = 3, streak: int = 2, rank: int = 100) -> pd.Series:
    """Connors RSI (0–100): RSI(kapanış), RSI(seri uzunluğu) ve son getirinin yüzdelik sırasının ortalaması.

    Yüzdelik sıra: önceki `rank` getiriden bugünkünden küçük olanların yüzdesi.
    """
    _check_window(rank)
    returns = close.pct_change()
    history = np.lib.stride_tricks.sliding_window_view(returns.to_numpy(dtype=float), rank + 1) \
        if len(returns) > rank else np.empty((0, rank + 1))
    ranks = np.full(len(returns), np.nan)
    if len(history):
        previous, current = history[:, :-1], history[:, -1:]
        ranked = 100 * (previous < current).sum(axis=1) / rank
        ranked[np.isnan(previous).any(axis=1) | np.isnan(current[:, 0])] = np.nan
        ranks[rank:] = ranked
    return (rsi(close, window) + rsi(_streak(close), streak) + pd.Series(ranks, index=close.index)) / 3


def alma(close: pd.Series, window: int = 9, offset: float = 0.85, sigma: float = 6.0) -> pd.Series:
    """Arnaud Legoux hareketli ortalaması: ağırlıklar Gauss eğrisi; offset tepe noktasının yeri (0 eski, 1 yeni)."""
    _check_window(window)
    if not 0 <= offset <= 1:
        raise ValueError("offset 0 ile 1 arasında olmalıdır.")
    if sigma <= 0:
        raise ValueError("sigma 0'dan büyük olmalıdır.")
    center, width = offset * (window - 1), window / sigma
    weights = np.exp(-((np.arange(window) - center) ** 2) / (2 * width * width))
    weights /= weights.sum()
    return _rolling_dot(close, window, weights)


def zlema(close: pd.Series, window: int = 20) -> pd.Series:
    """Sıfır gecikmeli EMA: EMA(kapanış + (kapanış − (window−1)/2 mum önceki kapanış))."""
    _check_window(window)
    lag = (window - 1) // 2
    return ema(close + (close - close.shift(lag)), window)


def mcginley(close: pd.Series, window: int = 14) -> pd.Series:
    """McGinley Dinamik: MD = önceki + (K − önceki) / (window · (K / önceki)^4). İlk değer basit ortalama."""
    _check_window(window)
    values = close.to_numpy(dtype=float)
    start = close.rolling(window).mean().to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    previous = np.nan
    for i in range(len(values)):
        if np.isnan(values[i]):
            continue  # kapanışı olmayan mumda değer yok; son değer sonraki muma taşınır
        if np.isnan(previous):
            previous = start[i]
        elif values[i] > 0 and previous > 0:
            previous = previous + (values[i] - previous) / (window * (values[i] / previous) ** 4)
        out[i] = previous
    return pd.Series(out, index=close.index)
