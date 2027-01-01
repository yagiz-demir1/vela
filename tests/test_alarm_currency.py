"""G-2258: çevrilmiş grafikten kurulan fiyat alarmı seviyesini grafiğin parasında karşılaştırır. Ağa çıkılmaz."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.ui import alarms
from vela.web import alarms_api
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2026-11-02", "2026-12-04", name="date")
CLOSE = np.linspace(300, 330, len(INDEX))
RATE = np.linspace(30, 60, len(INDEX))  # TL yükselirken dolar karşılığı 10'dan 5,5'e iner


@pytest.fixture
def prices():
    return {"THYAO.IS": CLOSE, "USDTRY=X": RATE}


@pytest.fixture
def client(tmp_path, prices, monkeypatch):
    def frame(ticker, start, end):
        close = prices.get(ticker, CLOSE)
        days = INDEX[:len(close)]
        return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1000.0}, index=days)

    monkeypatch.setattr(alarms_api, "now", lambda: datetime(2026, 12, 7, 23, tzinfo=UTC))
    app = create_app(source=frame, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite")
    return TestClient(app, base_url=BASE)


def add(client, **spec):
    return client.post("/api/alarms", json={"symbol": "THYAO.IS", "kind": "fiyat", "created": "2026-11-01", **spec}, headers=OWN)


def check(client):
    return client.post("/api/alarms/check", headers=OWN).json()


def test_level_is_compared_in_the_charts_currency(client):
    alarm = add(client, op="altina", level=8, currency="USD").json()
    assert alarm["currency"] == "USD" and alarm["text"] == "THYAO.IS kapanışı 8 USD altına inince"
    assert check(client)["new_events"] == 1
    [event] = client.get("/api/alarms/events").json()
    assert event["date"] == INDEX[int(np.argmax(CLOSE / RATE < 8))].date().isoformat()
    assert event["text"] == "THYAO.IS kapanışı 8 USD altına indi"


def test_own_currency_is_not_stored_and_stays_as_before(client):
    alarm = add(client, op="ustune", level=310, currency="TRY").json()
    assert "currency" not in alarm and alarm["text"] == "THYAO.IS kapanışı 310 üstüne çıkınca"
    assert check(client)["new_events"] == 1


def test_same_level_in_another_currency_is_another_alarm(client):
    assert add(client, op="ustune", level=310).status_code == 200
    assert add(client, op="ustune", level=310, currency="USD").status_code == 200
    assert add(client, op="ustune", level=310, currency="USD").status_code == 409


def test_rates_and_yields_refuse_another_currency(client):
    response = add(client, symbol="EURUSD=X", op="ustune", level=40, currency="TRY")
    assert response.status_code == 400 and "çevrilmez" in response.json()["detail"]


def test_day_waits_until_the_rate_is_known(client, prices):
    prices["USDTRY=X"] = RATE[:-1]  # son günün kuru henüz yok
    add(client, op="altina", level=5.55, currency="USD")  # yalnız son gün 5,5 altında
    assert check(client)["new_events"] == 0
    assert client.get("/api/alarms").json()["alarms"][0]["last_checked"] == INDEX[-2].date().isoformat()


def test_stale_rate_is_an_error_not_silence(client, prices):
    prices["USDTRY=X"] = RATE[:-8]
    add(client, op="altina", level=8, currency="USD")
    assert "kuru güncel değil" in check(client)["errors"]["THYAO.IS"]


def test_synced_alarm_keeps_its_currency():
    value = {"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 8.0, "currency": "USD", "note": "", "repeat": "her_sefer",
             "active": True, "created_at": "2026-11-01T00:00:00"}
    assert alarms.check_synced("a1", value) == value
    del value["currency"]
    assert alarms.check_synced("a1", value) == value
    with pytest.raises(ValueError):
        alarms.check_synced("a1", {**value, "currency": "XYZ"})


def test_old_alarms_keep_their_identity():
    """Kimliği olmayan eski alarmın kimliği değişseydi iki bilgisayarda iki kez görünürdü."""
    old = {"user": "ben", "symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 110.0, "note": "", "repeat": "her_sefer", "active": True,
           "created_at": "2026-11-01T00:00:00"}
    alarms._give_uids([old])
    assert old["uid"] == "9afea1e459a92f8a"
