"""Endeksin oynaklığı ve zirveden uzaklığı (G-1725): endeks sayfasındaki iki grafik ve "5 yıl" getirisi.

- Oynaklık: son 30 işlem gününün günlük getirilerinin standart sapması, yıllığa çevrilmiş (`metrics.year`).
- Zirveden uzaklık: o günün kapanışı, o günden geriye 5 yılın en yüksek kapanışının ne kadar altında.
Seriler son 5 yıldır; ilk günlerin hesabında ondan önceki fiyatlar da kullanılır. Ağ yok.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from vela.metrics.year import days_per_year

WINDOW = 30  # işlem günü
YEARS = 5


def _rounded(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(value) else round(float(value), 5) for value in series]


def index_stats(close: pd.Series) -> dict[str, Any]:
    """Günlük kapanışlardan grafik serileri. `complete`: 5 yılın tamamı var. Bir oynaklık değeri bile çıkmıyorsa ValueError."""
    close = close.dropna().astype(float).sort_index()
    if len(close) <= WINDOW:
        raise ValueError("Grafik için yeterli geçmiş yok.")
    last = close.index[-1]
    start = last - pd.DateOffset(years=YEARS)
    volatility = close.pct_change().rolling(WINDOW).std() * days_per_year(close.index) ** 0.5
    drawdown = close / close.rolling(last - start).max() - 1.0
    before = close.asof(start)
    complete = not pd.isna(before)
    shown = close.index >= start
    volatility, drawdown = volatility[shown], drawdown[shown]
    return {
        "days": [day.strftime("%Y-%m-%d") for day in close.index[shown]],
        "volatility": _rounded(volatility),
        "drawdown": _rounded(drawdown),
        "volatility_average": round(float(volatility.mean()), 5),
        "worst": round(float(drawdown.min()), 5),
        "change_5y": float(close.iloc[-1] / before - 1.0) if complete else None,
        "complete": complete,
    }
