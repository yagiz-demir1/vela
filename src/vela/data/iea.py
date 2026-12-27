"""Uluslararası Enerji Ajansı (IEA) haber başlıkları (G-1923).

IEA akış yayımlamıyor; haber listesinin ilk sayfası (`URL`, robots.txt izin veriyor) okunur: çalışma başına tek istek. Listede her
haber tek bağlantıdır ve içinde sırayla etiket, başlık, gün ("18 December 2026") ve resim yazısı durur; başlık, günden hemen önceki
metindir. Yalnız `/news/` haberleri alınır (yorum yazıları değil). Sayfa saat vermez: gün gece yarısı yazılır (`news.DAY_ONLY`).

Kullanım koşulu (iea.org/terms): metinler CC BY 4.0, kaynak gösterilir. Her satır kurumun adını ve haberin tam adresini taşır.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

URL = "https://www.iea.org/news"
ARTICLE = re.compile(r"https://www\.iea\.org/news/[a-z0-9][^/?#]*$")
DAY = re.compile(r"\d{1,2} [A-Z][a-z]+ \d{4}$")


class _Links(HTMLParser):
    """Bağlantıların adresi ve içindeki metin parçaları (sırasıyla)."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, list[str]]] = []
        self._open = False

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "a":
            self.found.append((urljoin(URL, dict(attrs).get("href") or ""), []))
            self._open = True

    def handle_endtag(self, tag) -> None:
        if tag == "a":
            self._open = False

    def handle_data(self, data) -> None:
        if self._open and (text := " ".join(data.split())):
            self.found[-1][1].append(text)


def _day(text: str) -> str:
    if DAY.match(text):
        try:
            return datetime.strptime(text, "%d %B %Y").strftime("%Y-%m-%dT00:00:00Z")
        except ValueError:
            pass
    return ""


def read(fetch: Callable[[str], bytes | str]) -> list[dict]:
    """[{"title", "url", "published_utc"}]; sayfanın biçimi değişmişse boş liste (kaynak "okunabilen başlık yok" hatası verir)."""
    page = fetch(URL)
    links = _Links()
    links.feed(page.decode("utf-8", "replace") if isinstance(page, bytes) else page)
    rows: dict[str, dict] = {}
    for url, texts in links.found:
        at = next((place for place, text in enumerate(texts) if _day(text)), 0)
        if at and ARTICLE.match(url):
            rows.setdefault(url, {"title": texts[at - 1], "url": url, "published_utc": _day(texts[at])})
    return list(rows.values())
