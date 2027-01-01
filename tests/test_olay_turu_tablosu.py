"""Tür tablosu (G-1606): bir türün bütün örnekleri, olaydan 1 gün, 1 hafta ve 1 ay sonrası.

Fiyatlar elle kurulur: kapanış 100'dür, olaydan sonraki günlerde verilen değeri alır; beklenen sayılar elle hesaplandı.
"""

from __future__ import annotations

import time

import numpy as np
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
    assert table([event("eski", 100)])["summary"]["d5"] == {"n": 0, "median": None, "up": 0, "chance": None}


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


# --- G-1607: şans olasılığı ---


def walk(rng, length: int = 1200) -> pd.Series:
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, length))), pd.bdate_range("2010-01-01", periods=length))


def chances(rng, rows, plant: float = 0.0) -> dict:
    close = walk(rng)
    for base in rows:
        close.iloc[base + 1:] *= 1 + plant
    records = [{"id": str(row), "kind": "event", "type": "war", "date": str(close.index[row + 1].date())} for row in rows]
    summary = event_type_table.tables("war", records, {GOLD: close}, None)[0]["summary"]
    return {span: summary[span]["chance"] for span in event_type_table.SPANS}


@pytest.mark.parametrize("clustered", [False, True])
def test_random_events_rarely_look_special(clustered):
    """Rastgele günlerde 5 % sınırının yanlış alarmı 6 %'yı geçmez; olaylar birbirine yakınken de (üst üste binen aylar)."""
    rng = np.random.default_rng(7)
    found = []
    for _ in range(400):
        if clustered:
            start = rng.integers(260, 1000)
            rows = sorted({int(start + step) for step in rng.integers(0, 60, 8)})
        else:
            rows = sorted(int(row) for row in rng.choice(np.arange(260, 1170), 10, replace=False))
        found += [chance < 0.05 for chance in chances(rng, rows).values()]
    assert np.mean(found) <= 0.06


def test_a_planted_move_is_found():
    rng = np.random.default_rng(8)
    found = [chances(rng, sorted(int(r) for r in rng.choice(np.arange(260, 1170, 25), 10, replace=False)), 0.03)["d1"] < 0.05
             for _ in range(100)]
    assert np.mean(found) >= 0.95


def test_fewer_than_five_examples_have_no_chance():
    rng = np.random.default_rng(9)
    assert set(chances(rng, [300, 400, 500, 600]).values()) == {None}
    assert None not in chances(rng, [300, 400, 500, 600, 700]).values()


def test_chance_is_the_same_every_time():
    first, second = (chances(np.random.default_rng(3), [300, 420, 500, 640, 700, 910]) for _ in range(2))
    assert first == second and all(0 < chance <= 1 for chance in first.values())


def test_chance_never_reads_the_reserved_period():
    records = [event(str(row), row) for row in (300, 400, 500, 600, 700)]
    first = prices(MOVES)
    second = first.copy()
    second.iloc[1000:] *= np.linspace(1, 3, len(second) - 1000)
    until = day(1000)
    summaries = [table(records, {GOLD: close}, until)["summary"] for close in (first, second)]
    assert summaries[0] == summaries[1] and summaries[0]["d1"]["chance"] is not None


def test_api_says_how_many_alarms_chance_alone_would_give(client):
    answer = client.get("/api/world-events/types/war").json()
    everything = [client.get(f"/api/world-events/types/{kind['id']}").json() for kind in world_events_api.event_types()]
    values = [span["chance"] for one in everything for market in one["markets"] for span in market["summary"].values()
              if span["chance"] is not None]
    assert values and answer["luck"] == {"tests": len(values), "limit": 0.05, "expected": round(len(values) * 0.05, 1),
                                         "found": sum(value < 0.05 for value in values)}


def test_all_tables_are_ready_within_a_second():
    """G-1610: fiyatlar hazırken bütün türler 1 saniyeden kısa sürede hesaplanır (ölçülen 0,2 sn; şans hesabı dahil)."""
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2000-01-03", periods=7_000)
    closes = {symbol: walk(rng, len(days)).set_axis(days) for symbol in event_effect.SYMBOLS}
    started = time.perf_counter()
    markets = [market for kind in world_events_api.event_types()
               for market in event_type_table.tables(kind["id"], world_events_api.world_events(), closes, None)]
    assert time.perf_counter() - started < 1.0
    assert event_type_table.luck(markets)["tests"] >= 40
