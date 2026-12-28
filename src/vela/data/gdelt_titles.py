"""Dünya basınının bir gündeki haber başlıkları: GDELT Article List (G-1931).

Kaynak: The GDELT Project (https://www.gdeltproject.org). Her dakika için bir dosya olabilir (`GAL`); çoğu dakikanın dosyası yoktur, 404
olağandır (günde ~180–330 dosya, ~136 MB). GDELT her türlü kullanıma, dağıtmaya ve yeniden yayımlamaya izin verir, kaynağın
bağlantıyla yazılmasını ister (https://www.gdeltproject.org/about.html). Haberin tamamı alınmaz: başlık, sitenin kısa özeti, site, saat (UTC), bağlantı.

İnternete çıkar; veri hazırlığında çalışır, program açıkken çağrılmaz.
"""

from __future__ import annotations

import gzip
import html
import http.client
import json
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import NamedTuple

from vela.data import download

GAL = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv3/gal/{day:%Y%m%d}{hour:02d}{minute:02d}00.gal.json.gz"
HEADERS = {"User-Agent": "vela/1.0"}
LANGUAGES = frozenset(("en", "de", "tr"))
MAX_TITLE = 260
MAX_SUMMARY = 700
WORKERS = 24
ATTEMPTS = 5  # beklemeler 5, 10, 20, 40 saniye: günün bir dakikası okunamazsa bütün gün okunmamış kalır
_LATIN5 = str.maketrans("þýðÞÝÐ", "şığŞİĞ")  # yanlış kodlamayla yayımlanan Türkçe harfler


class Headline(NamedTuple):
    time: str  # başlığın dosyada görüldüğü dakika, "2026-12-16T09:01", UTC
    language: str
    site: str
    title: str
    url: str
    summary: str = ""  # sitenin haber için yazdığı kısa özet; sebep cümlesi buradan okunur


def fetch(url: str) -> bytes | None:
    """Dakikanın dosyası; o dakikada dosya yoksa `None`. Ağ hatasında birkaç kez dener, sonra OSError."""
    last_error: Exception | None = None
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=download.TIMEOUT_SECONDS) as response:  # noqa: S310 (sabit https adresi)
                return response.read()
        except (OSError, http.client.HTTPException) as error:  # HTTPException: bağlantı dosyanın ortasında kesildi
            if isinstance(error, urllib.error.HTTPError) and error.code == 404:
                return None
            last_error = error
            if attempt + 1 < ATTEMPTS:
                time.sleep(5 * 2 ** attempt)
    raise OSError(f"okunamadı ({ATTEMPTS} deneme): {url}: {last_error}")


def day(when: date, get: Callable[[str], bytes | None] = fetch) -> list[Headline]:
    """Günün başlıkları, saat sırasıyla; aynı sitenin aynı başlığı bir kez. Hiç dosya yoksa ValueError: boş gün, habersiz gün sanılmasın."""
    def read(minute: int) -> list[Headline] | None:
        hour, minute = divmod(minute, 60)
        return _read(get(GAL.format(day=when, hour=hour, minute=minute)), f"{when:%Y-%m-%d}T{hour:02d}:{minute:02d}")

    with ThreadPoolExecutor(WORKERS) as pool:
        parts = list(pool.map(read, range(24 * 60)))
    if all(part is None for part in parts):
        raise ValueError(f"{when:%Y-%m-%d}: haber dosyası yok")
    unique = {(row.site, row.title): row for part in reversed(parts) for row in reversed(part or [])}  # ilk görüldüğü saat kalır
    return sorted(unique.values())


def _read(body: bytes | None, seen: str) -> list[Headline] | None:
    """`seen` dosyanın dakikasıdır. Satırdaki "date" okunmaz: site eski sayfasının başlığını değiştirince sayfanın ilk saatini verir (G-1948)."""
    if body is None:
        return None
    try:
        lines = gzip.decompress(body).splitlines()
    except (OSError, EOFError, zlib.error):
        return []
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        title, summary = _text(row, "title"), _text(row, "desc")
        if title and row.get("lang") in LANGUAGES:
            out.append(Headline(seen, row["lang"], row["domain"], title[:MAX_TITLE], row["url"], summary[:MAX_SUMMARY]))
    return out


def _text(row: dict, field: str) -> str:
    text = " ".join(html.unescape(row.get(field) or "").split())
    return text.translate(_LATIN5) if row.get("lang") == "tr" else text
