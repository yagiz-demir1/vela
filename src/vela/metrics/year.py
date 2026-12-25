"""Bir yılda kaç adım var (G-1470): hafta içi piyasada 252, hafta sonu da işlem gören piyasada (kripto) 365.

Sayı sembolden değil eğrinin günlerinden bulunur: kripto ile hissenin karıştığı portföyde eğri her takvim günü
ilerler ve orada da 365 doğrudur. Hisse geçmişine sonradan kripto katılmışsa yıldaki gerçek adım sayısı kullanılır.
"""

import numpy as np
import pandas as pd

WEEKDAY_YEAR, CALENDAR_YEAR = 252, 365
MIN_SPAN = 7  # gün: daha kısa pencerede hafta içi piyasa da kesintisiz görünür
LONG_SPAN = 60  # bundan uzun pencerede hafta içi piyasanın adım/gün oranı en çok 0,74 (44/60), kısasında 0,82 (9/11)


def days_per_year_each(index: pd.DatetimeIndex) -> np.ndarray:
    """Her gün için yıldaki gün sayısı, sadece o güne kadarki günlerden: 252 ya da 365. `index`: günlük, tekrarsız."""
    days = index.to_numpy()
    span = (days - days[0]) / np.timedelta64(1, "D")
    return np.where((span >= MIN_SPAN) & (np.arange(len(days)) >= 0.95 * span), CALENDAR_YEAR, WEEKDAY_YEAR).astype(float)


def days_per_year(index: pd.Index) -> float:
    """Günlük eğrinin yıllıklandırma sayısı. Haftalık, aylık, gün içi ya da tarihsiz seride eskisi gibi 252."""
    if not isinstance(index, pd.DatetimeIndex) or len(index) < 2:
        return WEEKDAY_YEAR
    days = index.to_numpy()
    span = (days[-1] - days[0]) / np.timedelta64(1, "D")
    if not span >= MIN_SPAN:
        return WEEKDAY_YEAR
    share = (len(days) - 1) / span
    if share > 1.001 or share < (0.76 if span >= LONG_SPAN else 0.85):  # 1'den büyük: gün içi adımlar (yaz saati payı)
        return WEEKDAY_YEAR
    return CALENDAR_YEAR if share >= 0.95 else CALENDAR_YEAR * share
