"""Haftalık seriler: Nedensellik ekranındaki "Soru sor", "Sebepler birlikte" ve "Zincir" bunlarla ölçer (G-1616).

Hafta cuma kapanışından cuma kapanışına değişimdir: günlük ölçüm, ülkelerin kapanış saatleri başka olduğu için aynı haberi iki güne
bölerdi. Faizler baz puan, ötekiler yüzdedir. Bitmemiş hafta yazılmaz.
"""

from __future__ import annotations

from dataclasses import dataclass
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
CREDIT_DURATION = 3.5  # yıl: HYG'nin faizden gelen payı çıkarılır, geriye riskin fiyatı kalır


@dataclass(frozen=True)
class Series:
    symbols: tuple[str, ...]
    unit: str = "%"
    basket: int = 0  # sepette o hafta en az bu kadar şirket
    against: str | None = None  # bu serinin farkı


SERIES = {
    "us10y": Series(("^TNX",), "bp"), "us5y": Series(("^FVX",), "bp"), "us3m": Series(("^IRX",), "bp"), "tcmb": Series((), "bp"),
    "spx": Series(("SPY",)), "vix": Series(("^VIX",)), "dollar": Series(("DX-Y.NYB",)), "credit": Series(("HYG", "^FVX")),
    "oil": Series(("BZ=F",)), "copper": Series(("HG=F",)), "gold": Series(("GC=F",)), "usdtry": Series(("USDTRY=X",)),
    "reit": Series(("VNQ",)), "reit_rel": Series(("VNQ",), against="spx"), "builders": Series(BUILDERS, basket=4),
    "energy": Series(("XLE",)), "emerging": Series(("EEM",)), "bist": Series(("XU100.IS",)), "banks": Series(("XBANK.IS",)),
    "gyo": Series(GYO, basket=5), "gyo_rel": Series(GYO, basket=5, against="bist"),
}


OVERLAP = {"us5y", "credit"}  # tahvil serisi bu faizin değişimiyle hesaplanır: biri ötekini açıklıyor görünürdü


def symbols_of(names: list[str]) -> list[str]:
    """Bu seriler için okunacak semboller."""
    found = [symbol for name in names for symbol in SERIES[name].symbols]
    return list(dict.fromkeys(found + symbols_of([SERIES[name].against for name in names if SERIES[name].against]))) if found else found


def enough(names: list[str], closes: Mapping[str, pd.Series]) -> bool:
    """Bu seriler ölçülebilir mi: tek semboller tam, sepetlerde yeterince şirket var."""
    for series in (SERIES[name] for name in names):
        found = sum(symbol in closes for symbol in series.symbols)
        if found < (series.basket or len(series.symbols)) or (series.against and not enough([series.against], closes)):
            return False
    return True


def _closes(close: pd.Series) -> pd.Series:
    clean = close[~close.index.duplicated(keep="last")].dropna()
    return clean.resample("W-FRI").last().ffill(limit=1)


def _change(close: pd.Series, unit: str = "%") -> pd.Series:
    weekly = _closes(close)
    return weekly.diff() * 100 if unit == "bp" else weekly.pct_change(fill_method=None) * 100


def policy_rate(rates: pd.Series) -> pd.Series:
    """TCMB faizinin haftalık değişimi. Dosya yürürlük gününü tutar: karar bir iş günü öncedir (G-1614)."""
    steps = rates.astype(float).diff().dropna()
    steps = steps[~steps.index.isin(TECHNICAL_STEPS)]
    return pd.Series(steps.to_numpy(), steps.index - pd.offsets.BDay(1)).resample("W-FRI").sum() * 100


def _one(name: str, closes: Mapping[str, pd.Series], rates: pd.Series | None) -> pd.Series:
    series = SERIES[name]
    if name == "tcmb":
        return policy_rate(rates)
    if name == "credit":
        return _change(closes["HYG"]) + CREDIT_DURATION * _change(closes["^FVX"], "bp") / 100
    if series.basket:
        members = pd.DataFrame({symbol: _change(closes[symbol]) for symbol in series.symbols if symbol in closes})
        found = members.mean(axis=1).where(members.notna().sum(axis=1) >= series.basket)
    else:
        found = _change(closes[series.symbols[0]], series.unit)
    return found - _one(series.against, closes, rates) if series.against else found


def last_week(symbols: list[str], now: datetime) -> pd.Timestamp:
    """Bütün bu sembollerde cuma kapanışı kesinleşmiş son hafta (kurda cuma kapanışı pazar akşamı kesinleşir)."""
    week = pd.Timestamp(now.date()).to_period("W-FRI").end_time.normalize()
    while not all(market_close.is_final(symbol, week, now) for symbol in symbols):
        week -= pd.Timedelta(days=7)
    return week


def table(names: list[str], closes: Mapping[str, pd.Series], rates: pd.Series | None, last: pd.Timestamp) -> pd.DataFrame:
    """Hafta × seri; `last`tan sonraki hafta yoktur. TCMB'nin son kararından sonraki haftalar 0'dır (değişiklik yok)."""
    found = pd.DataFrame({name: _one(name, closes, rates) for name in names})
    found = found.loc[BEGIN:]
    found = found[found.index <= last]
    if "tcmb" in found and (known := found["tcmb"].first_valid_index()) is not None:
        found.loc[known:, "tcmb"] = found.loc[known:, "tcmb"].fillna(0.0)
    return found.dropna(how="all")
