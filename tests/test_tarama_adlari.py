"""G-2010: hazır taramaların amaç grupları ve sade adları.

`fixtures/tarama_kosullari.json` değişiklikten önceki 99 koşulun formülü, sayıları ve kaynak notudur: kayıtlı taramalar ve
alarmlar bunlara bağlıdır.
"""

import json
import re
from pathlib import Path

import pytest

from vela.scan import presets
from vela.web.app import STATIC_DIR

BEFORE = json.loads((Path(__file__).parent / "fixtures" / "tarama_kosullari.json").read_text(encoding="utf-8"))
PURPOSES = ["Ucuz görünenler", "Kârlı ve büyüyenler", "Yükseliş trendinde olanlar", "Çok düşmüş olanlar",
            "Olağandışı hareket ve hacim", "Kırılım ve formasyonlar"]


def items(advanced=None):
    return [item for group in presets.catalog() if advanced in (None, group["advanced"]) for item in group["items"]]


def test_ids_formulas_numbers_and_source_notes_did_not_change():
    now = {item["id"]: {key: item[key] for key in ("formula", "params", "note")} for item in items()}
    assert now.keys() >= BEFORE.keys()
    assert {key: now[key] for key in BEFORE} == BEFORE


def test_every_condition_is_in_exactly_one_group():
    ids = [item["id"] for item in items()]
    assert len(ids) == len(set(ids)) and set(ids) >= set(BEFORE)
    assert [group["name"] for group in presets.catalog() if not group["advanced"]] == PURPOSES


def test_first_screen_has_ten_to_fifteen_scans_with_a_plain_name_and_a_one_sentence_hint():
    first = items(advanced=False)
    assert 10 <= len(first) <= 15
    technical = re.compile(r"RSI|F/K|PD/DD|ROE|SMA|EMA|MACD|eşi[kğ]|kesti|\d")
    for item in first:
        assert not technical.search(item["label"]), item["label"]
        assert item["hint"] and item["hint"] != item["label"] and ". " not in item["hint"], item["id"]


def test_all_names_differ_and_none_reads_like_advice():
    names = [item["label"] for item in items()]
    assert len(set(names)) == len(names)
    advice = re.compile(r"\b(al|sat|alım|satım|fırsat\w*|kazan\w*|kazandır\w*|öneri\w*)\b", re.IGNORECASE)
    assert [name for name in names if advice.search(name)] == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_names_hints_terms_and_groups_are_translated(language):
    exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
    texts = {group["name"] for group in presets.catalog()}
    for item in items():
        texts |= {item["label"], item["hint"], item["term"]}
    assert sorted(texts - exact.keys()) == []
