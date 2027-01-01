"""G-1936: günlerin konularından beş yıllık haber paketi (`vela.causal.news_pack`)."""

import gzip
import json
from datetime import date, timedelta

import pytest

from vela.causal import news_pack
from vela.data import market_names, symbols
from vela.data.gdelt_titles import Headline

FIRST = date(2026, 5, 18)


def fake(when):
    """Boeing her gün anılır; 18 Mayıs'ta "zorblax" kararı çıkar."""
    if when == FIRST + timedelta(days=1):
        raise ValueError("haber dosyası yok")
    titles = ["Boeing delivers jets", "Boeing hires staff", "Boeing opens office"]
    if when == FIRST:
        titles += ["Boeing hit by zorblax ruling", "Zorblax ruling stuns Boeing", "Boeing appeals zorblax ruling"]
    return [Headline(f"{when}T09:00", "en", f"s{i}.test", title, f"https://s{i}.test/{when}") for i, title in enumerate(titles)]


def test_days_are_weighed_with_the_days_before_them():
    asked = []

    def get(when):
        asked.append(when)
        return fake(when)

    records = list(news_pack.build(FIRST, FIRST + timedelta(days=2), get, workers=0))
    assert min(asked) == FIRST - timedelta(days=news_pack.WARM_UP)
    assert [record["day"] for record in records] == ["2026-05-18", "2026-05-20"]  # dosyası olmayan gün boş gün gibi yazılmaz
    assert records[0]["companies"]["BA"][0]["terms"][0] == "zorblax"
    assert "BA" not in records[1]["companies"]


def test_gap_in_the_source_does_not_shrink_the_usual_days():
    asked = []

    def get(when):
        asked.append(when)
        if FIRST - timedelta(days=18) <= when < FIRST:
            raise ValueError("haber dosyası yok")
        return fake(when)

    list(news_pack.build(FIRST, FIRST, get, workers=0))
    read = [when for when in asked if when < FIRST - timedelta(days=18)]
    assert len(read) == len(set(asked)) - 19 == news_pack.WARM_UP


def test_network_error_stops_the_work_instead_of_losing_the_day():
    def get(when):
        if when == FIRST:
            raise OSError("bağlantı yok")
        return fake(when)

    with pytest.raises(OSError, match="bağlantı yok"):
        list(news_pack.build(FIRST, FIRST + timedelta(days=2), get, workers=0))


def topic(title, sites=5, why=None, **more):
    return {"terms": ["x"], "sites": sites, "title": title, "url": f"https://a.test/{title}", "time": "2026-05-18T09:00", "why": why, **more}


def record(day, companies, areas=None):
    return {"day": day, "areas": areas or {}, "assets": {"BZ=F": [topic(f"Oil {day}", up=4, down=1, news={"title": "Tanker", "sites": 9, "url": "https://b.test/t", "time": f"{day}T01:00"})]},
            "companies": companies}


def test_symbol_has_its_own_file_and_keeps_the_most_written_news(tmp_path):
    many = {"BA": [topic(f"Haber {n}", sites=n) for n in range(3, 3 + news_pack.A_YEAR + 5)]}
    news_pack.write(tmp_path, [record("2026-05-18", many), record("2025-02-03", {"BA": [topic("Eski", why={"text": "Çünkü", "sites": 2, "site": "c.test", "url": "https://c.test/n"})]})])
    rows = news_pack.read(tmp_path, "BA")
    assert len(rows) == news_pack.A_YEAR + 1
    assert rows[0] == {"day": "2025-02-03", "time": "2026-05-18T09:00", "title": "Eski", "url": "https://a.test/Eski", "sites": 5, "why": "Çünkü", "why_url": "https://c.test/n"}
    assert min(row["sites"] for row in rows[1:]) == 8
    assert news_pack.read(tmp_path, "YOK") == []


def test_commodity_shows_the_news_behind_and_both_directions(tmp_path):
    news_pack.write(tmp_path, [record("2026-05-18", {})])
    [row] = news_pack.read(tmp_path, "BZ=F")
    assert (row["title"], row["url"], row["sites"], row["up"], row["down"]) == ("Tanker", "https://b.test/t", 9, 4, 1)
    assert row["said"] == "Oil 2026-05-18"  # fiyatı anan başlık


def test_market_events_keep_how_many_market_sites_named_them(tmp_path):
    news_pack.write(tmp_path, [record("2026-05-18", {}, {"TR": [topic("Karar", named=6, of=9)]})])
    [row] = news_pack.read_area(tmp_path, "TR")
    assert (row["title"], row["named"], row["of"]) == ("Karar", 6, 9)


def test_new_days_are_added_and_a_day_written_twice_counts_once(tmp_path):
    news_pack.write(tmp_path, [record("2026-05-18", {"BA": [topic("Bir")]})])
    news_pack.write(tmp_path, [record("2026-05-18", {"BA": [topic("Bir, düzeltilmiş")]}), record("2026-05-19", {"BA": [topic("İki")]})])
    assert [row["title"] for row in news_pack.read(tmp_path, "BA")] == ["Bir, düzeltilmiş", "İki"]
    assert news_pack.last_day(tmp_path) == "2026-05-19"


def test_days_without_a_news_file_are_known(tmp_path):
    news_pack.write(tmp_path, [record("2026-05-18", {}), record("2026-05-21", {})])
    news_pack.write(tmp_path, [record("2026-05-20", {}), record("2026-05-23", {})])
    assert news_pack.missing(tmp_path) == ["2026-05-19", "2026-05-22"]
    assert news_pack.missing(tmp_path / "yok") == []


def test_same_content_gives_the_same_bytes(tmp_path):
    for name in ("a", "b"):
        news_pack.write(tmp_path / name, [record("2026-05-18", {"BA": [topic("Bir")]})])
    files = sorted(path.relative_to(tmp_path / "a") for path in (tmp_path / "a").rglob("*") if path.is_file())
    assert files and all((tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes() for name in files)


def test_quarters_cover_the_days_without_gaps():
    parts = news_pack.quarters(date(2021, 12, 20), date(2022, 7, 2))
    assert parts == [("2021-12-20", "2021-12-31"), ("2022-01-01", "2022-03-31"), ("2022-04-01", "2022-06-30"), ("2022-07-01", "2022-07-02")]


def test_strange_symbol_does_not_leave_the_folder(tmp_path):
    with pytest.raises(ValueError):
        news_pack.read(tmp_path, "../../etc")
    with pytest.raises(ValueError):
        news_pack.read_area(tmp_path, "../etc")


def test_records_travel_as_lines(tmp_path):
    path = tmp_path / "c.jsonl.gz"
    news_pack.save_records(path, [record("2026-05-18", {})])
    assert json.loads(gzip.decompress(path.read_bytes()))["day"] == "2026-05-18"
    assert list(news_pack.load_records([path])) == [record("2026-05-18", {})]


def test_every_symbol_and_area_has_its_own_file_name():
    areas = [*market_names.MARKETS, *market_names.SECTORS, *(f"TR/{name}" for name in market_names.SECTORS)]
    names = [*(news_pack.name(symbol).lower() for symbol in symbols.load_symbols()["symbol"]), *map(news_pack.area_name, areas)]  # Windows büyük küçük harf ayırmaz
    assert len(set(names)) == len(names)
    assert all(name.isascii() for name in names)


def test_days_written_with_an_older_rule_are_chosen_again_once(tmp_path):
    """G-2230: kural düzelince son günlerin yanlış haberi pakette kalmaz; okunmuş günlere (`news_verdicts.UNTIL`) dönülmez."""
    news_pack.write(tmp_path, [record("2026-12-20", {}), record("2026-12-31", {})])
    assert news_pack.next_day(tmp_path, date(2027, 1, 1)) == date(2027, 1, 1)
    news_pack._save(tmp_path / "durum.json.gz", [{"days": ["2026-12-20", "2026-12-31"]}])  # kuralın yazılmadığı eski paket
    assert news_pack.next_day(tmp_path, date(2027, 1, 1)) == date(2026, 12, 27)
    assert news_pack.next_day(tmp_path, date(2027, 3, 1)) == date(2027, 1, 1)  # son günden sonrası hiç atlanmaz
    news_pack.write(tmp_path, [record("2026-12-31", {})])
    assert news_pack.next_day(tmp_path, date(2027, 1, 1)) == date(2027, 1, 1)
