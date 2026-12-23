"""G-940: yerel kayıt katmanı. Değişen kayıtlar bulunur, buluttan gelenler uygulanır; ağ yoktur."""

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
    return pending_changes().changes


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
    waiting = pending_changes()
    assert [change.key for change in waiting.changes] == ["vela.tema"]
    assert waiting.too_large == [("ayar", "vela.risk")]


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
    assert (saved["anahtar"], saved["deger"], saved["surum"], saved["kaybeden"]) == ("Benim", ["TSLA"], 9, "bulut")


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


def test_page_sends_only_changed_settings_and_cannot_overwrite_an_incoming_one(client):
    client.put(URL, json={"ayarlar": {"vela.tema": "acik", "vela.dil": "tr"}}, headers=OWN)
    sync_all()
    apply_remote([RemoteRecord("ayar", "vela.tema", "koyu", False, 2)])
    client.put(URL, json={"degisen": {"vela.risk": "1", "vela.dil": None, "baska": "x"}}, headers=OWN)
    assert client.get(URL).json() == {"ayarlar": {"vela.tema": "koyu", "vela.risk": "1"}}
    assert changes() == [Change("ayar", "vela.risk", "1", False, 0), Change("ayar", "vela.dil", None, True, 1)]


def test_lost_records_are_asked_back_and_never_deleted_from_the_cloud():
    save_drawings("AAPL", [LINE])
    save_drawings("MSFT", [LINE])
    sync_all(version=3)
    Path(os.environ["VELA_CIZIM_DOSYASI"]).unlink()
    save_drawings("NVDA", [LINE])  # dosya tek kayıtla yeniden oluşur
    waiting = pending_changes()
    assert waiting.changes == [Change("cizim", "NVDA", [LINE], False, 0)]
    assert waiting.lost == [("cizim", "AAPL"), ("cizim", "MSFT")]
    apply_remote([RemoteRecord("cizim", "AAPL", [LINE], False, 3)])  # aynı sürüm yeniden istenir
    assert load_drawings("AAPL") == [LINE] and pending_changes().lost == [("cizim", "MSFT")]


def test_recreated_list_is_no_longer_deleted():
    fill()
    sync_all()
    delete_watchlist("Benim")
    save_watchlist("Benim", ["NVDA"])
    assert changes() == [Change("liste", "Benim", ["NVDA"], False, 1)]


def test_first_sync_takes_the_cloud_value_and_saves_the_local_one():
    write_settings({"vela.dil": "en"})  # yeni bilgisayarın ilk açılışında kendiliğinden yazılır
    apply_remote([RemoteRecord("ayar", "vela.dil", "tr", False, 4)])
    assert read_settings() == {"vela.dil": "tr"} and changes() == []
    saved = json.loads(records.conflicts_path().read_text(encoding="utf-8"))
    assert (saved["kaybeden"], saved["deger"]) == ("bilgisayar", "en")


def test_malformed_drawing_waits_without_stopping_the_others():
    bad = {**LINE, "type": ["a"]}
    result = apply_remote([RemoteRecord("cizim", "X", [bad], False, 1), RemoteRecord("ayar", "vela.tema", "acik", False, 2)])
    assert result["bekleyen"] == [("cizim", "X")] and result["uygulanan"] == [("ayar", "vela.tema")]


def test_late_confirmation_does_not_hide_a_newer_cloud_version():
    fill()
    sync_all()
    write_settings({"vela.tema": "koyu"})
    [sent] = changes()
    apply_remote([RemoteRecord("ayar", "vela.tema", "sistem", False, 9)])
    mark_synced([(sent, 8)])
    assert changes() == [Change("ayar", "vela.tema", "koyu", False, 9)]


def test_local_edit_waits_while_an_unreadable_cloud_version_exists():
    fill()
    sync_all()
    apply_remote([RemoteRecord("cizim", "AAPL", [{**LINE, "type": "yeni-tur"}], False, 2)])
    save_drawings("AAPL", [{**LINE, "color": "#ff0000"}])
    assert changes() == []


def test_conflict_log_keeps_line_separators_inside_values():
    fill()
    sync_all()
    for number, text in enumerate(("a\u2028b", "c"), start=2):
        write_settings({"vela.tema": f"yerel{number}"})
        apply_remote([RemoteRecord("ayar", "vela.tema", text, False, number)])
    lines = records.conflicts_path().read_text(encoding="utf-8").rstrip("\n").split("\n")
    assert [json.loads(line)["deger"] for line in lines] == ["a\u2028b", "c"]


def test_symbols_unknown_to_this_computer_stay_in_the_list():
    apply_remote([RemoteRecord("liste", "Benim", ["AAPL", "YENI.XX"], False, 1)])
    save_watchlist("Benim", ["AAPL", "MSFT"])
    assert load_watchlists()["Benim"] == ["AAPL", "MSFT", "YENI.XX"]


@pytest.mark.parametrize("synced", [True, False])  # silme buluta ulaştıktan sonra / ulaşmadan önce geri yükleme
def test_restored_record_that_is_lost_later_is_not_deleted_from_the_cloud(synced):
    path = Path(os.environ["VELA_CIZIM_DOSYASI"])
    save_drawings("AAPL", [LINE])
    save_drawings("MSFT", [LINE])
    sync_all()
    backup = path.read_text(encoding="utf-8")
    save_drawings("AAPL", [])
    if synced:
        sync_all(version=2)
    path.write_text(backup, encoding="utf-8")  # yedekten geri yükleme dosyayı doğrudan yazar
    sync_all(version=3)
    path.unlink()
    waiting = pending_changes()
    assert waiting.changes == [] and ("cizim", "AAPL") in waiting.lost


@pytest.mark.parametrize("damage", ["", "{bozuk", None])
def test_partial_save_is_refused_when_the_settings_file_is_unreadable(client, damage):
    path = Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"])
    if damage is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(damage, encoding="utf-8")
    answer = client.put(URL, json={"degisen": {"vela.tema": "acik"}}, headers=OWN).json()
    assert answer == {"ayarlar": {}, "eksik": True}
    assert (path.read_text(encoding="utf-8") if path.exists() else None) == damage


def test_history_favorite_lists_stay_on_this_computer():
    """G-1261: listeler deneme numarası tutar; numaralar başka bilgisayarda başka kayıtlarındır."""
    write_settings({"vela.gecmis.listeler": '[{"name":"","items":["atolye-7"]}]'})
    assert changes() == []
