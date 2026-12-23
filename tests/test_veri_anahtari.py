"""G-984 (Yağız 22.12): veri anahtarı artık Ayarlar'dan girilmez; veri paketi hesapla iner (test_hesapla_veri.py).

Daha önce kaydedilmiş anahtar okunmaya devam eder: o bilgisayarın verisi kesilmez.
"""

import os

import pytest
from fastapi.testclient import TestClient

from vela.web.app import create_app

KEY = "github_pat_" + "A1b2C3d4E5" * 8


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_VERI_ANAHTARI", raising=False)
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")


def test_key_can_no_longer_be_entered_or_deleted_from_the_page(client):
    assert client.post("/api/veri-anahtari", json={"anahtar": KEY}).status_code in (404, 405)
    assert client.delete("/api/veri-anahtari").status_code in (404, 405)
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])


def test_key_saved_earlier_still_opens_the_data_pack(client):
    with open(os.environ["VELA_ANAHTAR_DOSYASI"], "w", encoding="utf-8") as handle:
        handle.write(f"GEMINI_API_KEY=gemini\nVELA_VERI_ANAHTARI={KEY}\n")
    answer = client.get("/api/veri-guncelleme")
    assert answer.json()["paket"]["anahtar"] is True and answer.json()["paket"]["anahtar_yeri"] == "dosya"
    assert KEY not in answer.text


def test_key_from_environment_is_reported(client, monkeypatch):
    monkeypatch.setenv("VELA_VERI_ANAHTARI", KEY)
    state = client.get("/api/veri-guncelleme").json()["paket"]
    assert state["anahtar"] is True and state["anahtar_yeri"] == "ortam"
