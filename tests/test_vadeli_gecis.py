"""G-1520: petrol, gaz ve tahıl vadelilerinde sözleşme geçişi getiriyi saptırır; test sonucu ve grafik bunu söyler."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_factor_api import BASE, OWN
from test_research_api import start, wait_done
from vela.data.rates import _REPO_RATES_DIR
from vela.data.symbols import load_symbols
from vela.indicators import coverage
from vela.web.app import create_app

PLAIN = '@strateji(ad="Ortalama")\ndef u(f, g, p):\n    o = g.sma(50)\n    return f.close > o, f.close < o\n'
LEVERAGED = '@strateji(ad="Kat")\ndef k(f, g, p):\n    return vadeli(1.0 * (f.close > g.sma(50)))\n'
SPLICED = ["BZ=F", "CL=F", "NG=F", "ZC=F", "ZW=F"]


def bars():
    index = pd.bdate_range("2001-01-02", "2009-12-31", name="date")
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0.0002, 0.012, len(index)))), index=index)
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close, "volume": 1000.0})


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2008-01-01")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(_REPO_RATES_DIR))  # vadeli faizsiz ölçülmez (G-1512)
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))
    source = lambda ticker, start, end: bars().loc[start:end]  # noqa: E731
    return TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=str(tmp_path / "s.sqlite")),
                      base_url=BASE)


def rolls(notes):
    return [note for note in notes if note.startswith("Vadeli seri: ")]


def test_note_names_the_symbol_the_fund_and_the_measured_gap():
    note, = coverage.roll_notes(["CL=F"])
    assert note.startswith("Vadeli seri: CL=F ") and "sözleşme geçişi" in note
    assert "gerçek fondan (USO) yılda yaklaşık 10 puan fazla" in note
    assert "gerçek fondan (UNG) yılda yaklaşık 25 puan fazla" in coverage.roll_notes(["NG=F"])[0]
    assert "gerçek fondan (BNO) yılda yaklaşık 1 puan az" in coverage.roll_notes(["BZ=F"])[0]  # Brent'te ters yönde


def test_only_oil_gas_and_grain_futures_warn():
    """Altın, gümüş, platin ve bakırın gerçek fonla farkı yılda en çok 1 puan; endeks vadelisi endeksi izler."""
    symbols = list(load_symbols()["symbol"])
    warned = [symbol for symbol in symbols if coverage.roll_notes([symbol])]
    assert sorted(warned) == SPLICED == sorted(coverage.ROLL_GAPS)
    assert all((coverage.roll_short_note(symbol) is not None) == (symbol in SPLICED) for symbol in symbols)


def test_a_basket_gets_one_note_with_every_gap():
    note, = coverage.roll_notes(["AAPL", "CL=F", "BZ=F", "CL=F"])
    assert note.startswith("Vadeli seri: CL=F, BZ=F ") and "(puan): CL=F +10, BZ=F −1." in note
    assert coverage.roll_notes(["AAPL", "GC=F"]) == []


@pytest.mark.parametrize("symbol,count", [("CL=F", 1), ("GC=F", 0)])
@pytest.mark.parametrize("path", ["test", "batch", "portfolio", "compare"])
def test_every_test_page_warns(client, path, symbol, count):
    client.put("/api/watchlists/Benim", json={"symbols": [symbol]}, headers=OWN)
    body = {"test": {"symbol": symbol, "code": PLAIN}, "batch": {"universe": "Benim", "code": PLAIN},
            "portfolio": {"sleeves": [{"code": PLAIN, "symbol": symbol, "weight": 50}] * 2},
            "compare": {"symbol": symbol, "strategies": [{"code": PLAIN}, {"code": PLAIN}]}}[path]
    answer = client.post(f"/api/strategy/{path}", json=body, headers=OWN)
    assert answer.status_code == 200, answer.text
    assert len(rolls(answer.json()["notes"])) == count


def test_workshop_result_carries_the_warning(client):
    def missing(symbol):
        answer = start(client, universe="", symbols=[symbol], source="kendi", code=PLAIN, budget=1)
        data = wait_done(client, answer.json()["session_id"])
        assert data["period"]["missing"] == data["candidates"][0]["result"].get("missing", [])
        return data["period"]["missing"]
    assert len(rolls(missing("NG=F"))) == 1 and missing("GC=F") == []


def test_layered_strategy_says_it_once(client):
    def notes(symbol):
        answer = client.post("/api/strategy/test", json={"symbol": symbol, "code": LEVERAGED}, headers=OWN)
        assert answer.status_code == 200, answer.text
        return answer.json()["notes"]
    old = "en yakın vadelerin birleşimidir"
    assert len(rolls(notes("CL=F"))) == 1 and not any(old in note for note in notes("CL=F"))
    assert rolls(notes("GC=F")) == [] and sum(old in note for note in notes("GC=F")) == 1


def test_chart_answer_has_a_short_note(client):
    def note(symbol, timeframe="1d"):
        return client.get("/api/candles", params={"symbol": symbol, "timeframe": timeframe}).json()["roll_note"]
    assert note("ZW=F") == coverage.roll_short_note("ZW=F") == note("ZW=F", "1w")
    assert note("ZW=F").startswith("Vadeli seri: ") and "10 puan fazla" in note("ZW=F")
    assert note("GC=F") is None and note("AAPL") is None
