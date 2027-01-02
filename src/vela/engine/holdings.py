"""Takip sayfasının hesabı (G-2322): gerçek alım ve satımlardan bugünkü adet, kâr, yıllık getiri ve hedeften sapma.

- Bölünme: o günden önce alınan adet oranla çarpılır; bugünkü fiyat bölünmüş fiyattır.
- Temettü: ödeme gününden (hak kullanım günü) önce elde olan adet kadar, brüt. Kaynak eski temettüleri bugünkü paya göre yazar.
- Kâr = bugünkü değer + satışlar + temettüler − alımlar. Hangi alımın satıldığı (ilk giren mi, ortalama mı) sonucu değiştirmez.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.engine.long_term import years_between

LIMIT = 0.05  # hedeften bu kadar (5 puan) sapınca dengeleme sınırı aşılmış sayılır


def todays_units(day: str, units: float, splits: list[tuple[str, float]]) -> float:
    """`day` günü alınan ya da satılan adedin bugünkü karşılığı. Bölünme günü yapılan işlem yeni fiyatladır."""
    for split_day, ratio in splits:
        if day < split_day:
            units *= ratio
    return units


def signed_units(trades: list[dict], splits: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """(gün, bugünkü adetle değişim): alım artı, satım eksi; eskiden yeniye, aynı gün önce alım."""
    rows = [(row["tarih"], todays_units(row["tarih"], row["adet"], splits) * (1 if row["yon"] == "al" else -1)) for row in trades]
    return sorted(rows, key=lambda row: (row[0], -row[1]))


def first_oversold(moves: list[tuple[str, float]]) -> str | None:
    """Elde olandan çok satılan ilk gün; yoksa None."""
    held = 0.0
    for day, units in moves:
        held += units
        if held < -1e-6 * max(1.0, abs(units)):
            return day
    return None


def held_before(moves: list[tuple[str, float]], day: str) -> float:
    return sum(units for moved, units in moves if moved < day)


def yearly_return(flows: list[tuple[str, float]], final: float, end: str) -> float | None:
    """Para ağırlıklı yıllık getiri: `flows` (gün, cepten çıkan para; satış ve temettü eksi).

    Bir yıldan kısaysa ya da denklemi sağlayan tek oran yoksa None (para çok girip çıktıysa birden çok çözüm olabilir)."""
    if not flows or years_between(min(day for day, _ in flows), end) < 1:
        return None
    left = np.array([years_between(day, end) for day, _ in flows])
    amounts = np.array([money for _, money in flows], dtype=float)

    def gap(rate: float) -> float:
        return float(np.sum(amounts * np.exp(rate * left)) - final)

    grid = np.linspace(np.log(0.001), np.log(1000), 1500)  # −%99,9 ile 1000 kat arası
    signs = np.sign([gap(rate) for rate in grid])
    turns = np.flatnonzero(signs[:-1] * signs[1:] <= 0)
    if len(turns) != 1:
        return None
    low, high = grid[turns[0]], grid[turns[0] + 1]
    rising = gap(high) > gap(low)
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if (gap(middle) < 0) == rising else (low, middle)
    return float(np.exp((low + high) / 2) - 1)


def new_money(values: pd.Series, targets: pd.Series, money: float) -> pd.Series:
    """Yeni paranın dağılımı: satış yapmadan hedefe yaklaşmak için yalnız hedefinin altında kalanlara gider."""
    lacking = (targets * (values.sum() + money) - values).clip(lower=0)
    return lacking * money / lacking.sum() if lacking.sum() > 0 else lacking
