"""Çapraz test özeti (G-540, Yağız 12.12): bir strateji başka sembollerde de al-tut'u yeniyor mu?

Bir sembolde (ya da bir evrende) bulunan fikir şansla oraya uymuş olabilir. Aynı kodu başka listelerde çalıştırıp
kaç sembolde al-tut'u yendiğini sayarız. Yenme ölçüsü toplu testle aynıdır: strateji Sharpe'ı al-tut Sharpe'ından büyük.

Şans hesabı: fikir hiçbir şey bilmiyorsa her sembolde yenme olasılığı yaklaşık yarı yarıyadır (tek yönlü binom;
etkin sayı kesirli olduğu için süreklilik düzeltmeli normal yaklaşımla, düz hesap tam binomla).
Ama aynı piyasadaki semboller birlikte hareket eder; 100 banka hissesi 100 bağımsız deneme değildir. Bu yüzden
deneme sayısı, sembollerin günlük fazla getirilerinin (strateji − al-tut) ortalama korelasyonuyla küçültülür:
etkin sayı = n / (1 + (n − 1) · ρ) (ρ < 0 ise 0 sayılır). Bu bir yaklaşımdır: yenme sayısının gerçek bağımlılığı
farklı olabilir, ama düz hesaptan (her sembol bağımsız) çok daha dürüsttür.

Fikrin bulunduğu semboller (keşif evreni) sayıma girmez: strateji onlara zaten uydurulmuştu; ayrıca gösterilir.
"""

import math

import numpy as np
import pandas as pd

MIN_SYMBOLS = 5  # daha azında hüküm verilmez
MIN_OVERLAP = 60  # iki sembolün korelasyonu için en az ortak gün
ALPHA = 0.05


def beats(sharpe: float | None, bench_sharpe: float | None) -> bool:
    """Strateji al-tut'u yendi mi (Sharpe ya da getiri); yuvarlama artığı kadar fark eşitliktir (G-1160, G-1366)."""
    return sharpe is not None and bench_sharpe is not None and sharpe > bench_sharpe and not _tied(sharpe, bench_sharpe)


def _tied(sharpe: float, bench_sharpe: float) -> bool:
    return math.isclose(sharpe, bench_sharpe, rel_tol=1e-9, abs_tol=1e-9)


def binomial_tail(k: int, n: int, upper: bool = True) -> float:
    """p = 0,5 ile n denemede en az k (upper) ya da en çok k başarı olasılığı."""
    if n <= 0:
        return 1.0
    k = max(0, min(k, n))
    ks = range(k, n + 1) if upper else range(0, k + 1)
    return float(min(1.0, sum(math.comb(n, i) for i in ks) / 2 ** n))


def effective_count(excess: pd.DataFrame, n: int | None = None) -> tuple[float, float | None]:
    """Sembollerin günlük fazla getirilerinden (sütun = sembol) etkin bağımsız deneme sayısı ve ortalama korelasyon.

    ρ sadece en az 60 günü olan sütunlardan ölçülür; küçültme bütün test edilen sayıya (n, verilmezse sütun sayısı)
    uygulanır: kısa geçmişli semboller sayıyı ayrıca düşürmez.
    """
    total = excess.shape[1] if n is None else n
    excess = excess.loc[:, excess.notna().sum() >= MIN_OVERLAP]
    if excess.shape[1] < 2:
        return float(total), None
    corr = excess.corr(min_periods=MIN_OVERLAP).to_numpy()
    values = corr[np.triu_indices(excess.shape[1], 1)]
    values = values[np.isfinite(values)]
    if not len(values):
        return float(n), None
    rho = float(values.mean())
    return float(total / (1 + (total - 1) * max(rho, 0.0))), rho


def approximate_tail(k: float, n: float, upper: bool = True) -> float:
    """Kesirli n ve k için p = 0,5 binom kuyruğunun süreklilik düzeltmeli normal yaklaşımı (yuvarlama sıçraması yok)."""
    if n <= 0:
        return 1.0
    z = ((k - 0.5) - n / 2) / math.sqrt(n / 4) if upper else ((k + 0.5) - n / 2) / math.sqrt(n / 4)
    below = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return float(min(1.0, max(0.0, 1 - below if upper else below)))


def summarize(rows: list[dict], excess: pd.DataFrame | None = None, discovery: set[str] | frozenset = frozenset()
              ) -> dict:
    """Toplu test satırlarından çapraz test özeti.

    rows: `batch_api.symbol_row` satırları; excess: sembol başına günlük fazla getiri (korelasyon için);
    discovery: fikrin bulunduğu semboller (sayıma girmez).
    Hüküm: `az` (5'ten az sembol), `yayiliyor` (yarıdan fazlasında yeniyor ve şansla açıklanamıyor), `geride`
    (yarıdan azında yeniyor ve şansla açıklanamıyor), `karisik` (şanstan ayırt edilemiyor).
    Eşitlik (`tied`; strateji o sembolde al-tut'la aynı) ne yenme ne yenilmedir: şans hesabında yarım sayılır (G-1160).
    """
    usable = [row for row in rows if row.get("sharpe") is not None and row.get("bench_sharpe") is not None]
    found = [row for row in usable if row["symbol"] in discovery]
    tested = [row for row in usable if row["symbol"] not in discovery]
    n = len(tested)
    beat = sum(1 for row in tested if beats(row["sharpe"], row["bench_sharpe"]))
    tied = sum(1 for row in tested if _tied(row["sharpe"], row["bench_sharpe"]))
    with_return = [row for row in tested if row.get("total_return") is not None
                   and row.get("bench_total_return") is not None]
    beat_return = sum(1 for row in with_return if beats(row["total_return"], row["bench_total_return"]))
    diffs = [row["total_return"] - row["bench_total_return"] for row in with_return]
    sharpe_diffs = [row["sharpe"] - row["bench_sharpe"] for row in tested]

    names = [row["symbol"] for row in tested]
    if excess is not None and n >= 2:
        effective, rho = effective_count(excess.reindex(columns=[s for s in names if s in excess.columns]), n)
    else:
        effective, rho = float(n), None
    share = beat / n if n else None
    middle = (beat + tied / 2) / n if n else None  # eşitlikler yarı yarıya
    upper = middle is None or middle >= 0.5
    plain = binomial_tail(beat + (tied // 2 if upper else (tied + 1) // 2), n, upper) if n else None
    chance = approximate_tail(middle * effective, effective, upper) if n else None

    if n < MIN_SYMBOLS:
        verdict = "az"
    elif chance is not None and chance < ALPHA and middle > 0.5:
        verdict = "yayiliyor"
    elif chance is not None and chance < ALPHA and middle < 0.5:
        verdict = "geride"
    else:
        verdict = "karisik"
    return {
        "tested": n,
        "skipped": len(rows) - len(usable),
        "beat": beat,
        "tied": tied,
        "beat_return": beat_return,
        "tested_return": len(with_return),
        "share": share,
        "median_excess_return": float(np.median(diffs)) if diffs else None,
        "median_sharpe_diff": float(np.median(sharpe_diffs)) if sharpe_diffs else None,
        "correlation": rho,
        "effective_n": effective if n else None,
        "chance_plain": plain,
        "chance": chance,
        "verdict": verdict,
        "discovery": {"tested": len(found), "beat": sum(1 for row in found if beats(row["sharpe"], row["bench_sharpe"]))},
    }
