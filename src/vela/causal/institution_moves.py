"""Kurum, emtia arzı ve savaş haberlerinden borsayı ya da sektörü oynattığını kendisi söyleyenler (G-2041).

Kurum paketinin (`institution_news`) günde binden çok başlığının çoğu fiyatla ilgisizdir; en çok yazılanı seçmek 237 sert dönemin yalnız birkaçında
doğru haberi buldu. Burada başlık, borsanın ya da sektörün fiyatının adını ve hemen ardından yönünü söylüyorsa alınır: "Oil jumps as OPEC+ mulls
cuts". `sign` o yönün borsaya ya da sektöre etkisidir: tahvil faizi düşünce gayrimenkul yükselir. Sektörün yönünü basın kendi adıyla yazmıyorsa kural yoktur.

`write`: günlük iş, okunmamış günlerin (`news_verdicts.UNTIL` sonrası) başlıklarını kurum paketinin dalında tek küçük dosyaya yazar; program yalnız
onu indirir ve ancak o günkü pay aynı yönde olağan aralığından çıktıysa gösterir (`news_effects`).
"""

from __future__ import annotations

import re
from pathlib import Path

from vela.causal import institution_news, news_verdicts
from vela.data import institution_names

FILE = "alan-hareketi"
_UP = r"(?:jump|surg|soar|ris(?:e|es|ing)\b|rose\b|rall(?:y|ies|ied)\b|gain|climb|higher\b|rebound|recover|steig|erhol|yüksel|ralli)\w*"
_DOWN = r"(?:fall|fell\b|drop|slid|slump|plung|tumbl|sink|sank\b|crash|lower\b|sell-?off|rout\b|slip|retreat|fäll|brech|rutsch|düş|geril|kayb)\w*"
# adla yön arasındaki bu sözler: henüz olmamış, olumsuz ya da fiyatın değil miktarın hareketi
_NOT = (r"(?!(?:could|may|might|would|won|if|set|head|likely|before|spill|output|production|exports?|imports?|demand|supply|supplies|drilling|inventor\w+|stock(?:pile)?s"
        r"|tankers?|companies|reserves)\b)")
_STOCKS = r"(?:stocks|shares|markets|equities)"
_YIELDS = r"(?:treasury|bond) yields|\b10-year yield|\byields"
_PLAIN = ("fed", "abd_verileri", "abd_yaptirim", "gumruk")  # ülkesini yazmayan "Stocks fall" yalnız bu konularda ABD borsasıdır
_NAMES = {  # alan → (fiyatın adı, fiyatla sektör ters mi)
    "US": (rf"wall street|\bu\.?s\.? {_STOCKS}|\bs&p 500|\bnasdaq|\bdow\b", False),
    "DE": (rf"\bdax|\beuropean? {_STOCKS}|\baktien (?:europa|frankfurt)", False),
    "UK": (rf"\bftse(?: 100)?|\b(?:uk|london|european) {_STOCKS}", False),
    "JP": (rf"\bnikkei(?: 225)?|\basian? {_STOCKS}|\b(?:tokyo|japan\w*(?:'s)?) {_STOCKS}", False),
    "TR": (r"^(?!.*(?:new york|abd|wall|avrupa|asya|londra|kripto)).*\b(?:borsa(?: istanbul)?|bist(?: 100)?)\b", False),
    "Enerji": (r"\b(?:oil|crude|brent)\b|\benergy stocks", False),
    "Madencilik": (r"\b(?:gold|silver|copper)\b", False),
    "Banka": (r"(?:^|[,;:] |\b(?:u\.?s\.?|uk|japan\w*(?:['’]s)?|european|regional|big|and|as) )bank(?:ing)? (?:stocks|shares)", False),  # "First Republic Bank shares" tek bankadır
    "Yarı iletken": (r"\bchip(?:maker)? (?:stocks|shares)", False),
    "Gayrimenkul": (_YIELDS, True),
    "Elektrik hizmetleri": (_YIELDS, True),
}


def _rules(name: str) -> tuple[re.Pattern[str], ...]:
    between = rf"(?:\W+{_NOT}[\w%.’']+){{0,3}}?\W+{_NOT}"
    return tuple(re.compile(rf"(?:{name}){between}{way}", re.I) for way in (_UP, _DOWN))


_RULES = {area: _rules(name) for area, (name, _) in _NAMES.items()}
_PLAIN_RULES = _rules(r"^stocks")


def sign(area: str, key: str, title: str) -> int:
    """Başlığın alan için söylediği yön; söylemiyorsa ya da iki yönü birden söylüyorsa 0."""
    title = title.replace("İ", "i")
    up, down = (bool(rule.search(title)) for rule in _RULES[area]) if area in _RULES else (False, False)
    if area == "US" and key in _PLAIN and not up and not down:
        up, down = (bool(rule.search(title)) for rule in _PLAIN_RULES)
    return (up - down) * (-1 if area in _NAMES and _NAMES[area][1] else 1)


def write(folder: str | Path) -> None:
    """Kurum paketinin klasörüne `FILE`: okunmamış günlerin, yönü yazan başlıkları; bir başlık bir alanda bir kez."""
    folder, found = Path(folder), {}
    for key in institution_names.INSTITUTIONS:
        for row in institution_news.read(folder, key):
            if row["day"] <= news_verdicts.UNTIL:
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
