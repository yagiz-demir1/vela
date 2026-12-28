"""G-2000: sert hareketlerin okunmuş sebepleri ve Etkiler listesindeki yerleri."""

import gzip
import json

import numpy as np
import pandas as pd
import pytest

from vela.causal import company_reasons, news_effects
from vela.causal.sharp_moves import SharpMove

DAYS = pd.bdate_range("2024-01-01", periods=300)
SYMBOL = "CBK.DE"
LANGUAGES = {"tr", "en", "de"}


def reason(first: int, last: int, **more) -> dict:
    return {"first": str(DAYS[first].date()), "last": str(DAYS[last].date()), "sign": -1, "title": {"tr": "Teklif", "en": "Bid", "de": "Angebot"},
            "headline": "UniCredit bids", "url": "https://example.com/a", "time": f"{DAYS[first].date()}T08:00", "sure": True} | more


def measured(first: int = 290, last: int = 292) -> pd.DataFrame:
    move = np.where(np.arange(300) % 2, 1.0, -1.0)
    table = pd.DataFrame({"move": move, "market": 0.7 * move, "rate": 0.0, "oil": 0.0, "gold": 0.0, "currency": 0.0, "rest": 0.0,
                          "own": 0.3 * move, "by_sector": True}, index=DAYS)
    table.loc[DAYS[first]:DAYS[last], ["move", "market", "own"]] = [-4.0, -1.0, -3.0]
    table.loc[DAYS[last], ["move", "own"]] = [-6.0, -5.0]
    return table


def move(first: int = 290, last: int = 292, layer: str = "company") -> SharpMove:
    return SharpMove(DAYS[first], DAYS[last], layer, 5.0)


def events(moves, read=(), own=(), news=None) -> list[dict]:
    return news_effects.events(DAYS, SYMBOL, measured(), news or {}, own=own, sharp=moves, read=read)


def test_the_reason_covers_the_whole_period():
    [event] = events([move()], [reason(290, 292)])
    assert (event["layer"], event["title"]["en"], event["headline"], event["read"]) == ("company", "Bid", "UniCredit bids", True)
    assert (event["day"], event["from"], event["until"]) == tuple(str(DAYS[i].date()) for i in (292, 290, 292))  # gün: en sert günü
    assert event["move"] == pytest.approx((0.96 * 0.96 * 0.94 - 1) * 100)
    assert sum(event["shares"].values()) == pytest.approx(event["move"]) and event["shares"]["company"] < event["shares"]["market"] < 0


def test_a_move_without_a_reason_says_so():
    [event] = events([move()])
    assert event["kind"] == "unknown" and "title" not in event


def test_a_reason_of_another_time_or_direction_is_not_taken():
    for other in (reason(280, 284), reason(290, 292, sign=1), reason(292, 298)):
        assert [event["kind"] for event in events([move()], [other])] == ["unknown"]
    assert "kind" not in events([move()], [reason(291, 293)])[0]  # fiyat sonradan düzeltilince dönem bir gün kayabilir


REPORT = {"kind": "earnings", "url": "", "eps_estimate": 1.0, "eps_actual": 0.5, "surprise_pct": -50.0}
NOTICE = {"kind": "filing", "code": None, "title": "Özel Durum Açıklaması", "url": ""}


def day(place: int) -> str:
    return str(DAYS[place].date())


def test_the_filing_of_the_sharpest_day_is_the_reason_of_the_period():
    """Bilanço en sert gündeyse bütün dönem onun kutusudur; ayrıca "sebep bulunamadı" yazılmaz."""
    [event] = events([move()], own=[REPORT | {"session": DAYS[292]}])
    assert (event["kind"], event["day"], event["from"], event["until"]) == ("earnings", day(292), day(290), day(292))
    assert event["move"] == pytest.approx((0.96 * 0.96 * 0.94 - 1) * 100) and event["beyond"] and event["usual"] is None
    [event] = events([move()], [reason(290, 292)], own=[REPORT | {"session": DAYS[290]}])
    assert event["title"]["en"] == "Bid" and [row["kind"] for row in event["more"]] == ["earnings"]


def test_a_filing_of_a_small_part_of_the_move_does_not_explain_it():
    """Bilanço dönemin sakin bir günündeyse ya da ters yöndeyse dönem yine görünür."""
    assert [event["kind"] for event in events([move()], own=[REPORT | {"session": DAYS[290]}])] == ["earnings", "unknown"]
    table = measured()
    table.loc[DAYS[291], ["move", "market", "own"]] = [2.0, 0.0, 2.0]
    found = news_effects.events(DAYS, SYMBOL, table, {}, own=[REPORT | {"session": DAYS[291]}], sharp=[move()], read=[])
    assert [event["kind"] for event in found] == ["earnings", "unknown"]


def test_a_quiet_filing_does_not_explain_a_sharp_move():
    assert [event["kind"] for event in events([move()], own=[NOTICE | {"session": DAYS[290]}])] == ["filing", "unknown"]
    [event] = events([move()], own=[NOTICE | {"session": DAYS[292]}])  # en sert gününde de: dönem kaybolmaz, bildirim içindedir
    assert (event["kind"], event["from"], [row["title"] for row in event["more"]]) == ("unknown", day(290), [NOTICE["title"]])


def test_a_filing_is_judged_by_all_of_its_items():
    """SEC bildiriminde birkaç madde olur; ekrana yazılan (5.02) sebep olamasa da yanındaki (7.01) olabilir."""
    filing = {"kind": "filing", "code": "5.02", "codes": ["5.02", "7.01"], "title": "", "url": "", "session": DAYS[292]}
    assert [event["kind"] for event in events([move()], own=[filing])] == ["filing"]
    assert [event["kind"] for event in events([move()], own=[filing | {"codes": ["5.02"]}])] == ["unknown"]


def test_no_reason_is_not_claimed_while_the_filings_are_missing():
    found = news_effects.events(DAYS, SYMBOL, measured(), {}, sharp=[move()], read=[], unfiled=True)
    assert found == []
    [event] = news_effects.events(DAYS, SYMBOL, measured(), {}, sharp=[move()], read=[reason(290, 292)], unfiled=True)
    assert event["title"]["en"] == "Bid"


def test_a_reason_belongs_to_one_period_of_its_own_length():
    assert [event["kind"] for event in events([move(283, 292)], [reason(292, 292)])] == ["unknown"]  # bir günün haberi on günü açıklamaz
    two = events([move(290, 290), move(291, 291)], [reason(290, 291)])
    assert [event.get("kind") for event in two] == [None, "unknown"]
    [event] = events([move()], [reason(289, 290), reason(290, 292), reason(292, 293)])
    assert event["headline"] == "UniCredit bids" and event["from"] == day(290)


def test_the_longest_common_part_wins():
    [event] = events([move()], [reason(290, 292), reason(292, 293, headline="Other")])
    assert event["headline"] == "UniCredit bids"


def test_news_of_the_last_read_weekend_belongs_to_the_next_session(monkeypatch):
    friday = next(place for place in range(292, 285, -1) if DAYS[place].weekday() == 4)
    saturday = str((DAYS[friday] + pd.Timedelta(days=1)).date())
    monkeypatch.setattr(company_reasons, "UNTIL", saturday)
    table = measured(friday + 1, friday + 1)
    news = {"company": [{"day": saturday, "time": f"{saturday}T08:00", "title": "Bid", "url": "", "sites": 9}]}
    found = news_effects.events(DAYS, SYMBOL, table, news, sharp=[move(friday + 1, friday + 1)], read=[])
    assert [(event["title"], event["day"]) for event in found] == [("Bid", day(friday + 1))]


def test_a_market_move_without_news_is_named_after_its_layer():
    [event] = events([move(layer="market")])
    assert (event["layer"], event["kind"], event["up"]) == ("market", "wide", False)
    news = {"market": [{"day": day(291), "time": f"{day(291)}T08:00", "title": "Çöküş", "url": "", "sites": 90}]}
    table = measured()
    table["market"] = table["move"]
    table["own"] = 0.0
    found = news_effects.events(DAYS, SYMBOL, table, news, sharp=[move(291, 291, "market")])
    assert [event.get("title") for event in found] == ["Çöküş"]


def test_a_market_fall_is_not_a_rise_because_the_stock_rose():
    """Borsaya ters giden hissede (altın madencisi) dönemin adı borsanın kendi yönüdür."""
    table = measured()
    table.loc[DAYS[290]:DAYS[292], ["move", "market", "own"]] = [4.0, 3.5, 0.5]
    market = pd.Series(0.001, DAYS)
    market.iloc[290:293] = -0.03
    [event] = news_effects.events(DAYS, "NEM", table, {}, sharp=[move(layer="market")], market=market)
    assert event["move"] > 0 and event["up"] is False


def test_one_day_without_a_sector_basket_keeps_the_sector_share():
    table = measured()
    table.loc[DAYS[290]:DAYS[292], ["market", "rest", "own"]] = [-0.5, -3.0, -0.5]
    table.loc[DAYS[290]:DAYS[292], "move"] = -4.0
    table.loc[DAYS[291], ["market", "rest", "by_sector"]] = [-3.5, 0.0, False]
    [event] = news_effects.events(DAYS, SYMBOL, table, {}, sharp=[move(layer="sector")])
    assert event["shares"]["sector"] < 0 and sum(event["shares"].values()) == pytest.approx(event["move"])


def test_the_shipped_file_is_complete():
    rows = json.loads(gzip.decompress(company_reasons.REASONS_FILE.read_bytes()))
    types = json.loads(company_reasons.TYPES_FILE.read_text(encoding="utf-8"))
    assert len(rows) > 500
    for names in types.values():
        assert all(set(name) == LANGUAGES and all(name.values()) for name in names)
        assert all("{x}" not in text for text in names[0].values()) and all("{x}" in text for name in names[1:] for text in name.values())
    for symbol, found in rows.items():
        assert found == sorted(found), symbol
        for first, last, sign, code, name, sure, headline, url, time in found:
            assert "2021-12-01" <= first <= last <= company_reasons.UNTIL and sign in (-1, 1) and code in types and sure in (0, 1)
            assert headline and url.startswith("http") and len(time) == 16
            assert not isinstance(name, dict) or set(name) == LANGUAGES


def test_the_title_is_built_in_three_languages():
    types = {"tb": [{"tr": "Teklif", "en": "Bid", "de": "Angebot"}, {"tr": "Teklif: {x}", "en": "Bid: {x}", "de": "Angebot: {x}"}],
             "rm": [{"tr": "Zayıf", "en": "Weak", "de": "Schwach"}]}
    assert company_reasons.title(types, "tb", "UniCredit")["de"] == "Angebot: UniCredit"
    assert company_reasons.title(types, "tb", None)["en"] == "Bid"
    assert company_reasons.title(types, "rm", "UniCredit")["tr"] == "Zayıf"
    own = {"tr": "a", "en": "b", "de": "c"}
    assert company_reasons.title(types, "rm", own) == own
