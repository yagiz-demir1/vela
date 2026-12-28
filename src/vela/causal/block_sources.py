"""Blokların kaynakları (G-1614): o günlerde şirketle, faizle ya da dünyayla ilgili ne açıklandı.

Aynı günlerde olması neden olduğunu kanıtlamaz; ekran bunu yazar. Her kaynak satırlarını kendisi üretir (`earnings`, `filings`,
`headlines`, `rate_decisions`, `world`), `attach` bloklara dağıtır. Kapalı kaynak öbürlerini düşürmez (`gather`).

- Haber, duyulduktan sonraki ilk kapanışın gününe yazılır (`session`): New York'ta 16.05'teki bilanço ertesi günündür.
- Saati bilinmeyen haber ve dünya olayı bir işlem günü sonraki bloğa da kaynak olur (`late`).
- Sıra: şirketin kendi haberi, faiz kararı, kendi ülkesinin ve ABD'nin seçimi, öbür dünya olayları.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta

import pandas as pd

from vela.data import company_names, market_close
from vela.data.news import safe_url

MOST = 5  # blok başına
HEADLINES = 3
# 8-K maddeleri, önemli olan önce; listede olmayan madde (ekler, genel kurul, borç kaydı) tek başına kaynak sayılmaz.
ITEMS = ("2.02", "1.03", "5.01", "2.01", "1.05", "4.02", "5.02", "1.01", "1.02", "2.04", "2.05", "2.06", "3.01", "8.01", "7.01")
BANK = {"us": ("fed_faiz", "USD"), "tr": ("tcmb_faiz", "TRY"), "de": ("ecb_faiz", "EUR"), "uk": ("boe_faiz", "GBP"), "jp": ("boj_faiz", "JPY")}
# Faiz dosyası yürürlük gününü tutar. 2024–2026 takvimiyle karşılaştırıldı (27.12.2026): karar bu kadar önce açıklanıyor.
DECIDED = {"USD": pd.offsets.BDay(1), "TRY": pd.offsets.BDay(1), "JPY": pd.offsets.BDay(1), "EUR": pd.Timedelta(days=6), "GBP": pd.Timedelta(0)}
ROUTINE_ITEMS = {"7.01", "8.01"}  # tek başına bunlar olan bildirimi son bir yılda ROUTINE_A_YEAR kezden çok veren şirkette kaynak sayılmaz
ROUTINE_A_YEAR = 20  # ölçüldü: News Corp ~240 (günlük pay geri alımı), Capital One ~26 (aylık kart rakamı); şirketlerin çoğu 15'in altında
NEAR = 4  # gün: hafta sonu haberi pazartesi bloğuna yetişsin


def session(days: pd.DatetimeIndex, symbol: str, at: str) -> pd.Timestamp | None:
    """`at` anında duyulan haberin ilk yansıyabileceği işlem günü; fiyatların dışında kalıyorsa None."""
    moment = datetime.fromisoformat(at)
    day = pd.Timestamp(market_close.local_day(symbol, moment))
    if day < days[0]:
        return None
    row = int(days.searchsorted(day))
    if row < len(days) and days[row] == day and market_close.close_time(symbol, day) <= moment:
        row += 1
    return days[row] if row < len(days) else None


def _on(days: pd.DatetimeIndex, day: str | pd.Timestamp) -> pd.Timestamp | None:
    row = int(days.searchsorted(pd.Timestamp(day)))
    return days[row] if row < len(days) and pd.Timestamp(day) >= days[0] else None


def _placed(rows: Iterable[dict]) -> list[dict]:
    return [row for row in rows if row["session"] is not None]


def earnings(days: pd.DatetimeIndex, symbol: str, events: Iterable[dict]) -> list[dict]:
    """`events`: `corporate_actions` olayları."""
    return _placed({"kind": "earnings", "rank": 0, "date": row["date"], "url": "",
                    "session": session(days, symbol, row["at"]) if row.get("at") else _on(days, row["date"]), "late": not row.get("at"),
                    **{name: row.get(name) for name in ("eps_estimate", "eps_actual", "surprise_pct")}}
                   for row in events if row["type"] == "bilanco")


def filings(days: pd.DatetimeIndex, symbol: str, found: Iterable[dict]) -> list[dict]:
    """`found`: `company_filings.read`."""
    rows, plain = [], []
    for row in sorted(found, key=lambda row: row["at"]):
        code = next((item for item in ITEMS if item in row["codes"]), None)
        if code in ROUTINE_ITEMS:  # sıralamada en sondalar: yanında önemli madde yok
            plain = [day for day in plain if day > pd.Timestamp(row["at"][:10]) - pd.Timedelta(days=365)] + [pd.Timestamp(row["at"][:10])]
            if len(plain) > ROUTINE_A_YEAR:
                continue
        if code or row["title"]:
            rows.append({"kind": "filing", "rank": 1 + (ITEMS.index(code) / 100 if code else 0), "date": row["at"][:10], "code": code, "codes": row["codes"],
                         "title": row["title"], "url": safe_url(row["url"]), "session": session(days, symbol, row["at"]), "late": False})
    return _placed(rows)


def headlines(days: pd.DatetimeIndex, symbol: str, table: pd.DataFrame, blocks: Iterable[dict]) -> list[dict]:
    """Haber arşivinde (`headline_archive`) adı geçen şirketin başlıkları; olay başına günde bir başlık. Yalnız blokların günleri okunur."""
    wanted = pd.Series(False, index=table.index)
    for block in blocks:
        first = str((pd.Timestamp(block["start"]) - timedelta(days=NEAR)).date())
        wanted |= table["date"].between(first, block["end"])
    rows, seen = [], set()
    for row in table[wanted].sort_values("date", kind="stable").to_dict("records"):
        if symbol not in company_names.find(row["title"]):
            continue
        day, event = session(days, symbol, row["published_utc"] or row["seen_utc"]), row["event"] or row["url"]
        if (day, event) in seen:
            continue
        seen.add((day, event))
        orgs = int(row["orgs"] or 1)
        rows.append({"kind": "news", "rank": 2 - min(orgs, 99) / 100, "date": row["date"], "title": row["title"], "url": safe_url(row["url"]),
                     "orgs": orgs, "event": event, "session": day, "late": False})
    return _placed(rows)


def rate_decisions(days: pd.DatetimeIndex, home: str, calendar: Iterable[dict], stored: pd.Series) -> list[dict]:
    """Ülkenin merkez bankasının faizi değiştirdiği günler. `calendar`: ekonomik takvim; ondan önceki yıllar `stored`dan (faiz dosyası)."""
    bank, currency = BANK[home]
    meetings = [row for row in calendar if row["event"] == bank]
    first = min((row["date"] for row in meetings), default="9999")
    found = [(row["date"], float(row["actual"]), float(row["previous"])) for row in meetings if row["actual"] and row["previous"]]
    for (_, before), (day, level) in zip(stored.items(), stored.iloc[1:].items(), strict=False):
        decided = str((day - DECIDED[currency]).date())
        if decided < first:
            found.append((decided, float(level), float(before)))
    return _placed({"kind": "rate", "rank": 3, "date": day, "bank": bank, "points": round((level - before) * 100), "level": level, "url": "",
                    "session": _on(days, day), "late": False} for day, level, before in sorted(found) if abs(level - before) > 0.001)


def world(days: pd.DatetimeIndex, symbol: str, home: str, records: Iterable[dict]) -> list[dict]:
    """Olaylar ekranının kayıtları (`olaylar.json`)."""
    near = {"US", {"uk": "GB"}.get(home, home.upper())}
    return _placed({"kind": "world", "rank": 4 if record.get("country") in near else 6 if record["kind"] == "election" else 5,
                    "date": record["date"], "id": record["id"], "url": "", "late": True,
                    "session": session(days, symbol, record["known"]) if record.get("known") else _on(days, record["date"])}
                   for record in records)


def gather(readers: dict[str, Callable[[], list[dict]]]) -> tuple[list[dict], list[str]]:
    """(bütün satırlar, okunamayan kaynaklar)."""
    rows, missing = [], []
    for name, read in readers.items():
        try:
            rows += read()
        except Exception:  # kapalı kaynak blokları düşürmesin; ekran adını yazar
            missing.append(name)
    return rows, missing


def attach(days: pd.DatetimeIndex, blocks: list[dict], rows: list[dict]) -> list[list[dict]]:
    """Her bloğun kaynakları, önemli olan önce, en çok `MOST`. `days`: hissenin işlem günleri."""
    return [_of(days, block, rows) for block in blocks]


def _of(days: pd.DatetimeIndex, block: dict, rows: list[dict]) -> list[dict]:
    start, end = pd.Timestamp(block["start"]), pd.Timestamp(block["end"])
    day_before = days[max(0, int(days.searchsorted(start)) - 1)]
    found = sorted((row for row in rows if (day_before if row["late"] else start) <= row["session"] <= end), key=lambda row: (row["rank"], row["date"]))
    report = next((row for row in found if row["kind"] == "filing" and row.get("code") == "2.02"), None)
    if report and any(row["kind"] == "earnings" for row in found):  # bilanço ile onun bildirimi tek haberdir
        found = [{**row, "url": report["url"]} if row["kind"] == "earnings" else row for row in found if row is not report]
    told, kept = set(), []
    for row in found:
        if row["kind"] == "news":
            if row["event"] in told or len(told) == HEADLINES:
                continue
            told.add(row["event"])
        kept.append({name: value for name, value in row.items() if name not in ("session", "late", "rank", "event", "codes")})
    return kept[:MOST]
