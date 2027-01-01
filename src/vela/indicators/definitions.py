"""Göstergenin tanımı ve kaydı (G-2244): hiçbir gösterge modülünü yüklemez, bu yüzden göstergeler buradan alabilir.

`vela.indicators.registry` bunların üstüne yerleşik göstergeleri yükler.
"""

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class IndicatorDef:
    """Kayıtlı bir göstergenin tanımı.

    func(prices: DataFrame, **params) -> DataFrame | Series
    param_specs: G-038 biçiminde parametre tanımları.
    outputs: göstergenin ürettiği sütun adları listesi.
    display: "fiyat" (fiyat grafiği üstüne) veya "panel" (alt panel).
    levels: panelde çizilecek sabit yatay seviye çizgileri.
    title: göstergenin okunaklı Türkçe başlığı.
    """

    name: str
    func: Callable[..., Any]
    param_specs: dict[str, dict[str, Any]] = field(default_factory=dict)
    outputs: list[str] = field(default_factory=list)
    display: str = "fiyat"
    levels: tuple[float, ...] = ()
    title: str = ""


_REGISTRY: dict[str, IndicatorDef] = {}


def register(defn: IndicatorDef) -> IndicatorDef:
    """Göstergeyi kaydeder; aynı ad ikinci kez kaydedilirse ValueError."""
    if defn.name in _REGISTRY:
        raise ValueError(f"Bu adla kayıtlı bir gösterge zaten var: {defn.name}")
    _REGISTRY[defn.name] = defn
    return defn
