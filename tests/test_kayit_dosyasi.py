"""Okunamayan ya da bozuk kayıt dosyasının üzerine boş liste yazılmaz (G-1063)."""

import json
import os
import threading
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import deletions, user_file
from vela.ui import alarms, block_notes, drawings, watchlists
from vela.web.app import create_app

LINE = {"id": "a", "type": "yatay", "color": "#2962ff", "points": [{"time": 1, "price": 2.0}]}
PRICE = {"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 110}


def note(symbol):
    return block_notes.save(symbol, start="2024-04-15", end="2024-04-17", day="2024-04-17", sector=False, text="Not", other="",
                            sources=[{"title": "Haber", "url": "https://www.example.com/a"}])


# Dosya, iki kayıt ekleyen iş, bir kayıt daha ekleyen iş, kayıtları okuyan iş
STORES = {
    "alarm": ("VELA_ALARM_DOSYASI", lambda: [alarms.add_alarm(PRICE), alarms.add_alarm(PRICE)],
              lambda: alarms.add_alarm(PRICE), lambda: len(alarms.list_alarms())),
    "liste": ("VELA_IZLEME_DOSYASI", lambda: [watchlists.save_watchlist("Bir", ["AAPL"]),
                                              watchlists.save_watchlist("İki", ["NVDA"])],
              lambda: watchlists.change_watchlist("Üç", ["AAPL"], []),
              lambda: len(watchlists.load_watchlists()) - len(watchlists.BUILTIN)),
    "cizim": ("VELA_CIZIM_DOSYASI", lambda: [drawings.save_drawings("AAPL", [LINE]), drawings.save_drawings("NVDA", [LINE])],
              lambda: drawings.change_drawings("SAP.DE", [LINE], []),
              lambda: sum(len(drawings.load_drawings(s)) for s in ("AAPL", "NVDA", "SAP.DE"))),
    "blok-notu": ("VELA_BLOK_NOT_DOSYASI", lambda: [note("AAPL"), note("NVDA")], lambda: note("PLD"),
                  lambda: sum(len(block_notes.notes(s, sector=False)) for s in ("AAPL", "NVDA", "PLD"))),
    "silinen": ("VELA_SILINENLER_DOSYASI", lambda: deletions.update_deleted("liste", added=["Bir", "İki"]),
                lambda: deletions.update_deleted("cizim", added=["AAPL"]),
                lambda: len(deletions.deleted_keys("liste")) + len(deletions.deleted_keys("cizim"))),
}


@pytest.fixture(params=STORES)
def store(request, tmp_path, monkeypatch):
    variable, fill, add, count = STORES[request.param]
    path = tmp_path / "kayitlar.json"
    monkeypatch.setenv(variable, str(path))
    monkeypatch.setattr(user_file, "WAIT", 0)
    fill()
    assert count() == 2
    return path, add, count


def lock(monkeypatch, path: Path, times: int = 10**6) -> None:
    """Dosyayı başka program kilitlemiş gibi: `times` okuma PermissionError verir."""
    left = [times]

    def busy(real):
        def read(self, *args, **kwargs):
            if self == path and left[0] > 0:
                left[0] -= 1
                raise PermissionError(13, "kilitli")
            return real(self, *args, **kwargs)
        return read
    monkeypatch.setattr(Path, "read_bytes", busy(Path.read_bytes))
    monkeypatch.setattr(Path, "read_text", busy(Path.read_text))


def test_locked_file_refuses_the_change_and_keeps_the_records(store, monkeypatch):
    path, add, count = store
    before = path.read_bytes()
    with monkeypatch.context() as patch:
        lock(patch, path)
        with pytest.raises(user_file.FileBusy, match="kaydedilmedi"):
            add()
        assert count() == 0  # ekran boş gösterir, hata vermez
    assert path.read_bytes() == before and count() == 2


def test_short_lock_is_waited_out(store, monkeypatch):
    path, add, count = store
    with monkeypatch.context() as patch:
        lock(patch, path, times=2)
        add()
    assert count() == 3


@pytest.mark.parametrize("damage", [lambda b: b[:-5], lambda b: b"[1, 2]", lambda b: b"\xff\xfe\x00"])
def test_broken_file_is_copied_before_it_is_replaced(store, damage):
    path, add, count = store
    broken = damage(path.read_bytes())
    path.write_bytes(broken)
    assert count() == 0 and list(path.parent.glob("*.bozuk-*")) == []  # sadece bakmak kopya üretmez
    add()
    copies = list(path.parent.glob("kayitlar.bozuk-*.json"))
    assert [copy.read_bytes() for copy in copies] == [broken]
    assert count() == 1
    add()
    assert len(list(path.parent.glob("*.bozuk-*"))) == 1


def test_deleting_from_a_locked_list_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(user_file, "WAIT", 0)
    watchlists.save_watchlist("Bir", ["AAPL"])
    with monkeypatch.context() as patch:
        lock(patch, watchlists.lists_path())
        with pytest.raises(user_file.FileBusy):
            watchlists.delete_watchlist("Bir")
    assert "Bir" in watchlists.load_watchlists() and deletions.deleted_keys("liste") == set()


def test_alarms_added_at_the_same_time_are_all_kept():
    threads = [threading.Thread(target=alarms.add_alarm, args=(PRICE,)) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(a["id"] for a in alarms.list_alarms()) == list(range(1, 13))


# ---------- Sayfa ----------

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}


@pytest.fixture
def client(tmp_path):
    index = pd.bdate_range("2026-11-02", "2026-12-04", name="date")
    table = pd.DataFrame({c: 100.0 for c in ("open", "high", "low", "close", "volume")}, index=index)
    app = create_app(source=lambda ticker, start, end: table, store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite")
    return TestClient(app, base_url=BASE)


def test_page_gets_a_readable_reason_instead_of_losing_alarms(client, monkeypatch):
    monkeypatch.setattr(user_file, "WAIT", 0)
    assert client.post("/api/alarms", json=PRICE, headers=OWN).status_code == 200
    path = Path(os.environ["VELA_ALARM_DOSYASI"])
    with monkeypatch.context() as patch:
        lock(patch, path)
        answer = client.post("/api/alarms", json=PRICE, headers=OWN)
        assert answer.status_code == 503 and "biraz sonra yeniden dene" in answer.json()["detail"]
    assert len(json.loads(path.read_text(encoding="utf-8"))["alarms"]) == 1


def test_alarm_deleted_during_the_check_does_not_stop_it(client, monkeypatch):
    for level in (PRICE["level"], PRICE["level"] + 1):  # aynı alarm ikinci kez kurulamaz (G-1498)
        client.post("/api/alarms", json={**PRICE, "level": level}, headers=OWN)
    real = alarms.trigger_dates

    def delete_first(alarm, *args):
        if alarm["id"] == 1:
            alarms.delete_alarm(1)
        return real(alarm, *args)
    monkeypatch.setattr(alarms, "trigger_dates", delete_first)
    assert client.post("/api/alarms/check", headers=OWN).status_code == 200
    assert [a["last_checked"] for a in alarms.list_alarms()] == ["2026-12-04"]


# ---------- Kod incelemesinde bulunan durumlar ----------

def test_giving_up_repeatedly_does_not_pile_up_copies():
    path = Path(os.environ["VELA_SILINENLER_DOSYASI"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"liste": [', encoding="utf-8")
    for _ in range(3):
        deletions.update_deleted("cizim", removed=["AAPL"])
    assert len(list(path.parent.glob(f"{path.stem}.bozuk-*"))) == 1


def test_locked_deletion_list_blocks_only_new_deletions(monkeypatch):
    monkeypatch.setattr(user_file, "WAIT", 0)
    deletions.update_deleted("cizim", added=["NVDA"])
    with monkeypatch.context() as patch:
        lock(patch, Path(os.environ["VELA_SILINENLER_DOSYASI"]))
        assert drawings.save_drawings("AAPL", [LINE])
        with pytest.raises(user_file.FileBusy):
            drawings.save_drawings("AAPL", [])
    assert len(drawings.load_drawings("AAPL")) == 1 and deletions.deleted_keys("cizim") == {"NVDA"}


def test_odd_entries_in_the_deletion_list_are_skipped():
    path = Path(os.environ["VELA_SILINENLER_DOSYASI"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"cizim": [["AAPL"], "NVDA"]}', encoding="utf-8")
    deletions.update_deleted("cizim", added=["SAP.DE"])
    assert deletions.deleted_keys("cizim") == {"NVDA", "SAP.DE"}


def test_copies_of_user_files_stay_out_of_the_repository():
    root = Path(__file__).resolve().parents[1]
    assert "/veri/*.bozuk-*.json" in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
