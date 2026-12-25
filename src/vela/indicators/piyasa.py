"""Beşinci gösterge paketi (24.12, Yağız; G-1500…G-1502): fiyatın başka bir formülü değil, yeni bilgi veren göstergeler.

- Piyasa genişliği (`genislik.py`): ortalama üstündeki hisseler, yükselen–düşen çizgisi, McClellan, yeni zirve − yeni dip.
- VWAP: seçilen günden (`vwap_gun`) ve son zirve ile dipten (`vwap_zirve_dip`) başlayan ortalama maliyet.
- Endekse göre beta ve korelasyon (`relative.py`).
- VIX ve ABD getiri eğrisi (10 yıl − 3 ay). Sembolün saat dilimi başkaysa bir önceki kapanış kullanılır.
"""

import numpy as np
import pandas as pd

from vela.indicators import genislik, relative
from vela.indicators.registry import IndicatorDef, register


def anchor_day(day: int) -> pd.Timestamp | None:
    """YYYYAAGG biçimindeki sayı → gün; 0 → None (verinin başı)."""
    if not day:
        return None
    try:
        return pd.to_datetime(str(int(day)), format="%Y%m%d")
    except ValueError:
        raise ValueError(f"Başlangıç günü YYYYAAGG biçiminde olmalı (ör. 20260115): {day}") from None


def _typical(prices: pd.DataFrame) -> np.ndarray:
    return ((prices["high"] + prices["low"] + prices["close"]) / 3).to_numpy(dtype=float)


def _average_from(prices: pd.DataFrame, start: np.ndarray) -> pd.Series:
    """Her mumda `start` mumundan o muma kadar hacim ağırlıklı ortalama fiyat (başlangıç mumu dahil; start < 0: boş)."""
    volume = prices["volume"].to_numpy(dtype=float)
    typical = _typical(prices)
    usable = np.isfinite(typical) & np.isfinite(volume)
    paid = np.r_[0.0, np.cumsum(np.where(usable, typical * volume, 0.0))]
    traded = np.r_[0.0, np.cumsum(np.where(usable, volume, 0.0))]
    rows, known = np.arange(len(prices)), start >= 0
    first = np.where(known, start, 0)
    total = traded[rows + 1] - traded[first]
    value = (paid[rows + 1] - paid[first]) / np.where(total > 0, total, np.nan)
    return pd.Series(np.where(known, value, np.nan), index=prices.index)


def anchored_vwap(prices: pd.DataFrame, day: int = 0) -> pd.Series:
    """Seçilen günden (o gün mum yoksa sonraki ilk mumdan) beri hacim ağırlıklı ortalama fiyat; öncesi boş."""
    start = anchor_day(day)
    index = pd.DatetimeIndex(prices.index)
    index = index.tz_localize(None) if index.tz is not None else index
    first = 0 if start is None else int(index.searchsorted(start))
    return _average_from(prices, np.where(np.arange(len(prices)) >= first, first, -1))


def _last_extreme(values: np.ndarray, window: int, high: bool) -> np.ndarray:
    """Her mumda son `window` mumun en yüksek (en düşük) değerinin sırası; eşitlikte yenisi. Pencere dolmadan −1."""
    out = np.full(len(values), -1)
    if len(values) < window:
        return out
    filled = np.where(np.isfinite(values), values, -np.inf if high else np.inf)
    windows = np.lib.stride_tricks.sliding_window_view(filled, window)[:, ::-1]
    back = windows.argmax(axis=1) if high else windows.argmin(axis=1)
    out[window - 1:] = np.arange(window - 1, len(values)) - back
    return out


def extreme_vwap(prices: pd.DataFrame, window: int = 252) -> pd.DataFrame:
    """Son `window` mumun zirvesinden ve dibinden beri ortalama fiyat. Yeni zirve (dip) gelince o çizgi oradan başlar;
    geçmişteki değer değişmez."""
    if window < 2:
        raise ValueError("window değeri 2'den küçük olamaz.")
    return pd.DataFrame({
        "zirve": _average_from(prices, _last_extreme(prices["high"].to_numpy(dtype=float), window, True)),
        "dip": _average_from(prices, _last_extreme(prices["low"].to_numpy(dtype=float), window, False))}, index=prices.index)


def _series(prices: pd.DataFrame, ticker: str, name: str) -> pd.Series:
    return relative.aligned_close(prices, ticker, name, strict=True, daily=True)


def yield_curve(prices: pd.DataFrame) -> pd.Series:
    """ABD 10 yıllık − 3 aylık tahvil getirisi (yüzde puan); 0'ın altı ters eğri."""
    return _series(prices, "^TNX", "ABD 10 yıllık") - _series(prices, "^IRX", "ABD 3 aylık")


# --- Kayıt -------------------------------------------------------------------------------------------------

def _window(default: int, least: int = 2, most: int = 500) -> dict:
    return {"type": "int", "min": least, "max": most, "step": 1, "default": default}


INDEX = {"type": "int", "min": 0, "max": max(relative.INDEXES), "step": 1, "default": 0}


def _add(name, title, func, outputs=None, params=None, display="panel", levels=()) -> None:
    register(IndicatorDef(name=name, func=func, param_specs=params or {}, outputs=outputs or [name], display=display,
                          levels=levels, title=title))


def _breadth(name, title, params, levels=()) -> None:
    def compute(prices: pd.DataFrame, endeks: int = 0, **windows) -> pd.Series:
        return genislik.series(prices, name, endeks, *windows.values())
    _add(name, title, compute, params={"endeks": INDEX, **params}, levels=levels)


_breadth("genislik", "Piyasa genişliği (ortalama üstündeki hisseler %)", {"window": _window(200)}, (20, 50, 80))
_breadth("yukselen_dusen", "Yükselen–düşen çizgisi (A/D line)", {})
_breadth("mcclellan", "McClellan osilatörü", {}, (0,))
_breadth("yeni_zirve_dip", "Yeni zirve − yeni dip (hisselerin %'si)", {"window": _window(252)}, (0,))

_add("vwap_gun", "VWAP (seçilen günden)", lambda p, baslangic=0: anchored_vwap(p, baslangic), display="fiyat",
     params={"baslangic": {"type": "int", "min": 0, "max": 21001231, "step": 1, "default": 0, "format": "tarih"}})
_add("vwap_zirve_dip", "VWAP (son zirveden ve dipten)", lambda p, window=252: extreme_vwap(p, window), ["zirve", "dip"],
     {"window": _window(252, 2, 2000)}, "fiyat")

_add("endeks_beta", "Endekse göre beta", lambda p, endeks=0, window=120: relative.beta(p, endeks, int(window)),
     params={"endeks": INDEX, "window": _window(120)}, levels=(1,))
_add("endeks_korelasyon", "Endeksle korelasyon", lambda p, endeks=0, window=60: relative.correlation(p, endeks, int(window)),
     params={"endeks": INDEX, "window": _window(60)}, levels=(0,))
_add("vix", "VIX (S&P 500 beklenen oynaklık)", lambda p: _series(p, "^VIX", "VIX"), levels=(20, 30))
_add("getiri_egrisi", "ABD getiri eğrisi (10 yıl − 3 ay)", yield_curve, levels=(0,))
