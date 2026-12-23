"""Kendi göstergelerin eşitlenmesi (G-982): gelen kod kullanıcı eklemeden çalışan klasöre yazılmaz."""

import json

import pytest
from fastapi.testclient import TestClient
from gecici_postgres import server  # noqa: F401 (fixture)
from test_esitleme_motoru import MEHMET, Computer, cloud  # noqa: F401 (cloud: fixture)

from vela.sync import records
from vela.sync.engine import Result
from vela.sync.records import RemoteRecord, apply_remote, decide, incoming, pending_changes
from vela.sync.service import SyncService
from vela.ui import saved_indicators as saved
from vela.web.app import create_app
from vela.web.custom_indicators_api import custom_definitions


def code(value=1, name="Kanal"):
    return f'@gosterge(ad="{name}")\ndef kanal(f, g, p):\n    return f.close * {value}\n'


@pytest.fixture
def pair(cloud, tmp_path):  # noqa: F811
    """Aynı hesaba bağlı iki bilgisayar; birincide bir gösterge var, ikincide onay bekliyor."""
    one, two = Computer(tmp_path / "bir"), Computer(tmp_path / "iki")
    with one.active():
        saved.save_indicator(code())
        one.login()
        one.link()
    with two.active():
        two.login()
        two.link()
    return one, two


def here():
    return {item["file"]: saved.load_indicator(item["file"])["code"] for item in saved.list_indicators()}


def answer(computer, accept):
    [item] = incoming()
    return computer.engine.decide(item.kind, item.key, item.version, accept, Result())


def conflicts():
    path = records.conflicts_path()
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_incoming_code_cannot_run_before_it_is_added(pair):
    with pair[1].active():
        assert here() == {} and custom_definitions() == []
        [item] = incoming()
        assert (item.key, item.name, item.code, item.current) == ("kanal", "Kanal", code(), None)
        assert answer(pair[1], True).alinan == [("gosterge", "kanal")]
        assert here() == {"kanal": code()} and incoming() == [] and pending_changes().changes == []


def test_changed_code_waits_and_the_old_one_keeps_working(pair):
    one, two = pair
    with two.active():
        answer(two, True)
    with one.active():
        saved.save_indicator(code(2), overwrite=True)
        one.sync()
    with two.active():
        two.sync()
        assert here() == {"kanal": code()} and incoming()[0].current == code()
        answer(two, True)
        assert here() == {"kanal": code(2)}
        assert [(row["kaybeden"], row["deger"]) for row in conflicts()] == [("bilgisayar", {"kod": code()})]


def test_refused_code_is_not_asked_again_and_stays_in_the_account(pair):
    one, two = pair
    with two.active():
        assert answer(two, False).alinan == []
        two.sync()
        assert here() == {} and incoming() == [] and pending_changes().changes == [] and pending_changes().lost == []
    with one.active():
        one.sync()
        assert here() == {"kanal": code()}
        saved.save_indicator(code(3), overwrite=True)
        one.sync()
    with two.active():
        two.sync()
        assert incoming()[0].code == code(3)  # yeni sürüm yeniden sorulur


def test_refusing_a_change_keeps_the_unchanged_local_code_without_sending_it_back(pair):
    one, two = pair
    with two.active():
        answer(two, True)
    with one.active():
        saved.save_indicator(code(2), overwrite=True)
        one.sync()
    with two.active():
        two.sync()
        assert answer(two, False).gonderilen == 0 and here() == {"kanal": code()}
    with one.active():
        one.sync()
        assert here() == {"kanal": code(2)} and incoming() == []


def test_edits_on_both_sides_wait_for_the_choice(pair):
    one, two = pair
    with two.active():
        answer(two, True)
    for computer, value in ((one, 2), (two, 3)):
        with computer.active():
            saved.save_indicator(code(value), overwrite=True)
            computer.sync()
    with two.active():
        assert here() == {"kanal": code(3)} and pending_changes().changes == []  # seçmeden gönderilmez
        assert answer(two, False).gonderilen == 1
        assert [row["kaybeden"] for row in conflicts()] == ["bulut"]
    with one.active():
        one.sync()
        assert here() == {"kanal": code(2)} and incoming()[0].code == code(3)


def test_deletion_arrives_without_a_question_and_the_text_is_kept(pair):
    one, two = pair
    with two.active():
        answer(two, True)
    with one.active():
        saved.delete_indicator("kanal")
        one.sync()
    with two.active():
        two.sync()
        assert here() == {} and conflicts()[-1]["deger"] == {"kod": code()}


def test_waiting_code_disappears_when_it_is_deleted_elsewhere(pair):
    one, two = pair
    with one.active():
        saved.delete_indicator("kanal")
        one.sync()
    with two.active():
        two.sync()
        assert incoming() == [] and here() == {}


def test_lost_folder_comes_back_without_a_question(pair):
    with pair[0].active():
        (saved._folder() / "kanal.py").unlink()  # programın dışında silinmiş
        pair[0].sync()
        assert here() == {"kanal": code()} and incoming() == []


def test_decision_about_an_older_version_does_nothing(pair):
    with pair[1].active():
        [item] = incoming()
        apply_remote([RemoteRecord("gosterge", "kanal", {"kod": code(9)}, False, item.version + 1)])
        assert decide(item.kind, item.key, item.version, True) == [] and here() == {}
        assert incoming()[0].code == code(9)


@pytest.mark.parametrize("key, value", [
    ("../kacak", {"kod": code()}), ("kanal\n", {"kod": code()}), ("kanal", {"kod": "x" + ".a" * 20_000}),
    ("kanal", {"kod": "-" * 49_000 + "1"}), ("kanal", {"kod": f'@gosterge(ad="K", seviyeler=[{"9" * 401}])\ndef k(f, g, p): return f'}),
    ("kanal", {"kod": "import os\n" + code()}), ("kanal", {"kod": "x = 1"}),
    ("kanal", {"kod": code() + "#" * saved.MAX_CODE}), ("kanal", {"kod": 5}), ("kanal", code()), ("kanal", {"kod": code(), "b": 1})])
def test_unacceptable_code_is_neither_written_nor_offered(key, value):
    result = apply_remote([RemoteRecord("gosterge", key, value, False, 1)])
    assert result["bekleyen"] == [("gosterge", key)] and incoming() == [] and here() == {}
    assert decide("gosterge", key, 1, True) == [] and here() == {}


def test_file_in_another_encoding_does_not_stop_the_others_and_is_not_overwritten():
    saved.save_indicator(code())
    bad = saved._folder() / "eski.py"
    bad.write_bytes("# ığş".encode("cp1254"))
    assert [change.key for change in pending_changes().changes] == ["kanal"]
    assert records.local_counts()["gosterge"] == 1
    apply_remote([RemoteRecord("gosterge", "eski", {"kod": code(2, "Eski")}, False, 1)])
    decide("gosterge", "eski", 1, True)
    assert here()["eski"] == code(2, "Eski") and bad.with_suffix(".py.bozuk").read_bytes() == "# ığş".encode("cp1254")


def test_code_deleted_here_while_a_newer_one_waits_can_still_be_added(pair):
    one, two = pair
    with two.active():
        answer(two, True)
    with one.active():
        saved.save_indicator(code(2), overwrite=True)
        one.sync()
    with two.active():
        two.sync()
        saved.delete_indicator("kanal")
        two.sync()
        answer(two, True)
        assert here() == {"kanal": code(2)}
    with one.active():
        one.sync()
        assert here() == {"kanal": code(2)}


def test_other_files_in_the_folder_are_left_alone():
    saved.save_indicator(code())
    (saved._folder() / "Notlar.txt").write_text("not", encoding="utf-8")
    saved.store_synced({})
    assert [path.name for path in saved._folder().iterdir()] == ["Notlar.txt"]


def test_another_account_does_not_see_the_waiting_code(pair):
    with pair[1].active():
        service = SyncService(pair[1].account, pair[1].backup)
        assert [item["ad"] for item in service.state()["onay"]] == ["Kanal"]
        pair[1].login(MEHMET)
        assert service.state()["onay"] == [] and service.code("gosterge", "kanal") is None
        service.decide("gosterge", "kanal", incoming()[0].version, True)
        assert here() == {}


def test_page_endpoints(pair, tmp_path):
    with pair[1].active():
        page = TestClient(create_app(store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"),
                          base_url="http://127.0.0.1:8000")
        own = {"Origin": "http://127.0.0.1:8000"}
        page.post("/api/hesap/giris", json={"eposta": "ayse@example.com", "sifre": "s"}, headers=own)
        [item] = page.post("/api/hesap/esitle", json={}, headers=own).json()["onay"]
        assert item["ad"] == "Kanal" and item["degisti"] is False
        where = {"tur": "gosterge", "anahtar": "kanal"}
        assert page.get("/api/hesap/gelen", params=where).json() == {"surum": item["surum"], "kod": code(), "simdiki": None}
        body = {**where, "surum": item["surum"], "ekle": True, "gorulen": 0}
        assert page.post("/api/hesap/gelen", json=body, headers={"Origin": "https://kotu.example"}).status_code == 403
        assert here() == {}
        assert page.post("/api/hesap/gelen", json=body, headers=own).json()["gelen"] == [["gosterge", "kanal"]]
        assert here() == {"kanal": code()}
        assert page.get("/api/hesap/gelen", params=where).status_code == 404
