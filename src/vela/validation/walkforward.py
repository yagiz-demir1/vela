"""Kayan pencere (walk-forward) eğitim/test bölmesi (G-050).

Walk-forward: parametre geçmişin bir diliminde (eğitim) seçilir, hemen sonraki dilimde (test) ölçülür; pencere
kayarak tekrarlanır. Test dilimleri art arda eklenince "hiç görülmemiş veride" alınmış sonuç çıkar.
"""

import numpy as np
import pandas as pd


def walk_forward_splits(
    index: pd.DatetimeIndex, train_years: int = 3, test_years: int = 1, step_years: int = 1, anchored: bool = False
) -> list[tuple[pd.DatetimeIndex, pd.DatetimeIndex]]:
    """Verilen tarih indeksini kayan eğitim ve test pencerelerine böler.

    Eğitim ve test çakışmaz; test eğitimden hemen sonra başlar.
    Örneğin 2015-2022 verisinde 3/1/1 ayarıyla 5 pencere oluşur:
    1. 2015-17 -> 2018
    2. 2016-18 -> 2019
    3. 2017-19 -> 2020
    4. 2018-20 -> 2021
    5. 2019-21 -> 2022
    anchored=True (genişleyen pencere): eğitim hep ilk yıldan başlar, sadece sonu kayar.
    """
    if index.empty:
        return []

    splits = []
    years = np.asarray(index.year)  # bir kez çıkarılır (G-1291: eskisi pencere başına dört kez çıkarıyordu)
    min_year = index.min().year
    max_year = index.max().year

    start_year = min_year
    train_end_year = min_year + train_years - 1
    while True:
        test_end_year = train_end_year + test_years

        if test_end_year > max_year:
            break

        # Yılları kapsayacak şekilde indeksleri filtrele
        train_idx = index[(years >= start_year) & (years <= train_end_year)]
        test_idx = index[(years > train_end_year) & (years <= test_end_year)]

        if not train_idx.empty and not test_idx.empty:
            splits.append((train_idx, test_idx))

        train_end_year += step_years
        if not anchored:
            start_year += step_years

    return splits
