"""Kayıtlı stratejilerin eşitlenmesi (G-982): gelen kod onay bekler; alarm ve takip onaysız kodu çalıştırmaz."""

from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from gecici_postgres import server  # noqa: F401 (fixture)
from test_esitleme_motoru import Computer, cloud  # noqa: F401 (cloud: fixture)

from vela.sync.engine import Result
from vela.sync.records import RemoteRecord, apply_remote, clear_local, incoming, pending_changes
from vela.ui import alarms
from vela.ui import saved_strategies as saved
from vela.web.app import create_app

OWN = {"Origin": "http://127.0.0.1:8000"}
DISCOVERY = "# Keşif listesi: DAX 40 | SAP.DE, BMW.DE\n"


def code(value=1):
    return DISCOVERY + f'@strateji(ad="Kırılım")\ndef k(f, g, p):\n    return f.close > {value}, f.close < {value}\n'


@pytest.fixture
def pair(cloud, tmp_path):  # noqa: F811
    one, two = Computer(tmp_path / "bir"), Computer(tmp_path / "iki")
    with one.active():
        saved.save_strategy(code())
        alarms.add_alarm({"symbol": "SAP.DE", "kind": "strateji", "strategy": "kirilim", "strategy_name": "Kırılım"})
        one.login()
        one.link()
    with two.active():
        two.login()
        two.link()
    return one, two


def answer(computer, accept):
    [item] = incoming()
    return computer.engine.decide(item.kind, item.key, item.version, accept, Result())


def codes():
    return {item["file"]: saved.load_strategy(item["file"])["code"] for item in saved.list_strategies()}


def check_alarms(tmp_path):
    table = pd.DataFrame({name: 100.0 for name in ("open", "high", "low", "close", "volume")},
                         index=pd.bdate_range("2026-11-02", "2026-12-04", name="date"))
    app = create_app(source=lambda ticker, start, end: table, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    return TestClient(app, base_url=OWN["Origin"]).post("/api/alarms/check", headers=OWN).json()


def test_strategy_waits_and_its_alarm_says_why_until_it_is_added(pair, tmp_path):
    with pair[1].active():
        assert codes() == {} and [(item.kind, item.name) for item in incoming()] == [("strateji", "Kırılım")]
        assert check_alarms(tmp_path)["errors"] == {"SAP.DE": "strateji bu bilgisayarda yok: Kırılım"}
        assert answer(pair[1], True).alinan == [("strateji", "kirilim")]
        assert codes() == {"kirilim": code()} and saved.load_strategy("kirilim")["discovery"] == ["SAP.DE", "BMW.DE"]
        assert check_alarms(tmp_path)["errors"] == {} and pending_changes().changes == []


def test_change_and_deletion_travel(pair):
    one, two = pair
    with two.active():
        answer(two, True)
        saved.save_strategy(code(2), overwrite=True)
        two.sync()
    with one.active():
        one.sync()
        assert codes() == {"kirilim": code()} and incoming()[0].current == code()  # onaya kadar eskisi çalışır
        answer(one, True)
        saved.delete_strategy("kirilim")
        one.sync()
    with two.active():
        two.sync()
        assert codes() == {}


def test_formula_cards_are_not_synced_and_not_touched():
    saved.save_strategy(code())
    card = saved._folder() / "kart.json"
    card.write_text("{}", encoding="utf-8")
    assert [change.key for change in pending_changes().changes] == ["kirilim"]
    saved.store_synced({})
    assert codes() == {} and card.exists()


@pytest.mark.parametrize("text", ["import os\n" + code(), "def k(f, g, p):\n    return 1\n", "x" + ".a" * 20_000])
def test_unacceptable_strategy_is_neither_written_nor_offered(text):
    apply_remote([RemoteRecord("strateji", "kirilim", {"kod": text}, False, 1)])
    assert codes() == {} and incoming() == []


def test_alarm_does_not_ring_for_the_days_its_strategy_was_missing():
    alarm = alarms.add_alarm({"symbol": "SAP.DE", "kind": "strateji", "strategy": "kirilim", "strategy_name": "Kırılım"})
    alarms.record_check(alarm["id"], "2026-01-05", [])
    saved.store_synced({"kirilim": {"kod": code()}})
    assert alarms.list_alarms()[0]["last_checked"] == (date.today() - timedelta(days=1)).isoformat()


def test_changed_code_keeps_the_days_the_alarm_has_not_checked_yet():
    saved.save_strategy(code())
    alarm = alarms.add_alarm({"symbol": "SAP.DE", "kind": "strateji", "strategy": "kirilim", "strategy_name": "Kırılım"})
    alarms.record_check(alarm["id"], "2026-01-05", [])
    saved.store_synced({"kirilim": {"kod": code(2)}})
    assert alarms.list_alarms()[0]["last_checked"] == "2026-01-05"


def test_code_other_computers_would_refuse_is_reported_and_kept():
    saved.save_strategy(code())
    (saved._folder() / "eski.py").write_text("def k(f, g, p):\n    return 1\n", encoding="utf-8")
    pending = pending_changes()
    assert [change.key for change in pending.changes] == ["kirilim"] and pending.unusable == [("strateji", "eski")]
    assert clear_local() == [("strateji", "kirilim")]
    assert list(codes()) == ["eski"]
