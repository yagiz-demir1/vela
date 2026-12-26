"""Saatleri hizala (G-1597): olayın bilindiği an ile hedefin kapanışı, aynı takvim gününde hangisi önce.

Tablonun D satırında Tokyo kapanışı (06:30 UTC) ile New York kapanışı (21:00 UTC) yan yana durur. S&P 500 D günü düşünce
Nikkei'nin D → D+1 hareketi, haberin Tokyo'ya **ulaşmasıdır**; o hareketle işlem yapılamaz, çünkü ilk işlem fiyatı D+1
kapanışıdır. Bu yüzden iki pencere ayrı ölçülür:

- **Tepki:** hedefin olaydan önceki son kapanışından, olaydan sonraki ilk kapanışına (`Timing.before`, `Timing.wait`).
- **Öngörü:** o ilk kapanıştan sonrası. Zincirin `lag=(a, b)` penceresi buradan sayılır (`wait` gün kayar).

Bilinme anı: kapanış serisinde borsanın kapanışı (`market_close`; kurda gece yarısı, G-1596), saati belli açıklamada o saat,
kalanında (faiz, makro, saatsiz karar) günün herhangi bir anı: en geç gün sonu bilinir sayılır, tepki penceresi günün
başını da kapsar. Yaz saati geçişlerinde sıra değişirse geç olan (temkinli) sonuç alınır.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import lru_cache
from typing import NamedTuple
from zoneinfo import ZoneInfo

import pandas as pd

from vela.causal import sectors
from vela.data import market_close
from vela.data.calendar_fetch import DECISION_TIMES

VERSION = 1  # kayıttaki `clock` alanı: ölçümün hangi saat kuralıyla yapıldığı (alan yoksa G-1597'den önce)
# Kış, yaz ve saat geçişinin ABD ile Avrupa'da farklı olduğu iki hafta; hepsi çarşamba.
SAMPLE_DAYS = (date(2024, 1, 17), date(2024, 3, 20), date(2024, 7, 17), date(2024, 10, 30))
DAY_START, DAY_END = ("00:00", "UTC"), ("23:59", "UTC")
RELEASE_TIMES = {
    **DECISION_TIMES,
    "us_tufe": ("08:30", "America/New_York"),
    "us_istihdam": ("08:30", "America/New_York"),
    "us_issizlik": ("08:30", "America/New_York"),
    "ea_tufe": ("11:00", "Europe/Brussels"),
    "uk_tufe": ("09:30", "Europe/London"),  # 2020'ye kadar; sonra 07:00
    "tr_tufe": ("10:00", "Europe/Istanbul"),
}
SAME_MOMENT = pd.Timedelta(minutes=30)
NEWSPAPER = ("12:00", "UTC")  # jeopolitik seriler: olay gazetenin çıktığı güne kaydırılmıştır (`chain._cause_event`)


class Timing(NamedTuple):
    wait: int  # olaydan sonraki ilk kapanış kaç satır sonra (0: aynı günün kapanışı olaydan sonra)
    before: int  # olaydan önceki son kapanış kaç satır önce (0: aynı günün kapanışı olaydan önce)


def _utc(day: date, clock: str, zone: str) -> datetime:
    hour, minute = (int(part) for part in clock.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(zone)).astimezone(UTC)


def close_utc(column: str, day) -> pd.Timestamp:
    """Serinin borsasının `day` kapanışı (UTC). Sektör: borsası; kapanış: sembolün borsası; diğerleri gün sonu UTC."""
    day = pd.Timestamp(day)
    if column.startswith(sectors.PREFIX):
        exchange = column[len(sectors.PREFIX):].split("/", 1)[0]
        zone, hour = market_close.MARKET_CLOSE.get(exchange, market_close.FALLBACK_CLOSE)
        return pd.Timestamp(_utc(day, hour, zone))
    if column.startswith("close:"):
        return pd.Timestamp(market_close.close_time(column[len("close:"):], day))
    return pd.Timestamp(_utc(day, *DAY_END))


def _known(column: str, day: date) -> tuple[datetime, datetime]:
    """Olayın `day` satırındaki en erken ve en geç bilinme anı (UTC)."""
    if column.startswith("close:"):
        moment = close_utc(column, day).to_pydatetime()
        return moment, moment
    if column.startswith("jeopolitik:"):
        return (_utc(day, *NEWSPAPER),) * 2
    release = RELEASE_TIMES.get(column[len("olay:"):]) if column.startswith("olay:") else None
    if release:
        return (_utc(day, *release),) * 2
    return _utc(day, *DAY_START), _utc(day, *DAY_END)


@lru_cache(maxsize=4096)
def timing(cause: str, effect: str) -> Timing:
    """`cause` olayı ile `effect` kapanışının aynı satırdaki sırası (sütun adları)."""
    wait = before = 0
    for day in SAMPLE_DAYS:
        first, last = _known(cause, day)
        close = close_utc(effect, day).to_pydatetime()
        wait |= close < last
        before |= close >= first
    return Timing(int(wait), int(before))


def together(cause: str, effect: str) -> bool:
    """İki seri yarım saat içinde mi kapanıyor (aynı borsa; Xetra ile Londra ya da Euro Stoxx). O ortak hareket "tepki"
    değildir; hangisinin önce kıpırdadığı günlük veride görünmez (`sameday`)."""
    if not cause.startswith("close:"):
        return False
    return any(abs(close_utc(cause, day) - close_utc(effect, day)) <= SAME_MOMENT for day in SAMPLE_DAYS)


def shifted(lag, wait: int) -> list[int]:
    """Tarifteki `[a, b]` penceresi, olaydan sonraki ilk kapanıştan sayılınca tablodaki satır gecikmesi."""
    return [int(lag[0]) + wait, int(lag[1]) + wait]
