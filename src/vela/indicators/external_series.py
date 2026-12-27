"""Faiz, enflasyon, reel faiz ve makro seriler (G-352: işsizlik, büyüme, iş/tüketici güveni) gösterge olarak (11.12; dış seriler `vela.data.external`, G-135).

Böylece aynı seri grafikte alt panel olarak açılır, formülde (`faiz_try() > 40`), kural kurucuda ve strateji
kodunda (`g.reel_usd()`) kullanılır. Parametre almazlar. Her gün o gün bilinen değer yazılır: faiz karar günü
dahil, enflasyon yayın gününden itibaren (geleceğe bakılmaz). Dosya yoksa değerler boştur (NaN).
"""

import ast

import pandas as pd

from vela.data import external
from vela.indicators import coverage, relative
from vela.indicators.companions import BREADTH_INDICATORS, INDEX_INDICATORS, MARKET_SERIES, SECTOR_INDICATORS
from vela.indicators.registry import IndicatorDef, register

# Gösterge adı → dış seri adı. Adlar formülde geçerli Python adı olmalı (":" olamaz).
INDICATORS = {
    "faiz_try": "faiz:TRY",
    "faiz_usd": "faiz:USD",
    "faiz_eur": "faiz:EUR",
    "enflasyon_tr": "enflasyon:tufe_tr",
    "enflasyon_us": "enflasyon:cpi_us",
    "enflasyon_de": "enflasyon:cpi_de",
    "enflasyon_uk": "enflasyon:cpi_uk",
    "reel_try": "reel:TRY",
    "reel_usd": "reel:USD",
    "reel_eur": "reel:EUR",
}
# G-352: makro seriler (grafikte "Makro" grubu); ad `<tür>_<ülke>`, ör. `issizlik_tr()`, `buyume_us()`.
COMPANIONS = (*INDEX_INDICATORS, *SECTOR_INDICATORS, *BREADTH_INDICATORS, *MARKET_SERIES)  # başka sembolleri okuyanlar
MACRO_INDICATORS = {f"{kind}_{c}": f"{kind}:{c}" for kind in external.MACRO_KINDS for c in external.COUNTRY_TITLES}
INDICATORS.update(MACRO_INDICATORS)
# G-1473: tahvil getirileri ve spot petrol, ör. `getiri_usd_10()`, `petrol_wti()`.
DAILY_INDICATORS = {item["name"].replace(":", "_"): item["name"] for item in external.daily_available()}
INDICATORS.update(DAILY_INDICATORS)
# G-1030: OECD bu güven serilerini iki yönlü süzgeçle yumuşatıp yayımlıyor; bir ayın değerine sonraki aylar da karışır.
# Yayın gecikmesi bunu düzeltmez, fiyatı kesen geleceğe bakma denetimi de göremez: strateji testinde kullanılamazlar.
SMOOTHED_SERIES = frozenset(name for name in MACRO_INDICATORS if name.startswith(("is_guveni_", "tuketici_guveni_")))


def _names_in(code: str, names: frozenset[str]) -> list[str]:
    """Kodda ya da formülde kullanılan `names` (yorum ve metinler sayılmaz)."""
    if not any(name in code for name in names):
        return []
    try:
        tree = ast.parse(code.strip())
    except SyntaxError:
        return []  # bozuk kod zaten çalışmaz; hatasını derleyici söyler
    used = {node.attr if isinstance(node, ast.Attribute) else node.id
            for node in ast.walk(tree) if isinstance(node, (ast.Attribute, ast.Name))}
    return sorted(used & names)


def smoothed_series_in(code: str) -> list[str]:
    """Strateji kodunda ya da formülde kullanılan `SMOOTHED_SERIES` adları."""
    return _names_in(code, SMOOTHED_SERIES)


def external_names_in(code: str) -> list[str]:
    """Kodda kullanılan, günde bir değeri olan dış göstergeler: faiz, makro, endeks, sektör ve genişlik (G-1472). Günün değeri günün
    ilk saatinde henüz bilinmez; saatlik testte kullanılsalar geleceğe bakılırdı."""
    return _names_in(code, frozenset((*INDICATORS, *COMPANIONS)))


def refuse_without_loader(code: str) -> None:
    """G-1500: formül ya da kural başka sembolün verisini okuyan bir gösterge kullanıyor ama okuyucu yoksa ValueError
    (değerler boş kalır, test sessizce 0 işlem gösterirdi; genişlikte bugünkü üyeler kullanılırdı)."""
    if relative._LOADER.get() is None and (used := _names_in(code, frozenset(COMPANIONS))):
        raise ValueError(f"{', '.join(used)} hazır formül ve kural stratejisinde kullanılamaz, başka sembollerin verisi "
                         "gerekir. Strateji kodunda kullanılabilir.")


def refuse_smoothed(code: str) -> None:
    """Kod ya da formül bu serilerden birini kullanıyorsa ValueError."""
    if used := smoothed_series_in(code):
        raise ValueError(f"{', '.join(used)} strateji testinde kullanılamaz: OECD bu güven serisinin geçmiş değerlerini "
                         "sonradan değiştiriyor, yani test o gün bilinmeyen veriyi görür. Grafikte kullanılabilir.")


_TITLES = {item["name"]: item["title"] for item in (*external.available(), *external.daily_available())}


def _make(name: str, series: str):
    def compute(prices: pd.DataFrame) -> pd.DataFrame:
        values = external.on_bars(series, prices.index, history=True)
        coverage.record(_TITLES[series], values)  # G-1161: geç başlayan seri testte uyarı olur
        return pd.DataFrame({name: values.to_numpy()}, index=prices.index)
    return compute


def _levels(name: str) -> tuple:
    if name.startswith(("reel", "buyume", "getiri_eur", "getiri_de", "getiri_jp")):  # 2014–2022 arasında eksiye indiler
        return (0,)
    if "guveni" in name:
        return (100,)  # OECD güven endeksi: 100 = uzun dönem ortalaması
    return ()


for _name, _series in INDICATORS.items():
    register(IndicatorDef(name=_name, func=_make(_name, _series), param_specs={}, outputs=[_name],
                          display="panel", levels=_levels(_name),
                          title=_TITLES[_series]))
