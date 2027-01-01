"""G-2190: kalibrasyon laboratuvarı hatalı şans hesabını yakalar, doğru olanı düşürmez, gerçek veriye dokunmaz.

Sınırlar beklenen sayının 4 standart sapma üstüdür (`most_allowed`); tohumlar sabit olduğu için testler rastgele düşmez."""

import sqlite3
import socket
import threading

import numpy as np
import pytest

from laboratuvar import (DEVELOPMENT, VALIDATION, equal_length, false_passes, first_method, interval, mixed_lengths,
                         most_allowed, rarely_active, sealed, times_found)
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
               lambda: (tmp_path / "kod.py").write_text("x = 1")]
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
