"""Olaylar → Detaylı (G-1960): küçük ama önemli olayların listesi.

Liste elle seçilir; olay günü ve kaynağı kayıttan okunmuştur. Bu testler dosyanın biçimini korur: başka ekranlar da
(Nedensellik) aynı `markets` ve `trade_day` alanlarını okur, kimlikler sonradan değişmez.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "vela" / "web" / "static"
RECORDS = json.loads((STATIC / "olaylar-detay.json").read_text(encoding="utf-8"))["records"]
MAJOR = json.loads((STATIC / "olaylar.json").read_text(encoding="utf-8"))["records"]
REQUIRED = {"id", "kind", "topic", "date", "title", "text", "sources"}
OPTIONAL = {"markets", "trade_day", "known", "sectors"}
TOPICS = {"market", "company", "politics", "conflict", "disaster", "headline"}


def used_markets() -> set[str]:
    return {symbol for r in RECORDS for symbol in r.get("markets", [])}


def test_every_record_has_the_agreed_fields():
    for r in RECORDS:
        assert set(r) >= REQUIRED and set(r) <= REQUIRED | OPTIONAL, r["id"]
        assert r["kind"] == "detail" and r["topic"] in TOPICS, r["id"]
        assert r.get("markets") != [] and len(set(r.get("markets", []))) == len(r.get("markets", [])), r["id"]
        assert r["sources"] and all(re.fullmatch(r"https://[^\s]+", url) for url in r["sources"]), r["id"]


def test_ids_are_unique_also_against_the_major_events():
    counts = Counter(r["id"] for r in [*RECORDS, *MAJOR])
    assert [name for name, n in counts.items() if n > 1] == []
    assert all(re.fullmatch(r"[a-z0-9-]+", r["id"]) for r in RECORDS)


def test_every_year_since_2005_is_filled_and_newest_comes_first():
    days = [date.fromisoformat(r["date"]) for r in RECORDS]
    assert days == sorted(days, reverse=True)
    years = Counter(day.year for day in days)
    assert set(years) == set(range(2005, 2027))
    assert min(years.values()) >= 30


def test_first_trading_day_is_a_weekday_shortly_after_the_event():
    for r in RECORDS:
        if "trade_day" in r:
            day = date.fromisoformat(r["trade_day"])
            assert 0 < (day - date.fromisoformat(r["date"])).days <= 11 and day.weekday() < 5, r["id"]


def test_time_of_the_news_is_on_the_same_day():
    known = [r for r in RECORDS if "known" in r]
    assert len(known) > 100
    for r in known:
        assert re.fullmatch(rf"{r['date']}T([01]\d|2[0-3]):[0-5]\dZ", r["known"]) and "trade_day" not in r, r["id"]


def test_titles_and_sentences_are_short_and_in_three_languages():
    for r in RECORDS:
        for field, longest in (("title", 48), ("text", 200)):
            assert set(r[field]) == {"tr", "en", "de"}, r["id"]
            assert all(0 < len(value) <= longest for value in r[field].values()), r["id"]
        assert all(value[-1] in ".!?" for value in r["text"].values()), r["id"]
        assert not re.search("[ğışİĞŞ]", "".join(r[field][lang] for field in ("title", "text") for lang in ("en", "de"))), r["id"]


def test_no_title_is_repeated_in_the_same_year():
    counts = Counter((r["date"][:4], r["title"]["tr"]) for r in [*RECORDS, *MAJOR])
    assert [key for key, n in counts.items() if n > 1] == []


def test_every_market_is_a_known_symbol_and_has_a_name_on_screen():
    with (ROOT / "veri" / "semboller.csv").open(encoding="utf-8") as file:
        known = {row["symbol"] for row in csv.DictReader(file)}
    names = re.search(r"const MARKETS = \{(.*?)\n\};", (STATIC / "js" / "event-parts.js").read_text(encoding="utf-8"), re.S).group(1)
    named = {quoted or bare for quoted, bare in re.findall(r"(?:'([^']+)'|\b([A-Z]+)): '", names)}
    assert sorted(used_markets() - known) == []
    assert sorted(used_markets() - named) == []
