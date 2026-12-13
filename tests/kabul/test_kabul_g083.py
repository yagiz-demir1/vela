"""G-083 kabul testi: izleme listeleri API'si (Claude yazdı, 30.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import json

import pytest
from fastapi.testclient import TestClient


from vela.data.symbols import select_symbols  # noqa: E402
from vela.web.app import create_app  # noqa: E402

BUILTIN = ["BIST30", "DAX40", "NASDAQ100", "Emtia"]


@pytest.fixture
def watchlist_file(tmp_path, monkeypatch):
    path = tmp_path / "izleme" / "izleme_listeleri.json"
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(path))
    return path


@pytest.fixture
def client(tmp_path, watchlist_file):
    app = create_app(store_root=tmp_path / "depo")
    return TestClient(app)


def lists(client) -> dict:
    response = client.get("/api/watchlists")
    assert response.status_code == 200
    return {item["name"]: item for item in response.json()}


def test_builtin_lists_come_first_and_are_marked(client):
    response = client.get("/api/watchlists").json()
    assert [item["name"] for item in response[:4]] == BUILTIN
    items = {item["name"]: item for item in response}
    assert items["BIST30"] == {"name": "BIST30", "symbols": select_symbols(index="BIST30"), "builtin": True}
    assert all(items[name]["builtin"] for name in BUILTIN)


def test_put_creates_then_updates_a_list(client, watchlist_file):
    response = client.put("/api/watchlists/Bankalar", json={"symbols": ["GARAN.IS"]})
    assert response.status_code == 200
    assert response.json() == {"name": "Bankalar", "symbols": ["GARAN.IS"], "builtin": False}
    assert lists(client)["Bankalar"]["symbols"] == ["GARAN.IS"]

    client.put("/api/watchlists/Bankalar", json={"symbols": ["GARAN.IS", "AKBNK.IS"]})
    assert lists(client)["Bankalar"]["symbols"] == ["GARAN.IS", "AKBNK.IS"]
    assert json.loads(watchlist_file.read_text(encoding="utf-8"))["Bankalar"] == ["GARAN.IS", "AKBNK.IS"]


def test_turkish_name_in_the_address(client):
    assert client.put("/api/watchlists/Türk bankaları", json={"symbols": ["ISCTR.IS"]}).status_code == 200
    assert lists(client)["Türk bankaları"]["symbols"] == ["ISCTR.IS"]


def test_unknown_symbol_is_rejected_and_nothing_is_saved(client, watchlist_file):
    response = client.put("/api/watchlists/Yanlış", json={"symbols": ["GARAN.IS", "YOKBOYLE"]})
    assert response.status_code == 400
    assert "YOKBOYLE" in response.json()["detail"]
    assert "Yanlış" not in lists(client)


@pytest.mark.parametrize("body", [{"symbols": "GARAN.IS"}, {"semboller": ["GARAN.IS"]}, ["GARAN.IS"]])
def test_malformed_body_is_rejected(client, body):
    assert client.put("/api/watchlists/Bozuk", json=body).status_code in (400, 422)
    assert "Bozuk" not in lists(client)


def test_builtin_lists_cannot_be_changed_or_deleted(client):
    assert client.put("/api/watchlists/BIST30", json={"symbols": ["GARAN.IS"]}).status_code == 400
    assert client.delete("/api/watchlists/BIST30").status_code == 400
    assert lists(client)["BIST30"]["symbols"] == select_symbols(index="BIST30")


def test_delete(client):
    client.put("/api/watchlists/Silinecek", json={"symbols": ["AAPL"]})
    assert client.delete("/api/watchlists/Silinecek").status_code == 200
    assert "Silinecek" not in lists(client)
    assert client.delete("/api/watchlists/Silinecek").status_code == 404


def test_lists_cannot_be_changed_with_a_simple_cross_site_form_post(client):
    # Başka bir sitenin formu sadece GET/POST gönderebilir; değiştiren istekler PUT/DELETE olmalı (KARARLAR 29.11).
    response = client.post("/api/watchlists/Form", data={"symbols": "AAPL"})
    assert response.status_code in (404, 405)
    assert "Form" not in lists(client)
