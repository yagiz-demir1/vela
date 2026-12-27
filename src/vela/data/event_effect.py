"""Olayların piyasa etkisi (G-1600): Haberler → Olaylar ekranındaki sayılar.

Ölçülen, olaydan sonraki harekettir; olayın o harekete neden olduğu anlamına gelmez (aynı günlerde başka haberler vardır).

- Taban: piyasanın olaydan önceki son kapanışı (`base_row`). Haberin yaklaşık saati belliyse (`known`) o saatten önce kapanan
  piyasada o günün kapanışı da "önce"dir: 11 Eylül 2001'de Tokyo kapanmıştı.
- `d1`, `d5`, `d20`: tabandan 1, 5 ve 20 işlem günü sonraki değişim (oran).
- `strength`: 5 günlük değişim, olaydan önceki 250 günün 5 günlük değişimlerinin standart sapmasının kaç katı.
  `UNUSUAL` katı ve üstü olağan dışıdır. Rastgele günlerin de yaklaşık beşte birinde beş piyasadan biri bunu aşar.
- `back`: fiyatın ilk haftadan sonra tabana ilk döndüğü işlem günü; `MEMORY` günde dönmediyse None (`watched`: kaç gün
  izlenebildi).

Bu ekran açıklama içindir ve 29.11.2024 sonrası fiyatı da okur; strateji testleri buradan sayı almaz.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from vela.data import market_close

WEEK, MONTH, MEMORY = 5, 20, 250
FIRST_ROW = MEMORY + WEEK  # taban satırından önce bir yıllık haftalık değişim ister
UNUSUAL = 2.0
PATH_BEFORE, PATH_AFTER = 20, 60  # küçük grafik: olaydan önce ve sonra kaç işlem günü
WORLD = ("^GSPC", "^GDAXI", "^N225", "BZ=F", "GC=F")
FEAR = "^VIX"  # Yağız 27.12: açılan olayda VIX de görünsün; öbürlerinden hep çok oynadığı için öne geçmez, en sonda durur
OIL, OLD_OIL = "BZ=F", "CL=F"  # Brent'in fiyatı 2007'de başlar; öncesinde WTI
OWN_INDEX = {"US": "^GSPC", "GB": "^FTSE", "DE": "^GDAXI", "FR": "^FCHI", "JP": "^N225", "IN": "^BSESN", "CN": "000001.SS"}
SYMBOLS = tuple(dict.fromkeys((*WORLD, FEAR, OLD_OIL, *OWN_INDEX.values())))
# Yahoo'nun günlük vadeli kapanışı oturum sonu (17.00) değil uzlaşma fiyatıdır. Ölçüm 26.12.2026, 19–21 gün, o saatteki
# fiyattan ortanca fark: altın 13.30'da 0,8 bp (17.00'de 34), WTI 14.30'da 3,9 bp (21). Brent de en çok 14.30'a uyuyor.
SETTLEMENT = {"GC=F": "13:30", "BZ=F": "14:30", "CL=F": "14:30"}
YIELDS = {"^TNX"}
NEW_YORK = ZoneInfo("America/New_York")


def _close_time(symbol: str, day: pd.Timestamp) -> datetime:
    clock = SETTLEMENT.get(symbol)
    if clock is None:
        return market_close.close_time(symbol, day)
    hour, minute = map(int, clock.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=NEW_YORK).astimezone(UTC)


def finished(close: pd.Series, symbol: str, now: datetime) -> pd.Series:
    """Bitmemiş son gün atılır: gün içindeki fiyat kapanış değildir, 1 günlük sayı akşama kadar değişirdi."""
    if len(close) and not market_close.is_final(symbol, close.index[-1], now):
        return close.iloc[:-1]
    return close


def base_row(index: pd.DatetimeIndex, symbol: str, day: str, known: str | None = None) -> int:
    """Olaydan önceki son kapanışın satırı (yoksa −1). `known`: haberin duyulduğu an, "2001-09-11T12:46Z"."""
    row = int(index.searchsorted(pd.Timestamp(day))) - 1
    if known is None:
        return row
    moment = datetime.fromisoformat(known)
    same_day = row + 1
    if same_day < len(index) and index[same_day] == pd.Timestamp(day) and _close_time(symbol, index[same_day]) <= moment:
        return same_day
    return row


def market_effect(close: pd.Series, base: int) -> dict | None:
    """Bir piyasanın `base` satırından sonraki hareketi. Öncesinde bir yıl ya da sonrasında bir gün fiyat yoksa None."""
    if base < FIRST_ROW or base + 1 >= len(close):
        return None
    logs = np.log(close.to_numpy(dtype=float)[base - MEMORY - WEEK + 1: base + MEMORY + 1])
    here = MEMORY + WEEK - 1
    before, after = logs[: here + 1], logs[here + 1:] - logs[here]

    def change(days: int) -> float | None:
        return round(float(np.expm1(after[days - 1])), 4) if len(after) >= days else None

    strength = back = None
    if len(after) >= WEEK:
        week = after[WEEK - 1]
        usual = float((before[WEEK:] - before[:-WEEK]).std(ddof=1))
        strength = round(abs(float(week)) / usual, 2) if usual > 0 else None
        returned = np.flatnonzero(after[WEEK:] * np.sign(week) <= 0)
        back = WEEK + 1 + int(returned[0]) if len(returned) else None
    return {"d1": change(1), "d5": change(WEEK), "d20": change(MONTH), "strength": strength,
            "unusual": strength is not None and strength >= UNUSUAL, "back": back, "watched": len(after)}


def path(close: pd.Series, base: int) -> dict:
    """Küçük grafik: işlem günlerinin tabana göre değişimi; `path_at`: tabanın sırası (orada değer 0'dır)."""
    first = max(0, base - PATH_BEFORE)
    part = close.iloc[first: base + PATH_AFTER + 1] / close.iloc[base] - 1
    return {"path": [round(float(value), 4) for value in part], "path_at": base - first}


def effects(records: list[dict], closes: dict[str, pd.Series]) -> dict[str, list[dict]]:
    """Kayıt → ölçülebilen piyasalar. Seçimde önce ülkenin kendi endeksi; kalanı en güçlü hareketten başlar, VIX en
    sondadır. Ayrıntılı listenin kaydında (`kind` "detail") yalnız kendi piyasaları (`markets`) ölçülür: küçük olayda beş
    dünya piyasasından biri şansla da çok oynar. Her satırda küçük grafiği de (`path`) vardır. `closes`: sembol →
    pozitif, tarih sıralı günlük kapanış."""
    result = {}
    for record in records:
        detail = record["kind"] == "detail"
        index = OWN_INDEX.get(record.get("country", ""))
        own = record.get("markets", []) if detail else [index] if index else []
        rows = []
        for symbol in dict.fromkeys([*own, *(() if detail else WORLD)]):
            row = measured(symbol, record, closes)
            if row and all(row["symbol"] != other["symbol"] for other in rows):  # Brent yerine WTI ölçüldüyse WTI ikinci kez yazılmaz
                rows.append({**row, "own": symbol in own})
        rows.sort(key=lambda row: (not row["own"], -(row["strength"] or 0)))
        if rows and not detail and (fear := measured(FEAR, record, closes)):
            rows.append({**fear, "own": False})
        for row in rows:
            row |= path(closes[row["symbol"]], row["base"])
            if row["symbol"] in YIELDS:
                in_points(row, float(closes[row["symbol"]].iloc[row["base"]]))
            row["base"] = closes[row["symbol"]].index[row["base"]].strftime("%Y-%m-%d")
        result[record["id"]] = rows
    return result


def in_points(row: dict, base: float) -> None:
    """Tahvil getirisinin değişimi yüzde değil puandır: %4,00 → %4,20 = +0,20. `strength` değişmez."""
    def points(value: float | None) -> float | None:
        return None if value is None else round(value * base, 4)

    row |= {key: points(row[key]) for key in ("d1", "d5", "d20")} | {"path": [points(value) for value in row["path"]], "points": True}


def measured(symbol: str, record: dict, closes: dict[str, pd.Series]) -> dict | None:
    """Kaydın bir piyasadaki hareketi (`trade_day`: tepkinin ilk işlem günü olay gününden ayrıysa); `symbol` ölçülen sembol, `base` taban satırıdır. Brent'in yetmediği yerde WTI."""
    close = closes.get(symbol)
    if close is not None:
        base = base_row(close.index, symbol, record.get("trade_day", record["date"]), record.get("known"))
        effect = market_effect(close, base)
        if effect:
            return {"symbol": symbol, "base": base, **effect}
    return measured(OLD_OIL, record, closes) if symbol == OIL else None
