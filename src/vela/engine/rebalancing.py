"""Payları hedefe geri çekmenin işlemi (G-2129, tek varlıkta G-2249).

Portföyün payları her gün hedefte tutulur. Fiyatlar oynayınca pay hedeften kayar; günün kapanışında fark alınır ya da satılır
ve bu işlem de maliyet öder. Örnek: %50/%50, biri +%10 → paylar %52,4 ve %47,6 olur, sermayenin %4,76'sı işlem görür.
"""

import numpy as np
import pandas as pd


def day_ends(index: pd.Index) -> np.ndarray | None:
    """Her satırın gününün son satırı olup olmadığı (yarım günlük ve saatlik adımlar); günlük tabloda None."""
    if not isinstance(index, pd.DatetimeIndex) or index.is_normalized:
        return None
    return ~index.normalize().duplicated(keep="last")


def weights_before_trade(weights: np.ndarray, price_returns: np.ndarray, growth: np.ndarray, ends: np.ndarray | None = None) -> np.ndarray:
    """Gün × varlık: kapanışta, işlemden hemen önceki paylar. Farkı (`weights` − sonuç) o gün yapılan işlemdir.

    `price_returns`: 1. günden başlayan varlık getirileri; `growth`: aynı günlerde portföyün çarpanı (boştaki paranın faizi
    dahil). Yalnız o güne kadarki fiyat kullanılır. Sermaye o gün bittiyse pay kaymış sayılmaz (0'a bölünmez).
    `ends` (`day_ends`): gün içi adımlarda dengeleme günde bir kez, son adımda yapılır; günün kayması orada toplanır.
    Hedefi adım içinde değişen varlık o adımda kaymasıyla birlikte işlem görür."""
    held = weights[:-1]
    if not len(held):  # tek satırlık tablo: kayacak gün yok
        return np.zeros(weights.shape)
    grown = growth[:, None]
    drifted = np.divide(held * (1.0 + price_returns), grown, out=held.copy(), where=grown > 0)
    if ends is None:
        return np.vstack([np.zeros((1, weights.shape[1])), drifted])
    rows = np.arange(len(held))[:, None]
    trades = ends[1:, None] | (weights[1:] != held)
    owed = np.cumsum(drifted - held, axis=0)
    settled = np.maximum.accumulate(np.where(trades, rows, -1), axis=0)  # bu satıra kadarki son işlem
    settled = np.vstack([np.full((1, held.shape[1]), -1), settled[:-1]])
    paid = np.where(settled >= 0, np.take_along_axis(owed, np.maximum(settled, 0), axis=0), 0.0)
    return np.vstack([np.zeros((1, weights.shape[1])), np.where(trades, held + owed - paid, weights[1:])])


def single_before_trade(targets: np.ndarray, price_returns: np.ndarray, growth: np.ndarray, before: np.ndarray,
                        ends: np.ndarray | None = None) -> np.ndarray:
    """Tek varlıkta işlemden hemen önceki paylar (G-2249): kısmi alım pozisyonu (0 ile 1 arası) portföydeki gibi kayar.

    `before`: kaymasız paylar. Tam alımda, nakitte ve sabit adetli açığa satışta (`carried_weights`) olduğu gibi kalır."""
    previous = np.concatenate(([0.0], targets[:-1]))
    partial = (previous > 0) & (previous < 1) & (before != 0)  # 0: sermaye daha önce bitti
    if not partial.any():
        return before
    return np.where(partial, weights_before_trade(targets[:, None], price_returns[:, None], growth, ends)[:, 0], before)
