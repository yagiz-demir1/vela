"""Eşitleme servisi (G-981): yarıda kalan tur, hesap değişimi, biten oturum, yedekten dönüş."""

import pytest
from gecici_postgres import server  # noqa: F401 (fixture)
from test_esitleme_motoru import AYSE, LINE, MEHMET, Computer, cloud, everything, pair  # noqa: F401 (fixture'lar)

from vela.sync.service import SyncService
from vela.ui.watchlists import load_watchlists, save_watchlist
from vela.web import backup
from vela.web.ui_settings_api import write_settings


def service(computer):
    return SyncService(computer.account, computer.backup)


def test_what_arrived_is_reported_even_if_the_round_fails_later(pair, monkeypatch):  # noqa: F811
    one, two = pair
    with one.active():
        write_settings({"vela.tema": "koyu"})
        one.sync()
    with two.active():
        page = service(two)
        monkeypatch.setattr(page.engine, "_push", lambda *_: (_ for _ in ()).throw(OSError("bağlantı")))
        answer = page.sync(0)
        assert answer["durum"] == "hata" and answer["gelen"] == [["ayar", "vela.tema"]]
        assert page.sync(answer["sira"])["gelen"] == []
        assert page.sync(0)["gelen"] == [["ayar", "vela.tema"]]  # ikinci pencere de öğrenir


def test_answer_is_not_applied_to_another_account(pair, tmp_path, cloud, server):  # noqa: F811
    three = Computer(tmp_path / "uc")
    with three.active():
        save_watchlist("Yeni", ["TSLA"])
        three.login()
        page = service(three)
        question = page.sync()["soru"]
        three.login(MEHMET)
        assert page.link("birlestir", question["kimlik"])["hata"] == "Hesap değişti."
        assert not three.engine.linked()
        three.login(AYSE)
        answer = page.link("hesaptaki", page.sync()["soru"]["kimlik"])
        assert answer["durum"] == "tamam" and ["liste", "Yeni"] in answer["gelen"]  # kaldırılan da bildirilir
        assert "Yeni" not in load_watchlists()


def test_ended_session_turns_the_state_off(pair, cloud):  # noqa: F811
    one, _ = pair
    with one.active():
        page = service(one)
        assert page.sync()["durum"] == "tamam"
        cloud.refresh.clear()
        one.account._session.expires = 0
        assert page.sync()["durum"] == "kapali" and one.account.status()["sona_erdi"]


@pytest.mark.parametrize("linked", [True, False])
def test_restoring_a_backup_asks_again_instead_of_undoing_it(pair, tmp_path, linked, monkeypatch):  # noqa: F811
    three = Computer(tmp_path / "uc")
    with three.active():
        save_watchlist("Yeni", ["TSLA"])
        name = backup.create_backup({}, results_db=tmp_path / "yok.sqlite").name
        if linked:
            three.login()
            three.link()
            assert "Benim" in load_watchlists()
        backup.restore_backup(name, results_db=tmp_path / "yok.sqlite", current_settings={})
        assert "Benim" not in load_watchlists()
        if linked:
            assert service(three).sync()["durum"] == "soru" and "Benim" not in load_watchlists()
