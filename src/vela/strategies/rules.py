"""Kural kurucu: göstergelerden giriş ve çıkış kuralıyla özel strateji (G-042, G-064).

Bir kural "sol taraf, işlem, sağ taraf" biçimindedir; örnek: "rsi(14) < 30" ya da
"close crosses_above sma(50)". Giriş kuralı doğru olduğu gün pozisyon 1, çıkış kuralı doğru
olduğu gün 0 olur; arada önceki pozisyon korunur (G-013'teki threshold_positions mantığı).
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


from vela.indicators import registry as indicator_registry
from vela.indicators.external_series import COMPANIONS, SMOOTHED_SERIES, refuse_smoothed, refuse_without_loader


def indicator_names() -> list[str]:
    """Kural kurucuda seçilebilen adlar: "close" + kayıttaki göstergeler (o anda yüklü eklentiler dahil);
    strateji testinde yasak seriler (G-1030) ve başka sembolleri okuyanlar (G-1500) hariç."""
    hidden = {"close", *SMOOTHED_SERIES, *COMPANIONS}
    return ["close"] + [name for name in indicator_registry.names() if name not in hidden]


# İçe aktarma anındaki liste (yerleşik göstergeler). Sonradan yüklenen eklentiler için indicator_names().
INDICATOR_NAMES = indicator_names()


@dataclass
class IndicatorSpec:
    """Bir fiyat ya da gösterge serisinin tanımı: adı, parametreleri ve (çok sütunluysa) sütunu."""

    name: str
    params: dict = field(default_factory=dict)
    column: str | None = None


@dataclass
class Rule:
    """Giriş ya da çıkış kuralı: left op right (right bir gösterge ya da sayı)."""

    left: IndicatorSpec
    op: str
    right: "IndicatorSpec | float"


def indicator_series(prices: pd.DataFrame, spec: IndicatorSpec) -> pd.Series:
    """Tanıma göre fiyat ya da gösterge serisini hesaplar (G-064)."""
    if spec.name == "close":
        return prices["close"]
    defn = indicator_registry.get(spec.name)
    frame = indicator_registry.compute(spec.name, prices, **spec.params)
    return frame[spec.column if spec.column is not None else defn.outputs[0]]


def rule_signal(prices: pd.DataFrame, rule: Rule) -> pd.Series:
    """Kuralın her gün doğru (True) ya da yanlış (False) olduğunu döndürür; gösterge NaN ise False."""
    for side in (rule.left, rule.right):
        if isinstance(side, IndicatorSpec):
            refuse_smoothed(side.name)
            refuse_without_loader(side.name)
    left = indicator_series(prices, rule.left)
    if isinstance(rule.right, IndicatorSpec):
        right = indicator_series(prices, rule.right)
    else:
        right = pd.Series(float(rule.right), index=prices.index)

    if rule.op == ">":
        result = left > right
    elif rule.op == "<":
        result = left < right
    elif rule.op == "crosses_above":
        result = (left.shift(1) <= right.shift(1)) & (left > right)
    elif rule.op == "crosses_below":
        result = (left.shift(1) >= right.shift(1)) & (left < right)
    else:
        raise ValueError(f"Bilinmeyen işlem: {rule.op}")
    return result.fillna(False).astype(bool)


def rule_positions(prices: pd.DataFrame, entry: Rule, exit: Rule) -> pd.Series:
    """Giriş kuralı doğru olunca 1, çıkış kuralı doğru olunca 0; arada önceki pozisyon korunur."""
    entry_signal = rule_signal(prices, entry).to_numpy()
    exit_signal = rule_signal(prices, exit).to_numpy()
    # Giriş günü 1, (giriş yoksa) çıkış günü 0, diğer günler önceki pozisyon: olayları yazıp ileri doldurmak
    # eski gün gün döngüyle aynı sonucu verir (giriş öncelikli; başlangıç 0).
    events = np.where(entry_signal, 1.0, np.where(exit_signal, 0.0, np.nan))
    positions = pd.Series(events, index=prices.index).ffill().fillna(0.0).astype(int)
    return positions


