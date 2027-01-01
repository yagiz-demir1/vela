"""Çok stratejili portföy: birden çok strateji aynı hesapta, ortak sermayeyle (07.12, Yağız isteği).

Her strateji bir "kol"dur: kendi sembollerinde (bir liste ya da tek sembol) pozisyon üretir ve sermayenin kendine
ayrılan payını (eşit ya da verilen ağırlık) kullanır. Kolun içinde pay, toplu testteki gibi o gün fiyatı olan
sembollere eşit bölünür. Hesaptaki ağırlık = Σ pay × kolun ağırlığı; iki kol aynı sembolde pozisyon alırsa hesapta
tek pozisyon olur (biri alıp öteki satarsa işlem ve maliyet olmaz). Paylar her gün korunur (günlük yeniden dengeleme, maliyetli: G-2129).

Korelasyon: kolların günlük getirileri arasındaki Pearson korelasyonu. Yüksek korelasyon kolların aynı günlerde
birlikte kazanıp kaybettiğini gösterir; nedensellik değildir (HEDEF.md, ilke 7).
"""

import numpy as np
import pandas as pd

from vela.research.evaluate import portfolio_weights

HIGH_CORRELATION = 0.7  # bu ve üstü: "çok benzer"
MEDIUM_CORRELATION = 0.4  # bu ve üstü: "benzer"
MIN_COMMON_DAYS = 60  # korelasyon için en az ortak gün


def normalize_allocation(raw: dict[str, float | None]) -> dict[str, float]:
    """Kolların sermaye payları (toplamı 1). Hiçbiri verilmezse eşit; biri verildiyse hepsi verilmeli."""
    if not raw:
        raise ValueError("En az bir strateji gerekli.")
    given = [value for value in raw.values() if value is not None]
    if not given:
        return {name: 1.0 / len(raw) for name in raw}
    if len(given) != len(raw):
        raise ValueError("Ağırlık ya her stratejiye verilir ya hiçbirine.")
    if any(value <= 0 for value in given):
        raise ValueError("Ağırlıklar pozitif olmalı.")
    total = float(sum(given))
    return {name: float(value) / total for name, value in raw.items()}


def sleeve_weights(closes: pd.DataFrame, positions: dict[str, pd.Series]) -> pd.DataFrame:
    """Bir kolun hesaptaki ağırlıkları (kolun bütün sermayesi = 1): pozisyon / kolun o gün fiyatı olan sembol sayısı.

    `closes` bütün hesabın hizalanmış kapanışlarıdır; kolun sembolü olmayan sütunlar 0 döner.
    """
    own = [symbol for symbol in closes.columns if symbol in positions]
    weights = portfolio_weights(closes[own], {symbol: positions[symbol] for symbol in own})
    return weights.reindex(columns=closes.columns, fill_value=0.0)


def combine_weights(sleeves: dict[str, pd.DataFrame], allocation: dict[str, float]) -> pd.DataFrame:
    """Hesabın ağırlıkları: Σ pay × kolun ağırlıkları (aynı sembol tek pozisyonda netleşir)."""
    names = list(sleeves)
    combined = sleeves[names[0]] * allocation[names[0]]
    for name in names[1:]:
        combined = combined.add(sleeves[name] * allocation[name], fill_value=0.0)
    return combined.fillna(0.0)


def return_correlation(returns: pd.DataFrame, min_days: int = MIN_COMMON_DAYS) -> pd.DataFrame:
    """Kolların günlük getirileri arasındaki korelasyon. Hiç oynamayan kolda ya da ortak gün azsa NaN."""
    return returns.corr(method="pearson", min_periods=min_days)


def similar_pairs(corr: pd.DataFrame, high: float = HIGH_CORRELATION, medium: float = MEDIUM_CORRELATION) -> list[dict]:
    """Birbirine benzeyen kol çiftleri (korelasyon ≥ medium), en benzer önce. level: "yuksek" ya da "orta"."""
    names = list(corr.columns)
    pairs = []
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            value = corr.loc[first, second]
            if value is None or not np.isfinite(value) or value < medium:
                continue
            pairs.append({"a": first, "b": second, "correlation": float(value),
                          "level": "yuksek" if value >= high else "orta"})
    return sorted(pairs, key=lambda pair: -pair["correlation"])
