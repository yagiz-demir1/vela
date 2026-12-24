"""Site kipinde hesap oturumu (G-1326): kişinin klasöründe kalır ve kapı girişte kutuyu hesaba bağlar."""

import os

import pytest
from fastapi.testclient import TestClient
from sahte_supabase import KEY, FakeSupabase

from vela.sync import account as module
from vela.sync.account import Account, AccountError, CloudUnreachable
from vela.web.app import create_app

EMAIL, PASSWORD, SITE = "ayse@example.com", "gizli-sifre", "https://app.velmast.com"
LINK = "/api/hesap/oturum"
OWN = {"origin": SITE}


@pytest.fixture
def cloud(monkeypatch):
    server = FakeSupabase()
    monkeypatch.setenv("VELA_BULUT_ADRESI", server.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    monkeypatch.setattr(module.sys, "platform", "linux")
    yield server
    server.close()


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # program site kipinde kutunun kimliğini çalışma klasörüne yazar
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)


def gates_token() -> str:
    gate = Account(on_disk=False)
    gate.login(EMAIL, PASSWORD)
    return gate.refresh_token()


def test_box_stays_signed_in_after_a_restart(cloud, site):
    first = Account()
    first.login(EMAIL, PASSWORD)
    assert first.status()["kalici"] is True
    assert Account().status()["eposta"] == EMAIL
    assert Account().access_token() == "erisim-2"
    assert Account().access_token() == "erisim-3"  # yenilenen jeton da dosyada


@pytest.mark.skipif(os.name == "nt", reason="Windows'ta dosya izni böyle okunmaz")
def test_session_file_is_readable_only_by_the_box_and_has_no_password(cloud, site):
    Account().login(EMAIL, PASSWORD)
    path = module.session_path()
    assert path.stat().st_mode & 0o777 == 0o600
    assert PASSWORD not in path.read_text(encoding="utf-8") and "erisim-" not in path.read_text(encoding="utf-8")


def test_signing_out_of_the_box_lasts_too(cloud, site):
    account = Account()
    account.login(EMAIL, PASSWORD)
    account.logout()
    assert not module.session_path().exists() and Account().status()["eposta"] is None


def test_desktop_outside_windows_still_keeps_nothing(cloud):
    Account().login(EMAIL, PASSWORD)
    assert not module.session_path().exists()


def test_gate_links_the_box_and_the_link_survives_a_restart(cloud, site, tmp_path):
    with TestClient(create_app(results_db=str(tmp_path / "a.sqlite")), base_url=SITE) as box:
        assert box.post(LINK, json={"jeton": gates_token()}, headers=OWN).status_code == 200
        assert box.get("/api/hesap", headers=OWN).json()["eposta"] == EMAIL
    with TestClient(create_app(results_db=str(tmp_path / "a.sqlite")), base_url=SITE) as box:
        assert box.get("/api/hesap", headers=OWN).json()["eposta"] == EMAIL


def test_refused_token_keeps_the_session_the_box_already_has(cloud, site, tmp_path):
    Account().login(EMAIL, PASSWORD)
    with TestClient(create_app(results_db=str(tmp_path / "a.sqlite")), base_url=SITE) as box:
        assert box.post(LINK, json={"jeton": "uydurma"}, headers=OWN).status_code == 400
        cloud.failure = 503, {}
        assert box.post(LINK, json={"jeton": "uydurma"}, headers=OWN).status_code == 503
        cloud.failure = None
        assert box.get("/api/hesap", headers=OWN).json()["eposta"] == EMAIL


def test_link_exists_only_on_the_site_and_only_for_its_own_page(cloud, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    token = gates_token()
    with TestClient(create_app(results_db=str(tmp_path / "a.sqlite")), base_url="http://127.0.0.1") as desktop:
        assert desktop.post(LINK, json={"jeton": token}, headers={"origin": "http://127.0.0.1"}).status_code == 404
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)
    with TestClient(create_app(results_db=str(tmp_path / "b.sqlite")), base_url=SITE) as box:
        assert box.post(LINK, json={"jeton": token}, headers={"origin": "https://baska.example"}).status_code == 403
    assert token in cloud.refresh  # kullanılmadı


def test_adopting_explains_what_went_wrong(cloud, site, monkeypatch):
    with pytest.raises(AccountError, match="Yeniden giriş yap"):
        Account().adopt("uydurma")
    monkeypatch.setenv("VELA_BULUT_ADRESI", "http://127.0.0.1:9")
    with pytest.raises(CloudUnreachable):
        Account().adopt("uydurma")
    assert not module.session_path().exists()
