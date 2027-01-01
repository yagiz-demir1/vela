"""Uzun vadeli yol haritası (`docs/yol-haritasi.md`): her maddede beş alan var, koddan gösterilen dosyalar duruyor."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "docs" / "yol-haritasi.md").read_text(encoding="utf-8")
ITEMS = {1: 6, 2: 11, 3: 7}  # aşama → madde sayısı; madde eklenir ya da çıkarılırsa burası da değişir
FIELDS = ("Durum", "Öncelik", "Bağımlılık", "Gerekçe", "Tamamlanma")


def items() -> dict[str, str]:
    """Madde numarası → metni (`### 2.3 …` başlığından sonraki başlığa kadar)."""
    parts = re.split(r"(?m)^### (\d\.\d+) .+$", TEXT)
    return {number: re.split(r"(?m)^## ", body)[0] for number, body in zip(parts[1::2], parts[2::2])}


def test_every_item_has_the_five_fields_once_and_in_order():
    assert items()
    wrong = [number for number, body in items().items() if tuple(re.findall(r"(?m)^- \*\*(.+?):\*\* \S", body)) != FIELDS]
    assert wrong == []


def test_status_and_priority_use_the_fixed_words():
    for number, body in items().items():
        assert re.search(r"\*\*Durum:\*\* (Var|Kısmen|Yok)[.,]", body), number
        assert re.search(r"\*\*Öncelik:\*\* (Yüksek|Orta|Düşük)[.,]", body), number


def test_no_item_is_missing_and_numbers_follow_each_other():
    expected = [f"{phase}.{n}" for phase, count in ITEMS.items() for n in range(1, count + 1)]
    assert re.findall(r"(?m)^### (\d\.\d+) ", TEXT) == expected


def test_files_named_as_evidence_exist():
    """Dosya taşınır ya da silinirse "Durum" satırı eskimiştir: koddan yeniden okunup düzeltilir."""
    named = set(re.findall(r"`((?:src|tests|\.github)/[^`]+)`", TEXT))
    assert named and [path for path in sorted(named) if not (ROOT / path).is_file()] == []


def test_the_roadmap_can_be_found_from_the_guides():
    for name in ("YOL_HARITASI.md", "BACKLOG.md"):
        assert "docs/yol-haritasi.md" in (ROOT / name).read_text(encoding="utf-8"), name
