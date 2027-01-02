"""Sekizinci gösterge paketi (02.01.2027; G-2349): dönüşü net gösteren 12 gösterge.

Fiyat üstünde: AlphaTrend, PMax, ikiz OTT (TOTT), Trend Magic, SSL kanalı, Range Filter, Gauss kanalı, Coral Trend.
Alt panelde: stokastik OTT (SOTT), ters Fisher RSI, RMI, Waddah Attar.

Hepsi sadece geçmiş mumlara bakar. Kayıt dosyanın sonunda.
"""

import math

import numpy as np
import pandas as pd

from vela.indicators.extra import mfi, wma
from vela.indicators.klasikler import _add, _check, _check_order, _float, _int, smma
from vela.indicators.moving_averages import ema, sma
from vela.indicators.oscillators import cci
from vela.indicators.rsi import rsi
from vela.indicators.topluluk import _trailing_stop, var_ma


def _true_range(p: pd.DataFrame) -> pd.Series:
    before = p["close"].shift(1)
    return pd.concat([p["high"] - p["low"], (p["high"] - before).abs(), (p["low"] - before).abs()], axis=1).max(axis=1)


def _ratchet(rising: pd.Series, floor: pd.Series, ceiling: pd.Series) -> pd.Series:
    """Yön yukarıyken yalnız yükselen (`floor`), aşağıyken yalnız alçalan (`ceiling`) stop çizgisi."""
    out, line = [], math.nan
    for up, low, high in zip(rising.tolist(), floor.tolist(), ceiling.tolist()):
        if low == low and high == high:
            level = low if up else high
            line = level if line != line else max(line, level) if up else min(line, level)
        out.append(line)
    return pd.Series(out, index=floor.index, dtype=float)


def _seeded_var(source: pd.Series, window: int) -> pd.Series:
    """VAR ortalaması, ilk fiyattan başlatılmış: uzun pencerede sıfırdan tırmanan ilk yıllar olmaz."""
    first = source.dropna()
    return var_ma(source - first.iloc[0], window) + first.iloc[0] if len(first) else source.astype(float)


def alpha_trend(p: pd.DataFrame, window: int = 14, k: float = 1.0) -> pd.DataFrame:
    """AlphaTrend (Kıvanç Özbilgiç): MFI 50'nin üstündeyken yükselen, altındayken alçalan stop ve 2 mum önceki hali.
    Hacmi olmayan mumda MFI yerine RSI kullanılır."""
    _check(window)
    flow = mfi(p["high"], p["low"], p["close"], p["volume"], window).fillna(rsi(p["close"], window))
    reach = k * sma(_true_range(p), window)
    line = _ratchet(flow >= 50, (p["low"] - reach).where(flow.notna()), p["high"] + reach)
    return pd.DataFrame({"alphatrend": line, "onceki": line.shift(2)})


def pmax(p: pd.DataFrame, window: int = 10, atr_window: int = 10, k: float = 3.0) -> pd.DataFrame:
    """PMax (Kıvanç Özbilgiç): orta fiyatın üssel ortalamasına uygulanan Supertrend."""
    _check(window, atr_window)
    average = ema((p["high"] + p["low"]) / 2, window)
    table = pd.DataFrame({"m": average, "reach": k * smma(_true_range(p), atr_window)}).dropna()
    out, rising, floor, ceiling = [], True, math.nan, math.nan
    for m, reach in zip(table["m"].tolist(), table["reach"].tolist()):
        new_floor = max(m - reach, floor) if m > floor else m - reach  # NaN ile karşılaştırma yanlıştır: ilk mum
        new_ceiling = min(m + reach, ceiling) if m < ceiling else m + reach
        if rising and m < floor:
            rising = False
        elif not rising and m > ceiling:
            rising = True
        floor, ceiling = new_floor, new_ceiling
        out.append(floor if rising else ceiling)
    return pd.DataFrame({"pmax": pd.Series(out, index=table.index, dtype=float).reindex(p.index), "ortalama": average})


def twin_ott(close: pd.Series, window: int = 40, percent: float = 1.0, band: float = 0.1) -> pd.DataFrame:
    """İkiz OTT (Anıl Özekşi): OTT çizgisinin yüzde `band` üstü ve altı. Ortalama ikisinin arasındayken yön değişmez."""
    _check(window)
    average = _seeded_var(close, window)
    stop, above = _trailing_stop(average, percent)
    line = pd.Series(np.where(above, stop * (200 + percent) / 200, stop * (200 - percent) / 200), index=close.index).shift(2)
    return pd.DataFrame({"ust": line * (1 + band / 100), "alt": line * (1 - band / 100), "ortalama": average})


def stochastic_ott(p: pd.DataFrame, window: int = 500, smooth: int = 200, percent: float = 0.5) -> pd.DataFrame:
    """Stokastik OTT (Anıl Özekşi): uzun stokastiğin VAR ortalaması ve ona uygulanan OTT (hesap 1000 eklenerek yapılır)."""
    _check(window, smooth)
    lowest, highest = p["low"].rolling(window).min(), p["high"].rolling(window).max()
    spread = highest - lowest
    place = (100 * (p["close"] - lowest) / spread.where(spread > 0)).mask(spread == 0, 50.0)
    k = _seeded_var(place.dropna(), smooth).reindex(p.index)
    # VAR ilk değerden başlar: yoksa çizgi ilk mumlarda -1000'den tırmanır.
    stop, above = _trailing_stop(_seeded_var(k, 2) + 1000, percent)
    line = np.where(above, stop * (200 + percent) / 200, stop * (200 - percent) / 200)
    return pd.DataFrame({"k": k, "ott": pd.Series(line, index=p.index).shift(2) - 1000})


def trend_magic(p: pd.DataFrame, window: int = 20, atr_window: int = 5, k: float = 1.0) -> pd.Series:
    """Trend Magic: CCI sıfırın üstündeyken yükselen, altındayken alçalan stop."""
    _check(window, atr_window)
    power = cci(p["high"], p["low"], p["close"], window)
    reach = k * sma(_true_range(p), atr_window)
    return _ratchet(power >= 0, (p["low"] - reach).where(power.notna()), p["high"] + reach)


def ssl(p: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    """SSL kanalı: en yükseklerin ve en düşüklerin ortalaması; kapanış dışına çıkınca iki çizgi yer değiştirir."""
    _check(window)
    top, bottom = sma(p["high"], window), sma(p["low"], window)
    side = pd.Series(np.where(p["close"] > top, 1.0, np.where(p["close"] < bottom, -1.0, np.nan)), index=p.index).ffill()
    side = side.fillna(1.0).where(top.notna())
    return pd.DataFrame({"yukari": top.where(side > 0, bottom), "asagi": bottom.where(side > 0, top)})


def range_filter(close: pd.Series, window: int = 100, k: float = 3.0) -> pd.DataFrame:
    """Range Filter: ortalama oynamanın `k` katından küçük hareketi yok sayan çizgi ve bandı."""
    _check(window)
    reach = k * ema(ema(close.diff().abs(), window), 2 * window - 1)
    out, line = [], math.nan
    for price, step in zip(close.tolist(), reach.tolist()):
        if step == step:
            line = price if line != line else max(line, price - step) if price > line else min(line, price + step)
        out.append(line)
    middle = pd.Series(out, index=close.index, dtype=float)
    return pd.DataFrame({"filtre": middle, "ust": middle + reach, "alt": middle - reach})


def _gauss(series: pd.Series, window: int) -> pd.Series:
    """Ehlers'in 4 kutuplu Gauss süzgeci: aynı katsayılı dört üssel ortalama."""
    beta = (1 - math.cos(2 * math.pi / window)) / (math.sqrt(2) ** 0.5 - 1)
    alpha = -beta + math.sqrt(beta * beta + 2 * beta)
    for _ in range(4):
        series = series.ewm(alpha=alpha, adjust=False).mean()
    return series


def gauss_channel(p: pd.DataFrame, window: int = 144, k: float = 1.414) -> pd.DataFrame:
    """Gauss kanalı: tipik fiyatın çok yumuşak ortalaması ± ortalama gerçek aralığın `k` katı."""
    if window < 8:
        raise ValueError("Uzunluk 8'den küçük olamaz.")
    middle = _gauss((p["high"] + p["low"] + p["close"]) / 3, window)
    reach = k * _gauss(_true_range(p), window)
    return pd.DataFrame({"orta": middle, "ust": middle + reach, "alt": middle - reach})


def coral(close: pd.Series, window: int = 21, vfactor: float = 0.4) -> pd.Series:
    """Coral Trend (LazyBear): T3 ağırlıklarıyla 6 kat üssel ortalama; katsayısı 4 / (n + 5)."""
    _check(window)
    layers, line = [], close
    for _ in range(6):
        line = line.ewm(alpha=4 / (window + 5), adjust=False).mean()
        layers.append(line)
    d = vfactor
    return (-d ** 3 * layers[5] + 3 * (d ** 2 + d ** 3) * layers[4] - 3 * (2 * d ** 2 + d + d ** 3) * layers[3]
            + (1 + 3 * d + 3 * d ** 2 + d ** 3) * layers[2])


def inverse_fisher_rsi(close: pd.Series, window: int = 5, smooth: int = 9) -> pd.Series:
    """Ters Fisher RSI (Ehlers): tanh(WMA(0,1 · (RSI − 50))); −1 ile +1 arasında, çoğu zaman uçlara yakın."""
    _check(window, smooth)
    return np.tanh(wma(0.1 * (rsi(close, window) - 50), smooth))


def rmi(close: pd.Series, window: int = 20, lag: int = 5) -> pd.Series:
    """RMI (Altman): RSI'ın bir önceki mum yerine `lag` mum öncesine göre hesabı (0–100)."""
    _check(window, lag)
    change = close.diff(lag)
    gain, loss = smma(change.clip(lower=0), window), smma((-change).clip(lower=0), window)
    total = gain + loss
    return (100 * gain / total.where(total > 0)).mask(total == 0, 50.0)


def waddah(p: pd.DataFrame, fast: int = 20, slow: int = 40, window: int = 20, mult: float = 150.0) -> pd.DataFrame:
    """Waddah Attar Explosion: MACD'nin son mumdaki değişimi (yukarı ve aşağı çubuk), Bollinger genişliği ve ölü bölge.
    Çubuk iki çizgiyi de aşınca hareket güçlü sayılır."""
    _check_order(fast, slow)
    push = mult * (ema(p["close"], fast) - ema(p["close"], slow)).diff()
    wide = 4 * p["close"].rolling(window).std(ddof=0)
    return pd.DataFrame({"hist_yukari": push.clip(lower=0), "hist_asagi": (-push).clip(lower=0), "patlama": wide,
                         "olu_bolge": 3.7 * smma(_true_range(p), 100)})


_add("alphatrend", "AlphaTrend", alpha_trend, ["alphatrend", "onceki"], {"window": _int(14, 2), "k": _float(1.0)}, "fiyat")
_add("pmax", "PMax", pmax, ["pmax", "ortalama"], {"window": _int(10), "atr_window": _int(10), "k": _float(3.0)}, "fiyat")
_add("tott", "İkiz OTT (TOTT)", lambda p, window=40, percent=1.0, band=0.1: twin_ott(p["close"], window, percent, band),
     ["ust", "alt", "ortalama"], {"window": _int(40), "percent": _float(1.0), "band": {**_float(0.1, 0.0, 5.0), "step": 0.05}},
     "fiyat")
_add("trend_magic", "Trend Magic", trend_magic, ["trend_magic"],
     {"window": _int(20, 2), "atr_window": _int(5), "k": _float(1.0)}, "fiyat")
_add("ssl", "SSL kanalı", ssl, ["yukari", "asagi"], {"window": _int(10)}, "fiyat")
_add("range_filter", "Range Filter", lambda p, window=100, k=3.0: range_filter(p["close"], window, k),
     ["filtre", "ust", "alt"], {"window": _int(100), "k": _float(3.0)}, "fiyat")
_add("gauss_kanali", "Gauss kanalı", gauss_channel, ["orta", "ust", "alt"],
     {"window": _int(144, 8), "k": {**_float(1.414, 0.1, 10.0), "step": 0.001}}, "fiyat")
_add("coral", "Coral Trend", lambda p, window=21, vfactor=0.4: coral(p["close"], window, vfactor), ["coral"],
     {"window": _int(21), "vfactor": _float(0.4, 0.0, 1.0)}, "fiyat")
_add("sott", "Stokastik OTT (SOTT)", stochastic_ott, ["k", "ott"],
     {"window": _int(500, 2, 1000), "smooth": _int(200), "percent": _float(0.5)})
_add("ters_fisher_rsi", "Ters Fisher RSI", lambda p, window=5, smooth=9: inverse_fisher_rsi(p["close"], window, smooth),
     ["ters_fisher_rsi"], {"window": _int(5, 2), "smooth": _int(9)}, levels=(-0.5, 0.5))
_add("rmi", "Momentumlu RSI (RMI)", lambda p, window=20, lag=5: rmi(p["close"], window, lag), ["rmi"],
     {"window": _int(20), "lag": _int(5, 1, 100)}, levels=(30, 70))
_add("waddah", "Waddah Attar Explosion", waddah, ["hist_yukari", "hist_asagi", "patlama", "olu_bolge"],
     {"fast": _int(20), "slow": _int(40), "window": _int(20, 2), "mult": {**_float(150.0, 1.0, 1000.0), "step": 1}})
