"""Piyasa kapanış saatleri ve bitmemiş gün (G-1061; saatler önce `forward/paper.py`'deydi).

Yahoo gün içinde de o günün mumunu verir; "kapanış" sütunu o anki fiyattır. Bir gün ancak piyasanın kapanışından
`BUFFER` sonra bitmiş sayılır. Önbellek (`loader`) bitmemiş günü yeniden ister, gece işi (`nightly`) saklamaz, sanal
portföy (`forward/paper.py`) kaydetmez.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from vela.data.fx_close import is_rate
from vela.data.symbols import get_symbol

BUFFER = timedelta(minutes=30)  # kapanıştan sonra Yahoo'nun günlük mumu kesinleşsin

# Borsa → (saat dilimi, kapanış saati). Vadeli emtia ve ICE: CME günlük oturum sonu 17:00 New York.
# Döviz: Yahoo'nun günlük mumu Londra gününü kapsar; gün bitmeden kesin sayılmaz. Kapanış sonraki açılıştan okunduğu için
# (G-1596, `fx_close`) cuma ancak pazar gecesi biter (`close_time`).
MARKET_CLOSE = {
    "BIST": ("Europe/Istanbul", "18:10"),
    "XETRA": ("Europe/Berlin", "17:35"),
    "STOXX": ("Europe/Berlin", "17:30"),
    "LSE": ("Europe/London", "16:35"),
    "TSE": ("Asia/Tokyo", "15:30"),
    "NASDAQ": ("America/New_York", "16:00"),
    "NYSE": ("America/New_York", "16:00"),
    "SNP": ("America/New_York", "16:00"),
    "DJI": ("America/New_York", "16:00"),
    "RUSSELL": ("America/New_York", "16:00"),
    "CBOE": ("America/New_York", "16:15"),
    "CME": ("America/New_York", "17:00"),
    "COMEX": ("America/New_York", "17:00"),
    "NYMEX": ("America/New_York", "17:00"),
    "CBOT": ("America/New_York", "17:00"),
    "ICE": ("America/New_York", "17:00"),
    "FX": ("Europe/London", "23:59"),
    # G-1510: yeni ülke endeksleri (kapanış müzayedesi dahil)
    "EURONEXT": ("Europe/Paris", "17:40"),
    "BME": ("Europe/Madrid", "17:40"),
    "MIL": ("Europe/Rome", "17:40"),
    "SIX": ("Europe/Zurich", "17:40"),
    "TSX": ("America/Toronto", "16:15"),
    "B3": ("America/Sao_Paulo", "18:15"),  # ABD kış saatinde kapanış bir saat geç; geç olan yazılır
    "HKEX": ("Asia/Hong_Kong", "16:10"),
    "SSE": ("Asia/Shanghai", "15:00"),
    "KRX": ("Asia/Seoul", "15:30"),
    "TWSE": ("Asia/Taipei", "13:30"),
    "NSE": ("Asia/Kolkata", "15:30"),
    "BSE": ("Asia/Kolkata", "15:30"),
    "ASX": ("Australia/Sydney", "16:15"),
    # G-1571
    "VIE": ("Europe/Vienna", "17:35"),
    "STO": ("Europe/Stockholm", "17:30"),
    "OSL": ("Europe/Oslo", "16:30"),
    "CPH": ("Europe/Copenhagen", "17:00"),
    "HEL": ("Europe/Helsinki", "18:30"),
    "BMV": ("America/Mexico_City", "15:10"),  # ABD yaz saatinde bir saat erken kapanır; geç olan yazılır
    "SGX": ("Asia/Singapore", "17:20"),
    "NZX": ("Pacific/Auckland", "17:00"),
}
FALLBACK_CLOSE = ("UTC", "23:59")
TOKYO_LONGER = pd.Timestamp("2024-11-05")  # Tokyo bu günden beri 15.30'da, öncesinde 15.00'te kapanır


def _exchange(symbol: str) -> str:
    try:
        return str(get_symbol(symbol)["exchange"])
    except KeyError:
        return "FX" if is_rate(symbol) else ""


def local_day(symbol: str, moment: datetime) -> date:
    """`moment` anında sembolün borsasındaki takvim günü."""
    return moment.astimezone(ZoneInfo(MARKET_CLOSE.get(_exchange(symbol), FALLBACK_CLOSE)[0])).date()


def close_time(symbol: str, day) -> datetime:
    """Sembolün piyasasının `day` günündeki kapanış anı (UTC)."""
    exchange = _exchange(symbol)
    zone, hour = MARKET_CLOSE.get(exchange, FALLBACK_CLOSE)
    hh, mm = (int(part) for part in hour.split(":"))
    day = pd.Timestamp(day)
    if exchange == "TSE" and day < TOKYO_LONGER:
        hh, mm = 15, 0
    if exchange == "FX" and day.dayofweek >= 4:
        day += pd.Timedelta(days=6 - day.dayofweek)
    local = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ZoneInfo(zone))
    return local.astimezone(UTC)


def has_closed(symbol: str, day, now: datetime) -> bool:
    """`now` anında piyasa `day` günü için kapanmış mı? Vadelide fiyat o anda henüz kesin olmayabilir (`is_final`)."""
    return close_time(symbol, day) + BUFFER <= now


def is_final(symbol: str, day, now: datetime) -> bool:
    """`now` anında `day` gününün kapanışı kesinleşmiş mi?

    Vadelide (`=F`) New York'ta gece yarısından önce kesin değildir (G-2288): Yahoo 18:00'de başlayan yeni oturumun fiyatını
    o güne kadar aynı günlük muma yazar, resmi uzlaşma fiyatı sonra gelir. İleri günlükte ölçüldü (11–12.2026, altın ve petrol):
    oturum bitince ama gece yarısından önce yazılan kapanışlar en çok %3,2 farklı, 22 saat ve daha sonra yazılanların hepsi aynı."""
    if now - datetime(*pd.Timestamp(day).timetuple()[:3], tzinfo=UTC) > timedelta(days=4):  # cumanın kuru pazartesi 00:29'da kesinleşir
        return True  # eski gün: sembol listesi okunmadan (her saat diliminde kapanmıştır)
    if symbol.endswith("=F"):
        midnight = datetime.combine(pd.Timestamp(day).date() + timedelta(days=1), datetime.min.time(), ZoneInfo("America/New_York"))
        return midnight.astimezone(UTC) + BUFFER <= now
    return has_closed(symbol, day, now)
