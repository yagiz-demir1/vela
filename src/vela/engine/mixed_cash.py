"""Farklı para birimli portföyde boştaki para (G-1400): her varlığın boştaki payı kendi para biriminin faizini kazanır.

Tek para birimli portföyde boştaki paranın getirisi tek seridir. Para birimleri karışınca hangi payın boşta olduğu önemlidir:
NASDAQ-100 kolu nakde geçince dolar faizi, BIST kolu nakde geçince lira faizi kazanır. Tek faiz seçilseydi (eski hesap)
sonuç sembollerin sırasına bağlı olurdu.
"""

from dataclasses import dataclass, replace
from typing import Collection

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MixedCash:
    """`table`: gün × varlık, o varlığın parasında bekleyen nakdin günlük getirisi (ölçüm parasında).
    `slots`: gün × varlık, sermayeden varlığa ayrılan pay (0–1). Verilmezse varlıklar eşit sayılır."""
    table: pd.DataFrame
    slots: pd.DataFrame | None = None

    def with_slots(self, slots: pd.DataFrame) -> "MixedCash":
        return replace(self, slots=slots.reindex(columns=self.table.columns, fill_value=0.0))

    def on(self, index: pd.DatetimeIndex) -> "MixedCash":
        """Aynı getiriler başka günlerde; tabloda olmayan gün 0 kazanır."""
        return replace(self, table=self.table.reindex(index).fillna(0.0))

    def earned(self, weights: pd.DataFrame | None = None, short_interest: Collection[str] = ()) -> pd.Series:
        """Boştaki toplam paranın günlük getirisi: varlıkların boştaki payıyla ağırlıklı (dünkü paylar, bugünkü faiz).

        Boşta para yoksa ya da hiçbir varlığa pay ayrılmamışsa varlıkların düz ortalaması. `short_interest`:
        `run_portfolio`'daki gibi, açığa satışı boştaki payı artıran varlıklar. `weights` yoksa payın tamamı boştadır."""
        rates = self.table.to_numpy(dtype=float)
        slots = np.ones_like(rates) if self.slots is None else self.slots.reindex(self.table.index).to_numpy(dtype=float)
        idle = slots.copy()
        if weights is not None:
            used = weights.reindex(columns=self.table.columns, fill_value=0.0).to_numpy(dtype=float)
            futures = self.table.columns.isin(list(short_interest))
            idle = slots - np.where(futures, used, np.abs(used))
        idle = np.where(np.abs(idle) < 1e-12, 0.0, idle)
        before = np.vstack([idle[:1], idle[:-1]])
        total = before.sum(axis=1)
        mean = rates.mean(axis=1)
        shared = np.divide((before * rates).sum(axis=1), total, out=mean.copy(), where=total > 1e-12)
        return pd.Series(shared, index=self.table.index)


def earned(cash, weights: pd.DataFrame | None = None, short_interest: Collection[str] = ()) -> pd.Series | None:
    """Boştaki paranın tek getiri serisi: `MixedCash` paylara göre birleşir, öteki türler aynen döner."""
    return cash.earned(weights, short_interest) if isinstance(cash, MixedCash) else cash


def with_slots(cash, slots: pd.DataFrame):
    """`MixedCash`'e payları ekler; öteki türler aynen döner."""
    return cash.with_slots(slots) if isinstance(cash, MixedCash) else cash


def per_asset(cash, columns) -> np.ndarray:
    """Gün × varlık (tek seride gün × 1) nakit getirisi: pozisyonun kaçırdığı faiz varlığın kendi parasındadır."""
    if isinstance(cash, MixedCash):
        return cash.table.reindex(columns=columns).to_numpy(dtype=float)
    return cash.to_numpy(dtype=float)[:, None]


def spread_fx(fx, index: pd.DatetimeIndex):
    """Günlük kur (seri ya da gün × varlık tablo) adımlarda: her adım kendi gününün kurundadır (G-2279)."""
    return None if fx is None else fx.reindex(index.normalize(), method="ffill").bfill().set_axis(index)


def fx_table(fx: "dict[str, pd.Series] | None", prices: pd.DataFrame) -> pd.DataFrame | None:
    """Varlıkların kuru `prices` tablosunun gün (ya da adım) ve sütunlarında; fiyat gibi kur da tatilde değişmez, çevrilmeyen varlıkta 1."""
    if not fx:
        return None
    return pd.DataFrame({name: spread_fx(fx[name], prices.index) if name in fx else 1.0 for name in prices.columns}, index=prices.index)


def fill_gaps(prices: pd.DataFrame, fx: "dict[str, pd.Series] | None" = None) -> pd.DataFrame:
    """Boş fiyatlar öncekiyle dolar. `fx` verilmişse varlığın kendi parasındaki fiyatı taşınır (G-2286): günün adımlarında nakit de
    emirli sembol de kur farkını günün ilk adımında yazar; adımı olmayan sembol kapanışı bekleseydi aynı kur iki ayrı anda sayılırdı."""
    rates = fx_table(fx, prices)
    return prices.ffill() if rates is None else prices.fillna((prices / rates).ffill() * rates)
