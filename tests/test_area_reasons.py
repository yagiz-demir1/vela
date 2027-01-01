"""G-2040: borsanın ve sektörün sert dönemlerinin okunmuş sebepleri ve Etkiler'deki yerleri."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from vela.causal import area_reasons, news_effects
from vela.causal.sharp_moves import SharpMove

DAYS = pd.bdate_range("2024-01-01", periods=300)
LANGUAGES = {"tr", "en", "de"}


def day(place: int) -> str:
    return str(DAYS[place].date())


def reason(first: int, last: int, **more) -> dict:
    return {"first": day(first), "last": day(last), "sign": -1, "title": {"tr": "Petrol fazlası", "en": "Oil surplus", "de": "Ölüberschuss"},
            "headline": "IEA sees record oil surplus", "url": "https://example.com/a", "time": f"{day(first)}T08:00", "sure": True} | more


def measured() -> pd.DataFrame:
    """290–292: sektör üç günde 1, 2 ve 4 puan düşürür."""
    move = np.where(np.arange(300) % 2, 1.0, -1.0)
    table = pd.DataFrame({"move": move, "market": 0.5 * move, "rate": 0.0, "oil": 0.0, "gold": 0.0, "currency": 0.0, "rest": 0.2 * move,
                          "own": 0.3 * move, "by_sector": True}, index=DAYS)
    for place, fall in ((290, -1.0), (291, -2.0), (292, -4.0)):
        table.loc[DAYS[place], ["move", "market", "own", "rest"]] = [fall, 0.0, 0.0, fall]
    return table


def events(rows, layer: str = "sector", news=None) -> list[dict]:
    return news_effects.events(DAYS, "XOM", measured(), news or {}, sharp=[SharpMove(DAYS[290], DAYS[292], layer, 5.0)], read=[], areas={layer: rows})


def test_the_sector_move_carries_its_read_reason():
    [event] = events([reason(290, 292)])
    assert (event["layer"], event["title"]["en"], event["headline"], event["read"], event["sure"]) == ("sector", "Oil surplus", "IEA sees record oil surplus", True, True)
    assert "kind" not in event and (event["day"], event["from"], event["until"]) == (day(292), day(290), day(292))


def test_the_reason_must_cover_half_of_the_move_in_its_direction():
    assert events([reason(292, 292)])[0]["title"]["en"] == "Oil surplus"  # en sert gün hareketin yarısından çoğu
    assert events([reason(280, 299)])[0]["title"]["en"] == "Oil surplus"  # sebep hissenin döneminden uzun sürebilir
    for other in (reason(290, 291), reason(290, 292, sign=1), reason(280, 289)):
        assert [event["kind"] for event in events([other])] == ["wide"]


def test_the_reason_with_the_largest_part_of_the_move_wins():
    [event] = events([reason(292, 292, headline="one day"), reason(291, 292, headline="two days")])
    assert event["headline"] == "two days"


def test_news_already_telling_the_sharpest_day_stays():
    row = {"time": f"{day(292)}T10:00", "title": "Oil stocks fall", "url": "", "sites": 5, "named": 1, "of": 1}
    [event] = events([reason(290, 292)], news={"sector": [row]})
    assert event["title"] == "Oil stocks fall"


def test_the_same_news_is_told_once_in_its_widest_layer():
    """G-2106: "BDDK bankaların hisse geri alımını kolaylaştırdı" hem borsa hem banka sektörü kutusundaydı, ikisinde aynı hareket."""
    news = {"market": [{"time": f"{day(292)}T10:00", "title": reason(0, 0)["title"], "headline": "Oil", "url": "", "sites": 5, "on": day(292), "sign": -1}]}
    table = measured()
    table.loc[DAYS[292], ["market", "rest"]] = [-1.9, -2.1]
    [event] = news_effects.events(DAYS, "XOM", table, news, sharp=[SharpMove(DAYS[290], DAYS[292], "sector", 5.0)], read=[], areas={"sector": [reason(290, 292)]})
    assert (event["layer"], event["from"], event["until"], event["headline"]) == ("market", day(290), day(292), "Oil")
    news["market"][0]["title"] = {"tr": "Başka"}
    found = news_effects.events(DAYS, "XOM", table, news, sharp=[SharpMove(DAYS[290], DAYS[292], "sector", 5.0)], read=[], areas={"sector": [reason(290, 292)]})
    assert [event["layer"] for event in found] == ["market", "sector"]


def test_two_periods_of_the_same_news_are_one_event():
    areas = {layer: [reason(280, 292)] for layer in ("market", "sector")}
    table = measured()
    table.loc[DAYS[280:283], ["move", "market", "own", "rest"]] = [-5.0, -5.0, 0.0, 0.0]
    sharp = [SharpMove(DAYS[280], DAYS[282], "market", 5.0), SharpMove(DAYS[290], DAYS[292], "sector", 5.0)]
    rows = {"market": [reason(280, 282)], "sector": [reason(290, 292)]}
    assert len(news_effects.events(DAYS, "XOM", table, {}, sharp=sharp, read=[], areas=rows)) == 2  # ayrı günler: iki olay
    sharp = [SharpMove(DAYS[290], DAYS[291], "market", 5.0), SharpMove(DAYS[290], DAYS[292], "sector", 5.0)]
    [event] = news_effects.events(DAYS, "XOM", measured().assign(market=measured()["rest"]), {}, sharp=sharp, read=[], areas=areas)
    assert (event["layer"], event["until"]) == ("market", day(292))


def test_the_shipped_file_is_complete():
    rows = json.loads(area_reasons.FILE.read_text(encoding="utf-8"))
    assert rows and len({(row["market"], row["area"], row["first"], row["last"], row["sign"]) for row in rows}) == len(rows)
    for row in rows:
        assert row["market"] in {"US", "DE", "UK", "JP", "TR"} and row["sign"] in (1, -1) and isinstance(row["sure"], bool)
        assert "2022-01-01" <= row["first"] <= row["last"] <= "2026-12-26" and (date.fromisoformat(row["last"]) - date.fromisoformat(row["first"])).days <= 31
        assert set(row["title"]) == LANGUAGES and all(row["title"].values()) and row["headline"] and row["url"].startswith("http")
        assert "kap.org" not in row["url"]
        told, first, last = (date.fromisoformat(day) for day in (row["time"][:10], row["first"], row["last"]))
        assert max((first - told).days, (told - last).days) <= 1, row  # haber dönemin içinde ya da en çok bir gün yanında


def test_rows_are_found_by_exchange_and_sector():
    """Sektör alanı olmayan hissede sembol listesindeki sektör adı kullanılır."""
    rows = [{"market": "US", "area": "Enerji", "first": "2024-01-02"}, {"market": "US", "area": "", "first": "2024-01-03"}, {"market": "TR", "area": "Banka", "first": "2024-01-04"},
            {"market": "US", "area": "Gıda", "first": "2024-01-05"}]
    found = {(symbol, exchange, sector): {layer: [row["first"][-1] for row in kept] for layer, kept in area_reasons.of(symbol, exchange, sector, rows).items()}
             for symbol, exchange, sector in (("XOM", "NYSE", "Enerji"), ("GARAN.IS", "BIST", "Banka"), ("MKC", "NYSE", "Gıda"), ("X", "??", "Enerji"))}
    assert list(found.values()) == [{"market": ["3"], "sector": ["2"]}, {"market": [], "sector": ["4"]}, {"market": ["3"], "sector": ["5"]}, {"market": [], "sector": []}]


@pytest.mark.parametrize("layer", ["market", "sector"])
def test_no_reason_is_still_said_plainly(layer):
    assert [event["kind"] for event in events([], layer)] == ["wide"]
