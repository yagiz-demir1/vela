"""Alarmların hesapla eşitlenmesi (G-982): iki bilgisayar, sahte Supabase sunucusu ve gerçek veritabanı kuralları."""

import json
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from gecici_postgres import server  # noqa: F401 (fixture)
from test_esitleme_motoru import Computer, cloud  # noqa: F401 (cloud: fixture)

from vela.sync import records
from vela.sync.engine import Engine
from vela.sync.records import RemoteRecord, apply_remote, pending_changes
from vela.sync.service import SyncService
from vela.ui import alarms
from vela.web.app import create_app

PRICE = {"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 110, "note": "direnç"}
RULE = {"symbol": "MSFT", "kind": "kosul", "formula": "rsi(close, 14) < 30", "repeat": "bir_kez"}
CODE = {"symbol": "NVDA", "kind": "strateji", "strategy": "kirilim", "strategy_name": "Kırılım"}
LONG_AGO = datetime(2020, 1, 2)
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()
TODAY = date.today().isoformat()


@pytest.fixture
def pair(cloud, tmp_path):  # noqa: F811
    """Aynı hesaba bağlı iki bilgisayar; üç alarm birincide kuruldu."""
    one, two = Computer(tmp_path / "bir"), Computer(tmp_path / "iki")
    with one.active():
        for spec in (PRICE, RULE, CODE):
            alarms.add_alarm(spec, now=LONG_AGO)
        one.login()
        one.link()
    with two.active():
        two.login()
        two.link()
    return one, two


def shared():
    return [{name: alarm.get(name) for name in ("uid", *alarms.SYNCED)} for alarm in alarms.list_alarms()]


def by_symbol(symbol):
    return next(alarm for alarm in alarms.list_alarms() if alarm["symbol"] == symbol)


def both(pair, action):
    result = []
    for computer in pair:
        with computer.active():
            result.append(action())
    return result


def test_alarms_arrive_on_the_second_computer(pair):
    one, two = both(pair, shared)
    assert len(one) == 3 and sorted(one, key=lambda a: a["uid"]) == sorted(two, key=lambda a: a["uid"])


def test_arrived_alarm_does_not_ring_for_the_past(pair):
    """2020'den beri yüzlerce geçiş var; yeni bilgisayarda hiçbiri olay olmaz, bugünden sonraki olur."""
    days = pd.date_range(end=pd.Timestamp(date.today()) + pd.Timedelta(days=1), periods=400, freq="D")
    prices = pd.DataFrame({"close": [100.0, 120.0] * 200}, index=days)
    with pair[1].active():
        alarm = by_symbol("AAPL")
        assert alarm["last_checked"] == YESTERDAY and alarms.list_events() == []
        rings = alarms.trigger_dates(alarm, prices)
        assert len(rings) == 1 and rings[0] > YESTERDAY


def test_checks_and_events_stay_on_their_own_computer(pair):
    one, two = pair
    with one.active():
        alarms.record_check(by_symbol("AAPL")["id"], "2026-12-22", ["2026-12-22"])
        assert pending_changes().changes == []
        one.sync()
    with two.active():
        two.sync()
        assert by_symbol("AAPL")["last_checked"] == YESTERDAY and alarms.list_events() == []


def test_turning_off_and_deleting_travel_and_keep_local_details(pair):
    one, two = pair
    with two.active():
        numbers = {alarm["symbol"]: alarm["id"] for alarm in alarms.list_alarms()}
        alarms.record_check(numbers["AAPL"], TODAY, [TODAY])  # sabit gün yazılırsa test ertesi gün düşer
    with one.active():  # internet yokken yapılmış gibi: sonraki turda gider
        alarms.set_active(by_symbol("AAPL")["id"], False)
        alarms.delete_alarm(by_symbol("MSFT")["id"])
        one.sync()
    with two.active():
        two.sync()
        assert {alarm["symbol"]: alarm["id"] for alarm in alarms.list_alarms()} == \
            {"AAPL": numbers["AAPL"], "NVDA": numbers["NVDA"]}
        alarm = by_symbol("AAPL")
        assert alarm["active"] is False and alarm["last_checked"] == TODAY and len(alarms.list_events()) == 1


def test_one_time_alarm_that_rang_is_closed_everywhere(pair):
    one, two = pair
    with one.active():
        alarms.record_check(by_symbol("MSFT")["id"], "2026-12-22", ["2026-12-22"])
        one.sync()
    with two.active():
        two.sync()
        assert by_symbol("MSFT")["active"] is False


def test_alarm_turned_on_again_elsewhere_does_not_ring_for_the_days_it_was_off(pair):
    one, two = pair
    with two.active():
        alarms.record_check(by_symbol("MSFT")["id"], "2026-12-09", [])
    for active in (False, True):
        with one.active():
            alarms.set_active(by_symbol("MSFT")["id"], active)
            one.sync()
        with two.active():
            two.sync()
    with two.active():
        alarm = by_symbol("MSFT")
        assert alarm["active"] is True and alarm["last_checked"] == max("2026-12-09", YESTERDAY)


def test_deleted_alarm_stays_deleted_even_if_it_rang_elsewhere_first(pair):
    """Tek seferlik alarm öbür bilgisayarda çalıp kendiliğinden kapandı: bu bir düzenleme değildir, silmeyi yenmez."""
    one, two = pair
    with one.active():
        alarms.delete_alarm(by_symbol("MSFT")["id"])
        one.sync()
    with two.active():
        alarms.record_check(by_symbol("MSFT")["id"], "2026-12-22", ["2026-12-22"])
        assert two.sync().cakisan == [] and len(alarms.list_alarms()) == 2
    with one.active():
        one.sync()
        assert len(alarms.list_alarms()) == 2


def test_taking_the_account_hides_what_rang_for_the_previous_person(pair, tmp_path):
    three = Computer(tmp_path / "uc")
    with three.active():
        alarms.add_alarm({**PRICE, "symbol": "BMW.DE"})
        alarms.record_check(1, "2026-12-22", ["2026-12-22"])
        three.login()
        three.link("hesaptaki")
        assert alarms.list_events() == [] and alarms.unseen_count() == 0 and len(alarms.list_alarms()) == 3


def test_alarms_added_on_both_computers_keep_separate_numbers(pair):
    one, two = pair
    for computer, symbol in ((one, "SAP.DE"), (two, "BMW.DE"), (one, None), (two, None)):
        with computer.active():
            if symbol:
                alarms.add_alarm({**PRICE, "symbol": symbol})
            computer.sync()
    for found in both(pair, alarms.list_alarms):
        assert len(found) == 5 == len({alarm["id"] for alarm in found}) == len({alarm["uid"] for alarm in found})


@pytest.mark.parametrize("damage", [lambda path: path.unlink(), lambda path: path.write_text("{bozuk", encoding="utf-8")])
def test_lost_file_deletes_nothing_in_the_account(pair, damage):
    one, two = pair
    with one.active():
        damage(alarms.alarms_path())
        one.sync()
    with two.active():
        two.sync()
        assert len(alarms.list_alarms()) == 3


def test_missing_file_comes_back_from_the_account(pair):
    with pair[0].active():
        alarms.alarms_path().unlink()
        pair[0].sync()
        assert len(alarms.list_alarms()) == 3


def old_file(*specs):
    """G-982'den önce yazılmış dosya: alarmların kimliği yok."""
    for spec in specs:
        alarms.add_alarm(spec, now=LONG_AGO)
    data = json.loads(alarms.alarms_path().read_text(encoding="utf-8"))
    for alarm in data["alarms"]:
        del alarm["uid"]
    alarms.alarms_path().write_text(json.dumps(data), encoding="utf-8")


def test_old_alarms_from_the_same_backup_do_not_double(cloud, tmp_path):  # noqa: F811
    computers = [Computer(tmp_path / "bir"), Computer(tmp_path / "iki")]
    for computer in computers:
        with computer.active():
            old_file(PRICE, RULE)
            computer.login()
            computer.link()
            assert len(alarms.list_alarms()) == 2


def test_deleting_one_of_two_identical_old_alarms_leaves_the_other():
    old_file(PRICE, PRICE)
    first, second = alarms.list_alarms()
    assert first["uid"] != second["uid"]
    alarms.delete_alarm(first["id"])
    assert [alarm["uid"] for alarm in alarms.list_alarms()] == [second["uid"]]
    assert list(records.STORES["alarm"].read()) == [second["uid"]]


GOOD = {"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 110, "note": "", "repeat": "her_sefer",
        "active": True, "created_at": "2026-12-01T10:00:00"}


@pytest.mark.parametrize("change", [
    {"kind": "hacim"}, {"level": -1}, {"level": "nan"}, {"level": 10**400}, {"op": "x"}, {"active": 1}, {"created_at": "dün"},
    {"created_at": None}, {"note": "x" * 201}, {"yeni_alan": 1}, {"kind": "kosul", "formula": "yok(("}])
def test_alarm_this_version_does_not_understand_waits(change):
    result = apply_remote([RemoteRecord("alarm", "kotu", {**GOOD, **change}, False, 1),
                           RemoteRecord("alarm", "iyi", GOOD, False, 2)])
    assert result["bekleyen"] == [("alarm", "kotu")]
    assert [alarm["uid"] for alarm in alarms.list_alarms()] == ["iyi"] and pending_changes().changes == []


def test_old_strategy_alarm_without_a_name_is_accepted():
    value = {**GOOD, "kind": "strateji", "strategy": "kirilim"}
    del value["op"], value["level"]
    assert apply_remote([RemoteRecord("alarm", "eski", value, False, 1)])["uygulanan"] == [("alarm", "eski")]
    assert pending_changes().changes == []


def test_alarms_kept_waiting_by_an_older_version_appear_after_the_update(pair, monkeypatch):
    """Eski sürüm alarm türünü tanımaz ve bekletir; güncelleyip açınca, bulutta yeni bir şey olmasa da gelir."""
    one, two = pair
    with one.active():
        alarms.add_alarm({**PRICE, "symbol": "SAP.DE"})
        one.sync()
    with two.active():
        with monkeypatch.context() as patch:
            patch.delitem(records.STORES, "alarm")
            two.sync()
        assert len(alarms.list_alarms()) == 3
        assert Engine(two.account).sync().alinan and by_symbol("SAP.DE")


def test_strategy_alarm_without_its_code_stays_and_says_why(tmp_path):
    table = pd.DataFrame({name: 100.0 for name in ("open", "high", "low", "close", "volume")},
                         index=pd.bdate_range("2026-11-02", "2026-12-04", name="date"))
    app = create_app(source=lambda ticker, start, end: table, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    page = TestClient(app, base_url="http://127.0.0.1:8000")
    alarms.add_alarm(CODE)
    answer = page.post("/api/alarms/check", headers={"Origin": "http://127.0.0.1:8000"}).json()
    assert answer["errors"] == {"NVDA": "strateji bu bilgisayarda yok: Kırılım"} and len(alarms.list_alarms()) == 1


def test_first_link_asks_when_both_sides_have_alarms(pair, tmp_path):
    three = Computer(tmp_path / "uc")
    with three.active():
        alarms.add_alarm(PRICE)
        three.login()
        question = three.engine.choice_needed()
        assert question["buradaki"]["alarm"] == 1 and question["hesaptaki"]["alarm"] == 3
        three.link("hesaptaki")
        assert len(alarms.list_alarms()) == 3


def test_conflict_shows_the_alarm_by_its_description(pair, monkeypatch):
    with pair[0].active():
        uid = by_symbol("AAPL")["uid"]
        service = SyncService(pair[0].account, pair[0].backup)
        service.sync()
        service._conflicts = {("alarm", uid): None, ("liste", "Benim"): None}
        service._rejected = [("alarm", "yok", "kayitlar_toplam")]
        state = service.state()
    assert state["cakisan"] == [["alarm", "AAPL kapanışı 110 üstüne çıktı"], ["liste", "Benim"]]
    assert state["reddedilen"] == [["alarm", "yok", "kayitlar_toplam"]]


# ---------- Eşitleme durum dosyası (Fable 2. tur, 7. bulgu) ----------

@pytest.mark.parametrize("damage", [lambda text: text[:-9], lambda text: "[]", lambda text: ""])
def test_broken_state_file_does_not_lose_an_unsent_change(pair, damage):
    one, two = pair
    with one.active():
        alarms.set_active(by_symbol("AAPL")["id"], False)
        path = records._state_path()
        path.write_text(damage(path.read_text(encoding="utf-8")), encoding="utf-8")
        one.sync()  # hesap bağı durur, yeniden sorulmaz
        assert by_symbol("AAPL")["active"] is False
    with two.active():
        two.sync()
        assert by_symbol("AAPL")["active"] is False
