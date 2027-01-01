"""G-1161: karşılaştırma endekslerinin 2000 öncesi yılları; geç başlayan yardımcı seri sessizce geçilmez, uyarı olur."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_research_api import BASE, OWN, start, wait_done
from vela.data import history, rates
from vela.indicators import coverage
from vela.indicators.relative import INDEXES
from vela.research import store
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many
from vela.web.app import create_app

GUC = '@strateji(ad="Güç")\ndef u(f, g, p):\n    r = g.goreli_guc(2, 50)\n    return r > 0, r < 0\n'
PLAIN = '@strateji(ad="Ortalama")\ndef u(f, g, p):\n    o = g.sma(50)\n    return f.close > o, f.close < o\n'
FIRST = {"^GSPC": "2000-01-03"}  # bu testlerde S&P 500 geç başlar (indirme yarım kalmış)


def candles(ticker, first=None):
    index = pd.bdate_range(first or FIRST.get(ticker, "1987-12-30"), "2006-12-29", name="date")
    steps = np.random.default_rng(sum(map(ord, ticker))).normal(0.0002, 0.012, len(index))
    close = 100 * np.exp(np.cumsum(steps))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close, "volume": 0.0},
                        index=index)  # aralıklı mum: düz mum ayrıca uyarı verir (G-1240)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2005-01-01")
    source = lambda ticker, start, end: candles(ticker).loc[start:end]  # noqa: E731
    return TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=str(tmp_path / "s.sqlite")),
                      base_url=BASE)


def test_comparison_indexes_start_before_2000():
    early = {ticker for ticker, _ in INDEXES.values() if ticker} - {"XU100.IS"}  # BIST: Yahoo'da 1997, faizi 2002
    assert early == set(history.EARLY_STARTS)
    assert all(history.history_start(ticker) <= "1987-12-30" for ticker in early)
    assert history.history_start("XU100.IS") == history.DEFAULT_START


@pytest.mark.parametrize("ticker", sorted(history.EARLY_STARTS))
def test_idle_cash_has_a_rate_from_the_first_day(ticker):
    known = rates.load_history(rates.currency_of(ticker), rates._REPO_RATES_DIR)
    assert known.index[0] <= pd.Timestamp(history.EARLY_STARTS[ticker])
    assert known.index.is_monotonic_increasing and known.index.is_unique and known["1985":"1999"].between(0, 20).all()


def test_late_index_is_reported_by_the_strategy_process():
    late = run_strategy_code(GUC, candles("^GDAXI"), symbol="^GDAXI", read_daily=candles)["late_series"]
    assert late == {"S&P 500": "2000-01-04"}  # başka piyasa: ilk kapanış ertesi gün bilinir
    many = run_strategy_code_many(GUC, {"^GDAXI": candles("^GDAXI"), "AAPL": candles("AAPL", "2003-01-02")},
                                  read_daily=candles)
    assert many["late_series"] == {"S&P 500": "2000-01-04"}
    full = run_strategy_code(GUC, candles("^GDAXI"), symbol="^GDAXI", read_daily=lambda t: candles(t, "1987-12-30"))
    assert coverage.late_notes(full["late_series"], "1987-12-30") == []
    assert run_strategy_code(PLAIN, candles("^GDAXI"))["late_series"] == {}


def test_late_macro_series_is_reported(tmp_path, monkeypatch):
    (tmp_path / "USD.csv").write_text("date,annual_pct\n1996-02-01,5\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path))
    code = '@strateji(ad="f")\ndef u(f, g, p):\n    r = g.%s()\n    return r > 0, r < 0\n'
    assert run_strategy_code(code % "faiz_usd", candles("^GDAXI"))["late_series"] == {"Politika faizi – ABD": "1996-02-01"}
    assert run_strategy_code(code % "faiz_eur", candles("^GDAXI"))["late_series"] == {"Politika faizi – Euro bölgesi": None}


def test_notes_compare_with_the_first_measured_day():
    late = {"S&P 500": "2000-01-04", "Politika faizi – ABD": None}
    missing, index = coverage.late_notes(late, "1995-01-02")
    assert index.startswith("Eksik veri: S&P 500 serisi 04.01.2000 gününde başlıyor, test 02.01.1995 gününde.")
    assert missing.startswith("Eksik veri: Politika faizi – ABD serisi için bu dönemde veri yok")
    assert coverage.late_notes({"S&P 500": "2000-01-04"}, "1999-12-20") == []  # tatil payı
    assert coverage.late_notes({"S&P 500": "2000-01-04"}, "2001-01-01") == [] == coverage.late_notes(None, "2001-01-01")


def warnings(notes):
    return [note for note in notes if note.startswith("Eksik veri: S&P 500 ")]


@pytest.mark.parametrize("path,body", [
    ("test", {"symbol": "^GDAXI", "code": GUC}), ("batch", {"universe": "Benim", "code": GUC}),
    ("portfolio", {"sleeves": [{"code": GUC, "symbol": "^GDAXI", "weight": 50}, {"code": PLAIN, "symbol": "^GDAXI", "weight": 50}]}),
    ("compare", {"symbol": "^GDAXI", "strategies": [{"code": GUC}, {"code": PLAIN}]})])
def test_every_test_page_warns(client, tmp_path, monkeypatch, path, body):
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))
    client.put("/api/watchlists/Benim", json={"symbols": ["^GDAXI"]}, headers=OWN)
    answer = client.post(f"/api/strategy/{path}", json=body, headers=OWN)
    assert answer.status_code == 200, answer.text
    assert len(warnings(answer.json()["notes"])) == 1


def workshop(client, **body):
    answer = start(client, **{"universe": "", "symbols": ["^GDAXI"], "source": "kendi", "code": GUC, "budget": 1, **body})
    assert answer.status_code == 200, answer.text
    return wait_done(client, answer.json()["session_id"])


def test_workshop_warns_unless_the_start_day_is_after_the_series(client):
    data = workshop(client, start="1995-01-02")
    assert len(warnings(data["candidates"][0]["result"]["missing"])) == 1
    assert data["period"]["missing"] == data["candidates"][0]["result"]["missing"]
    later = workshop(client, start="2001-01-02")
    assert "missing" not in later["candidates"][0]["result"] and later["period"]["missing"] == []


def test_short_candidate_list_keeps_the_warning(client, tmp_path):
    session = workshop(client, start="1995-01-02")["session"]["id"]
    assert len(store.brief_candidates(str(tmp_path / "s.sqlite"), session)[0]["result"]["missing"]) == 1
