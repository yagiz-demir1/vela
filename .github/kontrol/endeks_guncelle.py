"""Endeks listelerini kaynaklardan okuyup `veri/semboller.csv`'yi günceller (G-080).

Dokuz liste: BIST 30, BIST 100, DAX 40, MDAX, NASDAQ-100, S&P 100, S&P 500, FTSE 100, Nikkei 225 (BIST 100, MDAX,
S&P 100, FTSE 100, Nikkei 225 07.12.2026; S&P 500 11.12.2026).
Her liste için önce birinci kaynak okunur; okunamaz ya da akıl kontrolünden geçmezse ikinci kaynak (MDAX,
S&P 100 ve S&P 500'de tek kaynak var). İki kaynak da okunabiliyorsa farkları öneride yazılır (biri gecikmiş olabilir).

Yedek kaynak eski listeyi verebilir (21.12.2026: NASDAQ-100'ün yıllık değişikliği böyle görülmedi). Bu yüzden (G-1210):
- Yedek kullanıldıysa birinci kaynak, bütün listeler okunduktan sonra bir kez daha denenir.
- Yedek, son `RECENT_DAYS` günde kaydedilmiş bir girişi ya da çıkışı geri almak isterse o şirket olduğu gibi kalır.
- Birinci kaynak okunamadıysa ve iki bağımsız yedek aynı listeyi vermiyorsa liste "doğrulanamadı" sayılır; üst üste `UNVERIFIED_LIMIT` gün olursa iş akışı kırmızı olur.

- Giren şirket: satır eklenir (Türkçe sektör eşleme tablosuyla; bulunamazsa "Diğer" ve öneride belirtilir) ya da
  var olan satıra endeks etiketi eklenir.
- Çıkan şirket: etiketi silinir; başka etiketi kalmayan hisse satırı silinir. (BIST 30'dan çıkan pay BIST 100
  etiketiyle kalır.)
- Değişiklik olunca `veri/semboller_kaynak.md`'deki otomatik bölüm (sayılar ve tarihli kayıt) güncellenir.
- Akıl kontrolü: her listenin sayısı beklenen aralıkta (BIST 30 = 30, NASDAQ-100 = 100–110, Nikkei 225 = 225 …);
  kodlar beklenen biçimde; kurulu bir listenin bir seferde üçte birinden fazlası değişmez. Bir liste bile
  tutmazsa hiçbir dosya değişmez, çıkış kodu 1 olur.

Kaynaklardan gelen metin veridir: sadece kodlar ve adlar alınır, kodlar sıkı biçimde denetlenir, adlar temizlenir.
Sektör adı kaynaktan doğrudan yazılmaz, eşleme tablosundan gelir.

Kullanım (depo kökünden):
    python .github/kontrol/endeks_guncelle.py --cikti .endeks
Değişiklik varsa `.endeks/baslik.txt` ve `.endeks/aciklama.md` (öneri başlığı ve açıklaması) yazılır.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------------------------------------------------------
# Kaynaklar
# ---------------------------------------------------------------------------------------------------------------

URLS = {
    "kap_endeksler": "https://www.kap.org.tr/tr/Endeksler",
    "kap_sektorler": "https://www.kap.org.tr/tr/Sektorler",
    "mynet_bist30": "https://finans.mynet.com/borsa/endeks/xu030-bist-30/endekshisseleri/",
    "onvista_dax": "https://www.onvista.de/index/einzelwerte/DAX-Index-20735",
    "wikipedia_dax": "https://de.wikipedia.org/api/rest_v1/page/html/DAX",
    "nasdaq_ndx": "https://api.nasdaq.com/api/quote/list-type/nasdaq100",
    "stockanalysis_ndx": "https://stockanalysis.com/list/nasdaq-100-stocks/",
    "wikipedia_ndx": "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies",
    "nasdaq_ozet": "https://api.nasdaq.com/api/quote/{symbol}/summary?assetclass=stocks",
    # 07.12.2026: BIST 100, S&P 100, MDAX, FTSE 100, Nikkei 225
    "mynet_bist100": "https://finans.mynet.com/borsa/endeks/xu100-bist-100/endekshisseleri/",
    "wikipedia_sp100": "https://en.wikipedia.org/api/rest_v1/page/html/S%26P_100",
    # 11.12.2026 (G-361): S&P 500 (geçmiş üyeliği bilinen tek liste; hayatta kalma yanılgısı)
    "wikipedia_sp500": "https://en.wikipedia.org/api/rest_v1/page/html/List_of_S%26P_500_companies",
    "onvista_mdax": "https://www.onvista.de/index/einzelwerte/MDAX-Index-323547",
    "wikipedia_mdax": "https://de.wikipedia.org/api/rest_v1/page/html/MDAX",
    "wikipedia_ftse100": "https://en.wikipedia.org/api/rest_v1/page/html/FTSE_100_Index",
    "hl_ftse100": "https://www.hl.co.uk/shares/stock-market-summary/ftse-100",
    "nikkei_n225": "https://indexes.nikkei.co.jp/en/nkave/index/component?idx=nk225",
    "nikkei_n225_csv": "https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_weight_en.csv",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr,de;q=0.8,en;q=0.7",
}


# Wikimedia, tarayıcı gibi görünen otomatik istekleri 429 ile reddediyor (07.12.2026'da GitHub'ın sunucusundan
# görüldü); kendini otomatik istek olarak tanıtan başlık geçiyor.
BOT_HEADERS = {"User-Agent": "endeks-kontrol/1.0 (GitHub Actions; gunluk liste kontrolu)", "Accept": "*/*"}


def headers_for(url: str) -> dict[str, str]:
    host = urllib.parse.urlsplit(url).hostname or ""
    return BOT_HEADERS if host.endswith("wikipedia.org") else HEADERS


def fetch_url(url: str) -> str:
    """Sayfayı indirir; geçici hatada bir kez daha dener."""
    last: Exception | None = None
    for attempt in range(2):
        try:
            request = urllib.request.Request(url, headers=headers_for(url))
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as error:  # ağ, zaman aşımı, 4xx/5xx
            last = error
            if attempt == 0:
                time.sleep(5)
    raise OSError(f"{url}: {last}")


class SourceError(Exception):
    """Kaynak okunamadı ya da akıl kontrolünden geçmedi."""


@dataclass
class Member:
    code: str  # kaynaktaki kod (THYAO, HOT, AAPL)
    name: str  # kaynaktaki ad (temizlenmemiş)
    sector_hint: str | None = None  # kaynak sektör veriyorsa (Wikipedia "Branche")


# ---------------------------------------------------------------------------------------------------------------
# Sayfa okuyucular
# ---------------------------------------------------------------------------------------------------------------


def _unescape_js(segment: str) -> str:
    r"""Next.js sayfalarındaki JavaScript metni içindeki JSON'u açar (\" → ", \\ → \)."""
    return segment.replace("\\\\", "\x00").replace('\\"', '"').replace("\x00", "\\")


def parse_kap_index(text: str, index_code: str) -> list[Member]:
    """KAP "Endeksler" sayfası: {"code":"XU030","content":[{"stockCode":..., "title":...}], "name":"BIST 30"}."""
    marker = '{\\"code\\":\\"%s\\"' % index_code
    start = text.find(marker)
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(_unescape_js(text[start:start + 200_000]))
        except ValueError:
            obj = None
        if isinstance(obj, dict) and obj.get("code") == index_code and isinstance(obj.get("content"), list):
            return [Member(str(item.get("stockCode", "")), str(item.get("title", ""))) for item in obj["content"]]
        start = text.find(marker, start + 1)
    raise SourceError(f"KAP sayfasında {index_code} listesi bulunamadı.")


_KAP_SECTOR = re.compile(r'\{\\"sectorName\\":\\"((?:[^"\\]|\\\\.)*?)\\"[^{}]*?\\"stockCode\\":\\"([A-Z0-9]+)\\"')


def parse_kap_sectors(text: str) -> dict[str, str]:
    """KAP "Sektörler" sayfası: pay kodu → sektör adı (ör. "ULAŞTIRMA VE DEPOLAMA"). Bankalar bu sayfada yok."""
    sectors: dict[str, str] = {}
    for name, code in _KAP_SECTOR.findall(text):
        sectors.setdefault(code, _unescape_js(name))
    return sectors


def parse_mynet(text: str) -> list[Member]:
    """Mynet Finans BIST 30 tablosu: <a class="ft-name" title="THYAO TURK HAVA YOLLARI">THYAO <span>…"""
    found = re.findall(r'class="ft-name"[^>]*title="([^"]*)"[^>]*>\s*([A-Z0-9]+)\s*<span', text)
    return [Member(code, title[len(code):].strip() or code) for title, code in found]


def parse_onvista(text: str) -> list[Member]:
    """onvista DAX bileşenleri: __NEXT_DATA__ içindeki props.pageProps.data.constituents.list."""
    match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', text, re.S)
    if not match:
        raise SourceError("onvista sayfasında veri bulunamadı.")
    try:
        items = json.loads(match.group(1))["props"]["pageProps"]["data"]["constituents"]["list"]
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"onvista verisinin biçimi değişmiş: {error}") from error
    members = []
    for item in items:
        instrument = item.get("instrument", {}) if isinstance(item, dict) else {}
        if instrument.get("entityType") == "STOCK":
            members.append(Member(str(instrument.get("symbol", "")), str(instrument.get("name", ""))))
    return members


class _Tables(HTMLParser):
    """Sayfadaki tabloları hücre metinleriyle okur (iç içe tablolar ayrı)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._stack: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._stack:
            self._stack[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._stack:
            self.tables.append(self._stack.pop())

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _table_with(text: str, headers: tuple[str, ...]) -> tuple[list[str], list[list[str]]]:
    parser = _Tables()
    parser.feed(text)
    for table in parser.tables:
        if table and all(h in table[0] for h in headers):
            return table[0], table[1:]
    seen = "; ".join(" | ".join(cell[:25] for cell in table[0][:5]) for table in parser.tables[:12] if table)
    raise SourceError(f"Tablo bulunamadı (başlıklar: {', '.join(headers)}). Sayfadaki tablolar: {seen or 'yok'}.")


def parse_wikipedia_dax(text: str) -> list[Member]:
    """Wikipedia (de) DAX bileşen tablosu: Name | Symbol | Branche | …"""
    header, rows = _table_with(text, ("Name", "Symbol", "Branche"))
    n, s, b = header.index("Name"), header.index("Symbol"), header.index("Branche")
    return [Member(row[s], row[n], row[b] or None) for row in rows if len(row) > max(n, s, b)]


def parse_wikipedia_sp100(text: str) -> list[Member]:
    """Wikipedia (en) S&P 100 bileşen tablosu: Symbol | Name | Sector (GICS)."""
    header, rows = _table_with(text, ("Symbol", "Name", "Sector"))
    s, n, k = header.index("Symbol"), header.index("Name"), header.index("Sector")
    return [Member(row[s], row[n], row[k] or None) for row in rows if len(row) > max(s, n, k)]


def parse_wikipedia_ndx(text: str) -> list[Member]:
    """Wikipedia (en) NASDAQ-100 bileşen tablosu (ayrı liste sayfasında): Ticker | Company | ISIN | …"""
    header, rows = _table_with(text, ("Ticker", "Company"))
    s, n = header.index("Ticker"), header.index("Company")
    return [Member(row[s], row[n]) for row in rows if len(row) > max(s, n)]


def parse_wikipedia_sp500(text: str) -> list[Member]:
    """Wikipedia (en) S&P 500 bileşen tablosu: Symbol | Security | GICS Sector | …"""
    header, rows = _table_with(text, ("Symbol", "Security", "GICS Sector"))
    s, n, k = header.index("Symbol"), header.index("Security"), header.index("GICS Sector")
    return [Member(row[s], row[n], row[k] or None) for row in rows if len(row) > max(s, n, k)]


def _london_code(code: str) -> str:
    """Londra kodları kaynağa göre "BP." ya da "BP" yazılır; sondaki nokta atılır ("BT.A" aynen kalır)."""
    return code.strip().rstrip(".")


def parse_wikipedia_ftse(text: str) -> list[Member]:
    """Wikipedia (en) FTSE 100 bileşen tablosu: Company | Ticker | ISIN | FTSE industry classification … sector."""
    header, rows = _table_with(text, ("Company", "Ticker"))
    n, s = header.index("Company"), header.index("Ticker")
    k = next((i for i, title in enumerate(header) if title.startswith("FTSE industry classification")), None)
    if k is None:
        raise SourceError("Wikipedia FTSE 100 tablosunda sektör sütunu bulunamadı.")
    return [Member(_london_code(row[s]), row[n], row[k] or None) for row in rows if len(row) > max(n, s, k)]


def parse_hl(text: str) -> list[Member]:
    """Hargreaves Lansdown FTSE 100 tablosu: EPIC | Name | …"""
    header, rows = _table_with(text, ("EPIC", "Name"))
    s, n = header.index("EPIC"), header.index("Name")
    return [Member(_london_code(row[s]), row[n]) for row in rows if len(row) > max(s, n)]


_NIKKEI_SECTION = re.compile(r'<h3 class="idx-section-subheading">(.*?)</h3>\s*<table\b.*?>(.*?)</table>', re.S)
_NIKKEI_ROW = re.compile(r"<tr>\s*<td>\s*([0-9A-Za-z]{1,8})\s*</td>\s*<td>(.*?)</td>\s*</tr>", re.S)


def parse_nikkei(text: str) -> list[Member]:
    """Nikkei bileşen sayfası: her sektör için <h3>sektör</h3> ve altında Code | Company Name tablosu."""
    members = []
    for heading, body in _NIKKEI_SECTION.findall(text):
        sector = html.unescape(re.sub(r"<[^>]*>", "", heading)).strip()
        for code, name in _NIKKEI_ROW.findall(body):
            members.append(Member(code, html.unescape(name).strip(), sector or None))
    if not members:
        raise SourceError("Nikkei sayfasında bileşen tablosu bulunamadı.")
    return members


def parse_nikkei_csv(text: str) -> list[Member]:
    """Nikkei ağırlık dosyası (ay sonu): Date of Data,Code,Company Name,Nikkei Industrial Classification,…"""
    rows = list(csv.reader(io.StringIO(text)))
    header = rows[0] if rows else []
    try:
        s, n, k = (header.index(title) for title in ("Code", "Company Name", "Nikkei Industrial Classification"))
    except ValueError as error:
        raise SourceError("Nikkei ağırlık dosyasının sütunları değişmiş.") from error
    return [Member(row[s].strip(), row[n], row[k] or None) for row in rows[1:] if len(row) > max(s, n, k)]


def parse_wikipedia_branches(text: str) -> dict[str, str]:
    """Wikipedia (de) MDAX tablosu: şirket adı → "Branche". Bu tabloda sembol yok; eşleme ada göre yapılır."""
    header, rows = _table_with(text, ("Name", "Branche"))
    n, b = header.index("Name"), header.index("Branche")
    return {row[n]: row[b] for row in rows if len(row) > max(n, b) and row[n] and row[b]}


def _name_words(name: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", re.sub(r"\(.*?\)", " ", name)).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9+]+", plain.casefold())


def branch_by_name(branches: dict[str, str], name: str) -> str | None:
    """Şirketin "Branche"si: önce ilk iki sözcüğü tutan ad ("Porsche AG"), sonra ilk sözcüğü tutan tek ad."""
    words = _name_words(name)
    if not words:
        return None
    table = [(_name_words(other), branch) for other, branch in branches.items()]
    two = [branch for other, branch in table if other[:2] == words[:2]]
    if len(words) >= 2 and len(two) == 1:
        return two[0]
    one = [branch for other, branch in table if other[:1] == words[:1]]
    return one[0] if len(one) == 1 else None


def parse_nasdaq(text: str) -> list[Member]:
    """Nasdaq API (list-type/nasdaq100): data.data.rows[{symbol, companyName}]."""
    try:
        rows = json.loads(text)["data"]["data"]["rows"]
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"Nasdaq verisinin biçimi değişmiş: {error}") from error
    return [Member(str(row.get("symbol", "")).strip(), str(row.get("companyName", ""))) for row in rows]


def parse_stockanalysis(text: str) -> list[Member]:
    """stockanalysis.com NASDAQ-100 tablosu: No. | Symbol | Company Name | …"""
    header, rows = _table_with(text, ("Symbol", "Company Name"))
    s, n = header.index("Symbol"), header.index("Company Name")
    return [Member(row[s], row[n]) for row in rows if len(row) > max(s, n)]


def parse_nasdaq_summary(text: str) -> tuple[str | None, str | None]:
    """Nasdaq şirket özeti: (Sector, Industry), ör. ("Industrials", "Aerospace")."""
    try:
        data = json.loads(text)["data"]["summaryData"]
    except (ValueError, KeyError, TypeError):
        return None, None
    get = lambda key: (data.get(key) or {}).get("value") or None  # noqa: E731
    return get("Sector"), get("Industry")


# ---------------------------------------------------------------------------------------------------------------
# Listeler
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    label: str
    url_key: str
    parser: Callable[[str], list[Member]]


@dataclass(frozen=True)
class IndexSpec:
    tag: str  # semboller.csv'deki etiket
    label: str
    count: tuple[int, int]  # en az, en çok
    code_pattern: str
    sources: tuple[Source, ...]
    row: dict  # yeni satırın sabit alanları
    suffix: str  # Yahoo kodu eki
    names: str = "sirket"  # ad temizliği: "bist" (Türkçe baş harf), "buyuk" (kaynak BÜYÜK HARF yazar), "sirket"
    sectors: str = "nasdaq"  # sektör: "kap", "dax", "mdax", "tablo" (kaynağın sektörü, SECTOR_TABLES), "nasdaq"

    def symbol(self, code: str) -> str:
        return code.replace(".", "-") + self.suffix


INDEXES = {
    "BIST30": IndexSpec(
        "BIST30", "BIST 30", (30, 30), r"[A-Z][A-Z0-9]{2,5}",
        (Source("KAP", "kap_endeksler", lambda text: parse_kap_index(text, "XU030")),
         Source("Mynet Finans", "mynet_bist30", parse_mynet)),
        {"group": "bist", "exchange": "BIST", "currency": "TRY", "asset_class": "hisse",
         "indices": "BIST30;BIST100", "timezone": "Europe/Istanbul"}, ".IS", names="bist", sectors="kap"),
    # BIST 30'dan sonra okunur: BIST 30'a giren pay BIST 100 etiketini de oradan alır.
    "BIST100": IndexSpec(
        "BIST100", "BIST 100", (100, 100), r"[A-Z][A-Z0-9]{2,5}",
        (Source("KAP", "kap_endeksler", lambda text: parse_kap_index(text, "XU100")),
         Source("Mynet Finans", "mynet_bist100", parse_mynet)),
        {"group": "bist", "exchange": "BIST", "currency": "TRY", "asset_class": "hisse",
         "indices": "BIST100", "timezone": "Europe/Istanbul"}, ".IS", names="bist", sectors="kap"),
    "DAX40": IndexSpec(
        "DAX40", "DAX 40", (40, 40), r"[A-Z0-9]{2,5}",
        (Source("onvista", "onvista_dax", parse_onvista),
         Source("Wikipedia (de)", "wikipedia_dax", parse_wikipedia_dax)),
        {"group": "dax", "exchange": "XETRA", "currency": "EUR", "asset_class": "hisse", "indices": "DAX40",
         "timezone": "Europe/Berlin"}, ".DE", sectors="dax"),
    # Tek kaynak: Wikipedia (de) MDAX tablosunda sembol yok (sadece sektör için ada göre kullanılır).
    "MDAX": IndexSpec(
        "MDAX", "MDAX", (50, 50), r"[A-Z0-9]{2,5}",
        (Source("onvista", "onvista_mdax", parse_onvista),),
        {"group": "dax", "exchange": "XETRA", "currency": "EUR", "asset_class": "hisse", "indices": "MDAX",
         "timezone": "Europe/Berlin"}, ".DE", sectors="mdax"),
    "NASDAQ100": IndexSpec(
        "NASDAQ100", "NASDAQ-100", (100, 110), r"[A-Z]{1,5}(\.[A-Z])?",
        (Source("Nasdaq", "nasdaq_ndx", parse_nasdaq),
         Source("stockanalysis.com", "stockanalysis_ndx", parse_stockanalysis),
         Source("Wikipedia (en)", "wikipedia_ndx", parse_wikipedia_ndx)),
        {"group": "nasdaq", "exchange": "NASDAQ", "currency": "USD", "asset_class": "hisse",
         "indices": "NASDAQ100", "timezone": "America/New_York"}, ""),
    # NASDAQ-100'den sonra okunur: iki listede de olan şirket tek satırda iki etiket taşır. Yeni satır NYSE
    # sayılır (S&P 100'ün NASDAQ'ta işlem gören büyük şirketleri zaten NASDAQ-100 satırıdır).
    "SP100": IndexSpec(
        "SP100", "S&P 100", (100, 103), r"[A-Z]{1,5}(\.[A-Z])?",
        (Source("Wikipedia (en)", "wikipedia_sp100", parse_wikipedia_sp100),),
        {"group": "nyse", "exchange": "NYSE", "currency": "USD", "asset_class": "hisse",
         "indices": "SP100", "timezone": "America/New_York"}, ""),
    # S&P 100'den sonra okunur: S&P 100 ve NASDAQ-100 şirketleri var olan satırlarına SP500 etiketi alır.
    "SP500": IndexSpec(
        "SP500", "S&P 500", (500, 510), r"[A-Z]{1,5}(\.[A-Z])?",
        (Source("Wikipedia (en)", "wikipedia_sp500", parse_wikipedia_sp500),),
        {"group": "nyse", "exchange": "NYSE", "currency": "USD", "asset_class": "hisse",
         "indices": "SP500", "timezone": "America/New_York"}, ""),
    "FTSE100": IndexSpec(
        "FTSE100", "FTSE 100", (100, 101), r"[A-Z0-9]{2,4}(\.[A-Z])?",
        (Source("Wikipedia (en)", "wikipedia_ftse100", parse_wikipedia_ftse),
         Source("Hargreaves Lansdown", "hl_ftse100", parse_hl)),
        {"group": "ftse", "exchange": "LSE", "currency": "GBP", "asset_class": "hisse",
         "indices": "FTSE100", "timezone": "Europe/London"}, ".L", sectors="tablo"),
    "N225": IndexSpec(
        "N225", "Nikkei 225", (225, 225), r"[0-9]{3}[0-9A-Z]",
        (Source("Nikkei", "nikkei_n225", parse_nikkei),
         Source("Nikkei (ağırlık dosyası)", "nikkei_n225_csv", parse_nikkei_csv)),
        {"group": "nikkei", "exchange": "TSE", "currency": "JPY", "asset_class": "hisse",
         "indices": "N225", "timezone": "Asia/Tokyo"}, ".T", names="buyuk", sectors="tablo"),
}
NOTE_UNITS = {"BIST30": "pay", "BIST100": "pay", "DAX40": "pay", "MDAX": "pay", "NASDAQ100": "menkul kıymet",
              "SP100": "menkul kıymet", "SP500": "menkul kıymet", "FTSE100": "pay", "N225": "pay"}


def check_members(tag: str, members: list[Member]) -> list[Member]:
    """Akıl kontrolü: sayı, kod biçimi, tekrar."""
    spec = INDEXES[tag]
    low, high = spec.count
    bad = [m.code for m in members if not re.fullmatch(spec.code_pattern, m.code)]
    if bad:
        raise SourceError(f"{spec.label}: beklenmeyen kodlar: {', '.join(repr(code[:20]) for code in bad[:5])}")
    codes = [m.code for m in members]
    if len(set(codes)) != len(codes):
        raise SourceError(f"{spec.label}: aynı kod birden fazla kez geçiyor.")
    if not low <= len(members) <= high:
        expected = str(low) if low == high else f"{low}–{high}"
        raise SourceError(f"{spec.label}: {len(members)} kıymet okundu, {expected} olmalı.")
    return members


@dataclass
class Reading:
    members: list[Member]
    source: str
    notes: list[str] = field(default_factory=list)
    fallback: bool = False  # birinci kaynak okunamadı, liste yedekten geldi
    verified: bool = True  # birinci kaynaktan geldi ya da iki bağımsız yedek aynı listeyi verdi


def read_index(tag: str, fetch: Callable[[str], str]) -> Reading:
    """Listeyi kaynak sırasıyla okur. İlk geçerli kaynak kullanılır; diğer geçerli kaynakla farkı not edilir."""
    spec = INDEXES[tag]
    good: list[tuple[str, list[Member]]] = []
    problems: list[str] = []
    for source in spec.sources:
        try:
            good.append((source.label, check_members(tag, source.parser(fetch(URLS[source.url_key])))))
        except (SourceError, OSError) as error:
            problems.append(f"{source.label}: {error}")
    if not good:
        raise SourceError(f"{spec.label} okunamadı. " + " | ".join(problems))
    label, members = good[0]
    notes = [f"{p} (bu yüzden {label} kullanıldı)" for p in problems[:1] if label != spec.sources[0].label]
    if notes:
        notes += [f"{spec.label}: diğer yedek de okunamadı. {p}" for p in problems[1:]]
    for other_label, other in good[1:]:
        ours, theirs = {m.code for m in members}, {m.code for m in other}
        if ours != theirs:
            only_ours = ", ".join(sorted(ours - theirs)) or "–"
            only_theirs = ", ".join(sorted(theirs - ours)) or "–"
            notes.append(f"{spec.label}: ikinci kaynak ({other_label}) farklı. Sadece {label} listesinde: {only_ours}; "
                         f"sadece {other_label} listesinde: {only_theirs}. Biri gecikmiş olabilir.")
    fallback = label != spec.sources[0].label
    agreed = any({m.code for m in other} == {m.code for m in members} for _, other in good[1:])
    return Reading(members, label, notes, fallback=fallback, verified=not fallback or agreed)


# ---------------------------------------------------------------------------------------------------------------
# Sektör eşlemesi (kaynaktaki sektör → semboller.csv'deki Türkçe sektör)
# ---------------------------------------------------------------------------------------------------------------

OTHER = "Diğer"

KAP_SECTORS = {
    "BANKALAR": "Banka",
    "ULAŞTIRMA VE DEPOLAMA": "Ulaştırma",
    "SAVUNMA": "Savunma",
    "HOLDİNGLER VE YATIRIM ŞİRKETLERİ": "Holding",
    "PERAKENDE TİCARET": "Perakende",
    "TOPTAN TİCARET": "Toptan ticaret",
    "GIDA, İÇECEK VE TÜTÜN": "Gıda ve içecek",
    "GAYRİMENKUL YATIRIM ORTAKLIKLARI": "Gayrimenkul",
    "GAYRİMENKUL FAALİYETLERİ": "Gayrimenkul",
    "İNŞAAT VE BAYINDIRLIK İŞLERİ": "İnşaat",
    "ANA METAL SANAYİ": "Metal sanayi",
    "METAL EŞYA MAKİNE ELEKTRİKLİ CİHAZLAR VE ULAŞIM ARAÇLARI": "Makine ve ekipman",
    "KİMYA İLAÇ PETROL LASTİK VE PLASTİK ÜRÜNLER": "Kimya",
    "TAŞ VE TOPRAĞA DAYALI": "Çimento, cam ve seramik",
    "TEKSTİL, GİYİM EŞYASI VE DERİ": "Tekstil",
    "KAĞIT VE KAĞIT ÜRÜNLERİ BASIM": "Kağıt",
    "ORMAN ÜRÜNLERİ VE MOBİLYA": "Orman ürünleri",
    "TELEKOMÜNİKASYON": "Telekomünikasyon",
    "BİLİŞİM": "Bilişim",
    "ELEKTRİK GAZ VE BUHAR": "Enerji",
    "HAM PETROL VE DOĞAL GAZ ÇIKARTILMASI": "Enerji",
    "METAL CEVHERİ MADENCİLİĞİ": "Madencilik",
    "KÖMÜR VE LİNYİT MADENCİLİĞİ": "Madencilik",
    "DİĞER MADENCİLİK VE TAŞ OCAKÇILIĞI": "Madencilik",
    "SİGORTA ŞİRKETLERİ": "Sigorta",
    "ARACI KURUMLAR": "Aracı kurum",
    "FİNANSAL KİRALAMA VE FAKTORİNG ŞİRKETLERİ": "Finansal hizmetler",
    "FİNANSMAN ŞİRKETLERİ": "Finansal hizmetler",
    "KONAKLAMA": "Turizm",
    "YİYECEK VE İÇECEK HİZMETLERİ": "Restoran",
    "İNSAN SAĞLIĞI VE SOSYAL HİZMETLER": "Sağlık hizmetleri",
    "SPOR FAALİYETLERİ EĞLENCE VE OYUN FAALİYETLERİ": "Eğlence",
    "TARIM VE HAYVANCILIK AVCILIK VE İLGİLİ HİZMET FAALİYETLERİ": "Tarım",
}
# Şirketin adında geçerse KAP'ın geniş sektöründen önce gelen, daha belirgin sözcükler
KAP_TITLE_FIRST = (("DEMİR ÇELİK", "Demir çelik"), ("DEMİR VE ÇELİK", "Demir çelik"), ("OTOMOTİV", "Otomotiv"),
                   ("OTOMOBİL", "Otomotiv"), ("RAFİNERİ", "Rafineri"), ("PETROKİMYA", "Petrokimya"),
                   ("HAVALİMAN", "Ulaştırma"), ("ÇİMENTO", "Çimento"), ("ŞİŞE VE CAM", "Cam"),
                   ("BİRACILIK", "İçecek"), ("İÇECEK", "İçecek"))
# KAP'ın sektör sayfasında olmayanlar (bankalar) için şirketin adından
KAP_TITLE_WORDS = (("BANKASI", "Banka"), ("BANK ", "Banka"), ("SİGORTA", "Sigorta"), ("HOLDİNG", "Holding"),
                   ("GAYRİMENKUL YATIRIM ORTAKLIĞI", "Gayrimenkul"), ("ENERJİ", "Enerji"))


def sector_bist(kap_sector: str | None, title: str) -> str | None:
    """Önce addaki belirgin sözcük, sonra KAP sektörü, sonra addaki genel sözcük (ör. BANKASI)."""
    upper = f" {title.upper()} "
    for word, sector in KAP_TITLE_FIRST:
        if word in upper:
            return sector
    if kap_sector and kap_sector in KAP_SECTORS:
        return KAP_SECTORS[kap_sector]
    for word, sector in KAP_TITLE_WORDS:
        if word in upper:
            return sector
    return None


DAX_BRANCHES = {
    "Chemie, Pharma": "İlaç ve kimya",
    "Medizintechnik, Kliniken": "Sağlık",
    "Elektrotechnik, Energietechnik": "Enerji ekipmanı",
    "Automobil (Produktion)": "Otomotiv",
    "Automobil (Zulieferer)": "Otomotiv parçaları",
    "Automobil": "Otomotiv",
    "Nutzfahrzeuge (Produktion)": "Ticari araç",
    "Nutzfahrzeuge": "Ticari araç",
    "Banken": "Banka",
    "Versicherungen": "Sigorta",
    "Rückversicherungen": "Sigorta",
    "Börsen": "Borsa ve finansal hizmetler",
    "Finanzdienstleistungen": "Finansal hizmetler",
    "Chemie (Handel)": "Kimya dağıtımı",
    "Chemie": "Kimya",
    "Pharma": "İlaç",
    "Biotechnologie": "Biyoteknoloji",
    "Medizintechnik": "Tıbbi cihaz",
    "Kliniken": "Sağlık hizmetleri",
    "Gesundheit": "Sağlık",
    "Software": "Yazılım",
    "Halbleiter": "Yarı iletken",
    "Telekommunikation": "Telekomünikasyon",
    "Elektrotechnik": "Sanayi",
    "Energietechnik": "Enerji ekipmanı",
    "Energie (Versorgung)": "Enerji",
    "Energie": "Enerji",
    "Maschinenbau": "Makine",
    "Industrie": "Sanayi",
    "Baustoffe": "İnşaat malzemeleri",
    "Bau": "İnşaat",
    "Immobilien": "Gayrimenkul",
    "Logistik": "Lojistik",
    "Luftfahrt": "Havacılık ve savunma",
    "Raumfahrt": "Havacılık ve savunma",
    "Rüstung": "Savunma",
    "Wehrtechnik": "Savunma",
    "Sportartikel": "Giyim",
    "Bekleidung": "Giyim",
    "Mode": "Giyim",
    "Konsumgüter (Produktion)": "Tüketim ürünleri",
    "Konsumgüter": "Tüketim ürünleri",
    "Lebensmittel": "Gıda",
    "Getränke": "İçecek",
    "Handel": "Perakende",
    "Einzelhandel": "Perakende",
    "Versandhandel (Mode)": "E-ticaret",
    "Versandhandel": "E-ticaret",
    "Online-Marktplätze": "İnternet",
    "Internet": "İnternet",
    "Medien": "Medya",
    "Touristik": "Turizm",
    "Reisen": "Turizm",
    "Stahl": "Demir çelik",
    "Transport": "Ulaştırma",
    # 07.12.2026: MDAX tablosundaki adlar
    "Automobilzulieferer": "Otomotiv parçaları",
    "Automobil- und Maschinenbauzulieferer": "Otomotiv parçaları",
    "Automobilhersteller": "Otomotiv",
    "Bremssysteme": "Otomotiv parçaları",
    "Motorenhersteller": "Makine",
    "Flurfördergeräte": "Makine",
    "Anlagenbau": "Makine",
    "Rohstoffe": "Metal sanayi",
    "Stahlindustrie": "Demir çelik",
    "Elektronischer Handel": "E-ticaret",
    "IT-Dienstleistung": "Bilişim",
    "Industriedienstleistungen": "İş hizmetleri",
    "Ticketvertrieb": "Eğlence",
    "Onlinedienste": "İnternet",
    "Internetdienstanbieter": "İnternet",
    "Internet-Provider": "İnternet",
    "Fluggesellschaft": "Havayolu",
    "Flughafenbetreiber": "Ulaştırma",
    "Banken und Versicherungen": "Finansal hizmetler",
    "Finanztechnologie": "Finansal teknoloji",
    "Halbleiterhersteller": "Yarı iletken",
    "Halbleiterindustrie": "Yarı iletken",
    "Halbleitertechnik": "Yarı iletken ekipmanı",
    "Spezial-Chemieprodukte": "Kimya",
    "Düngemittel": "Kimya",
    "Luft- und Raumfahrttechnik": "Havacılık ve savunma",
    "Rüstungsindustrie": "Savunma",
    "Photonik": "Teknoloji donanım",
    "Holding": "Holding",
    "Mischkonzern": "Holding",
    "Labortechnologie": "Tıbbi cihaz",
    "Werft": "Gemi inşa",
}


def sector_dax(branche: str | None) -> str | None:
    """Wikipedia'daki "Branche": önce tam eşleşme, sonra virgülle ayrılmış ilk bilinen parça."""
    if not branche:
        return None
    if branche in DAX_BRANCHES:
        return DAX_BRANCHES[branche]
    for part in (p.strip() for p in branche.split(",")):
        for key in (part, re.sub(r"\s*\(.*\)$", "", part)):
            if key in DAX_BRANCHES:
                return DAX_BRANCHES[key]
    return None


# Kaynağın kendi sektör adını verdiği listeler (07.12.2026): ad → semboller.csv'deki Türkçe sektör.
GICS_SECTORS = {  # S&P 100 (Wikipedia): Nasdaq özeti alınamazsa
    "Information Technology": "Teknoloji",
    "Health Care": "Sağlık",
    "Financials": "Finansal hizmetler",
    "Industrials": "Sanayi",
    "Communication Services": "İletişim hizmetleri",
    "Consumer Discretionary": "Tüketim",
    "Consumer Staples": "Temel tüketim",
    "Energy": "Enerji",
    "Utilities": "Elektrik hizmetleri",
    "Real Estate": "Gayrimenkul",
    "Materials": "Hammadde",
}
ICB_SECTORS = {  # FTSE 100 (Wikipedia): FTSE Industry Classification Benchmark
    "Aerospace and Defense": "Havacılık ve savunma",
    "Alternative Energy": "Enerji",
    "Automobiles and Parts": "Otomotiv",
    "Banks": "Banka",
    "Beverages": "İçecek",
    "Chemicals": "Kimya",
    "Closed End Investments": "Yatırım ortaklığı",
    "Construction and Materials": "İnşaat malzemeleri",
    "Consumer Services": "Tüketici hizmetleri",
    "Electricity": "Elektrik hizmetleri",
    "Electronic and Electrical Equipment": "Elektrik ekipmanı",
    "Finance and Credit Services": "Finansal hizmetler",
    "Food Producers": "Gıda",
    "Gas, Water and Multi-utilities": "Su ve gaz hizmetleri",
    "General Industrials": "Sanayi",
    "Health Care Providers": "Sağlık hizmetleri",
    "Household Goods and Home Construction": "Konut ve ev ürünleri",
    "Industrial Engineering": "Makine",
    "Industrial Materials": "Hammadde",
    "Industrial Metals and Mining": "Madencilik",
    "Industrial Support Services": "İş hizmetleri",
    "Industrial Transportation": "Ulaştırma",
    "Investment Banking and Brokerage Services": "Finansal hizmetler",
    "Leisure Goods": "Eğlence ürünleri",
    "Life Insurance": "Sigorta",
    "Media": "Medya",
    "Medical Equipment and Services": "Tıbbi cihaz",
    "Non-life Insurance": "Sigorta",
    "Non-Renewable Energy": "Enerji",
    "Oil, Gas and Coal": "Enerji",
    "Personal Care, Drug and Grocery Stores": "Temel tüketim",
    "Personal Goods": "Tüketim ürünleri",
    "Pharmaceuticals and Biotechnology": "İlaç",
    "Pharmaceuticals, Biotechnology and Marijuana Producers": "İlaç",
    "Precious Metals and Mining": "Değerli metal",
    "Real Estate Investment and Services": "Gayrimenkul",
    "Real Estate Investment Trusts": "Gayrimenkul",
    "Retailers": "Perakende",
    "Software and Computer Services": "Yazılım",
    "Technology Hardware and Equipment": "Teknoloji donanım",
    "Telecommunications Equipment": "Ağ ekipmanı",
    "Telecommunications Service Providers": "Telekomünikasyon",
    "Tobacco": "Tütün",
    "Travel and Leisure": "Turizm",
    "Waste and Disposal Services": "İş hizmetleri",
}
NIKKEI_SECTORS = {  # Nikkei 225: Nikkei'nin 36 sanayi sınıfı
    "Air Transport": "Havayolu",
    "Automobiles & Auto parts": "Otomotiv",
    "Banking": "Banka",
    "Chemicals": "Kimya",
    "Communications": "Telekomünikasyon",
    "Construction": "İnşaat",
    "Electric Machinery": "Elektrik ve elektronik",
    "Electric Power": "Elektrik hizmetleri",
    "Fishery": "Gıda",
    "Foods": "Gıda",
    "Gas": "Gaz dağıtımı",
    "Glass & Ceramics": "Çimento, cam ve seramik",
    "Information and Communications": "Bilişim ve iletişim",
    "Insurance": "Sigorta",
    "Land Transport": "Lojistik",
    "Machinery": "Makine",
    "Marine Transport": "Denizcilik",
    "Mining": "Madencilik",
    "Nonferrous Metals": "Metal sanayi",
    "Other Financial Services": "Finansal hizmetler",
    "Other Manufacturing": "Sanayi",
    "Petroleum": "Enerji",
    "Pharmaceuticals": "İlaç",
    "Precision Instruments": "Hassas cihazlar",
    "Pulp & Paper": "Kağıt",
    "Railway & Bus": "Ulaştırma",
    "Real Estate": "Gayrimenkul",
    "Retail": "Perakende",
    "Rubber": "Lastik",
    "Securities": "Aracı kurum",
    "Services": "Hizmet",
    "Shipbuilding": "Gemi inşa",
    "Steel": "Demir çelik",
    "Textiles & Apparel": "Tekstil",
    "Trading Companies": "Toptan ticaret",
    "Transportation Equipment": "Ulaşım araçları",
    "Warehousing": "Lojistik",
}
SECTOR_TABLES = {"SP100": GICS_SECTORS, "SP500": GICS_SECTORS, "FTSE100": ICB_SECTORS, "N225": NIKKEI_SECTORS}

# Nasdaq "Industry" metninde aranan sözcükler (ilk eşleşen); bulunmazsa "Sector".
NASDAQ_INDUSTRY_WORDS = (
    ("semiconductor", "Yarı iletken"),
    ("software", "Yazılım"),
    ("biotechnology", "Biyoteknoloji"),
    ("biological", "Biyoteknoloji"),
    ("pharmaceutical", "İlaç"),
    ("hospital", "Sağlık hizmetleri"),  # G-1013: brüt kârı şişkin, puanda ayrı tutulur
    ("nursing", "Sağlık hizmetleri"),
    ("managed health", "Sağlık hizmetleri"),
    ("medical", "Tıbbi cihaz"),
    ("dental", "Tıbbi cihaz"),
    ("aerospace", "Havacılık ve uzay"),
    ("electric utilit", "Elektrik hizmetleri"),
    ("power generation", "Elektrik hizmetleri"),
    ("oil and gas field", "Enerji hizmetleri"),
    ("oil", "Enerji"),
    ("natural gas", "Enerji"),
    ("restaurant", "Restoran"),
    ("beverage", "İçecek"),
    ("food", "Gıda"),
    ("catalog", "E-ticaret"),
    ("retail", "Perakende"),
    ("stores", "Perakende"),
    ("auto", "Otomotiv"),
    ("railroad", "Ulaştırma"),
    ("trucking", "Ulaştırma"),
    ("transport", "Ulaştırma"),
    ("hotel", "Turizm"),
    ("travel", "Turizm"),
    ("edp services", "Yazılım"),
    ("internet", "İnternet"),
    ("telecommunications equipment", "Telekomünikasyon"),
    ("communications equipment", "Ağ ekipmanı"),
    ("telecommunication", "Telekomünikasyon"),
    ("cable", "Telekomünikasyon"),
    ("computer", "Teknoloji donanım"),
    ("electronic", "Teknoloji donanım"),
    ("chemical", "Kimya"),
    ("industrial gases", "Kimya"),
    ("entertainment", "Medya ve eğlence"),
    ("movies", "Medya ve eğlence"),
    ("business services", "İş hizmetleri"),
    ("commercial services", "İş hizmetleri"),
    ("publishing", "Medya"),
    ("ordnance", "Savunma"),
    ("garment", "Giyim"),
    ("industrial machinery", "Sanayi"),
)
NASDAQ_SECTORS = {
    "technology": "Teknoloji",
    "health care": "Sağlık",
    "industrials": "Sanayi",
    "consumer discretionary": "Tüketim",
    "consumer staples": "Temel tüketim",
    "utilities": "Elektrik hizmetleri",
    "energy": "Enerji",
    "finance": "Finansal hizmetler",
    "telecommunications": "Telekomünikasyon",
    "basic materials": "Hammadde",
    "real estate": "Gayrimenkul",
}


def sector_nasdaq(sector: str | None, industry: str | None) -> str | None:
    text = (industry or "").lower()
    for word, turkish in NASDAQ_INDUSTRY_WORDS:
        if word in text:
            return turkish
    return NASDAQ_SECTORS.get((sector or "").strip().lower())


# ---------------------------------------------------------------------------------------------------------------
# Adlar
# ---------------------------------------------------------------------------------------------------------------

_TR_LOWER = str.maketrans({"I": "ı", "İ": "i"})
_TR_UPPER = str.maketrans({"i": "İ", "ı": "I"})
_SMALL_WORDS = {"ve", "and", "of", "the", "für", "und"}
_BIST_SUFFIXES = (" T.A.Ş.", " T.A.O.", " A.Ş.", " A.O.", " A.S.", " AS")
_US_TAILS = re.compile(
    r"\s+(Class [A-Z] )?(Common Stock|Capital Stock|Ordinary Shares?|American Depositary Shares?|ADS|"
    r"Subordinate Voting Shares|New York Registry Shares)\b.*$", re.I)
_COMPANY_FORMS = re.compile(r",?(?<!&)\s+(Inc|Corp|Corporation|Co|Ltd|Limited|plc|N\.V|S\.A|SE|AG|KGaA|& Co\.? KGaA|"
                            r"K\.K|Holdings,? I)\.?$", re.I)
# BÜYÜK HARF yazan kaynakta (Nikkei) üç harfe kadar sözcük kısaltma sayılır ve öyle kalır (NH, AGC); bunlar hariç.
_SHORT_WORDS = {"THE", "AND", "OF", "GAS", "OIL", "AIR", "CO", "NEW", "SUN", "KAO", "OJI", "DAI", "TOA", "TOHO"}


def _upper_source_title(name: str) -> str:
    words = []
    for i, word in enumerate(name.split()):
        letters = re.sub(r"[^A-Za-z]", "", word)
        plain = letters == word.strip(".,()")
        if word.upper() in ("CO.", "CO.,"):
            words.append("Co.")  # "Mitsui & Co."
        elif not plain or (len(letters) <= 3 and word.upper() not in _SHORT_WORDS) or not word.isupper():
            words.append(word)  # MS&AD, O.S.K.LINES, NH, M3 olduğu gibi
        elif i and word.lower() in _SMALL_WORDS:
            words.append(word.lower())
        else:
            words.append(word.capitalize())
    return " ".join(words)


def _tr_title(text: str) -> str:
    words = []
    for i, word in enumerate(text.translate(_TR_LOWER).lower().split()):
        if i and word in _SMALL_WORDS:
            words.append(word)
            continue
        parts = []
        for part in word.split("-"):  # Coca-Cola
            letters = list(part)
            for j, ch in enumerate(letters):
                if ch.isalpha():
                    letters[j] = ch.translate(_TR_UPPER).upper()
                    break
            parts.append("".join(letters))
        words.append("-".join(parts))
    return " ".join(words)


def clean_name(raw: str, tag: str) -> str:
    """Kaynaktaki şirket adını listeye yazılacak hâle getirir (adlar incelemede düzeltilebilir)."""
    name = unicodedata.normalize("NFC", raw)
    name = re.sub(r"<[^>]*>", " ", name)
    name = re.sub(r"[^\w .,&'()/+-]", " ", name)
    name = " ".join(name.split())
    style = INDEXES[tag].names if tag in INDEXES else "sirket"
    if style == "bist":
        for suffix in _BIST_SUFFIXES:
            if name.upper().endswith(suffix):
                name = name[: -len(suffix)]
                break
        name = _tr_title(name)
    else:
        name = _US_TAILS.sub("", name)
        for _ in range(2):
            name = _COMPANY_FORMS.sub("", name).strip(" ,")
        if style == "buyuk":
            name = _upper_source_title(name)
    return name[:80].strip() or "?"


# ---------------------------------------------------------------------------------------------------------------
# Güncelleme
# ---------------------------------------------------------------------------------------------------------------

COLUMNS = ["symbol", "name", "group", "exchange", "currency", "asset_class", "sector", "indices", "timezone"]
NOTE_START, NOTE_END = "<!-- endeks-guncelle:başla -->", "<!-- endeks-guncelle:bitir -->"
MAX_LOG_LINES = 30


@dataclass
class Change:
    tag: str
    source: str
    entered: list[tuple[str, str, str, bool]] = field(default_factory=list)  # sembol, ad, sektör, sektör bulundu mu
    retagged: list[str] = field(default_factory=list)  # var olan satıra etiket eklendi
    first_fill: bool = False  # liste katalogda yeni: girişler tarihli değişiklik değil
    left: list[tuple[str, bool]] = field(default_factory=list)  # sembol, hiçbir listede kalmadı mı

    @property
    def any(self) -> bool:
        return bool(self.entered or self.retagged or self.left)

    def short(self) -> str:
        plus = [f"+{s}" for s, *_ in self.entered] + [f"+{s}" for s in self.retagged]
        minus = [f"−{s}" for s, _ in self.left]
        return f"{INDEXES[self.tag].label}: {', '.join(plus + minus)}"


@dataclass
class Result:
    ok: bool
    changed: bool = False
    title: str = ""
    body: str = ""
    error: str = ""
    sources: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)  # doğrulanamayan listeler (G-1210)


def _read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            raise SourceError(f"{path.name} sütunları beklenenden farklı: {reader.fieldnames}")
        return list(reader)


def _write_rows(path: Path, rows: list[dict]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(buffer.getvalue(), encoding="utf-8")


def _tags(row: dict) -> list[str]:
    return [t for t in row["indices"].split(";") if t]


def _find_sector(tag: str, member: Member, fetch: Callable[[str], str], cache: dict) -> str | None:
    kind = INDEXES[tag].sectors
    if kind == "tablo":
        return SECTOR_TABLES[tag].get(member.sector_hint or "")
    if kind == "mdax":
        if "mdax" not in cache:
            try:
                cache["mdax"] = parse_wikipedia_branches(fetch(URLS["wikipedia_mdax"]))
            except (OSError, SourceError):
                cache["mdax"] = {}
        return sector_dax(branch_by_name(cache["mdax"], member.name))
    if kind == "kap":
        if "kap" not in cache:
            try:
                cache["kap"] = parse_kap_sectors(fetch(URLS["kap_sektorler"]))
            except OSError:
                cache["kap"] = {}
        return sector_bist(cache["kap"].get(member.code), member.name)
    if kind == "dax":
        hint = member.sector_hint
        if hint is None:
            if "wiki" not in cache:
                try:
                    cache["wiki"] = {m.code: m.sector_hint for m in parse_wikipedia_dax(fetch(URLS["wikipedia_dax"]))}
                except (OSError, SourceError):
                    cache["wiki"] = {}
            hint = cache["wiki"].get(member.code)
        return sector_dax(hint)
    try:
        sector = sector_nasdaq(*parse_nasdaq_summary(fetch(URLS["nasdaq_ozet"].format(symbol=member.code))))
    except OSError:
        sector = None
    return sector or SECTOR_TABLES.get(tag, {}).get(member.sector_hint or "")


RECENT_DAYS = 30  # yedek kaynağın listesi en çok bu kadar gecikmiş sayılır


def recent_events(text: str, tag: str, today: str) -> dict[str, str]:
    """Listenin son `RECENT_DAYS` günde kaydedilmiş değişiklikleri: sembol → son değişiklik ("giris" / "cikis")."""
    since = (date.fromisoformat(today) - timedelta(days=RECENT_DAYS)).isoformat()
    # BIST 30'a giren pay BIST 100 etiketini de alır; kayıtta yalnız BIST 30 girişi vardır.
    wider = {t for t, spec in INDEXES.items() if t != tag and tag in spec.row["indices"].split(";")}
    lines = sorted((r for r in csv.DictReader(io.StringIO(text)) if r["date"] >= since
                    and (r["index"] == tag or r["index"] in wider and r["change"] == "giris")),
                   key=lambda r: r["date"])
    return {r["symbol"]: r["change"] for r in lines}


def regroup_us(rows: list[dict]) -> list[str]:
    """ABD hisselerini üyeliğe göre doğru gruba taşır; taşınan sembolleri döndürür.

    Katalogda NASDAQ grubu yalnız NASDAQ-100 üyeleridir, diğer S&P üyeleri NYSE grubundadır. Etiketi kalmayan eski
    üyeye dokunulmaz.
    """
    moved = []
    for row in [r for r in rows if r["group"] in ("nasdaq", "nyse") and r["asset_class"] == "hisse" and _tags(r)]:
        spec = INDEXES["NASDAQ100" if "NASDAQ100" in _tags(row) else "SP500"]
        if row["group"] == spec.row["group"]:
            continue
        rows.remove(row)
        row["group"], row["exchange"] = spec.row["group"], spec.row["exchange"]
        last = max((i for i, r in enumerate(rows) if r["group"] == row["group"]), default=len(rows) - 1)
        rows.insert(last + 1, row)
        moved.append(row["symbol"])
    return moved


def apply_changes(rows: list[dict], tag: str, reading: Reading, fetch: Callable[[str], str],
                  recent: dict[str, str] | None = None) -> Change:
    """Listeyi satırlara işler. `recent` (`recent_events`): yedek kaynağın geri alamayacağı yeni değişiklikler."""
    spec = INDEXES[tag]
    change = Change(tag, reading.source)
    wanted = {spec.symbol(m.code): m for m in reading.members}
    current = {row["symbol"] for row in rows if tag in _tags(row)}
    entering = [s for s in wanted if s not in current]  # kaynaktaki sırayla
    leaving = [row["symbol"] for row in rows if row["symbol"] in current - set(wanted)]
    if recent:
        held = ([s for s in entering if recent.get(s) == "cikis"], [s for s in leaving if recent.get(s) == "giris"])
        entering = [s for s in entering if s not in held[0]]
        leaving = [s for s in leaving if s not in held[1]]
        if any(held):
            what = ", ".join([f"{s} (çıkmıştı)" for s in held[0]] + [f"{s} (girmişti)" for s in held[1]])
            reading.notes.append(f"{spec.label}: {reading.source} son {RECENT_DAYS} günün kayıtlı değişikliklerini "
                                 f"içermiyor; liste eski sayıldı, şunlara dokunulmadı: {what}.")
    # İlk doldurmada (liste katalogda henüz yokken) hepsi "giren" olur; koruma
    # yalnız yerleşmiş listelerde anlamlıdır.
    established = len(current) >= spec.count[0] * 2 / 3
    change.first_fill = not current
    if established and len(entering) > len(wanted) / 3:
        raise SourceError(f"{spec.label}: bir seferde çok değişiklik ({len(entering)} giren); kaynak bozuk olabilir.")

    for symbol in leaving:
        row = next(r for r in rows if r["symbol"] == symbol)
        row["indices"] = ";".join(t for t in _tags(row) if t != tag)
        # 07.12 (hayatta kalma yanılgısı): satır silinmez. Eski üye katalogda kalır ki geçmişe dönük testte
        # üye olduğu günlerle (`veri/endeks_degisiklikleri.csv`) teste girebilsin; hiçbir listede görünmez.
        orphan = not row["indices"] and row["asset_class"] == "hisse"
        change.left.append((symbol, orphan))

    cache: dict = {}
    by_symbol = {row["symbol"]: row for row in rows}
    for symbol in entering:
        member = wanted[symbol]
        if symbol in by_symbol:
            row = by_symbol[symbol]
            tags = _tags(row) + [t for t in spec.row["indices"].split(";") if t not in _tags(row)]
            order = list(INDEXES)  # etiketler hep aynı sırada: BIST30;BIST100, NASDAQ100;SP100
            row["indices"] = ";".join(sorted(tags, key=lambda t: order.index(t) if t in order else len(order)))
            change.retagged.append(symbol)
            continue
        sector = _find_sector(tag, member, fetch, cache)
        new = {"symbol": symbol, "name": clean_name(member.name, tag), "sector": sector or OTHER, **spec.row}
        new = {column: new[column] for column in COLUMNS}
        last = max((i for i, row in enumerate(rows) if row["group"] == spec.row["group"]), default=len(rows) - 1)
        rows.insert(last + 1, new)
        by_symbol[symbol] = new
        change.entered.append((symbol, new["name"], new["sector"], sector is not None))
    return change


def _counts_line(rows: list[dict]) -> str:
    parts = []
    for tag, spec in INDEXES.items():
        count = sum(1 for row in rows if tag in _tags(row))
        parts.append(f"{spec.label} = {count} {NOTE_UNITS[tag]}")
    return "Güncel sayılar: " + ", ".join(parts) + "."


def update_note(text: str, rows: list[dict], changes: list[Change], today: str) -> str:
    """`semboller_kaynak.md`'nin otomatik bölümü: güncel sayılar ve tarihli değişiklik kaydı (en yenisi üstte)."""
    start, end = text.find(NOTE_START), text.find(NOTE_END)
    if start == -1 or end == -1:
        raise SourceError("semboller_kaynak.md'de otomatik bölüm işaretleri yok.")
    old = text[start + len(NOTE_START):end]
    log = [line for line in old.splitlines() if line.startswith("- ")]
    log = [line for line in log if "henüz yok" not in line]
    new_lines = [f"- {today} · {c.short()} (kaynak: {c.source})" for c in changes if c.any]
    log = (new_lines + log)[:MAX_LOG_LINES]
    block = "\n".join(["", _counts_line(rows), "", "Otomatik değişiklikler (en yenisi üstte):", *log, ""])
    return text[: start + len(NOTE_START)] + block + text[end:]


def proposal(changes: list[Change], notes: list[str], sources: dict[str, str]) -> tuple[str, str]:
    active = [c for c in changes if c.any]
    title = "Endeks listeleri güncellendi (" + "; ".join(c.short() for c in active) + ")"
    lines = ["Günlük endeks kontrolü (`.github/kontrol/endeks_guncelle.py`) bileşen değişikliği buldu.", ""]
    for c in active:
        lines.append(f"## {INDEXES[c.tag].label} (kaynak: {c.source})")
        for symbol, name, sector, found in c.entered:
            mark = "" if found else " ⚠️ sektör bulunamadı, elle düzeltilmeli"
            lines.append(f"- Giren: `{symbol}` {name} · sektör: {sector}{mark}")
        for symbol in c.retagged:
            lines.append(f"- Giren (listede zaten vardı, etiket eklendi): `{symbol}`")
        for symbol, deleted in c.left:
            what = ("hiçbir listede kalmadı; satır eski üye olarak katalogda kalır" if deleted
                    else "etiket silindi, satır başka etiketle kalıyor")
            lines.append(f"- Çıkan: `{symbol}` ({what})")
        lines.append("")
    lines.append("## Kaynaklar")
    lines += [f"- {INDEXES[tag].label}: {label}" for tag, label in sources.items()]
    if notes:
        lines += ["", "## Dikkat", *(f"- {note}" for note in notes)]
    lines += ["", "## İncelemede",
              "- Yeni şirketlerin adı ve sektörü kontrol edilmeli (\"Diğer\" yazanlar elle düzeltilir).",
              "- Bu öneri kendiliğinden birleştirilmez.",
              "- Giriş ve çıkışlar tarihiyle `veri/endeks_degisiklikleri.csv`'ye yazıldı: toplu test eski üyeleri "
              "üye oldukları günlerle test eder (hayatta kalma yanılgısı, `vela.data.membership`)."]
    return title, "\n".join(lines) + "\n"


EVENT_HEADER = "date,index,symbol,change\n"


def events_text(text: str, changes: list[Change], today: str) -> str:
    """`endeks_degisiklikleri.csv`'nin yeni içeriği: eski satırlar + bugünün girişleri ve çıkışları (07.12).

    Bir listenin ilk doldurması (katalogda hiç üyesi yokken) giriş sayılmaz: üyelerin ne zamandan beri endekste
    olduğu bilinmiyor; kayıt yoksa bugünkü durum geçmişe uygulanır (`vela.data.membership`).
    """
    lines = [f"{today},{c.tag},{symbol},giris" for c in changes if not c.first_fill
             for symbol in [s for s, *_ in c.entered] + c.retagged]
    lines += [f"{today},{c.tag},{symbol},cikis" for c in changes for symbol, _ in c.left]
    body = text if text.startswith(EVENT_HEADER) else EVENT_HEADER
    return body + "".join(line + "\n" for line in lines)


def update(root: Path, fetch: Callable[[str], str], today: str) -> Result:
    """Listeleri okur, gerekiyorsa `semboller.csv`, `semboller_kaynak.md` ve `endeks_degisiklikleri.csv`'yi yazar.

    Hata olursa hiçbiri yazılmaz.
    """
    csv_path, note_path = root / "veri" / "semboller.csv", root / "veri" / "semboller_kaynak.md"
    events_path = root / "veri" / "endeks_degisiklikleri.csv"
    try:
        rows = _read_rows(csv_path)
        readings = {tag: read_index(tag, fetch) for tag in INDEXES}
        for tag in [t for t, reading in readings.items() if reading.fallback]:
            try:  # arada dakikalar geçti: geçici zaman aşımı düzelmiş olabilir
                again = read_index(tag, fetch)
            except SourceError:
                continue  # yedek de bu kez cevap vermedi: ilk okuma geçerli
            readings[tag] = again if not again.fallback else readings[tag]
        unverified = [tag for tag, reading in readings.items() if not reading.verified]
        old_events = events_path.read_text(encoding="utf-8") if events_path.is_file() else ""
        changes = [apply_changes(rows, tag, reading, fetch,
                                 recent_events(old_events, tag, today) if reading.fallback else None)
                   for tag, reading in readings.items()]
        note = note_path.read_text(encoding="utf-8")
        sources = {tag: reading.source for tag, reading in readings.items()}
        notes = [note for reading in readings.values() for note in reading.notes]
        if not any(c.any for c in changes):
            return Result(True, False, sources=sources, notes=notes, unverified=unverified)
        moved = regroup_us(rows)
        if moved:
            notes.append(f"NASDAQ-100 üyeliği değiştiği için grubuna taşındı (NASDAQ / NYSE): "
                         f"{', '.join(f'`{s}`' for s in moved)}.")
        new_note = update_note(note, rows, changes, today)
        new_events = events_text(old_events, changes, today)
    except SourceError as error:
        return Result(False, error=str(error))
    _write_rows(csv_path, rows)
    note_path.write_text(new_note, encoding="utf-8")
    events_path.write_text(new_events, encoding="utf-8", newline="\n")
    title, body = proposal(changes, notes, sources)
    return Result(True, True, title, body, sources=sources, notes=notes, unverified=unverified)


UNVERIFIED_LIMIT = 3  # liste bu kadar gün üst üste yalnız yedekle okunursa iş akışı kırmızı olur


def record_unverified(path: Path, tags: list[str], today: str) -> list[str]:
    """Doğrulanamayan günleri `path`'e yazar (liste → günler); sınıra ulaşan listeleri döndürür.

    Dosya iş akışının önbelleğindedir, depoya yazılmaz. Birinci kaynak okununca listenin kaydı silinir.
    """
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        days = {tag: sorted({*old.get(tag, []), today}) for tag in tags}
    except (OSError, ValueError, AttributeError, TypeError):  # dosya yok ya da bozuk: baştan sayılır
        days = {tag: [today] for tag in tags}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(days), encoding="utf-8")
    return [tag for tag in tags if len(days[tag]) >= UNVERIFIED_LIMIT]


def main(argv: list[str] | None = None, fetch: Callable[[str], str] = fetch_url) -> int:
    parser = argparse.ArgumentParser(description="Endeks listelerini kaynaklardan günceller (G-080).")
    parser.add_argument("--kok", type=Path, default=Path(__file__).resolve().parents[2], help="depo kökü")
    parser.add_argument("--cikti", type=Path, default=Path(".endeks"), help="öneri başlığı ve açıklaması")
    parser.add_argument("--tarih", default=datetime.now(UTC).date().isoformat())
    parser.add_argument("--durum", type=Path, help="doğrulanamayan günlerin sayacı (JSON); verilmezse sayılmaz")
    args = parser.parse_args(argv)

    result = update(args.kok, fetch, args.tarih)
    if not result.ok:
        print(f"HATA: {result.error}\nDosyalar değiştirilmedi.", file=sys.stderr)
        return 1
    for tag, label in result.sources.items():
        print(f"{INDEXES[tag].label}: {label}")
    for note in result.notes:
        print(f"Dikkat: {note}")
    args.cikti.mkdir(parents=True, exist_ok=True)
    if result.unverified:
        print("Doğrulanamadı (birinci kaynak okunamadı, iki yedek de aynı listeyi vermedi): "
              + ", ".join(INDEXES[tag].label for tag in result.unverified))
    overdue = record_unverified(args.durum, result.unverified, args.tarih) if args.durum else []
    warning = args.cikti / "dogrulanamadi.txt"
    warning.unlink(missing_ok=True)
    if overdue:
        warning.write_text(f"{', '.join(INDEXES[tag].label for tag in overdue)}: birinci kaynak en az "
                           f"{UNVERIFIED_LIMIT} gündür okunamıyor; liste elle kontrol edilmeli.\n", encoding="utf-8")
    if not result.changed:
        print("Değişiklik yok.")
        return 0
    (args.cikti / "baslik.txt").write_text(result.title + "\n", encoding="utf-8")
    (args.cikti / "aciklama.md").write_text(result.body, encoding="utf-8")
    print(result.title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
