"""Wikipedia "Güncel olaylar" günlük sayfalarından tarihli olay maddeleri (G-798, Yağız 13.12: geçmiş olay arşivleri).

Kaynak: İngilizce Wikipedia, `Portal:Current events/<yıl> <ay adı> <gün>` sayfaları (gönüllülerin elle derlediği günlük
önemli olay listesi; metin CC BY-SA 4.0). Sayfalar MediaWiki API'sinden toplu okunur (`action=query&prop=revisions`,
istek başına en çok 50 sayfa).

Sayfa biçimi (yıllar içinde değişti; `parse` hepsini aynı maddelere çevirir):
- Yeni sayfalar: `;Armed conflicts and attacks` gibi **başlık satırları** (10 başlık), altında `*` maddeleri. Sadece
  bağlantıdan oluşan madde süren bir hikâyenin **konu başlığıdır** (`*[[Israel–Hamas war]]`), olay cümleleri onun
  altındadır (`**…`); cümlenin sonunda kaynak bağlantısı durur (`[https://… (Reuters)]`).
- Eski sayfalar: başlık yok, düz madde listesi.

Madde: `{day, category, topics, text, links, sources}`. `topics` üstteki konu başlıklarının makale adları, `links`
cümledeki makale bağlantıları, `sources` kaynak adlarıdır; `text` biçim işaretlerinden arındırılmış cümledir.

Bu modül sadece okur ve **ölçer** (`python -m vela.data.wiki_events olc`): yıllara göre sayfa, madde, başlıklı madde
sayısı ve toplam metin uzunluğu (13.12 ölçümü: 2002'den bugüne 8.967 sayfa, 121.020 madde). Maddeleri olay türlerine
çevirip saklayan kayıt `causal.wiki_log`'dadır; bu depoya dosya yazılmaz.

Kullanım: `.github/workflows/wiki-olaylar.yml` (internete çıkar; bulut oturumu kaynağa ulaşamaz).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from urllib.parse import urlencode

from vela.data import download

API_URL = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)"}
BATCH = 50  # API: istek başına en çok 50 başlık
PAUSE_SECONDS = 0.5  # gerçek isteklerden sonra bekleme (kaynağı yormamak için)
START = date(2002, 1, 1)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
REFERENCE = re.compile(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", re.DOTALL | re.IGNORECASE)
TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
TAG = re.compile(r"</?[a-zA-Z][^>]*>")
EXTERNAL = re.compile(r"\[(?:https?:)?//[^\s\]]+([^\]]*)\]")
BARE_URL = re.compile(r"(?:https?:)?//\S+")
WIKILINK = re.compile(r"\[\[([^\[\]|]*)(?:\|([^\[\]]*))?\]\]")
MEDIA = ("file:", "image:", "category:")
BULLET = re.compile(r"^:*(\*+)\s*(.*)$")
HEADING = re.compile(r"^(?:;\s*(.+?)\s*:?|'''(.+?)'''\s*:?|=+\s*(.+?)\s*=+)$")
NOWRAP = re.compile(r"\{\{\s*nowrap\s*\|([^{}|]*)\}\}", re.IGNORECASE)
SENTENCE_END = (".", "!", "?", '"', "”", ")")
INVISIBLE = re.compile("[\u200b\u200e\u200f\u2060\ufeff]")  # sıfır genişlikli boşluk ve yön işaretleri
ONLY_LINKS = re.compile(r"^(?:\[\[[^\[\]]+\]\][\s,;:–—-]*(?:and\s+)?)+$")


def title(day: date) -> str:
    return f"Portal:Current events/{day.year} {MONTHS[day.month - 1]} {day.day}"


def fetch_text(url: str) -> str:
    text = download.fetch_text(url, HEADERS, errors="replace")
    time.sleep(PAUSE_SECONDS)
    return text


def fetch_pages(days: list[date], text: Callable[[str], str] | None = None) -> dict[date, str]:
    """Günlerin sayfa metni (wikitext). Sayfası olmayan gün sonuçta yoktur. Büyük cevap bölünürse (`continue`) kalan
    içerik aynı başlıklarla yeniden istenir; API hata döndürürse ValueError."""
    text = text or fetch_text
    found: dict[date, str] = {}
    for position in range(0, len(days), BATCH):
        by_title = {title(day): day for day in days[position:position + BATCH]}
        more: dict[str, str] = {}
        while True:
            params = {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "format": "json",
                      "formatversion": "2", "titles": "|".join(by_title), **more}
            data = json.loads(text(f"{API_URL}?{urlencode(params)}"))
            if "error" in data:
                raise ValueError(f"Wikipedia API hatası: {data['error'].get('code')}: {data['error'].get('info')}")
            for page in data.get("query", {}).get("pages", []):
                day = by_title.get(page.get("title"))
                revisions = page.get("revisions")
                if day is not None and revisions:
                    found[day] = revisions[0]["slots"]["main"]["content"]
            more = {key: str(value) for key, value in (data.get("continue") or {}).items()}
            if not more:
                break
    return found


# --- ayrıştırma -----------------------------------------------------------------------------------------------------------


def _targets(raw: str) -> list[str]:
    """Satırdaki makale bağlantılarının hedef adları (bölüm ve resim/kategori bağlantıları hariç), sırasıyla."""
    names = []
    for target, _ in WIKILINK.findall(raw):
        name = target.split("#", 1)[0].strip().lstrip(":").replace("_", " ")
        if name and not name.lower().startswith(MEDIA) and name not in names:
            names.append(name)
    return names


def _plain(raw: str) -> str:
    """Biçim işaretleri atılmış cümle: bağlantının görünen metni kalır, kaynak bağlantıları ve şablonlar çıkar."""
    text = EXTERNAL.sub(" ", raw)
    text = WIKILINK.sub(lambda match: "" if match.group(1).strip().lower().startswith(MEDIA)
                        else (match.group(2) if match.group(2) is not None else match.group(1)), text)
    text = BARE_URL.sub(" ", text).replace("'''", "").replace("''", "")
    return re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s+", " ", text)).strip()


def _sources(raw: str) -> list[str]:
    names = []
    for label in EXTERNAL.findall(raw):
        name = label.replace("'''", "").replace("''", "").strip().strip("()[] ").strip()
        if name and name not in names:
            names.append(name)
    return names


def _rows(wikitext: str) -> list[tuple[int, str]]:
    """Sayfanın anlamlı satırları, sırasıyla: (0, başlık adı) ya da (madde derinliği, ham madde metni)."""
    rows = []
    for line in COMMENT.sub("", wikitext).splitlines():
        # Şablonlar satır içinde atılır: yeni sayfaların tamamı tek bir `{{Current events|…|content=…}}` şablonudur.
        line = NOWRAP.sub(r"\1", REFERENCE.sub("", line))
        for _ in range(3):  # iç içe şablonlar: içten dışa
            line = TEMPLATE.sub("", line)
        # HTML varlıkları (`&nbsp;`, `&amp;`) etiketlerden sonra çözülür; bölünmez boşluk düz boşluk olur.
        line = INVISIBLE.sub("", html.unescape(TAG.sub("", line))).replace("\u00a0", " ").strip()
        bullet = BULLET.match(line)
        if bullet:
            rows.append((len(bullet.group(1)), bullet.group(2).strip()))
            continue
        heading = HEADING.match(line)
        name = _plain(next(part for part in heading.groups() if part is not None)) if heading else ""
        if name:
            rows.append((0, name))
    return rows


def parse(wikitext: str, day: date) -> list[dict]:
    """Sayfa metni → maddeler (modül açıklaması). Metni olmayan (sadece resim ya da kaynak bağlantısı) madde atılır.

    Konu başlığı: kaynağı olmayan ve ya sadece bağlantıdan oluşan ya da cümle gibi bitmeyip altında daha derin madde
    bulunan satır. Bir olay cümlesinin altındaki ek cümle ayrı maddedir (üstteki cümle konu başlığı sayılmaz)."""
    rows = _rows(wikitext)
    items: list[dict] = []
    category = ""
    topics: list[tuple[int, list[str]]] = []  # (derinlik, konu başlığındaki makale adları)
    for position, (depth, raw) in enumerate(rows):
        if depth == 0:
            category, topics = raw, []
            continue
        topics = [entry for entry in topics if entry[0] < depth]
        sentence = _plain(raw)
        if not re.search(r"\w", sentence):
            continue
        bare = raw.replace("'''", "").replace("''", "").strip()
        parent = position + 1 < len(rows) and rows[position + 1][0] > depth
        if not EXTERNAL.search(raw) and (ONLY_LINKS.match(bare) or (parent and not sentence.endswith(SENTENCE_END))):
            topics.append((depth, _targets(raw) or [sentence]))
            continue
        items.append({"day": day, "category": category, "topics": [name for _, names in topics for name in names],
                      "text": sentence, "links": _targets(raw), "sources": _sources(raw)})
    return items


# --- ölçüm ------------------------------------------------------------------------------------------------------------------


def measure(days: list[date], text: Callable[[str], str] | None = None) -> dict:
    """Günlerin sayfalarını okur ve sayar: `{pages, items, years: {yıl: {days, pages, items, with_category, with_topic,
    chars}}, categories: {başlık: madde}, raw: {gün: sayfa metni}}`."""
    raw = fetch_pages(days, text)
    years: dict[int, dict] = {}
    categories: Counter[str] = Counter()
    for day in days:
        row = years.setdefault(day.year, {"days": 0, "pages": 0, "items": 0, "with_category": 0, "with_topic": 0,
                                          "chars": 0})
        row["days"] += 1
        if day not in raw:
            continue
        items = parse(raw[day], day)
        row["pages"] += 1
        row["items"] += len(items)
        row["with_category"] += sum(1 for item in items if item["category"])
        row["with_topic"] += sum(1 for item in items if item["topics"])
        row["chars"] += sum(len(item["text"]) for item in items)
        categories.update(item["category"] for item in items)
    return {"pages": sum(row["pages"] for row in years.values()), "items": sum(row["items"] for row in years.values()),
            "years": years, "categories": dict(categories), "raw": raw}


def _day(value: str) -> date:
    return date.fromisoformat(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vela.data.wiki_events")
    commands = parser.add_subparsers(dest="command", required=True)
    olc = commands.add_parser("olc", help="sayfaları oku, yıllara ve başlıklara göre say (dosya yazmaz)")
    olc.add_argument("--bas", type=_day, default=START)
    olc.add_argument("--son", type=_day, default=None)
    olc.add_argument("--ornek", type=_day, action="append", default=[], help="ham metni yazdırılacak gün (tekrarlanabilir)")
    args = parser.parse_args(argv)
    end = args.son or date.today() - timedelta(days=1)
    days = [args.bas + timedelta(days=offset) for offset in range((end - args.bas).days + 1)]
    report = measure(days)
    print(f"Wikipedia güncel olaylar {args.bas} … {end}: gün {len(days)}, sayfa {report['pages']}, "
          f"madde {report['items']}")
    print("yıl   gün  sayfa  madde  madde/gün  başlıklı  konulu  harf")
    for year, row in sorted(report["years"].items()):
        per_day = row["items"] / row["pages"] if row["pages"] else 0.0
        print(f"{year}  {row['days']:>4}  {row['pages']:>5}  {row['items']:>5}  {per_day:>9.1f}  "
              f"{row['with_category']:>8}  {row['with_topic']:>6}  {row['chars']:>8}")
    print("başlıklar (madde sayısına göre):")
    for name, count in sorted(report["categories"].items(), key=lambda pair: -pair[1])[:40]:
        print(f"  {count:>6}  {name or '(başlıksız)'}")
    for day in args.ornek:
        print(f"=== HAM {day}")
        print(report["raw"].get(day, "(sayfa yok)")[:6000])
        print(f"=== SON {day}")
        for item in parse(report["raw"].get(day, ""), day)[:12]:
            print(f"  [{item['category']}] {' > '.join(item['topics'])} | {item['text'][:160]} | {', '.join(item['sources'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
