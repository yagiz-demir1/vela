"""G-094 kabul testi: strateji testi API'si (Claude yazdı, 01.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.strategies.sandbox  # noqa: F401

from vela.engine.backtest import run_backtest  # noqa: E402
from vela.results.db import count_trials  # noqa: E402
from vela.strategies.python_strategy import compile_strategy  # noqa: E402
from vela.web.app import create_app  # noqa: E402

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}

MA_CODE = '''
@strateji(ad="Ortalama üstü", parametreler={"pencere": 20})
def ortalama(f, g, p):
    ort = g.sma(p.pencere)
    return f.close > ort, f.close < ort
'''


def prices(n=300, seed=94):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-01", periods=n, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n)))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1000.0}, index=index)


def source(ticker, start, end):
    return prices()


@pytest.fixture(autouse=True)
def all_data_in_development_period(monkeypatch):
    """G-095: strateji testi sabit final sınırına uyar. Bu dosyanın verisi (2024–2025) bütünüyle geliştirme
    dönemi sayılsın diye sınır verinin sonrasına alınır; dönem davranışı tests/test_web_api.py'de test edilir."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")


@pytest.fixture
def app(tmp_path):
    return create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")


@pytest.fixture
def client(app):
    return TestClient(app, base_url=BASE)


def run(client, **body):
    payload = {"code": MA_CODE, "symbol": "THYAO.IS", **body}
    return client.post("/api/strategy/test", json=payload, headers=OWN)


def test_result_matches_the_engine(client, tmp_path):
    response = run(client, params={"pencere": 10}, cost_bps=5)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["name"] == "Ortalama üstü"
    assert data["params"] == {"pencere": 10}

    df = prices()
    positions = compile_strategy(MA_CODE).positions(df, pencere=10)
    expected = run_backtest(df["close"], positions, cost_bps=5)["equity"]
    equity = data["equity"]
    assert len(equity) == len(df)
    assert equity[0]["time"] == int(df.index[0].timestamp())
    assert equity[-1]["value"] == pytest.approx(float(expected.iloc[-1]), rel=1e-9)
    assert data["metrics"]["total_return"] == pytest.approx(float(expected.iloc[-1] / expected.iloc[0] - 1), rel=1e-9)
    bench = run_backtest(df["close"], pd.Series(1, index=df.index), cost_bps=5)["equity"]
    assert data["benchmark"]["total_return"] == pytest.approx(float(bench.iloc[-1] / bench.iloc[0] - 1), rel=1e-9)
    assert len(data["benchmark_equity"]) == len(df)
    for key in ("annual_return", "annual_volatility", "sharpe", "max_drawdown", "trades", "hit_rate"):
        assert key in data["metrics"]
    assert data["lookahead"] == []


def test_trades_list_and_null_for_open_trade(client):
    data = run(client).json()
    trades = data["trades"]
    assert trades, "en az bir işlem olmalı"
    first = trades[0]
    assert set(first) == {"giris_tarihi", "giris_fiyati", "cikis_tarihi", "cikis_fiyati", "yon", "getiri", "gun"}
    assert first["giris_tarihi"][:4] == "2024" and first["yon"] == "uzun"
    open_trades = [t for t in trades if t["cikis_tarihi"] is None]
    assert len(open_trades) <= 1 and all(t["cikis_fiyati"] is None for t in open_trades)


def test_every_test_is_counted_as_a_trial(client, tmp_path):
    first = run(client).json()
    second = run(client, params={"pencere": 30}).json()
    assert (first["trials"], second["trials"]) == (1, 2)
    assert count_trials(str(tmp_path / "sonuclar.sqlite"), "gelistirme", source="ekran") == 2


def test_strategy_errors_are_400_with_the_message(client):
    response = run(client, code="import os\n" + MA_CODE)
    assert response.status_code == 400
    assert "İzin verilmeyen içe aktarma: os" in response.json()["detail"]
    syntax = run(client, code=MA_CODE.replace("return f.close > ort", "return f.close >"))
    assert syntax.status_code == 400 and "satır" in syntax.json()["detail"]


def test_lookahead_is_reported(client):
    code = '''
@strateji(ad="Yarını bilen")
def yarin(f, g, p):
    y = f.close.shift(-1)
    return (y > f.close).fillna(False), (y < f.close).fillna(False)
'''
    data = run(client, code=code).json()
    assert len(data["lookahead"]) > 0
    assert all(len(day) == 10 for day in data["lookahead"])  # YYYY-AA-GG


def test_unknown_symbol_404_and_only_daily_timeframe(client):
    assert run(client, symbol="YOKBOYLE").status_code == 404
    response = run(client, timeframe="1h")
    assert response.status_code == 400 and "günlük" in response.json()["detail"]


def test_requests_from_other_sites_are_refused(app, tmp_path):
    client = TestClient(app, base_url=BASE)
    body = {"code": MA_CODE, "symbol": "THYAO.IS"}
    assert client.post("/api/strategy/test", json=body, headers={"Origin": "https://kotu.example"}).status_code == 403
    assert client.post("/api/strategy/test", json=body, headers={"Origin": "null"}).status_code == 403
    assert client.post("/api/strategy/test", json=body,
                       headers={"Origin": "http://127.0.0.1:9999"}).status_code == 403  # başka port
    # DNS yeniden bağlama: başka bir ad bu bilgisayarı gösterse bile Host kabul edilmez.
    rebinding = TestClient(app, base_url="http://kotu.example:8000")
    assert rebinding.post("/api/strategy/test", json=body,
                          headers={"Origin": "http://kotu.example:8000"}).status_code == 403
    assert count_trials(str(tmp_path / "sonuclar.sqlite"), "gelistirme", source="ekran") == 0
    localhost = TestClient(app, base_url="http://localhost:8000")
    assert localhost.post("/api/strategy/test", json=body,
                          headers={"Origin": "http://localhost:8000"}).status_code == 200


def test_form_posts_cannot_run_code(client):
    """Başka sitenin formu JSON gönderemez; JSON olmayan gövde kabul edilmez."""
    response = client.post("/api/strategy/test", content="code=x&symbol=THYAO.IS", headers={
        **OWN, "Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code in (400, 415, 422)
