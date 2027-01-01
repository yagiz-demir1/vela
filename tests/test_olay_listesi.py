"""Olaylar ekranının listesi (G-1599): dünya olayları ve büyük ülke seçimleri, kaynağı ve süresiyle.

Liste elle yazılır; her tarih kaynağından okunmuştur. Bu testler dosyanın biçimini, listenin kuralını (hangi seçim
girer) ve kaynaktan okunan tarihlerle sürelerin sonradan kaymamasını korur.
"""

from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

LIST = Path(__file__).resolve().parents[1] / "src" / "vela" / "web" / "static" / "olaylar.json"
LANGUAGES = {"tr", "en", "de"}
STATUSES = {"ended", "ongoing", "lasting"}
FIELDS = {"id", "kind", "type", "country", "date", "known", "start", "end", "days", "status", "title", "text", "until", "sources"}

# Kaynakta gün sayısı ya da başı ve sonu açıkça yazan olaylar: (olay günü, süre gün). Süre iki uç gün dahil sayılır.
FROM_SOURCE = {
    "israel-lebanon-2006": ("2006-07-12", 34),
    "russia-georgia-2008": ("2008-08-08", 5),
    "karabakh-2020": ("2020-09-27", 44),
    "suez-2021": ("2021-03-23", 6),
    "india-pakistan-2025": ("2025-05-07", 4),
    "israel-iran-2025": ("2025-06-13", 12),
    "assad-2024": ("2024-12-08", 12),
}


@lru_cache(maxsize=1)
def content() -> dict:
    return json.loads(LIST.read_text(encoding="utf-8"))


def records(kind: str | None = None) -> list[dict]:
    return [r for r in content()["records"] if kind in (None, r["kind"])]


def by_id(name: str) -> dict:
    return next(r for r in records() if r["id"] == name)


def duration_days(record: dict) -> int:
    start = date.fromisoformat(record.get("start", record["date"]))
    return record.get("days") or (date.fromisoformat(record["end"]) - start).days + 1


def test_list_has_48_world_events_and_23_elections():
    assert (len(records("event")), len(records("election"))) == (48, 23)
    assert len({r["id"] for r in records()}) == 71


def test_only_known_fields_and_statuses():
    for r in records():
        assert set(r) <= FIELDS, r["id"]
        assert r["status"] in STATUSES, r["id"]


def test_every_record_has_a_source_link():
    for r in records():
        assert r["sources"], r["id"]
        assert all(re.fullmatch(r"https://[^\s]+", url) for url in r["sources"]), r["id"]
        assert len(set(r["sources"])) == len(r["sources"]), r["id"]


def test_dates_are_real_and_newest_comes_first():
    days = [date.fromisoformat(r["date"]) for r in records()]
    assert days == sorted(days, reverse=True)
    assert days[-1] >= date(2000, 1, 1) and days[0] <= date.fromisoformat(content()["checked"])


def test_end_exists_only_for_ended_records():
    checked = date.fromisoformat(content()["checked"])
    for r in records():
        assert (r["end"] is not None) == (r["status"] == "ended"), r["id"]
        if r["end"]:
            start = date.fromisoformat(r.get("start", r["date"]))
            assert start <= date.fromisoformat(r["end"]) <= checked, r["id"]


def test_only_an_elected_term_may_start_later_than_its_day():
    """Göreve sonra başlanır; olay ise en geç kendi gününde başlamıştır. Başlamamış görev `ongoing` yazılır, ekran
    `start` bugünden sonraysa süre yerine o günü gösterir."""
    for r in records():
        if r.get("start", r["date"]) > r["date"]:
            assert r["kind"] == "election", r["id"]
        if r.get("start", "") > content()["checked"]:
            assert r["status"] == "ongoing", r["id"]


def test_known_moment_is_set_for_evening_results():
    """`known`: sonucun en erken duyulduğu an (UTC). O günün kapanışından sonraysa piyasa etkisi ertesi gün başlar."""
    for r in records():
        if "known" in r:
            assert re.fullmatch(re.escape(r["date"]) + r"T\d\d:\d\dZ", r["known"]), r["id"]
        if r["kind"] == "election" and r["country"] in ("US", "GB"):  # sandıklar borsa kapandıktan sonra kapanır
            assert r["known"][-6:] == ("23:00Z" if r["country"] == "US" else "21:00Z"), r["id"]


def test_duration_is_the_one_in_the_source():
    for name, (day, length) in FROM_SOURCE.items():
        assert (by_id(name)["date"], duration_days(by_id(name))) == (day, length), name


def test_days_field_only_where_the_source_counts_differently():
    """`days` hesaplanan süreyle aynıysa fazladır; farkı da yalnız uç günün sayılıp sayılmamasıdır."""
    for r in records():
        if "days" in r:
            counted = duration_days({k: v for k, v in r.items() if k != "days"})
            assert counted - r["days"] == 1, r["id"]


def test_texts_exist_in_three_languages_and_stay_short():
    for r in records():
        for field, limit in (("title", 48), ("text", 200), ("until", 60)):
            if field == "until" and field not in r:
                continue
            assert set(r[field]) == LANGUAGES, f"{r['id']}.{field}"
            for language, text in r[field].items():
                assert text == text.strip() and 0 < len(text) <= limit, f"{r['id']}.{field}.{language}: {len(text)}"


def test_english_and_german_texts_are_translated():
    for r in records():
        assert len(set(r["text"].values())) == 3, r["id"]
        for language in ("en", "de"):
            text = r["title"][language] + r["text"][language] + r.get("until", {}).get(language, "")
            assert not re.search("[ğışİĞŞ]", text), f"{r['id']}.{language}"


def test_texts_do_not_freeze_a_running_duration():
    """"4 yıldır sürüyor" gibi yazı ertesi yıl yanlış olur: süren olayın süresini ekran bugüne göre hesaplar."""
    for r in records():
        assert not re.search(r"\d+ (yıl|ay|gün)\w*d[ıiuü]r\b", r["text"]["tr"]), r["id"]


def test_every_us_presidential_election_and_only_flipped_midterms():
    years = [int(r["date"][:4]) for r in records("election") if r["country"] == "US"]
    assert sorted(y for y in years if y % 4 == 0) == list(range(2000, 2025, 4))
    assert sorted(y for y in years if y % 4) == [2006, 2026]


def test_elections_name_a_big_country_and_events_do_not():
    assert {r["country"] for r in records("election")} == {"US", "GB", "DE", "FR", "JP", "IN", "RU", "CN"}
    assert not [r["id"] for r in records("event") if "country" in r]


def test_us_terms_run_from_inauguration_to_inauguration():
    for r in records("election"):
        year = int(r["date"][:4])
        if r["country"] == "US" and year % 4 == 0:
            assert r["start"] == f"{year + 1}-01-20", r["id"]
            assert r["end"] == (f"{year + 5}-01-20" if year < 2024 else None), r["id"]
