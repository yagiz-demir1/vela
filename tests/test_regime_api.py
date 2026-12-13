"""Piyasa rejimi uçları (07.12): grafikteki bölgeler (/api/regime) ve tek testte rejime göre sonuç. Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.metrics.regime import DOWN, FLAT, UP, market_regime
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'


def frame(ticker):
    """Önce yükselen, sonra düşen, sonra yatay giden fiyat (üç rejim de görünsün) + gürültü."""
    rng = np.random.default_rng(7)
    n = len(INDEX)
    drift = np.concatenate([np.full(n // 3, 0.002), np.full(n // 3, -0.002), np.zeros(n - 2 * (n // 3))])
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.004, n)))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close,
                         "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")  # bütün veri geliştirme dönemi
    app = create_app(source=lambda t, s, e: frame(t), store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    return TestClient(app, base_url=BASE)


def test_regime_endpoint_returns_segments_matching_the_calculation(client):
    response = client.get("/api/regime", params={"symbol": "AAPL"})
    assert response.status_code == 200, response.text
    body = response.json()
    expected = market_regime(frame("AAPL")["close"])
    assert body["current"] == expected.iloc[-1]
    assert {segment["regime"] for segment in body["segments"]} == {UP, DOWN, FLAT}
    # İlk bölge ilk rejimli günde başlar; bölgeler sıralı ve çakışmaz.
    assert body["segments"][0]["start"] == expected.first_valid_index().date().isoformat()
    ends = [(s["start"], s["end"]) for s in body["segments"]]
    assert all(a[1] < b[0] for a, b in zip(ends, ends[1:]))
    assert body["method"] and "200" in body["method"]
    shares = {row["regime"]: row["share"] for row in body["summary"]}
    assert sum(shares.values()) == pytest.approx(1.0)


def test_regime_endpoint_unknown_symbol(client):
    assert client.get("/api/regime", params={"symbol": "YOKBOYLE"}).status_code == 404


def test_strategy_test_reports_results_by_regime(client):
    body = {"symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme"}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    result = response.json()
    rows = result["regimes"]["rows"]
    assert [row["regime"] for row in rows] == [UP, DOWN, FLAT]
    assert all(row["days"] > 0 for row in rows)
    assert result["regimes"]["method"]
    # Rejimlerdeki getirilerin bileşimi, rejimli günlerdeki toplam getiriyi verir.
    equity = pd.Series([p["value"] for p in result["equity"]])
    regimes = market_regime(frame("GARAN.IS")["close"])
    first = regimes.first_valid_index()
    start = INDEX.get_loc(first)  # ilk rejimli günden sonraki getiriler sayılır
    expected = equity.iloc[-1] / equity.iloc[start] - 1
    combined = np.prod([1 + row["strategy_return"] for row in rows]) - 1
    assert combined == pytest.approx(expected, rel=1e-9)
    # Al-tut da aynı şekilde.
    bench = pd.Series([p["value"] for p in result["benchmark_equity"]])
    combined_bench = np.prod([1 + row["benchmark_return"] for row in rows]) - 1
    assert combined_bench == pytest.approx(bench.iloc[-1] / bench.iloc[start] - 1, rel=1e-9)
    # G-330: yıllık getiri, en büyük düşüş, yeterlilik, şans testi; ayrıca yüksek/düşük oynaklık satırları
    # (aynı isteğin cevabı; 13.12'de tek teste alındı).
    regimes = result["regimes"]
    assert regimes["min_days"] == 63
    for row in regimes["rows"]:
        for key in ("annual_strategy", "annual_benchmark", "max_drawdown", "enough", "p_value", "significant"):
            assert key in row
        if row["enough"]:
            assert 0 < row["p_value"] <= 1 and row["annual_strategy"] is not None
    vol = regimes["volatility"]
    assert "20 günlük" in vol["method"]
    assert [row["regime"] for row in vol["rows"]] == ["yuksek_oynaklik", "dusuk_oynaklik"]
    assert sum(row["days"] for row in vol["rows"]) > 0
