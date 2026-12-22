"""G-1000: rejim tablosunun şans testi daha az işle ve yuvarlama hatası olmadan hesaplanır.

Eski yöntem her çekilişte bütün günleri tek tek topluyordu (1.000 çekiliş × gün sayısı kadar bellek). Yenisi blok
toplamlarını birikimli toplamdan okur. Hız süreyle değil bellek tepesiyle ölçülür: makineye ve yüke göre değişmez.
"""

import tracemalloc

import numpy as np
import pytest

from vela.metrics.regime import BOOT_DRAWS, excess_p_value


def exact_p_value(steps: np.ndarray, draws: int, seed: int) -> float:
    """Referans: getiriler tam sayı (0,000001'lik adım) olduğu için çekilen günler yuvarlamasız toplanır."""
    n, total = len(steps), int(steps.sum())
    block = max(1, round(n ** (1 / 3)))
    blocks = -(-n // block)
    starts = np.random.default_rng(seed).integers(0, n, size=(draws, blocks))
    positions = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    drawn = steps[positions].sum(axis=1)
    return (int((np.abs(drawn - total) >= abs(total)).sum()) + 1) / (draws + 1)


@pytest.mark.parametrize("days", [63, 64, 100, 343, 1000, 2501])
def test_p_value_equals_the_exact_day_by_day_sum(days):
    for seed in range(5):
        rng = np.random.default_rng(1000 * days + seed)
        steps = np.rint(rng.normal(400 * seed, 12_000, days)).astype(np.int64)
        assert excess_p_value(steps * 1e-6, seed=seed) == exact_p_value(steps, BOOT_DRAWS, seed)


@pytest.mark.parametrize("different_days", [1, 2, 5])
def test_ties_count_when_the_strategy_rarely_differs_from_the_benchmark(different_days):
    """Farklı günü hiç çekmeyen çekilişin ortalaması tam −ortalamadır: eşitlik uçta sayılır, yuvarlama onu kaçırmaz."""
    for seed in range(20):
        rng = np.random.default_rng(seed)
        steps = np.zeros(int(rng.integers(100, 3000)), dtype=np.int64)
        steps[rng.integers(0, len(steps), different_days)] = rng.integers(-20_000, 20_000, different_days)
        assert excess_p_value(steps * 1e-6, seed=seed) == exact_p_value(steps, BOOT_DRAWS, seed)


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
