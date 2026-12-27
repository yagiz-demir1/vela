"""G-1611: günün kısa haber listesi (`vela.causal.daily_candidates`). Olay, üç koşulla listeye girer: önemli, en az üç kuruluş
yazmış, ilgili hisse, endeks ya da emtia normalinin en az iki katı oynamış. Savaş, faiz kararı gibi türler fiyat oynamasa da kalır."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import daily_candidates, headline_archive, headlines
from vela.data import news

DAYS = pd.bdate_range("2026-08-03", periods=100)  # son gün 18.12.2026
DAY = "2026-12-15"


def headline(event, *, title="Fed kararı sonrası borsa", kind="politika:butce", region="abd", orgs="3", important="1", day=DAY, source="A"):
    return {**dict.fromkeys(headline_archive.COLUMNS, ""), "event": event, "title": title, "type": kind, "region": region, "orgs": orgs,
            "important": important, "date": day, "source": source, "url": f"https://ornek.test/{event}/{source}", "seen_utc": f"{day}T10:00:00Z"}


def prices(jump: float = 0.0, day: str = DAY, days=DAYS) -> pd.Series:
    """Her gün %1 yukarı ya da aşağı; `day` günü ayrıca `jump`."""
    moves = np.where(np.arange(len(days)) % 2, 0.01, -0.01)
    moves[days == day] = jump or moves[days == day]
    return pd.Series(100 * np.exp(np.cumsum(moves)), days)


def listed(rows, closes, since=DAY, until=DAY):
    return daily_candidates.daily(pd.DataFrame(rows), closes, since, until)


def ids(answer) -> list[str]:
    return [event["id"] for event in answer["events"]]


def test_event_stays_when_its_market_moved_twice_the_normal():
    rows = [headline("20261215-butce")]
    assert ids(listed(rows, {"^GSPC": prices(0.03)})) == ["20261215-butce"]
    assert ids(listed(rows, {"^GSPC": prices(-0.03)})) == ["20261215-butce"]
    assert ids(listed(rows, {"^GSPC": prices()})) == []
    event = listed(rows, {"^GSPC": prices(0.03)})["events"][0]
    assert event["moved"] == [{"symbol": "^GSPC", "times": 3.0}] and event["reason"] == "moved"


def test_move_on_the_next_session_counts_and_the_third_does_not():
    rows = [headline("20261215-butce")]
    assert ids(listed(rows, {"^GSPC": prices(0.03, "2026-12-16")})) == ["20261215-butce"]  # kapanıştan sonra gelen haber
    assert ids(listed(rows, {"^GSPC": prices(0.03, "2026-12-17")})) == []


def test_unimportant_or_narrow_event_is_dropped():
    closes = {"^GSPC": prices(0.03)}
    assert ids(listed([headline("20261215-a", important="0")], closes)) == []
    assert ids(listed([headline("20261215-b", orgs="2")], closes)) == []
    assert ids(listed([headline("")], closes)) == []


@pytest.mark.parametrize("kind", ["jeopolitik:catisma", "faiz_artis:USD", "faiz_sabit:TRY", "siyaset:darbe", "finans:banka"])
def test_war_and_rate_decision_stay_without_a_move(kind):
    event = listed([headline("20261215-x", kind=kind)], {"^GSPC": prices(), "BZ=F": prices(), "GC=F": prices()})["events"][0]
    assert event["reason"] == "always" and event["moved"] == []


def test_company_news_follows_its_own_share_even_when_it_is_gossip():
    """Yağız 27.12: şirketle ilgili magazin elenmesin, borsada sarsıcı olabiliyor."""
    rows = [headline("20261215-ceo", title="Tesla CEO'sunun partideki görüntüleri olay oldu", kind="diger")]
    assert daily_candidates.symbols_needed(pd.DataFrame(rows), DAY, DAY) == ["TSLA"]
    event = listed(rows, {"TSLA": prices(-0.05), "^GSPC": prices()})["events"][0]
    assert event["moved"][0]["symbol"] == "TSLA"
    assert ids(listed(rows, {"TSLA": prices(), "^GSPC": prices(0.03)})) == []


def test_related_markets_follow_the_type_and_the_region():
    def related(**more):
        return daily_candidates.symbols_needed(pd.DataFrame([headline("20261215-x", title="başlık", **more)]), DAY, DAY)

    assert related(kind="enerji:arz", region="ortadogu") == ["BZ=F", "GC=F"]
    assert related(kind="jeopolitik:tehdit", region="avrupa") == ["BZ=F", "GC=F", "^STOXX50E"]
    assert related(kind="politika:butce", region="tr") == ["XU100.IS"]
    assert related(kind="faiz_artis:TRY", region="tr") == ["GC=F", "XU100.IS"]
    assert related(kind="sert_dusus:BZ=F", region="dunya") == ["BZ=F"]  # haber o piyasanın kendisi
    assert related(kind="siyaset:secim", region="diger") == ["^GSPC"]


def test_name_in_a_war_headline_does_not_hide_the_oil_price():
    """"USS Gerald R. Ford" Ford hissesi sanılsa da petrol ve altın ölçülür."""
    rows = [headline("20261215-gemi", title="USS Gerald R. Ford carrier heads to Middle East", kind="jeopolitik:tehdit", region="ortadogu")]
    assert set(daily_candidates.symbols_needed(pd.DataFrame(rows), DAY, DAY)) == {"F", "BZ=F", "GC=F"}


def test_uncertain_rare_type_is_kept():
    """Taramanın iki cevabı uyuşmayan nadir tür (darbe, temerrüt…) fiyat beklemeden kalır."""
    rows = [headline("20261215-x", kind="belirsiz", source=name) for name in "ABC"] + [headline("20261215-x", kind="siyaset:darbe", source="D")]
    assert listed(rows, {"^GSPC": prices()})["events"][0]["type"] == "siyaset:darbe"
    assert listed(rows[:3], {"^GSPC": prices()})["events"][0]["reason"] == "always"


def test_stuck_price_is_missing_not_waiting():
    rows = [headline("20261218-son", day="2026-12-18")]
    old = {"^GSPC": prices().iloc[:-5]}
    day = daily_candidates.daily(pd.DataFrame(rows), old, "2026-12-18", "2026-12-18", late={"^GSPC"})["days"][0]
    assert day["waiting"] == 0 and day["no_price"] == 1


def test_partly_measured_event_is_not_called_quiet():
    rows = [headline("20261215-opec", title="OPEC", kind="enerji:arz", region="ortadogu")]
    assert listed(rows, {"GC=F": prices()})["days"][0]["no_price"] == 1
    assert ids(listed(rows, {"GC=F": prices(0.03)})) == ["20261215-opec"]
    young = {"^GSPC": prices(-0.3)[-30:]}  # yeni hisse: normalini ölçecek geçmişi yok
    assert listed([headline("20261215-butce")], young)["days"][0]["no_price"] == 1


def test_disagreeing_headlines_keep_the_telling_type():
    rows = [headline("20261215-x", kind="jeopolitik:catisma"), headline("20261215-x", kind="diger", source="B")]
    assert listed(rows, {})["events"][0]["type"] == "jeopolitik:catisma"
    rows = [headline("20261215-x", kind="politika:butce"), headline("20261215-x", kind="diger", source="B")]
    assert listed(rows, {"^GSPC": prices(0.03)})["events"][0]["type"] == "politika:butce"


def test_fresh_event_waits_for_two_closes():
    """Fiyatı henüz oluşmamış olay elenmiş sayılmaz; sayısı ayrıca söylenir."""
    answer = listed([headline("20261218-son", day="2026-12-18")], {"^GSPC": prices()}, "2026-12-18", "2026-12-18")
    assert answer["events"] == [] and answer["days"][0]["waiting"] == 1
    moved = listed([headline("20261218-son", day="2026-12-18")], {"^GSPC": prices(0.03, "2026-12-18")}, "2026-12-18", "2026-12-18")
    assert ids(moved) == ["20261218-son"] and moved["days"][0]["waiting"] == 0


def test_missing_price_is_said_and_does_not_drop_silently():
    answer = listed([headline("20261215-butce")], {})
    assert answer["events"] == [] and answer["days"][0]["no_price"] == 1


def test_day_counts_show_what_each_step_left():
    rows = [headline("20261215-a"), headline("20261215-a", source="B"), headline("20261215-b", orgs="1"), headline("", important="0")]
    day = listed(rows, {"^GSPC": prices(0.03)})["days"]
    assert day == [{"date": DAY, "headlines": 4, "events": 2, "wide": 1, "kept": 1, "waiting": 0, "no_price": 0}]


def test_event_gives_its_reports_from_different_sources():
    rows = [headline("20261215-a", source=name, title=f"Bütçe {name}") for name in ("A", "A", "B", "C", "D", "E", "F")]
    reports = listed(rows, {"^GSPC": prices(0.03)})["events"][0]["reports"]
    assert len(reports) == daily_candidates.REPORTS and len({row["source"] for row in reports}) == len(reports)
    assert reports[0]["url"].startswith("https://")


def test_event_is_listed_on_its_first_day_only():
    rows = [headline("20261215-a"), headline("20261215-a", day="2026-12-16", source="B")]
    answer = listed(rows, {"^GSPC": prices(0.03)}, "2026-12-15", "2026-12-16")
    assert ids(answer) == ["20261215-a"] and answer["events"][0]["date"] == DAY


def test_feeds_of_one_organisation_count_as_one_report():
    feeds = {}
    for title, name in headlines.organisations().items():
        feeds.setdefault(name, []).append(title)
    same = next(titles for titles in feeds.values() if len(titles) >= 2)
    rows = [headline("20261215-a", source=name) for name in (*same, "B")]
    assert len(listed(rows, {"^GSPC": prices(0.03)})["events"][0]["reports"]) == 2


def test_important_official_announcement_does_not_need_three_organisations():
    """G-1922: kurumun kendi duyurusu haberin kaynağıdır; gazetelerin yazması beklenmez. Öteki iki koşul aynen aranır."""
    official = news.SOURCES["usda"].title
    moved = {"^GSPC": prices(0.05)}
    rows = [headline("20261215-a", orgs="1", source=official)]
    assert ids(listed(rows, moved)) == ["20261215-a"]
    assert ids(listed(rows, {"^GSPC": prices()})) == []  # piyasa oynamadı
    assert ids(listed([headline("20261215-a", orgs="1", source=official, important="0")], moved)) == []


def test_unimportant_official_row_does_not_carry_a_single_newspaper():
    """Resmî satır önemsizse olay, tek gazetenin önemli başlığı yüzünden geçmez."""
    rows = [headline("20261215-a", orgs="2", source=news.SOURCES["usda"].title, important="0"), headline("20261215-a", orgs="2")]
    assert ids(listed(rows, {"^GSPC": prices(0.05)})) == []


def test_company_filing_source_is_not_an_institution():
    rows = [headline("20261215-a", orgs="1", source=news.SOURCES["kap"].title)]
    assert ids(listed(rows, {"^GSPC": prices(0.05)})) == []
