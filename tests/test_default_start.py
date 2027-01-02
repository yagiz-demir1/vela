"""G-1162: gün seçilmezse testler 01.01.1995'te başlar; eski yıllar sadece göstergeleri ısıtır. Ağa çıkılmaz."""

import sqlite3
import time
from contextlib import closing

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from vela.data.history import DEFAULT_START_NOTE, default_test_start
from vela.research import store
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
SLOW = '@strateji(ad="Uzun ortalama")\ndef o(f, g, p):\n    return f.close > g.sma(200), f.close < g.sma(200)\n'
FIRST = {"^GDAXI": "1987-12-30", "^NDX": "1985-10-01"}
FIRST_DAY = "1995-01-02"  # 1995'in ilk iş günü


def candles(ticker, start=None, end=None):
    index = pd.bdate_range(FIRST.get(ticker, "2000-01-03"), "2006-12-29", name="date")
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close, "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2005-01-03")
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=candles, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite", research_runner=runner)
    client = TestClient(app, base_url=BASE)
    for name, symbols in {"Endeks": ["^GDAXI", "^NDX"], "Karışık": ["^GDAXI", "SAP.DE"]}.items():
        assert client.put(f"/api/watchlists/{name}", json={"symbols": symbols}, headers=OWN).status_code == 200
    return client


def post(client, path, **body):
    answer = client.post(final_url(client) if body.get("period") == "final" else f"/api/strategy/{path}", json={"code": SLOW, **body}, headers=OWN)
    assert answer.status_code == 200, answer.text
    return answer.json()


def first_day(points):
    return pd.Timestamp(points[0]["time"], unit="s").date().isoformat()


def workshop(client, **body):
    answer = client.post("/api/research/start", headers=OWN, json={
        "universe": "", "symbols": ["^GDAXI"], "source": "kendi", "code": SLOW, "budget": 1, "request": "", **body})
    assert answer.status_code == 200, answer.text
    for _ in range(600):
        data = client.get(f"/api/research/{answer.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            return data
        time.sleep(0.05)
    raise AssertionError("oturum bitmedi")


def test_default_only_for_symbols_with_early_years():
    assert default_test_start(["^GDAXI", "^NDX"]) == "1995-01-01"
    assert default_test_start(["^GDAXI", "SAP.DE"]) is None and default_test_start(["AAPL"]) is None
    assert default_test_start(["^GDAXI"], native=False) is None and default_test_start([]) is None  # kur 2000'de başlar


def test_single_test_starts_in_1995_with_warm_indicators(client):
    result = post(client, "test", symbol="^GDAXI")
    assert first_day(result["equity"]) == FIRST_DAY == first_day(result["benchmark_equity"])
    assert DEFAULT_START_NOTE in result["notes"]
    assert result["range"] == {"start": None, "end": None}
    chosen = post(client, "test", symbol="^GDAXI", start="1995-01-01")
    assert chosen["metrics"] == result["metrics"] and DEFAULT_START_NOTE not in chosen["notes"]
    moves = [point["value"] for point in result["equity"][:150]]
    close = candles("^GDAXI")["close"]
    held = (close > close.rolling(200).mean())["1995-01-02":].iloc[:150]
    assert held.any() and len(set(moves)) > 1  # 200 günlük ortalama ilk günden hazır


def test_a_chosen_day_opens_the_old_years(client):
    assert first_day(post(client, "test", symbol="^GDAXI", start="1987-01-01")["equity"]) == "1987-12-30"
    assert first_day(post(client, "test", symbol="^GDAXI", end="1993-12-31")["equity"]) == "1987-12-30"  # bitiş daha eski
    assert first_day(post(client, "test", symbol="^GDAXI", cutoff="1994-01-03")["equity"]) == "1987-12-30"
    assert first_day(post(client, "test", symbol="^GDAXI", period="final", cutoff="1994-01-03")["equity"]) == "1994-01-03"


def test_other_symbols_do_not_change(client):
    result = post(client, "test", symbol="SAP.DE")
    assert first_day(result["equity"]) == "2000-01-03" and DEFAULT_START_NOTE not in result["notes"]


def test_periods_show_the_default_and_the_first_day(client):
    dax = client.get("/api/strategy/periods", params={"symbol": "^GDAXI"}).json()
    assert (dax["development"]["start"], dax["first_day"]) == (FIRST_DAY, "1987-12-30")
    sap = client.get("/api/strategy/periods", params={"symbol": "SAP.DE"}).json()
    assert sap["development"]["start"] == sap["first_day"] == "2000-01-03"


def test_compare_uses_the_same_days(client):
    result = post(client, "compare", symbol="^GDAXI", strategies=[{"code": SLOW}] * 2)
    assert result["start"] == FIRST_DAY and DEFAULT_START_NOTE in result["notes"]


@pytest.mark.parametrize("extra", [{}, {"cross": True}, {"risk": {"stop_atr": 3, "vol_target_pct": 15}}])
def test_batch_and_cross_test_match_the_single_test(client, extra):
    batch = post(client, "batch", universe="Endeks", **extra)
    assert batch["start"] == FIRST_DAY and DEFAULT_START_NOTE in batch["notes"]
    row = next(row for row in batch["rows"] if row["symbol"] == "^GDAXI")
    single = post(client, "test", symbol="^GDAXI", **{key: value for key, value in extra.items() if key == "risk"})
    for key in ("total_return", "sharpe", "max_drawdown"):
        assert row[key] == pytest.approx(single["metrics"][key])
    assert row["bench_total_return"] == pytest.approx(single["benchmark"]["total_return"])
    mixed = post(client, "batch", universe="Karışık")
    assert mixed["start"] == "2000-01-03" and DEFAULT_START_NOTE not in mixed["notes"]


def test_portfolio_starts_in_1995(client):
    sleeves = [{"code": SLOW, "symbol": symbol, "weight": 50} for symbol in ("^GDAXI", "^NDX")]
    answer = client.post("/api/strategy/portfolio", json={"sleeves": sleeves}, headers=OWN).json()
    assert answer["start"] == FIRST_DAY and answer["notes"].count(DEFAULT_START_NOTE) == 1


def test_workshop_starts_in_1995_and_says_so(client):
    data = workshop(client)
    result = data["candidates"][0]["result"]
    assert data["session"]["start_date"] == "1995-01-01" and data["period"]["start"] == FIRST_DAY
    assert (result["first_date"], result["warm_from"]) == (FIRST_DAY, "1987-12-30")
    curves = result["curves"]
    assert first_day(curves["equity"]) == first_day(curves["benchmark_equity"])  # al-tut ve şans testi aynı dönem
    assert data["period"]["early_missing"] is False
    early = workshop(client, start="1987-01-01")
    assert early["candidates"][0]["result"]["first_date"] == "1987-12-30"
    assert workshop(client, symbols=["SAP.DE"])["session"]["start_date"] is None
    assert workshop(client, assumptions={"currency": "USD"})["session"]["start_date"] is None


def test_old_sessions_are_not_changed(client, tmp_path):
    """Eski oturumun günü boştur: sonucu, dönemi ve şans olasılığı değişmez; 1995'ten denenmiş sayılmaz."""
    db = str(tmp_path / "s.sqlite")
    old = workshop(client, start="1987-01-01")["session"]["id"]
    with closing(sqlite3.connect(db)) as conn:  # G-1162'den önceki kayıt: gün yok
        conn.execute("UPDATE research_sessions SET start_date = NULL WHERE id = ?", (old,))
        conn.commit()
    before = client.get(f"/api/research/{old}").json()
    assert before["session"]["start_date"] is None and before["period"]["start"] == "1987-12-30"
    assert store.tried_codes(db, ["^GDAXI"], "kendi") == {SLOW}
    assert store.tried_codes(db, ["^GDAXI"], "kendi", start_date="1995-01-01") == set()
    new = workshop(client)["candidates"][0]
    after = client.get(f"/api/research/{old}").json()
    assert after["candidates"][0]["result"] == before["candidates"][0]["result"] and after["period"] == before["period"]
    (_, first), (_, second) = store.timings(db)  # şans testi: her deneme kendi haftalarıyla, ortak takvimde
    assert first[0] < second[0] and first[0] + len(first[1]) == second[0] + len(second[1])
    assert after["trials"] == 2 and new["chance_p"] is not None and after["candidates"][0]["chance_p"] is not None
