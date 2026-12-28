"""G-1985: belirleyici kurumları anan başlıklar (`vela.data.institution_names`, `vela.causal.institution_news`)."""

import gzip
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from vela.causal import institution_news
from vela.data import institution_names
from vela.data.gdelt_titles import Headline

DAY = date(2026, 3, 12)
WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"


@pytest.mark.parametrize(("title", "language", "expected"), [
    # fiyat hareketi anlatmayan açıklamalar: paketin kaçırdıkları
    ("IEA sees record oil surplus next year", "en", ["iea"]),
    ("Internationale Energieagentur senkt Nachfrageprognose", "de", ["iea"]),
    ("Uluslararası Enerji Ajansı petrol talebi tahminini düşürdü", "tr", ["iea"]),
    ("OPEC+ agrees to pause output hikes", "en", ["opec"]),
    ("EIA raises U.S. oil output forecast", "en", ["eia"]),
    ("Central banks bought the most gold since 1967, WGC says", "en", ["wgc"]),
    ("Soybeans slip as USDA raises acreage", "en", ["usda"]),
    ("LME suspends nickel trading", "en", ["lme"]),
    ("World food price index back at two-year low - FAO", "en", ["fao"]),
    ("Merkez Bankası faiz kararını açıkladı", "tr", ["tcmb"]),
    ("BOE cuts rates to 4%", "en", ["boe"]),
    ("SNB senkt Leitzins", "de", ["snb"]),
    ("Moody's Türkiye'nin kredi notunu açıkladı", "tr", ["kredi_notu"]),
    ("Fed holds rates as IEA warns on oil", "en", ["fed", "iea"]),
    # kurumun adı yok, işi haber
    ("US inflation hit a new 40-year high last month", "en", ["abd_verileri"]),
    ("Trump levies new sanctions on Rosneft and Lukoil", "en", ["abd_yaptirim"]),
    ("Yıllık enflasyon yüzde 32,61 oldu", "tr", ["tuik"]),
    ("EU bans imports of most Russian oil", "en", ["ab_komisyon"]),
])
def test_headline_names_the_institution(title, language, expected):
    assert sorted(institution_names.find(title, language)) == expected


@pytest.mark.parametrize(("title", "language"), [
    ("EIA report for the highway bypass submitted", "en"),
    ("EIA approval delayed for gas terminal: environmental groups", "en"),
    ("WGC 2025: new WiFi chips shown", "en"),
    ("BOE unveils foldable display", "en"),
    ("Mehlville BoE sets summer school meal prices", "en"),
    ("USDA announces recall of ground beef", "en"),
    ("SNB cuts position in $AAPL, inflation fund", "en"),
    ("PBOC sets USD/CNY reference rate at 7.1005", "en"),
    ("Residents fed up with noise", "en"),
    ("Grass-Fed beef sales rise", "en"),
    ("ECB confirms county cricket fixtures", "en"),
    ("FTC Solar reports results", "en"),
    ("PABSI to send 10 weightlifters to IWF Grand Prix", "en"),
    ("NEPRA raises power tariff", "en"),
    ("SPK Musterstadt eröffnet Filiale", "de"),
    ("Arjantin Merkez Bankası faizi artırdı", "tr"),
    ("Local bakery wins award", "en"),
])
def test_other_meanings_are_left_out(title, language):
    assert institution_names.find(title, language) == []


def test_foreign_central_bank_is_not_the_turkish_one():
    assert institution_names.find("Avrupa Merkez Bankası faizi sabit tuttu", "tr") == ["ecb"]
    assert institution_names.find("ABD Merkez Bankası faizi sabit tuttu", "tr") == ["fed"]


def headline(title, site="a.test", minute="09:00", language="en", when=DAY):
    return Headline(f"{when}T{minute}", language, site, title, f"https://{site}/{when}")


def test_same_title_is_one_row_with_first_minute_and_site_count():
    found = institution_news.rows([
        headline("IEA sees record oil surplus next year - Big News", "b.test", "10:15"),
        headline("IEA sees record oil surplus next year", "a.test", "08:30"),
        headline("IEA sees record oil surplus next year", "a.test", "11:00"),
        headline("Gold demand rises", "c.test")])
    assert found == {"iea": {"titles": 1, "rows": [
        {"time": f"{DAY}T08:30", "title": "IEA sees record oil surplus next year", "url": f"https://a.test/{DAY}", "language": "en", "sites": 2}]}}


def test_text_after_a_dash_is_kept_when_it_is_not_a_site_name():
    news = institution_news.rows([headline("EZB - Zinsen steigen", language="de"), headline("EZB - Kurs des Euro", language="de"),
                                  headline("Global oil output to rise in 2026 - IEA")])
    assert {row["title"] for row in news["ecb"]["rows"]} == {"EZB - Zinsen steigen", "EZB - Kurs des Euro"}
    assert news["iea"]["rows"][0]["title"] == "Global oil output to rise in 2026 - IEA"


def test_most_written_titles_stay_and_the_cut_is_visible():
    lines = [headline(f"OPEC statement number {number}") for number in range(institution_news.A_DAY + 5)]
    news = institution_news.rows([*lines, headline("OPEC+ cuts output", "a.test"), headline("OPEC+ cuts output", "b.test")])["opec"]
    assert news["rows"][0]["title"] == "OPEC+ cuts output"
    assert (len(news["rows"]), news["titles"]) == (institution_news.A_DAY, institution_news.A_DAY + 6)


def test_title_seen_on_one_site_only_is_kept():
    assert institution_news.rows([headline("EIA expects lower oil prices")])["eia"]["rows"][0]["sites"] == 1


def missing(when):
    raise ValueError("haber dosyası yok")


def broken(when):
    raise OSError("bağlantı yok")


def quiet(when):
    return [headline("Local bakery wins award", when=when)]


def test_day_without_a_file_is_not_a_quiet_day():
    assert institution_news.record(DAY, missing) is None
    assert institution_news.record(DAY, quiet) == {"day": f"{DAY}", "institutions": {}}
    with pytest.raises(OSError, match="bağlantı yok"):
        institution_news.record(DAY, broken)


def test_days_are_read_in_order_by_several_processes():
    assert [found["day"] for found in institution_news.build(DAY, DAY + timedelta(days=2), quiet)] == ["2026-03-12", "2026-03-13", "2026-03-14"]


def record(day, title, key="iea"):
    return {"day": day, "institutions": {key: {"titles": 40, "rows": [{"time": f"{day}T09:00", "title": title, "url": "https://a.test", "language": "en", "sites": 3}]}}}


def test_new_days_are_added_and_a_rewritten_day_replaces_the_old(tmp_path):
    institution_news.write(tmp_path, [record("2026-03-11", "one"), record("2026-03-12", "old"), {"day": "2026-03-13", "institutions": {}}])
    institution_news.write(tmp_path, [record("2026-03-12", "new", "opec")])
    assert [(row["day"], row["title"], row["titles"]) for row in institution_news.read(tmp_path, "iea")] == [("2026-03-11", "one", 40)]
    assert [row["title"] for row in institution_news.read(tmp_path, "opec")] == ["new"]
    assert institution_news.written_days(tmp_path) == ["2026-03-11", "2026-03-12", "2026-03-13"]


def test_old_years_are_not_rewritten_by_a_new_day(tmp_path):
    institution_news.write(tmp_path, [record("2025-12-31", "old year"), record("2026-01-01", "new year")])
    old = tmp_path / "iea-2025.json.gz"
    old.touch()
    before = old.stat().st_mtime_ns
    institution_news.write(tmp_path, [record("2026-01-02", "next")])
    assert old.stat().st_mtime_ns == before
    assert [row["title"] for row in institution_news.read(tmp_path, "iea")] == ["old year", "new year", "next"]


def test_same_content_gives_the_same_bytes(tmp_path):
    for folder in ("a", "b"):
        institution_news.write(tmp_path / folder, [record("2026-03-11", "one")])
    assert (tmp_path / "a" / "iea-2026.json.gz").read_bytes() == (tmp_path / "b" / "iea-2026.json.gz").read_bytes()


def test_records_travel_as_lines_and_are_joined(tmp_path, monkeypatch):
    monkeypatch.setattr(institution_news, "build", lambda first, last: iter([record(f"{first}", "one")]))
    part = tmp_path / "part.jsonl.gz"
    institution_news.main(["parca", "2026-03-11", "2026-03-11", str(part)])
    assert json.loads(gzip.decompress(part.read_bytes()))["day"] == "2026-03-11"
    institution_news.main(["birlestir", str(tmp_path / "pack"), str(part)])
    assert institution_news.read(tmp_path / "pack", "iea")[0]["title"] == "one"


def test_daily_update_starts_after_the_last_written_day(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(institution_news, "build", lambda first, last: asked.append((first, last)) or iter([]))
    institution_news.write(tmp_path, [record("2026-03-11", "one")])
    institution_news.main(["guncelle", str(tmp_path)])
    assert asked[0][0] == DAY and asked[0][1] >= DAY


def test_branch_rewritten_every_day_is_not_copied_to_the_backup():
    backup = (WORKFLOWS / "yedek.yml").read_text(encoding="utf-8")
    written = re.findall(r"HEAD:(kayit/\S+)", (WORKFLOWS / "haber-kurum.yml").read_text(encoding="utf-8"))
    assert written == ["kayit/haber-kurum"]
    assert '"!kayit/haber-kurum"' in backup and "update-ref -d refs/remotes/origin/kayit/haber-kurum" in backup
