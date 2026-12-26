"""Yedinci gösterge paketi (26.12, Yağız; G-1690…G-1692): yaygın kullanılan ve eldekilerde karşılığı olmayan 25 gösterge.

Fiyat seviyeleri: RSI ve MACD uyumsuzluğu, hacim profili seviyeleri, VWAP bantları, Fibonacci, Camarilla, CPR, likidite avı,
emir bloğu, açılış boşluğu, dar ve iç mum.
Trend, momentum, süzgeç: HalfTrend, KDJ, VIDYA, MAMA, Elder Impulse, ortalamaya uzaklık, seri, işlem tutarı, takvim.
Piyasanın geneli: VIX vade yapısı, MOVE, kredi iştahı, bakır/altın, dolar endeksi.

Hepsi sadece geçmiş mumlara bakar: tepe ve dip, iki yanındaki mumlar kapanınca (onaylandığı mumda) kullanılır.
Kayıt dosyanın sonunda.
"""

import math

import numpy as np
import pandas as pd

from vela.indicators import relative
from vela.indicators.extra import _period_keys, _streak, previous_period
from vela.indicators.klasikler import _add, _check, _float, _int, fractal_points
from vela.indicators.moving_averages import ema, sma
from vela.indicators.rsi import rsi

PROFILE_ROWS = 24  # grafikteki hacim profili çiziminin varsayılan satır sayısı
VALUE_AREA = 0.70  # değer alanı: hacmin bu payı
FIBONACCI = {"s236": 0.236, "s382": 0.382, "s500": 0.5, "s618": 0.618, "s786": 0.786}


# --- Fiyat seviyeleri (G-1690) -----------------------------------------------------------------------------

def _swing_pairs(points: list[float], line: list[float], pivot: int, lookback: int) -> tuple[list[float], list[float]]:
    """Art arda iki onaylı dipte: (fiyat daha düşük, gösterge daha yüksek) ve (fiyat daha yüksek, gösterge daha düşük)."""
    regular, hidden = [0.0] * len(points), [0.0] * len(points)
    before_at, before_price, before_line = -1, math.nan, math.nan
    for i, price in enumerate(points):
        if price != price:
            continue
        at, value = i - pivot, line[i - pivot]
        if before_at >= 0 and at - before_at <= lookback:
            regular[i] = float(price < before_price and value > before_line)
            hidden[i] = float(price > before_price and value < before_line)
        before_at, before_price, before_line = at, price, value
    return regular, hidden


def divergence(high: pd.Series, low: pd.Series, line: pd.Series, pivot: int = 5, lookback: int = 60) -> pd.DataFrame:
    """Uyumsuzluk (1/0), ikinci tepe ya da dip onaylanınca (`pivot` mum sonra) tek mumda 1 olur.

    Olağan boğa: fiyat daha düşük dip, gösterge daha yüksek dip yapar (dönüş). Gizli boğa: tersi (trendin devamı).
    Ayı tarafı aynı kuralın tepelerdeki halidir. İki nokta arası en çok `lookback` mumdur.
    """
    _check(lookback)
    points = fractal_points(high, low, pivot)
    values = line.tolist()
    bull, hidden_bull = _swing_pairs(points["alt"].tolist(), values, pivot, lookback)
    bear, hidden_bear = _swing_pairs((-points["ust"]).tolist(), [-value for value in values], pivot, lookback)
    return pd.DataFrame({"boga": bull, "ayi": bear, "gizli_boga": hidden_bull, "gizli_ayi": hidden_bear}, index=high.index)


def _macd_line(close: pd.Series) -> pd.Series:
    return (ema(close, 12) - ema(close, 26)).where(close.notna().cumsum() >= 26)


def _profile_levels(low: np.ndarray, high: np.ndarray, volume: np.ndarray) -> np.ndarray:
    """Her satırı bir pencere olan mumlardan (POC, değer alanı üstü, altı). Hacmi olmayan pencere boştur."""
    bottom, top = low.min(axis=1), high.max(axis=1)
    step = (top - bottom) / PROFILE_ROWS
    span = high - low
    below = np.zeros((len(low), PROFILE_ROWS + 1))  # her satır sınırının altında kalan hacim
    for edge in range(1, PROFILE_ROWS):
        price = (bottom + edge * step)[:, None]
        share = np.where(span > 0, np.clip((price - low) / np.where(span > 0, span, 1.0), 0, 1), low < price)
        below[:, edge] = (volume * share).sum(axis=1)
    total = below[:, -1] = volume.sum(axis=1)
    rows = np.diff(below, axis=1)
    first = last = rows.argmax(axis=1)
    poc, every = first, np.arange(len(low))
    held = rows[every, poc]
    padded = np.pad(rows, ((0, 0), (1, 1)), constant_values=-1.0)
    for _ in range(PROFILE_ROWS - 1):  # komşu iki satırdan hacmi büyük olan eklenir
        growing = held < VALUE_AREA * total
        if not growing.any():
            break
        above, under = padded[every, last + 2], padded[every, first]
        up = above >= under
        held = held + np.where(growing, np.where(up, above, under), 0.0)
        last, first = last + (growing & up), first - (growing & ~up)
    levels = np.column_stack((bottom + (poc + 0.5) * step, bottom + (last + 1) * step, bottom + first * step))
    levels[~(total > 0)] = np.nan
    return levels


def volume_levels(high: pd.Series, low: pd.Series, volume: pd.Series, window: int = 100) -> pd.DataFrame:
    """Son `window` mumun hacim profili: en çok işlem gören fiyat (POC) ve hacmin %70'inin döndüğü alanın üstü ve altı.

    Her mumun hacmi düşük–yüksek aralığına eşit yayılır (mumun içindeki gerçek dağılım bilinmez).
    """
    _check(window)
    out = np.full((len(high), 3), np.nan)
    if len(high) >= window:
        view = [np.lib.stride_tricks.sliding_window_view(series.to_numpy(dtype=float), window)
                for series in (low, high, volume.fillna(0.0))]
        chunk = max(1, 400_000 // window)  # bellek sınırlı kalsın
        out[window - 1:] = np.vstack([_profile_levels(*(part[i:i + chunk] for part in view))
                                      for i in range(0, len(view[0]), chunk)])
    return pd.DataFrame(out, index=high.index, columns=["poc", "ust", "alt"])


def vwap_bands(prices: pd.DataFrame, period: int = 1, k: float = 1.0) -> pd.DataFrame:
    """Dönem başında sıfırlanan VWAP ve hacim ağırlıklı standart sapmanın `k` katı uzağındaki iki bant."""
    typical = (prices["high"] + prices["low"] + prices["close"]) / 3
    keys = _period_keys(prices.index, period, longer=True)
    base = typical.groupby(keys).transform("first")  # küçük farklarla toplanır: kare toplamında yuvarlama büyümesin
    volume, gap = prices["volume"], typical - base

    def average(values: pd.Series) -> pd.Series:
        total = volume.where(values.notna()).groupby(keys).cumsum()
        return (values * volume).groupby(keys).cumsum() / total.where(total > 0)

    mean = average(gap)
    width = k * np.sqrt((average(gap ** 2) - mean ** 2).clip(lower=0))
    middle = base + mean
    return pd.DataFrame({"vwap": middle, "upper": middle + width, "lower": middle - width}, index=prices.index)


def fibonacci(high: pd.Series, low: pd.Series, pivot: int = 10) -> pd.DataFrame:
    """Onaylanmış son dip ile son tepe arasındaki Fibonacci geri çekilme seviyeleri.

    Tepe daha yeniyse seviyeler tepeden aşağı (yükselişin düzeltmesi), dip daha yeniyse dipten yukarı sayılır.
    """
    points = fractal_points(high, low, pivot)
    order = pd.Series(np.arange(len(high), dtype=float), index=high.index)
    newer_top = order.where(points["ust"].notna()).ffill() >= order.where(points["alt"].notna()).ffill()
    levels = points.ffill()
    spread = (levels["ust"] - levels["alt"]).where(levels["ust"] > levels["alt"])
    return pd.DataFrame({name: (levels["ust"] - share * spread).where(newer_top, levels["alt"] + share * spread)
                         for name, share in FIBONACCI.items()}, index=high.index)


def camarilla(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 1) -> pd.DataFrame:
    """Camarilla pivotları: biten dönemin kapanışı ± aralığın 1,1/4 ve 1,1/2'si. 3'ler dönüş, 4'ler kırılım seviyesidir."""
    top, bottom, last = previous_period(high, low, close, period)
    spread = 1.1 * (top - bottom)
    return pd.DataFrame({"r4": last + spread / 2, "r3": last + spread / 4, "s3": last - spread / 4, "s4": last - spread / 2},
                        index=close.index)


def central_range(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 1) -> pd.DataFrame:
    """Merkezî pivot aralığı (CPR): biten dönemin pivotu, orta fiyatı ve onun pivota göre simetriği. Dar aralık
    sakin geçmiş dönemi gösterir."""
    top, bottom, last = previous_period(high, low, close, period)
    middle, pivot = (top + bottom) / 2, (top + bottom + last) / 3
    other = 2 * pivot - middle
    return pd.DataFrame({"ust": np.fmax(middle, other), "pivot": pivot, "alt": np.fmin(middle, other)}, index=close.index)


def _sweeps(points: list[float], high: list[float], close: list[float]) -> list[float]:
    out, level = [0.0] * len(high), math.nan
    for i, (point, top, price) in enumerate(zip(points, high, close)):
        if top > level:  # seviye bir kez alınır: ya av ya kırılım
            out[i], level = float(price < level), math.nan
        if point == point:
            level = point
    return out


def liquidity_sweep(high: pd.Series, low: pd.Series, close: pd.Series, pivot: int = 5) -> pd.DataFrame:
    """Likidite avı (1/0): mum onaylı son tepenin üstüne çıkıp altında kapanırsa `ayi`, son dibin altına inip üstünde
    kapanırsa `boga`. Seviyenin ötesinde kapanış kırılımdır, av sayılmaz."""
    points = fractal_points(high, low, pivot)
    return pd.DataFrame({"boga": _sweeps((-points["alt"]).tolist(), (-low).tolist(), (-close).tolist()),
                         "ayi": _sweeps(points["ust"].tolist(), high.tolist(), close.tolist())}, index=high.index)


def _blocks(points: list[float], high: list[float], low: list[float], close: list[float],
            pivot: int) -> tuple[list[float], list[float]]:
    """Her mumda geçerli en yeni boğa bloğunun (altı, üstü)."""
    bottoms, tops = [math.nan] * len(high), [math.nan] * len(high)
    blocks: list[tuple[float, float]] = []
    level, level_at = math.nan, 0
    for i, price in enumerate(close):
        if any(price < bottom for bottom, _ in blocks):
            blocks = [block for block in blocks if price >= block[0]]
        if points[i] == points[i]:
            level, level_at = points[i], i - pivot
        if price > level:
            origin = min(range(level_at, i + 1), key=low.__getitem__)
            blocks.append((low[origin], high[origin]))
            level = math.nan
        if blocks:
            bottoms[i], tops[i] = blocks[-1]
    return bottoms, tops


def order_blocks(high: pd.Series, low: pd.Series, close: pd.Series, pivot: int = 5) -> pd.DataFrame:
    """Emir bloğu: kapanış onaylı son tepeyi aşınca, o tepeden kırılıma kadarki en düşük mumun aralığı (boğa); tersi ayı.

    Kapanış bloğun öbür yanına geçince blok geçersizdir ve ondan önceki geçerli blok görünür.
    """
    points = fractal_points(high, low, pivot)
    highs, lows, closes = high.tolist(), low.tolist(), close.tolist()
    bull_low, bull_high = _blocks(points["ust"].tolist(), highs, lows, closes, pivot)
    bear_high, bear_low = _blocks((-points["alt"]).tolist(), [-value for value in lows], [-value for value in highs],
                                  [-value for value in closes], pivot)  # aynı hesap, ters fiyatla
    return pd.DataFrame({"boga_ust": bull_high, "boga_alt": bull_low, "ayi_ust": [-value for value in bear_high],
                         "ayi_alt": [-value for value in bear_low]}, index=high.index, dtype=float)


def opening_gap(prices: pd.DataFrame) -> pd.Series:
    """Açılış boşluğu (%): açılışın önceki kapanışa uzaklığı."""
    before = prices["close"].shift(1)
    return 100 * (prices["open"] / before.where(before > 0) - 1)


def narrow_bars(high: pd.Series, low: pd.Series) -> pd.DataFrame:
    """1/0: `nr7` son 7 mumun en dar aralığı, `ic_mum` önceki mumun içinde kalan, `dis_mum` önceki mumu iki yandan aşan."""
    spread, top, bottom = high - low, high.shift(1), low.shift(1)
    return pd.DataFrame({"nr7": spread < spread.shift(1).rolling(6).min(), "ic_mum": (high < top) & (low > bottom),
                         "dis_mum": (high > top) & (low < bottom)}, index=high.index).astype(float)


# --- Trend, momentum, takvim (G-1691) ----------------------------------------------------------------------

def halftrend(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 2) -> pd.Series:
    """HalfTrend: basamaklı trend çizgisi. Yükselişte sadece yükselir; tepelerin ortalaması çizginin altına inip kapanış
    önceki dibi kırınca düşüşe döner (düşüşte tersi)."""
    _check(window)
    table = pd.DataFrame({"high": high, "low": low, "close": close, "top": high.rolling(window).max(),
                          "bottom": low.rolling(window).min(), "high_mean": sma(high, window), "low_mean": sma(low, window),
                          "before_high": high.shift(1), "before_low": low.shift(1)}).dropna()
    out: list[float] = []
    rising, floor, ceiling, line = True, math.nan, math.nan, math.nan
    for row in table.itertuples(index=False):
        turned = False
        if rising:
            floor = row.bottom if floor != floor else max(floor, row.bottom)
            if row.high_mean < floor and row.close < row.before_low:
                rising, ceiling, turned = False, row.top, True
        else:
            ceiling = min(ceiling, row.top)
            if row.low_mean > ceiling and row.close > row.before_high:
                rising, floor, turned = True, row.bottom, True
        if line != line:
            line = floor
        elif not turned:  # dönüş mumunda çizgi kaldığı yerden sürer
            line = max(line, floor) if rising else min(line, ceiling)
        out.append(line)
    return pd.Series(out, index=table.index, dtype=float).reindex(close.index)


def kdj(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 9, smooth: int = 3) -> pd.DataFrame:
    """KDJ: 50'den başlayan üssel ortalamalı stokastik ve J = 3K − 2D (0–100 dışına taşar; uçlar aşırılıktır)."""
    _check(window, smooth)
    lowest = low.rolling(window).min()
    spread = high.rolling(window).max() - lowest
    place = (100 * (close - lowest) / spread.where(spread > 0)).mask(spread == 0, 50.0)

    def smoothed(values: pd.Series) -> pd.Series:
        return (values - 50).pipe(lambda gap: pd.concat([pd.Series([0.0]), gap.dropna()])).ewm(
            alpha=1 / smooth, adjust=False).mean().iloc[1:].reindex(values.index) + 50

    k = smoothed(place)
    d = smoothed(k)
    return pd.DataFrame({"k": k, "d": d, "j": 3 * k - 2 * d}, index=close.index)


def vidya(close: pd.Series, window: int = 14, speed: int = 9) -> pd.Series:
    """VIDYA (Chande): hızı |CMO| ile değişen üssel ortalama; trendde hızlanır, yatayda neredeyse durur."""
    _check(window, speed)
    change = close.diff()
    size = change.abs().rolling(speed).sum()
    pace = (change.rolling(speed).sum().abs() / size.where(size > 0)).mask(size == 0, 0.0).clip(0, 1) * 2 / (window + 1)
    line, out = math.nan, []
    for price, before, share in zip(close.tolist(), close.shift(1).tolist(), pace.tolist()):
        if price == price and share == share:
            line = before if line != line else line
            line += share * (price - line)
            out.append(line)
        else:
            out.append(math.nan)
    return pd.Series(out, index=close.index, dtype=float)


MAMA_WARM_UP = 32  # dönem ölçümünün oturduğu mum sayısı (TA-Lib ile aynı)


def mama(middle: pd.Series, fast: float = 0.5, slow: float = 0.05) -> pd.DataFrame:
    """MAMA / FAMA (Ehlers): hızını fiyat dalgasının evresinden alan ortalama ve onun yavaş izleyicisi.

    MAMA'nın FAMA'yı yukarı kesmesi yükseliş sayılır; yatay piyasada iki çizgi yan yana kalır.
    """
    if not 0 < slow <= fast <= 1:
        raise ValueError("Yavaş sınır 0'dan büyük, hızlı sınırdan küçük olmalı.")
    filled = middle.dropna()
    values = filled.tolist()
    out = np.full((len(values), 2), np.nan)
    smooth, trend, quad, phase_in = ([0.0] * 7 for _ in range(4))  # en yenisi sonda
    i2 = q2 = real = imaginary = period = phase = 0.0
    line = follower = values[0] if values else math.nan

    def turned(series: list[float], scale: float) -> float:
        """Hilbert dönüşümü: dalganın çeyrek dönem kaydırılmış hali."""
        return (0.0962 * (series[-1] - series[-7]) + 0.5769 * (series[-3] - series[-5])) * scale

    def push(series: list[float], value: float) -> None:
        del series[0]
        series.append(value)

    for i in range(3, len(values)):
        price = values[i]
        scale = 0.075 * period + 0.54
        push(smooth, (4 * price + 3 * values[i - 1] + 2 * values[i - 2] + values[i - 3]) / 10)
        if i < 9:  # süzgecin yedi değeri dolmadan dalga ölçülmez
            continue
        push(trend, turned(smooth, scale))
        push(quad, turned(trend, scale))
        push(phase_in, trend[-4])
        new_i2 = 0.2 * (phase_in[-1] - turned(quad, scale)) + 0.8 * i2
        new_q2 = 0.2 * (quad[-1] + turned(phase_in, scale)) + 0.8 * q2
        real = 0.2 * (new_i2 * i2 + new_q2 * q2) + 0.8 * real
        imaginary = 0.2 * (new_i2 * q2 - new_q2 * i2) + 0.8 * imaginary
        i2, q2, before = new_i2, new_q2, period
        if imaginary and real:
            angle = math.atan(imaginary / real)
            period = 2 * math.pi / angle if angle else period
        period = min(max(min(period, 1.5 * before), 0.67 * before, 6.0), 50.0)
        period = 0.2 * period + 0.8 * before
        last_phase, phase = phase, math.degrees(math.atan(quad[-1] / phase_in[-1])) if phase_in[-1] else 0.0
        pace = max(fast / max(last_phase - phase, 1.0), slow)
        line += pace * (price - line)
        follower += 0.5 * pace * (line - follower)
        if i >= MAMA_WARM_UP:
            out[i] = line, follower
    return pd.DataFrame(out, index=filled.index, columns=["mama", "fama"]).reindex(middle.index)


def impulse(close: pd.Series, window: int = 13) -> pd.Series:
    """Elder Impulse: EMA ve MACD histogramı birlikte yükseliyorsa 1, birlikte düşüyorsa −1, değilse 0."""
    line = ema(close, 12) - ema(close, 26)
    trend, push = ema(close, window).diff(), (line - ema(line, 9)).diff()
    return ((trend > 0) & (push > 0)).astype(float) - ((trend < 0) & (push < 0)).astype(float)


def average_distance(close: pd.Series, window: int = 50) -> pd.Series:
    """Ortalamaya uzaklık (%): kapanış, basit ortalamasının yüzde kaç üstünde (altında)?"""
    mean = sma(close, window)
    return 100 * (close / mean.where(mean > 0) - 1)


def turnover(close: pd.Series, volume: pd.Series, window: int = 20) -> pd.Series:
    """Ortalama işlem tutarı (sembolün para biriminde milyon): kapanış × hacim. Az işlem gören hisseyi elemek içindir."""
    _check(window)
    return (close * volume).where(volume > 0).rolling(window, min_periods=max(1, window // 2)).mean() / 1e6


def calendar(index: pd.Index) -> pd.DataFrame:
    """Takvim: haftanın günü (1 pazartesi), ay, ayın kaçıncı işlem günü ve ayda kalan hafta içi gün (tatiller sayılmaz).

    Verinin başladığı ay yarım olabilir: orada işlem günü sırası boştur. Haftalık mumda gün, mumun tarihidir.
    """
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError("Takvim göstergesi tarih sıralı mum ister.")
    days = pd.Series((index.tz_localize(None) if index.tz is not None else index).normalize(), index=index)
    months = days.dt.year * 12 + days.dt.month
    count = days.ne(days.shift(1)).groupby(months).cumsum().where(months != months.iloc[:1].max())
    today = days.to_numpy().astype("datetime64[D]")
    next_month = today.astype("datetime64[M]") + np.timedelta64(1, "M")
    left = np.busday_count(today + np.timedelta64(1, "D"), next_month.astype("datetime64[D]"))
    return pd.DataFrame({"gun": days.dt.dayofweek + 1, "ay": days.dt.month, "ay_gunu": count, "kalan": left},
                        index=index).astype(float)


# --- Piyasanın geneli (G-1692) -----------------------------------------------------------------------------

def _series(prices: pd.DataFrame, ticker: str, name: str, late: bool = False) -> pd.Series:
    return relative.aligned_close(prices, ticker, name, strict=True, daily=True, late=late)


def _ratio_trend(top: pd.Series, bottom: pd.Series, window: int) -> pd.Series:
    """Oranın kendi `window` mumluk ortalamasına uzaklığı (%). Oranın seviyesi fonların temettüsüyle kayar, bu değer kaymaz."""
    return average_distance(top / bottom.where(bottom > 0), window)


def vix_term(prices: pd.DataFrame) -> pd.Series:
    """VIX / 3 aylık VIX: 1'in üstü, piyasanın yakın vadeyi uzaktan daha riskli gördüğünü (panik) gösterir."""
    return _series(prices, "^VIX", "VIX") / _series(prices, "^VIX3M", "3 aylık VIX")


def credit_appetite(prices: pd.DataFrame, window: int = 50) -> pd.Series:
    """Kredi iştahı: riskli şirket tahvili fonunun (HYG) devlet tahvili fonuna (IEF) oranı, kendi ortalamasına göre (%)."""
    return _ratio_trend(_series(prices, "HYG", "HYG"), _series(prices, "IEF", "IEF"), window)


def copper_gold(prices: pd.DataFrame, window: int = 50) -> pd.Series:
    """Bakır / altın oranı, kendi ortalamasına göre (%). Yükselmesi büyüme beklentisinin arttığı şeklinde okunur."""
    return _ratio_trend(_series(prices, "HG=F", "Bakır", late=True), _series(prices, "GC=F", "Altın", late=True), window)


# --- Kayıt -------------------------------------------------------------------------------------------------

_PIVOT = {"pivot": _int(5, 1, 50)}
_DIVERGENCE = {"pivot": _int(5, 1, 50), "lookback": _int(60, 2)}
_SIDES = ["boga", "ayi", "gizli_boga", "gizli_ayi"]

_add("rsi_uyumsuzluk", "RSI uyumsuzluğu", lambda p, window=14, pivot=5, lookback=60: divergence(
    p["high"], p["low"], rsi(p["close"], window), pivot, lookback), _SIDES, {"window": _int(14, 2, 200), **_DIVERGENCE})
_add("macd_uyumsuzluk", "MACD uyumsuzluğu", lambda p, pivot=5, lookback=60: divergence(
    p["high"], p["low"], _macd_line(p["close"]), pivot, lookback), _SIDES, _DIVERGENCE)
_add("hacim_seviyeleri", "Hacim profili seviyeleri (POC)",
     lambda p, window=100: volume_levels(p["high"], p["low"], p["volume"], window), ["poc", "ust", "alt"],
     {"window": _int(100, 5)}, "fiyat")
_add("vwap_bant", "VWAP bantları", vwap_bands, ["vwap", "upper", "lower"], {"period": _int(1, 0, 3), "k": _float(1.0)},
     "fiyat")
_add("fibonacci", "Fibonacci seviyeleri (son salınım)", lambda p, pivot=10: fibonacci(p["high"], p["low"], pivot),
     list(FIBONACCI), {"pivot": _int(10, 1, 100)}, "fiyat")
_add("camarilla", "Camarilla pivotları", lambda p, period=1: camarilla(p["high"], p["low"], p["close"], period),
     ["r4", "r3", "s3", "s4"], {"period": _int(1, 0, 3)}, "fiyat")
_add("cpr", "Merkezî pivot aralığı (CPR)", lambda p, period=1: central_range(p["high"], p["low"], p["close"], period),
     ["ust", "pivot", "alt"], {"period": _int(1, 0, 3)}, "fiyat")
_add("likidite_avi", "Likidite avı (stop avı)", lambda p, pivot=5: liquidity_sweep(p["high"], p["low"], p["close"], pivot),
     ["boga", "ayi"], _PIVOT)
_add("emir_blogu", "Emir bloğu (order block)", lambda p, pivot=5: order_blocks(p["high"], p["low"], p["close"], pivot),
     ["boga_ust", "boga_alt", "ayi_ust", "ayi_alt"], _PIVOT, "fiyat")
_add("bosluk", "Açılış boşluğu (%)", opening_gap, ["bosluk"], levels=(0,))
_add("dar_mum", "Dar ve iç mum (NR7)", lambda p: narrow_bars(p["high"], p["low"]), ["nr7", "ic_mum", "dis_mum"])

_add("halftrend", "HalfTrend", lambda p, window=2: halftrend(p["high"], p["low"], p["close"], window), ["halftrend"],
     {"window": _int(2, 1, 100)}, "fiyat")
_add("kdj", "KDJ", lambda p, window=9, smooth=3: kdj(p["high"], p["low"], p["close"], window, smooth), ["k", "d", "j"],
     {"window": _int(9), "smooth": _int(3, 1, 50)}, levels=(20, 80))
_add("vidya", "VIDYA (değişken hızlı ortalama)", lambda p, window=14, speed=9: vidya(p["close"], window, speed), ["vidya"],
     {"window": _int(14), "speed": _int(9, 1, 200)}, "fiyat")
_add("mama", "MAMA / FAMA (Ehlers)", lambda p, fast=0.5, slow=0.05: mama((p["high"] + p["low"]) / 2, fast, slow),
     ["mama", "fama"], {"fast": {**_float(0.5, 0.01, 1.0), "step": 0.01}, "slow": {**_float(0.05, 0.01, 1.0), "step": 0.01}},
     "fiyat")
_add("elder_impulse", "Elder Impulse", lambda p, window=13: impulse(p["close"], window), ["elder_impulse"],
     {"window": _int(13)}, levels=(0,))
_add("ortalama_uzaklik", "Ortalamaya uzaklık (%)", lambda p, window=50: average_distance(p["close"], window),
     ["ortalama_uzaklik"], {"window": _int(50)}, levels=(0,))
_add("seri", "Üst üste yükselen / düşen mum", lambda p: _streak(p["close"]), ["seri"], levels=(0,))
_add("islem_tutari", "Ortalama işlem tutarı (milyon)", lambda p, window=20: turnover(p["close"], p["volume"], window),
     ["islem_tutari"], {"window": _int(20)})
_add("takvim", "Takvim (gün, ay, ay başı ve sonu)", lambda p: calendar(p.index), ["gun", "ay", "ay_gunu", "kalan"])

_add("vix_vade", "VIX vade yapısı (VIX / 3 aylık VIX)", vix_term, ["vix_vade"], levels=(1,))
_add("move_endeksi", "MOVE (tahvil oynaklığı)", lambda p: _series(p, "^MOVE", "MOVE", late=True), ["move_endeksi"],
     levels=(100,))
_add("kredi_istahi", "Kredi iştahı (HYG / IEF, ortalamasına göre %)", credit_appetite, ["kredi_istahi"],
     {"window": _int(50, 2)}, levels=(0,))
_add("bakir_altin", "Bakır / altın (ortalamasına göre %)", copper_gold, ["bakir_altin"], {"window": _int(50, 2)}, levels=(0,))
_add("dolar_endeksi", "Dolar endeksi (DXY)", lambda p: _series(p, "DX-Y.NYB", "Dolar endeksi", late=True), ["dolar_endeksi"])
