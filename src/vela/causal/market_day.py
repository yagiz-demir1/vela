"""Bir borsayı ya da sektörü o gün sarsan olay, konu listesi olmadan (G-1935).

Sıra: önce borsanın olayı, sonra sektörün, en son şirketin. Borsanın olayı şöyle bulunur:
1. Borsanın adını anan haberlerde (başlık ve kısa özet) o gün olağandan çok geçen sözler alınır.
2. Söz, borsayı anmayan genel basında da çoğalmış olmalıdır. "Devre kesici" yalnız borsa haberinde geçer, olay değildir; "gözaltı" ise
   bütün basındadır. Genel basında patlayıp borsa haberinin anmadığı söz de sayılmaz.
3. Bu sözleri taşıyan, borsa haberleriyle en az iki sözü ortak olan, en çok yazılan genel haber olayın başlığıdır.
Gün ve ay adları olay sözü değildir; bayram ve tatil adları borsanın bütününde değildir (G-2230): "yılbaşında borsa açık mı" haberi ile
yılbaşı dizilerinin takvimi yalnız takvimi paylaşır. Perakende ve turizmde tatil işin kendisidir, sektörde sayılır.
Sektör aynı yolla okunur; bütün borsanın olayı olan sözler sektörde yeniden yazılmaz (`all_stories`).

Fiyata bakılmaz ve sebep iddia edilmez: "borsa basını o gün bu olayı andı" demektir. Böyle olay yoksa liste boştur.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache

from vela.causal import headline_topics
from vela.data import market_names
from vela.data.company_names import fold
from vela.data.gdelt_titles import Headline

MIN_NAMED = 3  # olayı anan borsa haberinin sitesi
SECTOR_NAMED = 5  # sektörde
SHARE = 0.1  # borsa haberlerinin en az bu payı
SECTOR_SHARE = 0.2  # sektörde pay daha büyük olmalı: günde 5-40 sektör haberi vardır, rastgele ortak söz kolay çıkar
PRESS = 10  # genel basında en az bu kadar site
BURST = 2.0  # genel basında olağanın bu katı
BESIDE = 1.2  # başlığın ikinci sözü de genel basında çoğalmış olmalı: "bağlı" ile "sistem"in yan yana gelmesi olay değildir
FRESH = 2.5  # borsa haberlerinde olağan payının bu katı
SUPPORT = 0.2  # olayı anan borsa haberlerinin en az bu payı başlıkla, genel basında da çoğalan iki ortak söz taşır
WROTE = 5  # olayı yazan site
TITLES = 60  # olayın en çok yazılan bu kadar başlığından seçilir
TURKISH = 5  # Türkçe söz ilk harfleriyle sayılır: ekler ayrı söz sayılmasın
# İngilizce gün ve ay adları zaten sayılmaz (`headline_topics.STOP`). "pazar" yazılmadı: piyasa anlamı da vardır.
_DATES = {"tr": "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık aralığ pazartesi salı çarşamba perşembe cuma cumartesi",
          "de": "januar jänner februar märz april mai juni juli august september oktober november dezember "
                "montag dienstag mittwoch donnerstag freitag samstag sonnabend sonntag"}
_HOLIDAYS = {"tr": "yılbaşı bayram ramazan arife tatil noel",
             "de": "weihnachten weihnacht ostern karfreitag ostermontag pfingsten pfingstmontag himmelfahrt christi fronleichnam silvester neujahr feiertag feiertage feiertagen weihnachtsfeiertag weihnachtsfeiertage weihnachtsfeiertagen",
             "en": "eve holiday christmas easter thanksgiving juneteenth"}
_ENDINGS = r"(?:l[ae]r|[iu]n?|[ae]|[dt][ae]n?|y[aeiu]|n[aeiu]|nd[ae]n?|s[iu]n?|ki){0,4}"  # takvim adının çekim ekleri: "ocakta", "yılbaşında"; sınır: uydurma uzun söz sayımı durdurmasın
_TR_CALENDAR = re.compile(rf"({'|'.join(sorted(fold(_DATES['tr'] + ' ' + _HOLIDAYS['tr']).split(), key=len, reverse=True))}){_ENDINGS}")


@dataclass(frozen=True)
class Counts:
    """Bir günün sayımları: `named` alan → söz → site sayısı; `sites` alan → haber yazan site; `press` dil → söz → site (borsayı anmayan basın)."""
    named: dict[str, dict[str, int]]
    sites: dict[str, int]
    press: dict[str, dict[str, int]]

    def to_json(self) -> dict:
        return {"named": self.named, "sites": self.sites, "press": self.press}

    @classmethod
    def from_json(cls, data: dict) -> Counts:
        return cls(**data)


def words(language: str, text: str) -> list[str]:
    found = headline_topics.terms(text)
    return list(dict.fromkeys(map(_short, found))) if language == "tr" else found


def _short(word: str) -> str:
    """Türkçe sözün ilk harfleri; takvim adı ekinden ayrılıp bütün kalır: "pazartesi" "pazarlık"la, "bayram" "bayrak"la karışmasın."""
    name = _TR_CALENDAR.fullmatch(word) or _TR_CALENDAR.fullmatch(f"{word}s")  # `terms` "ağustos"un s'sini çoğul eki sanıp atar
    return name[1] if name else word[:TURKISH]


@lru_cache(maxsize=None)
def _calendar(area: str) -> frozenset[str]:
    """Alanda olay sayılmayan takvim sözleri, sayıldıkları biçimde (`words`)."""
    language = market_names.language(area)
    names = f"{_DATES.get(language, '')} {_HOLIDAYS[language] if area in market_names.MARKETS else ''}"
    return frozenset(words(language, names))


def count(headlines: Iterable[Headline]) -> Counts:
    named: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    sites: dict[str, set[str]] = defaultdict(set)
    press: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for line in headlines:
        areas = market_names.find(line.language, line.title)
        for word in words(line.language, f"{line.title} . {line.summary}") if areas else ():
            for area in areas:
                named[area][word].add(line.site)
        for area in areas:
            sites[area].add(line.site)
        if not _of_market(line):
            for word in words(line.language, line.title):
                press[line.language][word].add(line.site)
    return Counts({area: _many(found) for area, found in named.items()}, {area: len(found) for area, found in sites.items()},
                  {language: _many(found) for language, found in press.items()})


def _many(found: dict[str, set[str]]) -> dict[str, int]:
    return {word: len(names) for word, names in found.items() if len(names) > 1}


def all_stories(today: Counts, before: Sequence[Counts], headlines: Collection[Headline]) -> dict[str, list[dict]]:
    """Günün bütün alanları: önce borsalar, sonra borsa olaylarının sözleri çıkarılmış sektörler."""
    out, taken = {}, defaultdict(set)
    for area in (*market_names.MARKETS, *sorted(today.sites.keys() - market_names.MARKETS)):
        language = market_names.language(area)
        found = stories(area, today, before, headlines, leave=() if area in market_names.MARKETS else taken[language])
        if area in market_names.MARKETS:
            taken[language].update(word for story in found for word in story["terms"])
        if found:
            out[area] = found
    return out


def _fresh(area: str, today: Counts, before: Sequence[Counts]) -> dict[str, float]:
    """Alanın haberlerinde olağandan çok geçen sözler: bugünkü payı, önceki günlerdeki payının kaç katı."""
    total, usual_sites = today.sites.get(area, 0), sum(day.sites.get(area, 0) for day in before)
    out = {}
    for word, named in today.named.get(area, {}).items():
        if word in _calendar(area):
            continue
        fresh = named / total * (usual_sites + 20) / (1 + sum(day.named.get(area, {}).get(word, 0) for day in before))
        if fresh >= FRESH:
            out[word] = fresh
    return out


def _burst(language: str, word: str, today: Counts, before: Sequence[Counts]) -> float:
    """Söz genel basında olağanın kaç katı."""
    usual = sum(day.press.get(language, {}).get(word, 0) for day in before) / max(1, len(before))
    return today.press.get(language, {}).get(word, 0) / (2 + usual)


def scores(area: str, today: Counts, before: Sequence[Counts], fresh: dict[str, float] | None = None) -> dict[str, float]:
    """Alanın o günkü olay sözleri ve ağırlıkları."""
    language = market_names.language(area)
    fewest, share = (MIN_NAMED, SHARE) if area in market_names.MARKETS else (SECTOR_NAMED, SECTOR_SHARE)
    least = max(fewest, share * today.sites.get(area, 0))
    out = {}
    for word, times in (_fresh(area, today, before) if fresh is None else fresh).items():
        named, press = today.named[area][word], today.press.get(language, {}).get(word, 0)
        if named < least or press < max(PRESS, named):
            continue
        burst = _burst(language, word, today, before)
        if burst >= BURST:
            out[word] = named * math.log2(times) * math.log2(1 + burst)
    return out


def stories(area: str, today: Counts, before: Sequence[Counts], headlines: Collection[Headline], most: int = 2,
            leave: Collection[str] = ()) -> list[dict]:
    """Alanın olayları, ağır olan önce. `named`/`of`: borsa haberi yazan sitelerin kaçı olayı andı; `sites`: olayı yazan bütün siteler."""
    fresh, language = _fresh(area, today, before), market_names.language(area)
    left = {word: score for word, score in scores(area, today, before, fresh).items() if word not in leave}
    mine = [line for line in headlines if line.language == language]
    told = {word for word in fresh if _burst(language, word, today, before) >= BESIDE} if left else set()
    named = [fresh.keys() & set(words(language, f"{line.title} . {line.summary}")) for line in mine if area in market_names.find(language, line.title)] if left else []
    out: list[dict] = []
    while left and len(out) < most:
        best = max(left, key=lambda word: (left[word], word))
        beside = Counter(word for found in named if best in found for word in found & left.keys())
        name = [best, *(word for word, times in beside.most_common(4) if word != best and times >= 0.3 * beside[best])][:4]
        for word in name:
            del left[word]
        found = _headline(language, name, mine, [found for found in named if best in found], told)
        if found:
            for word in left.keys() & set(words(language, found["title"])):  # aynı olay öteki sözleriyle ikinci kez yazılmasın
                del left[word]
        if found and all(found["title"] != story["title"] for story in out):
            out.append({"terms": name, "named": today.named[area][best], "of": today.sites[area], **found})
    return out


def _of_market(line: Headline) -> bool:
    return any(area in market_names.MARKETS for area in market_names.find(line.language, line.title))


def _headline(language: str, name: list[str], lines: list[Headline], named: list[set[str]], told: set[str]) -> dict | None:
    """`named`: olayı anan borsa haberlerinin o gün çoğalan sözleri. Tek ortak söz yetmez: "commission" iki ayrı kurumdur.
    `told`: genel basında da çoğalan sözler; seçilen başlık borsa haberlerinin payıyla bunlardan da ikisini paylaşmalıdır."""
    wrote: dict[str, dict[str, Headline]] = defaultdict(dict)
    for line in lines:
        low = fold(line.title)
        if any(word.removesuffix("y") in low for word in name) and not _of_market(line) and len(set(name) & set(words(language, line.title))) >= min(2, len(name)):
            wrote[line.title].setdefault(line.site, line)
    support = {title: sum(len(found & set(words(language, title))) >= 2 for found in named)
               for title in sorted(wrote, key=lambda text: (-len(wrote[text]), text))[:TITLES]}
    title = max(support, key=lambda text: (support[text] * math.log2(1 + len(wrote[text])), text), default=None)
    sites = {site for found in wrote.values() for site in found}
    if title is None or sum(len(found & told & set(words(language, title))) >= 2 for found in named) < max(2, SUPPORT * len(named)) or len(sites) < WROTE:
        return None
    first = min(wrote[title].values())
    return {"title": title, "sites": len(sites), "url": first.url, "time": first.time}
