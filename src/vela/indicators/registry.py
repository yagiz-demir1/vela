"""Gösterge kayıt sistemi ve eklentiler (G-064).

Bütün göstergeler tek bir kayıt sisteminde tanımlanır: adı, hesaplama fonksiyonu,
parametre tanımları, çıktı sütunları, grafik görünümü ve seviye çizgileri.
"""

from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from vela.plugins import import_submodules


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


def get(name: str) -> IndicatorDef:
    """Kayıtlı göstergeyi döndürür; yoksa ValueError."""
    if name not in _REGISTRY:
        raise ValueError(f"Bilinmeyen gösterge: {name}. Kayıtlı: {', '.join(names())}")
    return _REGISTRY[name]


def names() -> list[str]:
    """Kayıtlı gösterge adları (kayıt sırasıyla)."""
    return list(_REGISTRY)


# G-1437: fiyat kaynağı. Sadece kapanışa bakan göstergeler kapanış yerine bu fiyatlardan biriyle hesaplanabilir.
PRICE_SOURCES: dict[str, tuple[str, ...]] = {
    "open": ("open",), "high": ("high",), "low": ("low",), "hl2": ("high", "low"),
    "hlc3": ("high", "low", "close"), "ohlc4": ("open", "high", "low", "close"),
}
CLOSE_ONLY = frozenset((
    "sma", "ema", "wma", "hma", "dema", "tema", "kama", "alma", "zlema", "mcginley", "mavilim", "ott", "macd_dema",
    "rsi", "stoch_rsi", "macd", "roc", "momentum", "zscore", "ppo", "trix", "coppock", "crsi", "oscp", "pmo",
    "bollinger", "bollinger_b", "bollinger_width", "stddev", "linreg", "hv", "ulcer", "oto_trend",
    "oto_trend_kirilimi", "smma", "zarf", "ema_serit", "stc", "tsi", "kst", "cmo", "verimlilik", "dusus",
    "td_sayim", "clenow", "r_kare", "momentum_12_1", "super_smoother", "qqe", "laguerre_rsi", "dpo", "oynaklik_yuzdelik",
    "sharpe_kayan", "vidya", "elder_impulse", "ortalama_uzaklik", "seri",
))


def _with_source(name: str, prices: pd.DataFrame, source: str) -> pd.DataFrame:
    """Kapanış sütunu seçilen fiyatla değiştirilmiş mumlar."""
    if source not in PRICE_SOURCES:
        raise ValueError(f"Bilinmeyen fiyat kaynağı: {source}")
    if name not in CLOSE_ONLY:
        raise ValueError("Bu göstergede fiyat kaynağı seçilemez.")
    return prices.assign(close=prices[list(PRICE_SOURCES[source])].mean(axis=1, skipna=False))


def compute(name: str, prices: pd.DataFrame, price_source: str | None = None, **params) -> pd.DataFrame:
    """Kayıtlı göstergeyi hesaplar; varsayılan ve sınır kontrollerini yapar.

    price_source: kapanış yerine kullanılacak fiyat (G-1437, sadece grafik ayarı); boşsa kapanış.
    """
    defn = get(name)
    if price_source:
        prices = _with_source(name, prices, price_source)

    # Bilinmeyen parametre kontrolü
    for p_name in params:
        if p_name not in defn.param_specs:
            raise ValueError(f"Bilinmeyen parametre: {p_name}")

    # Varsayılan ve aralık kontrolleri
    final_params = {}
    for p_name, spec in defn.param_specs.items():
        val = params.get(p_name, spec.get("default"))
        if val is not None:
            if "min" in spec and val < spec["min"]:
                raise ValueError(f"{p_name} değeri en az {spec['min']} olmalıdır.")
            if "max" in spec and val > spec["max"]:
                raise ValueError(f"{p_name} değeri en fazla {spec['max']} olmalıdır.")
            if "options" in spec and val not in spec["options"]:
                raise ValueError(f"{p_name} için geçersiz seçenek: {val}")
        final_params[p_name] = val

    result = defn.func(prices, **final_params)

    if isinstance(result, pd.Series):
        out_name = defn.outputs[0] if defn.outputs else name
        result = result.to_frame(out_name)

    return result


def load_plugins(package: str = "vela.indicators.plugins") -> list[str]:
    """Verilen paketteki her modülü içe aktarır; modüller kendini register ile kaydeder.

    Döner: yüklenen modül adları.
    """
    return import_submodules(package)


# Yerleşik göstergeleri otomatik kaydet (builtin bu modülden sadece yukarıda tanımlı adları alır).
import vela.indicators.builtin  # noqa: E402,F401
import vela.indicators.klasikler  # noqa: E402,F401  (G-1440: dördüncü gösterge paketi)
import vela.indicators.yapi  # noqa: E402,F401  (G-1580…1582: altıncı gösterge paketi)
import vela.indicators.seviyeler  # noqa: E402,F401  (G-1690…1692: yedinci gösterge paketi)
import vela.indicators.piyasa  # noqa: E402,F401  (G-1500…1502: genişlik, seçilen günden VWAP, beta, VIX)
import vela.indicators.external_series  # noqa: E402,F401  (11.12: faiz/enflasyon/reel faiz)
import vela.indicators.fundamental_ratios  # noqa: E402,F401  (G-285: fk, pddd … finansal oranlar)
