"""G-880 (Yağız 19.12): veri anahtarı Ayarlar → Veri'den girilir; anahtarlar.env elle düzenlenmez.

`POST /api/veri-anahtari` anahtarın biçimini ve gizli `vela-veri` deposunu okuyabildiğini GitHub'a sorarak denetler,
geçerse `anahtarlar.env`'e yazar (dosyadaki öbür satırlar kalır) ve veri paketini beklemeden eşitletir.
`DELETE` anahtarı siler. Anahtar hiçbir cevapta geri dönmez.
"""

import io
import os
import time
import urllib.error

import pytest
from fastapi.testclient import TestClient

from vela.data import pack_sync
from vela.web.app import create_app

GOOD = "github_pat_" + "A1b2C3d4E5" * 8


def make_client(tmp_path):
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo"),
                      base_url="http://127.0.0.1:8000")


def key_file():
    return open(os.environ["VELA_ANAHTAR_DOSYASI"], encoding="utf-8").read()


@pytest.fixture
def github(monkeypatch):
    """Sahte GitHub: `answer` 200 ya da HTTP hata kodu; çağrılar ve paket eşitleme çağrıları kaydedilir."""
    state = {"answer": 200, "calls": [], "synced": []}

    def fake_get(url, secret, accept):
        state["calls"].append((url, secret))
        if state["answer"] != 200:
            raise urllib.error.HTTPError(url, state["answer"], "hata", {}, io.BytesIO(b""))
        return b'{"assets": []}'

    monkeypatch.setattr(pack_sync, "default_get", fake_get)
    monkeypatch.setattr(pack_sync, "sync", lambda *a, **k: state["synced"].append(k))
    monkeypatch.delenv("VELA_VERI_ANAHTARI", raising=False)
    return state


def test_valid_key_is_checked_saved_and_starts_pack_sync(tmp_path, github):
    with open(os.environ["VELA_ANAHTAR_DOSYASI"], "w", encoding="utf-8") as handle:
        handle.write("# yorum\nGEMINI_API_KEY=gemini\nVELA_VERI_ANAHTARI=eski\n")
    client = make_client(tmp_path)
    answer = client.post("/api/veri-anahtari", json={"anahtar": f"  {GOOD}\n"})
    assert answer.status_code == 200
    assert GOOD not in answer.text  # anahtar geri dönmez
    assert answer.json()["paket"]["anahtar"] is True
    assert github["calls"] == [(pack_sync.RELEASE_URL, GOOD)]  # gizli depoyu okuyabiliyor mu
    text = key_file()
    assert "# yorum" in text and "GEMINI_API_KEY=gemini" in text
    assert f"VELA_VERI_ANAHTARI={GOOD}" in text and "=eski" not in text
    for _ in range(100):
        if github["synced"]:
            break
        time.sleep(0.02)
    assert github["synced"] == [{"force": True}]


@pytest.mark.parametrize("bad", ["", "abc", "github_pat_ kısa", "ghp_x\nVELA=1", "x" * 400])
def test_malformed_key_is_rejected_without_asking_github(tmp_path, github, bad):
    answer = make_client(tmp_path).post("/api/veri-anahtari", json={"anahtar": bad})
    assert answer.status_code == 400
    assert "GitHub anahtarı gibi görünmüyor" in answer.json()["detail"]
    assert github["calls"] == []
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])


@pytest.mark.parametrize(("code", "message"), [(401, "Anahtar geçersiz ya da süresi dolmuş"),
                                               (403, "Anahtar gizli veri deposunu okuyamıyor"),
                                               (404, "Anahtar gizli veri deposunu okuyamıyor")])
def test_key_github_refuses_is_not_saved(tmp_path, github, code, message):
    github["answer"] = code
    answer = make_client(tmp_path).post("/api/veri-anahtari", json={"anahtar": GOOD})
    assert answer.status_code == 400 and message in answer.json()["detail"]
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])
    assert github["synced"] == []


def test_unreachable_github_is_reported_and_key_not_saved(tmp_path, github, monkeypatch):
    def offline(url, secret, accept):
        raise urllib.error.URLError("bağlantı yok")

    monkeypatch.setattr(pack_sync, "default_get", offline)
    answer = make_client(tmp_path).post("/api/veri-anahtari", json={"anahtar": GOOD})
    assert answer.status_code == 400 and "GitHub'a ulaşılamadı" in answer.json()["detail"]
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])


def test_delete_removes_only_the_data_key(tmp_path, github):
    with open(os.environ["VELA_ANAHTAR_DOSYASI"], "w", encoding="utf-8") as handle:
        handle.write(f"GEMINI_API_KEY=gemini\nVELA_VERI_ANAHTARI={GOOD}\n")
    client = make_client(tmp_path)
    assert client.get("/api/veri-guncelleme").json()["paket"]["anahtar"] is True
    answer = client.delete("/api/veri-anahtari")
    assert answer.status_code == 200 and answer.json()["paket"]["anahtar"] is False
    assert key_file() == "GEMINI_API_KEY=gemini\n"


def test_key_from_environment_is_reported(tmp_path, github, monkeypatch):
    monkeypatch.setenv("VELA_VERI_ANAHTARI", GOOD)
    state = make_client(tmp_path).get("/api/veri-guncelleme").json()["paket"]
    assert state["anahtar"] is True and state["anahtar_yeri"] == "ortam"


def test_other_sites_cannot_set_or_delete_the_key(tmp_path, github):
    client = make_client(tmp_path)
    evil = {"Origin": "https://kotu.example"}
    assert client.post("/api/veri-anahtari", json={"anahtar": GOOD}, headers=evil).status_code == 403
    assert client.delete("/api/veri-anahtari", headers=evil).status_code == 403
    assert github["calls"] == []
