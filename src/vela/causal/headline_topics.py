"""Haber başlığından sebep ve konu okuma, konu listesi olmadan (G-1930).

Burada bilinen tek şey varlıkların adları ve "yükseldi / düştü" sözleridir. Ne olduğu (arz fazlası, tanker saldırısı, ileride
çıkacak başka bir olay) hiçbir listede yazmaz: o günün başlıklarında çok sitede geçen, genelde seyrek olan söz konu olur.

- `reasons`: emtia fiyatını bir sebebe bağlayan İngilizce başlık → (sembol, yön, sebep). "Oil prices fall on supply surplus" →
  ("BZ=F", -1, "supply surplus"). Sebep başlığın kendi sözüdür; program sebep uydurmaz ve doğruluğunu iddia etmez.
- `group`: başlıkları konulara ayırır. Önem, ayrı site sayısıdır; fiyata bakılmaz.
- `behind`: konunun sözleriyle, fiyatın adını anmayan asıl haberi bulur.

Ölçüm (bakılmamış 2022–2024 olayları) iş notunda: `notlar/2026-12-27-g1930-…`.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import NamedTuple

from vela.data.company_names import fold

MIN_SITES = 3
TOGETHER = 14.0  # seyreklik toplamı (ln): günün 200 bin başlığında tesadüfen beklenen ortak başlık 1'in altında
_PRICE = r"(?: prices?| futures)"
ASSETS = {  # sembol → başlıktaki adları; olay adı yazılmaz
    "BZ=F": rf"(?:crude oil|brent crude|brent oil|wti crude|oil|crude|brent|wti)(?:{_PRICE}| benchmarks?)?",
    "GC=F": rf"(?:gold|bullion){_PRICE}?",
    "SI=F": rf"silver{_PRICE}?",
    "HG=F": rf"copper{_PRICE}?",
    # yalın "gas prices" Amerika'da benzindir: doğal gaz ancak açık adıyla sayılır
    "NG=F": rf"(?:natural gas|nat ?gas|lng){_PRICE}?|(?:european|eu|europe's|dutch|uk|wholesale|ttf)(?: natural| wholesale)? gas{_PRICE}",
    "ZW=F": rf"wheat{_PRICE}?",
    "ZC=F": rf"corn{_PRICE}",
}
_UP = (r"rises?|rose|rising|jump(?:s|ed|ing)?|surg(?:e|es|ed|ing)|climb(?:s|ed|ing)?|gain(?:s|ed|ing)?|soar(?:s|ed|ing)?|rall(?:y|ies|ied|ying)|"
       r"rebound(?:s|ed)?|higher|spik(?:e|es|ed|ing)|up|advances?|leaps?|(?:sky)?rocket(?:s|ed)?|record high|extends? gains?|tops?|bounces?|recovers?|steadies")
_DOWN = (r"falls?|fell|falling|drop(?:s|ped|ping)?|slid(?:e|es|ing)?|slip(?:s|ped|ping)?|slump(?:s|ed|ing)?|tumbl(?:e|es|ed|ing)|plung(?:e|es|ed|ing)|sinks?|"
         r"sank|eas(?:e|es|ed|ing)|declin(?:e|es|ed|ing)|retreat(?:s|ed)?|lower|down|crash(?:es|ed)?|plummet(?:s|ed)?|dips?|loses?|lost|weakens?|"
         r"extends? loss(?:es)?|under pressure|collapses?|nosedives?|sheds?")
# fiyat değil, miktar ya da şirket: "crude imports soar", "oil stocks climb"
_AMOUNT = (r"production|output|imports?|exports?|reserves?|stocks?|stockpiles?|inventor(?:y|ies)|supply|supplies|demand|sales|shipments?|consumption|"
           r"compan(?:y|ies)|firms|giants?|majors?|producers?|explorers?|mines?|miners?|mining|refin\w+|loans?|investments?|rigs?|tankers?|rates? up by")
_LINK = r"as|after|on|amid|amidst|over|following|with|due to|because of|despite|in (?:the )?wake of|from|by"
_LIFTS = r"lifts?|lifted|boosts?|boosted|propels?"
_SINKS = r"sinks|weighs? on|hits?|drags?|knocks?|hammers?|pressures?"
_SENDS = r"sends?|sent|push(?:es|ed)?|drives?|drove"  # yönü arkasından gelen söz söyler: "sends oil lower"
_SIDE = re.compile(rf"^[^;|:?]{{0,25}}?\b(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\b")
_REVERSED = tuple((re.compile(rf"\b(?:par(?:es?|ed)|trim(?:s|med)?|eras(?:es?|ed)|cuts?|giv(?:es?) up|gave up|revers(?:es?|ed)) (?:\w+ )?{noun}\b"), verb)
                  for noun, verb in ((r"gains?", "falls"), (r"(?:loss(?:es)?|declines?)", "rises")))
_AFTER = {symbol: re.compile(rf"\b(?:{name})\b(?!-)(?:(?![:;|?]|\b(?:{_AMOUNT})\b).){{0,45}}?\b(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\b(?:(?![;|]).){{0,45}}?"
                             rf"\b(?:{_LINK})\b (?P<why>.+)") for symbol, name in ASSETS.items()}
_BEFORE = {symbol: re.compile(rf"^(?P<why>.{{8,90}}?) (?:(?P<up>{_LIFTS})|(?P<down>{_SINKS})|(?:{_SENDS})) (?:[\w-]+ ){{0,2}}?(?:{name})\b(?!-| (?:{_AMOUNT})\b)(?P<rest>.*)")
           for symbol, name in ASSETS.items()}
_OTHER = re.compile(  # adı benzeyen, başka şey olan başlık
    r"\b(?:olive|palm|edible|cooking|sunflower|vegetable|soybean|soy|essential|coconut|seed|hair|motor|engine) oils?\b|\bsmuggl|\boil (?:firms|paintings?)\b|"
    r"\bgold (?:medal|cup|loan|coast|card)|\bolympi|\bsilver (?:medal|lining)|\b(?:gas|petrol|diesel|gasoline) (?:station|pump)|\bgallon|\bgasoline\b|\balbum\b|\btolas?\b")
STOP = frozenset("""a an the and or of to in on at by for from with as after before amid amidst over under up down it its is are was were be been will would
could may might can has have had but not no nor than then that this these those their his her our your you we they he she who which what when where how why
new latest more most less least much many some any all other another into out about again still says say said saying sees see seen set eye eyes eyed despite
due because wake following ahead while during between against off back near below above around own ago recent recently also only just even very
market price stock share future trading trade trader traders investor oil crude brent wti gold silver copper gas natural wheat corn commodity bullion energy
barrel bbl per cent percent pct level record rise rises rising rose fall falls fell falling drop drops dropped jump surge gain climb slide slip slump tumble plunge sink soar rally
rebound spike retreat decline dip loss losses lost high higher highs low lower lows week weekly day days daily month monthly year yearly today tonight
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december weekend
first second third one two three four five six seven eight nine ten us usd dollars million billion trillion global world wall street asian european session
early late report analyst analysts news update live key concern fear worry worries hope uncertainty expectation expectations expected risk outlook weigh weighs sentiment focus
continue continues remain remains grow growing big major top next last past strong weak firm steady mixed ease eases easing boost hit keep keeps make takes take takes get gets go
goes going look help helps move moves turn turns lead leads
aktie aktien zum zur der die das den dem des und mit fur von ein eine einen auf ist im bei nach wie sich nicht wird sind auch aus uber mehr vor hat noch ab
jetzt gegen als bis unter durch neue neuer neues euro prozent milliarden millionen kurs borse heute
hisse hissesi hisseleri icin ile bir bu son dakika cok daha yeni oldu ve de da mi ne kadar nasil neden milyar milyon yuzde dolar tl lira bugun gun sonra
inc corp ltd plc co nyse nasdaq""".split())
_WORD = re.compile(r"[^\W_][\w+.]*[^\W_]\+?|[^\W_]")
_DROP = re.compile(r"(?<=\w)['’`´]\w*|\b[\w-]+\.(?:com|org|net|cn|de|tr)\b(?:\.\w+)?")  # iyelik eki ve site adı
_SHORT = frozenset(("uk", "eu", "un", "ai"))


class Row(NamedTuple):
    site: str
    title: str
    terms: list[str]


class Rarity(NamedTuple):
    """Sözün genelde ne kadar seyrek olduğu: `total` başlığın kaçında geçiyor."""
    counts: Mapping[str, int]
    total: int

    def of(self, term: str) -> float:
        return max(0.05, math.log((1 + self.total) / (1 + self.counts.get(term, 0))))


@dataclass(frozen=True)
class Topic:
    terms: tuple[str, ...]  # ilk söz konunun adı, sonrakiler onunla en çok geçenler
    sites: int
    title: str
    rows: tuple[Row, ...]


def reasons(title: str) -> list[tuple[str, int, str]]:
    """Başlığın fiyat hareketi için söylediği sebep; varlık başına (sembol, +1/-1, sebep). Söylemiyorsa boş."""
    text = fold(title).replace("u.s.", "us")
    if _OTHER.search(text):
        return []
    for phrase, verb in _REVERSED:  # "pares gains" düşüştür
        text = phrase.sub(verb, text)
    found = []
    for symbol in ASSETS:
        match = side = _AFTER[symbol].search(text) or _BEFORE[symbol].search(text)
        if match and not match["up"] and not match["down"]:
            side = _SIDE.search(match["rest"])
        if side and terms(match["why"]):
            found.append((symbol, 1 if side["up"] else -1, match["why"].strip()))
    return found


def terms(text: str, own: Collection[str] = ()) -> list[str]:
    """Metnin konu olabilecek sözleri: gündelik sözler, sayılar ve şirketin kendi adı (`own`) çıkar, çoğul eki atılır."""
    out = []
    for word in _WORD.findall(_DROP.sub("", fold(text).replace("u.s.", "us")).replace("-", " ")):
        if len(word) < 3 and word not in _SHORT or word[0].isdigit():
            continue
        single = _single(word)
        if not {word, single} & STOP and not {word, single} & set(own):
            out.append(single)
    return list(dict.fromkeys(out))


def _single(word: str) -> str:
    if len(word) < 4 or not word.endswith("s") or word.endswith(("ss", "us", "is")) or word in ("series", "species"):
        return word
    return f"{word[:-3]}y" if len(word) > 5 and word.endswith("ies") and word != "movies" else word[:-1]


def _stems(rows: Iterable[Row]) -> dict[str, str]:
    """Aynı günün başlıklarında kökü de geçen ekli söz köküne bağlanır: "libyan" → "libya", "iranian" → "iran"."""
    known = {term for row in rows for term in row.terms}
    return {term: base for term in known if (base := _base(term, known)) != term}


def _base(term: str, known: Collection[str]) -> str:
    for suffix in ("ian", "n", "i", "ed", "ing", "s", "+"):
        if term.endswith(suffix) and len(term) - len(suffix) >= 3 and term[:-len(suffix)] in known:
            return term[:-len(suffix)]
    return term


def group(rows: Collection[Row], rarity: Rarity, most: int = 4, usual: Mapping[str, float] | None = None) -> list[Topic]:
    """Başlıkları konulara ayırır, çok siteliden başlayarak. `usual`: sözün olağan günde geçtiği site sayısı; üç katına çıkmayan
    söz konu olmaz (Tesla için "musk" her gün geçer, haber değildir)."""
    stems = _stems(rows)
    normal: Counter = Counter()
    for term, count in (usual or {}).items():
        normal[stems.get(term, term)] += count
    left = [row._replace(terms=list(dict.fromkeys(stems.get(term, term) for term in row.terms))) for row in rows]
    sites = _sites(left)
    allowed = {term for term in sites if len(sites[term]) >= max(MIN_SITES, 3 * normal[term])}
    left = [row for row in left if allowed & set(row.terms)]
    out: list[Topic] = []
    while left and len(out) < most:
        sites = {term: names for term, names in _sites(left).items() if term in allowed and len(names) >= MIN_SITES}
        if not sites:
            break
        best = max(sites, key=lambda term: (len(sites[term]) * rarity.of(term) ** 2, term))
        mine = [row for row in left if best in row.terms]
        titles = {row.title: row for row in mine}
        beside = Counter(term for row in titles.values() for term in row.terms if term != best)
        name = (best, *(term for term, count in beside.most_common(3) if count >= 0.3 * len(titles)))
        left = [row for row in left if best not in row.terms]
        same = next((i for i, topic in enumerate(out) if best in topic.terms or topic.terms[0] in name), None)
        if same is None:
            out.append(_topic(name, mine))
        else:  # aynı olayın öbür sözü ("ceasefire" ve "iran")
            out[same] = _topic(out[same].terms, [*out[same].rows, *mine])
    return sorted(out, key=lambda topic: -topic.sites)


def _sites(rows: Iterable[Row]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for term in row.terms:
            out[term].add(row.site)
    return out


def _topic(name: tuple[str, ...], rows: list[Row]) -> Topic:
    """Konunun başlığı, sözlerinin en çoğunu taşıyan ve en çok yazılan başlıktır."""
    copies = Counter(row.title for row in rows)
    title = max(rows, key=lambda row: (len(set(name) & set(row.terms)), copies[row.title], row.title)).title
    return Topic(name, len({row.site for row in rows}), title, tuple(rows))


def behind(name: tuple[str, ...], rows: Iterable[Row], rarity: Rarity) -> tuple[str, int] | None:
    """Konunun en az iki sözünü taşıyan haberler: en çok yazılan başlık ve kaç sitede geçtiği. Yoksa `None`. Ortak sözler birlikte
    tesadüfen geçemeyecek kadar seyrek olmalıdır (`TOGETHER`): "trump" ile "job" yetmez."""
    rows = [row._replace(terms=[term if term in name else _base(term, name) for term in row.terms]) for row in rows]
    mine = [row for row in rows if len(both := set(name) & set(row.terms)) >= 2 and sum(map(rarity.of, both)) >= TOGETHER]
    if len({row.site for row in mine}) < MIN_SITES:
        return None
    copies = Counter(row.title for row in mine)
    title = max(mine, key=lambda row: (copies[row.title], len(set(name) & set(row.terms)), row.title)).title
    return title, len({row.site for row in mine})
