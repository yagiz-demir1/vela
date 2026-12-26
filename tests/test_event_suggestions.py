"""Yeni olay önerisi (G-1602): Wikipedia olay kaydında birden yaygınlaşan konu öneri olur, listedeki olay olmaz."""

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from vela.causal import event_suggestions, wiki_log

START = date(2024, 1, 1)
LAST = date(2025, 6, 30)


def row(day, links, region="ortadogu", topics="", text="", important="0"):
    return {"date": day.isoformat(), "category": "Armed conflicts", "topics": topics,
            "text": text or f"{links} {day}", "links": links, "sources": "Reuters", "type": "savas", "region": region,
            "important": important, "model": "m", "prompt_version": "2"}


def burst(name, day, count=12, regions=("ortadogu", "abd"), **extra):
    return [row(day + timedelta(days=i % 4), name, regions[i % len(regions)], text=f"{name} haber {i}", **extra)
            for i in range(count)]


def table(*groups):
    quiet = [row(START + timedelta(days=i), "Quiet topic", text=f"sakin {i}") for i in range(0, 540, 45)]
    rows = sorted([one for group in (quiet, *groups) for one in group], key=lambda one: one["date"])
    return pd.DataFrame(rows, columns=list(wiki_log.COLUMNS)).astype(str)


def names(rows, first=START, last=LAST, known=None):
    return [one["name"] for one in event_suggestions.suggest(rows, first, last, known)]


def test_sudden_topic_in_two_regions_is_suggested_within_two_weeks():
    day = date(2025, 3, 5)
    [found] = event_suggestions.suggest(table(burst("Sample war", day)), START, LAST)
    assert found["name"] == "Sample war"
    assert found["count"] == 12 and found["regions"] == ["abd", "ortadogu"]
    assert found["first"] == "2025-03-05"
    assert timedelta(0) <= date.fromisoformat(found["seen"]) - day <= timedelta(days=14)


@pytest.mark.parametrize("group", [
    burst("Few reports", date(2025, 3, 5), count=9),
    burst("One region", date(2025, 3, 5), regions=("ortadogu",)),
    burst("tear gas", date(2025, 3, 5)),  # madde adı değil, sıradan sözcük
    burst("US$", date(2025, 3, 5)),
], ids=["az-haber", "tek-bolge", "siradan-sozcuk", "para-birimi"])
def test_narrow_or_generic_topics_are_not_suggested(group):
    assert names(table(group)) == []


def test_rows_without_region_do_not_count_as_a_region():
    assert names(table(burst("Sample war", date(2025, 3, 5), regions=("ortadogu", "")))) == []


def test_constantly_reported_topic_is_not_a_new_event():
    steady = [row(START + timedelta(days=i), "Long war", ("abd", "avrupa")[i % 2], text=f"uzun {i}") for i in range(545)]
    assert names(table(steady), first=date(2025, 1, 1)) == []


def test_story_heading_counts_even_without_a_link():
    heading = [dict(one, links="", topics="Sample crisis") for one in burst("x", date(2025, 3, 5))]
    assert names(table(heading)) == ["Sample crisis"]


def test_names_sharing_the_same_reports_become_one_suggestion():
    both = burst("Sample war|Sample city", date(2025, 3, 5)) + burst("Sample war", date(2025, 3, 6), count=3)
    [found] = event_suggestions.suggest(table(both), START, LAST)
    assert found["name"] == "Sample war" and found["names"] == ["Sample war", "Sample city"]


def test_event_already_on_the_list_is_not_suggested():
    rows = table(burst("Sample war|Sample city", date(2025, 3, 5)), burst("Other crisis", date(2025, 5, 7)))
    assert names(rows, known={"Sample city": "2025-03-05"}) == ["Other crisis"]


def test_part_of_a_listed_long_event_is_not_suggested():
    war = [row(START + timedelta(days=i), "Long war", ("abd", "avrupa")[i % 2], text=f"uzun {i}") for i in range(545)]
    rows = table(war, burst("Sample town|Long war", date(2025, 3, 5)))
    assert names(rows, first=date(2025, 1, 1)) == ["Sample town"]
    assert names(rows, first=date(2025, 1, 1), known={"Long war": "9999-12-31"}) == []


def test_few_links_to_a_listed_event_do_not_hide_a_new_one():
    rows = table(burst("Sample war", date(2025, 3, 5), count=20) + burst("Sample war|Long war", date(2025, 3, 5), count=10))
    assert names(rows, known={"Long war": "9999-12-31"}) == ["Sample war"]


def test_small_topic_does_not_swallow_the_bigger_event_after_it():
    day = date(2025, 3, 5)
    small = burst("Border talks", day, count=6) + burst("Border talks|Big war", day, count=4)
    rows = table(small, burst("Big war", day + timedelta(days=6), count=60))
    assert names(rows) == ["Border talks", "Big war"]


def test_first_letter_of_a_link_does_not_split_or_drop_a_name():
    rows = table(burst("al-Sample", date(2025, 3, 5), count=6) + burst("Al-Sample", date(2025, 3, 5), count=6))
    assert names(rows) == ["Al-Sample"]


def test_old_event_with_the_same_name_does_not_hide_a_new_one():
    rows = table(burst("Trade war", date(2025, 3, 5)))
    assert names(rows, known={"Trade war": "2024-01-10"}) == ["Trade war"]


def test_same_topic_returns_only_after_a_quiet_time():
    near = table(burst("Sample war", date(2024, 9, 4)), burst("Sample war", date(2024, 10, 9)))
    assert names(near) == ["Sample war"]
    far = table(burst("Sample war", date(2024, 4, 10)), burst("Sample war", date(2025, 5, 7)))
    assert names(far) == ["Sample war", "Sample war"]


def test_weekly_result_does_not_depend_on_the_asked_range():
    rows = table(burst("Sample war", date(2024, 9, 4)), burst("Sample war", date(2024, 10, 9)),
                 burst("Other crisis", date(2025, 5, 7)))
    whole = event_suggestions.suggest(rows, START, LAST)
    for first in (date(2024, 9, 20), date(2024, 10, 14), date(2025, 5, 1), date(2025, 6, 1)):
        assert event_suggestions.suggest(rows, first, LAST) == [one for one in whole
                                                                if one["seen"] >= first.isoformat()]


def test_unfinished_week_waits_for_the_next_run():
    rows = table(burst("Sample war", date(2025, 3, 5)))
    assert names(rows, last=date(2025, 3, 7)) == []


def test_known_names_cover_the_event_and_the_months_after_it():
    source = ["https://en.wikipedia.org/wiki/S%C3%BCleymani_(general)#Death", "https://www.federalreserve.gov/x"]
    ended = {"sources": source, "date": "2020-01-03", "end": "2020-01-08", "status": "ended", "kind": "event"}
    assert event_suggestions.known_names([ended]) == {"Süleymani (general)": "2020-07-06"}  # bitiş + 180 gün
    ongoing = {**ended, "end": None, "status": "ongoing"}
    assert event_suggestions.known_names([ended, ongoing]) == {"Süleymani (general)": "9999-12-31"}


def test_leader_in_office_does_not_hide_later_events():
    election = {"kind": "election", "sources": ["https://en.wikipedia.org/wiki/Sample_Leader"], "date": "2012-11-15",
                "end": None, "status": "ongoing"}
    assert event_suggestions.known_names([election]) == {"Sample Leader": "2013-05-14"}


def test_every_listed_event_has_a_known_name():
    events = [one for one in event_suggestions.listed_events() if one["kind"] == "event"]
    assert len(events) >= 48
    assert [one["id"] for one in events if not event_suggestions.known_names([one])] == []


def test_issue_shows_reports_with_their_source():
    group = burst("Sample war", date(2025, 3, 5), important="1")
    group[0]["text"] = "Talks with @someone end <b>[now](www.x.org)</b>, see #12."
    [found] = event_suggestions.suggest(table(group), START, LAST)
    issue = event_suggestions.issue(found)
    assert issue["title"] == "Olay önerisi: Sample war (2025-03-05)"
    assert "12 haber" in issue["body"] and "2 bölge" in issue["body"]
    assert "https://en.wikipedia.org/wiki/Sample_war" in issue["body"]
    assert "Portal:Current_events/2025_March_5" in issue["body"] and "CC BY-SA 4.0" in issue["body"]
    # haber cümlesi düz yazı kalır: bildirim, kayıt bağlantısı, biçim ya da dış bağlantı üretmez
    assert r"Talks with someone end \<b\>\[now\](www.x.org)\</b\>, see 12." in issue["body"]


def test_command_writes_recent_suggestions(tmp_path, capsys):
    rows = table(burst("Old crisis", date(2024, 9, 4)), burst("Sample war", date(2025, 6, 11)),
                 [row(date(2025, 6, 17) - timedelta(days=i), f"Later {i}") for i in range(60)])
    rows.to_parquet(tmp_path / "wiki-olaylar-2025.parquet")
    wiki_log.repair(tmp_path)
    out = tmp_path / "oneriler.json"
    assert event_suggestions.main(["--klasor", str(tmp_path), "--cikti", str(out)]) == 0
    assert [one["title"] for one in json.loads(out.read_text(encoding="utf-8"))] == [
        "Olay önerisi: Sample war (2025-06-11)"]
    assert "1 öneri" in capsys.readouterr().out


def test_missing_day_holds_back_the_weeks_after_it(tmp_path):
    """Model çağrısı düşen gün sonradan yazılır; önce beklenmezse öneri iki ayrı başlıkla açılırdı."""
    steady = [row(LAST - timedelta(days=i), f"Topic {i}") for i in range(200)]
    rows = table(steady, burst("Sample war", date(2025, 6, 11), count=20))
    out = tmp_path / "oneriler.json"

    def titles(record):
        record.to_parquet(tmp_path / "wiki-olaylar-2025.parquet")
        wiki_log.repair(tmp_path)
        assert event_suggestions.main(["--klasor", str(tmp_path), "--cikti", str(out)]) == 0
        return [one["title"] for one in json.loads(out.read_text(encoding="utf-8"))]

    assert titles(rows[rows["date"] != "2025-06-11"]) == []
    assert titles(rows) == ["Olay önerisi: Sample war (2025-06-11)"]


def test_empty_record_gives_no_suggestion(tmp_path):
    out = tmp_path / "oneriler.json"
    assert event_suggestions.main(["--klasor", str(tmp_path), "--cikti", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == []
