"""Haber başlığında adı geçen, sembol listesindeki şirketler (G-1611).

Ad, listedeki addan çıkar: tam ad ("Imperial Brands") ve şirket ekleri atılmış kısa ad ("Ford Otosan Sanayi" değil "Ford
Otosan"). Başlıkta büyük harfle başlamalıdır. Kısa adı gündelik söz, yer ya da kişi adı olan şirket (`COMMON`: "Target",
"Japan", "Williams") yalnız tam adıyla, adı tek sözse şirket türüyle ("Visa Inc") bulunur; yalın "Visa" bulunmaz. Ölçüm iş notunda (`notlar/2026-12-27-g1611-…`).
"""

from __future__ import annotations

import re
from functools import lru_cache

from vela.data import symbols

_FOLD = str.maketrans("çğıöşüâîûÇĞIİÖŞÜéèáóúäßñ’", "cgiosuaiucgiiosueeaouasn'")
_WORD = re.compile(r"[^\W_]+(?:[&.'’-][^\W_]+)*")
_LONGEST = 5
SUFFIXES = frozenset(
    "holding holdings group inc corp corporation company companies plc se ag nv sa co ltd the kgaa and & i bank technologies "
    "technology motor motors international industries pharmaceuticals pharma therapeutics platforms systems brands enerji "
    "elektrik sanayi ticaret gida otomotiv yatirim yatirimlar energy financial services stores airlines air lines entertainment "
    "software materials foods resources partners global communications networks laboratories sciences solutions "
    "semiconductor".split())
COMMON = frozenset(
    "1000 a.v.o.d acuity admiral akdeniz aksa aksu alaska align alliant american ana anel apa applied arm arsan ati atmos aviva "
    "ball bae baxter bera besiktas block bloom booking bossa brunswick carnival carrier charter chiba cincinnati citizens cms "
    "coherent compass constellation continental cooper corning crown dena delta deutsche deva diploma disco do dogan dogus dominion "
    "devon dover dow duke eaton edison efor everest expand fenerbahce flex fortis fossil fox franklin freenet fukuoka general global graham "
    "hartford ig ihlas imi imperial international is itt jacobs japan kervan kiler koc m3 match mosaic nasdaq net news next nh "
    "moody's nov odas olympus on orge pasifik pearson penguen penn pool principal progressive prudential quanta range rational "
    "recruit regions renk republic rocket ross s&p sabanci sage sanko screen seven sharp shift shizuoka southern southwest "
    "strategy tab tapestry target tat toto trabzonspor travelers tyler tyson united vertex visa vulcan waters wec weir "
    "williams yokohama zebra zorlu".split())
LEGAL = ("inc", "corp", "corporation", "plc", "ag", "ltd")
ALIASES = {"thy": "THYAO.IS", "sasa": "SASA.IS", "is bankasi": "ISCTR.IS", "facebook": "META", "instagram": "META",
           "google": "GOOGL", "jpmorgan": "JPM", "softbank": "9984.T", "merck": "MRK", "amd": "AMD", "disney": "DIS", "exxon": "XOM", "goldman": "GS",
           "lockheed": "LMT", "lilly": "LLY", "ups": "UPS", "citi": "C", "bofa": "BAC", "p&g": "PG", "j&j": "JNJ", "vw": "VOW3.DE",
           "mercedes": "MBG.DE", "berkshire": "BRK-B", "lloyds": "LLOY.L", "munich re": "MUV2.DE", "ge": "GE", "general electric": "GE",
           "raytheon": "RTX", "northrop": "NOC", "t-mobile": "TMUS", "cvs": "CVS", "super micro": "SMCI", "robinhood": "HOOD",
           "erdemir": "EREGL.IS", "bim": "BIMAS.IS"}  # basının kullandığı, listede olmayan adlar
OTHER = frozenset({  # şirket adıyla başlayan, başka şeyin adı olan sözler
    ("girisim", "sermayesi"), ("abbott", "elementary"), ("pat", "cummins"), *((name, "ford") for name in ("doug", "harrison", "tom", "betty", "gerald")),
    ("geforce", "rtx"), *(("msci", word) for word in ("acwi", "all", "em", "emerging", "etf", "europe", "turkey", "turkiye", "usa", "world")),
    *(("apple", word) for word in ("bowl", "butter", "cider", "cup", "festival", "juice", "orchard", "picking", "pie", "tree", "valley"))})
JOINING = frozenset(("of", "and", "the", "ve"))  # adın içinde küçük harfle yazılan sözler


def fold(text: str) -> str:
    return text.translate(_FOLD).lower()


@lru_cache(maxsize=1)
def _forms() -> dict[tuple[str, ...], list[str]]:
    table = symbols.load_symbols()
    full: dict[tuple[str, ...], list[str]] = {}
    short: dict[tuple[str, ...], dict[tuple[str, ...], list[str]]] = {}
    listed = set(table["symbol"])
    for symbol, name in zip(table["symbol"], table["name"], strict=True):
        if symbols.get_symbol(symbol)["asset_class"] != "hisse" or symbols.is_delisted(symbol):
            continue
        words = tuple(fold(word) for word in _WORD.findall(re.sub(r"\(.*?\)|,.*", "", name)))
        full.setdefault(words, []).append(symbol)
        size = len(words)
        while size > 1 and words[size - 1] in SUFFIXES:  # her adım ayrı biçimdir: "United Airlines Holdings", "United Airlines"
            size -= 1
            short.setdefault(words[:size], {}).setdefault(words, []).append(symbol)
    # iki ayrı şirketin kısa adı aynıysa ("Mitsubishi") hiçbirinin, birinin tam adıysa ("Siemens") onundur
    forms = {form: owners for form, names in short.items() for owners in names.values() if len(names) == 1} | full
    for word in COMMON:
        owners = forms.pop((word,), [])
        if (word,) in full:
            forms |= {(word, legal): owners for legal in LEGAL if (word, legal) not in forms}
    forms.update({tuple(name.split()): [symbol] for name, symbol in ALIASES.items() if symbol in listed})
    return forms


def find(title: str) -> list[str]:
    """Başlıktaki şirketlerin sembolleri, geçiş sırasıyla. Bir şirketin aynı adlı iki pay türünün ikisi de döner."""
    forms = _forms()
    words = []
    for word in _WORD.findall(title):  # "Boeing-Airbus" iki şirket, "Mercedes-Benz" tek ad
        parts = word.split("-")
        whole = fold(re.split("['’]", word)[0]) in _hyphenated() or min(map(len, parts)) < 3  # "AR-GE" General Electric değil
        words += [word] if whole else parts
    words = [word if word != "Über" else word.lower() for word in words]  # Almanca "üzerinde"; Uber değil
    plain = [fold(re.split("['’]", word)[0]) if fold(word) not in _own_apostrophe() else fold(word) for word in words]
    capital = [word[0].isupper() or word[0].isdigit() or any(letter.isupper() for letter in word) or (i > 0 and word in (*LEGAL, *JOINING))
               for i, word in enumerate(words)]
    found, i = [], 0
    while i < len(words):
        if tuple(plain[i:i + 2]) in OTHER or plain[i] == "rtx" and plain[i + 1:] and plain[i + 1].isdigit():  # "RTX 5080" ekran kartı
            i += 2
            continue
        for size in range(min(_LONGEST, len(words) - i), 0, -1):
            symbols_here = forms.get(tuple(plain[i:i + size]))
            if symbols_here and all(capital[i:i + size]):
                found += symbols_here
                i += size
                break
        else:
            i += 1
    return list(dict.fromkeys(found))


@lru_cache(maxsize=1)
def _words() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for form, owners in _forms().items():
        for symbol in owners:
            out.setdefault(symbol, set()).update(form)
    return out


def words_of(symbol: str) -> frozenset[str]:
    """Şirketin başlıkta tanındığı adların sözleri: "META" için "meta", "facebook", "instagram"…"""
    return frozenset(_words().get(symbol, ()))


@lru_cache(maxsize=1)
def _own_apostrophe() -> frozenset[str]:
    """Adının içinde kesme işareti olan sözler ("McDonald's"): iyelik eki sayılıp kesilmez."""
    return frozenset(word for form in _forms() for word in form if "'" in word)


@lru_cache(maxsize=1)
def _hyphenated() -> frozenset[str]:
    return frozenset(word for form in _forms() for word in form if "-" in word)
