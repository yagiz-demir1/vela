"""Haber kaydı modüllerinin ortak parçaları (G-1604'te eski motordan ayrıldı)."""

from pathlib import Path

import pandas as pd

from vela.causal import common


def test_model_is_called_with_a_schema_only_when_it_accepts_one():
    seen = []

    def with_schema(prompt, schema=None):
        seen.append(("şemalı", prompt, schema))
        return "a"

    def plain(prompt):
        seen.append(("düz", prompt))
        return "b"

    assert common.call(with_schema, "soru", {"type": "array"}) == "a"
    assert common.call(plain, "soru", {"type": "array"}) == "b"
    assert seen == [("şemalı", "soru", {"type": "array"}), ("düz", "soru")]
    assert common.accepts_schema(with_schema) and not common.accepts_schema(plain)
    assert not common.accepts_schema(print)  # imzası okunamayan işlev: düz çağrılır


def test_items_read_the_first_json_block_that_can_be_parsed():
    text = 'önce\n```json\n{bozuk\n```\nara\n```json\n[{"a": 1}, {"a": 2}]\n```\n```json\n{"a": 3}\n```'
    assert common.items(text) == [{"a": 1}, {"a": 2}]
    assert common.items('```json\n{"a": 3}\n```') == [{"a": 3}]  # tek nesne tek elemanlı liste
    assert common.items('cevap: [{"a": 1}] bitti') == [{"a": 1}]  # kod bloğu yoksa ilk [ … son ]
    assert common.items("JSON yok") == [] and common.items("") == [] and common.items(None) == []


def test_fold_ignores_turkish_letter_differences():
    assert common.fold("Türk Hava Yolları") == common.fold("TURK HAVA YOLLARI") == "turk hava yollari"
    assert common.fold("İSTANBUL") == common.fold("Istanbul") == "istanbul"


def test_folder_follows_the_environment_and_now_is_utc_without_zone(monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", "/baska/yer")
    assert common.folder() == Path("/baska/yer")
    monkeypatch.delenv("VELA_NEDENSELLIK_DIR")
    assert common.folder() == Path("veri") / "nedensellik"
    moment = common.now()
    assert moment.tzinfo is None and moment.microsecond == 0
    assert abs(moment - pd.Timestamp.now(tz="UTC").tz_localize(None)) < pd.Timedelta(minutes=1)
