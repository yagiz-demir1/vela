"""Alarmlar API'si (06.12, Yağız: ekrandan kullanılamayan G-133'ü ekrana getirmek). Ağa çıkılmaz.

Fiyat ve koşul alarmı kaydedilir, kontrol edilir, tetiklenen günler olay olarak listelenir; okunmamış sayısı
üst çubukta görünür. Strateji alarmı kayıtlı bir stratejinin sinyali değişince tetiklenir.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.ui import saved_strategies
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2026-11-02", "2026-12-04", name="date")
# Kapanış 100'den 120'ye düzenli çıkar: 110'u ilk geçtiği gün belli.
CLOSE = np.linspace(100, 120, len(INDEX))


def frame(ticker: str) -> pd.DataFrame:
    return pd.DataFrame({"open": CLOSE, "high": CLOSE * 1.01, "low": CLOSE * 0.99, "close": CLOSE,
                         "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path):
    app = create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite")
    return TestClient(app, base_url=BASE)


def add(client, **spec):
    return client.post("/api/alarms", json={"symbol": "AAPL", **spec}, headers=OWN)


def first_day_above(level: float) -> str:
    return INDEX[int(np.argmax(CLOSE > level))].date().isoformat()


def test_price_alarm_is_saved_listed_and_triggers_once_per_crossing(client):
    response = add(client, kind="fiyat", op="ustune", level=110, note="kırılım", created="2026-11-01")
    assert response.status_code == 200, response.text
    alarm = response.json()
    assert alarm["symbol"] == "AAPL" and alarm["active"] and alarm["text"] == "AAPL kapanışı 110 üstüne çıkınca"  # G-1498: henüz çalmadı
    assert [a["id"] for a in client.get("/api/alarms").json()["alarms"]] == [alarm["id"]]

    checked = client.post("/api/alarms/check", headers=OWN).json()
    assert checked["new_events"] == 1 and checked["unseen"] == 1
    events = client.get("/api/alarms/events").json()
    assert [(e["symbol"], e["date"]) for e in events] == [("AAPL", first_day_above(110))]
    assert client.post("/api/alarms/check", headers=OWN).json()["new_events"] == 0  # aynı gün iki kez sayılmaz

    assert client.post("/api/alarms/events/seen", headers=OWN).json()["unseen"] == 0
    assert client.get("/api/alarms").json()["unseen"] == 0


def test_condition_alarm_uses_the_formula_language(client):
    alarm = add(client, kind="kosul", formula="close > 115", created="2026-11-01").json()
    client.post("/api/alarms/check", headers=OWN)
    events = client.get("/api/alarms/events").json()
    assert [e["date"] for e in events] == [first_day_above(115)] and events[0]["alarm_id"] == alarm["id"]
    assert add(client, kind="kosul", formula="close >").status_code == 400  # bozuk formül Türkçe hata


def test_strategy_alarm_fires_when_the_saved_strategys_signal_changes(client):
    code = ('@strateji(ad="Yüzon üstü")\ndef s(f, g, p):\n    return f.close > 110, f.close < 110\n')
    saved = saved_strategies.save_strategy(code)
    alarm = add(client, kind="strateji", strategy=saved["file"], created="2026-11-01").json()
    assert alarm["text"].startswith("AAPL: Yüzon üstü")
    client.post("/api/alarms/check", headers=OWN)
    assert [e["date"] for e in client.get("/api/alarms/events").json()] == [first_day_above(110)]
    assert add(client, kind="strateji", strategy="olmayan").status_code == 404


def test_toggle_delete_and_errors(client):
    alarm = add(client, kind="fiyat", op="altina", level=105, repeat="bir_kez").json()
    off = client.post(f"/api/alarms/{alarm['id']}/active", json={"active": False}, headers=OWN).json()
    assert off["active"] is False
    assert client.post("/api/alarms/check", headers=OWN).json()["checked"] == 0  # kapalı alarm kontrol edilmez
    assert client.delete(f"/api/alarms/{alarm['id']}", headers=OWN).status_code == 200
    assert client.get("/api/alarms").json()["alarms"] == []
    assert client.delete(f"/api/alarms/{alarm['id']}", headers=OWN).status_code == 404
    assert add(client, kind="fiyat", op="ustune", level=-1).status_code == 400
    assert add(client, symbol="YOK.XX", kind="fiyat", op="ustune", level=1).status_code == 404


def test_changes_only_from_our_own_page(client):
    body = {"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 1}
    assert client.post("/api/alarms", json=body, headers={"Origin": "http://kotu.site"}).status_code == 403
    assert client.post("/api/alarms/check", headers={"Origin": "http://kotu.site"}).status_code == 403


def test_symbol_whose_data_fails_is_reported_and_others_continue(tmp_path):
    def source(ticker, start, end):
        if ticker == "MSFT":
            raise RuntimeError("yok")
        return frame(ticker)
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"),
                        base_url=BASE)
    client.post("/api/alarms", json={"symbol": "MSFT", "kind": "fiyat", "op": "ustune", "level": 1}, headers=OWN)
    add(client, kind="fiyat", op="ustune", level=110, created="2026-11-01")
    checked = client.post("/api/alarms/check", headers=OWN).json()
    assert checked["new_events"] == 1 and list(checked["errors"]) == ["MSFT"]


def test_same_open_alarm_is_refused(client):
    """G-1498: aynı kural iki kez kurulmaz; başka seviye, başka sembol ya da kapatılmış alarm engel değildir."""
    first = add(client, kind="fiyat", op="ustune", level=110)
    assert first.status_code == 200
    again = add(client, kind="fiyat", op="ustune", level=110.0, note="başka not")
    assert again.status_code == 409 and "zaten kurulu" in again.json()["detail"]
    assert add(client, kind="fiyat", op="altina", level=110).status_code == 200
    condition = add(client, kind="kosul", formula="close > 115")
    assert condition.json()["text"] == "AAPL: close > 115 doğru olunca"
    assert add(client, kind="kosul", formula="close > 115").status_code == 409
    client.post(f"/api/alarms/{first.json()['id']}/active", json={"active": False}, headers=OWN)
    assert add(client, kind="fiyat", op="ustune", level=110).status_code == 200
