"""Haftalık seriler: Nedensellik ekranındaki "Soru sor", "Sebepler birlikte" ve "Zincir" bunlarla ölçer (G-1616).

Hafta cuma kapanışından cuma kapanışına değişimdir: günlük ölçüm, ülkelerin kapanış saatleri başka olduğu için aynı haberi iki güne
bölerdi. Faizler baz puan, ötekiler yüzdedir. Bitmemiş hafta yazılmaz.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Mapping

import pandas as pd

from vela.data import market_close

BEGIN = "2005-01-01"
BUILDERS = ("DHI", "LEN", "PHM", "NVR", "KBH")
GYO = tuple(f"{code}.IS" for code in ("EKGYO", "SNGYO", "TRGYO", "AKSGY", "ALGYO", "HLGYO", "ISGYO", "OZKGY", "RYGYO", "VKGYO", "AKMGY",
                                       "DGGYO", "KLGYO", "NUGYO"))
# Karar olmayan basamaklar (yürürlük günü): 2010'da gecelik borçlanmadan haftalık repoya geçildi (veri/faiz/README.md), 2018'de haftalık
# repo zaten uygulanan fonlama faizine eşitlendi.
TECHNICAL_STEPS = pd.to_datetime(["2010-05-20", "2018-06-01"])
WILD = 60.0  # yüzde: hissede bundan sert hafta çoğunlukla veri hatasıdır (BIST hisselerinin üçte birinde var)
CREDIT_DURATION = 3.5  # yıl: HYG'nin faizden gelen payı çıkarılır, geriye riskin fiyatı kalır


@dataclass(frozen=True)
class Series:
    symbols: tuple[str, ...]
    unit: str = "%"
    basket: int = 0  # sepette o hafta en az bu kadar şirket
    against: str | None = None  # bu serinin farkı
    calm: bool = False  # `WILD`den sert hafta sayılmaz


SERIES = {
    "us10y": Series(("^TNX",), "bp"), "us5y": Series(("^FVX",), "bp"), "us3m": Series(("^IRX",), "bp"), "tcmb": Series((), "bp"),
    "spx": Series(("SPY",)), "vix": Series(("^VIX",)), "dollar": Series(("DX-Y.NYB",)), "credit": Series(("HYG", "^FVX")),
    "oil": Series(("BZ=F",)), "copper": Series(("HG=F",)), "gold": Series(("GC=F",)), "usdtry": Series(("USDTRY=X",)),
    "reit": Series(("VNQ",)), "reit_rel": Series(("VNQ",), against="spx"), "builders": Series(BUILDERS, basket=4),
    "energy": Series(("XLE",)), "emerging": Series(("EEM",)), "bist": Series(("XU100.IS",)), "banks": Series(("XBANK.IS",)),
    "gyo": Series(GYO, basket=5), "gyo_rel": Series(GYO, basket=5, against="bist"),
}


OVERLAP = {"us5y", "credit"}  # tahvil serisi bu faizin değişimiyle hesaplanır: biri ötekini açıklıyor görünürdü


def with_stock(symbol: str, market: str) -> dict[str, Series]:
    """`SERIES` ve seçilen hisse: `stock`, `stock_rel` (kendi borsasından farkı). Hisse, karşılaştırıldığı sepetten çıkar."""
    others = {name: replace(one, symbols=tuple(member for member in one.symbols if member != symbol)) if one.basket else one for name, one in SERIES.items()}
    return others | {"stock_market": Series((market,)), "stock": Series((symbol,), calm=True),
                     "stock_rel": Series((symbol,), against="stock_market", calm=True)}


def next_day(close: pd.Series) -> pd.Series:
    """New York ve Avrupa kapanışı, Tokyo'nun ertesi gününe (`influence.causes` gibi)."""
    return close.set_axis(close.index + pd.Timedelta(days=1))


def unit_of(name: str) -> str:
    return SERIES[name].unit if name in SERIES else "%"  # hisse


def symbols_of(names: list[str], among: Mapping[str, Series] = SERIES) -> list[str]:
    """Bu seriler için okunacak semboller."""
    found = [symbol for name in names for symbol in among[name].symbols]
    return list(dict.fromkeys(found + symbols_of([among[name].against for name in names if among[name].against], among))) if found else found


def enough(names: list[str], closes: Mapping[str, pd.Series], among: Mapping[str, Series] = SERIES) -> bool:
    """Bu seriler ölçülebilir mi: tek semboller tam, sepetlerde yeterince şirket var."""
    for series in (among[name] for name in names):
        found = sum(symbol in closes for symbol in series.symbols)
        if found < (series.basket or len(series.symbols)) or (series.against and not enough([series.against], closes, among)):
            return False
    return True


def reaches(name: str, closes: Mapping[str, pd.Series], among: Mapping[str, Series] = SERIES) -> pd.Timestamp:
    """Serinin son kapanışı; sepette yeterli sayıda şirketin ulaştığı gün (borsadan çıkan şirket seriyi durdurmaz)."""
    series = among[name]
    ends = sorted((closes[symbol].index[-1] for symbol in series.symbols if symbol in closes), reverse=True)
    own = ends[(series.basket or len(ends)) - 1]
    return min(own, reaches(series.against, closes, among)) if series.against else own


def settled(close: pd.Series) -> pd.Series:
    """Son kapanışından önceki cumaya kadarki fiyat: son haftası yarım inmiş olabilir."""
    return close[:(close.index[-1] - pd.offsets.Week(weekday=4)).normalize()] if len(close) else close


def _closes(close: pd.Series) -> pd.Series:
    clean = close[~close.index.duplicated(keep="last")].dropna()
    return clean.resample("W-FRI").last().ffill(limit=1)


def change(close: pd.Series, unit: str = "%") -> pd.Series:
    if unit == "bp":
        return _closes(close).diff() * 100
    return _closes(close[close > 0]).pct_change(fill_method=None) * 100


def policy_rate(rates: pd.Series) -> pd.Series:
    """TCMB faizinin haftalık değişimi. Dosya yürürlük gününü tutar: karar bir iş günü öncedir (G-1614)."""
    steps = rates.astype(float).diff().dropna()
    steps = steps[~steps.index.isin(TECHNICAL_STEPS)]
    return pd.Series(steps.to_numpy(), steps.index - pd.offsets.BDay(1)).resample("W-FRI").sum() * 100


def _one(name: str, closes: Mapping[str, pd.Series], rates: pd.Series | None, among: Mapping[str, Series]) -> pd.Series:
    series = among[name]
    if name == "tcmb":
        return policy_rate(rates)
    if name == "credit":
        return change(closes["HYG"]) + CREDIT_DURATION * change(closes["^FVX"], "bp") / 100
    if series.basket:
        members = pd.DataFrame({symbol: change(closes[symbol]) for symbol in series.symbols if symbol in closes})
        found = members.mean(axis=1).where(members.notna().sum(axis=1) >= series.basket)
    else:
        found = change(closes[series.symbols[0]], series.unit)
    if series.calm:
        found = found.where(found.abs() < WILD)
    return found - _one(series.against, closes, rates, among) if series.against else found


def without_gaps(weeks: pd.DataFrame, closes: Mapping[str, pd.Series], among: Mapping[str, Series] = SERIES) -> pd.DataFrame:
    """Hiç kapanışı olmayan haftayı boş bırakır: tablo onu değişmemiş sayar. Sepette en az yeterli sayıda şirketin kapanışı aranır."""
    def traded(name: str) -> pd.Series:
        series = among[name]
        seen = pd.DataFrame({symbol: closes[symbol].resample("W-FRI").count().gt(0) for symbol in series.symbols if symbol in closes})
        found = seen.reindex(weeks.index).eq(True).sum(axis=1) >= (series.basket or len(series.symbols))
        return found & traded(series.against) if series.against else found

    return weeks.assign(**{name: weeks[name].where(traded(name)) for name in weeks if name != "tcmb"})


def last_week(symbols: list[str], now: datetime) -> pd.Timestamp:
    """Bütün bu sembollerde cuma kapanışı kesinleşmiş son hafta (kurda cuma kapanışı pazar akşamı kesinleşir)."""
    week = pd.Timestamp(now.date()).to_period("W-FRI").end_time.normalize()
    while not all(market_close.is_final(symbol, week, now) for symbol in symbols):
        week -= pd.Timedelta(days=7)
    return week


def table(names: list[str], closes: Mapping[str, pd.Series], rates: pd.Series | None, last: pd.Timestamp,
          among: Mapping[str, Series] = SERIES) -> pd.DataFrame:
    """Hafta × seri; `last`tan sonraki hafta yoktur. TCMB'nin son kararından sonraki haftalar 0'dır (değişiklik yok)."""
    found = pd.DataFrame({name: _one(name, closes, rates, among) for name in names})
    found = found.loc[BEGIN:]
    found = found[found.index <= last]
    if "tcmb" in found and (known := found["tcmb"].first_valid_index()) is not None:
        found.loc[known:, "tcmb"] = found.loc[known:, "tcmb"].fillna(0.0)
    return found.dropna(how="all")
