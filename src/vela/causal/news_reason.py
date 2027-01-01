"""Olayın sebebi, haberin kendi cümlesiyle (G-1933).

Olayın başlıklarını yazan haberlerin özetinde, varlığı ya da şirketi anan, bir sebep bağlacı taşıyan ("because", "sonrası", "wegen") ve
başlığa yeni bilgi ekleyen cümle aranır. Program cümle kurmaz, sebebin doğruluğunu iddia etmez; böyle cümle yoksa sonuç boştur.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable
from typing import NamedTuple

from vela.data.company_names import fold
from vela.data.gdelt_titles import Headline

SHORTEST, LONGEST = 50, 360
MIN_SHARED = 3  # olayın başlıklarıyla ortak söz
MIN_NEW = 2  # başlıkta olmayan söz
_STEM = 6
_LINK = re.compile(
    r"\b(?:because|due to|amid|driven by|fuell?ed by|on (?:hopes?|fears?|expectations?|signs|bets|concerns?|worries|optimism|news|reports?)|as|after|since|despite|"
    r"nedeniyle|yuzunden|sebebiyle|gerekcesiyle|dolayi|sonrasi\w*|ardindan|etkisiyle|beklentisi\w*|kapsaminda|amaciyla|ragmen|uzerine|"
    r"weil|wegen|aufgrund|nachdem|nach|trotz|angesichts|infolge)\b")
_SPLIT = re.compile(r'(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b(?:Mr|Dr|St|No|Co|Jr|vs)\.)(?<!\b(?:Mrs|Inc|Ltd|Gov|Sen|Rep|Gen)\.)(?<!\bCorp\.)\s+(?=[A-ZÇĞİÖŞÜÄ"“„])')  # "U.S." cümle sonu değildir
_END = re.compile(r'(?<!\.\.)[.!?]["”“]?$')  # "..." ile biten özet yarım kalmıştır
_WORD = re.compile(r"[^\W_]{4,}")


class Reason(NamedTuple):
    text: str
    sites: int  # cümleyi yazan site sayısı
    site: str
    url: str


def sentences(row: Headline) -> list[str]:
    """Başlık ve özetin cümleleri; özetin yarım kalan son cümlesi alınmaz."""
    parts = [part.strip() for part in _SPLIT.split(row.summary) if part.strip()]
    if parts and not _END.search(parts[-1]):
        parts.pop()
    return [row.title, *parts]


def reason(titles: Collection[str], rows: Iterable[Headline], about: Callable[[str], bool]) -> Reason | None:
    """`titles` olayın başlıkları (ilki gösterilen başlık), `rows` günün o olayla ilgili haberleri; `about` cümle varlığı anıyor mu."""
    count = Counter(stem for title in titles for stem in _stems(title))
    shown = _stems(next(iter(titles), ""))
    event = {stem for stem, times in count.items() if times > 1} if len(titles) > 1 else set()
    event = event or shown
    wrote: dict[str, dict[str, Headline]] = defaultdict(dict)
    shared: dict[str, int] = {}
    for row in rows:
        for text in sentences(row):
            if not SHORTEST <= len(text) <= LONGEST or not _LINK.search(fold(text)) or not about(text):
                continue
            stems = _stems(text)
            if len(stems & event) >= min(MIN_SHARED, len(event)) and len(stems - shown) >= MIN_NEW:
                wrote[text].setdefault(row.site, row)
                shared[text] = len(stems & event)
    if not wrote:
        return None
    best = max(wrote, key=lambda text: (math.log(1 + len(wrote[text])) + 0.6 * shared[text], text))
    first = min(wrote[best].values())
    return Reason(best, len(wrote[best]), first.site, first.url)


def _stems(text: str) -> set[str]:
    return {word[:_STEM] for word in _WORD.findall(fold(text))}
