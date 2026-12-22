"""G-983 (Yağız 22.12): giriş yapan kişi veri paketini ve haber arşivini veri anahtarı girmeden alır."""

import hashlib
import json
import os
import urllib.error

import pytest
from fastapi.testclient import TestClient
from sahte_supabase import KEY, FakeSupabase

from vela.causal import headline_log
from vela.data import news_sync, pack, pack_sync, private_repo
from vela.web.app import create_app

EMAIL, PASSWORD = "ayse@example.com", "gizli-sifre"
OWN = {"origin": "http://127.0.0.1"}
LISTING = "releases/tags/veri-paketi"


@pytest.fixture
def cloud(monkeypatch):
    server = FakeSupabase()
    monkeypatch.setenv("VELA_BULUT_ADRESI", server.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    monkeypatch.delenv(news_sync.TOKEN_NAME, raising=False)
    data = b"fiyat"
    manifest = {"version": 1, "date": "2026-12-22", "symbols": 3,
                "files": {"fiyat-2026.parquet": {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}}}
    server.private = {
        "releases/assets/1": json.dumps(manifest).encode(), "releases/assets/2": data,
        LISTING: json.dumps([{"name": pack.MANIFEST, "url": private_repo.REPO + "releases/assets/1"},
                             {"name": "fiyat-2026.parquet", "url": private_repo.REPO + "releases/assets/2"}]).encode()}
    yield server
    private_repo.use_account(None)
    server.close()


@pytest.fixture
def client(cloud, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "depo"))
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda *a: None)  # testler kendileri çağırır
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo"), base_url="http://127.0.0.1", headers=OWN)


def sign_in(client):
    assert client.post("/api/hesap/giris", json={"eposta": EMAIL, "sifre": PASSWORD}).status_code == 200


def test_signed_in_person_gets_the_pack_without_a_key(client, cloud):
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar_yeri"] is None
    assert pack_sync.sync(force=True)["error"] == "anahtar yok"
    sign_in(client)
    state = pack_sync.sync(force=True)
    assert state["error"] == "" and state["symbols"] == 3
    assert (pack_sync.default_dir() / "fiyat-2026.parquet").read_bytes() == b"fiyat"
    info = client.get("/api/veri-guncelleme").json()["paket"]
    assert info["anahtar"] is True and info["anahtar_yeri"] == "hesap"
    assert cloud.downloads and all("Authorization" not in headers and "apikey" not in headers for headers in cloud.downloads)
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])  # bilgisayara anahtar yazılmaz


def test_signing_in_starts_the_download(client, monkeypatch):
    started = []
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda *a: started.append(news_sync.token()))
    client.post("/api/hesap/giris", json={"eposta": EMAIL, "sifre": "yanlis"})
    assert started == []
    sign_in(client)
    assert started == [private_repo.ACCOUNT]


def test_after_signing_out_nothing_more_is_downloaded(client, cloud):
    sign_in(client)
    client.post("/api/hesap/cikis")
    assert news_sync.token() is None
    assert pack_sync.sync(force=True)["error"] == "anahtar yok" and cloud.downloads == []


def test_own_key_is_still_used_when_there_is_one(client, monkeypatch):
    sign_in(client)
    monkeypatch.setenv(news_sync.TOKEN_NAME, "kendi-anahtari")
    assert news_sync.token() == "kendi-anahtari"
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar_yeri"] == "ortam"


def test_news_files_come_with_the_account_and_a_missing_one_is_a_404(client, cloud, tmp_path):
    sign_in(client)
    cloud.private["contents/haberler.csv?ref=kayit/haberler"] = b"id,date"
    assert news_sync.default_get(news_sync.ARCHIVE_URL, news_sync.token()) == b"id,date"
    with pytest.raises(urllib.error.HTTPError) as error:
        news_sync.default_get(headline_log.REMOTE_URL.format(name=headline_log.FILE), news_sync.token())
    assert error.value.code == 404


def test_session_token_that_ended_early_is_renewed(client, cloud):
    sign_in(client)
    cloud.access.clear()
    assert pack_sync.sync(force=True)["error"] == ""


@pytest.mark.parametrize(("answer", "text"), [
    ((404, {"code": "NOT_FOUND"}), "henüz açılmamış"), ((424, {"code": "anahtar_yok"}), "henüz açılmamış"),
    ((424, {"code": "anahtar_gecersiz"}), "süresi dolmuş")])
def test_server_side_problem_is_named_and_the_old_pack_stays(client, cloud, answer, text):
    sign_in(client)
    pack_sync.sync(force=True)
    cloud.private_error = answer
    assert text in pack_sync.sync(force=True)["error"]
    assert (pack_sync.default_dir() / "fiyat-2026.parquet").is_file()


def test_link_to_an_unencrypted_address_is_refused():
    class Odd:
        def data_link(self, path):
            return {"adres": "http://baska.example/x"}

    private_repo.use_account(Odd())
    try:
        with pytest.raises(ValueError, match="beklenmedik"):
            private_repo.get(pack_sync.RELEASE_URL, timeout=1)
    finally:
        private_repo.use_account(None)
