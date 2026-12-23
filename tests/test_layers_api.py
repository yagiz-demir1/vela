"""G-1220, G-1221: katmanlı kod uygulamada: tek test, kendi kodunla araştırma, parametre arama, final.

Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2012-01-02", "2023-12-29", name="date")
SPOT_LAYER = ('@strateji(ad="Spot katmanı", parametreler={"n": 50})\ndef k(f, g, p):\n'
              '    return spot((f.close > g.sma(p.n)).astype(float))\n')
PLAIN = ('@strateji(ad="Düz", parametreler={"n": 50})\ndef k(f, g, p):\n'
         '    icerde = f.close > g.sma(p.n)\n    return icerde, ~icerde\n')
HEDGED = ('@strateji(ad="Korumalı", parametreler={"pay": 0.5})\ndef k(f, g, p):\n'
          '    riskli = f.close < g.sma(100)\n'
          '    return [spot(1.0), vadeli(-p.pay * riskli), opsiyon("satim", kullanim=95, vade=30, kosul=riskli)]\n')


def frame(ticker, start):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = INDEX[INDEX >= start]
    if ticker in ("^VIX", "^VXN"):
        index = index[index >= "2014-01-01"]
        close = 20 + 5 * np.sin(np.arange(len(index)) / 40)
    else:
        close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.011, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close, "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    return TestClient(create_app(source=lambda ticker, start, end: frame(ticker, "2012-01-02"), store_root=tmp_path / "d",
                                 results_db=tmp_path / "s.sqlite"), base_url=BASE)


def research(client, **body):
    started = client.post("/api/research/start", headers=OWN, json={
        "symbols": ["^NDX"], "source": "kendi", "code": HEDGED, "cost_bps": 5, "assumptions": {"cash": "rate"}, **body})
    assert started.status_code == 200, started.text
    for _ in range(900):
        data = client.get(f"/api/research/{started.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            return data
        time.sleep(0.05)
    raise AssertionError("araştırma bitmedi")


def single(client, code=HEDGED, **body):
    return client.post("/api/strategy/test", headers=OWN, json={
        "symbol": "^NDX", "code": code, "cost_bps": 5, "assumptions": {"cash": "rate"}, **body})


def comparable(result):
    return {key: result["metrics"][key] for key in ("total_return", "sharpe", "max_drawdown", "trades", "hit_rate")}


def test_spot_layer_gives_the_same_result_as_the_plain_strategy(client):
    layered, plain = single(client, SPOT_LAYER).json(), single(client, PLAIN).json()
    assert comparable(layered) == pytest.approx(comparable(plain), rel=1e-6)
    assert layered["benchmark"] == plain["benchmark"]
    assert layered["equity"][-1]["value"] == pytest.approx(plain["equity"][-1]["value"])
    assert [t["giris_tarihi"] for t in layered["trades"]] == [t["giris_tarihi"] for t in plain["trades"]]
    assert plain["layers"] is None and [row["kind"] for row in layered["layers"]["rows"]] == ["spot", "faiz"]


def test_spot_layer_matches_in_research_too(client):
    layered = research(client, code=SPOT_LAYER, symbols=["^NDX", "AAPL"])["candidates"][0]["result"]
    plain = research(client, code=PLAIN, symbols=["^NDX", "AAPL"])["candidates"][0]["result"]
    assert layered["benchmark"] == plain["benchmark"]
    assert layered["metrics"]["total_return"] == pytest.approx(plain["metrics"]["total_return"], rel=0.02)  # maliyetin yazıldığı gün
    assert layered["metrics"]["trades"] == plain["metrics"]["trades"]
    assert layered["details"]["exposure"] == pytest.approx(plain["details"]["exposure"])
    assert layered["cost"]["excess_at_double"] == pytest.approx(plain["cost"]["excess_at_double"], abs=0.05)


def test_hedged_strategy_in_the_single_test(client):
    answer = single(client)
    assert answer.status_code == 200, answer.text
    data = answer.json()
    assert [row["kind"] for row in data["layers"]["rows"]] == ["spot", "vadeli", "opsiyon", "faiz"]
    assert data["lookahead"] == [] and data["metrics"]["trades"] == len(data["trades"])
    assert {t["katman"] for t in data["trades"]} == {"spot", "vadeli", "satım opsiyonu"}
    text = " ".join(data["notes"])
    assert "Tahmini prim" in text and "VXN" in text and "Eksik veri: ^NDX için oynaklık verisi (VXN) 01.01.2014" in text
    assert "temettü" in text


def test_interest_is_always_counted(client):
    free, paid = single(client, assumptions={"cash": "none"}).json(), single(client).json()
    assert free["metrics"] == paid["metrics"] and free["assumptions"]["cash"] == "rate"
    assert any("faizsiz" in note for note in free["notes"])


def test_next_day_execution_shifts_the_layers(client):
    data = single(client, assumptions={"cash": "rate", "execution": "next_open"}).json()
    now = single(client).json()
    assert data["metrics"]["total_return"] != now["metrics"]["total_return"]
    assert any("ertesi günün kapanışında" in note for note in data["notes"])


def test_risk_rules_are_refused_with_a_reason(client):
    answer = single(client, risk={"stop_pct": 5})
    assert answer.status_code == 400 and "katmanlı" in answer.json()["detail"]


def test_symbol_without_volatility_index_needs_its_own(client):
    assert "oynaklik=" in single(client, symbol="AAPL").json()["detail"]
    own = HEDGED.replace("kosul=riskli)", "kosul=riskli, oynaklik=g.hv(30))")
    assert single(client, own, symbol="AAPL").status_code == 200


def test_foreign_currency_converts_the_result(client):
    local = single(client, SPOT_LAYER).json()
    euro, plain = (single(client, code, assumptions={"cash": "rate", "currency": "EUR"}).json() for code in (SPOT_LAYER, PLAIN))
    assert euro["metrics"]["total_return"] == pytest.approx(plain["metrics"]["total_return"], rel=1e-3)
    assert euro["metrics"]["total_return"] != pytest.approx(local["metrics"]["total_return"], rel=1e-3)


def test_research_report_final_and_chance_curve(client):
    data = research(client)
    candidate = data["candidates"][0]
    assert candidate["error"] is None, candidate["error"]
    result = candidate["result"]
    assert result["layers"]["rows"][1]["short"] and "alt" not in result
    assert candidate["chance_p"] is not None
    assert result["without_best"]["total_return"] < result["metrics"]["total_return"]
    final = client.post(f"/api/research/candidates/{candidate['id']}/final", headers=OWN)
    assert final.status_code == 200, final.text
    assert final.json()["first_date"] >= "2022-01-01" and final.json()["layers"]["rows"]


def test_start_day_cuts_the_layers(client):
    result = research(client, start="2018-01-01")["candidates"][0]["result"]
    assert result["first_date"] == "2018-01-01" and result["warm_from"] == "2012-01-02"


def test_parameter_search_over_the_hedge_size(client):
    data = research(client, source="parametre", ranges={"pay": {"start": 0, "stop": 1, "step": 0.5}})
    found = {c["code_params"]["pay"]: c["result"]["metrics"]["total_return"] for c in data["candidates"]}
    assert len(found) == 3 and len(set(found.values())) == 3



def test_option_only_strategy_counts_as_in_the_market(client):
    """Spot ve vadeli yokken de rejim tablosu ve Monte Carlo opsiyonun tutulduğu günleri görür."""
    code = ('@strateji(ad="Put", parametreler={})\ndef k(f, g, p):\n'
            '    return opsiyon("satim", kullanim=95, vade=30, kosul=f.close < g.sma(50), oynaklik=20.0)\n')
    body = single(client, code).json()
    assert body["monte_carlo"]["trades"] > 5
    assert max(row["in_market"] for row in body["regimes"]["rows"]) > 0.2
