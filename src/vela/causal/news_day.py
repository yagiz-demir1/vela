"""Bir günün haberlerinden varlıkların ve şirketlerin konuları (G-1931).

`gdelt_titles.day` ile okunan başlıklar tek geçişte tartılır:
- Borsa ve sektör (`areas`): o gün borsa basınının andığı, genel basında da patlayan olay (`market_day`).
- Emtia (`assets`): fiyat hareketini bir sebebe bağlayan başlıklar konulara ayrılır (`headline_topics.reasons`, `group`); konu başına
  "yükseldi" ve "düştü" diyen site sayısı, bir de fiyatın adını anmayan asıl haber (`news`).
- Şirket (`companies`): adı geçen başlıklarda o gün birden çoğalan sözler. Şirketin her günkü sözleri `Usual` ile ayıklanır.
- Genel sözler `rarity` tablosuyla ayıklanır (`veri/haber-konu/sozler.csv.gz`: 2025'ten rastgele 14 günün başlıklarında yüz binde 10 ve üstü).

Her konunun yanında haberin kendi sebep cümlesi durur (`why`, `news_reason`); yoksa boştur.

Fiyata hiç bakılmaz: önem, haberi yazan ayrı site sayısıdır. Fiyat sonradan, ekranda ölçülür.

`python -m vela.causal.news_day 2026-12-16`: günü indirip özetini yazar (internete çıkar).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import sys
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date
from functools import lru_cache, partial
from pathlib import Path

from vela.causal import headline_topics, market_day, news_reason
from vela.causal.headline_topics import Rarity, Row, Topic
from vela.data import company_names, gdelt_titles
from vela.data.gdelt_titles import Headline

WORDS = Path("veri") / "haber-konu" / "sozler.csv.gz"
PER = 100_000  # tablodaki sayılar bu kadar başlıkta kaç kez
WINDOW = 20  # olağan gün ölçüsü: şirketin son 20 günü
ENOUGH = 5  # bu kadar gün birikmeden olağanı bilinmez
_ASSET = re.compile(r"\b(?:oil|crude|brent|wti|gold|bullion|silver|copper|natural gas|nat ?gas|gas (?:prices?|futures)|lng|wheat|corn)\b", re.I)

# otomatik portföy bildirimi: "X LLC Acquires New Stake in Y Inc. (NYSE:Y)"
_NOTICE = re.compile(r"(?=.*(?:\((?:NYSE|NASDAQ|NYSEARCA|LON|OTCMKTS|ETR|TSE|FRA)\w*: ?[\w.]+\)|\b(?:LLC|LP|Advisors|Partners)\b))"
                     r"(?=.*\b(?:stake|shares|position|holdings|price target|price objective|rating|insider|short interest)\b)", re.I)


@lru_cache(maxsize=1)
def rarity() -> Rarity:
    with gzip.open(WORDS, "rt", encoding="utf-8", newline="") as file:
        return Rarity({word: int(count) for word, count in csv.reader(file)}, PER)


class Usual:
    """Şirket sözlerinin olağan gündeki site sayısı: son `WINDOW` günün ortalaması. Günler sırayla verilir."""

    def __init__(self, days: Collection[dict[str, dict[str, int]]] = ()):
        self._days: deque[dict[str, dict[str, int]]] = deque(days, maxlen=WINDOW)

    def of(self, symbol: str) -> dict[str, float]:
        if len(self._days) < ENOUGH:
            return {}
        total = Counter()
        for day in self._days:
            total.update(day.get(symbol, {}))
        return {term: count / len(self._days) for term, count in total.items()}

    def add(self, day: dict[str, dict[str, int]]) -> None:
        self._days.append(day)

    def to_json(self) -> list[dict[str, dict[str, int]]]:
        return list(self._days)

    @classmethod
    def from_json(cls, days: list[dict[str, dict[str, int]]]) -> Usual:
        return cls(days)


def record(headlines: Collection[Headline], common: Rarity, usual: Usual, before: Sequence[market_day.Counts] = (),
           today: market_day.Counts | None = None) -> dict:
    """Günün konuları: `{"areas": …, "assets": {sembol: [konu]}, "companies": {sembol: [konu]}}`. Gün sonunda `usual`e eklenir.
    `before`: önceki günlerin sayımları, `today`: bugününki; `before` boşsa borsa olayı aranmaz (olağanı bilinmez)."""
    stated: dict[str, list[tuple[Row, int]]] = defaultdict(list)
    silent: list[Row] = []  # fiyat hareketi anlatmayan başlıklar: asıl haber bunlardadır
    first: dict[str, Headline] = {}  # başlığı ilk yazan site
    wrote: dict[str, list[Headline]] = defaultdict(list)
    for line in sorted(headlines):
        first.setdefault(line.title, line)
        wrote[line.title].append(line)
    for line in headlines:
        found = headline_topics.reasons(line.title) if line.language == "en" and _ASSET.search(line.title) else []
        for symbol, direction, why in found:
            stated[symbol].append((Row(line.site, line.title, headline_topics.terms(why)), direction))
        if line.language == "en" and not found:
            silent.append(Row(line.site, line.title, []))
    about = _about(headlines)
    assets = {symbol: _asset_topics(symbol, rows, common, silent, first, wrote) for symbol, rows in stated.items()}
    companies = {symbol: [{**_plain(topic, first), "why": _why(topic, wrote, partial(_names_company, symbol))}
                          for topic in headline_topics.group(rows, common, usual=usual.of(symbol))]
                 for symbol, rows in about.items()}
    today = today or market_day.count(headlines) if before else None
    areas = market_day.all_stories(today, before, headlines) if today else {}
    usual.add(_all_counts(about))
    return {"areas": areas,
            "assets": {symbol: topics for symbol, topics in sorted(assets.items()) if topics},
            "companies": {symbol: topics for symbol, topics in sorted(companies.items()) if topics}}


def _asset_topics(symbol: str, rows: list[tuple[Row, int]], common: Rarity, silent: list[Row], first: Mapping[str, Headline],
                  wrote: Mapping[str, list[Headline]]) -> list[dict]:
    named = re.compile(rf"\b(?:{headline_topics.ASSETS[symbol]})\b")
    side = {(row.site, row.title): direction for row, direction in rows}
    out = []
    for topic in headline_topics.group([row for row, _ in rows], common):
        sites = {want: {row.site for row in topic.rows if side[row.site, row.title] == want} for want in (1, -1)}
        found = headline_topics.behind(topic.terms, _with_any(silent, topic.terms), common)
        news = {"title": found[0], "sites": found[1], **_where(found[0], first)} if found else None
        out.append({**_plain(topic, first), "up": len(sites[1]), "down": len(sites[-1]), "news": news,
                    "why": _why(topic, wrote, lambda text: bool(named.search(company_names.fold(text))))})
    return out


def company_counts(headlines: Collection[Headline]) -> dict[str, dict[str, int]]:
    """Şirketlerin o günkü sözleri; `Usual` önceki günlerden bunlarla kurulur."""
    return _all_counts(_about(headlines))


def _about(headlines: Collection[Headline]) -> dict[str, list[Row]]:
    about: dict[str, list[Row]] = defaultdict(list)
    for line in headlines:
        symbols = company_names.find(line.title)
        for symbol in symbols if symbols and not _NOTICE.search(line.title) else ():
            about[symbol].append(Row(line.site, line.title, headline_topics.terms(line.title, _own(symbol))))
    return about


def _all_counts(about: Mapping[str, list[Row]]) -> dict[str, dict[str, int]]:
    return {symbol: counts for symbol, rows in about.items() if (counts := _counts(rows))}


def _names_company(symbol: str, text: str) -> bool:
    return symbol in company_names.find(text)


def _why(topic: Topic, wrote: Mapping[str, list[Headline]], about: Callable[[str], bool]) -> dict | None:
    titles = list(dict.fromkeys((topic.title, *(row.title for row in topic.rows))))
    found = news_reason.reason(titles, [line for title in titles for line in wrote[title]], about)
    return found and found._asdict()


def _with_any(rows: list[Row], terms: Collection[str]) -> list[Row]:
    """Sözlerden birini taşıyan başlıklar; sözleri ancak o zaman çıkarılır (günde 200 bin başlık)."""
    wanted = re.compile("|".join(re.escape(term.removesuffix("y")) for term in terms))
    return [row._replace(terms=headline_topics.terms(row.title)) for row in rows if wanted.search(row.title.lower())]


def _plain(topic: Topic, first: Mapping[str, Headline]) -> dict:
    return {"terms": list(topic.terms), "sites": topic.sites, "title": topic.title, **_where(topic.title, first)}


def _where(title: str, first: Mapping[str, Headline]) -> dict:
    return {"url": first[title].url, "time": first[title].time}


def _counts(rows: list[Row]) -> dict[str, int]:
    sites = defaultdict(set)
    for row in rows:
        for term in row.terms:
            sites[term].add(row.site)
    return {term: len(names) for term, names in sites.items() if len(names) > 1}


@lru_cache(maxsize=None)
def _own(symbol: str) -> frozenset[str]:
    """Şirketin adını yapan sözler; haberin konusu olamaz."""
    parts = {part for word in company_names.words_of(symbol) for part in re.split("[-'’]", word)}
    return frozenset(parts | {part.rstrip("s") for part in parts})


def main(argv: list[str]) -> None:
    out = io.StringIO()
    when = date.fromisoformat(argv[0])
    json.dump(record(gdelt_titles.day(when), rarity(), Usual()), out, ensure_ascii=False, indent=1)
    print(out.getvalue())


if __name__ == "__main__":
    main(sys.argv[1:])
