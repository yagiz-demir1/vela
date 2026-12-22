"""G-1000: rejim tablosunun şans testi aynı sonucu daha az işle verir.

Eski yöntem her çekilişte bütün günleri tek tek topluyordu (1.000 çekiliş × gün sayısı kadar bellek). Yenisi blok
toplamlarını birikimli toplamdan okur. Hız süreyle değil bellek tepesiyle ölçülür: makineye ve yüke göre değişmez.
"""

import tracemalloc

import numpy as np
import pytest

from vela.metrics.regime import BOOT_DRAWS, excess_p_value


def day_by_day_p_value(values: np.ndarray, draws: int, seed: int) -> float:
    """13.12'deki yöntem, referans olarak: çekilen her günün getirisi tek tek toplanır."""
    n = len(values)
    mean = values.mean()
    centered = values - mean
    block = max(1, round(n ** (1 / 3)))
    blocks = -(-n // block)
    starts = np.random.default_rng(seed).integers(0, n, size=(draws, blocks))
    positions = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    return (int((np.abs(centered[positions].mean(axis=1)) >= abs(mean)).sum()) + 1) / (draws + 1)


@pytest.mark.parametrize("days", [63, 64, 100, 343, 1000, 2501])
def test_p_value_equals_the_day_by_day_method(days):
    for seed in range(5):
        rng = np.random.default_rng(1000 * days + seed)
        values = rng.normal(0.0004 * seed, 0.012, days)
        assert excess_p_value(values, seed=seed) == day_by_day_p_value(values, BOOT_DRAWS, seed)


def test_p_value_of_25_years_needs_little_memory():
    values = np.random.default_rng(0).normal(0, 0.012, 6500)
    excess_p_value(values)
    tracemalloc.start()
    try:
        excess_p_value(values)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000_000  # eskisi 100 MB'ı geçiyordu
