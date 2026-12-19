"""Ön filtre (G-816, Yağız 18.12): açıkça ilgisiz başlıklar modele gönderilmez.

Yağız'ın kuralı: spor, magazin, hava durumu, yaşam tarzı ve kültür-sanat başlıkları Gemini'ye gitmesin (harcama
düşsün). Elenen başlık silinmez: genel kayda türsüz ve `MARK` işaretiyle girer (kaydın `model` sütunu), çünkü anahtar
kelime beklenmedik bir olayı da eleyebilir; satır dururken kural düzeltilip başlık yeniden sorulabilir.

Kurallar tek dosyadadır (`FILE`; sütunlar `konu,alan,kalip`):
- `konu`: `TOPICS`'ten biri.
- `alan` = `adres`: bağlantının yolundaki bölüm adı (iki `/` arasındaki parça, tam eşleşme: `sport`, `kultur-sanat`).
  En güvenilir işaret: başlığı yayının kendisi o bölüme koymuştur.
- `alan` = `baslik`: başlıkta geçen kelime ya da kelime öbeği. Başlık katlanır (`fold`: küçük harf, Türkçe ve aksanlı
  harfler ASCII, noktalama boşluk); kalıp bütün kelimelerle eşleşir, sondaki `*` kelimenin devamını serbest bırakır
  (`sampiyonlar ligi*`); kısa kökte kullanılmaz (`super lig*` "super light"ı da tutardı: özel adın eki kesme
  işaretiyle ayrılır, "Süper Lig'de" zaten "super lig de" diye katlanır). Kalıp dosyaya katlanmış hâliyle yazılır;
  biçime uymayan kuralı `load` reddeder (yanlış yazılan kural sessizce etkisiz kalmasın).
- `alan` = `wiki` (G-822): Wikipedia "Güncel olaylar" sayfasının konu başlığı, katlanmış hâliyle ve tam eşleşmeyle
  (`sports`, `arts and culture`; `heading`). Haber başlığına uygulanmaz. Başlığı olmayan eski Wikipedia maddesi
  `baslik` kalıplarıyla elenir (`causal.wiki_log`).

Liste bilerek dardır: şirket, ülke ya da kişi adı tek başına kural olmaz ("Ferrari", "Arsenal", "Barcelona" haber de
olur); emin olunmayan başlık modele gider. Ölçü (`measure`, `LIMIT`): filtre, modelin "önemli" dediği başlıkların en
fazla %1'ini eleyebilir. Gerçek kayıtta ölçüm: `python -m vela.causal.headline_log --klasor <kayıt> --filtre-olc`
(model yok, dosya yazılmaz). Ölçüm ancak filtreden önce sınıflanmış satırlarda anlamlıdır: elenen satırı model hiç
görmez, önemli de diyemez.
"""

from __future__ import annotations

import csv
import functools
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from vela.causal import question

FILE = Path(__file__).resolve().parents[3] / "veri" / "haber" / "on_filtre.csv"
MARK = "elendi (filtre)"  # elenen satırın `model` sütunu (Yağız'ın yazdığı işaret)
TOPICS = ("spor", "magazin", "hava", "yasam", "kultur")
FIELDS = ("adres", "baslik", "wiki")
LIMIT = 0.01  # modelin "önemli" dediği başlıklardan elenebilecek en büyük pay (Yağız 18.12)
_WORD = re.compile(r"[a-z0-9]+")
_SHAPES = {"adres": re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*"), "baslik": re.compile(r"[a-z0-9]+\*?(?: [a-z0-9]+\*?)*"),
           "wiki": re.compile(r"[a-z0-9]+(?: [a-z0-9]+)*")}

Rules = tuple[tuple[str, str, str], ...]


def fold(text: str) -> str:
    """Karşılaştırma biçimi: küçük harf, Türkçe ve aksanlı harfler ASCII, harf ve rakam dışındaki her şey tek boşluk."""
    plain = unicodedata.normalize("NFKD", question._fold(str(text)))
    return " ".join(_WORD.findall("".join(letter for letter in plain if not unicodedata.combining(letter))))


def load(path: str | os.PathLike = FILE) -> Rules:
    """Kural dosyası → `(konu, alan, kalıp)` satırları, dosyadaki sırayla. Bilinmeyen konu ya da alan, boş ya da
    katlanmamış kalıp `ValueError`."""
    rules = []
    with open(path, encoding="utf-8", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=2):
            topic, field, pattern = ((row.get(name) or "").strip() for name in ("konu", "alan", "kalip"))
            if topic not in TOPICS or field not in FIELDS or not _SHAPES[field].fullmatch(pattern):
                raise ValueError(f"{Path(path).name} satır {number}: geçersiz kural ({topic!r}, {field!r}, {pattern!r})")
            rules.append((topic, field, pattern))
    return tuple(rules)


@functools.cache
def _repo() -> Rules:
    return load()


@functools.cache
def _matchers(rules: Rules) -> tuple[dict[str, str], tuple[tuple[str, re.Pattern], ...], dict[str, str]]:
    """(bölüm adı → konu, konu başına tek başlık kalıbı, Wikipedia konu başlığı → konu); ilk yazılan kural önce gelir."""
    sections: dict[str, str] = {}
    phrases: dict[str, list[str]] = {}
    headings: dict[str, str] = {}
    for topic, field, pattern in rules:
        if field == "adres":
            sections.setdefault(pattern, topic)
        elif field == "wiki":
            headings.setdefault(pattern, topic)
        else:
            phrases.setdefault(topic, []).append(pattern.replace("*", "[a-z0-9]*"))
    return sections, tuple((topic, re.compile(rf"(?<![a-z0-9])(?:{'|'.join(found)})(?![a-z0-9])"))
                           for topic, found in phrases.items()), headings


def category(title: str, url: str = "", *, rules: Rules | None = None) -> str:
    """Elenecek başlığın konusu (`TOPICS`) ya da "" (başlık modele gider). Önce bağlantının bölümüne, sonra başlığa bakar."""
    sections, phrases, _ = _matchers(_repo() if rules is None else rules)
    for part in urlsplit(str(url or "")).path.lower().split("/"):
        if part in sections:
            return sections[part]
    folded = fold(title or "")
    return next((topic for topic, pattern in phrases if pattern.search(folded)), "")


def heading(name: str, *, rules: Rules | None = None) -> str:
    """Wikipedia sayfasındaki konu başlığının (";Sports") konusu ya da "": başlığın tamamı bir `wiki` kuralıyla eşleşmeli."""
    return _matchers(_repo() if rules is None else rules)[2].get(fold(name or ""), "")


def measure(frame: pd.DataFrame, rules: Rules | None = None) -> dict:
    """Filtrenin kayıtta eleyeceği pay. `frame`: `title`, `url`, `important` ("1" = model önemli dedi) sütunları.
    Döner: `{rows, filtered, share, important, important_filtered, important_share, topics (konu → satır), lost
    (elenecek önemli başlıklar), limit, ok (important_share ≤ LIMIT)}`."""
    topics = [category(title, url, rules=rules) for title, url in zip(frame["title"], frame["url"], strict=True)]
    important = (frame["important"] == "1").to_numpy()
    lost = [title for title, topic, chosen in zip(frame["title"], topics, important, strict=True) if topic and chosen]
    filtered = sum(1 for topic in topics if topic)
    share = round(filtered / len(frame), 4) if len(frame) else 0.0
    important_share = round(len(lost) / int(important.sum()), 4) if important.sum() else 0.0
    return {"rows": len(frame), "filtered": filtered, "share": share, "important": int(important.sum()),
            "important_filtered": len(lost), "important_share": important_share,
            "topics": dict(Counter(topic for topic in topics if topic)), "lost": lost, "limit": LIMIT,
            "ok": important_share <= LIMIT}
