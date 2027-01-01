"""Olay türleri (G-1605): Olaylar listesindeki her kaydın türü. Türün ölçütü listenin `types` bölümünde, üç dilde yazar.

Tür elle verilir; aynı türün örnekleri tek tabloda karşılaştırılacağı için bir kaydın tek türü vardır.
"""

from __future__ import annotations

from collections import Counter

from tests.test_olay_listesi import LANGUAGES, content, records

# Tür → kayıt sayısı. Yeni kayıt eklenince sayı bilerek değişir; var olan kaydın türü sessizce kaymasın.
COUNTS = {"war": 18, "tension": 4, "deal": 5, "trade": 3, "energy": 4, "epidemic": 5, "finance": 2, "disaster": 2,
          "politics": 5, "us_election": 9, "other_election": 14}


def types() -> list[dict]:
    return content()["types"]


def test_every_record_has_one_type_from_the_fixed_list():
    assert [t["id"] for t in types()] == list(COUNTS)
    assert Counter(r.get("type") for r in records()) == COUNTS


def test_election_types_follow_the_country_and_events_never_get_them():
    for r in records():
        expected = {"US": "us_election"}.get(r["country"], "other_election") if r["kind"] == "election" else None
        if expected:
            assert r["type"] == expected, r["id"]
        else:
            assert not r["type"].endswith("_election"), r["id"]


def test_type_names_and_rules_exist_in_three_languages_and_stay_short():
    for t in types():
        assert set(t) == {"id", "title", "text"}, t["id"]
        for field, limit in (("title", 28), ("text", 140)):
            assert set(t[field]) == LANGUAGES, f"{t['id']}.{field}"
            for language, text in t[field].items():
                assert text == text.strip() and 0 < len(text) <= limit, f"{t['id']}.{field}.{language}: {len(text)}"
    for language in LANGUAGES:
        names = [t["title"][language] for t in types()]
        assert len(set(names)) == len(names), language


def test_known_examples_have_the_expected_type():
    kinds = {r["id"]: r["type"] for r in records()}
    assert {name: kinds[name] for name in ("covid-2020", "ukraine-2022", "iran-deal-2015", "us-tariffs-2025", "suez-2021",
                                           "financial-crisis-2008", "japan-quake-2011", "brexit-2016", "taiwan-2022")} == {
        "covid-2020": "epidemic", "ukraine-2022": "war", "iran-deal-2015": "deal", "us-tariffs-2025": "trade",
        "suez-2021": "energy", "financial-crisis-2008": "finance", "japan-quake-2011": "disaster", "brexit-2016": "politics",
        "taiwan-2022": "tension"}
