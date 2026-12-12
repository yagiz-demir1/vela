"""Ayarlar → Veri (10.12): son güncelleme anı ve "Şimdi güncelle" (depodaki bütün sembolleri yeniden indirir)."""

import time

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from vela.web.app import create_app

INDEX = pd.bdate_range("2025-01-01", "2026-12-07", name="date")


def make_client(tmp_path, calls, failing=()):
    def source(ticker, start, end):
        calls.append(ticker)
        if ticker in failing:
            raise RuntimeError("kaynak cevap vermedi")
        close = np.linspace(100, 200, len(INDEX))
        return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1.0},
                            index=INDEX)
    return TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")


def wait_until_done(client) -> dict:
    for _ in range(200):
        state = client.get("/api/veri-guncelleme").json()
        if not state["is"]["calisiyor"]:
            return state
        time.sleep(0.02)
    raise AssertionError("güncelleme bitmedi")


def test_status_of_empty_store(tmp_path):
    state = make_client(tmp_path, []).get("/api/veri-guncelleme").json()
    assert state["sembol_sayisi"] == 0 and state["son_guncelleme"] is None
    assert state["is"]["calisiyor"] is False


def test_refresh_downloads_every_stored_symbol_even_if_fresh(tmp_path):
    calls: list[str] = []
    client = make_client(tmp_path, calls, failing={"ASELS.IS"})
    for symbol in ("THYAO.IS", "ASELS.IS"):
        client.get("/api/candles", params={"symbol": symbol, "timeframe": "1d"})
    before = client.get("/api/veri-guncelleme").json()
    assert before["sembol_sayisi"] == 1  # ASELS indirilemedi: depoda yok
    assert before["son_guncelleme"] > time.time() * 1000 - 60_000  # ms, şimdiye yakın
    calls.clear()

    started = client.post("/api/veri-guncelleme").json()
    assert started["is"]["toplam"] == 1
    done = wait_until_done(client)
    assert calls == ["THYAO.IS"]  # taze olsa da yeniden indirildi
    assert done["is"]["biten"] == 1 and done["is"]["hatalar"] == {}
    assert done["is"]["bitti"] is not None


def test_refresh_errors_are_listed(tmp_path):
    calls: list[str] = []
    failing = set()
    client = make_client(tmp_path, calls, failing=failing)
    client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "1d"})
    failing.add("THYAO.IS")
    client.post("/api/veri-guncelleme")
    done = wait_until_done(client)
    assert "kaynak cevap vermedi" in done["is"]["hatalar"]["THYAO.IS"]


def test_refresh_only_from_own_page(tmp_path):
    client = make_client(tmp_path, [])
    answer = client.post("/api/veri-guncelleme", headers={"origin": "http://kotu.site"})
    assert answer.status_code == 403


def test_status_includes_the_data_pack(tmp_path):
    """G-621: Ayarlar → Veri veri paketinin durumunu da gösterir (anahtar yoksa paket kapalı)."""
    from vela.data import pack, pack_sync

    state = make_client(tmp_path, []).get("/api/veri-guncelleme").json()
    assert state["paket"]["tarih"] is None and state["paket"]["anahtar"] is False
    pack.write(pack_sync.default_dir(), {"AAA": pd.DataFrame(
        {"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [1.0]},
        index=pd.DatetimeIndex(["2026-12-08"]))}, pd.Timestamp("2026-12-08"))
    state = make_client(tmp_path, []).get("/api/veri-guncelleme").json()
    assert state["paket"]["tarih"] == "2026-12-08" and state["paket"]["sembol"] == 1 and state["paket"]["bayt"] > 0
