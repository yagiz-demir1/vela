"""Kurum, emtia arzı ve savaş haberlerinden borsayı ya da sektörü oynattığını kendisi söyleyenler (G-2041).

Kurum paketinin (`institution_news`) günde binden çok başlığının çoğu fiyatla ilgisizdir; en çok yazılanı seçmek 237 sert dönemin yalnız birkaçında
doğru haberi buldu. Burada başlık, borsanın ya da sektörün fiyatının adını ve hemen ardından yönünü söylüyorsa alınır: "Oil jumps as OPEC+ mulls
cuts". `sign` o yönün borsaya ya da sektöre etkisidir: tahvil faizi düşünce gayrimenkul yükselir. Sektörün yönünü basın kendi adıyla yazmıyorsa kural yoktur.

`write`: günlük iş, okunmamış günlerin (`news_verdicts.UNTIL` sonrası) başlıklarını kurum paketinin dalında tek küçük dosyaya yazar; program yalnız
onu indirir ve ancak o günkü pay aynı yönde olağan aralığından çıktıysa gösterir (`news_effects`). Bazı siteler eski haberi aylarca yeniden
yayımlar: aynı başlık (sondaki site adı sayılmaz), adresi de aynıysa ya da son `REPEAT` günde görüldüyse yeni haber sayılmaz. Yıllar sonra başka
adreste yinelenen "Oil prices climb on supply concerns" yeni bir olaydır.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from vela.causal import institution_news, news_verdicts
from vela.data import institution_names

FILE = "alan-hareketi"
REPEAT = 14  # gün
_UP = r"(?:jump|surg|soar|ris(?:e|es|ing)\b|rose\b|rall(?:y|ies|ied)\b|gain|climb|higher\b|rebound|recover|steig|erhol|yüksel|ralli|(?:edg|inch|tick|creep|crept)\w* up\b)\w*"
_DOWN = r"(?:fall|fell\b|drop|slid|slump|plung|tumbl|sink|sank\b|crash|lower\b|sell-?off|rout\b|slip|retreat|fäll|brech|rutsch|düş|geril|kayb|(?:edg|inch|tick|creep|crept)\w* down\b)\w*"
_WAY = re.compile(rf"\b(?:{_UP}|{_DOWN})", re.I)
# adla yön arasındaki bu sözler: henüz olmamış, olumsuz, yönü tersine çeviren, başka bir adın yönü ya da fiyatın değil miktarın hareketi
_NOT = (r"(?!(?:could|may|might|will|would|should|won|if|to|set|seen|expected|poised|head|likely|before|steady|flat|unchanged|as|while|when|despite"
        r"|(?:pare|erase|trim|halt|snap|stem|limit)(?:s|d|ed|ing)?|end(?:s|ed)?(?! (?:\w+ )?(?:higher|lower))|paring|erasing|trimm\w+|snapp\w+"
        r"|spill|output|production|exports?|imports?|demand|supply|supplies|drilling|inventor\w+|stock(?:pile)?s|tankers?|companies|reserves)\b)")
_OVER = r"\b(?! (?:fad|fizzl|evaporat|stall|paus|halt|end|snap|hope|fear|revers|chok|falter|sputter|stutter))"  # yönden sonra: "rally fades"
_STOCKS = r"(?:stocks|shares|markets|equities)"
_YIELDS = r"(?:treasury|bond) yields|\b10-year yield|\byields"
_PLAIN = ("fed", "abd_verileri", "abd_yaptirim", "gumruk")  # ülkesini yazmayan "Stocks fall" yalnız bu konularda ABD borsasıdır
_NAMES = {  # alan → (fiyatın adı, fiyatla sektör ters mi)
    "US": (rf"wall street|\bu\.?s\.? {_STOCKS}|\bs&p 500|\bnasdaq|\bdow\b", False),
    "DE": (rf"\bdax|\beuropean? {_STOCKS}|\baktien (?:europa|frankfurt)", False),
    "UK": (rf"\bftse(?: 100)?|\b(?:uk|london|european) {_STOCKS}", False),
    "JP": (rf"\bnikkei(?: 225)?|\basian? {_STOCKS}|\b(?:tokyo|japan\w*(?:'s)?) {_STOCKS}", False),
    "TR": (r"^(?!.*(?:new york|abd|wall|avrupa|asya|londra|kripto)).*\b(?:borsa(?: istanbul)?|bist(?: 100)?)\b", False),
    "Enerji": (r"(?<!emergency )\b(?:oil|crude|brent)\b|\benergy stocks", False),
    "Madencilik": (r"\b(?:gold|silver|copper)\b", False),
    "Banka": (r"(?:^|[,;:] |\b(?:u\.?s\.?|uk|japan\w*(?:['’]s)?|european|regional|big|and|as) )bank(?:ing)? (?:stocks|shares)", False),  # "First Republic Bank shares" tek bankadır
    "Yarı iletken": (r"\bchip(?:maker)? (?:stocks|shares)", False),
    "Gayrimenkul": (_YIELDS, True),
    "Elektrik hizmetleri": (_YIELDS, True),
}


def _rules(name: str) -> tuple[re.Pattern[str], ...]:
    gap = rf"[^\w,;:]+{_NOT}"  # virgülden sonrası başka bir adın cümlesidir
    return tuple(re.compile(rf"(?:{name})(?:{gap}[\w%.’']+){{0,3}}?{gap}{way}{_OVER}", re.I) for way in (_UP, _DOWN))


_RULES = {area: _rules(name) for area, (name, _) in _NAMES.items()}
_PLAIN_RULES = _rules(r"^stocks")


def sign(area: str, key: str, title: str) -> int:
    """Başlığın alan için söylediği yön; söylemiyorsa ya da iki yönü birden söylüyorsa 0."""
    title = title.replace("İ", "i")
    up, down = (bool(rule.search(title)) for rule in _RULES[area]) if area in _RULES else (False, False)
    if area == "US" and key in _PLAIN and not up and not down:
        up, down = (bool(rule.search(title)) for rule in _PLAIN_RULES)
    return (up - down) * (-1 if area in _NAMES and _NAMES[area][1] else 1)


def _plain(title: str) -> str:
    """Başlığın sonundaki site adı olmadan yazımı; son bölüm yön söylüyorsa başlığın kendi sözüdür ("Fed keeps rates - Dow falls")."""
    ending = institution_news.ENDING.search(title)
    return (title if ending is None or _WAY.search(ending[1]) else title[:ending.start()]).casefold()


def _republished(rows: list[dict]) -> set[tuple[str, str]]:
    """Daha önce yayımlanmış haberin sonraki satırları: (gün, başlık)."""
    found: set[tuple[str, str]] = set()
    last: dict[str, str] = {}
    first: dict[tuple[str, str], str] = {}
    for day, title, url in sorted({(row["day"], row["title"], row["url"]) for row in rows}):
        name = _plain(title)
        before = last.get(name, day)
        if first.setdefault((name, url), day) < day or before < day and (date.fromisoformat(day) - date.fromisoformat(before)).days <= REPEAT:
            found.add((day, title))
        last[name] = day
    return found


def write(folder: str | Path) -> None:
    """Kurum paketinin klasörüne `FILE`: okunmamış günlerin, yönü yazan başlıkları; bir başlık bir alanda bir kez."""
    folder, found = Path(folder), {}
    archive = {key: institution_news.read(folder, key) for key in institution_names.INSTITUTIONS}
    again = _republished([row for rows in archive.values() for row in rows])
    for key, rows in archive.items():
        for row in rows:
            if row["day"] <= news_verdicts.UNTIL or (row["day"], row["title"]) in again:
                continue
            for area in _RULES:
                if (area == "TR") == (row["language"] == "tr") and (way := sign(area, key, row["title"])):
                    found[area, row["day"], row["title"]] = {"area": area, **{name: row[name] for name in ("day", "time", "title", "url", "sites")}, "sign": way}
    institution_news.save(folder, FILE, sorted(found.values(), key=lambda row: (row["day"], row["area"], -row["sites"], row["title"])))


def read(folder: str | Path) -> list[dict]:
    return institution_news.load(Path(folder), FILE)


def kept(area: str | None, rows: list[dict]) -> list[dict]:
    """Alanın satırları, `news_effects` katmanının biçiminde."""
    return [{name: value for name, value in row.items() if name != "area"} for row in rows if row["area"] == area]
