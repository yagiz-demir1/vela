"""G-983 (Yağız 22.12): giriş yapan kişi veri paketini ve haber arşivini veri anahtarı girmeden alır."""

import hashlib
import json
import os
import threading
import urllib.error

import pytest
from fastapi.testclient import TestClient
from sahte_supabase import KEY, FakeSupabase

from vela.causal import headline_log
from vela.data import news_sync, pack, pack_sync, private_repo
from vela.web import account_api
from vela.web.app import create_app

EMAIL, PASSWORD = "ayse@example.com", "gizli-sifre"
OWN = {"origin": "http://127.0.0.1"}
LISTING = "releases/tags/veri-paketi"
SYNC = pack_sync.sync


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
    monkeypatch.setattr(account_api.pack_sync, "sync", lambda **k: None)  # girişin başlattığı iş; testler `SYNC`'i çağırır
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo"), base_url="http://127.0.0.1", headers=OWN)


class Refusing:
    def __init__(self, code, headers=None):
        self.code, self.headers = code, headers

    def open(self, request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, self.code, "olmaz", self.headers, None)


def sign_in(client):
    assert client.post("/api/hesap/giris", json={"eposta": EMAIL, "sifre": PASSWORD}).status_code == 200


def test_signed_in_person_gets_the_pack_without_a_key(client, cloud):
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar_yeri"] is None
    assert SYNC(force=True)["error"] == "anahtar yok"
    sign_in(client)
    state = SYNC(force=True)
    assert state["error"] == "" and state["symbols"] == 3
    assert (pack_sync.default_dir() / "fiyat-2026.parquet").read_bytes() == b"fiyat"
    info = client.get("/api/veri-guncelleme").json()["paket"]
    assert info["anahtar"] is True and info["anahtar_yeri"] == "hesap"
    assert cloud.downloads and all("Authorization" not in headers and "apikey" not in headers for headers in cloud.downloads)
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])  # bilgisayara anahtar yazılmaz


def test_signing_in_starts_the_download(client, monkeypatch):
    started, done = [], threading.Event()
    monkeypatch.setattr(pack_sync, "sync", lambda **options: (started.append((news_sync.token(), options)), done.set()))
    client.post("/api/hesap/giris", json={"eposta": EMAIL, "sifre": "yanlis"})
    assert started == []
    sign_in(client)
    assert done.wait(5)
    assert started == [(private_repo.ACCOUNT, {"force": True})]  # az önceki başarısız deneme beklemeye yol açmaz


def test_after_signing_out_nothing_more_is_downloaded(client, cloud):
    sign_in(client)
    client.post("/api/hesap/cikis")
    assert news_sync.token() is None
    assert SYNC(force=True)["error"] == "anahtar yok" and cloud.downloads == []


def test_own_key_is_still_used_when_there_is_one(client, monkeypatch):
    sign_in(client)
    monkeypatch.setenv(news_sync.TOKEN_NAME, "kendi-anahtari")
    assert news_sync.token() == "kendi-anahtari"
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar_yeri"] == "ortam"


@pytest.mark.parametrize("code", [401, 403, 404])
def test_dead_saved_key_does_not_block_a_signed_in_person(client, cloud, monkeypatch, code):
    monkeypatch.setattr(pack_sync, "_key_opener", lambda: Refusing(code))
    monkeypatch.setenv(news_sync.TOKEN_NAME, "suresi-dolmus")
    assert SYNC(force=True)["error"].startswith("Bu bilgisayarda kayıtlı veri anahtarı artık geçmiyor")
    # Geçmeyen anahtar yok sayılır: ekranlar girişe yönlendirir (silme düğmesi artık yok).
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar"] is False
    assert client.get("/api/news/archive").json()["missing"] == "giris"
    sign_in(client)
    assert SYNC(force=True)["error"] == ""
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar_yeri"] == "hesap"


def test_github_request_limit_does_not_retire_the_saved_key(client, monkeypatch):
    monkeypatch.setattr(pack_sync, "_key_opener", lambda: Refusing(403, {"x-ratelimit-remaining": "0"}))
    monkeypatch.setenv(news_sync.TOKEN_NAME, "gecerli")
    assert "HTTP Error 403" in SYNC(force=True)["error"]
    assert news_sync.token() == "gecerli"


def test_headline_update_names_the_dead_key_in_plain_words(client, monkeypatch, tmp_path):
    def refuse(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 401, "olmaz", None, None)

    monkeypatch.setattr(news_sync.urllib.request, "urlopen", refuse)
    monkeypatch.setenv(news_sync.TOKEN_NAME, "suresi-dolmus")
    summary = news_sync.refresh(tmp_path / "basliklar.csv", fetch=lambda *a, **k: b"")
    assert summary["archive"]["error"].startswith("Bu bilgisayarda kayıtlı veri anahtarı")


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
    assert SYNC(force=True)["error"] == ""


@pytest.mark.parametrize(("answer", "text"), [
    ((404, {"code": "NOT_FOUND"}), "henüz açılmamış"), ((424, {"code": "anahtar_yok"}), "henüz açılmamış"),
    ((424, {"code": "anahtar_gecersiz"}), "süresi dolmuş")])
def test_server_side_problem_is_named_and_the_old_pack_stays(client, cloud, answer, text):
    sign_in(client)
    SYNC(force=True)
    cloud.private_error = answer
    error = SYNC(force=True)["error"]
    assert text in error and "Error" not in error and "Unreachable" not in error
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


def test_new_member_gets_the_pack_only_after_approval(client, cloud, monkeypatch):
    assert client.get("/api/hesap/uyelik").json() == {"onayli": None, "kod": None, "dogum": None}
    assert client.post("/api/hesap/kayit", json={"eposta": "yeni@example.com", "sifre": "uzun-sifre",
                                                 "dogum": "1990-05-04"}).status_code == 200
    assert "onay bekliyor" in SYNC(force=True)["error"] and cloud.downloads == []
    pack_info = client.get("/api/veri-guncelleme").json()["paket"]
    assert pack_info["anahtar"] is False and pack_info["onay"] is True  # testler "pakete bağlı değil" notunu yazar
    assert client.get("/api/news/archive").json()["missing"] == "onay"
    started = threading.Event()
    monkeypatch.setattr(pack_sync, "sync", lambda **options: started.set())
    member = client.get("/api/hesap/uyelik").json()
    assert member["onayli"] is False and len(member["kod"]) == 8 and not started.is_set()
    cloud.waiting.clear()
    assert client.get("/api/hesap/uyelik").json()["onayli"] is True and started.wait(5)  # beklemeden iner
    assert SYNC(force=True)["error"] == ""
    assert client.get("/api/veri-guncelleme").json()["paket"]["onay"] is False
    cloud.failure = 500, {}
    assert client.get("/api/hesap/uyelik").json() == {"onayli": None, "kod": None, "dogum": None}


def test_page_asks_for_and_saves_a_missing_birthday(client, cloud):
    form = {"eposta": "yeni@example.com", "sifre": "uzun-sifre"}
    answer = client.post("/api/hesap/kayit", json=form)
    assert answer.status_code == 400 and "Doğum tarihini yaz" in answer.json()["detail"]
    assert client.post("/api/hesap/kayit", json={**form, "dogum": "1990-05-04"}).status_code == 200
    assert client.get("/api/hesap/uyelik").json()["dogum"] == "1990-05-04"
    cloud.birthdays = dict.fromkeys(cloud.birthdays)
    assert client.get("/api/hesap/uyelik").json()["dogum"] is None
    assert client.post("/api/hesap/dogum", json={"dogum": ""}).status_code == 400
    assert client.post("/api/hesap/dogum", json={"dogum": "1985-01-02"}, headers={"Origin": "https://baska.example"}).status_code == 403
    assert client.post("/api/hesap/dogum", json={"dogum": "1985-01-02"}).status_code == 200
    assert client.get("/api/hesap/uyelik").json()["dogum"] == "1985-01-02"
