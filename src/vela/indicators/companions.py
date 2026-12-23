"""Strateji testinde başka sembolün mumlarını okuyan göstergeler (G-233, G-1071): endeks ve sektör.

`goreli_guc`, `endeks_fark` endeksin; `sektor_rsi_fark`, `sektor_getiri_fark` aynı sektördeki hisselerin kapanışlarını
okur. Strateji kodu ayrı süreçte, ağa ve depoya kapalı çalışır; bu yüzden gereken kapanışlar önceden burada toplanır ve
sürece verilir. Süreçte okuyucu `strict`'tir: veri yoksa gösterge boş kalmaz, açık hata verir (eskiden test sessizce
0 işlem gösteriyordu).

Kapanışlar testin son gününde kesilir: strateji final dönemini buradan da göremez.
"""

import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from vela.data import yahoo_errors
from vela.indicators import relative, sector
from vela.indicators.timeframe import PERIOD_RULES, higher_bars

INDEX_INDICATORS = ("goreli_guc", "endeks_fark")
SECTOR_INDICATORS = ("sektor_rsi_fark", "sektor_getiri_fark")
_INDEX = re.compile(rf"\b(?:{'|'.join(INDEX_INDICATORS)})\b")
_SECTOR = re.compile(rf"\b(?:{'|'.join(SECTOR_INDICATORS)})\b")

Closes = dict[str, pd.DataFrame]
READ_WORKERS = 6


def uses_companions(code: str) -> bool:
    """Kod başka sembolün mumlarını okuyan bir gösterge kullanıyor mu?"""
    return bool(_INDEX.search(code) or _SECTOR.search(code))


def collect(code: str, symbols: Iterable[str], end: pd.Timestamp, read_daily: Callable[[str], pd.DataFrame]) -> Closes:
    """Kodun bu sembollerde okuyabileceği kapanışlar, `end` gününe kadar. Okunamayan sembol atlanır (hata göstergede).

    Aynı anda okunur: ilk kullanımda 30 hissenin inmesi sırayla dakikalar sürerdi. Finansal oranlar bu iş
    parçacıklarında istenmemiş sayılır (`fundamentals_pit.want` bağlama özeldir): sadece kapanış gerekir."""
    wanted: list[str] = []
    if _INDEX.search(code):  # endeks kodu bir parametre olabilir: hepsi verilir
        wanted += [ticker for ticker, _ in relative.INDEXES.values() if ticker]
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
            closes[ticker].attrs = {}
    return closes


class StrictLoader:
    """Toplanan kapanışların okuyucusu; `strict`: göstergeler veri yokken boş değer yerine hata verir. `fresh`: aynı
    piyasanın son günü de gelmiş olmalı (takip: yazılan pozisyon sonradan değişmez)."""

    strict = True

    def __init__(self, closes: Closes, fresh: bool = False):
        self.closes = closes
        self.fresh = fresh

    def __call__(self, symbol: str, timeframe: str) -> pd.DataFrame:
        frame = self.closes[symbol]
        return higher_bars(frame, timeframe) if timeframe in PERIOD_RULES else frame
