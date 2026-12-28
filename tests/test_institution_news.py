"""G-1986: belirleyici kurumları anan başlıklar (`vela.data.institution_names`, `vela.causal.institution_news`)."""

import gzip
import json
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from vela.causal import institution_news
from vela.data import institution_names
from vela.data.gdelt_titles import Headline

DAY = date(2026, 3, 12)
CAP = institution_names.INSTITUTIONS["opec"].a_day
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
    ("LME suspends nickel trading", "en", ["emtia_arzi", "lme"]),
    ("World food price index back at two-year low - FAO", "en", ["fao"]),
    ("Merkez Bankası faiz kararını açıkladı", "tr", ["tcmb"]),
    ("BOE cuts rates to 4%", "en", ["boe"]),
    ("SNB senkt Leitzins", "de", ["snb"]),
    ("Moody's Türkiye'nin kredi notunu açıkladı", "tr", ["kredi_notu"]),
    ("Fed holds rates as IEA warns on oil", "en", ["fed", "iea"]),
    ("ABD’de enflasyon beklentiyi aştı", "tr", ["abd_verileri"]),  # kıvrık kesme işareti
    ("BoE’s Greene: risks are finely balanced", "en", ["boe"]),
    ("Swiss National Bank posts record loss", "en", ["snb"]),
    ("Japan’s central bank holds", "en", ["boj"]),
    ("Japon Merkez Bankası faiz artırdı", "tr", ["boj"]),
    ("MERKEZ BANKASI FAİZİ İNDİRDİ", "tr", ["tcmb"]),
    ("U.S. TARIFFS ON CHINA", "en", ["gumruk"]),
    ("TÜİK açıkladı: Almanya'ya ihracat arttı", "tr", ["tuik"]),
    ("China's central bank cuts mortgage rates to fix property slump", "en", ["pboc"]),
    ("Bank of England rate cut boosts school leavers", "en", ["boe"]),
    ("Europäische Kommission genehmigt Fusion", "de", ["ab_komisyon"]),
    ("EU approves 19th sanctions package against Russia", "en", ["ab_komisyon"]),
    # kurumun adı yok, işi haber
    ("Trump imposes 10% energy tariffs on Canada", "en", ["gumruk"]),
    ("Trump droht mit Importzöllen", "de", ["gumruk"]),
    ("China tightens rare earth export controls", "en", ["emtia_arzi", "ihracat_kisiti"]),
    ("US unemployment rate rises to 4.6%", "en", ["abd_verileri"]),
    ("US adds 200,000 jobs in May", "en", ["abd_verileri"]),
    ("US-Arbeitslosenquote steigt", "de", ["abd_verileri"]),
    ("New sanctions on Russia announced by US Treasury", "en", ["abd_yaptirim"]),
    ("Neue Sanktionen der USA gegen Russland", "de", ["abd_yaptirim"]),
    ("Kasım ayı enflasyonu açıklandı", "tr", ["tuik"]),
    ("Enflasyon Kasım'da yüzde 2,2 arttı", "tr", ["tuik"]),
    ("Inflation in Turkey falls to 31%", "en", ["tuik"]),
    ("US inflation hit a new 40-year high last month", "en", ["abd_verileri"]),
    ("Trump levies new sanctions on Rosneft and Lukoil", "en", ["abd_yaptirim"]),
    ("Yıllık enflasyon yüzde 32,61 oldu", "tr", ["tuik"]),
    ("EU bans imports of most Russian oil", "en", ["ab_komisyon", "emtia_arzi"]),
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
    ("Rus Merkez Bankası faizi indirdi", "tr"),
    ("Şili Merkez Bankası faizi sabit tuttu", "tr"),
    ("Güney Afrika Merkez Bankası faizi indirdi", "tr"),
    ("Rusya'da yıllık enflasyon yüzde 8", "tr"),
    ("Swiss National Bank Has $69.23 Million Stock Position in Expand Energy $EXE", "en"),
    ("İtalya Rekabet Kurumu Apple'a soruşturma başlattı", "tr"),
    ("Findeks kredi notu nasıl yükseltilir?", "tr"),
    ("They tell us inflation is over", "en"),
    ("Local bakery wins award", "en"),
])
def test_other_meanings_are_left_out(title, language):
    assert institution_names.find(title, language) == []


@pytest.mark.parametrize(("title", "language", "expected"), [
    ("Fire at Texas LNG terminal shuts export plant", "en", "emtia_arzi"),
    ("China curbs exports of metals used in chips", "en", "emtia_arzi"),
    ("Copper mine halts work after collapse", "en", "emtia_arzi"),
    ("Dockworkers at ports from Maine to Texas go on strike", "en", "emtia_arzi"),
    ("Libya'da petrol üretimi durdu", "tr", "emtia_arzi"),
    ("Streik in norwegischer Raffinerie", "de", "emtia_arzi"),
    ("Israeli strikes kill 20 in Gaza", "en", "savas"),
    ("Russian drones hit Odesa", "en", "savas"),
    ("Iran launches attack on Israel", "en", "savas"),
    ("Iran war enters second week", "en", "savas"),
    ("Trump's trade war and Ukraine ceasefire talks weigh on stocks", "en", "savas"),
    ("Savaşta kanser hastanesi füzeyle vuruldu", "tr", "savas"),
    ("İsrail İran'a saldırdı", "tr", "savas"),
    ("Rusya Kiev'i bombaladı", "tr", "savas"),
    ("Israel bombardiert Gaza", "de", "savas"),
    ("Snow and ice halt Texas natural gas output", "en", "emtia_arzi"),
    ("Russian attack on oil depot damages apartment block", "en", "emtia_arzi"),
    ("Gazprom halts gas to Bulgaria and Poland", "en", "emtia_arzi"),
    ("Russia shuts off gas to Europe", "en", "emtia_arzi"),
    ("Norway gas output disrupted by outage", "en", "emtia_arzi"),
    ("Russland stoppt Gas für Polen", "de", "emtia_arzi"),
    ("Rusya doğal gazı kesti", "tr", "emtia_arzi"),
    ("Rusya buğday ihracatını yasakladı", "tr", "emtia_arzi"),
    ("Indonesien verbietet Export von Kupfer", "de", "emtia_arzi"),
    ("Gold mine halts output after collapse", "en", "emtia_arzi"),
    ("Kömür madeninde patlama", "tr", "emtia_arzi"),
    ("White House weighs crude export ban", "en", "emtia_arzi"),
    ("Israel strikes Iran", "en", "savas"),
    ("Russland greift Ukraine an", "de", "savas"),
    ("Savaş başladı", "tr", "savas"),
    ("Football stadium hit by missile", "en", "savas"),
    ("Troops cross the border as rebels seize airport", "en", "savas"),
    ("Israel and Hezbollah agree ceasefire", "en", "savas"),
    ("İki ülke ateşkes ilan etti", "tr", "savas"),
    ("Waffenruhe in Kraft getreten", "de", "savas"),
])
def test_supply_and_war_need_no_institution(title, language, expected):
    assert expected in institution_names.find(title, language)


@pytest.mark.parametrize(("title", "language"), [
    ("Ten die in petrol station explosion", "en"),
    ("Closing prices for crude oil, gold and other commodities", "en"),
    ("Oil prices steady", "en"),
    ("World War II film wins award", "en"),
    ("DJ sets platinum plaques on fire", "en"),
    ("Silahlı saldırıda 3 kişi öldü", "tr"),
    ("Petrol istasyonunda patlama", "tr"),
    ("Wheat futures close lower", "en"),
    ("Lithium miner closes private placement", "en"),
    ("Ölpreis knapp unter 80 Dollar", "de"),
    ("Teachers strike on Monday over pay", "en"),
    ("Commuting by train gets costlier", "en"),
    ("Hotel annex opens", "en"),
    ("Heart attack risk linked to coffee, study finds", "en"),
    ("Foods to avoid: sugar and coffee", "en"),
    ("Trump's trade war begins to bite", "en"),
    ("Ticaret savaşı büyüyor", "tr"),
    ("Kanserle savaşı kazandı", "tr"),
    ("Sokakta kadına saldırdı", "tr"),
    ("Natural gas explosion near elementary school", "en"),
    ("Diyarbakır'da silahlı saldırı", "tr"),
    ("Ekonomiye büyük darbe", "tr"),
    ("Er war seelisch völlig am Ende nach Angriff", "de"),
])
def test_everyday_accidents_are_not_supply_news(title, language):
    assert not {"emtia_arzi", "savas"} & set(institution_names.find(title, language))


def test_foreign_central_bank_is_not_the_turkish_one():
    assert institution_names.find("Avrupa Merkez Bankası faizi sabit tuttu", "tr") == ["ecb"]
    assert institution_names.find("ABD Merkez Bankası faizi sabit tuttu", "tr") == ["fed"]


def headline(title, site="a.test", minute="09:00", language="en", when=DAY):
    return Headline(f"{when}T{minute}", language, site, title, f"https://{site}/{when}")


def test_same_title_is_one_row_with_first_minute_and_site_count():
    found = institution_news.rows([
        headline("IEA sees record oil surplus next year - Big News", "bignews.test", "10:15"),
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


def test_site_name_is_known_from_the_sites_other_titles():
    lines = [headline("OPEC+ agrees to raise output - Morning Star", "ms.test"), headline("Local bakery wins award - Morning Star", "ms.test"),
             headline("OPEC+ agrees to raise output")]
    assert institution_news.rows(lines)["opec"]["rows"][0]["sites"] == 2
    different = [headline("Fed keeps interest rates unchanged - Dow falls sharply", "a.test"), headline("Fed keeps interest rates unchanged - two cuts next", "b.test")]
    assert institution_news.rows(different)["fed"]["titles"] == 2


def test_most_written_titles_stay_and_the_cut_is_visible():
    lines = [headline(f"OPEC statement number {number}") for number in range(CAP + 5)]
    news = institution_news.rows([*lines, headline("OPEC+ cuts output", "a.test"), headline("OPEC+ cuts output", "b.test")])["opec"]
    assert news["rows"][0]["title"] == "OPEC+ cuts output"
    assert (len(news["rows"]), news["titles"]) == (CAP, CAP + 6)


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
    assert [found["day"] for found in institution_news.build(institution_news.span(DAY, DAY + timedelta(days=2)), quiet)] == ["2026-03-12", "2026-03-13", "2026-03-14"]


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


def wiki_page(url):
    """Sorulan her güne tek olaylı sayfa döndüren sahte Wikipedia."""
    titles = parse_qs(urlsplit(url).query)["titles"][0].split("|")
    page = "* A dam collapses in Testland, flooding wheat fields. [https://a.test (Reuters)]"
    return json.dumps({"query": {"pages": [{"title": title, "revisions": [{"slots": {"main": {"content": page}}}]} for title in titles]}})


def test_days_missing_at_the_source_are_filled_from_wikipedia_once(tmp_path):
    known = [DAY - timedelta(days=number) for number in range(40) if number not in (3, 30)]
    institution_news.write(tmp_path, [record(f"{when}", "one") for when in known])
    assert institution_news.fill_gaps(tmp_path, wiki_page) == 1  # 3 gün önceki gün daha gelebilir, beklenir
    filled = institution_news.read(tmp_path, "bosluk")
    assert [(f"{row['day']}", row["sources"]) for row in filled] == [(f"{DAY - timedelta(days=30)}", ["Reuters"])]
    assert "dam collapses" in filled[0]["text"]
    assert institution_news.fill_gaps(tmp_path, wiki_page) == 0


def test_half_day_at_the_source_is_filled_too(tmp_path):
    first = institution_news.PARTIAL[0]
    institution_news.write(tmp_path, [record(f"{first + timedelta(days=number)}", "one") for number in range(30)])
    assert institution_news.fill_gaps(tmp_path, wiki_page) == len(institution_news.PARTIAL)


def full_day(day, hours):
    """Verilen saatlerin her birinde 10 başlığı olan gün."""
    lines = [{"time": f"{day}T{hour:02d}:{number:02d}", "title": f"{hour} {number}", "url": "https://a.test", "language": "en", "sites": 3} for hour in hours for number in range(10)]
    return {"day": f"{day}", "institutions": {"fed": {"titles": len(lines), "rows": lines}}}


@pytest.mark.parametrize(("hours", "half"), [
    ({1: [*range(5), *range(17, 24)]}, {1}),
    ({1: [*range(13), *range(18, 24)]}, {1}),
    ({1: range(4)}, {1}),  # en çok kesilen günde en az başlık kalır
    ({1: range(19), 2: range(5, 24)}, {1, 2}),  # gece yarısını aşan kesinti
    ({1: range(22), 2: range(18, 24)}, {1, 2}),
    ({1: [*range(5), *range(7, 24)]}, set()),  # iki saatlik sessizlik kesinti sayılmaz
])
def test_day_with_silent_hours_is_found_and_filled(tmp_path, hours, half):
    days = [DAY + timedelta(days=number) for number in range(30)]
    institution_news.write(tmp_path, [full_day(when, hours.get(number, range(24))) for number, when in enumerate(days)])
    assert institution_news.half_days(tmp_path) == {f"{days[number]}" for number in half}
    assert institution_news.fill_gaps(tmp_path, wiki_page) == len(half)


def test_same_content_gives_the_same_bytes(tmp_path):
    for folder in ("a", "b"):
        institution_news.write(tmp_path / folder, [record("2026-03-11", "one")])
    assert (tmp_path / "a" / "iea-2026.json.gz").read_bytes() == (tmp_path / "b" / "iea-2026.json.gz").read_bytes()


def test_records_travel_as_lines_and_are_joined(tmp_path, monkeypatch):
    monkeypatch.setattr(institution_news, "build", lambda days: iter([record(f"{days[0]}", "one")]))
    part = tmp_path / "part.jsonl.gz"
    institution_news.main(["parca", "2026-03-11", "2026-03-11", str(part)])
    assert json.loads(gzip.decompress(part.read_bytes()))["day"] == "2026-03-11"
    institution_news.main(["birlestir", str(tmp_path / "pack"), str(part)])
    assert institution_news.read(tmp_path / "pack", "iea")[0]["title"] == "one"


def test_daily_update_reads_new_days_and_retries_a_recent_missing_day(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(institution_news, "build", lambda days: asked.extend(days) or iter([]))
    known = [DAY - timedelta(days=number) for number in range(30) if number not in (2, 20)]
    institution_news.write(tmp_path, [record(f"{when}", "one") for when in known])
    institution_news.main(["guncelle", str(tmp_path)])
    assert asked[:2] == [DAY - timedelta(days=2), DAY + timedelta(days=1)]


def test_branch_rewritten_every_day_is_not_copied_to_the_backup():
    backup = (WORKFLOWS / "yedek.yml").read_text(encoding="utf-8")
    written = re.findall(r"HEAD:(kayit/\S+)", (WORKFLOWS / "haber-kurum.yml").read_text(encoding="utf-8"))
    assert written == ["kayit/haber-kurum"]
    assert '"!kayit/haber-kurum"' in backup and "update-ref -d refs/remotes/origin/kayit/haber-kurum" in backup
