"""Eşitleme motoru (G-980): iki bilgisayar, sahte Supabase sunucusu ve gerçek veritabanı kuralları."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from gecici_postgres import A, B, server  # noqa: F401 (server: fixture)
from helpers import temporary_paths
from sahte_supabase import KEY, FakeSupabase

from vela.sync import engine as module
from vela.sync import records
from vela.sync.account import Account, AccountError, CloudUnreachable
from vela.sync.engine import Engine
from vela.ui.drawings import change_drawings, load_drawings, save_drawings
from vela.ui.watchlists import change_watchlist, delete_watchlist, load_watchlists, save_watchlist
from vela.web.ui_settings_api import read_settings, write_settings

LINE = {"id": "a1", "type": "yatay", "color": "#2962ff", "points": [{"time": 1700000000, "price": 10.0}]}
AYSE, MEHMET = "ayse@example.com", "mehmet@example.com"


class Computer:
    """Kendi veri klasörü ve oturumu olan bir bilgisayar; `with` içinde program onun dosyalarını görür."""

    def __init__(self, folder: Path):
        folder.mkdir()
        self.folder, self.account = folder, Account()
        self.engine = Engine(self.account)
        self.backups = 0

    @contextmanager
    def active(self):
        with pytest.MonkeyPatch.context() as patch:
            for name, value in temporary_paths(self.folder).items():
                patch.setenv(name, value)
            yield self

    def login(self, email=AYSE):
        self.account.login(email, "s")

    def backup(self):
        self.backups += 1

    def link(self, mode="birlestir"):
        return self.engine.link(mode, self.backup)

    def sync(self):
        return self.engine.sync()


@pytest.fixture
def cloud(server, monkeypatch):  # noqa: F811
    server.admin(f"delete from auth.users; insert into auth.users values ('{A}'), ('{B}');")
    fake = FakeSupabase(server)
    fake.users = {AYSE: {"id": A, "password": "s"}, MEHMET: {"id": B, "password": "s"}}
    monkeypatch.setenv("VELA_BULUT_ADRESI", fake.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    yield fake
    fake.close()


@pytest.fixture
def pair(cloud, tmp_path):
    """Aynı hesaba bağlı iki bilgisayar; ikisinde de aynı üç kayıt var."""
    one, two = Computer(tmp_path / "bir"), Computer(tmp_path / "iki")
    with one.active():
        write_settings({"vela.tema": "acik"})
        save_watchlist("Benim", ["AAPL"])
        save_drawings("AAPL", [LINE])
        one.login()
        one.link()
    with two.active():
        two.login()
        two.link()
    return one, two


def everything():
    return {**read_settings()}, {k: v for k, v in load_watchlists().items() if k in ("Benim", "Yeni")}, load_drawings("AAPL")


def test_second_computer_gets_everything(pair):
    with pair[1].active():
        assert everything() == ({"vela.tema": "acik"}, {"Benim": ["AAPL"]}, [LINE])


def test_changes_and_deletions_travel_both_ways(pair):
    one, two = pair
    with one.active():
        write_settings({"vela.tema": "koyu"})
        delete_watchlist("Benim")
        assert one.sync().gonderilen == 2
    with two.active():
        change_drawings("AAPL", [{**LINE, "id": "b2"}], [])
        result = two.sync()
        assert sorted(result.alinan) == [("ayar", "vela.tema"), ("liste", "Benim")] and result.gonderilen == 1
        assert everything() == ({"vela.tema": "koyu"}, {}, [LINE, {**LINE, "id": "b2"}])
    with one.active():
        assert one.sync().alinan == [("cizim", "AAPL")]
        assert len(load_drawings("AAPL")) == 2


def test_nothing_is_sent_or_downloaded_when_nothing_changed(pair, cloud):
    for computer in pair:
        with computer.active():
            computer.sync()
            cloud.calls.clear()
            result = computer.sync()
            assert (result.alinan, result.gonderilen) == ([], 0)
            assert [path.partition("?")[0] for path, _ in cloud.calls] == ["/rest/v1/kayitlar"]


def test_offline_changes_wait_and_conflicts_keep_the_other_value(pair, cloud):
    one, two = pair
    with one.active():
        write_settings({"vela.tema": "koyu"})
        one.sync()
    with two.active():
        write_settings({"vela.tema": "sistem", "vela.risk": "1"})
        cloud.failure = 500, {}
        with pytest.raises(CloudUnreachable):
            two.sync()
        cloud.failure = None
        result = two.sync()
        assert result.cakisan == [("ayar", "vela.tema")] and result.gonderilen == 2
        assert json.loads(records.conflicts_path().read_text("utf-8"))["deger"] == "koyu"
    with one.active():
        one.sync()
        assert read_settings() == {"vela.tema": "sistem", "vela.risk": "1"}


def test_change_made_elsewhere_while_sending_is_taken_first(pair, monkeypatch):
    one, two = pair
    original, waiting = one.engine._push, [True]

    def push(user, result):
        if waiting:
            waiting.clear()
            with two.active():
                write_settings({"vela.tema": "koyu"})
                two.sync()
        return original(user, result)

    monkeypatch.setattr(one.engine, "_push", push)
    with one.active():
        write_settings({"vela.tema": "sistem"})
        result = one.sync()
        assert result.cakisan == [("ayar", "vela.tema")] and result.gonderilen == 1
    with two.active():
        two.sync()
        assert read_settings()["vela.tema"] == "sistem"


def test_lost_reply_to_a_send_is_harmless(pair, cloud, monkeypatch):
    one, two = pair
    original = cloud.handle

    def handle(path, body, headers):
        answer = original(path, body, headers)
        return (500, {}) if "kayitlari_yaz" in path else answer

    with one.active():
        write_settings({"vela.tema": "koyu"})
        monkeypatch.setattr(cloud, "handle", handle)
        with pytest.raises(CloudUnreachable):
            one.sync()
        monkeypatch.setattr(cloud, "handle", original)
        result = one.sync()
        assert result.cakisan == [] and records.pending_changes().changes == []


def test_lost_file_is_restored_from_the_cloud(pair):
    one, _ = pair
    with one.active():
        Path(os.environ["VELA_CIZIM_DOSYASI"]).unlink()
        assert one.sync().alinan == [("cizim", "AAPL")]
        assert load_drawings("AAPL") == [LINE]


def test_open_page_with_an_old_list_does_not_remove_what_arrived(pair):
    one, two = pair
    with one.active():
        change_drawings("AAPL", [{**LINE, "id": "b2"}], [])
        change_watchlist("Benim", ["MSFT"], [])
        one.sync()
    with two.active():
        two.sync()  # sayfa hâlâ sadece a1'i ve AAPL'yi biliyor
        change_drawings("AAPL", [{**LINE, "id": "c3"}], ["a1"])
        change_watchlist("Benim", ["TSLA"], ["AAPL"])
        assert [drawing["id"] for drawing in load_drawings("AAPL")] == ["b2", "c3"]
        assert load_watchlists()["Benim"] == ["MSFT", "TSLA"]


def test_rejected_record_is_reported_and_not_sent_again_until_it_changes(pair, cloud):
    one, _ = pair
    with one.active():
        write_settings({"vela.tema": "acik", "vela." + "x" * 300: "1", "vela.kod": "x" * 140_000, "vela.nul": "a\0b"})
        path = Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"])
        path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "vela.yar": "\ud83d"}), "utf-8")
        reasons = {key[:8]: reason for _, key, reason in one.sync().reddedilen}
        assert reasons == {"vela.xxx": "kayitlar_anahtar", "vela.kod": "kayitlar_deger", "vela.nul": "okunamadi", "vela.yar": "okunamadi"}
        cloud.calls.clear()
        assert len(one.sync().reddedilen) == 4
        assert not [path for path, _ in cloud.calls if "kayitlari_yaz" in path]


def test_many_records_are_sent_and_received_in_parts(pair, cloud, monkeypatch):
    monkeypatch.setattr(module, "PAGE", 7)
    monkeypatch.setattr(module, "BATCH_RECORDS", 10)
    one, two = pair
    with one.active():
        write_settings({"vela.tema": "acik", **{f"vela.k{number}": str(number) for number in range(25)}})
        cloud.calls.clear()
        assert one.sync().gonderilen == 25
        assert b'", "' not in cloud.raw and b'": ' not in cloud.raw  # sunucu boşlukları da boyuta sayar
        assert len([path for path, _ in cloud.calls if "kayitlari_yaz" in path]) == 3
    with two.active():
        two.sync()
        assert len(read_settings()) == 26


def test_restored_older_cloud_is_synced_from_the_start(pair, server):  # noqa: F811
    one, _ = pair
    with one.active():
        write_settings({"vela.tema": "koyu"})
        one.sync()
        server.admin("delete from kayitlar;")
        write_settings({"vela.tema": "koyu", "vela.risk": "1"})
        save_watchlist("Benim", ["MSFT"])
        one.sync()
    assert {row[1]: row[2] for row in server.rows(A)} == {"vela.tema": "koyu", "vela.risk": "1", "Benim": ["MSFT"],
                                                          "AAPL": [LINE]}


@pytest.mark.parametrize("edits", [True, False])
def test_cloud_restored_from_an_older_backup_does_not_undo_local_work(pair, server, edits):  # noqa: F811
    one, _ = pair
    with one.active():
        save_watchlist("Benim", ["AAPL", "MSFT"])
        change_drawings("AAPL", [{**LINE, "id": "b2"}], [])
        one.sync()
    server.admin("set session_replication_role = replica; delete from kayitlar where tur = 'cizim'; "
                 "update kayitlar set deger = '[\"AAPL\"]', surum = 2 where tur = 'liste';")
    with one.active():
        if edits:
            write_settings({"vela.tema": "koyu"})
        one.sync()
        assert load_watchlists()["Benim"] == ["AAPL", "MSFT"] and len(load_drawings("AAPL")) == 2
    assert {row[1]: row[2] for row in server.rows(A) if row[0] != "ayar"} == {
        "Benim": ["AAPL", "MSFT"], "AAPL": [LINE, {**LINE, "id": "b2"}]}


def test_record_refused_by_a_full_account_is_sent_after_another_computer_frees_space(pair, cloud):
    one, two = pair
    with one.active():
        write_settings({"vela.tema": "acik", **{f"vela.b{number}": str(number) + "x" * 120_000 for number in range(18)}})
        assert {reason for *_, reason in one.sync().reddedilen} == {"kayitlar_toplam"}
    with two.active():
        two.sync()
        write_settings({key: "" if key.startswith("vela.b") else value for key, value in read_settings().items()})
        two.sync()
    with one.active():
        assert one.sync().reddedilen == []


# --- Bağlama: ilk giriş ve hesap değiştirme -------------------------------------------------------------------------

def test_nothing_happens_before_the_data_is_linked(cloud, tmp_path):
    one = Computer(tmp_path / "bir")
    with one.active():
        write_settings({"vela.tema": "acik"})
        with pytest.raises(AccountError, match="Önce giriş"):
            one.sync()
        one.login()
        with pytest.raises(AccountError, match="bağlanmadı"):
            one.sync()
        assert not one.engine.linked() and one.engine.choice_needed() is None  # hesap boş: sormaya gerek yok
    assert not [path for path, _ in cloud.calls if "kayitlari_yaz" in path]


def fresh_with_own_data(tmp_path, name="uc"):
    computer = Computer(tmp_path / name)
    with computer.active():
        write_settings({"vela.tema": "sistem", "vela.rehber": "1"})
        save_watchlist("Yeni", ["TSLA"])
        computer.login()
    return computer


def test_question_is_asked_only_when_both_sides_have_own_work(pair, tmp_path):
    empty = Computer(tmp_path / "bos")
    with empty.active():
        write_settings({"vela.dil": "en"})  # ilk açılışta kendiliğinden yazılır
        empty.login()
        assert empty.engine.choice_needed() is None
    with fresh_with_own_data(tmp_path).active() as full:
        assert full.engine.choice_needed() == {"buradaki": {"ayar": 1, "liste": 1, "cizim": 0, "alarm": 0, "gosterge": 0, "strateji": 0, "sepet": 0, "alim": 0},
                                               "hesaptaki": {"ayar": 1, "liste": 1, "cizim": 1}, "baska_hesap": False}


def test_merge_keeps_both_and_the_account_wins_the_same_record(pair, tmp_path):
    with fresh_with_own_data(tmp_path).active() as three:
        three.link("birlestir")
        settings, lists, drawings = everything()
        assert settings == {"vela.tema": "acik", "vela.rehber": "1"}
        assert lists == {"Benim": ["AAPL"], "Yeni": ["TSLA"]} and drawings == [LINE]
        assert three.engine.linked() and three.backups == 1


def test_taking_the_account_replaces_local_records_without_deleting_anything_in_the_cloud(pair, tmp_path, server):  # noqa: F811
    before = server.rows(A)
    with fresh_with_own_data(tmp_path).active() as three:
        three.link("hesaptaki")
        assert everything() == ({"vela.tema": "acik", "vela.rehber": "1"}, {"Benim": ["AAPL"]}, [LINE])
    assert server.rows(A) == before


@pytest.mark.parametrize("trouble", ["yedek", "internet"])
def test_failed_link_changes_nothing(pair, tmp_path, cloud, trouble):
    def no_disk():
        raise OSError("disk dolu")

    with fresh_with_own_data(tmp_path).active() as three:
        before = everything()
        if trouble == "internet":
            cloud.failure = 500, {}
        with pytest.raises(OSError if trouble == "yedek" else CloudUnreachable):
            three.engine.link("hesaptaki", no_disk if trouble == "yedek" else three.backup)
        assert everything() == before and records.linked_user() is None


def test_unlinked_work_survives_an_old_deletion_in_the_account(pair, tmp_path):
    one, _ = pair
    with one.active():
        delete_watchlist("Benim")
        save_drawings("AAPL", [])
        one.sync()
    three = Computer(tmp_path / "uc")
    with three.active():
        save_watchlist("Benim", ["TSLA"])
        three.login()
        assert three.engine.choice_needed() is None
        three.link()
        assert load_watchlists()["Benim"] == ["TSLA"]
    with one.active():
        one.sync()
        assert load_watchlists()["Benim"] == ["TSLA"]


def test_broken_file_stops_taking_the_account_before_anything_changes(pair, tmp_path):
    with fresh_with_own_data(tmp_path).active() as three:
        Path(os.environ["VELA_CIZIM_DOSYASI"]).write_text("{bozuk", encoding="utf-8")
        with pytest.raises(ValueError):
            three.link("hesaptaki")
        assert read_settings()["vela.tema"] == "sistem" and load_watchlists()["Yeni"] == ["TSLA"]


def test_settings_alone_are_not_sent_to_another_account_without_asking(cloud, tmp_path):
    one = Computer(tmp_path / "bir")
    with one.active():
        write_settings({"vela.tema": "acik"})
        one.login()
        one.link()
        one.login(MEHMET)
        assert one.engine.choice_needed() == {"buradaki": {"ayar": 1, "liste": 0, "cizim": 0, "alarm": 0, "gosterge": 0, "strateji": 0, "sepet": 0, "alim": 0},
                                              "hesaptaki": {}, "baska_hesap": True}


def test_other_account_on_the_same_computer_is_asked_and_kept_apart(pair, server):  # noqa: F811
    one, _ = pair
    with one.active():
        one.account.logout()
        one.login(MEHMET)
        assert not one.engine.linked()
        with pytest.raises(AccountError, match="bağlanmadı"):
            one.sync()
        assert one.engine.choice_needed()["baska_hesap"]
        one.link("hesaptaki")
        assert everything() == ({}, {}, [])
    assert server.rows(B) == [] and len(server.rows(A)) == 3


def test_account_changed_in_the_middle_of_a_round_stops_it(pair, server, monkeypatch):  # noqa: F811
    one, _ = pair
    original = one.engine._pull_new

    def pull(*args):
        original(*args)
        one.login(MEHMET)

    monkeypatch.setattr(one.engine, "_pull_new", pull)
    with one.active():
        write_settings({"vela.tema": "koyu"})
        with pytest.raises(AccountError, match="değişti"):
            one.sync()
    assert server.rows(B) == []
