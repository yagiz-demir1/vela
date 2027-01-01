"""Altıncı gösterge paketi (25.12, Yağız; G-1580…G-1582): eldekilerde olmayan bilgiyi veren 25 gösterge.

Fiyat yapısı: IBS, önceki dönem seviyeleri, adil değer boşluğu (FVG), piyasa yapısı kırılımı, TD sayımı, ayı mumları, Heikin Ashi.
Trend ve momentum: Clenow, R², 12-1 momentum, trend şablonu, Super Smoother, Chande Kroll, QQE, Laguerre RSI, DPO, BOP.
Oynaklık, hacim, mevsim: VIX Fix, oynaklık yüzdeliği, kayan Sharpe, mevsimsellik, PVO, NVI, PVI, yükseliş/düşüş hacmi.

Hepsi sadece geçmiş mumlara bakar: tepe ve dip onaylandığı mumdan, dönem seviyesi dönem bitince, boşluk üçüncü mumda
bilinir. Kayıt dosyanın sonunda.
"""

import math
from collections.abc import Callable

import numpy as np
import pandas as pd

from vela.indicators.atr import atr
from vela.indicators.extra import _bar_periods, bars_per_day_each, bars_per_year_each, hist_vol, previous_period, wma
from vela.indicators.klasikler import _add, _check, _check_order, _float, _int, fractal_points
from vela.indicators.moving_averages import ema, sma
from vela.indicators.rsi import rsi

MIN_SEASONS = 5  # mevsimsellik: aynı aydan en az bu kadar geçmiş yıl olmadan değer verilmez


# --- Fiyat yapısı (G-1580) ---------------------------------------------------------------------------------

def ibs(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """Mum içi güç (IBS, 0–1): kapanışın gün aralığındaki yeri; 0 dipte, 1 tepede. Aralık yoksa 0,5."""
    spread = high - low
    return ((close - low) / spread.where(spread > 0)).mask(spread == 0, 0.5)


def previous_levels(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 1) -> pd.DataFrame:
    """Biten son günün/haftanın/ayın/yılın en yükseği, en düşüğü ve kapanışı (dönem kuralları pivotla aynı)."""
    top, bottom, last = previous_period(high, low, close, period)
    return pd.DataFrame({"yuksek": top, "dusuk": bottom, "kapanis": last}, index=close.index)


def _open_gaps(high: list[float], low: list[float]) -> tuple[list[float], list[float]]:
    """Her mumda, henüz dolmamış en yeni yukarı boşluğun (altı, üstü); açık boşluk yoksa boş."""
    bottoms, tops = [math.nan] * len(high), [math.nan] * len(high)
    gaps: list[tuple[float, float]] = []
    for i, floor in enumerate(low):
        if any(floor <= bottom for bottom, _ in gaps):
            gaps = [gap for gap in gaps if floor > gap[0]]
        if i >= 2 and floor > high[i - 2]:
            gaps.append((high[i - 2], floor))
        if gaps:
            bottoms[i], tops[i] = gaps[-1]
    return bottoms, tops


def fair_value_gap(high: pd.Series, low: pd.Series) -> pd.DataFrame:
    """Adil değer boşluğu (FVG): üç mumda 1. mumun tepesi ile 3. mumun dibi arasında kalan, işlem görmemiş aralık (boğa);
    tersi ayı. Fiyat boşluğun tamamını geçince dolmuş sayılır ve ondan önceki açık boşluk görünür."""
    highs, lows = high.tolist(), low.tolist()
    bull_low, bull_high = _open_gaps(highs, lows)
    bear_high, bear_low = _open_gaps([-value for value in lows], [-value for value in highs])  # aynı hesap, ters fiyatla
    return pd.DataFrame({"boga_ust": bull_high, "boga_alt": bull_low, "ayi_ust": [-value for value in bear_high],
                         "ayi_alt": [-value for value in bear_low]}, index=high.index, dtype=float)


def market_structure(high: pd.Series, low: pd.Series, close: pd.Series, pivot: int = 5) -> pd.DataFrame:
    """Piyasa yapısı: kapanış onaylanmış son tepeyi aşınca `yapi` 1, son dibin altına inince −1 olur.

    `kirilim` sadece kırılım mumunda dolar: ±1 yapı yönünde devam (BOS), ±2 yön değişimi (CHoCH). Bir seviye bir kez kırılır.
    """
    points = fractal_points(high, low, pivot)
    state, top, bottom = 0, math.nan, math.nan  # henüz kırılmamış son tepe ve dip
    trend, event = [0.0] * len(close), [0.0] * len(close)
    for i, (price, new_top, new_bottom) in enumerate(zip(close.tolist(), points["ust"].tolist(), points["alt"].tolist())):
        top = new_top if new_top == new_top else top
        bottom = new_bottom if new_bottom == new_bottom else bottom
        side = 0
        if price > top:
            side, top = 1, math.nan
        elif price < bottom:
            side, bottom = -1, math.nan
        if side:
            event[i] = side * (2 if state == -side else 1)
            state = side
        trend[i] = state
    return pd.DataFrame({"yapi": trend, "kirilim": event}, index=close.index, dtype=float)


def td_setup(close: pd.Series) -> pd.DataFrame:
    """TD kurulum sayımı (DeMark): kapanış 4 mum öncekinden yüksek (düşük) olduğu sürece 1'den 9'a sayılır.

    9'dan sonra, sayım bozulana kadar 0'dır. 13'e giden ikinci sayım (countdown) yoktur.
    """
    before = close.shift(4)

    def count(condition: pd.Series) -> pd.Series:
        run = condition.astype(int).groupby((~condition).cumsum()).cumsum()
        return run.where(run <= 9, 0).astype(float)

    return pd.DataFrame({"yukselis": count(close > before), "dusus": count(close < before)}, index=close.index)


def bear_candles(o: pd.Series, h: pd.Series, l: pd.Series, c: pd.Series) -> pd.DataFrame:  # noqa: E741
    """5 ayı formasyonu, her biri 1/0 (son mumda tamamlanır); `toplam` o mumdaki formasyon sayısı."""
    o1, c1, o2, c2 = o.shift(1), c.shift(1), o.shift(2), c.shift(2)
    body, body1, body2 = (c - o).abs(), (c1 - o1).abs(), (c2 - o2).abs()
    top, bottom, spread = np.maximum(o, c), np.minimum(o, c), h - l
    red = c < o
    engulfing = (c1 > o1) & red & (o >= c1) & (c <= o1) & (body > body1) & (100 * body / o >= 1)
    harami = (c1 > o1) & red & (o <= c1) & (c >= o1) & (body < body1) & (100 * body1 / o1 >= 0.5)
    star = ((body > 0) & (h - top >= 2 * body) & (bottom - l <= 0.1 * spread) & (h >= h.rolling(10).max()))
    evening = ((c2 > o2) & (100 * body2 / o2 >= 1) & (body1 <= 0.3 * body2) & (np.minimum(o1, c1) >= c2) & red
               & (c <= (o2 + c2) / 2))
    black = red & (c - l <= 0.25 * spread)  # kapanış dibe yakın
    follows = black & (c < c1) & (o <= o1) & (o >= c1)  # önceki gövdenin içinde açılıp daha aşağıda kapanır
    crows = follows & follows.shift(1, fill_value=False) & black.shift(2, fill_value=False)
    table = pd.DataFrame({"yutan_ayi": engulfing, "kayan_yildiz": star, "aksam_yildizi": evening, "harami_ayi": harami,
                          "uc_karga": crows}, index=c.index).astype(float)
    table.insert(0, "toplam", table.sum(axis=1))
    return table


def heikin_ashi(prices: pd.DataFrame) -> pd.DataFrame:
    """Heikin Ashi açılışı ve kapanışı: kapanış açılışın üstündeyse yükseliş mumu. Bunlar gerçek işlem fiyatı değildir."""
    closes = prices[["open", "high", "low", "close"]].mean(axis=1, skipna=False)
    opens, previous = [], math.nan
    for first, last, now in zip(prices["open"].tolist(), prices["close"].tolist(), closes.tolist()):
        opened = (first + last) / 2 if previous != previous else previous
        opens.append(opened)
        if now == now and opened == opened:
            previous = (opened + now) / 2
    return pd.DataFrame({"kapanis": closes, "acilis": pd.Series(opens, index=closes.index, dtype=float)})


# --- Trend ve momentum (G-1581) ----------------------------------------------------------------------------

def _slope_and_fit(series: pd.Series, window: int) -> tuple[pd.Series, pd.Series]:
    """Son window değerden geçen doğrunun mum başına eğimi ve R²'si (0–1); değerler hiç değişmiyorsa R² boştur."""
    if window < 3:
        raise ValueError("Uzunluk 3'ten küçük olamaz.")
    # Ağırlıklı ortalama ile basit ortalamanın farkı eğimdir: eğim = 6 (WMA − SMA) / (n − 1)
    slope = 6 * (wma(series, window) - sma(series, window)) / (window - 1)
    variance = series.rolling(window).var(ddof=0)
    explained = slope ** 2 * (window ** 2 - 1) / 12
    real = variance > 1e-18 * series.abs().rolling(window).max() ** 2  # düz fiyatta kalan yuvarlama artığı sayılmaz
    return slope, (explained / variance.where(real)).clip(0, 1)


def clenow(close: pd.Series, window: int = 90) -> pd.Series:
    """Clenow momentumu: log fiyat doğrusunun yıllık eğimi (%) × R². Hızlı ama düzensiz yükselişi cezalandırır."""
    slope, fit = _slope_and_fit(np.log(close.where(close > 0)), window)
    return 100 * np.expm1((slope * bars_per_year_each(close.index)).clip(upper=20)) * fit  # sınır: sonsuza taşmasın


# İşlem günü → (haftalık, aylık) mum sayısı: adı takvim süresi olan göstergelerin uzunlukları (G-2270)
CALENDAR = {252: (52, 12), 200: (40, 10), 150: (30, 7), 50: (10, 2), 21: (4, 1)}


def _by_calendar(index: pd.Index, measure: Callable[[Callable[[int], int]], pd.Series]) -> pd.Series:
    """`measure`, işlem gününü mum sayısına çeviren işlevle: günlük mumda kendisi, haftalık ve aylıkta `CALENDAR`, gün içinde
    günlük mum sayısıyla çarpımı. Mum türü ve günlük mum sayısı her mumda sadece geçmişten bulunur."""
    if not isinstance(index, pd.DatetimeIndex) or len(index) < 2:
        return measure(lambda days: days)
    local = index.tz_localize(None) if index.tz is not None else index
    kinds = _bar_periods(local)
    kinds[0] = kinds[1]
    daily = 1.0 if (kinds >= 0).all() else np.maximum(np.round(bars_per_day_each(local)), 1)
    kinds = np.select([kinds == 1, kinds == 2, kinds == 0], [-1, -2, 1], daily).astype(int)
    out = pd.Series(np.nan, index=index)
    for kind in np.unique(kinds):
        try:
            found = measure(lambda days: CALENDAR[days][-kind - 1] if kind < 0 else days * int(kind))
        except ValueError:  # yazılan uzunluk bu mum boyuna uymuyor: yalnız baştaki, türü yanlış bulunan mumlarsa boş kalır
            if kind == kinds[-1]:
                raise
            continue
        out = out.where(kinds != kind, found)
    return out


def skip_momentum(close: pd.Series, long: int = 0, short: int = 0) -> pd.Series:
    """12-1 momentum (%): `long` mum önceden `short` mum önceye kadarki getiri; son ay (kısa vadeli geri dönüş) atlanır.
    0: mum boyu ne olursa olsun 12 ay ve 1 ay (günlükte 252 ve 21, haftalıkta 52 ve 4 mum)."""
    if not (long and short):
        return _by_calendar(close.index, lambda bars: skip_momentum(close, long or bars(252), short or bars(21)))
    _check_order(short, long)
    start = close.shift(long)
    return 100 * (close.shift(short) / start.where(start > 0) - 1)


def trend_template(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """`_trend_conditions`, mum boyu ne olursa olsun aynı takvim süreleriyle (haftalıkta 10, 30, 40 ve 52 hafta; G-2270)."""
    return _by_calendar(close.index, lambda bars: _trend_conditions(high, low, close, bars))


def _trend_conditions(high: pd.Series, low: pd.Series, close: pd.Series, bars: Callable[[int], int]) -> pd.Series:
    """Minervini trend şablonu (0–7): sağlanan fiyat koşulu sayısı. Sekizinci koşul (göreli güç sırası) dahil değildir.

    Kapanış > SMA150 ve SMA200 · SMA150 > SMA200 · SMA200 21 gündür yükseliyor · SMA50 > SMA150 ve SMA200 ·
    kapanış > SMA50 · 252 günlük dibin en az %30 üstünde · 252 günlük zirveye en çok %25 uzak.
    """
    fast, middle, slow = (sma(close, bars(days)) for days in (50, 150, 200))
    top, bottom = high.rolling(bars(252)).max(), low.rolling(bars(252)).min()
    conditions = [(close > middle) & (close > slow), middle > slow, slow > slow.shift(bars(21)),
                  (fast > middle) & (fast > slow), close > fast, close >= 1.3 * bottom, close >= 0.75 * top]
    known = top.notna() & bottom.notna() & slow.shift(bars(21)).notna() & close.notna()
    return sum(condition.astype(float) for condition in conditions).where(known)


def super_smoother(close: pd.Series, window: int = 10) -> pd.Series:
    """Ehlers Super Smoother: `window` mumdan kısa dalgaları süzen iki kutuplu süzgeç; aynı düzgünlükte daha az gecikir."""
    _check(window)
    filled = close.dropna()
    decay = math.exp(-math.sqrt(2) * math.pi / window)
    first, second = 2 * decay * math.cos(math.sqrt(2) * math.pi / window), -decay * decay
    values = filled.tolist()
    out = values[:2]
    for i in range(2, len(values)):
        out.append((1 - first - second) * (values[i] + values[i - 1]) / 2 + first * out[-1] + second * out[-2])
    return pd.Series(out, index=filled.index, dtype=float).reindex(close.index)


def chande_kroll(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 10, mult: float = 1.0,
                 smooth: int = 9) -> pd.DataFrame:
    """Chande Kroll stopu: `long` (uzun pozisyonun stopu) = son `smooth` mumun en büyük (en yüksek − mult·ATR) değeri;
    `short` = en küçük (en düşük + mult·ATR). TradingView aynı iki çizgiyi ters adlandırır."""
    _check(window, smooth)
    width = mult * atr(high, low, close, window)
    return pd.DataFrame({"long": (high.rolling(window).max() - width).rolling(smooth).max(),
                         "short": (low.rolling(window).min() + width).rolling(smooth).min()}, index=close.index)


def qqe(close: pd.Series, window: int = 14, smooth: int = 5, mult: float = 4.238) -> pd.DataFrame:
    """QQE: düzeltilmiş RSI ve onu, kendi ortalama hareketinin mult katı geriden izleyen stop. Kesişim yön değişimidir."""
    _check(window, smooth)
    line = ema(rsi(close, window), smooth)
    move = line.diff().abs()
    width = mult * ema(ema(move, 2 * window - 1), 2 * window - 1)
    out = [math.nan] * len(line)
    lower = upper = before = math.nan
    trend = 1
    for i, (now, gap) in enumerate(zip(line.tolist(), width.tolist())):
        if now != now or gap != gap:
            continue
        if now > upper:
            trend = 1
        elif now < lower:
            trend = -1
        lower = max(lower, now - gap) if before > lower and now > lower else now - gap
        upper = min(upper, now + gap) if before < upper and now < upper else now + gap
        out[i], before = lower if trend == 1 else upper, now
    return pd.DataFrame({"qqe": line, "stop": pd.Series(out, index=close.index, dtype=float)})


def laguerre_rsi(close: pd.Series, gamma: float = 0.5) -> pd.Series:
    """Laguerre RSI (Ehlers, 0–100): az mumla tepki veren RSI. gamma büyüdükçe yavaşlar. Fiyat hiç değişmediyse boştur."""
    if not 0 <= gamma < 1:
        raise ValueError("Gamma 0 ile 1 arasında olmalı.")
    filled = close.dropna()
    values = filled.tolist()
    out = [math.nan] * len(values)
    l0 = l1 = l2 = l3 = values[0] if values else math.nan
    for i, price in enumerate(values):
        b0, b1, b2 = l0, l1, l2
        l0 = (1 - gamma) * price + gamma * b0
        l1 = b0 + gamma * (l1 - l0)
        l2 = b1 + gamma * (l2 - l1)
        l3 = b2 + gamma * (l3 - l2)
        steps = (l0 - l1, l1 - l2, l2 - l3)
        total = sum(abs(step) for step in steps)
        if total > 1e-12 * abs(price):
            out[i] = 100 * sum(step for step in steps if step > 0) / total
    return pd.Series(out, index=filled.index, dtype=float).reindex(close.index)


def detrended(close: pd.Series, window: int = 20) -> pd.Series:
    """DPO: (window / 2 + 1) mum önceki kapanış − ortalama. Yaygın çizimde geriye kaydırılır; burada kaydırılmaz."""
    _check(window)
    return close.shift(window // 2 + 1) - sma(close, window)


def balance_of_power(prices: pd.DataFrame, window: int = 14) -> pd.Series:
    """Güç dengesi (BOP, −1…1): (kapanış − açılış) / (en yüksek − en düşük), window mum ortalaması."""
    _check(window)
    spread = prices["high"] - prices["low"]
    raw = ((prices["close"] - prices["open"]) / spread.where(spread > 0)).mask(spread == 0, 0.0)
    return raw.rolling(window).mean()


# --- Oynaklık, hacim, mevsim (G-1582) ----------------------------------------------------------------------

def vix_fix(low: pd.Series, close: pd.Series, window: int = 22, smooth: int = 20, mult: float = 2.0) -> pd.DataFrame:
    """Williams VIX Fix: dibin, son window kapanışın en yükseğine uzaklığı (%). `bant`ı aşması panik satışı (olası dip) sayılır."""
    _check(window, smooth)
    peak = close.rolling(window).max()
    line = 100 * (peak - low) / peak.where(peak > 0)
    band = line.rolling(smooth).mean() + mult * line.rolling(smooth).std(ddof=0)
    return pd.DataFrame({"wvf": line, "bant": band}, index=close.index)


def volatility_percentile(close: pd.Series, window: int = 20, rank: int = 252) -> pd.Series:
    """Oynaklık yüzdeliği (0–100): tarihsel oynaklık, son rank mumdaki değerlerin yüzde kaçından yüksek?"""
    if rank < 2:
        raise ValueError("Uzunluk 2'den küçük olamaz.")
    return 100 * (hist_vol(close, window).rolling(rank).rank() - 1) / (rank - 1)


def rolling_sharpe(close: pd.Series, window: int = 126) -> pd.Series:
    """Kayan Sharpe (yıllık): son window mumun ortalama getirisi / standart sapması. Faiz düşülmez."""
    if window < 2:
        raise ValueError("Uzunluk 2'den küçük olamaz.")
    returns = close.pct_change(fill_method=None)
    risk = returns.rolling(window).std()
    return returns.rolling(window).mean() / risk.where(risk > 1e-9) * np.sqrt(bars_per_year_each(close.index))


def seasonality(close: pd.Series, window: int = 20) -> pd.Series:
    """Mevsimsellik (%): içinde bulunulan takvim ayının önceki yıllardaki ortalama getirisi (en çok son `window` yıl).

    Bu yılın ayı hesaba girmez. Aynı aydan 5 geçmiş yıl yoksa boştur; az yılla ortalama rastlantıdan ayırt edilemez.
    """
    if window < MIN_SEASONS:
        raise ValueError(f"Yıl sayısı {MIN_SEASONS}'ten küçük olamaz.")
    if not isinstance(close.index, pd.DatetimeIndex):
        raise ValueError("Mevsimsellik tarih sıralı mum ister.")
    months = close.index.year * 12 + close.index.month - 1
    ends = close.dropna().groupby(months[close.notna()]).last()
    ends = ends.reindex(range(months.min(), months.max() + 1)) if len(ends) else ends  # mumu olmayan ay boş kalır
    returns = 100 * (ends / ends.shift(1) - 1)
    by_month = returns.groupby(np.asarray(returns.index, dtype=int) % 12)
    average = by_month.transform(lambda values: values.shift(1).rolling(window, min_periods=MIN_SEASONS).mean())
    return pd.Series(average.reindex(months).to_numpy(dtype=float), index=close.index)


def volume_oscillator(volume: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """Yüzde hacim osilatörü (PVO): hacmin hızlı ve yavaş EMA'sının farkı, yavaşın yüzdesi olarak."""
    _check_order(fast, slow)
    _check(signal)
    base = ema(volume, slow)
    line = 100 * (ema(volume, fast) - base) / base.where(base > 0)
    average = ema(line, signal)
    return pd.DataFrame({"pvo": line, "signal": average, "hist": line - average}, index=volume.index)


def volume_index(close: pd.Series, volume: pd.Series, rising: bool) -> pd.Series:
    """Hacim endeksi (1000'den başlar): yalnız hacmin arttığı (PVI) ya da azaldığı (NVI) günlerin getirileri birikir.

    Hacim, hacmi olan son mumla karşılaştırılır; hacmi hiç olmayan sembolde boştur.
    """
    known = volume.where(volume > 0)
    before = known.ffill().shift(1)
    chosen = known > before if rising else known < before
    growth = (1 + close.pct_change(fill_method=None)).where(chosen).fillna(1.0)
    return (1000 * growth.cumprod()).where(known.notna().cummax())


def _volume_index_table(prices: pd.DataFrame, name: str, signal: int) -> pd.DataFrame:
    line = volume_index(prices["close"], prices["volume"], rising=name == "pvi")
    return pd.DataFrame({name: line, "signal": ema(line, signal)})


def volume_ratio(close: pd.Series, volume: pd.Series, window: int = 50) -> pd.Series:
    """Yükseliş/düşüş hacmi: son window mumda yükselen günlerin hacmi / düşen günlerin hacmi. 1'in üstü alıcı ağırlıklı."""
    _check(window)
    change = close.diff()
    up, down = (volume.where(side, 0.0).where(change.notna()).rolling(window).sum() for side in (change > 0, change < 0))
    return up / down.where(down > 0)


# --- Kayıt -------------------------------------------------------------------------------------------------

_add("ibs", "Mum içi güç (IBS)", lambda p: ibs(p["high"], p["low"], p["close"]), ["ibs"], levels=(0.2, 0.8))
_add("onceki_donem", "Önceki dönemin seviyeleri",
     lambda p, period=1: previous_levels(p["high"], p["low"], p["close"], period), ["yuksek", "dusuk", "kapanis"],
     {"period": _int(1, 0, 3)}, "fiyat")
_add("deger_boslugu", "Adil değer boşluğu (FVG)", lambda p: fair_value_gap(p["high"], p["low"]),
     ["boga_ust", "boga_alt", "ayi_ust", "ayi_alt"], display="fiyat")
_add("piyasa_yapisi", "Piyasa yapısı (BOS / CHoCH)",
     lambda p, pivot=5: market_structure(p["high"], p["low"], p["close"], pivot), ["yapi", "kirilim"],
     {"pivot": _int(5, 1, 50)}, levels=(0,))
_add("td_sayim", "TD sayımı (DeMark 9)", lambda p: td_setup(p["close"]), ["yukselis", "dusus"], levels=(9,))
_add("ayi_mum", "Ayı mum formasyonları", lambda p: bear_candles(p["open"], p["high"], p["low"], p["close"]),
     ["toplam", "yutan_ayi", "kayan_yildiz", "aksam_yildizi", "harami_ayi", "uc_karga"])
_add("heikin_ashi", "Heikin Ashi", heikin_ashi, ["kapanis", "acilis"], display="fiyat")

_add("clenow", "Clenow momentumu (yıllık eğim × R²)", lambda p, window=90: clenow(p["close"], window), ["clenow"],
     {"window": _int(90, 3)}, levels=(0,))
_add("r_kare", "Trend düzgünlüğü (R²)", lambda p, window=50: _slope_and_fit(p["close"], window)[1], ["r_kare"],
     {"window": _int(50, 3)})
_add("momentum_12_1", "12-1 momentum (%)", lambda p, long=0, short=0: skip_momentum(p["close"], long, short),
     ["momentum_12_1"], {"long": _int(0, 0, 1000), "short": _int(0, 0)}, levels=(0,))
_add("trend_sablonu", "Trend şablonu (Minervini, 0–7)", lambda p: trend_template(p["high"], p["low"], p["close"]),
     ["trend_sablonu"], levels=(7,))
_add("super_smoother", "Super Smoother (Ehlers)", lambda p, window=10: super_smoother(p["close"], window),
     ["super_smoother"], {"window": _int(10, 2)}, "fiyat")
_add("chande_kroll", "Chande Kroll stopu",
     lambda p, window=10, mult=1.0, smooth=9: chande_kroll(p["high"], p["low"], p["close"], window, mult, smooth),
     ["long", "short"], {"window": _int(10, 1, 200), "mult": _float(1.0), "smooth": _int(9, 1, 200)}, "fiyat")
_add("qqe", "QQE", lambda p, window=14, smooth=5, mult=4.238: qqe(p["close"], window, smooth, mult), ["qqe", "stop"],
     {"window": _int(14, 2, 200), "smooth": _int(5, 1, 50), "mult": {**_float(4.238), "step": 0.001}}, levels=(50,))
_add("laguerre_rsi", "Laguerre RSI", lambda p, gamma=0.5: laguerre_rsi(p["close"], gamma), ["laguerre_rsi"],
     {"gamma": {**_float(0.5, 0.0, 0.95), "step": 0.05}}, levels=(20, 80))
_add("dpo", "Trendden arındırılmış fiyat (DPO)", lambda p, window=20: detrended(p["close"], window), ["dpo"],
     {"window": _int(20)}, levels=(0,))
_add("bop", "Güç dengesi (BOP)", lambda p, window=14: balance_of_power(p, window), ["bop"], {"window": _int(14, 1, 200)},
     levels=(0,))

_add("wvf", "Williams VIX Fix",
     lambda p, window=22, smooth=20, mult=2.0: vix_fix(p["low"], p["close"], window, smooth, mult), ["wvf", "bant"],
     {"window": _int(22), "smooth": _int(20), "mult": _float(2.0)})
_add("oynaklik_yuzdelik", "Oynaklık yüzdeliği",
     lambda p, window=20, rank=252: volatility_percentile(p["close"], window, rank), ["oynaklik_yuzdelik"],
     {"window": _int(20, 2), "rank": _int(252, 2, 2000)}, levels=(20, 80))
_add("sharpe_kayan", "Kayan Sharpe oranı", lambda p, window=126: rolling_sharpe(p["close"], window), ["sharpe_kayan"],
     {"window": _int(126, 2, 2000)}, levels=(0,))
_add("mevsimsellik", "Mevsimsellik (bu ayın geçmiş ortalaması %)", lambda p, window=20: seasonality(p["close"], window),
     ["mevsimsellik"], {"window": _int(20, MIN_SEASONS, 100)}, levels=(0,))
_add("pvo", "Yüzde hacim osilatörü (PVO)",
     lambda p, fast=12, slow=26, signal=9: volume_oscillator(p["volume"], fast, slow, signal), ["pvo", "signal", "hist"],
     {"fast": _int(12, 1, 200), "slow": _int(26, 2), "signal": _int(9, 1, 200)}, levels=(0,))
_add("nvi", "Negatif hacim endeksi (NVI)", lambda p, signal=255: _volume_index_table(p, "nvi", signal), ["nvi", "signal"],
     {"signal": _int(255)})
_add("pvi", "Pozitif hacim endeksi (PVI)", lambda p, signal=255: _volume_index_table(p, "pvi", signal), ["pvi", "signal"],
     {"signal": _int(255)})
_add("hacim_orani", "Yükseliş / düşüş hacmi", lambda p, window=50: volume_ratio(p["close"], p["volume"], window),
     ["hacim_orani"], {"window": _int(50)}, levels=(1,))
