"""Çeviri sözlüğünde kodun artık yazamayacağı anahtar birikmesin (G-1293).

Bir ekran silinince ya da metni değişince sözlükteki eski anahtar kalır: hiçbir metne uymaz, iki sözlüğü de büyütür.
Böyle anahtar iki kuralla bulunur; ikisi de liste tutmaz, kaynağın (uygulama kodu + depodaki veri) sözcüklerine bakar:

1. Anahtarın en az dört harfli her sözcüğü kaynakta bir yerde geçer.
2. Beş ve daha çok sözcüklü değişkensiz anahtarın art arda üç sözcüğü kaynakta yan yana geçer.

Kurallar bilerek gevşektir; sadece kesin ölü anahtar yakalanır. Parçalardan kurulan kısa metinler ("spot hedefi")
takılmaz. Değişkenli kalıplara ikinci kural uygulanmaz: kod onları parça parça kurar ("Vadeli alış" + ", en çok {} kat"),
üç sözcük yan yana durmayabilir. Metni depoda olmayan bir veriden (ör. veri paketi) gelen anahtar olursa
`FROM_OUTSIDE`'a yazılır.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "src" / "vela"
DICTIONARIES = APP / "web" / "static" / "i18n"
SOURCE_KINDS = {".py", ".js", ".html", ".json", ".csv", ".md", ".txt"}
LARGEST_SOURCE = 3_000_000  # bayt; büyük veri dosyalarında arayüz metni yok
WORD = re.compile(r"[^\W_]+")
LETTERS_ONLY = re.compile(r"[^\W\d_]+")
HOLE = re.compile(r"\{n?\}")
FROM_OUTSIDE: set[str] = set()  # metni depo dışı veriden gelen anahtarlar (şimdilik yok)


def lower(text: str) -> str:
    """Türkçe büyük harfler dahil küçük harfe çevirir ("İLERİ" ve "Ileri" aynı sözcük sayılır)."""
    return text.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")


def words(text: str) -> list[str]:
    return [lower(word) for word in WORD.findall(text)]


def source_files() -> list[Path]:
    files = [path for root in (APP, REPO / "veri") for path in sorted(root.rglob("*"))
             if path.suffix in SOURCE_KINDS and path.is_file() and DICTIONARIES not in path.parents
             and path.stat().st_size <= LARGEST_SOURCE]
    assert len(files) > 300, "kaynak dosyaları bulunamadı"
    return files


@lru_cache(maxsize=1)
def source_words() -> tuple[frozenset, frozenset]:
    """Kaynaktaki sözcükler ve yan yana üç sözcükler."""
    single, triple = set(), set()
    for path in source_files():
        found = words(path.read_text(encoding="utf-8", errors="ignore"))
        single.update(found)
        triple.update(zip(found, found[1:], found[2:]))
    return frozenset(single), frozenset(triple)


def unwritable(key: str, single: frozenset, triple: frozenset) -> str | None:
    """Kodun bu anahtarı neden yazamayacağı; yazabilirse None."""
    for word in WORD.findall(HOLE.sub(" ", key)):
        if len(word) >= 4 and LETTERS_ONLY.fullmatch(word) and lower(word) not in single:
            return f"\"{word}\" sözcüğü kaynakta yok"
    found = words(HOLE.sub(" ", key))
    if HOLE.search(key) or len(found) < 5:
        return None
    if not any(run in triple for run in zip(found, found[1:], found[2:])):
        return "art arda üç sözcüğü kaynakta yan yana geçmiyor"
    return None


def dead_keys(dictionary: dict) -> list[str]:
    single, triple = source_words()
    keys = [*dictionary.get("exact", {}), *dictionary.get("patterns", {}),
            *(key for entries in dictionary.get("scoped", {}).values() for key in entries)]
    return [f"{key!r}: {reason}" for key in keys if key not in FROM_OUTSIDE
            for reason in [unwritable(key, single, triple)] if reason]


def test_every_dictionary_key_can_still_be_written_by_the_code():
    dictionary = json.loads((DICTIONARIES / "en.json").read_text(encoding="utf-8"))
    assert len(dictionary["exact"]) > 3_000 and len(dictionary["patterns"]) > 700
    dead = dead_keys(dictionary)
    assert not dead, ("Bu anahtarların metni kodda kalmamış: ekran silindiyse ya da metin değiştiyse anahtarı iki "
                      f"sözlükten de (en.json, de.json) sil. {len(dead)} anahtar:\n" + "\n".join(dead))


def test_the_rules_catch_a_dead_key_and_spare_a_living_one():
    single, triple = source_words()
    assert unwritable("Parametre listesi Zzqqxx", single, triple) == "\"Zzqqxx\" sözcüğü kaynakta yok"
    shuffled = "yok veri döneminde geliştirme strateji sembolde hiçbir çalışmadı"  # sözcükleri var, cümle yok
    assert unwritable(shuffled, single, triple) == "art arda üç sözcüğü kaynakta yan yana geçmiyor"
    # parçalardan kurulan metinler ve değişkenli kalıplar: yaşıyor
    assert unwritable("{}. strateji ({}): geliştirme döneminde veri yok.", single, triple) is None
    assert unwritable("Portföy özeti nakit faizi olmadan hesaplandı: {}", single, triple) is None
    assert unwritable("Vadeli alış, en çok {} kat", single, triple) is None
    assert unwritable("Muaf pay 0 ile {} arasında olmalı.", single, triple) is None
    assert unwritable("Al / Sat", single, triple) is None
