"""Şans testinin kalibrasyon laboratuvarı (G-2190): avantajı bilinen sentetik dünyalar ve yanlış "geçti" sayımı.

Bir dünya, haftalık kalan getirilerden (`timing_returns`in çıktısı gibi) oluşan bir deneme ailesidir. Hiçbirinde avantaj
yokken en az bir denemenin geçtiği dünyaların payı en çok yaklaşık `ALPHA` olmalı; avantaj gömülünce bulma payı güçtür.

- Yalnız sentetik veri: hesap `sealed()` içinde çalışır; dosya, veritabanı ya da ağ açan hesap düşer. Böylece gerçek
  fiyatlara, deneme sayacına ve final dönemine dokunulamaz.
- Tohumlar sabittir: aynı tohum aynı sonucu verir, sınır yalnız hesap değişince aşılır. Yöntem `DEVELOPMENT` tohumlarıyla
  seçilir, `VALIDATION` tohumlarıyla bir kez doğrulanır; ikisi karışmaz.

Elle geniş ölçüm: `python tests/kalibrasyon/laboratuvar.py <dünya sayısı> [dogrulama]`.
"""

import math
import os
import sys
import threading
from contextlib import contextmanager
from typing import Callable

import numpy as np

from vela.validation.luck import ALPHA, BLOCK_WEEKS, MIN_ERROR_SHARE, N_BOOT, Timing, chance_p_values

DEVELOPMENT, VALIDATION = 10_000_000, 20_000_000
WEEKLY = 0.10 / math.sqrt(52)  # yıllık %10 oynaklık

Method = Callable[[list[Timing]], np.ndarray]
World = Callable[[np.random.Generator], list[Timing]]


# ---------- mühür ----------

CODE_FILES = (".py", ".pyc", ".so", ".pyd", ".dll")  # geç yüklenen kütüphane dosyaları serbest
# Yeni iş parçacığı da kapalıdır: mühür yalnız hesabın kendi parçacığını izler, dosyayı başkası açabilirdi.
FORBIDDEN = ("sqlite3.connect", "socket.connect", "socket.sendto", "socket.sendmsg", "subprocess.Popen",
             "_thread.start_new_thread", "_thread.start_joinable_thread")
_sealed_thread: int | None = None
_hooked = False


def _watch(event: str, args: tuple) -> None:
    if _sealed_thread != threading.get_ident():
        return
    if event == "open":
        path, mode, flags = args
        writes = set(mode or "") & set("wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
        allowed = str(path).endswith(CODE_FILES) and not writes
    else:
        allowed = event not in FORBIDDEN
    if not allowed:
        raise RuntimeError(f"Kalibrasyon yalnız sentetik veriyle çalışır: {event} {args[0]}")


@contextmanager
def sealed():
    """İçinde çalışan hesap dosya, veritabanı ya da ağ açarsa RuntimeError."""
    global _sealed_thread, _hooked
    if not _hooked:
        sys.addaudithook(_watch)  # kaldırılamaz; mühür kapalıyken hiçbir şey yapmaz
        _hooked = True
    outer, _sealed_thread = _sealed_thread, threading.get_ident()
    try:
        yield
    finally:
        _sealed_thread = outer


# ---------- dünyalar (hepsi avantajsız; `edge` yalnız son denemeye yıllık avantaj ekler) ----------

def as_trials(table: np.ndarray, starts: np.ndarray | None = None) -> list[Timing]:
    """Hafta × deneme tablosu → aile; `starts`: denemenin ilk haftası (öncesi yok sayılır)."""
    starts = np.zeros(table.shape[1], dtype=int) if starts is None else starts
    return [(int(start), table[start:, column].astype(np.float32)) for column, start in enumerate(starts)]


def equal_length(weeks: int, count: int, edge: float = 0.0) -> World:
    return mixed_lengths(0, weeks, count, weeks, edge)


def mixed_lengths(short: int, short_weeks: int, long: int, long_weeks: int, edge: float = 0.0) -> World:
    """Kısa ve uzun denemeler aynı son haftada biter."""
    def world(rng: np.random.Generator) -> list[Timing]:
        table = WEEKLY * rng.standard_normal((long_weeks, short + long))
        table[:, -1] += edge / 52
        return as_trials(table, np.array([long_weeks - short_weeks] * short + [0] * long))
    return world


def rarely_active(weeks: int, active: float) -> World:
    """Haftaların yaklaşık `active` tanesinde piyasada olan tek deneme: öbür haftaların kalan getirisi sıfıra yakındır."""
    def world(rng: np.random.Generator) -> list[Timing]:
        market = 0.022 * rng.standard_t(5, weeks) / math.sqrt(5 / 3)
        inside = np.zeros(weeks)
        enters = rng.random(weeks) < active / 2 / weeks  # her giriş ortalama iki hafta sürer
        for week in np.flatnonzero(enters):
            inside[week:week + rng.geometric(0.5)] = 1
        own, spread = inside * market, market - market.mean()
        rest = own - (spread @ own) / (spread @ spread) * market
        return as_trials(rest[:, None]) if inside.any() else []
    return world


def skewed(weeks: int, count: int, loss_chance: float) -> World:
    """Çoğu hafta küçük kazanç, seyrek büyük kayıp; beklenen getiri sıfır."""
    def world(rng: np.random.Generator) -> list[Timing]:
        lost = rng.random((weeks, count)) < loss_chance
        return as_trials(np.where(lost, -(1 - loss_chance) / loss_chance, 1.0) * 0.002
                         + 0.004 * rng.standard_normal((weeks, count)))
    return world


# ---------- hesap ve sayım ----------

def first_method(trials: list[Timing], n_boot: int = N_BOOT, block: int = BLOCK_WEEKS, seed: int = 0) -> np.ndarray:
    """G-885'in donmuş hesabı (01.01.2027'ye kadarki `chance_p_values`): laboratuvarın hatalı hesabı yakaladığını
    göstermek için durur. Farklı süreli ailede ve az işlemli tek denemede fazla geçirir."""
    first = min(start for start, _ in trials)
    weeks = max(start + len(values) for start, values in trials) - first
    def block_sums(cells: np.ndarray) -> np.ndarray:
        return sum(np.roll(cells, -shift, axis=0) for shift in range(block))

    table = np.full((weeks, len(trials)), np.nan, dtype=np.float32)
    for column, (start, values) in enumerate(trials):
        table[start - first:start - first + len(values), column] = values
    blocks = -(-weeks // block)
    cells = np.random.default_rng(seed).integers(0, weeks, size=(n_boot, blocks)) + np.arange(n_boot)[:, None] * weeks
    picked = np.bincount(cells.ravel(), minlength=n_boot * weeks).reshape(n_boot, weeks).astype(np.float32)
    known = ~np.isnan(table)
    mean = np.nanmean(table, axis=0, dtype=np.float64)
    sums = block_sums(np.where(known, table - mean, 0).astype(np.float32))
    counts = np.maximum(picked @ block_sums(known.astype(np.float32)), 1)
    totals = picked @ sums
    error = np.sqrt(blocks * (sums.astype(np.float64) ** 2).mean(axis=0)) / known.sum(axis=0)
    spread = np.maximum(picked @ sums ** 2 - totals ** 2 / blocks, 0)
    null = (totals / counts / np.maximum(np.sqrt(spread) / counts, MIN_ERROR_SHARE * error)).astype(np.float32)
    score = mean / error
    order = np.argsort(-score, kind="stable")
    best = np.maximum.accumulate(null[:, order][:, ::-1], axis=1)[:, ::-1]
    result = np.empty(len(trials))
    result[order] = np.maximum.accumulate((1 + (best >= score[order]).sum(axis=0)) / (n_boot + 1))
    return result


def false_passes(method: Method, world: World, worlds: int, base: int = DEVELOPMENT) -> int:
    """En az bir denemenin geçtiği dünya sayısı (avantajsız dünyada hepsi yanlıştır)."""
    return _count(method, world, worlds, base, lambda p: p.min() <= ALPHA)


def times_found(method: Method, world: World, worlds: int, base: int = DEVELOPMENT) -> int:
    """Avantajın gömüldüğü son denemenin geçtiği dünya sayısı."""
    return _count(method, world, worlds, base, lambda p: p[-1] <= ALPHA)


def _count(method: Method, world: World, worlds: int, base: int, passed: Callable[[np.ndarray], bool]) -> int:
    total = 0
    with sealed():
        for number in range(worlds):
            trials = world(np.random.default_rng(base + number))
            total += bool(trials) and bool(passed(method(trials)))
    return total


def most_allowed(worlds: int, rate: float = ALPHA) -> int:
    """Oran `rate` iken beklenen sayının 4 standart sapma üstü: doğru hesap bu sınırı 30.000'de bir aşar."""
    return math.floor(worlds * rate + 4 * math.sqrt(worlds * rate * (1 - rate)))


def interval(count: int, worlds: int, z: float = 1.96) -> tuple[float, float]:
    """Sayılan payın %95 aralığı (Wilson)."""
    share, width = count / worlds, 1 + z * z / worlds
    centre = (share + z * z / (2 * worlds)) / width
    half = z * math.sqrt(share * (1 - share) / worlds + z * z / (4 * worlds * worlds)) / width
    return max(0.0, centre - half), min(1.0, centre + half)


WORLDS: dict[str, World] = {
    "tek deneme, 109 hafta": equal_length(109, 1),
    "60 deneme, 520 hafta": equal_length(520, 60),
    "30 kısa (60) + 30 uzun (900)": mixed_lengths(30, 60, 30, 900),
    "30 kısa (104) + 30 uzun (520)": mixed_lengths(30, 104, 30, 520),
    "tek deneme, 520 haftanın ~10'u aktif": rarely_active(520, 10),
    "60 çarpık deneme": skewed(520, 60, 0.03),
}


if __name__ == "__main__":
    size, seeds = int(sys.argv[1]), VALIDATION if sys.argv[2:] == ["dogrulama"] else DEVELOPMENT
    for name, chosen in WORLDS.items():
        for label, used in (("ilk hesap", first_method), ("program", chance_p_values)):
            wrong = false_passes(used, chosen, size, seeds)
            low, high = interval(wrong, size)
            print(f"{name} | {label}: {wrong / size:.1%} [{low:.1%}–{high:.1%}]", flush=True)
