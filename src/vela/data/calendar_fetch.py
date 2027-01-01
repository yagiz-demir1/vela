"""Ekonomik takvimi resmi kaynaklardan yeniler (07.12; olay listesi ve dosya biçimi `vela.data.calendar`).

Kullanım: `python -m vela.data.calendar_fetch --file takvim.csv` (GitHub iş akışı çalıştırır; internete çıkar).

Kaynaklar (hepsi anahtar istemez; 07.12.2026'da GitHub makinesinden denendi):
- Toplantı tarihleri: Fed (FOMC takvimi), ECB (Yönetim Konseyi takvimi ve yıllık karar listeleri), BoE (MPC
  tarihleri), BoJ (MPM takvimi), TCMB (PPK ve rapor takvimi). Hepsi bankanın kendi sayfası.
- Karar sonrası faiz (G-1830): bankanın kendi kaynağı. Fed: FRED `DFEDTARU`/`DFEDTARL` (hedef aralığın ortası yazılır);
  ECB: karar metni (aynı gün) ve veri API'si; BoE: `IUDBEDR` serisi; TCMB: "1 Hafta Repo" tablosu; BoJ: ana sayfadaki
  faiz ve yürürlük günü. Biri okunamazsa yedek: BIS `WS_CBPOL` (23.12.2026'da günlerce 503 verdi).
- ABD TÜFE ve istihdam açıklama tarihleri: FRED açıklama takvimi (BLS takvimini aynen verir; saatler Chicago
  saatiyle yazılır, burada UTC'ye çevrilir). Değerler: FRED `CPIAUCNS` (mevsimsellikten arındırılmamış endeks, yıllık
  değişim), `PAYEMS` (aylık fark, bin kişi), `UNRATE`.
- Euro bölgesi öncü enflasyon: Eurostat açıklama takvimi (iCal) ve ECB veri API'sindeki Eurostat HICP serisi
  `HICP.M.U2.N.000000.4D0.ANR` (yıllık değişim; 2026'dan beri yeni yöntem, Eurostat'ın eski `prc_hicp_manr` tablosu
  2025'te bitiyor). Önce öncü tahmin, sonra kesin değer yazılır; dosyada ilk yazılan kalır.
- Birleşik Krallık TÜFE: ONS TÜFE bülteninin önceki yayınlar ve son yayın sayfaları (yayın günleri ve sonraki yayın
  günü), ONS yayın takvimi araması (daha ilerideki günler) ve ONS `D7G7` serisi (yıllık değişim).
- Türkiye TÜFE (08.12): tarihler TÜİK ulusal veri yayımlama takviminin yıllık listesinden (takvim sayfasının kendi
  kullandığı JSON; İstanbul saati, açıklanmış ve açıklanacak bültenler), değerler TCMB'nin "Tüketici Fiyatları"
  sayfasındaki tablodan (TÜİK'in açıkladığı yıllık değişim; anahtarsız EVDS yok).
- Japonya TÜFE (08.12): tarihler İstatistik Bürosu'nun yayın takviminden ("Schedule of Release", bu yıl ve gelecek
  yıl), değerler bürosunun uzun dönem CSV'lerinden (genel endeks; yıllık değişim 2025 bazlı seriden, o seride yoksa
  2020 bazlı seriden hesaplanır). Açıklama saati 08:30 (Tokyo).

Kaynaklarda olmayanlar: piyasa beklentileri (resmi bir kaynağı yok).

Güvenlik ağları: bir kaynak okunamaz ya da beklenen biçimde değilse o olayların eski satırları olduğu gibi kalır;
bir toplantı listesi akla yatkın değilse (ör. yılda 4'ten az toplantı) yazılmaz. Bir kaynağın hatası diğerlerini
durdurmaz; biri bile başarısızsa çıkış kodu 1 olur. Bir olayın ileri tarihi yoksa ya da açıklanmış olması gereken değer
günlerdir boşsa da çıkış kodu 1 olur (G-1831, `problems`): veri eksikken iş akışı yeşil kalmasın.
Kaynakta henüz olmayan 2027 tarihleri ve istisnalar: `vela.data.calendar_dates`.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Sequence
from zoneinfo import ZoneInfo

from vela.data import calendar, calendar_dates, download

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; vela/1.0; +https://github.com/yagiz-demir1/vela)",
           "Accept": "text/html,application/json,text/calendar,text/csv,*/*"}
HISTORY_START = "2024-01-01"  # bundan eski olaylar alınmaz (kaynakların çoğu da daha eskisini vermiyor)

URLS = {
    "fed": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
    "ecb": "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html",
    "ecb_kararlar": "https://www.ecb.europa.eu/press/govcdec/mopo/{year}/html/index_include.en.html",
    "boe": "https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates",
    "boj": "https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm",
    "tcmb": "https://www.tcmb.gov.tr/wps/wcm/connect/tr/tcmb+tr/main+menu/duyurular/takvim",
    "fed_faiz": "https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd=2023-01-01",
    "ecb_faiz": ("https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV"
                 "?format=csvdata&detail=dataonly&startPeriod=2023-01-01"),
    "ecb_karar": "https://www.ecb.europa.eu{path}",
    "boe_faiz": ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes"
                 "&Datefrom=01/Jan/2023&Dateto=now&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"),
    "boj_faiz": "https://www.boj.or.jp/en/index.htm",
    "tcmb_faiz": ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/"
                  "Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo"),
    "bis": "https://stats.bis.org/api/v1/data/WS_CBPOL/D.{area}?format=csv&startPeriod=2023-01-01&detail=dataonly",
    "fred_takvim": "https://fred.stlouisfed.org/releases/calendar?rid={rid}&y={year}",
    "fred_seri": "https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}",
    "eurostat_takvim": "https://ec.europa.eu/eurostat/o/calendars/eventsIcal?theme=0&category=0",
    "ecb_hicp": ("https://data-api.ecb.europa.eu/service/data/HICP/M.U2.N.000000.4D0.ANR"
                 "?format=csvdata&startPeriod=2022-01"),
    "ons_son": "https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/latest",
    "ons_onceki": ("https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/"
                   "previousreleases"),
    "ons_yaklasan": ("https://api.beta.ons.gov.uk/v1/search/releases?query=%22Consumer+price+inflation%2C+UK%22"
                     "&release-type=type-upcoming&limit=50&offset={offset}"),
    "ons_seri": "https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7g7/mm23/data",
    "tuik_takvim": "https://www.tuik.gov.tr/Kurumsal/GetYillikHaberBulteniListesi?yil={year}",
    "tcmb_tufe": ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/"
                  "Tuketici+Fiyatlari"),
    "jp_takvim": "https://www.stat.go.jp/english/data/cpi/1582.htm",
    "jp_seri": "https://www.stat.go.jp/data/cpi/{base}/csv/zmi{base}aa.csv",
}
TUIK_CPI_TITLE = "Tüketici Fiyat Endeksi (TÜFE)"
JP_TIME = ("08:30", "Asia/Tokyo")
JP_BASES = ("2025", "2020")  # yeni baz önce: yıllık değişim o seride hesaplanabiliyorsa oradan

# Karar saatleri (yerel saat; bankaların duyurduğu sabit saat). BoJ'un sabit saati yok: boş kalır.
DECISION_TIMES = {
    "fed_faiz": ("14:00", "America/New_York"),
    "ecb_faiz": ("14:15", "Europe/Berlin"),
    "boe_faiz": ("12:00", "Europe/London"),
    "tcmb_faiz": ("14:00", "Europe/Istanbul"),
}
# Karar en geç bu kadar gün içinde günlük faiz serisinde görülür: ECB kararı ertesi haftanın çarşamba günü, BoJ kararı
# birkaç iş günü sonra yürürlüğe girer (BIS serisinde 18.09.2026 kararı 24.09'da görünüyor).
EFFECT_DAYS = 10
# G-1196: bu bankaların kararı aynı gün ya da ertesi iş günü yürürlükte (hafta sonu payıyla 4 gün): sabit bırakılan
# karar 10 gün "bekleniyor" görünmesin.
QUICK_EFFECT_DAYS = {"fed_faiz": 4, "boe_faiz": 4, "tcmb_faiz": 4}
# G-1830: bankanın kendi kaynağında karar bu kadar gün içinde görünür (Fed ertesi gün, BoE aynı gün; TCMB ve BoJ
# sayfası yalnız değişiklikleri yazdığı için "sabit" demeden önce kısa bir pay bırakılır). ECB'nin son kararı metinden okunur.
OWN_EFFECT_DAYS = {"fed_faiz": 1, "ecb_faiz": EFFECT_DAYS, "boe_faiz": 1, "tcmb_faiz": 2, "boj_faiz": 4}
# G-1831: bu kadar gün geçtiği halde değeri boş olan olay iş akışını kırmızı yapar (daha eski boşluklara bakılmaz).
LATE_DAYS = 6
LATE_LOOKBACK_DAYS = 60
BIS_AREAS = {"fed_faiz": "US", "ecb_faiz": "XM", "boe_faiz": "GB", "boj_faiz": "JP", "tcmb_faiz": "TR"}
MIN_MEETINGS_PER_YEAR = 4  # akıl kontrolü: bir yılda bundan az toplantı okunursa sayfa biçimi değişmiş sayılır

EN_MONTHS = {name: number for number, names in enumerate(
    (("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"),
     ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
     ("dec", "december")), start=1) for name in names}
TR_MONTHS = {name: number for number, name in enumerate(
    ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"),
    start=1)}


# ---------- yardımcılar ----------

def _text(fragment: str) -> str:
    """HTML parçası → düz metin (etiketler atılır, boşluklar teke iner)."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _month(name: str) -> int:
    key = name.strip().strip(".").lower()
    if key in EN_MONTHS:
        return EN_MONTHS[key]
    raise ValueError(f"Ay adı tanınmadı: {name!r}")


def to_utc(day: str, clock: str, zone: str) -> str:
    """Yerel gün ve saat → UTC saat "SS:DD" (yaz saati dahil). Gün değişmez varsayılır (bütün saatler gündüz)."""
    local = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=ZoneInfo(zone))
    return local.astimezone(timezone.utc).strftime("%H:%M")


def to_utc_moment(day: str, clock: str, zone: str) -> tuple[str, str]:
    """Yerel gün ve saat → (UTC gün, UTC saat). Gün değişebilir: Tokyo 08:30 bir önceki günün 23:30'u (UTC)."""
    moment = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%d"), moment.strftime("%H:%M")


def _previous_month(day: str) -> str:
    year, month = int(day[:4]), int(day[5:7])
    year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return f"{year:04d}-{month:02d}"


def _check_meetings(dates: list[str], label: str) -> list[str]:
    """Toplantı listesi akla yatkın mı: boş değil ve listelenen her tam yılda en az `MIN_MEETINGS_PER_YEAR` toplantı."""
    if not dates:
        raise ValueError(f"{label}: sayfada toplantı tarihi bulunamadı (sayfa biçimi değişmiş olabilir).")
    years: dict[str, int] = {}
    for day in dates:
        years[day[:4]] = years.get(day[:4], 0) + 1
    thin = [year for year, count in years.items() if count < MIN_MEETINGS_PER_YEAR and year != max(years)]
    if thin:
        raise ValueError(f"{label}: {', '.join(thin)} yılında {MIN_MEETINGS_PER_YEAR}'ten az toplantı okundu.")
    return sorted(set(dates))


# ---------- toplantı takvimleri ----------

def parse_fed(page: str) -> list[str]:
    """FOMC takvimi → karar günleri (toplantının son günü). Ör. "January" + "27-28" → 2026-01-28;
    "Apr/May" + "30-1" → 1 Mayıs. Not oylaması ya da olağanüstü toplantı satırları ("(notation vote)") alınmaz."""
    heads = [(match.start(), int(match.group(1))) for match in re.finditer(r"(\d{4}) FOMC Meetings", page)]
    dates = []
    for index, (start, year) in enumerate(heads):
        end = heads[index + 1][0] if index + 1 < len(heads) else len(page)
        block = page[start:end]
        months = re.findall(r'fomc-meeting__month[^"]*"[^>]*>\s*<strong>([^<]+)</strong>', block)
        days = re.findall(r'fomc-meeting__date[^"]*"[^>]*>([^<]+)<', block)
        for month_text, day_text in zip(months, days):
            if re.search(r"notation|unscheduled|conference call", day_text, re.I):
                continue
            numbers = re.findall(r"\d+", day_text)
            if not numbers:
                continue
            month_parts = [part for part in re.split(r"[/-]", month_text) if part.strip()]
            month = _month(month_parts[-1])
            dates.append(date(year, month, int(numbers[-1])).isoformat())
    return _check_meetings(dates, "Fed")


def parse_ecb(page: str) -> list[str]:
    """ECB Yönetim Konseyi takvimi → para politikası kararı günleri ("monetary policy meeting", iki günlükse 2. gün).
    Sayfa sadece önümüzdeki toplantıları verir; geçmiş toplantılar dosyada birikir."""
    dates = []
    for day_text, what in re.findall(r"<dt>\s*([\d/]+)\s*</dt>\s*<dd>(.*?)</dd>", page, re.S):
        what = _text(what).lower()
        if "monetary policy meeting" not in what or "non-monetary" in what or "day 1" in what:
            continue
        day, month, year = (int(part) for part in day_text.split("/"))
        dates.append(date(year, month, day).isoformat())
    if not dates:
        raise ValueError("ECB: sayfada para politikası toplantısı bulunamadı (sayfa biçimi değişmiş olabilir).")
    # Sayfa bazen 1. günü "(Day 1)" yazmadan verir (ör. 11/10/2028): ardışık iki günden sadece ikincisi karar günüdür.
    unique = sorted(set(dates))
    following = {(date.fromisoformat(day) - timedelta(days=1)).isoformat() for day in unique}
    return [day for day in unique if day not in following]


def parse_ecb_decisions(page: str) -> list[str]:
    """ECB'nin yıllık "Monetary policy decisions" listesi → geçmiş karar günleri (`<dt isoDate="2026-10-29">`)."""
    dates = []
    for day, body in re.findall(r'<dt isoDate="(\d{4}-\d{2}-\d{2})">.*?</dt>\s*<dd>(.*?)</dd>', page, re.S):
        title = re.search(r'<div class="title">(.*?)</div>', body, re.S)
        if title and _text(title.group(1)) == "Monetary policy decisions":
            dates.append(day)
    return sorted(set(dates))


def parse_boe(page: str) -> list[str]:
    """BoE MPC tarihleri → karar günleri. Her yılın tablosu "<yıl> confirmed dates" (ya da provisional) başlığının
    altındadır; satırlar "Thursday 5 February"."""
    dates = []
    for match in re.finditer(r"<h2[^>]*>\s*(\d{4}) (?:confirmed|provisional) dates\s*</h2>\s*<table(.*?)</table>",
                             page, re.S | re.I):
        year = int(match.group(1))
        for cell in re.findall(r"<tr>\s*<td>(.*?)</td>", match.group(2), re.S):
            found = re.search(r"(\d{1,2})\s+([A-Za-z]+)", _text(cell))
            if found:
                dates.append(date(year, _month(found.group(2)), int(found.group(1))).isoformat())
    return _check_meetings(dates, "BoE")


def parse_boj(page: str) -> list[str]:
    """BoJ MPM takvimi → karar günleri (toplantının son günü). Satırın ilk hücresi "Jan. 22 (Thurs.), 23 (Fri.)";
    yıl tablo başlığından ("Table : 2026")."""
    dates = []
    for match in re.finditer(r"<caption[^>]*>\s*Table\s*:\s*(\d{4})\s*</caption>(.*?)</table>", page, re.S):
        year = int(match.group(1))
        for cell in re.findall(r"<tr>\s*<td[^>]*>(.*?)</td>", match.group(2), re.S):
            text = re.sub(r"\[PDF[^\]]*\]", "", _text(cell))
            found = re.match(r"([A-Za-z]+)\.?\s+(\d{1,2})", text)
            if not found:
                continue
            month = _month(found.group(1))
            day = int(re.findall(r"(\d{1,2})\s*\(", text)[-1]) if "(" in text else int(found.group(2))
            dates.append(date(year, month, day).isoformat())
    return _check_meetings(dates, "BoJ")


def parse_tcmb(page: str) -> list[str]:
    """TCMB takvimi → PPK karar günleri: "PARA POLİTİKASI KURULU TOPLANTILARI" tablosunun ilk sütunu ("22 Ocak 2026")."""
    table = re.search(r'<table[^>]*id="midTable"[^>]*>(.*?)</table>', page, re.S)
    if not table:
        raise ValueError("TCMB: PPK tablosu bulunamadı (sayfa biçimi değişmiş olabilir).")
    dates = []
    for cell in re.findall(r"<tr>\s*<td[^>]*>(.*?)</td>", table.group(1), re.S):
        found = re.search(r"(\d{1,2})\s+(\w+)\s+(\d{4})", _text(cell))
        if found and found.group(2).lower() in TR_MONTHS:
            dates.append(date(int(found.group(3)), TR_MONTHS[found.group(2).lower()], int(found.group(1))).isoformat())
    return _check_meetings(dates, "TCMB")


MEETING_PARSERS: dict[str, tuple[str, Callable[[str], list[str]]]] = {
    "fed_faiz": ("fed", parse_fed), "ecb_faiz": ("ecb", parse_ecb), "boe_faiz": ("boe", parse_boe),
    "boj_faiz": ("boj", parse_boj), "tcmb_faiz": ("tcmb", parse_tcmb),
}


# ---------- veri açıklama takvimleri ----------

def parse_fred_calendar(page: str) -> list[tuple[str, str]]:
    """FRED açıklama takvimi → (gün, Chicago saati "SS:DD"). Gün satırı "Tuesday January 13, 2026", altında "7:30 am"."""
    out = []
    pattern = re.compile(r"<span[^>]*>\s*[A-Za-z]+ ([A-Za-z]+) (\d{1,2}), (\d{4})\s*</span>(.*?)(?=<span[^>]*>\s*[A-Za-z]+ "
                         r"[A-Za-z]+ \d{1,2}, \d{4}\s*</span>|</tbody>)", re.S)
    for month, day, year, rest in pattern.findall(page):
        clock = re.search(r"(\d{1,2}):(\d{2})\s*(am|pm)", rest, re.I)
        hhmm = ""
        if clock:
            hour = int(clock.group(1)) % 12 + (12 if clock.group(3).lower() == "pm" else 0)
            hhmm = f"{hour:02d}:{clock.group(2)}"
        out.append((date(int(year), _month(month), int(day)).isoformat(), hhmm))
    return out


def parse_ical_dates(text: str, summary: str) -> list[str]:
    """iCal metni → başlığı tam olarak `summary` olan olayların günleri."""
    out = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        title = re.search(r"^SUMMARY:(.*)$", block, re.M)
        start = re.search(r"^DTSTART[^:]*:(\d{8})", block, re.M)
        if title and start and title.group(1).strip().replace("\\,", ",") == summary:
            day = start.group(1)
            out.append(f"{day[:4]}-{day[4:6]}-{day[6:]}")
    return sorted(set(out))


ONS_TIME = ("07:00", "Europe/London")  # ONS TÜFE bülteni sabah 07:00'de (İngiltere saati) yayımlanır


def _day_en(text: str) -> str:
    """"18 November 2026" → "2026-11-18"."""
    day, month, year = text.split()
    return date(int(year), _month(month), int(day)).isoformat()


def parse_ons_previous(page: str) -> list[tuple[str, str]]:
    """ONS TÜFE bülteninin önceki yayınlar sayfası → (dönem "YYYY-AA", yayın günü).
    Satırlar "Consumer price inflation, UK: October 2026 ... Released on 18 November 2026"."""
    text = _text(page)
    out = []
    for month, year, released in re.findall(
            r"Consumer price inflation, UK: ([A-Za-z]+) (\d{4}) Released on (\d{1,2} [A-Za-z]+ \d{4})", text):
        out.append((f"{int(year):04d}-{_month(month):02d}", _day_en(released)))
    return out


def parse_ons_latest(page: str) -> tuple[str, str, str]:
    """ONS son TÜFE bülteni → (dönem, yayın günü, sonraki yayın günü). Sonraki yayın bir sonraki ayın verisidir."""
    text = _text(page)
    title = re.search(r"Consumer price inflation, UK: ([A-Za-z]+) (\d{4})", text)
    released = re.search(r"Release date: (\d{1,2} [A-Za-z]+ \d{4})", text)
    following = re.search(r"Next release: (\d{1,2} [A-Za-z]+ \d{4})", text)
    if not (title and released):
        raise ValueError("ONS: son bültenin dönemi ya da yayın günü bulunamadı (sayfa biçimi değişmiş olabilir).")
    period = f"{int(title.group(2)):04d}-{_month(title.group(1)):02d}"
    return period, _day_en(released.group(1)), _day_en(following.group(1)) if following else ""


def _next_month(period: str) -> str:
    year, month = int(period[:4]), int(period[5:7])
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return f"{year:04d}-{month:02d}"


def parse_tuik_calendar(text: str, title: str = TUIK_CPI_TITLE) -> list[tuple[str, str, str]]:
    """TÜİK yıllık bülten listesi (JSON) → (dönem "YYYY-AA", gün, İstanbul saati "SS:DD"), adı `title` olanlar.
    Açıklanmış (`yayindaOlanlarList`) ve açıklanacak (`yayindaOlmayanlarList`) bültenlerin ikisi de okunur.
    Satır: {"adi": "Tüketici Fiyat Endeksi (TÜFE)", "donemi": "Kasım 2026", "gTarih": "2026-12-03T10:00:00"}."""
    data = json.loads(text)
    if not isinstance(data, dict) or "yayindaOlanlarList" not in data:
        raise ValueError("TÜİK: takvim listesi beklenen biçimde değil.")
    out = []
    for key in ("yayindaOlanlarList", "yayindaOlmayanlarList"):
        for item in data.get(key) or []:
            if (item.get("adi") or "").strip() != title:
                continue
            found = re.fullmatch(r"(\w+) (\d{4})", (item.get("donemi") or "").strip())
            moment = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})", item.get("gTarih") or "")
            if not (found and moment) or found.group(1).lower() not in TR_MONTHS:
                continue
            period = f"{int(found.group(2)):04d}-{TR_MONTHS[found.group(1).lower()]:02d}"
            out.append((period, moment.group(1), moment.group(2)))
    return sorted(set(out))


def parse_tcmb_cpi(page: str) -> dict[str, float]:
    """TCMB "Tüketici Fiyatları" tablosu → {"YYYY-AA": yıllık % değişim}. Satır: "11-2026 | 30.08 | 1.11"."""
    out = {}
    for month, year, annual in re.findall(r"<td[^>]*>\s*(\d{2})-(\d{4})\s*</td>\s*<td[^>]*>\s*(-?[\d.,]+)\s*</td>", page):
        out[f"{year}-{month}"] = float(annual.replace(",", "."))
    if not out:
        raise ValueError("TCMB: TÜFE tablosu bulunamadı (sayfa biçimi değişmiş olabilir).")
    return out


def parse_jp_schedule(page: str) -> list[tuple[str, str]]:
    """Japonya TÜFE yayın takvimi → (dönem, yayın günü). Tablonun ilk iki sütunu (Japonya): "December, 2025" |
    "January 23, 2026"; yıl yazılmayan satırlar bir önceki satırın yılını sürdürür ("January, 2026" | "February 20")."""
    table = re.search(r'<table[^>]*class="datatable".*?</table>', page, re.S)
    if not table:
        raise ValueError("Japonya: yayın takvimi tablosu bulunamadı (sayfa biçimi değişmiş olabilir).")
    out = []
    survey_year = release_year = None
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.S):
        cells = [_text(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) < 2:
            continue
        survey = re.fullmatch(r"([A-Za-z]+),?\s*(\d{4})?", cells[0])
        release = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2})(?:,\s*(\d{4}))?", cells[1])
        if not (survey and release):
            continue
        survey_year = int(survey.group(2)) if survey.group(2) else survey_year
        release_year = int(release.group(3)) if release.group(3) else release_year
        if survey_year is None or release_year is None:
            continue
        month = _month(survey.group(1))
        if month == 1 and not survey.group(2) and out and out[-1][0].endswith("-12"):
            survey_year += 1  # Aralık'tan sonra yılı yazılmamış Ocak
        release_month = _month(release.group(1))
        if not release.group(3) and out and release_month < int(out[-1][1][5:7]):
            release_year += 1
        out.append((f"{survey_year:04d}-{month:02d}", date(release_year, release_month, int(release.group(2))).isoformat()))
    if not out:
        raise ValueError("Japonya: yayın takviminde satır okunamadı.")
    return out


def parse_jp_index(text: str) -> dict[str, float]:
    """İstatistik Bürosu uzun dönem CSV'si → {"YYYY-AA": genel endeks}. Veri satırları "202610,103.052,..."
    (ilk sütun yıl-ay, ikincisi "All items"); üstteki başlık satırları atlanır."""
    out = {}
    for line in text.splitlines():
        found = re.match(r"\s*(\d{4})(\d{2})\s*,\s*([\d.]+)\s*,", line)
        if found:
            out[f"{found.group(1)}-{found.group(2)}"] = float(found.group(3))
    if not out:
        raise ValueError("Japonya: endeks dosyasında aylık değer yok.")
    return out


def yoy_from_bases(indexes: list[dict[str, float]], period: str) -> str:
    """Yıllık değişim, iki ayı da içeren ilk seriden (yeni baz önce)."""
    for index in indexes:
        value = yoy(index, period)
        if value:
            return value
    return ""


def parse_ons_upcoming(text: str) -> list[tuple[str, str]]:
    """ONS yayın takvimi araması (JSON) → (dönem, yayın günü): yalnız ana TÜFE bülteni, iptal edilenler hariç."""
    out = []
    for release in json.loads(text)["releases"]:
        info = release["description"]
        title = re.fullmatch(r"Consumer price inflation, UK: ([A-Za-z]+) (\d{4})", info["title"].strip())
        if title and not info.get("cancelled"):
            out.append((f"{int(title.group(2)):04d}-{_month(title.group(1)):02d}", info["release_date"][:10]))
    return out


# ---------- bankaların kendi faiz kaynakları (G-1830) ----------

@dataclass(frozen=True)
class BankRates:
    """Günlük (ya da yalnız değişiklik günlerini taşıyan) faiz serisi, kararın seride görünme süresi ve
    karar metninden okunan değerler (gün → faiz; seriden önce gelir)."""
    series: dict[str, float]
    effect_days: int
    announced: dict[str, float] = field(default_factory=dict)


def parse_fred_daily(text: str) -> dict[str, float]:
    """FRED grafik CSV'si → {gün: değer} (günlük seriler)."""
    out = {}
    rows = csv.reader(io.StringIO(text))
    next(rows, None)
    for row in rows:
        if len(row) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0]) and row[1].strip() not in ("", "."):
            out[row[0]] = float(row[1])
    if not out:
        raise ValueError("FRED: günlük seride değer yok.")
    return out


def parse_boe_rate(text: str) -> dict[str, float]:
    """BoE veri tabanı CSV'si (DATE,IUDBEDR; "17 Dec 2026,4") → {gün: faiz}."""
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 2 and re.fullmatch(r"\d{1,2} [A-Za-z]{3} \d{4}", row[0].strip()) and row[1].strip():
            out[_day_en(row[0].strip())] = float(row[1])
    if not out:
        raise ValueError("BoE: faiz serisinde değer yok.")
    return out


def parse_ecb_decision_links(page: str) -> dict[str, str]:
    """ECB'nin yıllık karar listesi → {karar günü: karar metninin (İngilizce) yolu}."""
    out = {}
    for day, body in re.findall(r'<dt isoDate="(\d{4}-\d{2}-\d{2})">.*?</dt>\s*<dd>(.*?)</dd>', page, re.S):
        link = re.search(r'href="(/press/pr/date/\d{4}/html/ecb\.mp[^"]*\.en\.html)"[^>]*>\s*Monetary policy decisions', body)
        if link:
            out[day] = link.group(1)
    return out


def parse_ecb_statement(page: str) -> float:
    """ECB karar metni → mevduat faizi: "…deposit facility, … will be increased to 2.75%, 2.90% and 3.15%"
    ya da "…will remain unchanged at 2.50%, …" (üç faizin ilki)."""
    found = re.search(r"interest rates? on the deposit facility, the main refinancing operations and the marginal lending "
                      r"facility will (?:be (?:increased|decreased) to|remain unchanged at) (-?\d+\.\d+)%", _text(page))
    if not found:
        raise ValueError("ECB: karar metninde mevduat faizi bulunamadı.")
    return float(found.group(1))


def parse_tcmb_repo(page: str) -> dict[str, float]:
    """TCMB "1 Hafta Repo" tablosu → {yürürlük günü: borç verme faizi}. Satır: "23.10.2026 | - | 36.00"."""
    out = {}
    for day, month, year, value in re.findall(
            r"<td[^>]*>\s*(\d{2})\.(\d{2})\.(\d{4})\s*</td>\s*<td[^>]*>[^<]*</td>\s*<td[^>]*>\s*([\d.,]+)\s*</td>", page):
        out[f"{year}-{month}-{day}"] = float(value.replace(",", "."))
    if not out:
        raise ValueError("TCMB: 1 hafta repo tablosu bulunamadı (sayfa biçimi değişmiş olabilir).")
    return out


def parse_boj_rate(page: str) -> tuple[str, float]:
    """BoJ ana sayfası → (yürürlük günü, politika faizi). Mevduat faizi ve "guideline" cümlesi aynı değeri vermeli:
    biri henüz güncellenmemişse değer yazılmaz."""
    text = _text(page)
    applied = re.search(r"Complementary Deposit Facility (-?[\d.]+) ?% since ([A-Za-z]+) (\d{1,2}), (\d{4})", text)
    guideline = re.search(r"overnight call rate to remain at around (-?\d+(?:\.\d+)?) percent", text)
    if not (applied and guideline):
        raise ValueError("BoJ: ana sayfada politika faizi bulunamadı (sayfa biçimi değişmiş olabilir).")
    if float(applied.group(1)) != float(guideline.group(1)):
        raise ValueError(f"BoJ: ana sayfadaki iki faiz farklı ({applied.group(1)} ve {guideline.group(1)}).")
    since = date(int(applied.group(4)), _month(applied.group(2)), int(applied.group(3))).isoformat()
    return since, float(applied.group(1))


def own_rates(event: str, fetch: Callable[[str], str], dates: list[str], today: str,
              log: Callable[[str], None]) -> BankRates:
    """Bankanın kendi kaynağından faiz (kaynaklar modül başlığında)."""
    effect = OWN_EFFECT_DAYS[event]
    past = [day for day in dates if day <= today]
    if event == "fed_faiz":
        upper, lower = (parse_fred_daily(fetch(URLS[event].format(code=code))) for code in ("DFEDTARU", "DFEDTARL"))
        return BankRates({day: (upper[day] + lower[day]) / 2 for day in upper if day in lower}, effect)
    if event == "boe_faiz":
        return BankRates(parse_boe_rate(fetch(URLS[event])), effect)
    if event == "tcmb_faiz":
        steps = parse_tcmb_repo(fetch(URLS[event]))
        return BankRates({**steps, today: steps[max(steps)]}, effect)
    if event == "boj_faiz":
        since, value = parse_boj_rate(fetch(URLS[event]))
        decided = [day for day in past if day <= since <= _shift(day, EFFECT_DAYS)]
        return BankRates({since: value, max(since, today): value}, effect, {decided[-1]: value} if decided else {})
    series = parse_ecb_rates(fetch(URLS[event]))
    announced = {}
    recent = [day for day in past if day >= _shift(today, -2 * EFFECT_DAYS)]
    if recent:  # yürürlük günü bir hafta sonra: son karar metinden okunur
        try:
            links = parse_ecb_decision_links(fetch(URLS["ecb_kararlar"].format(year=recent[-1][:4])))
            if recent[-1] in links:
                announced[recent[-1]] = parse_ecb_statement(fetch(URLS["ecb_karar"].format(path=links[recent[-1]])))
        except (OSError, ValueError) as exc:
            log(f"uyarı {event}: karar metni okunamadı ({exc}); değer yürürlük gününde yazılır")
    return BankRates(series, effect, announced)


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


# ---------- değer serileri ----------

def parse_bis(text: str) -> dict[str, float]:
    """BIS CSV (FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE) → {gün: faiz}."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        value = (row.get("OBS_VALUE") or "").strip()
        if value and value != "NaN":
            out[row["TIME_PERIOD"]] = float(value)
    if not out:
        raise ValueError("BIS: seride değer yok.")
    return out


def parse_fred_series(text: str) -> dict[str, float]:
    """FRED grafik CSV'si → {"YYYY-AA": değer} (aylık seriler; eksik değer "." atlanır)."""
    out = {}
    rows = csv.reader(io.StringIO(text))
    next(rows, None)
    for row in rows:
        if len(row) >= 2 and row[1].strip() not in ("", "."):
            out[row[0][:7]] = float(row[1])
    if not out:
        raise ValueError("FRED: seride değer yok.")
    return out


def parse_ecb_rates(text: str) -> dict[str, float]:
    """ECB veri API'sinin CSV'si (TIME_PERIOD, OBS_VALUE) → {dönem (gün ya da ay): değer}."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        value = (row.get("OBS_VALUE") or "").strip()
        if value and value != "NaN":
            out[row["TIME_PERIOD"]] = float(value)
    if not out:
        raise ValueError("ECB: seride değer yok.")
    return out


def parse_ecb_series(text: str) -> dict[str, float]:
    """Aylık ECB serisi → {"YYYY-AA": değer}."""
    return {period[:7]: value for period, value in parse_ecb_rates(text).items()}


def parse_ons_series(text: str) -> dict[str, float]:
    """ONS zaman serisi JSON'u → {"YYYY-AA": değer} (aylık kısım; "2026 SEP" → "2026-09")."""
    out = {}
    for item in json.loads(text).get("months", []):
        year, month = item["date"].split()
        if item.get("value") not in (None, ""):
            out[f"{int(year):04d}-{_month(month):02d}"] = float(item["value"])
    if not out:
        raise ValueError("ONS: seride aylık değer yok.")
    return out


def rate_after(series: dict[str, float], day: str, effect_days: int = EFFECT_DAYS) -> tuple[str, str]:
    """Karar günü → (karardan sonraki faiz, karardan önceki faiz) metin olarak.

    Önceki: karar gününden önceki son değer. Sonraki: karar günü ile `effect_days` gün sonrası arasında değer
    değiştiyse yeni değer (faiz değişti); değişmediyse ve seri o süreyi kapsıyorsa önceki değer (sabit bırakıldı).
    Seri henüz o süreyi kapsamıyor ve değişiklik görünmüyorsa boş (karar seride henüz yok).
    """
    days = sorted(series)
    before = [d for d in days if d < day]
    if not before:
        return "", ""
    previous = series[before[-1]]
    limit = (date.fromisoformat(day) + timedelta(days=effect_days)).isoformat()
    for d in days:
        if day <= d <= limit and series[d] != previous:
            return _number(series[d], 3), _number(previous, 3)
    if days[-1] >= limit:
        return _number(previous, 3), _number(previous, 3)
    return "", _number(previous, 3)


def _number(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def yoy(index: dict[str, float], period: str) -> str:
    year, month = period.split("-")
    base = f"{int(year) - 1:04d}-{month}"
    if period not in index or base not in index:
        return ""
    return _number((index[period] / index[base] - 1) * 100, 1)


def monthly_change(levels: dict[str, float], period: str) -> str:
    previous = _previous_month(period + "-01")
    if period not in levels or previous not in levels:
        return ""
    return _number(levels[period] - levels[previous], 0)


def level(levels: dict[str, float], period: str) -> str:
    return _number(levels[period], 1) if period in levels else ""


# ---------- satırları kurma ----------

def meeting_rows(event: str, dates: list[str], rates: dict[str, float] | None, today: str,
                 effect_days: int | None = None, announced: dict[str, float] | None = None) -> list[dict]:
    if effect_days is None:
        effect_days = QUICK_EFFECT_DAYS.get(event, EFFECT_DAYS)
    announced = announced or {}
    clock, zone = DECISION_TIMES.get(event, ("", ""))
    rows = []
    for day in dates:
        if day < HISTORY_START:
            continue
        actual = previous = ""
        if rates and day <= today:
            actual, previous = rate_after(rates, day, effect_days)
            if day in announced:
                actual = _number(announced[day], 3)
        elif rates:  # önümüzdeki toplantı: "önceki" bugünkü faizdir (karar verilmiş ama yürürlükte değilse karardaki)
            previous = _number(announced[max(announced)] if announced else rates[max(rates)], 3)
        rows.append(calendar.make_row(event, day, time_utc=to_utc(day, clock, zone) if clock else "",
                                      actual=actual, previous=previous))
    return rows


def release_rows(event: str, releases: list[tuple[str, str, str]], value: Callable[[str], str],
                 previous_value: Callable[[str], str], today: str) -> list[dict]:
    """(dönem, gün, UTC saat) listesi → satırlar. Değerler sadece açıklama günü geçmişse yazılır."""
    rows = []
    for period, day, clock in releases:
        if day < HISTORY_START:
            continue
        actual = value(period) if day <= today else ""
        if actual:
            actual = calendar_dates.FIRST_VALUES.get(calendar.row_id(event, day, period), actual)
        rows.append(calendar.make_row(event, day, time_utc=clock, period=period, actual=actual,
                                      previous=previous_value(period) if day <= today else ""))
    return rows


def fetch_text(url: str) -> str:
    return download.fetch_text(url, HEADERS, errors="replace")


def collect(fetch: Callable[[str], str], today: str, log: Callable[[str], None] = print,
            old: Sequence[dict] = ()) -> tuple[list[dict], set[str]]:
    """Bütün kaynakları okur. Dönüş: (satırlar, kaynağı okunan olay kodları). Hata o kaynağı atlar ve yazılır.
    `old` (eldeki dosya): değeri boş kalmış geçmiş kararlar için; TCMB ve BoE takvimi yeni yıla geçince eski yılın
    toplantılarını sayfadan kaldırıyor (27.12.2026'da ikisi de yalnız 2027'yi gösteriyordu)."""
    rows: list[dict] = []
    refreshed: set[str] = set()
    errors: list[str] = []
    incomplete: set[str] = set()  # satırları geldi ama ileri tarihleri eksik: eski gelecek satırları silinmesin

    def attempt(label: str, job: Callable[[], list[dict]], events: tuple[str, ...]) -> None:
        try:
            found = job()
        except Exception as exc:  # bir kaynağın hatası ötekileri durdurmasın
            errors.append(label)
            log(f"hata  {label}: {exc}")
            return
        rows.extend(found)
        refreshed.update(set(events) - incomplete)
        log(f"tamam {label}: {len(found)} olay")

    def ecb_dates(page: str) -> list[str]:
        """Önümüzdeki toplantılar takvimden, geçmiş kararlar yıllık karar listelerinden."""
        dates = set(parse_ecb(page))
        for year in range(int(HISTORY_START[:4]), int(today[:4]) + 1):
            try:
                dates.update(parse_ecb_decisions(fetch(URLS["ecb_kararlar"].format(year=year))))
            except OSError as exc:
                decided = [row["date"] for row in old if row["event"] == "ecb_faiz" and row["date"] <= today]
                unopened = "404" in str(exc) and decided and max(decided) < f"{year}-01-01"  # yılın sayfası ilk karardan sonra açılır
                if year == int(today[:4]) and not unopened:
                    raise
                log(f"uyarı ecb_faiz: {year} karar listesi okunamadı ({exc}); o yılın eski satırları kalır")
        return _check_meetings(sorted(dates), "ECB")

    for event, (source, parser) in MEETING_PARSERS.items():
        def job(event=event, source=source, parser=parser) -> list[dict]:
            dates = (ecb_dates if event == "ecb_faiz" else parser)(fetch(URLS[source]))
            waiting = {row["date"] for row in old if row["event"] == event and row["date"] < today and not row["actual"]}
            dates = sorted(waiting.union(dates))
            try:
                own = own_rates(event, fetch, dates, today, log)
                return meeting_rows(event, dates, own.series, today, own.effect_days, own.announced)
            except Exception as exc:
                log(f"uyarı {event}: bankanın kendi faiz kaynağı okunamadı ({exc}); BIS deneniyor")
            try:
                rates = parse_bis(fetch(URLS["bis"].format(area=BIS_AREAS[event])))
            except Exception as exc:  # faiz serisi yoksa tarihler yine yazılır; eksik değer `problems`e takılır
                log(f"uyarı {event}: karar sonrası faiz okunamadı ({exc})")
                rates = None
            return meeting_rows(event, dates, rates, today)
        attempt(event, job, (event,))

    def fred_releases(rid: int, extra: dict[str, str], periods: dict[str, str] | None = None) -> list[tuple[str, str, str]]:
        year = int(today[:4])
        out = []
        for y in range(int(HISTORY_START[:4]), year + 2):
            try:
                found = parse_fred_calendar(fetch(URLS["fred_takvim"].format(rid=rid, year=y)))
            except OSError:
                if y != year:  # gelecek yılın takvimi henüz yayımlanmamış olabilir; geçmiş yıl sonra tamamlanır
                    continue
                raise
            out += [((periods or {}).get(day) or _previous_month(day), day,
                     to_utc(day, clock, "America/Chicago") if clock else "") for day, clock in found]
        if not out:
            raise ValueError("FRED takviminde açıklama bulunamadı.")
        listed = {period for period, _, _ in out}  # FRED'in verdiği dönemde elle tutulan tarih kullanılmaz
        out += [(period, day, to_utc(day, *calendar_dates.US_TIME)) for period, day in extra.items()
                if period not in listed]
        return out

    def us_cpi() -> list[dict]:
        index = parse_fred_series(fetch(URLS["fred_seri"].format(code="CPIAUCNS")))
        return release_rows("us_tufe", fred_releases(10, calendar_dates.US_DATES["tufe"]), lambda p: yoy(index, p),
                            lambda p: yoy(index, _previous_month(p + "-01")), today)
    attempt("us_tufe", us_cpi, ("us_tufe",))

    def us_jobs() -> list[dict]:
        releases = fred_releases(50, calendar_dates.US_DATES["istihdam"], calendar_dates.US_JOBS_PERIODS)
        payrolls = parse_fred_series(fetch(URLS["fred_seri"].format(code="PAYEMS")))
        unemployment = parse_fred_series(fetch(URLS["fred_seri"].format(code="UNRATE")))
        return (release_rows("us_istihdam", releases, lambda p: monthly_change(payrolls, p),
                             lambda p: monthly_change(payrolls, _previous_month(p + "-01")), today)
                + release_rows("us_issizlik", releases, lambda p: level(unemployment, p),
                               lambda p: level(unemployment, _previous_month(p + "-01")), today))
    attempt("us_istihdam, us_issizlik", us_jobs, ("us_istihdam", "us_issizlik"))

    def ea_cpi() -> list[dict]:
        days = parse_ical_dates(fetch(URLS["eurostat_takvim"]), "Flash estimate inflation euro area")
        if not days:
            raise ValueError("Eurostat takviminde öncü enflasyon bulunamadı.")
        values = parse_ecb_series(fetch(URLS["ecb_hicp"]))
        # Öncü tahmin ay sonunda ya da izleyen ayın başında açıklanır: 25'inden sonraki açıklama o ayındır.
        releases = [(day[:7] if int(day[8:]) >= 25 else _previous_month(day), day, to_utc(day, "11:00", "Europe/Berlin"))
                    for day in days]
        return release_rows("ea_tufe", releases, lambda p: level(values, p),
                            lambda p: level(values, _previous_month(p + "-01")), today)
    attempt("ea_tufe", ea_cpi, ("ea_tufe",))

    def uk_cpi() -> list[dict]:
        found = dict(parse_ons_previous(fetch(URLS["ons_onceki"])))
        period, released, following = parse_ons_latest(fetch(URLS["ons_son"]))
        found[period] = released
        if following:
            found[_next_month(period)] = following
        for offset in (0, 50):
            try:
                for later, day in parse_ons_upcoming(fetch(URLS["ons_yaklasan"].format(offset=offset))):
                    found.setdefault(later, day)
            except (OSError, ValueError, KeyError) as exc:
                log(f"uyarı uk_tufe: ONS yayın takvimi okunamadı ({exc}); ileri tarihlerin eski satırları kalır")
                incomplete.add("uk_tufe")
                break
        values = parse_ons_series(fetch(URLS["ons_seri"]))
        releases = sorted(((p, day, to_utc(day, *ONS_TIME)) for p, day in found.items()), key=lambda item: item[1])
        return release_rows("uk_tufe", releases, lambda p: level(values, p),
                            lambda p: level(values, _previous_month(p + "-01")), today)
    attempt("uk_tufe", uk_cpi, ("uk_tufe",))

    def tr_cpi() -> list[dict]:
        found: set[tuple[str, str, str]] = set()
        this_year = int(today[:4])
        # Önce bu yıl: site kapalıysa hemen bırakılır, her yıl için ayrı ayrı dakikalarca beklenmez.
        for year in (this_year, this_year + 1, *range(int(HISTORY_START[:4]), this_year)):
            try:
                found.update(parse_tuik_calendar(fetch(URLS["tuik_takvim"].format(year=year))))
            except (OSError, ValueError) as exc:
                if year == this_year:
                    raise
                if year > this_year:
                    incomplete.add("tr_tufe")
                log(f"uyarı tr_tufe: {year} takvimi okunamadı ({exc})")
        if not found:
            raise ValueError("TÜİK takviminde TÜFE bülteni bulunamadı.")
        listed = {period for period, _, _ in found}
        found.update((period, *moment) for period, moment in calendar_dates.TR_CPI_DATES.items() if period not in listed)
        values = parse_tcmb_cpi(fetch(URLS["tcmb_tufe"]))
        releases = [(p, day, to_utc(day, clock, "Europe/Istanbul")) for p, day, clock in sorted(found)]
        # TÜİK yıllık değişimi iki ondalıkla açıklar (ör. 30.08): yuvarlanmadan yazılır.
        two = lambda p: _number(values[p], 2) if p in values else ""  # noqa: E731
        return release_rows("tr_tufe", releases, two, lambda p: two(_previous_month(p + "-01")), today)
    attempt("tr_tufe", tr_cpi, ("tr_tufe",))

    def jp_cpi() -> list[dict]:
        schedule = parse_jp_schedule(fetch(URLS["jp_takvim"]))
        indexes = []
        for base in JP_BASES:
            try:
                indexes.append(parse_jp_index(fetch(URLS["jp_seri"].format(base=base))))
            except (OSError, ValueError) as exc:
                log(f"uyarı jp_tufe: {base} bazlı seri okunamadı ({exc})")
        if not indexes:
            raise ValueError("Japonya: endeks serisi okunamadı.")
        # Satırın günü UTC günüdür (ekran `date` + `time_utc`'yi UTC an olarak okur): 08:30 Tokyo = önceki gün 23:30.
        releases = [(p, *to_utc_moment(day, *JP_TIME)) for p, day in schedule]
        return release_rows("jp_tufe", releases, lambda p: yoy_from_bases(indexes, p),
                            lambda p: yoy_from_bases(indexes, _previous_month(p + "-01")), today)
    attempt("jp_tufe", jp_cpi, ("jp_tufe",))

    if errors:
        log(f"okunamayan kaynaklar: {', '.join(errors)}")
    return rows, refreshed


def problems(rows: list[dict], today: str) -> list[str]:
    """Kaynaklar okunduğu halde eksik kalanlar: ileri tarihi olmayan olay, günlerdir boş duran açıklanmış değer."""
    out = [f"{code}: ileri tarih yok" for code in calendar.EVENTS
           if not any(row["event"] == code and row["date"] >= today for row in rows)]
    for row in rows:
        if (_shift(today, -LATE_LOOKBACK_DAYS) <= row["date"] <= _shift(today, -LATE_DAYS) and not row["actual"]
                and row["id"] not in calendar.NOT_PUBLISHED):
            out.append(f"{row['event']}: {row['date']} açıklamasının değeri hâlâ boş")
    return out


def update(path: str, fetch: Callable[[str], str] = fetch_text, today: str | None = None,
           log: Callable[[str], None] = print) -> int:
    """Dosyayı yeniler. Dönüş: çıkış kodu (her kaynak okunduysa ve eksik kalmadıysa 0)."""
    today = today or date.today().isoformat()
    old = calendar.load(path)
    rows, refreshed = collect(fetch, today, log, old)
    merged = calendar.fill_previous(calendar.merge(old, rows, refreshed=refreshed, today=today), today)
    calendar.save(merged, path)
    log(f"takvim: {len(merged)} satır ({len(old)} önceden)")
    missing = problems(merged, today)
    for problem in missing:
        log(f"eksik {problem}")
    return 0 if refreshed == set(calendar.EVENTS) and not missing else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ekonomik takvimi resmi kaynaklardan yeniler.")
    parser.add_argument("--file", default="takvim.csv")
    parser.add_argument("--today", default=None, help="YYYY-AA-GG (denemeler için)")
    args = parser.parse_args(argv)
    return update(args.file, today=args.today)


if __name__ == "__main__":
    sys.exit(main())
