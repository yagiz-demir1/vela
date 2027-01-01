"""Strateji testinde başka sembolün mumlarını okuyan göstergeler (G-233, G-1071): endeks, sektör, genişlik.

`goreli_guc`, `endeks_fark` endeksin; `sektor_rsi_fark`, `sektor_getiri_fark` aynı sektördeki hisselerin kapanışlarını
okur. Strateji kodu ayrı süreçte, ağa ve depoya kapalı çalışır; bu yüzden gereken kapanışlar önceden burada toplanır ve
sürece verilir. Süreçte okuyucu `strict`'tir: veri yoksa gösterge boş kalmaz, açık hata verir (eskiden test sessizce
0 işlem gösteriyordu).

Genişlik göstergeleri (G-1500) endeksin bütün üyelerini fiyat paketinden okur; onlar da burada toplanır.

Kapanışlar testin son gününde kesilir: strateji final dönemini buradan da göremez.
"""

import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from vela.data import breadth, yahoo_errors
from vela.indicators import genislik, relative, sector
from vela.indicators.periods import PERIOD_RULES

INDEX_INDICATORS = ("goreli_guc", "endeks_fark", "endeks_beta", "endeks_korelasyon")
# G-1502, G-1692: gösterge → okuduğu semboller
MARKET_SERIES = {"vix": ("^VIX",), "getiri_egrisi": ("^TNX", "^IRX"), "vix_vade": ("^VIX", "^VIX3M"),
                 "move_endeksi": ("^MOVE",), "kredi_istahi": ("HYG", "IEF"), "bakir_altin": ("HG=F", "GC=F"),
                 "dolar_endeksi": ("DX-Y.NYB",)}
BREADTH_INDICATORS = ("genislik", "yukselen_dusen", "mcclellan", "yeni_zirve_dip")  # G-1500: endeksin bütün üyeleri
SECTOR_INDICATORS = ("sektor_rsi_fark", "sektor_getiri_fark")
_INDEX = re.compile(rf"\b(?:{'|'.join(INDEX_INDICATORS)})\b")
_MARKET = {name: re.compile(rf"\b{name}\b") for name in MARKET_SERIES}
_BREADTH = re.compile(rf"\b(?:{'|'.join(BREADTH_INDICATORS)})\b")
_SECTOR = re.compile(rf"\b(?:{'|'.join(SECTOR_INDICATORS)})\b")

Closes = dict[str, pd.DataFrame]
READ_WORKERS = 6


def uses_companions(code: str) -> bool:
    """Kod başka sembolün mumlarını okuyan bir gösterge kullanıyor mu?"""
    return any(pattern.search(code) for pattern in (_INDEX, _SECTOR, _BREADTH, *_MARKET.values()))


def collect(code: str, symbols: Iterable[str], end: pd.Timestamp, read_daily: Callable[[str], pd.DataFrame]) -> Closes:
    """Kodun bu sembollerde okuyabileceği kapanışlar, `end` gününe kadar. Okunamayan sembol atlanır (hata göstergede).

    Aynı anda okunur: ilk kullanımda 30 hissenin inmesi sırayla dakikalar sürerdi. Finansal oranlar bu iş
    parçacıklarında istenmemiş sayılır (`fundamentals_pit.want` bağlama özeldir): sadece kapanış gerekir."""
    wanted: list[str] = []
    if _INDEX.search(code):  # endeks kodu bir parametre olabilir: hepsi verilir
        wanted += [ticker for ticker, _ in relative.INDEXES.values() if ticker]
    for name, tickers in MARKET_SERIES.items():
        if _MARKET[name].search(code):
            wanted += tickers
    if _SECTOR.search(code):
        wanted += [peer for symbol in symbols for peer in sector.peers(symbol)]
    wanted = list(dict.fromkeys(wanted))
    limit_deadline = yahoo_errors.deadline()

    def read(ticker: str) -> pd.DataFrame | None:
        try:
            with yahoo_errors.patient(until=limit_deadline):
                return read_daily(ticker)
        except Exception:
            return None

    closes: Closes = {}
    if not wanted:
        return closes
    with ThreadPoolExecutor(max_workers=min(READ_WORKERS, len(wanted))) as pool:
        frames = list(pool.map(read, wanted))
    for ticker, frame in zip(wanted, frames):
        if frame is not None and not frame.empty:
            closes[ticker] = frame.loc[:end, ["close"]].copy()
            closes[ticker].attrs = {relative.LATER: bool(frame.index[-1] > end)}
    return closes


def collect_breadth(code: str, end: pd.Timestamp) -> dict[str, breadth.Members]:
    """Kod genişlik göstergesi kullanıyorsa üyelik geçmişi bilinen endekslerin üyeleri, `end` gününe kadar (G-1500)."""
    if not _BREADTH.search(code):
        return {}
    found = {index: breadth.members(index) for index in genislik.TAGS.values() if breadth.has_history(index)}
    return {index: item.until(end) for index, item in found.items() if item is not None}


class AlarmLoader:
    """Koşul alarmının okuyucusu (G-1500): kapanışlar o anda okunur, okunamazsa ya da son gün gelmediyse hata verilir;
    alarm sessizce susmaz, gün de kontrol edilmiş sayılmaz. Geçmiş ölçülmediği için bugünkü üyeler yeterlidir."""

    strict = True
    fresh = True

    def __init__(self, read_daily: Callable[[str], pd.DataFrame]):
        self.read_daily = read_daily

    def __call__(self, symbol: str, timeframe: str) -> pd.DataFrame:
        return self.read_daily(symbol)


class StrictLoader:
    """Toplanan kapanışların okuyucusu; `strict`: göstergeler veri yokken boş değer yerine hata verir. `fresh`: aynı
    piyasanın son günü de gelmiş olmalı (takip: yazılan pozisyon sonradan değişmez). `own_bars` (G-1710): testin kendi
    mumları haftalık, tarihleri haftanın son işlem günü; başka sembollerin mumları da öyle verilir. `g.haftalik`'te ise
    tarih dönemin son takvim günüdür."""

    strict = True

    def __init__(self, closes: Closes, fresh: bool = False, members: dict[str, breadth.Members] | None = None,
                 own_bars: bool = False):
        self.own_bars = own_bars
        self.closes = closes
        self.members = members or {}
        self.fresh = fresh

    def __call__(self, symbol: str, timeframe: str) -> pd.DataFrame:
        frame = self.closes[symbol]
        if timeframe not in PERIOD_RULES:
            return frame
        if not self.own_bars:
            from vela.indicators.timeframe import higher_bars  # timeframe → registry → bu modül: başta alınırsa döngü olur

            return higher_bars(frame, timeframe)
        known = frame.dropna(subset=["close"])
        weeks = known.groupby(known.index.to_period(PERIOD_RULES[timeframe])).tail(1)
        weeks.attrs = frame.attrs
        return weeks
