"""Piyasa kapanış saatleri ve bitmemiş gün (G-1061; saatler önce `forward/paper.py`'deydi).

Yahoo gün içinde de o günün mumunu verir; "kapanış" sütunu o anki fiyattır. Bir gün ancak piyasanın kapanışından
`BUFFER` sonra bitmiş sayılır. Önbellek (`loader`) bitmemiş günü yeniden ister, gece işi (`nightly`) saklamaz, sanal
portföy (`forward/paper.py`) kaydetmez.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from vela.data.symbols import get_symbol

BUFFER = timedelta(minutes=30)  # kapanıştan sonra Yahoo'nun günlük mumu kesinleşsin

# Borsa → (saat dilimi, kapanış saati). Vadeli emtia ve ICE: CME günlük oturum sonu 17:00 New York.
# Döviz: Yahoo'nun günlük mumu Londra gününü kapsar; gün bitmeden kesin sayılmaz.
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
}
FALLBACK_CLOSE = ("UTC", "23:59")


def close_time(symbol: str, day) -> datetime:
    """Sembolün piyasasının `day` günündeki kapanış anı (UTC)."""
    try:
        exchange = str(get_symbol(symbol)["exchange"])
    except KeyError:
        exchange = ""
    zone, hour = MARKET_CLOSE.get(exchange, FALLBACK_CLOSE)
    hh, mm = (int(part) for part in hour.split(":"))
    day = pd.Timestamp(day)
    local = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ZoneInfo(zone))
    return local.astimezone(UTC)


def is_final(symbol: str, day, now: datetime) -> bool:
    """`now` anında `day` gününün kapanışı kesinleşmiş mi?"""
    if now - datetime(*pd.Timestamp(day).timetuple()[:3], tzinfo=UTC) > timedelta(days=3):
        return True  # eski gün: sembol listesi okunmadan (her saat diliminde kapanmıştır)
    return close_time(symbol, day) + BUFFER <= now
