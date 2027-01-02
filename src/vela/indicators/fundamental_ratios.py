"""Finansal oranlar gösterge olarak (G-285): `fk() < 10`, `g.pddd()`, kural kurucu ve grafikte alt panel.

Değerler fiyat tablosundaki `fin_*` sütunlarından okunur (`vela.data.fundamentals_pit.on_bars`; her güne sadece o gün
açıklanmış dönemlerden hesaplanmış oran). Sütun yoksa (hisse değil, veri yok) değer boştur (NaN): karşılaştırma
koşulu sağlanmaz. Parametre almazlar.
"""

import numpy as np
import pandas as pd

from vela.data.fundamentals_pit import COLUMN_PREFIX, RATIOS
from vela.indicators.registry import IndicatorDef, register


def _make(name: str):
    column = COLUMN_PREFIX + name

    def compute(prices: pd.DataFrame) -> pd.DataFrame:
        values = prices[column].astype(float) if column in prices.columns else pd.Series(np.nan, index=prices.index)
        return pd.DataFrame({name: values.to_numpy()}, index=prices.index)
    return compute


# Skorların bilinen eşikleri (G-372): Piotroski ≤2 zayıf, ≥8 güçlü; Altman Z <1,81 sıkıntı, >2,99 güvenli bölge.
SCORE_LEVELS = {"piotroski": (2, 8), "altman_z": (1.81, 2.99)}

for _name, (_title, _unit) in RATIOS.items():
    register(IndicatorDef(name=_name, func=_make(_name), param_specs={}, outputs=[_name], display="panel",
                          levels=SCORE_LEVELS.get(_name, (0,) if _unit == "%" else ()), title=_title))


# G-521: oranın kendi geçmişindeki yüzdeliği (0–100): `fk_yuzdelik() < 20` = F/K son 10 yılının en düşük %20'sinde.
# Her gün sadece o güne kadarki değerlerden (vela.scan.valuation.history_percentile); en az 1 yıllık geçmiş gerekir.
PERCENTILE_TITLES = {"fk": "F/K geçmiş yüzdeliği", "pddd": "PD/DD geçmiş yüzdeliği",
                     "fd_favok": "FD/FAVÖK geçmiş yüzdeliği"}


def bars_per_year(index: pd.Index) -> float:
    """Mum türüne göre yıldaki mum sayısı (pencere 10 yıl, en az 1 yıl kalsın diye): günlük 252, haftalık 52, aylık 12;
    gün içinde 252 × günlük ortalama mum sayısı. Mum türünden gelir, verinin geleceğinden değil."""
    if len(index) < 2:
        return 252.0
    stamps = pd.DatetimeIndex(index)
    spacing = pd.Series(stamps).diff().median() / pd.Timedelta(days=1)
    if spacing >= 25:
        return 12.0
    if spacing >= 5:
        return 52.0
    if spacing >= 0.9:
        return 252.0
    return 252.0 * float(pd.Series(stamps.normalize()).value_counts().median())


def _make_percentile(name: str):
    column = COLUMN_PREFIX + name
    output = name + "_yuzdelik"

    def compute(prices: pd.DataFrame) -> pd.DataFrame:
        from vela.scan.valuation import COMPARABLE_FROM, regime_percentile  # döngüsel içe aktarma olmasın

        if COLUMN_PREFIX + output in prices.columns:  # saatlik mumlar: günlük geçmişten hazır (G-2287, `with_daily_percentiles`)
            values = prices[COLUMN_PREFIX + output].astype(float)
        elif column not in prices.columns:
            values = pd.Series(np.nan, index=prices.index)
        else:
            per_year = bars_per_year(prices.index)
            # G-1202: enflasyon muhasebesi öncesi ve sonrası ayrı karşılaştırılır (ucuzluk analiziyle aynı sonuç)
            values = regime_percentile(prices[column].astype(float), prices.attrs.get(COMPARABLE_FROM),
                                       window=round(10 * per_year), min_history=max(2, round(per_year)))
        return pd.DataFrame({output: values.to_numpy()}, index=prices.index)
    return compute


for _name, _title in PERCENTILE_TITLES.items():
    register(IndicatorDef(name=_name + "_yuzdelik", func=_make_percentile(_name), param_specs={},
                          outputs=[_name + "_yuzdelik"], display="panel", levels=(20, 80), title=_title))


def with_daily_percentiles(hourly: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """Saatlik mumlara oran yüzdelikleri (G-2287): saatlik geçmiş 2 yıldır, yüzdelik `daily`nin (oranlı günlük mumlar) 10 yılından
    hesaplanır ve ertesi günden itibaren okunur, çünkü günün kapanışı gün içinde bilinmez (grafikteki gibi, G-2266)."""
    from vela.indicators.timeframe import align, higher_bars  # döngüsel içe aktarma olmasın

    out = hourly.copy()
    days = pd.DatetimeIndex(daily.index)
    daily = daily.set_axis((days.tz_localize(None) if days.tz else days).tz_localize(pd.DatetimeIndex(hourly.index).tz))
    frames = {"": daily, **{f"_{timeframe}": higher_bars(daily, timeframe) for timeframe in ("1w", "1mo")}}  # g.haftalik.fk_yuzdelik()
    for suffix, bars in frames.items():
        bars.attrs = dict(daily.attrs)
        for name in PERCENTILE_TITLES:
            if COLUMN_PREFIX + name in hourly.columns:
                values = _make_percentile(name)(bars)
                out[f"{COLUMN_PREFIX}{name}_yuzdelik{suffix}"] = align(values, hourly.index).iloc[:, 0].to_numpy()
    return out
