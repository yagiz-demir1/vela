"""G-920: Gemini anahtarı Ayarlar → Yapay zeka'dan girilir; anahtarlar.env elle düzenlenmez.

`POST /api/gemini-anahtari` anahtarı Google'a sorarak denetler (model listesi: kota harcamaz), geçerse yazar.
Anahtar hiçbir cevapta geri dönmez.
"""

import io
import json
import os
import threading
import time
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vela.research import keys
from vela.web.app import create_app

GOOD = "AIza" + "x1Y2" * 9
NEW_FORM = "AQ.Ab8" + "R-n_4" * 10


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")


@pytest.fixture
def google(monkeypatch):
    """Sahte Google: `error` None ise 200, değilse fırlatılacak hata."""
    state = {"error": None, "requests": []}

    def fake_get(url, secret):
        state["requests"].append((url, secret))
        if state["error"]:
            raise state["error"]
        return b"{}"

    monkeypatch.setattr(keys, "default_get", fake_get)
    monkeypatch.delenv(keys.FREE_NAME, raising=False)
    monkeypatch.delenv(keys.PAID_NAME, raising=False)
    return state


def refusal(code, reason=""):
    body = json.dumps({"error": {"message": "x", "details": [{"reason": reason}]}}).encode()
    return urllib.error.HTTPError("https://x", code, "hata", {}, io.BytesIO(body))


def file_text():
    return open(os.environ["VELA_ANAHTAR_DOSYASI"], encoding="utf-8").read()


@pytest.mark.parametrize("secret", [GOOD, NEW_FORM])
def test_good_key_is_checked_and_saved_next_to_the_others(client, google, secret):
    with open(os.environ["VELA_ANAHTAR_DOSYASI"], "w", encoding="utf-8") as handle:
        handle.write("VELA_VERI_ANAHTARI=veri\nGEMINI_API_KEY=eski\n")
    answer = client.post("/api/gemini-anahtari", json={"anahtar": f" {secret}\n"})
    assert answer.status_code == 200 and answer.json() == {"var": True, "ucretli": False, "yer": "dosya"}
    [(url, sent)] = google["requests"]
    assert sent == secret and secret not in url  # anahtar adreste değil başlıkta gider
    assert file_text() == f"VELA_VERI_ANAHTARI=veri\nGEMINI_API_KEY={secret}\n"
    assert client.get("/api/research/keys").json()["free"] is True


@pytest.mark.parametrize("bad", ["", "abc", "iki kelime " * 4, "AIza\nVELA=1" + "x" * 30, "x" * 400])
def test_malformed_key_is_rejected_without_asking_google(client, google, bad):
    answer = client.post("/api/gemini-anahtari", json={"anahtar": bad})
    assert answer.status_code == 400 and "Gemini anahtarı gibi görünmüyor" in answer.json()["detail"]
    assert google["requests"] == [] and not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])


@pytest.mark.parametrize(("error", "message"), [
    (refusal(400, "API_KEY_INVALID"), "Google bu anahtarı kabul etmedi"),
    (refusal(401), "Google bu anahtarı kabul etmedi"),
    (refusal(403), "Google bu anahtarı kabul etmedi"),
    (refusal(400, "FAILED_PRECONDITION"), "Google anahtarı denetleyemedi"),
    (refusal(503), "Google anahtarı denetleyemedi"),
    (urllib.error.URLError("yok"), "Google'a ulaşılamadı")])
def test_refused_key_is_not_saved_and_never_shown(client, google, error, message):
    google["error"] = error
    answer = client.post("/api/gemini-anahtari", json={"anahtar": GOOD})
    assert answer.status_code == 400 and message in answer.json()["detail"] and GOOD not in answer.text
    assert not os.path.exists(os.environ["VELA_ANAHTAR_DOSYASI"])


def test_used_up_quota_still_means_a_valid_key(client, google):
    google["error"] = refusal(429)
    assert client.post("/api/gemini-anahtari", json={"anahtar": GOOD}).status_code == 200


def test_delete_removes_only_the_gemini_key(client, google):
    with open(os.environ["VELA_ANAHTAR_DOSYASI"], "w", encoding="utf-8") as handle:
        handle.write(f"GEMINI_API_KEY={GOOD}\nVELA_VERI_ANAHTARI=veri\n")
    assert client.get("/api/gemini-anahtari").json()["var"] is True
    assert client.delete("/api/gemini-anahtari").json() == {"var": False, "ucretli": False, "yer": None}
    assert file_text() == "VELA_VERI_ANAHTARI=veri\n"


def test_key_from_environment_is_reported(client, google, monkeypatch):
    monkeypatch.setenv(keys.FREE_NAME, GOOD)
    assert client.get("/api/gemini-anahtari").json() == {"var": True, "ucretli": False, "yer": "ortam"}


def test_other_sites_cannot_set_or_delete_the_key(client, google):
    evil = {"Origin": "https://kotu.example"}
    assert client.post("/api/gemini-anahtari", json={"anahtar": GOOD}, headers=evil).status_code == 403
    assert client.delete("/api/gemini-anahtari", headers=evil).status_code == 403
    assert google["requests"] == []


def test_saving_two_keys_at_once_keeps_both(monkeypatch):
    """Ayarlar → Veri ve Yapay zeka aynı dosyaya yazar: biri öbürünün yeni satırını ezmez."""
    real = Path.read_text

    def slow_read(path, *args, **kwargs):
        text = real(path, *args, **kwargs)
        time.sleep(0.1)  # iki yazma da eski dosyayı okuyabilsin
        return text

    keys.save_value("BASKA", "1")
    monkeypatch.setattr(Path, "read_text", slow_read)
    threads = [threading.Thread(target=keys.save_value, args=pair) for pair in ((keys.FREE_NAME, GOOD), ("VELA_VERI_ANAHTARI", "veri"))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert set(file_text().splitlines()) == {"BASKA=1", f"GEMINI_API_KEY={GOOD}", "VELA_VERI_ANAHTARI=veri"}
