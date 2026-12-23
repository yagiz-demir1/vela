"""G-970: açılışta, gün içinde ve gecelik işlem yapan kendi kodu uygulamada: araştırma, final, parametre arama, tek test.

Kod gerçek kum havuzunda çalışır (ayrı süreç); veri sahte, ağa çıkılmaz."""

import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.ui import saved_strategies
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
GAP = ('@strateji(ad="Boşluk", parametreler={"d": 0.0}, zaman="gun_ici")\ndef b(f, g, p):\n'
       '    return f.open <= f.dun.close * (1 - p.d)\n')


def frame(ticker):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(INDEX))))
    opens = np.concatenate([[100.0], close[:-1]]) * (1 + rng.normal(0, 0.008, len(INDEX)))
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.004,
                         "low": np.minimum(opens, close) * 0.996, "close": close, "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    return TestClient(create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "d",
                                 results_db=tmp_path / "s.sqlite"), base_url=BASE)


def research(client, **body):
    started = client.post("/api/research/start", headers=OWN, json={
        "symbols": ["AAPL", "MSFT"], "code": GAP, "cost_bps": 5, **body})
    assert started.status_code == 200, started.text
    for _ in range(600):
        data = client.get(f"/api/research/{started.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            return data["candidates"]
        time.sleep(0.05)
    raise AssertionError("araştırma bitmedi")


def single(client, **body):
    return client.post("/api/strategy/test", headers=OWN, json={"symbol": "AAPL", "code": GAP, "cost_bps": 5, **body})


def test_own_code_trades_intraday_and_opens_its_final(client):
    candidate = research(client, source="kendi")[0]
    assert candidate["error"] is None and candidate["result"]["timing"] == "gun_ici"
    assert candidate["result"]["lookahead"] == []
    assert any("İşlem zamanı koddan" in note for note in candidate["result"]["notes"])
    final = client.post(f"/api/research/candidates/{candidate['id']}/final", headers=OWN)
    assert final.status_code == 200, final.text
    assert final.json()["timing"] == "gun_ici" and final.json()["first_date"] >= "2022-01-01"


def test_param_search_runs_every_combination(client):
    rows = research(client, source="parametre", ranges={"d": {"start": 0, "stop": 0.01, "step": 0.005}})
    assert [row["error"] for row in rows] == [None] * 3
    assert len({row["result"]["metrics"]["trades"] for row in rows}) == 3


def test_single_test_matches_hand_computed_returns(client):
    result = single(client)
    assert result.status_code == 200, result.text
    data, prices = result.json(), frame("AAPL").loc[:"2021-12-31"]
    entry = prices["open"] <= prices["close"].shift(1)
    growth = np.where(entry, prices["close"] / prices["open"] * (1 - 0.0005) ** 2, 1.0)
    assert data["timing"] == "gun_ici" and data["lookahead"] == []
    assert data["metrics"]["total_return"] == pytest.approx(growth.prod() - 1)
    assert data["metrics"]["trades"] == int(entry.sum()) == len(data["trades"])
    first = data["trades"][0]
    assert first["giris_tarihi"] == first["cikis_tarihi"] and first["gun"] == 0
    assert first["giris_fiyati"] == pytest.approx(prices["open"][entry].iloc[0])
    assert len(data["equity"]) == len(data["benchmark_equity"]) == len(prices)
    left = np.sort(growth)[:-5].prod() - 1  # G-1012: en kazançlı 5 gün nakitte
    assert data["without_best"]["trades"] == data["metrics"]["trades"]
    assert data["without_best"]["total_return"] == pytest.approx(left)


def test_consecutive_days_are_separate_trades_in_monte_carlo(client):
    data = single(client, code='@strateji(ad="Hep", zaman="gun_ici")\ndef h(f, g, p):\n    return f.open > 0\n').json()
    assert data["monte_carlo"]["trades"] == data["metrics"]["trades"] > 1000
    assert data["monte_carlo"]["shuffle"] is not None


def test_trade_list_shows_local_prices_when_measured_in_dollars(client):
    local = single(client, symbol="GARAN.IS").json()["trades"]
    dollars = single(client, symbol="GARAN.IS", assumptions={"currency": "USD"}).json()["trades"]
    assert [t["giris_fiyati"] for t in dollars] == [t["giris_fiyati"] for t in local]


@pytest.mark.parametrize("options", [
    {"cash": "rate"}, {"currency": "USD"}, {"costs": "liquidity"}, {"execution": "next_open"},
    {"limits": "market", "shorts": "market", "costs": "market"}])
def test_single_test_works_with_every_assumption(client, options):
    result = single(client, symbol="GARAN.IS", assumptions=options)
    assert result.status_code == 200, result.text
    assert result.json()["metrics"]["trades"] > 0


def test_risk_rules_and_close_only_sections_refuse_clearly(client):
    risk = single(client, risk={"stop_pct": 5})
    assert risk.status_code == 400 and "Risk kuralları" in risk.json()["detail"], risk.text
    file = saved_strategies.save_strategy(GAP)["file"]
    track = client.post("/api/paper", json={"strategy": file, "symbol": "AAPL"}, headers=OWN)
    assert track.status_code == 400 and "kapanışta" in track.json()["detail"]
    batch = client.post("/api/strategy/batch", json={"code": GAP, "universe": "Emtia"}, headers=OWN)
    assert batch.status_code == 400 and "açılış fiyatıyla işlem yapıyor" in batch.json()["detail"]
