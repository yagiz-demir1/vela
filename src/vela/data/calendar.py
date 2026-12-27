"""Ekonomik takvim: faiz kararları ve önemli veri açıklamaları (07.12, Haberler → Ekonomik takvim).

Her satır bir olaydır: resmi tarih (ve biliniyorsa saat), açıklanan değer (`actual`), bir önceki değer (`previous`)
ve ileride doldurulacak beklenti (`forecast`). Dosya tek bir CSV'dir (`takvim.csv`); GitHub her iş günü kaynaklardan
yeniler (`vela.data.calendar_fetch`, `.github/workflows/ekonomik-takvim.yml`, `kayit/takvim` dalı). Program dosyayı
oradan indirir (`vela.web.calendar_api`).

Nedensellik aşaması için tasarım: olay kodu (`event`) sabittir; aynı olayın bütün geçmişi aynı kodla durur.
`date` + `time_utc` olayın kamuya açıklandığı an olduğu için "o gün ne biliniyordu" sorusu geleceğe bakmadan
cevaplanabilir. Bir satırın `actual` değeri ilk yazıldığında bir daha değiştirilmez (`merge`): bundan sonra kaydedilen
satırlarda bu, ilk açıklanan değerdir. Geçmişe dönük ilk doldurmada ise kaynağın bugünkü (revize edilmiş olabilecek)
değeridir; hangi olayların revize edildiği `EVENTS` içindeki `revised` alanında yazar.
"""

from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass
from pathlib import Path
from vela.data.atomic import atomic_write_text

COLUMNS = ("id", "event", "country", "category", "title", "date", "time_utc", "period", "actual", "forecast",
           "previous", "unit", "source", "url")
COUNTRIES = {"TR": "Türkiye", "US": "ABD", "EA": "Euro bölgesi", "GB": "Birleşik Krallık", "JP": "Japonya"}
CATEGORIES = {"faiz": "Faiz kararı", "enflasyon": "Enflasyon", "istihdam": "İstihdam"}


@dataclass(frozen=True)
class Event:
    code: str
    country: str
    category: str
    title: str
    unit: str
    source: str
    url: str
    revised: bool = False  # kaynak geçmiş değerleri sonradan düzeltir mi (geçmiş satırlar bugünkü değeri taşır)


EVENTS = {event.code: event for event in (
    Event("fed_faiz", "US", "faiz", "Fed faiz kararı", "%", "Federal Reserve",
          "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    Event("ecb_faiz", "EA", "faiz", "ECB faiz kararı (mevduat faizi)", "%", "Avrupa Merkez Bankası",
          "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"),
    Event("boe_faiz", "GB", "faiz", "BoE faiz kararı", "%", "Bank of England",
          "https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates"),
    Event("boj_faiz", "JP", "faiz", "BoJ faiz kararı", "%", "Bank of Japan",
          "https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm"),
    Event("tcmb_faiz", "TR", "faiz", "TCMB faiz kararı (PPK)", "%", "TCMB",
          "https://www.tcmb.gov.tr/wps/wcm/connect/tr/tcmb+tr/main+menu/duyurular/takvim"),
    Event("us_tufe", "US", "enflasyon", "ABD TÜFE (yıllık)", "%", "BLS (takvim ve veri: FRED)",
          "https://fred.stlouisfed.org/releases/calendar?rid=10"),
    Event("us_istihdam", "US", "istihdam", "ABD tarım dışı istihdam (aylık değişim)", "bin kişi",
          "BLS (takvim ve veri: FRED)", "https://fred.stlouisfed.org/releases/calendar?rid=50", revised=True),
    Event("us_issizlik", "US", "istihdam", "ABD işsizlik oranı", "%", "BLS (takvim ve veri: FRED)",
          "https://fred.stlouisfed.org/releases/calendar?rid=50", revised=True),
    Event("ea_tufe", "EA", "enflasyon", "Euro bölgesi öncü enflasyon (yıllık)", "%", "Eurostat",
          "https://ec.europa.eu/eurostat/web/main/news/release-calendar", revised=True),
    Event("uk_tufe", "GB", "enflasyon", "Birleşik Krallık TÜFE (yıllık)", "%", "ONS",
          "https://www.ons.gov.uk/releasecalendar"),
    Event("tr_tufe", "TR", "enflasyon", "Türkiye TÜFE (yıllık)", "%", "TÜİK (değer: TCMB)",
          "https://www.tuik.gov.tr/Kurumsal/Veri_Takvimi"),
    # 2026 Ağustos'ta 2025 bazlı endekse geçildi: ilk doldurmada eski aylar bugünkü seriden hesaplanır.
    Event("jp_tufe", "JP", "enflasyon", "Japonya TÜFE (yıllık)", "%", "Japonya İstatistik Bürosu",
          "https://www.stat.go.jp/english/data/cpi/1582.htm", revised=True),
)}


# G-1832: dönemi yanlış yazılmış eski satırlar; birleştirmede atılır (doğrusu: `us_istihdam:2025-09`).
WRONG_IDS = frozenset({"us_istihdam:2025-10", "us_issizlik:2025-10"})
# G-1830: BIS serisi 18.09.2024'e kadar ana refinansman faizini taşıyordu; satırın adı mevduat faizi. Eski dosyadaki
# değerler birleştirmede mevduat faiziyle değiştirilir (açıklanan, önceki): iki faiz karışınca "sabit" karar indirim görünürdü.
CORRECTIONS = {
    "ecb_faiz:2024-01-25": ("4", "4"), "ecb_faiz:2024-03-07": ("4", "4"), "ecb_faiz:2024-04-11": ("4", "4"),
    "ecb_faiz:2024-06-06": ("3.75", "4"), "ecb_faiz:2024-07-18": ("3.75", "3.75"),
    "ecb_faiz:2024-09-12": ("3.5", "3.75"),
}
# Kurumun yıllık değişim açıklamadığı dönemler: BLS Ekim 2025 endeksini toplamadığı için Ekim 2026'nın yıllığı yok.
NOT_PUBLISHED = frozenset({"us_tufe:2026-10"})


def row_id(event: str, date: str, period: str = "") -> str:
    """Veri açıklamaları dönemle (tarih değişse de aynı satır), faiz kararları tarihle tanınır."""
    return f"{event}:{period or date}"


def make_row(event: str, date: str, *, time_utc: str = "", period: str = "", actual: str = "",
             previous: str = "", forecast: str = "") -> dict:
    """Katalogdaki bilgilerle tam bir satır."""
    info = EVENTS[event]
    return {"id": row_id(event, date, period), "event": event, "country": info.country, "category": info.category,
            "title": info.title, "date": date, "time_utc": time_utc, "period": period, "actual": actual,
            "forecast": forecast, "previous": previous, "unit": info.unit, "source": info.source, "url": info.url}


def _sort_key(row: dict) -> tuple:
    return (row["date"], row["time_utc"] or "99:99", row["event"])


def parse_csv(text: str) -> list[dict]:
    """CSV metni → satırlar. Başlık beklenen sütunları taşımıyorsa `ValueError` (ör. indirilen hata sayfası)."""
    reader = csv.DictReader(io.StringIO(text))
    missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"Takvim dosyası beklenen biçimde değil (eksik sütun: {', '.join(missing)}).")
    return [{column: (row.get(column) or "").strip() for column in COLUMNS} for row in reader]


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in sorted(rows, key=_sort_key):
        writer.writerow({column: row.get(column, "") for column in COLUMNS})
    return out.getvalue()


def load(path: str | os.PathLike) -> list[dict]:
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return []
    return parse_csv(path.read_text(encoding="utf-8"))


def save(rows: list[dict], path: str | os.PathLike) -> None:
    """Geçici dosyaya yazıp yerine koyar (yarım dosya kalmasın)."""
    atomic_write_text(path, to_csv(rows), newline="")


def merge(old: list[dict], new: list[dict], *, refreshed: set[str], today: str) -> list[dict]:
    """Eski dosyaya kaynaklardan gelen satırları ekler.

    - Aynı `id`: tarih, saat ve katalog alanları yeniden alınır (resmi takvim değişmiş olabilir); `actual` ve
      `previous` eskide doluysa korunur (ilk açıklanan değer değişmesin), boşsa yenisi yazılır.
    - `refreshed` içindeki (kaynağı bu çalışmada okunabilen) olayların bugünden sonraki eski satırları yeni listede
      yoksa silinir: resmi takvimden çıkan ya da tarihi değişen toplantı. Geçmiş satırlar hiç silinmez.
    - Kaynağı okunamayan olayların satırları olduğu gibi kalır.
    """
    old = [{**row, **dict(zip(("actual", "previous"), CORRECTIONS[row["id"]]))} if row["id"] in CORRECTIONS else row
           for row in old]
    fresh = {row["id"]: row for row in new}
    merged: dict[str, dict] = {}
    for row in old:
        if row["id"] in fresh or row["id"] in WRONG_IDS:
            continue
        if row["event"] in refreshed and row["date"] >= today:
            continue
        merged[row["id"]] = dict(row)
    for row_id_, row in fresh.items():
        previous = next((item for item in old if item["id"] == row_id_), None)
        combined = dict(row)
        if previous:
            for field in ("actual", "previous", "forecast"):
                if field == "previous" and row["date"] > today:
                    continue  # G-1196: gelecekteki olayın "önceki"si her çalışmada yeniden yazılır (arada karar çıkmış olabilir)
                held = field == "actual" and previous.get("actual") == previous.get("previous")
                if held and row.get("actual") and row["actual"] != previous["actual"]:
                    continue  # "sabit" yazılmış karar seride sonradan değişmiş göründü: gecikmeli yürürlük, yenisi geçerli
                if previous.get(field):
                    combined[field] = previous[field]
        merged[row_id_] = combined
    return sorted(merged.values(), key=_sort_key)


def fill_previous(rows: list[dict], today: str) -> list[dict]:
    """Önümüzdeki olaylarda "önceki" boşsa aynı olayın açıklanmış son değeri yazılır (piyasanın gördüğü önceki)."""
    last: dict[str, str] = {}
    out = []
    for row in sorted(rows, key=_sort_key):
        row = dict(row)
        if row["date"] > today and not row["previous"] and row["event"] in last:
            row["previous"] = last[row["event"]]
        if row["actual"]:
            last[row["event"]] = row["actual"]
        out.append(row)
    return out
