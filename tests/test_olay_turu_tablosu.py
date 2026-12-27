"""Tür tablosu (G-1606): bir türün bütün örnekleri, olaydan 1 gün, 1 hafta ve 1 ay sonrası.

Fiyatlar elle kurulur: kapanış 100'dür, olaydan sonraki günlerde verilen değeri alır; beklenen sayılar elle hesaplandı.
"""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import event_effect, event_type_table
from vela.web import world_events_api
from vela.web.app import create_app

DAYS = pd.bdate_range("2010-01-01", periods=1500)
GOLD = "GC=F"


def day(row: int) -> str:
    return str(DAYS[row].date())


def event(name: str, base: int, **more) -> dict:
    """`base` satırı olaydan önceki son kapanıştır; olay ertesi iş günüdür."""
    return {"id": name, "kind": "event", "type": "war", "date": day(base + 1), **more}


def prices(moves: dict[int, tuple[float, float, float]]) -> pd.Series:
    """Olay satırı → (1. gün, 2–5. gün, 6–20. gün) kapanışı; kalan günler 100 ile 100,1 arasında gider gelir."""
    values = [100 + 0.1 * (i % 2) for i in range(len(DAYS))]
    for base, (first, week, month) in moves.items():
        values[base] = 100
        values[base + 1] = first
        values[base + 2: base + 6] = [week] * 4
        values[base + 6: base + 21] = [month] * 15
    return pd.Series(values, DAYS)


MOVES = {300: (101, 104, 90), 500: (98, 95, 110), 800: (103, 102, 120)}
EVENTS = [event("c", 800), event("b", 500), event("a", 300)]


def table(records=EVENTS, closes=None, until=None, kind="war", symbol=GOLD) -> dict:
    markets = event_type_table.tables(kind, records, {GOLD: prices(MOVES)} if closes is None else closes, until)
    return next(m for m in markets if m["symbol"] == symbol)


def test_every_example_has_the_hand_computed_moves():
    rows = {r["id"]: (r["d1"], r["d5"], r["d20"]) for r in table()["rows"]}
    assert rows == {"a": (0.01, 0.04, -0.10), "b": (-0.02, -0.05, 0.10), "c": (0.03, 0.02, 0.20)}
    assert [r["id"] for r in table()["rows"]] == ["c", "b", "a"]  # yeniden eskiye


def test_summary_is_the_median_share_of_rises_and_count():
    summary = table()["summary"]
    assert [summary[k]["median"] for k in ("d1", "d5", "d20")] == pytest.approx([0.01, 0.02, 0.10])
    assert [summary[k]["up"] for k in ("d1", "d5", "d20")] == [2, 2, 2]
    assert [summary[k]["n"] for k in ("d1", "d5", "d20")] == [3, 3, 3]


def test_example_without_a_price_stays_in_the_list_but_not_in_the_count():
    result = table([*EVENTS, event("eski", 100)])  # öncesinde bir yıllık fiyat yok
    old = result["rows"][-1]
    assert (old["id"], old["d1"], old["d5"], old["d20"], old["counted"]) == ("eski", None, None, None, [])
    assert result["summary"]["d1"]["n"] == 3


def test_young_example_counts_only_where_the_time_has_passed():
    closes = {GOLD: prices(MOVES).iloc[: 800 + 8]}
    result = table(closes=closes)
    assert (result["rows"][0]["d5"], result["rows"][0]["d20"]) == (0.02, None)
    assert [result["summary"][k]["n"] for k in ("d1", "d5", "d20")] == [3, 3, 2]


def test_reserved_period_is_listed_but_not_counted():
    """Ayrılmış dönemin fiyatı satırda görünür, ortancaya girmez; sınırı aşan süre de girmez."""
    result = table(until=day(803))
    new = result["rows"][0]
    assert (new["d1"], new["d5"], new["d20"]) == (0.03, 0.02, 0.20)
    assert new["counted"] == ["d1"]
    assert [result["summary"][k]["n"] for k in ("d1", "d5", "d20")] == [3, 2, 2]
    changed = prices(MOVES)
    changed.iloc[803:] *= 7
    assert table(until=day(803), closes={GOLD: changed})["summary"] == result["summary"]


def test_two_records_of_one_day_count_once():
    result = table([event("c2", 800), *EVENTS])
    assert len(result["rows"]) == 4 and result["summary"]["d1"]["n"] == 3


def test_no_example_gives_an_empty_summary():
    assert table([event("eski", 100)])["summary"]["d5"] == {"n": 0, "median": None, "up": 0}


def test_only_the_asked_type_is_listed():
    assert [r["id"] for r in table([*EVENTS, event("x", 600, type="deal")])["rows"]] == ["c", "b", "a"]


def test_foreign_elections_open_with_their_own_index():
    vote = {"id": "s", "kind": "election", "type": "other_election", "country": "GB", "date": day(301)}
    russia = {**vote, "id": "r", "country": "RU"}
    closes = {"^GSPC": prices({300: (90, 90, 90)}), "^FTSE": prices({300: (101, 101, 101)})}
    markets = event_type_table.tables("other_election", [vote, russia], closes, None)
    assert [m["symbol"] for m in markets][:2] == ["own", "^GSPC"]
    assert [(r["id"], r["symbol"], r["d1"]) for r in markets[0]["rows"]] == [("s", "^FTSE", 0.01), ("r", None, None)]


def test_oil_before_2007_comes_from_wti_and_says_so():
    closes = {"BZ=F": prices(MOVES).iloc[450:], "CL=F": prices(MOVES)}
    rows = table(closes=closes, symbol="BZ=F")["rows"]
    assert [(r["id"], r["symbol"]) for r in rows] == [("c", "BZ=F"), ("b", "CL=F"), ("a", "CL=F")]


def source(ticker, start, end):
    if ticker == GOLD:
        raise RuntimeError("bağlantı yok")
    index = pd.bdate_range("2000-01-03", "2026-12-24", name="date")
    close = pd.Series([100 + (i * 7919 % 13) / 10 for i in range(len(index))], index)
    frame = pd.DataFrame({k: close for k in ("open", "high", "low", "close")}).assign(volume=1.0)
    return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.db"))


def test_api_gives_the_same_numbers_as_the_event_page(client, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-11-29")
    answer = client.get("/api/world-events/types/war").json()
    effects = client.get("/api/world-events/effects").json()["effects"]
    assert answer["missing"] == [GOLD] and answer["until"] == "2024-11-29"
    assert [m["symbol"] for m in answer["markets"]] == [s for s in event_effect.WORLD if s != GOLD]
    for market in answer["markets"]:
        assert len(market["rows"]) == 18
        for row in market["rows"]:
            page = next((r for r in effects[row["id"]] if r["symbol"] == row["symbol"]), None)
            assert [row[k] for k in ("d1", "d5", "d20")] == ([page[k] for k in ("d1", "d5", "d20")] if page else [None] * 3)
        assert market["summary"]["d1"]["n"] < 18  # ayrılmış dönemin savaşları sayılmaz


def test_api_with_before_never_shows_later_prices(client):
    answer = client.get("/api/world-events/types/war", params={"before": "2024-11-29"}).json()
    rows = {r["id"]: r for r in answer["markets"][0]["rows"]}
    assert rows["iran-war-2026"]["d1"] is None and rows["ukraine-2022"]["d1"] is not None


def test_api_refuses_an_unknown_type(client):
    assert client.get("/api/world-events/types/yok").status_code == 404


def test_every_type_in_the_list_can_be_opened(client):
    for kind in world_events_api.event_types():
        answer = client.get(f"/api/world-events/types/{kind['id']}")
        assert answer.status_code == 200 and answer.json()["markets"], kind["id"]
