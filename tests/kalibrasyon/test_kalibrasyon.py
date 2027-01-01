"""G-2190, G-2140, G-2143, G-2193: kalibrasyon laboratuvarı hatalı şans hesabını yakalar, doğru olanı düşürmez, gerçek veriye dokunmaz.

Sınırlar beklenen sayının 4 standart sapma üstüdür (`most_allowed`); tohumlar sabit olduğu için testler rastgele düşmez."""

import os
import sqlite3
import socket
import threading
import tracemalloc

import numpy as np
import pytest

from laboratuvar import (DEVELOPMENT, VALIDATION, equal_length, false_passes, first_method, interval, mixed_lengths,
                         most_allowed, rarely_active, sealed, skewed, times_found)
from vela.validation import luck
from vela.validation.luck import chance_p_values

MIXED = mixed_lengths(30, 60, 30, 900)
SPARSE = rarely_active(520, 10)


def test_limits_are_four_standard_deviations_above_the_expected_count():
    assert most_allowed(400) == 37  # 20 + 4 × 4,36
    assert most_allowed(2000) == 138  # 100 + 4 × 9,75


def test_lab_catches_too_many_passes_with_mixed_lengths():
    assert false_passes(first_method, MIXED, 400) > most_allowed(400)


def test_lab_catches_too_many_passes_of_a_rarely_active_trial():
    assert false_passes(first_method, SPARSE, 1000) > most_allowed(1000)


@pytest.mark.parametrize("weeks, count, worlds", [(109, 1, 1000), (520, 60, 300)])
def test_equal_lengths_pass_at_most_about_five_percent(weeks, count, worlds):
    wrong = false_passes(chance_p_values, equal_length(weeks, count), worlds)
    assert 1 <= wrong <= most_allowed(worlds)  # sıfır da hatalı olurdu (aşırı katı)


def test_planted_edge_is_counted_as_found():
    """Yıllık %10 oynaklıkta %15 avantaj, 520 haftalık 60 denemede çoğunlukla bulunur; avantajsızken bulunmaz."""
    assert times_found(chance_p_values, equal_length(520, 60, edge=0.15), 60) >= 36
    assert times_found(chance_p_values, equal_length(520, 60), 60) <= 3


def test_same_seeds_give_the_same_worlds_and_validation_seeds_differ():
    def worlds(base):
        return [MIXED(np.random.default_rng(base + number)) for number in range(3)]

    for one, two, other in zip(worlds(DEVELOPMENT), worlds(DEVELOPMENT), worlds(VALIDATION), strict=True):
        assert [start for start, _ in one] == [840] * 30 + [0] * 30
        for (_, first), (_, second), (_, different) in zip(one, two, other, strict=True):
            np.testing.assert_array_equal(first, second)
            assert not np.array_equal(first, different)
    assert false_passes(chance_p_values, SPARSE, 50) == false_passes(chance_p_values, SPARSE, 50)


def test_sealed_calculation_cannot_open_the_database_files_or_the_network(tmp_path):
    """Deneme sayacı veritabanında, fiyatlar ve final dönemi dosyalardadır: hiçbiri hesap sırasında açılamaz."""
    prices = tmp_path / "AAPL.csv"
    prices.write_text("Date,Close\n")
    openers = [lambda: sqlite3.connect(tmp_path / "sonuclar.sqlite"), prices.read_text,
               lambda: socket.create_connection(("127.0.0.1", 9), timeout=1),
               lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", 9)),
               lambda: threading.Thread(target=prices.read_text).start(), (tmp_path / "kod.py").touch,
               lambda: (tmp_path / "kod.py").write_text("x = 1"),
               lambda: os.open(tmp_path / "kod.py", os.O_RDONLY | os.O_CREAT)]
    for opener in openers:
        def peeking(trials, opener=opener):
            opener()
            return chance_p_values(trials)

        with pytest.raises(RuntimeError, match="sentetik"):
            false_passes(peeking, SPARSE, 5)
    assert prices.read_text() == "Date,Close\n"  # mühür hesap bitince kalkar
    with sealed():
        false_passes(chance_p_values, SPARSE, 1)  # içteki mühür kalkınca dıştaki sürer
        with pytest.raises(RuntimeError):
            prices.read_bytes()


def test_interval_contains_the_share():
    low, high = interval(5, 100)
    assert low == pytest.approx(0.0215, abs=1e-3) and high == pytest.approx(0.1118, abs=1e-3)
    assert interval(0, 50)[0] == 0


# ---------- programın hesabı (G-2140, G-2143, G-2193) ----------

def resampled_p(trials, n_boot=luck.N_BOOT):
    """Yalnız yeniden örnekleyen hesap: G-885'in hesabının yerini alan parça."""
    first = min(start for start, _ in trials)
    weeks = max(start + len(values) for start, values in trials) - first
    return luck._step_down(trials, luck._resampled(first, weeks, n_boot, luck.BLOCK_WEEKS, 0), n_boot)


@pytest.mark.parametrize("world", [MIXED, mixed_lengths(30, 104, 30, 520)])
def test_mixed_lengths_pass_at_most_about_five_percent(world):
    assert false_passes(chance_p_values, world, 400) <= most_allowed(400)


def test_long_trial_keeps_its_power_next_to_short_ones():
    """Yalnız blok sayısını düzeltmek gücü %22'ye indiriyordu; ölçek eşitlenince ~%49 (6.000 dünya). G-885'in %61'i fazla
    geçirmesinden geliyordu."""
    assert times_found(chance_p_values, mixed_lengths(30, 60, 30, 900, edge=0.08), 1000) >= 450


def test_rarely_active_trial_passes_at_most_seven_percent():
    assert false_passes(chance_p_values, SPARSE, 2000) <= 140


@pytest.mark.parametrize("weeks", [60, 109, 520])
def test_ninety_percent_interval_contains_the_true_edge(weeks):
    """G-2146: kalın kuyruklu ve haftadan haftaya sürüklenen getiride de."""
    inside, worlds, edge = 0, 1000, 0.05
    for number in range(worlds):
        noise = np.random.default_rng(DEVELOPMENT + number).standard_t(4, weeks) / np.sqrt(2)
        noise[1:] += 0.15 * noise[:-1]
        low, high = luck.edge_interval((0, edge / luck.WEEKS_PER_YEAR + 0.02 * noise))
        inside += low <= edge <= high
    assert 870 <= inside <= 930


def test_skewed_family_passes_at_most_seven_percent():
    """İşaret çeviren hesap tek başına burada fazla geçirir; iki p'nin büyüğü alındığı için program geçirmez."""
    assert false_passes(chance_p_values, skewed(520, 60, 0.03), 300) <= 21


def test_equal_lengths_lose_at_most_four_points_of_power():
    world = equal_length(900, 60, edge=0.08)
    assert times_found(chance_p_values, world, 300) >= times_found(first_method, world, 300) - 12


@pytest.mark.parametrize("weeks, count", [(520, 60), (109, 1), (53, 30), (520, 1000)])
def test_resampling_of_equal_lengths_did_not_change(weeks, count):
    """Parça parça bellek ve ölçek eşitleme, eşit süreli ailenin p'sini birebir aynı bırakır."""
    trials = equal_length(weeks, count, edge=0.1)(np.random.default_rng(DEVELOPMENT))
    np.testing.assert_array_equal(resampled_p(trials), first_method(trials))


def test_result_does_not_depend_on_the_chunk_size(monkeypatch):
    trials = MIXED(np.random.default_rng(DEVELOPMENT))
    whole = chance_p_values(trials)
    monkeypatch.setattr(luck, "CHUNK", 7)
    np.testing.assert_array_equal(chance_p_values(trials), whole)


def test_memory_does_not_grow_with_the_number_of_trials():
    """10.000 deneme × 10.000 tekrar 1.339 MB'tan 300 MB'ın altına iner (elle ölçüldü); burada aynı oran küçük boyda."""
    def peak(count):
        trials = equal_length(260, count)(np.random.default_rng(0))
        tracemalloc.start()
        try:
            chance_p_values(trials)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    assert peak(2000) < 1.5 * peak(200)


def test_tied_samples_of_a_sparse_trial_are_counted_whatever_the_family_size(monkeypatch):
    """Az işlemli denemede ters çevrilen örneklemlerin çoğu gözlenen toplama tam eşittir; yuvarlama onları düşürürse p
    0,13 yerine 0,01 çıkıyordu. Aynı denemenin eşi eklenince ya da parça boyu değişince p değişmez."""
    for seed in range(20):
        rng = np.random.default_rng(DEVELOPMENT + seed)
        values = np.zeros(260, dtype=np.float32)
        values[rng.choice(260, 3, replace=False)] = rng.uniform(0.001, 0.03, 3)
        alone = chance_p_values([(0, values)])[0]
        assert alone > 0.08  # üç işlemin üçü de artı: şansla 1/8
        for copies, chunk in ((2, 200), (5, 200), (5, 2)):
            monkeypatch.setattr(luck, "CHUNK", chunk)
            assert set(chance_p_values([(0, values)] * copies)) == {alone}, (seed, copies, chunk)


def test_trial_whose_blocks_sum_to_zero_does_not_help_another_one():
    """Blok toplamları sıfır olan denemenin puanı 0/0 olmamalı: NaN, öteki denemenin düzeltmesini silip onu geçiriyordu."""
    sparse, empty = np.zeros(260, np.float32), np.zeros(260, np.float32)
    sparse[[83, 97, 187, 208]] = 0.01
    empty[1:3] = 0.01, -0.01
    alone = chance_p_values([(0, sparse)])[0]
    together = chance_p_values([(0, sparse), (0, empty)])
    assert together[0] >= alone > 0.05 and together[1] > 0.5
