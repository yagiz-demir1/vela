"""G-923: yerel kayıt katmanı. Değişen kayıtlar bulunur, buluttan gelenler uygulanır; ağ yoktur."""

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vela.sync import records
from vela.sync.records import Change, RemoteRecord, apply_remote, mark_synced, pending_changes
from vela.ui.drawings import load_drawings, save_drawings
from vela.ui.watchlists import delete_watchlist, load_watchlists, save_watchlist
from vela.web.app import create_app
from vela.web.ui_settings_api import read_settings, write_settings

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
URL = "/api/arayuz-ayarlari"
LINE = {"id": "a1", "type": "yatay", "color": "#2962ff", "points": [{"time": 1_700_000_000, "price": 10.0}]}


def changes():
    return pending_changes()[0]


def sync_all(version=1):
    mark_synced([(change, version) for change in changes()])


def fill():
    write_settings({"vela.tema": "acik"})
    save_watchlist("Benim", ["AAPL", "MSFT"])
    save_drawings("AAPL", [LINE])


def test_existing_files_become_records():
    fill()
    assert changes() == [
        Change("ayar", "vela.tema", "acik", False, 0),
        Change("liste", "Benim", ["AAPL", "MSFT"], False, 0),
        Change("cizim", "AAPL", [LINE], False, 0),
    ]
    # Mevcut veri olduğu gibi kalır.
    assert read_settings() == {"vela.tema": "acik"} and load_drawings("AAPL") == [LINE]


def test_only_the_changed_record_waits_after_a_sync():
    fill()
    sync_all(version=4)
    assert changes() == []
    save_watchlist("Benim", ["AAPL"])
    assert changes() == [Change("liste", "Benim", ["AAPL"], False, 4)]


def test_offline_changes_survive_a_restart_because_they_are_read_from_the_files():
    fill()
    sync_all()
    write_settings({"vela.tema": "koyu"})
    save_drawings("MSFT", [LINE])
    waiting = changes()
    assert [(change.kind, change.key) for change in waiting] == [("ayar", "vela.tema"), ("cizim", "MSFT")]
    assert changes() == waiting  # okumak kuyruğu boşaltmaz


def test_change_made_while_sending_stays_pending():
    fill()
    sent = changes()
    write_settings({"vela.tema": "koyu"})
    mark_synced([(change, 1) for change in sent])
    assert changes() == [Change("ayar", "vela.tema", "koyu", False, 1)]


def test_deleted_record_is_reported_once_as_deleted():
    fill()
    sync_all(version=2)
    delete_watchlist("Benim")
    assert changes() == [Change("liste", "Benim", None, True, 2)]
    sync_all(version=3)
    assert changes() == []


@pytest.mark.parametrize("damage", [lambda path: path.unlink(), lambda path: path.write_text("{bozuk", encoding="utf-8")])
def test_missing_or_broken_file_is_not_a_deletion(damage):
    fill()
    sync_all()
    damage(Path(os.environ["VELA_IZLEME_DOSYASI"]))
    assert changes() == []


def test_computer_specific_settings_and_code_drafts_are_not_synced():
    write_settings({key: "x" for key in records.LOCAL_SETTINGS})
    assert changes() == []
    apply_remote([RemoteRecord("ayar", "vela.strateji.kod", "kod", False, 1)])
    assert read_settings()["vela.strateji.kod"] == "x"


def test_too_large_record_is_named_and_not_sent():
    write_settings({"vela.risk": "x" * (records.MAX_RECORD_BYTES + 1), "vela.tema": "acik"})
    waiting, too_large = pending_changes()
    assert [change.key for change in waiting] == ["vela.tema"]
    assert too_large == [("ayar", "vela.risk")]


def test_remote_records_are_written_on_an_empty_computer():
    result = apply_remote([
        RemoteRecord("ayar", "vela.tema", "acik", False, 5),
        RemoteRecord("liste", "Benim", ["AAPL"], False, 6),
        RemoteRecord("cizim", "AAPL", [LINE], False, 7),
    ])
    assert result == {"uygulanan": [("ayar", "vela.tema"), ("liste", "Benim"), ("cizim", "AAPL")],
                      "cakisan": [], "bekleyen": []}
    assert read_settings() == {"vela.tema": "acik"}
    assert load_watchlists()["Benim"] == ["AAPL"] and load_drawings("AAPL") == [LINE]
    assert changes() == []  # gelen kayıt geri gönderilmez


def test_remote_update_and_deletion_touch_only_their_own_record():
    fill()
    save_watchlist("Öbür", ["NVDA"])
    sync_all()
    apply_remote([RemoteRecord("liste", "Benim", None, True, 2), RemoteRecord("ayar", "vela.tema", "koyu", False, 3)])
    lists = load_watchlists()
    assert "Benim" not in lists and lists["Öbür"] == ["NVDA"]
    assert read_settings() == {"vela.tema": "koyu"}
    assert changes() == []


def test_conflict_keeps_the_local_value_and_saves_the_other_one():
    fill()
    sync_all()
    save_watchlist("Benim", ["NVDA"])
    result = apply_remote([RemoteRecord("liste", "Benim", ["TSLA"], False, 9)])
    assert result["cakisan"] == [("liste", "Benim")] and result["uygulanan"] == []
    assert load_watchlists()["Benim"] == ["NVDA"]
    assert changes() == [Change("liste", "Benim", ["NVDA"], False, 9)]  # buluta son yazan bu bilgisayar olur
    [line] = records.conflicts_path().read_text(encoding="utf-8").splitlines()
    saved = json.loads(line)
    assert (saved["anahtar"], saved["deger"], saved["surum"]) == ("Benim", ["TSLA"], 9)


def test_edit_wins_over_a_remote_deletion_and_local_deletion_over_a_remote_edit():
    fill()
    sync_all()
    write_settings({"vela.tema": "koyu"})
    delete_watchlist("Benim")
    apply_remote([RemoteRecord("ayar", "vela.tema", None, True, 2), RemoteRecord("liste", "Benim", ["TSLA"], False, 3)])
    assert changes() == [Change("ayar", "vela.tema", "koyu", False, 2), Change("liste", "Benim", None, True, 3)]


def test_same_change_on_both_sides_is_not_a_conflict():
    fill()
    sync_all()
    write_settings({"vela.tema": "koyu"})
    result = apply_remote([RemoteRecord("ayar", "vela.tema", "koyu", False, 2)])
    assert result["cakisan"] == [] and changes() == []


def test_old_or_repeated_remote_record_changes_nothing():
    fill()
    sync_all(version=5)
    assert apply_remote([RemoteRecord("ayar", "vela.tema", "koyu", False, 5)])["uygulanan"] == []
    assert read_settings() == {"vela.tema": "acik"}


def test_records_this_version_cannot_apply_wait_and_are_tried_again(monkeypatch):
    newer = {**LINE, "type": "yeni-tur"}
    result = apply_remote([RemoteRecord("cizim", "AAPL", [newer], False, 1), RemoteRecord("not", "n1", "x", False, 2),
                           RemoteRecord("ayar", "vela.tema", "acik", False, 3)])
    assert result["bekleyen"] == [("cizim", "AAPL"), ("not", "n1")]
    assert read_settings() == {"vela.tema": "acik"} and load_drawings("AAPL") == []
    # Program güncellenince tür tanınır; bulut kaydı yeniden göndermese de uygulanır.
    monkeypatch.setitem(__import__("vela.ui.drawings", fromlist=["x"]).POINT_COUNTS, "yeni-tur", 1)
    assert apply_remote([])["uygulanan"] == [("cizim", "AAPL")]
    assert load_drawings("AAPL") == [newer]


def test_broken_local_file_is_left_alone_and_the_record_waits():
    path = Path(os.environ["VELA_CIZIM_DOSYASI"])
    path.write_text("{bozuk", encoding="utf-8")
    assert apply_remote([RemoteRecord("cizim", "AAPL", [LINE], False, 1)])["bekleyen"] == [("cizim", "AAPL")]
    assert path.read_text(encoding="utf-8") == "{bozuk"
    path.unlink()
    apply_remote([])
    assert load_drawings("AAPL") == [LINE]


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"), base_url=BASE)


def test_open_page_cannot_overwrite_an_incoming_setting(client):
    client.put(URL, json={"ayarlar": {"vela.tema": "acik", "vela.dil": "tr"}}, headers=OWN)
    sync_all()
    apply_remote([RemoteRecord("ayar", "vela.tema", "koyu", False, 2), RemoteRecord("ayar", "vela.dil", None, True, 3)])
    # Eski sayfa bütün ayarlarını eski değerlerle yeniden yazar.
    client.put(URL, json={"ayarlar": {"vela.tema": "acik", "vela.dil": "tr", "vela.risk": "1"}}, headers=OWN)
    assert read_settings() == {"vela.tema": "koyu", "vela.risk": "1"}
    answer = client.get(URL).json()
    assert answer["gelen"] == {"vela.tema": "koyu", "vela.dil": None}
    # Değerleri alan sayfa numarayı geri gönderir; bundan sonra yine sayfadaki değer geçerlidir.
    client.put(URL, json={"ayarlar": {"vela.tema": "acik"}, "gelen_no": answer["gelen_no"]}, headers=OWN)
    assert read_settings() == {"vela.tema": "acik"}
    assert "gelen" not in client.get(URL).json()
