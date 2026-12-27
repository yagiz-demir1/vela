"""Olayların piyasa etkisi (G-1600): 1 gün, 1 hafta, 1 ay değişimi ve etkinin kaç işlem günü sürdüğü.

Fiyatlar elle kurulur: olaydan önce kapanış 100 ile 100·e^0,01 arasında gidip gelir. Beş günlük logaritmik değişim
sırayla +0,01 ve −0,01 olur, 250 günün standart sapması 0,01·√(250/249) = 0,0100201'dir; beklenen sayılar bundan
elle hesaplandı.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import event_effect
from vela.web import world_events_api
from vela.web.app import create_app

USUAL = 0.01 * math.sqrt(250 / 249)
DAYS = pd.bdate_range("2010-01-01", periods=700)
BASE = 300  # olaydan önceki son kapanışın satırı (kapanış 100)


def prices(after: list[float], fill: float | None = None, rows: int = 700) -> pd.Series:
    """Olaydan sonraki kapanışlar `after`; kalan günler `fill` (verilmezse seri orada biter)."""
    before = [100 * math.exp(0.01 * (i % 2)) for i in range(BASE + 1)]
    rest = [] if fill is None else [fill] * (rows - len(before) - len(after))
    values = before + after + rest
    return pd.Series(values, DAYS[: len(values)], dtype=float)


def measure(close: pd.Series) -> dict:
    return event_effect.market_effect(close, BASE)


def test_hand_case_1_rise_that_returns_on_day_ten():
    row = measure(prices([102, 103, 104, 104, 105, 105, 104, 103, 101, 100], fill=108))
    assert (row["d1"], row["d5"], row["d20"]) == pytest.approx((0.02, 0.05, 0.08))
    assert row["strength"] == pytest.approx(math.log(1.05) / USUAL, abs=0.01)  # 4,87
    assert row["unusual"] and row["back"] == 10


def test_hand_case_2_fall_that_never_returns():
    row = measure(prices([97, 95, 94, 92, 90], fill=80))
    assert (row["d1"], row["d5"], row["d20"]) == pytest.approx((-0.03, -0.10, -0.20))
    assert row["unusual"] and row["back"] is None and row["watched"] == 250


def test_hand_case_3_usual_move_is_not_marked():
    row = measure(prices([100.5, 100.5, 100.5, 100.5, 101], fill=101))
    assert row["strength"] == pytest.approx(math.log(1.01) / USUAL, abs=0.01)  # 0,99
    assert not row["unusual"]


def test_hand_case_4_new_event_has_no_week_yet():
    row = measure(prices([96, 95, 94]))
    assert row["d1"] == pytest.approx(-0.04) and row["watched"] == 3
    assert (row["d5"], row["d20"], row["strength"], row["back"]) == (None, None, None, None)
    assert not row["unusual"]


def test_hand_case_5_return_is_counted_only_after_the_first_week():
    """İlk hafta içinde olay öncesine değip yeniden uzaklaşan fiyat dönmüş sayılmaz; süre 5. günden sonra aranır."""
    row = measure(prices([98, 100, 97, 96, 95, 95, 100], fill=90))
    assert row["back"] == 7


def test_no_measurement_without_a_year_of_earlier_prices():
    assert event_effect.market_effect(prices([102], fill=102), 200) is None


def test_no_measurement_before_the_first_close_after_the_event():
    assert event_effect.market_effect(prices([]), BASE) is None


def test_later_prices_do_not_change_earlier_numbers():
    calm, wild = (measure(prices([102, 103, 104, 104, 105], fill=f)) for f in (106, 500))
    assert [calm[k] for k in ("d1", "d5", "strength")] == [wild[k] for k in ("d1", "d5", "strength")]


def test_path_starts_twenty_days_before_and_is_zero_at_the_base():
    drawn = event_effect.path(prices([110], fill=110), BASE)
    assert len(drawn["path"]) == 20 + 1 + 60 and drawn["path_at"] == 20
    assert drawn["path"][20] == 0.0 and drawn["path"][21] == pytest.approx(0.1)
    assert event_effect.path(prices([110], fill=110), 5)["path_at"] == 5  # fiyat olaydan 5 gün önce başlıyor


def base_day(symbol: str, day: str, known: str | None = None) -> str:
    index = pd.bdate_range("2001-01-01", "2026-12-24")
    return str(index[event_effect.base_row(index, symbol, day, known)].date())


def test_base_is_the_last_close_before_the_event_day():
    assert base_day("^GSPC", "2008-09-15") == "2008-09-12"  # pazartesi → cuma
    assert base_day("^GSPC", "2023-10-07") == "2023-10-06"  # cumartesi → cuma


def test_market_that_closed_before_the_news_starts_from_that_close():
    known = "2001-09-11T12:46Z"  # Tokyo kapanmıştı, Frankfurt açıktı
    assert base_day("^N225", "2001-09-11", known) == "2001-09-11"
    assert base_day("^GDAXI", "2001-09-11", known) == "2001-09-10"
    assert base_day("^GSPC", "2024-11-05", "2024-11-05T23:00Z") == "2024-11-05"


def test_futures_close_at_their_settlement_hour():
    """Yahoo'nun günlük altın kapanışı 13.30, petrolünki 14.30 New York fiyatıdır: 16.05'teki haber o günkü mumda yok."""
    known = "2025-04-02T20:05Z"
    assert [base_day(s, "2025-04-02", known) for s in ("GC=F", "BZ=F", "CL=F")] == ["2025-04-02"] * 3
    assert base_day("BZ=F", "2018-05-08", "2018-05-08T18:13Z") == "2018-05-07"  # 14.13: kapanıştan önce


def test_tokyo_closed_half_an_hour_earlier_until_november_2024():
    assert base_day("^N225", "2006-07-12", "2006-07-12T06:00Z") == "2006-07-12"
    assert base_day("^N225", "2025-07-09", "2025-07-09T06:00Z") == "2025-07-08"


def test_unfinished_day_is_not_measured():
    """Açık piyasanın son mumu o anki fiyattır; kapanıştan yarım saat sonra sayılır."""
    close = pd.Series([100.0, 101.0], pd.to_datetime(["2026-12-22", "2026-12-23"]))
    open_market = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)
    after_close = datetime(2026, 12, 23, 22, 0, tzinfo=UTC)
    assert list(event_effect.finished(close, "^GSPC", open_market)) == [100.0]
    assert list(event_effect.finished(close, "^GSPC", after_close)) == [100.0, 101.0]
    assert event_effect.finished(close.iloc[:0], "^GSPC", open_market).empty


EVENT = {"id": "olay", "kind": "event", "date": str(DAYS[BASE + 1].date())}
ELECTION = {**EVENT, "id": "secim", "kind": "election", "country": "GB"}


def test_event_lists_the_strongest_market_first():
    closes = {"^GSPC": prices([101], fill=101), "GC=F": prices([90], fill=90), "^GDAXI": prices([103], fill=103)}
    rows = event_effect.effects([EVENT], closes)["olay"]
    assert [r["symbol"] for r in rows] == ["GC=F", "^GDAXI", "^GSPC"]
    assert all(len(r["path"]) == 81 and r["path_at"] == 20 for r in rows)  # tıklanan her piyasanın grafiği çizilir
    assert not any(r["own"] for r in rows)


def test_election_lists_its_own_index_first():
    closes = {"^GSPC": prices([90], fill=90), "^FTSE": prices([101], fill=101)}
    rows = event_effect.effects([ELECTION], closes)["secim"]
    assert [(r["symbol"], r["own"]) for r in rows] == [("^FTSE", True), ("^GSPC", False)]


def test_vix_is_listed_last_however_much_it_moved():
    """Ekranın öne çıkardığı piyasa ilk satırdır; VIX hep çok oynar, öne geçseydi her olayda o yazardı."""
    closes = {"^GSPC": prices([101], fill=101), "^VIX": prices([180], fill=180)}
    assert [r["symbol"] for r in event_effect.effects([EVENT], closes)["olay"]] == ["^GSPC", "^VIX"]
    assert event_effect.effects([EVENT], {"^VIX": closes["^VIX"]}) == {"olay": []}


def test_foreign_index_is_not_shown_for_a_world_event():
    assert event_effect.effects([EVENT], {"^FTSE": prices([101], fill=101)}) == {"olay": []}


def test_wti_stands_in_only_while_brent_has_no_history():
    long, short = prices([101], fill=101), prices([105], fill=105).iloc[100:]
    both = event_effect.effects([EVENT], {"BZ=F": long, "CL=F": long})["olay"]
    early = event_effect.effects([EVENT], {"BZ=F": short, "CL=F": long})["olay"]
    assert [r["symbol"] for r in both] == ["BZ=F"] and [r["symbol"] for r in early] == ["CL=F"]


def test_every_country_with_elections_has_an_index_or_is_known_to_lack_one():
    countries = {r["country"] for r in world_events_api.world_events() if r["kind"] == "election"}
    assert countries - set(event_effect.OWN_INDEX) == {"RU"}  # Rusya endeksinin fiyatı kaynakta yok


@pytest.fixture
def client(tmp_path):
    def source(ticker, start, end):
        if ticker == "GC=F":
            raise RuntimeError("bağlantı yok")
        index = pd.bdate_range("2000-01-03", "2026-12-24", name="date")
        close = pd.Series([100 * math.exp(0.01 * (i % 2)) for i in range(len(index))], index)
        frame = pd.DataFrame({k: close for k in ("open", "high", "low", "close")}).assign(volume=1.0)
        return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.db")
    return TestClient(app)


def test_api_measures_every_record_and_names_the_missing_market(client):
    answer = client.get("/api/world-events/effects").json()
    assert set(answer["effects"]) == {r["id"] for r in world_events_api.world_events()}
    assert answer["missing"] == ["GC=F"]
    suez = answer["effects"]["suez-2021"]
    assert {r["symbol"] for r in suez} == {"^GSPC", "^GDAXI", "^N225", "BZ=F", "^VIX"}
    assert answer["effects"]["russia-2000"] == []  # öncesinde bir yıllık fiyat yok


# --- Ayrıntılı liste (G-1960) ---------------------------------------------------------------------------------------

DETAIL = {"id": "kucuk", "kind": "detail", "date": DAYS[BASE + 1].date().isoformat(), "markets": ["XU100.IS", "GC=F"]}


def test_detailed_event_is_measured_only_on_its_own_markets():
    closes = {symbol: prices([101], fill=101) for symbol in ("XU100.IS", "GC=F", "^GSPC", "^VIX")}
    rows = event_effect.effects([DETAIL], closes)["kucuk"]
    assert {r["symbol"] for r in rows} == {"XU100.IS", "GC=F"} and all(r["own"] for r in rows)


def test_detailed_event_without_a_market_has_no_rows():
    record = {key: value for key, value in DETAIL.items() if key != "markets"}
    assert event_effect.effects([record], {"^GSPC": prices([101], fill=101)}) == {"kucuk": []}


def test_later_first_trading_day_moves_the_base():
    closes = {"XU100.IS": prices([101, 102, 110], fill=110)}
    [same] = event_effect.effects([DETAIL], closes)["kucuk"]
    [later] = event_effect.effects([DETAIL | {"trade_day": DAYS[BASE + 3].date().isoformat()}], closes)["kucuk"]
    assert later["base"] > same["base"]
    assert later["d1"] == pytest.approx(110 / 102 - 1, abs=1e-4)


def test_api_measures_the_detailed_list_on_its_own_markets(client):
    answer = client.get("/api/world-events/details/effects").json()
    records = {r["id"]: r for r in world_events_api.detailed_events()}
    assert set(answer["effects"]) == set(records) and answer["missing"] == ["GC=F"]
    for name, rows in answer["effects"].items():
        assert {r["symbol"] for r in rows} <= set(records[name].get("markets", [])) | {"CL=F"}, name
    early = client.get("/api/world-events/details/effects", params={"before": "2020-01-01"}).json()["effects"]
    assert not any(early[name] for name, r in records.items() if r["date"] >= "2020-01-02")


def test_wti_standing_in_for_brent_is_not_listed_twice():
    long, short = prices([101], fill=101), prices([105], fill=105).iloc[100:]
    rows = event_effect.effects([DETAIL | {"markets": ["BZ=F", "CL=F"]}], {"BZ=F": short, "CL=F": long})["kucuk"]
    assert [r["symbol"] for r in rows] == ["CL=F"]


def test_bond_yield_changes_are_points_not_percent():
    close = prices([105], fill=110) / 25  # olaydan önce %4,00
    [row] = event_effect.effects([DETAIL | {"markets": ["^TNX"]}], {"^TNX": close})["kucuk"]
    assert row["points"] and (row["d1"], row["d5"]) == pytest.approx((0.20, 0.40))
    assert row["path"][row["path_at"] + 1] == pytest.approx(0.20)
    [other] = event_effect.effects([DETAIL | {"markets": ["XU100.IS"]}], {"XU100.IS": close})["kucuk"]
    assert "points" not in other


def test_martial_law_declared_after_the_close_is_measured_from_that_close(client):
    rows = client.get("/api/world-events/details/effects").json()["effects"]["martial-law-declared-in-south-korea-2024"]
    assert {r["symbol"]: r["base"] for r in rows}["^KS11"] == "2024-12-03"  # 22.28 Seul: borsa 15.30'da kapanmıştı
