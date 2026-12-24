"""Sharpe farkının anlamlılık testi (G-061).

Eşleştirilmiş dairesel blok önyükleme (paired circular block bootstrap) yöntemi ile
iki getiri serisinin Sharpe oranları arasındaki farkın istatistiksel anlamlılığını ölçer.
"""

from __future__ import annotations

import math
import numpy as np
import pandas as pd

from vela.metrics.year import days_per_year


def sharpe_diff_test(
    ret_a: pd.Series,
    ret_b: pd.Series,
    n_boot: int = 2000,
    block: int | None = None,
    seed: int | None = 0,
) -> dict:
    """İki getiri serisinin Sharpe oranları arasındaki fark için bootstrap testi.

    Args:
        ret_a: Birinci getiri serisi.
        ret_b: İkinci getiri serisi.
        n_boot: Önyükleme (bootstrap) örnekleme sayısı.
        block: Blok uzunluğu (None ise max(1, round(N^(1/3)))).
        seed: Rastgele sayı üreteci tohumu.

    Returns:
        dict: "diff", "p_value", "ci_low", "ci_high", "block" anahtarlarını içeren sonuç.
    """
    if len(ret_a) != len(ret_b):
        raise ValueError("Serilerin uzunlukları eşit olmalıdır.")
    if not ret_a.index.equals(ret_b.index):
        raise ValueError("Serilerin tarih indeksleri aynı olmalıdır.")
    if len(ret_a) < 30:
        raise ValueError("Seriler en az 30 günlük olmalıdır.")
    if ret_a.isna().any() or ret_b.isna().any():
        raise ValueError("Seriler NaN değer içeremez.")

    n = len(ret_a)
    used_block = block if block is not None else max(1, round(n ** (1 / 3)))

    std_a = float(ret_a.std(ddof=1))
    std_b = float(ret_b.std(ddof=1))

    if std_a == 0 or std_b == 0 or math.isnan(std_a) or math.isnan(std_b):
        return {
            "diff": float("nan"),
            "p_value": 1.0,
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "block": used_block,
        }

    mean_a = float(ret_a.mean())
    mean_b = float(ret_b.mean())
    sqrt_year = math.sqrt(days_per_year(ret_a.index))

    sharpe_a = sqrt_year * mean_a / std_a
    sharpe_b = sqrt_year * mean_b / std_b
    diff = float(sharpe_a - sharpe_b)

    rng = np.random.default_rng(seed)
    k_blocks = math.ceil(n / used_block)

    starts = rng.integers(0, n, size=(n_boot, k_blocks))
    # Her örneklem art arda (dairesel) bloklardan oluşur; son blok toplam n güne kırpılır. Günleri tek tek
    # kopyalamak yerine (n_boot × n'lik diziler: 20 yılda ~260 MB) blokların toplamı birikimli toplamdan alınır
    # (G-240): iş ve bellek blok sayısıyla büyür.
    lengths = np.full(k_blocks, used_block)
    lengths[-1] = n - used_block * (k_blocks - 1)
    ends = starts + lengths[None, :]

    def boot_stats(series: pd.Series, center: float) -> tuple[np.ndarray, np.ndarray]:
        values = series.to_numpy(dtype=float) - center  # ortalanmış değerlerde birikimli toplam hassas kalır
        doubled = np.concatenate([values, values])
        sums = np.concatenate([[0.0], np.cumsum(doubled)])
        squares = np.concatenate([[0.0], np.cumsum(doubled * doubled)])
        total = (sums[ends] - sums[starts]).sum(axis=1)
        total_sq = (squares[ends] - squares[starts]).sum(axis=1)
        variance = np.maximum(total_sq - total * total / n, 0.0) / (n - 1)
        # Tamamen düz örneklem (ör. hep nakitte): oynaklık tam 0'dır ve Sharpe tanımsız sayılır. Birikimli toplamın
        # yuvarlama gürültüsü bunu gizlemesin diye düzlük ayrıca, tam olarak denetlenir: blokların içinde değer
        # değişmiyor ve bütün bloklar aynı değerle başlıyor.
        changes = np.concatenate([[0], np.cumsum(doubled[1:] != doubled[:-1])])  # changes[i]: i. güne kadarki değişim
        firsts = doubled[starts]
        flat = ((changes[ends - 1] - changes[starts]).sum(axis=1) == 0) & (firsts == firsts[:, :1]).all(axis=1)
        return center + total / n, np.where(flat, 0.0, np.sqrt(variance))

    boot_means_a, boot_stds_a = boot_stats(ret_a, mean_a)
    boot_means_b, boot_stds_b = boot_stats(ret_b, mean_b)

    with np.errstate(divide="ignore", invalid="ignore"):
        boot_sharpes_a = np.where(boot_stds_a > 0, sqrt_year * boot_means_a / boot_stds_a, np.nan)
        boot_sharpes_b = np.where(boot_stds_b > 0, sqrt_year * boot_means_b / boot_stds_b, np.nan)

    boot_diffs = boot_sharpes_a - boot_sharpes_b

    valid_mask = ~np.isnan(boot_diffs)
    if not np.any(valid_mask):
        return {
            "diff": diff,
            "p_value": 1.0,
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "block": used_block,
        }

    valid_diffs = boot_diffs[valid_mask]
    centered = valid_diffs - diff
    p_val = float(np.mean(np.abs(centered) >= np.abs(diff)))
    ci_low = float(np.percentile(valid_diffs, 2.5))
    ci_high = float(np.percentile(valid_diffs, 97.5))

    return {
        "diff": diff,
        "p_value": p_val,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "block": used_block,
    }


def sharpe_excess_test(returns: pd.Series, base_returns: pd.Series, n_boot: int = 2000, seed: int | None = 0) -> dict:
    """Getirinin `base_returns`'ün (ör. mevduat faizi) üstündeki fazla getirisinin Sharpe'ı ve 0'a göre anlamlılığı.

    Neredeyse oynamayan bir seriyle (mevduat) `sharpe_diff_test` anlamsızdır: o serinin ham Sharpe'ı 15–20 çıkar.
    Bunun yerine fazla getiri x = getiri - taban test edilir. x ile -x'in Sharpe farkı tam 2·Sharpe(x)'tir ve
    önyükleme örneklemlerinde de aynı ilişki kesin tutar; bu yüzden fark ve aralık ikiye bölünür, p değeri aynıdır.
    """
    excess = (returns - base_returns.reindex(returns.index)).astype(float)
    test = sharpe_diff_test(excess, -excess, n_boot=n_boot, seed=seed)
    return {**test, "diff": test["diff"] / 2, "ci_low": test["ci_low"] / 2, "ci_high": test["ci_high"] / 2}
