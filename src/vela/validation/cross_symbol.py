"""Çapraz test özeti (G-540, G-2141): bir strateji başka sembollerde de al-tut'u yeniyor mu?

Bir sembolde (ya da bir evrende) bulunan fikir şansla oraya uymuş olabilir. Aynı kod başka listelerde çalışır. İki şart vardır:

1. Ortak getiri: sembollerin aynı riskteki al-tut'un üstünde kalan haftalık getirileri (`luck.timing_returns`) toplanıp tek
   seri olur ve tek bir şans testine girer. Aynı piyasadaki semboller birlikte hareket eder; 100 banka hissesi 100 ayrı
   kanıt değildir. Ortak seri bu benzerliği kendiliğinden taşır, ayrıca düzeltme gerekmez.
2. Yaygınlık: sembollerin en az `MIN_SHARE` kadarında yıllık fark artıda olmalı; yoksa birkaç sembol bütün listeyi geçirirdi.

Önceden al-tut'u (ham Sharpe ile) yenen sembollerin payına bakılıyordu. O ölçü piyasa yükselirken becerisiz stratejiyi de
geride gösteriyor, semboller benzeştikçe (ortalama korelasyon 0,22'nin üstünde) hiçbir stratejiyi geçirmiyordu.

Fikrin bulunduğu semboller (keşif evreni) sayıma girmez: strateji onlara zaten uydurulmuştu; ayrıca gösterilir.
"""

import math

import numpy as np

from vela.validation.luck import ALPHA, FINAL_N_BOOT, Timing, annual_edge, chance_p_values

MIN_SYMBOLS = 5  # daha azında hüküm verilmez
MIN_SHARE = 0.6  # yıllık farkı artıda olan sembollerin en az payı


def beats(sharpe: float | None, bench_sharpe: float | None) -> bool:
    """Strateji al-tut'u yendi mi (Sharpe ya da getiri); yuvarlama artığı kadar fark eşitliktir (G-1160, G-1366)."""
    return sharpe is not None and bench_sharpe is not None and sharpe > bench_sharpe and not _tied(sharpe, bench_sharpe)


def _tied(sharpe: float, bench_sharpe: float) -> bool:
    return math.isclose(sharpe, bench_sharpe, rel_tol=1e-9, abs_tol=1e-9)


def pooled(timings: list[Timing], count: int) -> Timing:
    """Sembollerin haftalık getirileri tek seride. Her hafta bütün sembollerin sayısına (`count`) bölünür: az sembolün verisi olan eski
    yıllar, o kadar az ağırlık taşır. Hiçbirinin verisi olmayan hafta NaN kalır."""
    first = min(start for start, _ in timings)
    weeks = max(start + len(values) for start, values in timings) - first
    total, known = np.zeros(weeks), np.zeros(weeks, dtype=bool)
    for start, values in timings:
        part = slice(start - first, start - first + len(values))
        total[part] += np.nan_to_num(values)
        known[part] |= ~np.isnan(values)
    return first, np.where(known, total / count, np.nan)


def _p(timing: Timing) -> float:
    return float(chance_p_values([timing], n_boot=FINAL_N_BOOT)[0])


def summarize(rows: list[dict], timings: dict[str, Timing], discovery: set[str] | frozenset = frozenset()) -> dict:
    """Toplu test satırlarından çapraz test özeti.

    rows: `batch_api.symbol_row` satırları (`edge`: aynı riskteki al-tut'a göre yıllık fark, ölçülemediyse None); timings:
    sembol → haftalık kalan getiri (al-tut'tan ayrışmayan sembolde sıfır); discovery: fikrin bulunduğu semboller.
    Hüküm: `az` (5'ten az sembol), `yayiliyor` (iki şart da tamam), `geride` (ortak getiri anlamlı biçimde eksi ve sembollerin
    çoğu geride), `karisik` (ötekiler)."""
    # Hemen batan stratejinin Sharpe'ı hesaplanamaz ama kaybı ölçülmüştür: satır sayımdan düşmez (G-2241)
    usable = [row for row in rows if row.get("edge") is not None and (row.get("sharpe") is not None or row.get("total_return") == -1.0)]
    found = [row for row in usable if row["symbol"] in discovery]
    tested = [row for row in usable if row["symbol"] not in discovery]
    n = len(tested)
    beat = sum(1 for row in tested if row["edge"] > 0)
    with_return = [row for row in tested if row.get("total_return") is not None
                   and row.get("bench_total_return") is not None]
    diffs = [row["total_return"] - row["bench_total_return"] for row in with_return]
    share = beat / n if n else None

    measured = [timings[row["symbol"]] for row in tested if row["symbol"] in timings]
    pool = pooled(measured, n) if measured else None
    chance = _p(pool) if measured else None

    if n < MIN_SYMBOLS:
        verdict = "az"
    elif chance is not None and chance <= ALPHA and share >= MIN_SHARE:
        verdict = "yayiliyor"
    elif chance is not None and 2 * sum(row["edge"] < 0 for row in tested) > n and _p((pool[0], -pool[1])) <= ALPHA:
        verdict = "geride"
    else:
        verdict = "karisik"
    return {
        "tested": n,
        "skipped": len(rows) - len(usable),
        "beat": beat,
        "share": share,
        "beat_return": sum(1 for row in with_return if beats(row["total_return"], row["bench_total_return"])),
        "tested_return": len(with_return),
        "median_excess_return": float(np.median(diffs)) if diffs else None,
        "edge": annual_edge(pool) if measured else None,
        "chance": chance,
        "verdict": verdict,
        "discovery": {"tested": len(found), "beat": sum(1 for row in found if row["edge"] > 0)},
    }
