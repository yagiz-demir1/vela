"""G-117: sonuç geçmişi API'si ve testlerin kendiliğinden kaydı (ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
RSI = '@strateji(ad="Dip alımı", parametreler={"n": 14})\ndef d(f, g, p):\n    return g.rsi(p.n) < 35, g.rsi(p.n) > 60\n'


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close * 1.001, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE)


def single(client, code=MA, symbol="GARAN.IS", **extra):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme", **extra}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def test_every_kind_of_test_is_recorded(client):
    assert client.get("/api/history").json() == []
    one = single(client, assumptions={"execution": "next_open"})
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    batch = client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "İkili", "cost_bps": 10}).json()
    rows = client.get("/api/history").json()
    assert [row["kind"] for row in rows] == ["toplu", "tek"]  # en yeni önce
    assert [row["id"] for row in rows] == [batch["history_id"], one["history_id"]]

    tek = rows[1]
    assert tek["strategy"] == "Ortalama üstü" and tek["target"] == "GARAN.IS" and tek["period"] == "gelistirme"
    assert tek["assumptions"]["execution"] == "next_open" and tek["params"] == {"n": 20} and tek["cost_bps"] == 10
    assert tek["metrics"] == {key: one["metrics"][key] for key in
                              ("total_return", "sharpe", "max_drawdown", "trades", "real_total_return")}
    assert tek["benchmark"] == one["benchmark"]
    assert tek["start"] == "2016-01-01" and tek["end"] == "2023-12-29"
    assert tek["stats"]["n_days"] > 1000 and "code" not in tek

    toplu = rows[0]
    assert toplu["target"] == "İkili" and toplu["metrics"]["total_return"] == batch["summary"]["portfolio"]["total_return"]
    assert toplu["metrics"]["trades"] == sum(row["trades"] for row in batch["rows"])
    assert toplu["benchmark"] == batch["summary"]["benchmark"]

    full = client.get(f"/api/history/{one['history_id']}").json()
    assert full["code"] == MA
    assert client.get("/api/history/9999").status_code == 404


def test_failed_tests_are_not_recorded(client):
    bad = client.post("/api/strategy/test", headers=OWN, json={"symbol": "GARAN.IS", "timeframe": "1d",
                                                              "code": "import os\n" + MA})
    assert bad.status_code == 400
    assert client.get("/api/history").json() == []


def test_filters(client):
    single(client)
    single(client, code=RSI)
    single(client, symbol="AKBNK.IS")
    get = lambda **params: client.get("/api/history", params=params).json()  # noqa: E731
    assert [row["strategy"] for row in get(strategy="Dip alımı")] == ["Dip alımı"]
    assert len(get(target="GARAN.IS")) == 2 and len(get(kind="tek")) == 3 and get(kind="toplu") == []
    assert len(get(limit=2)) == 2
    assert client.get("/api/history", params={"limit": 0}).status_code == 422


def test_compare_returns_rows_in_the_requested_order_with_deflated_sharpe(client):
    a, b = single(client)["history_id"], single(client, code=RSI)["history_id"]
    response = client.post("/api/history/compare", json={"ids": [b, a]}, headers=OWN)
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["id"] for row in rows] == [b, a]
    assert rows[0]["strategy"] == "Dip alımı" and rows[0]["n_trials"] == 2
    assert all(0.0 <= row["deflated_sharpe"] <= 1.0 for row in rows)
    assert rows[1]["excess_return"] == pytest.approx(rows[1]["total_return"] - rows[1]["bench_total_return"])
    assert {"real_total_return", "bench_real_total_return"} <= set(rows[0])  # veri yoksa None
    assert client.post("/api/history/compare", json={"ids": [a, 9999]}, headers=OWN).status_code == 404
    assert client.post("/api/history/compare", json={"ids": []}, headers=OWN).status_code == 422
    assert client.post("/api/history/compare", json={"ids": list(range(1, 23))}, headers=OWN).status_code == 422


def test_delete_needs_our_own_page(client):
    rid = single(client)["history_id"]
    assert client.delete(f"/api/history/{rid}", headers={"Origin": "http://kotu.example"}).status_code == 403
    assert len(client.get("/api/history").json()) == 1
    assert client.delete(f"/api/history/{rid}", headers=OWN).status_code == 200
    assert client.get("/api/history").json() == []
    assert client.delete(f"/api/history/{rid}", headers=OWN).status_code == 404


def test_final_period_tests_are_recorded_as_final(client):
    body = single(client, period="final")
    row = client.get("/api/history").json()[0]
    assert row["id"] == body["history_id"] and row["period"] == "final" and row["start"] >= "2024-01-01"


def test_workshop_trials_are_listed_with_the_tests(client, tmp_path):
    """G-1190: atölye denemeleri `history` tablosuna yazılmaz; liste onları da gösterir (eskiler dahil), kopyalamadan."""
    from vela.research import store

    db = str(tmp_path / "sonuc.sqlite")

    def result(total, sharpe):
        return {"metrics": {"total_return": total, "sharpe": sharpe, "trades": 7},
                "benchmark": {"total_return": 0.1, "sharpe": 0.5}, "first_date": "2016-01-04", "last_date": "2023-12-29"}

    single(client)
    idea = store.create_session(db, "trend", ["^NDX"], "NASDAQ100", 5, 10.0, assumptions={"cash": "faiz"}, source="sablon")
    first = store.add_candidate(db, idea, "Dört vadeli ivme", "kod", result=result(0.4, 0.75))
    store.add_candidate(db, idea, "Bozuk", "kod", error="hata")  # sonuçsuz aday listeye girmez
    search = store.create_session(db, "", ["GARAN.IS"], "", 3, 10.0, source="parametre")
    store.add_candidate(db, search, "MA n=10", "kod", result=result(0.2, 0.3))
    best = store.add_candidate(db, search, "MA n=20", "kod", result=result(0.5, 0.9))
    store.add_candidate(db, search, "MA n=30", "kod", result=result(0.1, 0.1))

    rows = client.get("/api/history").json()
    assert [row["kind"] for row in rows] == ["parametre", "atolye", "tek"]  # en yeni önce
    found, trial = rows[0], rows[1]
    assert (trial["id"], trial["strategy"], trial["target"]) == (f"atolye-{first}", "Dört vadeli ivme", "NASDAQ100")
    assert (trial["session_id"], trial["candidate_id"]) == (idea, first)
    assert trial["metrics"]["sharpe"] == 0.75 and trial["start"] == "2016-01-04"
    assert (found["candidate_id"], found["strategy"], found["count"], found["target"]) == (best, "MA n=20", 3, "GARAN.IS")
    assert [row["kind"] for row in client.get("/api/history?kind=atolye").json()] == ["atolye"]
    assert [row["kind"] for row in client.get("/api/history?kind=tek").json()] == ["tek"]
    assert [row["kind"] for row in client.get("/api/history?limit=1").json()] == ["parametre", "atolye", "tek"]  # sınır kaynak başına
    # G-1200: al-tut'u riske göre geçen ve yeterli işlemi olan deneme "umut veren"; geleceğe bakan değil
    assert (found["promising"], trial["promising"]) == (True, True)
    peeking = {**result(0.4, 0.9), "lookahead": ["2020-01-02"]}
    store.add_candidate(db, idea, "Geleceğe bakan", "kod", result=peeking)
    store.add_candidate(db, idea, "Al-tut altı", "kod", result=result(0.4, 0.2))
    flags = {row["strategy"]: row["promising"] for row in client.get("/api/history?kind=atolye").json()}
    assert flags == {"Dört vadeli ivme": True, "Geleceğe bakan": False, "Al-tut altı": False}
    storage = client.get("/api/history/storage").json()
    assert storage["bytes"] > 0 and storage["warn"] is False and storage["limit"] == 500 * 1024 * 1024
    # tek işlemle şanslı ayar "en iyi" seçilmez; Sharpe'ı 0 olan ayar da eksik sayılmaz
    lucky = store.create_session(db, "", ["GARAN.IS"], "", 3, 10.0, source="parametre")
    few = result(0.9, 2.1)
    few["metrics"]["trades"] = 1
    store.add_candidate(db, lucky, "MA n=5", "kod", result=few)
    store.add_candidate(db, lucky, "MA n=6", "kod", result=result(-0.1, -0.4))
    flat = store.add_candidate(db, lucky, "MA n=7", "kod", result=result(0.0, 0.0))
    assert client.get("/api/history").json()[0]["candidate_id"] == flat
    from vela.results import history
    assert len(history.list_results(db)) == 1  # deneme sayısı hesapları (karşılaştırma) aynı kalır
