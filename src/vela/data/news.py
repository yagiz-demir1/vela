"""Haber başlığı arşivi: resmi kurumların duyuru başlıkları, bağlantısı ve zamanı (gece veri hazırlama 3. parça, 08.12).

Nedensellik ve ileride dil modeliyle haber değerlendirmesi "o gün ne biliniyordu" sorusuna dayanır; ücretsiz kaynaklar
geçmiş başlıkları sunmaz, o yüzden arşiv ne kadar erken başlarsa o kadar uzun olur. GitHub birkaç saatte bir
çalıştırır; iş akışı ve arşiv gizli `yagiz-demir1/vela-veri` deposunun `kayit/haberler` dalındadır.

Kurallar:
- Sadece resmi kurumların RSS/Atom akışları (merkez bankaları; enerji, tarım, ilaç, ticaret ve rekabet kurumları). Yalnızca başlık, bağlantı, yayın
  zamanı saklanır; metin saklanmaz (uygulama ileride topluluğa açılacak: başkasının içeriği dağıtılmaz).
- Arşive sadece eklenir: bir satır ilk görüldüğü gibi kalır (başlık sonradan değişse de). `first_seen_utc` satırın
  ilk görüldüğü an: yayın zamanı olmayan ya da geriye tarihlenen duyuruda "o gün biliniyor muydu" buna göre sorulur.
- Bir kaynak okunamazsa diğerleri yine kaydedilir; kaynakların yarısından fazlası düşerse çıkış kodu 1.
- Yeni kaynak (G-149): `register(Source(...))`. RSS/Atom için adres yeter; KAP, sosyal medya gibi başka biçimler
  `reader` verir. Tür (`resmi` / `sirket` / `sosyal`) sert hareket açıklamasında görünür; sosyal medya kaynağı
  kayıtlı değilse açıklama "veri yok" der.
- Kaynak sağlığı (G-148): her çalışmanın özeti kaynak başına en yeni başlığı ve sessizlik süresini verir; hata vermeden
  terk edilen akış (`max_quiet_days`'i aşan) "sessiz" görünür. `--ozet` özeti dosyaya yazar.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.entities import name2codepoint
from pathlib import Path
from zoneinfo import ZoneInfo

from vela.data import tls
from vela.data.atomic import atomic_write_text

COLUMNS = ("id", "source", "title", "url", "published_utc", "first_seen_utc")
MAX_TITLE = 300
MAX_BYTES = 5_000_000
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; vela/1.0; +https://github.com/yagiz-demir1/vela)",
           "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.5"}

Fetch = Callable[[str], bytes | str]

# Kaynak türleri (G-149). Uygulama topluluğa açılacak: her türde sadece başlık, bağlantı ve zaman saklanır.
KINDS = {"resmi": "resmi kurum duyurusu", "sirket": "şirket duyurusu (ör. KAP)", "sosyal": "sosyal medya"}
CODE = re.compile(r"^[a-z0-9_]+$")


@dataclass(frozen=True)
class Source:
    """Bir başlık kaynağı (G-149). RSS/Atom akışı için `url` yeter; başka biçim (ör. KAP, sosyal medya) `reader` verir:
    `reader(fetch)` → [{"title", "url", "published_utc"}] (fazla alanlar atılır, başlık temizlenir, zaman UTC'ye
    çevrilir, http(s) olmayan bağlantı atlanır). `max_quiet_days` (G-148): bu kadar gün yeni başlık gelmezse kaynak
    "sessiz" (akış adresi değişmiş ya da terk edilmiş olabilir)."""

    code: str
    title: str
    country: str
    kind: str = "resmi"
    max_quiet_days: int = 21
    url: str = ""
    reader: Callable[[Fetch], list[dict]] | None = None
    default: bool = True  # False: sadece açıkça istenince okunur (`--kaynak`; çok istek atan kaynaklar)
    zone: str = ""  # akış zamanı saat dilimi yazmadan veriyorsa kurumun saat dilimi (G-1535)
    allow_empty: bool = False  # True: boş sonuç hata değil (izlenen şirketlerin bildirimi olmayan hafta sonu, tatil)

    def read(self, fetch: Fetch) -> list[dict]:
        raw = self.reader(fetch) if self.reader else parse_feed(fetch(self.url), zone=self.zone)
        items = []
        for item in raw:
            title, url = _clean_title(str(item.get("title") or "")), str(item.get("url") or "").strip()
            if title and url.startswith(("https://", "http://")):
                published = str(item.get("published_utc") or "")
                row = {"title": title, "url": url, "published_utc": _utc(published) if published else ""}
                if item.get("key"):  # bağlantısı ortak olan kaynak (ör. NSM: sadece ana sayfa) satırı kendi anahtarıyla ayırır
                    row["key"] = str(item["key"])[:200]
                items.append(row)
        return items


def register(source: Source, *, replace: bool = False) -> Source:
    """Kaynağı kayda ekler; arşiv (`run`), kaynak sağlığı ve sert hareket açıklaması onu kendiliğinden kullanır."""
    if not CODE.match(source.code):
        raise ValueError(f"Kaynak kodu küçük harf, rakam ve _ olmalı: {source.code!r}")
    if source.code in SOURCES and not replace:
        raise ValueError(f"Kaynak zaten kayıtlı: {source.code}")
    if source.kind not in KINDS:
        raise ValueError(f"Bilinmeyen kaynak türü {source.kind!r}; olabilecekler: {', '.join(KINDS)}")
    if not source.reader and not source.url.startswith("https://"):
        raise ValueError("RSS kaynağı https adresi ister (ya da `reader` verilmeli)")
    if source.url and not source.url.startswith("https://"):
        raise ValueError("Kaynak adresi https olmalı")
    if not source.title or not source.country or source.max_quiet_days <= 0:
        raise ValueError("Kaynağın adı, ülkesi ve pozitif `max_quiet_days`'i olmalı")
    SOURCES[source.code] = source
    return source


def kind_of(code: str) -> str:
    """Arşivdeki satırın kaynak türü; kayıtta olmayan (eski) kaynak resmi sayılır."""
    source = SOURCES.get(code)
    return source.kind if source else "resmi"


def company_of(code: str, title: str) -> str:
    """Şirket bildirimi başlığının sembolü (büyük harf): ilk kelime. KAP başlığı ".IS" eki olmadan başlar."""
    first = str(title or "").split(" ", 1)[0].upper()
    return f"{first}.IS" if code == "kap" and first else first


DAY_ONLY = frozenset({"ecb", "iea"})  # G-1386: ECB'nin bazı, IEA'nın bütün satırlarında saat yok, sadece gün var (gece yarısı yazılır)


def published(row: dict) -> str:
    """Satırın yayın zamanı; yoksa ya da kaynak sadece günü verdiyse "" (o zaman ilk görülme anı kullanılır).
    `source` kaynağın kodu ya da (haber olay kaydındaki gibi) adıdır."""
    value = row.get("published_utc") or ""
    return "" if row.get("source") in (*DAY_ONLY, *(SOURCES[code].title for code in DAY_ONLY)) and value.endswith("T00:00:00Z") else value


def default_sources() -> list[str]:
    """Kaynak verilmeden okunanlar (uygulamadaki "Başlıkları güncelle" ve saatlik arşiv)."""
    return [code for code, source in SOURCES.items() if source.default]


def _sec_reader(fetch: Fetch) -> list[dict]:
    from vela.data import sec_edgar

    return sec_edgar.read(fetch)


def _kap_reader(fetch: Fetch) -> list[dict]:
    """KAP POST ister (`fetch` GET'tir, kullanılmaz); tek istek, `data/kap.py`. Ağsız denemede `kap.default_post`
    değiştirilmeli (yoksa `sources=["kap"]` gerçek istek atar)."""
    from vela.data import kap

    return kap.read()


def _nsm_reader(fetch: Fetch) -> list[dict]:
    """FCA NSM POST ister (`fetch` kullanılmaz); `data/nsm.py`. Ağsız denemede `nsm.default_post` değiştirilmeli."""
    from vela.data import nsm

    return nsm.read()


def _iea_reader(fetch: Fetch) -> list[dict]:
    from vela.data import iea

    return iea.read(fetch)


SOURCES: dict[str, Source] = {}
for _source in (
    # PPK yılda ~8 karar: 60 gün; günlük yayın yapan EIA: 10 gün.
    Source("tcmb_basin", "TCMB basın duyuruları", "TR", max_quiet_days=30, zone="Europe/Istanbul",
           url="https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Bottom+Menu/Diger/RSS/Basin+Duyurulari"),
    Source("tcmb_ppk", "TCMB PPK kararları", "TR", max_quiet_days=60, zone="Europe/Istanbul",
           url="https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Bottom+Menu/Diger/RSS/PPK+Kararlari"),
    Source("fed", "Fed basın duyuruları", "US", url="https://www.federalreserve.gov/feeds/press_all.xml"),
    Source("ecb", "ECB basın duyuruları", "EA", url="https://www.ecb.europa.eu/rss/press.html"),
    Source("boe", "Bank of England haberleri", "GB", url="https://www.bankofengland.co.uk/rss/news"),
    Source("boj", "Bank of Japan yenilikler", "JP", url="https://www.boj.or.jp/en/rss/whatsnew.xml"),
    Source("eia", "ABD Enerji Bilgi İdaresi (EIA) günlük", "US", max_quiet_days=10,
           url="https://www.eia.gov/rss/todayinenergy.xml"),
    # G-1920: sektör ve emtia için belirleyici kurumlar. Kullanım koşulları okundu (iş notu): ABD kurumları kamu malı, AB
    # Komisyonu CC BY 4.0, EMA ve FAO kaynak gösterilerek, BIS ticari olmayan kullanımda serbest.
    Source("bis", "BIS ve Basel Komitesi duyuruları", "CH", max_quiet_days=45, url="https://www.bis.org/doclist/all_pressrels.rss"),
    Source("usda", "ABD Tarım Bakanlığı (USDA)", "US", url="https://www.usda.gov/rss/latest-releases.xml"),
    Source("fao", "FAO (BM Gıda ve Tarım Örgütü)", "IT", max_quiet_days=30, url="https://www.fao.org/feeds/fao-newsroom-rss"),
    Source("ab_komisyon", "Avrupa Komisyonu duyuruları", "EA",  # `pagesize` yoksa akış son 10 duyuruyu verir: yoğun günde yetmez
           url="https://ec.europa.eu/commission/presscorner/api/rss?language=en&pagesize=50"),
    Source("fda", "ABD Gıda ve İlaç Dairesi (FDA)", "US",
           url="https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml"),
    Source("ema", "Avrupa İlaç Ajansı (EMA)", "EA", max_quiet_days=30, url="https://www.ema.europa.eu/en/news.xml"),
    Source("ustr", "ABD Ticaret Temsilciliği (USTR)", "US", url="https://ustr.gov/rss.xml"),
    Source("beyaz_saray", "Beyaz Saray başkanlık kararları", "US", url="https://www.whitehouse.gov/presidential-actions/feed/"),
    Source("ftc", "ABD rekabet kurumu (FTC)", "US", url="https://www.ftc.gov/feeds/press-release.xml"),
    Source("iea", "Uluslararası Enerji Ajansı (IEA)", "FR", url="https://www.iea.org/news", reader=_iea_reader),  # G-1923: akış değil sayfa
):
    register(_source)
# ABD şirket bildirimleri (KAP'ın ABD karşılığı): ~170 şirket = ~170 istek; ayrı ve seyrek çalışır (`--kaynak sec_edgar`).
register(Source("sec_edgar", "ABD şirket bildirimleri (SEC EDGAR: 8-K, 10-Q, 10-K, 6-K)", "US", kind="sirket",
                max_quiet_days=7, reader=_sec_reader, default=False, allow_empty=True))
# Türkiye şirket bildirimleri: KAP sık sorguyu engeller; çalışma başına tek istek, ayrı ve seyrek (`--kaynak kap`).
register(Source("kap", "KAP şirket bildirimleri (izlenen BIST hisseleri)", "TR", kind="sirket",
                max_quiet_days=10, reader=_kap_reader, default=False, allow_empty=True))
# İngiltere şirket bildirimleri (FCA NSM): izlenen LSE hisseleri; bağlantı sadece ana sayfa (FCA kullanım şartları).
register(Source("nsm", "İngiltere şirket bildirimleri (FCA NSM, izlenen LSE hisseleri)", "GB", kind="sirket",
                max_quiet_days=10, reader=_nsm_reader, default=False, allow_empty=True))

XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(element, name: str):
    for child in element:
        if _local(child.tag) == name:
            return child
    return None


def _text(element, name: str) -> str:
    child = _child(element, name)
    return "".join(child.itertext()).strip() if child is not None else ""


def _rss_link(item) -> str:
    """RSS öğesinin bağlantısı: ad alanı olmayan, metni dolu ilk `<link>` (önündeki `atom:link` değil); yoksa
    kalıcı `<guid>`, o da yoksa bir `href`."""
    for child in item:
        if child.tag == "link" and (child.text or "").strip():
            return child.text.strip()
    for child in item:
        if _local(child.tag) == "link" and "}" in str(child.tag) and child.text and child.text.strip():
            return child.text.strip()  # RSS 1.0: bütün öğeler ad alanında
    guid = _child(item, "guid")
    if guid is not None and (guid.text or "").strip().startswith("http") and guid.get("isPermaLink", "true") != "false":
        return guid.text.strip()
    for child in item:
        if _local(child.tag) == "link" and child.get("href"):
            return child.get("href").strip()
    return ""


def _html_entities(data: bytes) -> bytes:
    """XML'in tanımadığı HTML adlı karakterleri (`&nbsp;`, `&rsquo;`) sayıya çevirir; yoksa bütün akış düşerdi."""
    def replace(match):
        name = match.group(1).decode("ascii")
        if name in XML_ENTITIES or name not in name2codepoint:
            return match.group(0)
        return f"&#{name2codepoint[name]};".encode("ascii")

    return re.sub(rb"&([A-Za-z][A-Za-z0-9]*);", replace, data)


# TCMB akışı ay adını Türkçe yazıyor (G-1244), saat dilimini hiç yazmıyor (G-1535, `Source.zone`): "11 Ara 2025 14:00:00".
TURKISH_DATES = {"Oca": "Jan", "Şub": "Feb", "Mar": "Mar", "Nis": "Apr", "May": "May", "Haz": "Jun", "Tem": "Jul", "Ağu": "Aug", "Eyl": "Sep",
                 "Eki": "Oct", "Kas": "Nov", "Ara": "Dec"}
TURKISH_MONTH = re.compile(r"(?<=\d )(" + "|".join(TURKISH_DATES) + r")\w*(?= \d)")


def _utc(value: str, zone: str = "") -> str:
    """RFC 822 (RSS 2.0) ya da ISO 8601 (Atom, RSS 1.0) → `YYYY-AA-GGTSS:DD:SSZ`; okunamazsa boş. `zone`: zamanda dilim
    yazmıyorsa sayılacak saat dilimi."""
    value = value.strip()
    if not value:
        return ""
    value = TURKISH_MONTH.sub(lambda found: TURKISH_DATES[found[1]], value)
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return ""
    if moment.tzinfo is None and zone:
        moment = moment.replace(tzinfo=ZoneInfo(zone))
    if moment.tzinfo is None:  # saat dilimi yazmayan zaman yanlış saate düşer; first_seen_utc yeter
        return ""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _entry_utc(published: str, updated: str, zone: str) -> str:
    """Atom öğesinin yayın zamanı. Dilimsiz akışta (TCMB) 00:00:00 "saat girilmedi" demektir: haber gerçekte akşam çıkmış
    olabilir, gece yarısı yazılırsa saatler önce biliniyormuş gibi görünür. Aynı günün güncelleme saati kullanılır; o da yoksa boş."""
    published, updated = published.strip(), updated.strip()
    if zone and published.endswith(" 00:00:00"):
        same_day = updated.rsplit(" ", 1)[0] == published.rsplit(" ", 1)[0] and updated != published
        return _utc(updated, zone) if same_day else ""
    return _utc(published or updated, zone)


def _clean_title(raw: str) -> str:
    title = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()
    return title[:MAX_TITLE]


def parse_feed(data: bytes | str, *, zone: str = "") -> list[dict]:
    """RSS 2.0, RSS 1.0 (RDF) ya da Atom → [{"title", "url", "published_utc"}]; akış değilse `ValueError`.

    Bayt verilirse karakter kodlaması XML bildiriminden okunur (ISO-8859-1, Shift_JIS akışları bozulmaz).
    """
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if isinstance(data, str):  # metin zaten çözülmüş: bildirimdeki kodlama bir daha uygulanmasın
        raw = re.sub(rb"^(\s*<\?xml[^>]*?)\s+encoding=([\"'])[^\"']*\2", rb"\1", raw, count=1)
    try:
        root = ET.fromstring(_html_entities(raw))
    except ET.ParseError as error:
        raise ValueError(f"akış okunamadı: {error}") from error
    kind = _local(root.tag)
    if kind not in ("rss", "RDF", "feed"):
        raise ValueError(f"RSS/Atom değil (kök: {kind})")
    items = []
    for element in root.iter():
        name = _local(element.tag)
        if name == "item":
            title = _clean_title(_text(element, "title"))
            url = _rss_link(element)
            published = _utc(_text(element, "pubDate") or _text(element, "date"), zone)
        elif name == "entry":
            title = _clean_title(_text(element, "title"))
            links = [child for child in element if _local(child.tag) == "link"]
            preferred = [link for link in links if link.get("rel", "alternate") == "alternate"] or links
            url = (preferred[0].get("href") or "").strip() if preferred else ""
            published = _entry_utc(_text(element, "published"), _text(element, "updated"), zone)
        else:
            continue
        if title and url:
            items.append({"title": title, "url": url, "published_utc": published})
    return items


def row_id(source: str, url: str) -> str:
    return hashlib.sha1(f"{source}|{url}".encode("utf-8")).hexdigest()[:16]


RETIMED = frozenset({"sec_edgar"})  # G-1053: yayın zamanı yeniden okununca düzeltilen kaynaklar (kaynağın kendi kaydı)


TURKEY_OFFSET = timedelta(hours=3)
LATE_TIMED = frozenset({"tcmb_ppk", "tcmb_basin"})  # G-1244: yayın zamanı eskiden okunamadığı için boş kalan satırlar doldurulur


def retimed(row: dict, published: str) -> dict:
    """`RETIMED` kaynağın satırı daha erken yayın zamanıyla (kopya); yoksa satırın kendisi. Sadece geriye çekilir: hata
    zamanı ileri kaydırıyordu, eski kodla yazılmış bir arşiv kopyası düzelmiş zamanı geri bozmasın. `LATE_TIMED` kaynağın boş zamanı doldurulur."""
    if row.get("source") in LATE_TIMED and published and not row.get("published_utc"):
        return {**row, "published_utc": published}
    old, new = _moment(row.get("published_utc")), _moment(published)
    if row.get("source") in LATE_TIMED and old and new and old - new == TURKEY_OFFSET:
        return {**row, "published_utc": published}  # G-1535: Türkiye saati UTC diye yazılmış eski satır
    if row.get("source") in RETIMED and published and published < (row.get("published_utc") or ""):
        return {**row, "published_utc": published}
    return row


def merge(old: list[dict], new: Iterable[dict], *, now: str) -> list[dict]:
    """Eski satırlar aynen (tek istisna: `RETIMED` kaynağın düzelen yayın zamanı); daha önce görülmemiş (kaynak,
    bağlantı) çiftleri sona eklenir. Satırda `key` varsa bağlantı yerine o kullanılır (bütün satırları aynı bağlantıya
    giden kaynak)."""
    rows = list(old)
    seen = {row["id"]: index for index, row in enumerate(rows)}
    for item in new:
        key = row_id(item["source"], item.get("key") or item["url"])
        if key in seen:
            rows[seen[key]] = retimed(rows[seen[key]], item.get("published_utc", ""))
            continue
        seen[key] = len(rows)
        rows.append({"id": key, "source": item["source"], "title": item["title"], "url": item["url"],
                     "published_utc": item.get("published_utc", ""), "first_seen_utc": now})
    return rows


def safe_url(url: str) -> str:
    """Sadece http(s) bağlantısı geçer: akıştan gelen `javascript:` gibi adres sayfada çalışmasın."""
    return url if str(url).lower().startswith(("http://", "https://")) else ""


def load(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def save(rows: list[dict], path: str | Path) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows({col: row.get(col, "") for col in COLUMNS} for row in rows)
    atomic_write_text(path, buffer.getvalue(), newline="")


def default_fetch(url: str) -> bytes:
    headers = HEADERS
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "sec.gov" or host.endswith(".sec.gov"):  # SEC kuralı: iletişimli ad, saniyede sınırlı istek
        from vela.data import sec_edgar

        headers = {"User-Agent": sec_edgar.user_agent(), "Accept": "application/json, */*"}
        sec_edgar.GATE.wait()
    request = urllib.request.Request(url, headers=headers)
    with tls.open_url(request, timeout=30) as response:  # sabit resmi adresler
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("akış çok büyük")
    return data


def run(path: str | Path, *, fetch: Fetch | None = None, now: str | None = None,
        sources: Iterable[str] | None = None) -> dict:
    """Kaynakları okur, arşive ekler, özet döndürür."""
    fetch = fetch or default_fetch
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    codes = list(sources) if sources is not None else default_sources()
    old = load(path)
    found, failed, counts = [], {}, {}
    for code in codes:
        try:
            items = SOURCES[code].read(fetch)
        except Exception as error:  # bir kaynak diğerlerini durdurmaz
            failed[code] = f"{type(error).__name__}: {error}"[:300]
            continue
        counts[code] = len(items)
        if not items and not SOURCES[code].allow_empty:  # akış okundu ama hiç başlık çıkmadı: biçim değişmiş olabilir, sessiz kalmasın
            failed[code] = "akışta okunabilen başlık yok"
            continue
        found.extend({"source": code, **item} for item in items)
    rows = merge(old, found, now=now)
    if rows != old or not Path(path).is_file():
        save(rows, path)
    return {"time": now, "new": len(rows) - len(old), "total": len(rows), "items": counts, "failed": failed,
            "sources": len(codes), "health": source_health(rows, now=now, sources=codes)}


def _moment(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if value else None
    except ValueError:
        return None


def source_health(rows: list[dict], *, now: str, sources: Iterable[str] | None = None) -> dict[str, dict]:
    """Kaynak başına arşiv sağlığı (G-148): satır sayısı, en yeni başlığın zamanı (yayın zamanı yoksa ilk görülme),
    kaç gündür yeni başlık yok, yayın zamanı vermeyen satırların payı ve durum (`tamam` / `sessiz` / `kayıt yok`).

    Okuma hatası tek çalışmayı gösterir; sessizlik akışın bozulduğunu ya da terk edildiğini gösterir (hata vermeden).
    """
    current = _moment(now) or datetime.now(timezone.utc)
    # Yayın zamanı olmayan satırda ilk görülme zamanı kullanılır; ama kaynağın ilk okunduğu çalışmada görülenler o an
    # yeni değildir (akışta ne kadar eski olduklarını bilmiyoruz). Onlar sayılmaz; zamanı hiç bilinmeyen kaynakta
    # sessizlik kaynağın ilk okunduğu andan ölçülür. Başlangıç kaynak başınadır: sonradan eklenen kaynak da aynı kurala uyar.
    health = {}
    for code in (list(sources) if sources is not None else default_sources()):
        limit = SOURCES[code].max_quiet_days
        own = [row for row in rows if row.get("source") == code]
        if not own:
            health[code] = {"status": "kayıt yok", "rows": 0, "newest_utc": None, "quiet_days": None,
                            "untimed_share": None, "max_quiet_days": limit}
            continue
        source_start = min((t for t in (_moment(row.get("first_seen_utc")) for row in own) if t), default=None)
        times = []
        for row in own:
            seen = _moment(row.get("first_seen_utc"))
            times.append(_moment(row.get("published_utc")) or (seen if seen and seen > source_start else None))
        newest = max((t for t in times if t), default=None)
        reference = newest or source_start
        quiet = (current - reference).days if reference else None
        health[code] = {"status": "sessiz" if quiet is None or quiet > limit else "tamam", "rows": len(own),
                        "newest_utc": newest.strftime("%Y-%m-%dT%H:%M:%SZ") if newest else None, "quiet_days": quiet,
                        "untimed_share": round(sum(not row.get("published_utc") for row in own) / len(own), 3),
                        "max_quiet_days": limit}
    return health


def exit_code(summary: dict) -> int:
    """1: kaynakların yarısından fazlası okunamadı."""
    return 1 if summary["sources"] == 0 or len(summary["failed"]) * 2 > summary["sources"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Resmi kurumların duyuru başlıklarını arşive ekler.")
    parser.add_argument("--dosya", default="haberler.csv", help="arşiv dosyası (CSV)")
    parser.add_argument("--ozet", help="çalışma özetinin yazılacağı JSON (G-148: boş geçen çalışma da iz bırakır)")
    parser.add_argument("--kaynak", action="append", help="sadece bu kaynak(lar) (ör. sec_edgar); tekrar verilebilir")
    args = parser.parse_args(argv)
    if args.kaynak and (unknown := [code for code in args.kaynak if code not in SOURCES]):
        parser.error(f"bilinmeyen kaynak: {', '.join(unknown)}")
    summary = run(args.dosya, sources=args.kaynak)
    text = json.dumps(summary, ensure_ascii=False, indent=1)
    print(text)
    if args.ozet:
        atomic_write_text(args.ozet, text + "\n", newline="")
    return exit_code(summary)


if __name__ == "__main__":
    sys.exit(main())
