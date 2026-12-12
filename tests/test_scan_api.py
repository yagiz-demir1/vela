"""G-101: Tarayıcı API'si (sahte kaynak; ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.web.app import create_app

FAILING = "SI=F"


def source(ticker, start, end):
    """Her emtianın sabit eğimli kapanışı: eğimi sembole göre artı ya da eksi; SI=F hata verir, NG=F kısa."""
    if ticker == FAILING:
        raise ConnectionError("sahte kaynak hatası")
    periods = 60 if ticker == "NG=F" else 400
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=periods, name="date")
    slope = 0.2 if sum(map(ord, ticker)) % 2 == 0 else -0.2
    close = pd.Series(100 + slope * np.arange(periods), index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo"))


def scan(client, condition, universe="Emtia"):
    return client.get("/api/scan", params={"condition": condition, "universe": universe})


def test_scan_lists_symbols_meeting_the_condition_with_columns(client):
    data = scan(client, "close > 0").json()
    assert data["total"] == 9 and data["count"] == 8 and len(data["results"]) == 8  # SI=F verisi yok
    assert set(data["errors"]) == {FAILING}
    row = next(r for r in data["results"] if r["symbol"] == "GC=F")
    assert set(row) == {"symbol", "name", "date", "close", "degisim", "rsi14", "sma200_uzaklik", "puan"}
    assert row["name"] and isinstance(row["close"], float)
    short = next(r for r in data["results"] if r["symbol"] == "NG=F")
    assert short["sma200_uzaklik"] is None  # 60 gün: 200 günlük ortalama hesaplanamaz
    assert short["puan"] is None and 0 <= row["puan"] <= 69  # G-603: puan 78 mumdan sonra


def test_scan_condition_filters(client):
    rising = scan(client, "close > shift(close, 1)").json()["results"]
    falling = scan(client, "close < shift(close, 1)").json()["results"]
    assert rising and falling and not ({r["symbol"] for r in rising} & {r["symbol"] for r in falling})
    assert all(r["degisim"] > 0 for r in rising) and all(r["degisim"] < 0 for r in falling)
    assert scan(client, "close < 0").json()["count"] == 0


@pytest.mark.parametrize("condition, words", [("close >", "formül"), ("close + 1", "mantıksal"),
                                              ("__import__('os')", "formül")])
def test_bad_condition_is_400_with_message(client, condition, words):
    response = scan(client, condition)
    assert response.status_code == 400 and words in response.json()["detail"].lower()


def test_unknown_universe_and_empty_condition(client):
    assert scan(client, "close > 0", universe="YOK").status_code == 400
    assert scan(client, "").status_code in (400, 422)
