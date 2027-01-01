"""Performans metrikleri modülü."""

import math

import numpy as np
import pandas as pd

from vela.metrics.basic import (
    total_return,
    annual_return,
    annual_volatility,
    sharpe,
    sortino,
    max_drawdown,
)
from vela.metrics.trades import trade_count, hit_rate
from vela.metrics.year import days_per_year

# Sermaye eğrisinin standart beş metriği ve ekranda/raporda Türkçe adları (sıra: tablo sırası).
METRIC_LABELS = {
    "total_return": "Toplam Getiri",
    "annual_return": "Yıllık Getiri",
    "annual_volatility": "Yıllık Volatilite",
    "sharpe": "Sharpe Oranı",
    "max_drawdown": "En Büyük Düşüş",
}


def equity_metrics(equity, cash_returns=None) -> dict[str, float]:
    """Sermaye eğrisinin standart beş metriği (anahtarlar METRIC_LABELS'taki gibi İngilizce).

    cash_returns verilirse Sharpe nakit getirisine göre fazla getiriyle hesaplanır (G-052).
    Temiz eğride (bütün değerler sonlu ve artı) beşi tek geçişte hesaplanır (G-1086); sonuç ayrı ayrı hesapla bit
    bit aynıdır (`tests/test_hiz_g1086_olculer.py`). Diğer her girdi eski yoldan geçer.
    """
    fast = _clean_curve_metrics(equity, cash_returns)
    if fast is not None:
        return fast
    return {
        "total_return": total_return(equity),
        "annual_return": annual_return(equity),
        "annual_volatility": annual_volatility(equity),
        "sharpe": sharpe(equity, cash_returns=cash_returns),
        "max_drawdown": max_drawdown(equity),
    }


def _float_values(series) -> np.ndarray | None:
    return series.to_numpy() if isinstance(series, pd.Series) and series.dtype == np.float64 else None


def _clean_curve_metrics(equity, cash_returns) -> dict[str, float] | None:
    """`basic`'teki beş hesabın aynısı, ara seri kurmadan. Kısa yolun kuralına uymayan girdide `None`."""
    values = _float_values(equity)
    if values is None or len(values) < 3 or not values.min() > 0:  # boş değerde `min` boştur: koşul tutmaz
        return None
    count = len(values) - 1
    with np.errstate(all="ignore"):  # pandas'ın seri işlemleri gibi: taşan oran uyarı vermez, aşağıda eski yola gider
        returns = values[1:] / values[:-1] - 1
        drawdowns = values / np.maximum.accumulate(values) - 1.0
    total = returns.sum()
    if not np.isfinite(total):  # sonsuz değerli eğri ya da taşan oran
        return None
    mean = excess_mean = total / count
    std = np.sqrt(((mean - returns) ** 2).sum() / (count - 1))
    if cash_returns is not None:
        cash, days = _float_values(cash_returns), equity.index
        if cash is None or len(cash) != len(values) or not cash_returns.index.equals(days):
            return None  # günleri farklı: eski yol etiketle hizalar (ya da eksik günü reddeder)
        if not (days.is_monotonic_increasing and days.is_unique):
            return None
        with np.errstate(all="ignore"):
            excess = returns - cash[1:]  # ilk günün getirisi yok: o günün nakit getirisi kullanılmaz
        excess_mean = excess.sum() / count
        if not np.isfinite(excess_mean):  # nakitte boş gün (eski yol reddeder) ya da sonsuz
            return None
    ratio, year = values[-1] / values[0], days_per_year(equity.index)
    return {
        "total_return": float(ratio - 1.0),
        "annual_return": float(ratio ** (year / count) - 1.0) if ratio > 0 else -1.0,
        "annual_volatility": float(std * np.sqrt(year)),
        "sharpe": np.nan if std == 0 or np.isnan(std) else float(excess_mean / std * np.sqrt(year)),
        "max_drawdown": float(drawdowns.min()),
    }


def finite_or_none(value) -> float | None:
    """JSON'a yazılabilen sayı: NaN, sonsuz ve sayı olmayan değer → None (null). Tek kopya burada (G-109)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


__all__ = [
    "total_return",
    "annual_return",
    "annual_volatility",
    "sharpe",
    "sortino",
    "max_drawdown",
    "trade_count",
    "hit_rate",
    "METRIC_LABELS",
    "equity_metrics",
    "finite_or_none",
    "days_per_year",
]
