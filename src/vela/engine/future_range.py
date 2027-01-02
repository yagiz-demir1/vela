"""Sepetin olası sonuç aralığı (G-2330): Uzun Vade → Gelecek. Tek sayılık tahmin değildir, sabit büyüme varsaymaz.

Her yol, sepetin kendi aylık getirilerinden 12 aylık parçalar çekilerek kurulur (kötü aylar yan yana kalır). Geçmişin
ortalaması olduğu gibi sürmez; üç düzeltme vardır:
1. Ortalama getiri, oynaklığa göre beklenen uzun dönem getirisine doğru çekilir: geçmiş ne kadar kısa ve oynaksa o kadar çok.
2. Ortalamanın yanılma payı her yola ayrı eklenir (Student t).
3. Faiz düzeyi gibi geçmişten görülmeyen kaymalar için yılda 1 puanlık belirsizlik eklenir.

Sayıların kaynağı ve geçmişteki sınaması: `notlar/2027-01-02-g2330-gelecek.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MONTHS = 12
MIN_MONTHS = 60  # bundan kısa geçmişte aralık hesaplanmaz
PATHS = 4000
SAFE_RETURN, RETURN_PER_RISK = 0.02, 0.3  # beklenen yıllık getiri = %2 + 0,3 × oynaklık
TRUST = 0.03  # bu beklentinin kendi yanılma payı, yıllık
DRIFT = 0.01  # geçmişten görülmeyen kayma, yıllık
INFLATION = 0.02  # avro ve dolar merkez bankalarının hedefi; yalnız "bugünün parasıyla" yazısında
LOW_VOLATILITY = 0.06  # altında (yalnız tahvil gibi) aralık geçmişte sık aşıldı: ekranda uyarı çıkar
LEVELS = (0.05, 0.25, 0.5, 0.75, 0.95)


@dataclass(frozen=True)
class Outlook:
    """`bands`: ay (0 = bugün) × `LEVELS`; `paid`: o aya kadar yatırılan; `final`: her yolun son değeri."""

    bands: np.ndarray
    paid: np.ndarray
    final: np.ndarray
    volatility: float
    months: int  # geçmişin ay sayısı

    def reach(self, target: float) -> float:
        return float((self.final >= target).mean())

    def below_paid(self) -> float:
        return float((self.final < self.paid[-1]).mean())


def whole_months(index: pd.Series) -> np.ndarray:
    """Günlük eğriden tam ayların getirileri; yarım kalan ilk ve son ay sayılmaz."""
    last = index.index[-1]
    monthly = index.resample("ME").last()
    if (last + pd.offsets.BDay(1)).month == last.month:
        monthly = monthly.iloc[:-1]
    return monthly.pct_change(fill_method=None).dropna().to_numpy()


def expected_shift(returns: np.ndarray, draws: np.random.Generator, paths: int) -> np.ndarray:
    """Yol başına aylık getiriye eklenen sayı: beklentiye çekme, yanılma payı ve kayma."""
    spread = returns.std(ddof=1)
    error = spread / np.sqrt(len(returns))
    trust = TRUST / MONTHS
    own = trust ** 2 / (trust ** 2 + error ** 2)  # sepetin kendi ortalamasının ağırlığı
    expected = (SAFE_RETURN + RETURN_PER_RISK * spread * np.sqrt(MONTHS)) / MONTHS
    centre = own * returns.mean() + (1 - own) * expected - returns.mean()
    tails = draws.standard_t(max(3, len(returns) // MONTHS - 1), paths)
    return centre + np.sqrt(own) * error * tails + DRIFT / MONTHS * draws.standard_normal(paths)


def outlook(returns: np.ndarray, *, initial: float, monthly: float, years: int, cost: float = 0.0, paths: int = PATHS) -> Outlook:
    """`returns`: aylık getiriler. Aylık para her ayın başında girer; `cost` her ödemeden düşen alım maliyeti (oran).

    Rastgele sayılar sabit tohumludur: aynı sepet ve ayar her açılışta aynı sonucu verir."""
    if initial < 0 or monthly < 0 or initial + monthly <= 0:
        raise ValueError("Başlangıç parası ya da aylık para 0'dan büyük olmalı.")
    returns = np.asarray(returns, dtype=float)
    if len(returns) < MIN_MONTHS:
        raise ValueError(f"Gelecek hesabı en az {MIN_MONTHS // MONTHS} yıllık ortak geçmiş ister.")
    draws = np.random.default_rng(2330)
    starts = draws.integers(0, len(returns), (paths, years))
    picked = returns[(starts[:, :, None] + np.arange(MONTHS)) % len(returns)].reshape(paths, -1)
    steps = np.maximum(picked + expected_shift(returns, draws, paths)[:, None], -0.95)
    value = np.full(paths, initial * (1 - cost))
    bands = [np.full(len(LEVELS), value[0])]
    for month in range(steps.shape[1]):
        value = (value + monthly * (1 - cost)) * (1 + steps[:, month])
        bands.append(np.quantile(value, LEVELS))
    paid = initial + monthly * np.arange(steps.shape[1] + 1)
    return Outlook(np.array(bands), paid, value, float(returns.std(ddof=1) * np.sqrt(MONTHS)), len(returns))
