"""Üst zaman dilimi (çoklu zaman dilimi, 08.12): günlük mumlarda haftalık ve aylık fiyat ve göstergeler.

Kural (geleceğe bakmamak için): bir haftanın ya da ayın değeri, o dönem takvimde bittikten sonraki ilk günden
itibaren kullanılır. Örnek: 1–5 Ocak haftasının kapanışı 8 Ocak pazartesiden itibaren görünür; hafta içinde
henüz bitmemiş haftanın "gelişen" değeri kullanılmaz. Böylece veri herhangi bir günde kesildiğinde hesap,
tam verideki aynı günlerin değeriyle aynı çıkar (`lookahead_dates` denetimi geçer).

Bedeli: cuma kapanışındaki haftalık değer ancak pazartesi kullanılabilir (bir gün gecikme).

Hesap motoru: grafik (`/api/indicator?source_timeframe=1w`), strateji kodu (`g.haftalik.sma(20)`,
`f.haftalik.close`) ve kural kurucu aynı fonksiyonları kullanır.
"""

import pandas as pd

from vela.data.fundamentals_pit import RATIOS
from vela.data.store import last_row, resample_agg
from vela.indicators import registry
from vela.indicators.periods import PERIOD_RULES

TIMEFRAME_NAMES = {"1w": "haftalık", "1mo": "aylık"}
# Strateji kodundaki adlar: g.haftalik.sma(20), f.aylik.close
CODE_NAMES = {"1w": "haftalik", "1mo": "aylik"}
BAR_SIZE = "mum_boyu"  # G-1710: testin kendi mumları haftalıksa fiyatların `attrs`'ında "1w" yazar
# İçinde bulunulan takvim ayını anlatan gösterge üst dilimde de grafiğin mumlarıyla hesaplanır: biten ayın mumundan
# okunsaydı bir önceki ayın değeri görünürdü (G-1582).
CALENDAR_INDICATORS = frozenset(("mevsimsellik", "takvim"))
_ORDER = ["1h", "2h", "4h", "1d", "1w", "1mo"]
_AGGREGATION = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
                "raw_close": "last"}  # düzeltilmemiş kapanış (11.12): f.haftalik.raw_close
# Nokta-zamanlı finansal oranlar (G-284): dönemin son günündeki değer (g.haftalik.fk()).
_AGGREGATION.update({f"fin_{name}": last_row for name in RATIOS})


def is_higher(source: str, chart: str) -> bool:
    """`source` zaman dilimi `chart`'tan büyük mü (ör. haftalık > günlük)?"""
    if source not in _ORDER or chart not in _ORDER:
        return False
    return _ORDER.index(source) > _ORDER.index(chart)


def data_timeframe(index: pd.DatetimeIndex) -> str:
    """Mumların kabaca zaman dilimi, aralarındaki tipik süreden: "1h" (gün içi), "1d", "1w" ya da "1mo"."""
    if len(index) < 2:
        return "1d"
    step = pd.Series(index).diff().median()
    if step < pd.Timedelta(hours=20):
        return "1h"
    if step <= pd.Timedelta(days=4):
        return "1d"
    if step <= pd.Timedelta(days=12):
        return "1w"
    return "1mo"


def _own_or_error(prices: pd.DataFrame, timeframe: str) -> bool:
    """Veri zaten istenen zaman diliminde ya da daha büyükse True (mumların kendisi kullanılır).

    Haftalık mumlardan aylık değer kurulamaz (ay sınırını aşan hafta tümüyle sonraki aya düşer): açık hata.
    """
    own = data_timeframe(prices.index)
    if own == "1w" and timeframe == "1mo":
        raise ValueError("Aylık değer haftalık mumlardan hesaplanamaz; günlük grafikte (veride) kullan.")
    return not is_higher(timeframe, own)


def _check(timeframe: str) -> str:
    if timeframe not in PERIOD_RULES:
        raise ValueError(f"Bilinmeyen üst zaman dilimi: {timeframe!r}. Geçerli: {', '.join(PERIOD_RULES)}")
    return PERIOD_RULES[timeframe]


def higher_bars(prices: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Haftalık ya da aylık mumlar; tarih dönemin son takvim günüdür (veri olmayan dönem yok).

    Son satır henüz bitmemiş dönem olabilir; `align` onu dönem bitmeden kullanmaz.
    """
    rule = _check(timeframe)
    columns = [c for c in _AGGREGATION if c in prices.columns]
    if prices.empty:
        return prices[columns].copy()
    bars = resample_agg(prices[columns], rule, {c: _AGGREGATION[c] for c in columns})
    return bars.dropna(subset=["close"])


def align(values: pd.Series | pd.DataFrame, target_index: pd.DatetimeIndex) -> pd.Series | pd.DataFrame:
    """Dönem sonu tarihli değerleri hedef mumlara yazar: her mum, kendi gününden önce biten son dönemin değerini alır.

    Dönem pazar (ya da ayın son günü) biter; değer ertesi günün başından (00:00) itibaren kullanılır.
    """
    if len(values) == 0:
        return values.reindex(target_index)
    available = values.index + pd.Timedelta(days=1)
    position = available.searchsorted(target_index, side="right") - 1
    known = position >= 0
    picked = values.iloc[position.clip(min=0)]
    picked.index = target_index
    return picked.where(pd.Series(known, index=target_index), axis=0)


def higher_prices(prices: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Her mum için en son biten haftanın/ayın açılış, en yüksek, en düşük, kapanış ve hacmi.

    Veri zaten haftalık (aylık) ise mumların kendisi döner: haftalık mum hafta kapanınca bilinir, gecikme gerekmez.
    """
    _check(timeframe)
    if _own_or_error(prices, timeframe):
        return prices[[c for c in _AGGREGATION if c in prices.columns]].copy()
    return align(higher_bars(prices, timeframe), prices.index)


def higher_indicator(prices: pd.DataFrame, timeframe: str, name: str, **params) -> pd.DataFrame:
    """Göstergeyi haftalık/aylık mumlarda hesaplar ve günlük mumlara yazar (sütunlar göstergenin çıktıları)."""
    _check(timeframe)
    if name in CALENDAR_INDICATORS or _own_or_error(prices, timeframe):
        return registry.compute(name, prices, **params)
    if not params and (ready := f"fin_{name}_{timeframe}") in prices.columns:  # saatlik mumlar: oran yüzdeliği günlük geçmişten hazır (G-2287)
        return prices[[ready]].astype(float).set_axis([name], axis=1)
    bars = higher_bars(prices, timeframe)
    bars.attrs = {**prices.attrs, "timeframe": timeframe}  # endeks/sektör mumları da bu dilimde okunur (G-1071)
    result = registry.compute(name, bars, **params)
    return align(result, prices.index)
