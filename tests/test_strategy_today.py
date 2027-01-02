"""G-1705: tek testte "bugün" açık pozisyon (`POST /api/strategy/today`); işlem listesine ek satır."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
INDEX = pd.bdate_range("2023-01-02", "2026-12-04", name="date")
LAST = "2026-12-04"


def source(ticker, start, end):
    trend = 1.0 if ticker == "GARAN.IS" else -1.0
    close = 300 + trend * np.arange(len(INDEX)) * 0.1
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-11-29")
    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    return TestClient(app, base_url=BASE)


def ask(client, path, symbol="GARAN.IS", **extra):
    response = client.post(path, json={"code": MA, "symbol": symbol, **extra}, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def test_today_returns_the_open_long_position_up_to_the_last_day(client):
    today = ask(client, "/api/strategy/today")
    assert today["as_of"] == LAST
    (trade,) = today["trades"]
    assert trade["yon"] == "uzun" and trade["cikis_tarihi"] is None
    # aynı testin devamı: giriş, geliştirme dönemindeki açık işlemin girişidir (getiri bugüne göre)
    tested = ask(client, "/api/strategy/test")["trades"][-1]
    assert (trade["giris_tarihi"], trade["giris_fiyati"]) == (tested["giris_tarihi"], tested["giris_fiyati"])
    assert trade["getiri"] > tested["getiri"]


def test_today_is_empty_when_the_strategy_is_in_cash(client):
    assert ask(client, "/api/strategy/today", symbol="AKBNK.IS") == {"as_of": LAST, "trades": []}


def test_today_is_not_counted_as_a_trial_or_a_look_and_not_written_to_history(client):
    ask(client, "/api/strategy/today", period="final")
    assert client.get("/api/strategy/final-looks").json()["count"] == 0
    assert client.get("/api/history").json() == []


def test_today_needs_our_own_page(client):
    body, other = {"code": MA, "symbol": "GARAN.IS"}, {"Origin": "http://example.com"}
    assert client.post("/api/strategy/today", json=body, headers=other).status_code == 403


def test_status_tab_is_gone(client):
    html = client.get("/").text
    assert 'id="sekme-bugun"' not in html and 'id="alt-bugun"' not in html
    assert client.post("/api/strategy/status", json={"code": MA, "universe": "x"}, headers=OWN).status_code == 404


def test_today_starts_where_the_test_starts_and_returns_only_position_figures(client):
    body = {"period": "final", "start": "2023-03-01"}  # sınırdan önce: test sınıra çeker
    (trade,) = ask(client, "/api/strategy/today", **body)["trades"]
    tested = ask(client, final_url(client), **body)["trades"][-1]
    assert trade["giris_tarihi"] == tested["giris_tarihi"] >= "2024-11-29"
    assert trade["en_kotu"] is trade["en_iyi"] is trade["net_getiri"] is trade["gun"] is None


def test_today_is_empty_for_a_strategy_that_looks_ahead(client):
    ahead = MA.replace("f.close > g.sma(p.n)", "f.close < f.close.shift(-1)").replace("f.close < g.sma(p.n)", "f.close > 1e9")
    assert ask(client, "/api/strategy/test", code=ahead)["lookahead"]
    assert ask(client, "/api/strategy/today", code=ahead) == {"as_of": LAST, "trades": []}


def test_today_does_not_repeat_the_codes_own_error(client):
    broken = MA.replace("    return", "    if len(f.close) > 600:\n        raise ValueError('kapanış ' + str(f.close.iloc[-1]))\n    return")
    answer = client.post("/api/strategy/today", json={"code": broken, "symbol": "GARAN.IS"}, headers=OWN)
    assert answer.status_code == 400 and answer.json()["detail"] == "Kod son güne kadar çalıştırılamadı."
