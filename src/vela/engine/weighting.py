"""Uzun Vade sepetinde pay hesaplayan yöntemler (G-2332): Risk Parity, Mean-Variance, Black-Litterman.

Hepsi yalnız alım yapar (pay eksi olmaz, toplam 1). Birlikte hareket son üç yılın haftalık getirilerindendir; korelasyonlar
%10 küçültülür, çünkü az veriyle ölçülen uç değerler sonradan genelde ortaya döner.
- **Risk Parity:** her varlık toplam oynaklığa eşit pay verir. Getiri tahmini kullanmaz.
- **Mean-Variance:** beklenen getiri − riskin cezası en büyük olan paylar. Beklenen getiri, geçmiş ortalamanın uzun dönem
  beklentisine çekilmiş halidir (`future_range` ile aynı kural); tek varlık en çok `cap_of` kadar olur.
- **Black-Litterman:** eldeki paylardan başlar: bu paylar hangi getirileri varsayıyorsa o bulunur, kullanıcının görüşü
  güveni kadar eklenir, paylar yeniden hesaplanır. Görüş yoksa eldeki paylar değişmez.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.engine import future_range
from vela.engine.factor import rebalance_days, run_rebalanced
from vela.engine.long_term import MIN_WEEKS, RISK_WEEKS, WEEKS, week_returns

RISK_AVERSION = 3.0  # Mean-Variance ve Black-Litterman'da riskin cezası; yazındaki olağan değer 2–4
SHRINK = 0.1
CONFIDENCE = {"az": 0.25, "orta": 0.5, "cok": 0.75}
VIEW_LIMIT = 0.5  # yıllık görüş en çok ±%50


def cap_of(count: int) -> float:
    """Mean-Variance'ta tek varlığın en büyük payı: %40; az varlıkta eşit payın bir buçuk katı."""
    return min(1.0, max(0.4, 1.5 / count))


def covariance(weekly: pd.DataFrame) -> np.ndarray:
    """Yıllık kovaryans, son `RISK_WEEKS` haftadan."""
    found = np.atleast_2d(np.cov(weekly.iloc[-RISK_WEEKS:].to_numpy(), rowvar=False)) * WEEKS
    return found * (1 - SHRINK) + np.diag(np.diag(found)) * SHRINK


def expected_returns(weekly: pd.DataFrame, matrix: np.ndarray) -> np.ndarray:
    """Yıllık beklenen getiriler: kendi ortalaması, yanılma payı büyüdükçe oynaklığa göre beklenen getiriye çekilir."""
    spread = np.sqrt(np.diag(matrix))
    error = spread / np.sqrt(len(weekly) / WEEKS)
    own = future_range.TRUST ** 2 / (future_range.TRUST ** 2 + error ** 2)
    expected = future_range.SAFE_RETURN + future_range.RETURN_PER_RISK * spread
    return own * weekly.mean().to_numpy() * WEEKS + (1 - own) * expected


def risk_parity(matrix: np.ndarray) -> np.ndarray:
    """Her varlığın toplam oynaklığa katkısı eşit olan paylar (sırayla çözüm; çözüm tektir)."""
    count = len(matrix)
    found = 1 / np.sqrt(np.diag(matrix))
    for _ in range(1000):
        before = found.copy()
        for i in range(count):
            rest = matrix[i] @ found - matrix[i, i] * found[i]
            found[i] = (-rest + np.sqrt(rest ** 2 + 4 * matrix[i, i] / count)) / (2 * matrix[i, i])
        if np.abs(found - before).max() < 1e-10 * found.max():
            break
    return found / found.sum()


def _onto_shares(values: np.ndarray, cap: float) -> np.ndarray:
    """En yakın geçerli paylar: her biri 0 ile `cap` arasında, toplamı 1."""
    low, high = values.min() - 1, values.max()
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if np.clip(values - middle, 0, cap).sum() > 1 else (low, middle)
    found = np.clip(values - high, 0, cap)
    return found / found.sum()


def best_shares(matrix: np.ndarray, returns: np.ndarray, cap: float = 1.0) -> np.ndarray:
    """`returns`·pay − ceza/2 × oynaklık² en büyük olan paylar (izdüşümlü gradyan, ivmeli)."""
    step = 1 / (RISK_AVERSION * np.linalg.eigvalsh(matrix)[-1])
    found = ahead = _onto_shares(np.full(len(matrix), 1 / len(matrix)), cap)
    momentum = 1.0
    for _ in range(1500):
        after = _onto_shares(ahead + step * (returns - RISK_AVERSION * matrix @ ahead), cap)
        following = (1 + np.sqrt(1 + 4 * momentum ** 2)) / 2
        ahead = after + (momentum - 1) / following * (after - found)
        done = np.abs(after - found).max() < 1e-7
        found, momentum = after, following
        if done:
            break
    return found


def with_views(matrix: np.ndarray, start: np.ndarray, views: dict[int, tuple[float, float]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Black-Litterman: (paylar, payların varsaydığı getiriler, görüşlerle düzeltilmiş getiriler), yıllık ve toplam.

    `views`: varlığın sırası → (beklenen yıllık getiri, güven 0–1). Güven g, tek görüşte getiriyi görüşe doğru g kadar taşır
    (Idzorek'in güven ölçüsü)."""
    implied = RISK_AVERSION * matrix @ start
    if not views:
        return start, implied + future_range.SAFE_RETURN, implied + future_range.SAFE_RETURN
    at = list(views)
    wanted = np.array([views[i][0] - future_range.SAFE_RETURN for i in at])
    trust = np.array([views[i][1] for i in at])
    chosen = matrix[np.ix_(at, at)]
    doubt = np.diag(np.diag(chosen) * (1 - trust) / trust)
    changed = implied + matrix[:, at] @ np.linalg.solve(chosen + doubt, wanted - implied[at])
    cap = max(cap_of(len(matrix)), float(start.max()))  # bir görüş bütün sepeti tek varlığa yığmasın
    return best_shares(matrix, changed, cap), implied + future_range.SAFE_RETURN, changed + future_range.SAFE_RETURN


def checked_covariance(weekly: pd.DataFrame) -> np.ndarray:
    """`covariance`; geçmiş kısaysa ya da bir fiyat hiç değişmiyorsa ValueError."""
    if len(weekly) < MIN_WEEKS:
        raise ValueError(f"Pay hesabı için ortak geçmiş kısa: en az {MIN_WEEKS} hafta gerekir.")
    matrix = covariance(weekly)
    if (np.diag(matrix) <= 0).any():
        raise ValueError("Fiyatı hiç değişmeyen varlıkla pay hesaplanamaz.")
    return matrix


def suggest(method: str, weekly: pd.DataFrame) -> np.ndarray:
    """Risk Parity (`risk`) ya da Mean-Variance (`ortalama`) payları; yalnız verilen haftaları bilir."""
    matrix = checked_covariance(weekly)
    return risk_parity(matrix) if method == "risk" else best_shares(matrix, expected_returns(weekly, matrix), cap_of(len(matrix)))


def tried_in_the_past(closes: pd.DataFrame, method: str, cost_bps: dict) -> dict[str, pd.Series] | None:
    """Yöntem ve eşit pay, geçmişte üç ayda bir yeniden hesaplanarak: her gün yalnız o güne kadarki fiyatlar bilinir.

    İlk hesap üç yıllık geçmişten sonradır; geriye üç yıldan az kalıyorsa None."""
    weekly = week_returns(closes)
    days = [day for day in rebalance_days(closes.index, "ceyrek") if (weekly.index < day).sum() >= RISK_WEEKS]
    if not days or (closes.index[-1] - days[0]).days < 3 * 365:
        return None
    plans = {method: [suggest(method, weekly[weekly.index < day]) for day in days],
             "esit": [np.full(closes.shape[1], 1 / closes.shape[1])] * len(days)}
    return {name: run_rebalanced(closes.loc[days[0]:], pd.DataFrame(plan, days, closes.columns), cost_bps)["equity"]
            for name, plan in plans.items()}
