"""Sonuç dosyası kilitliyken biten test sonucu kaybolmaz (G-1396)."""

import sqlite3

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from vela.results import db
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
MA = '@strateji(ad="Ortalama", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
SYMBOLS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS"]


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


def runner(code, frames, params=None, **kwargs):
    strategy = compile_strategy(code)
    return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
            "positions": {symbol: strategy.positions(df) for symbol, df in frames.items()}, "errors": {},
            "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    watchlists.save_watchlist("Bankalar", SYMBOLS)
    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE, headers={"Origin": BASE}, raise_server_exceptions=False)


@pytest.fixture
def locked(monkeypatch):
    def refuse(path):
        raise sqlite3.OperationalError("database is locked")

    return lambda: monkeypatch.setattr(db, "_get_connection", refuse)


REQUESTS = {
    "/api/strategy/test": {"symbol": "GARAN.IS", "code": MA},
    "/api/strategy/batch": {"universe": "Bankalar", "code": MA},
    "/api/strategy/portfolio": {"sleeves": [{"code": MA, "universe": "Bankalar"}, {"code": MA, "symbol": "GARAN.IS"}]},
}


@pytest.mark.parametrize("url", REQUESTS)
def test_finished_result_is_shown_even_if_the_trial_cannot_be_written(client, locked, url):
    before = client.post(url, json=REQUESTS[url])
    assert before.status_code == 200, before.text
    assert before.json()["trials"] > 0 and db.UNCOUNTED_NOTE not in before.json()["notes"]
    locked()
    after = client.post(url, json=REQUESTS[url])
    assert after.status_code == 200, after.text
    assert after.json()["trials"] is None and db.UNCOUNTED_NOTE in after.json()["notes"]


def test_uncounted_look_at_the_final_period_is_not_shown(client, locked):
    """Final dönemine bakış sayılamıyorsa sonuç gösterilmez: sayaç eksik kalmasın."""
    body = {**REQUESTS["/api/strategy/test"], "period": "final"}
    assert client.post(final_url(client), json=body).status_code == 200
    locked()
    response = client.post(final_url(client), json=body)
    assert response.status_code == 503 and "bakış sayılamadı" in response.json()["detail"]


def test_results_file_is_waited_for_as_long_as_the_history(tmp_path):
    connection = db._get_connection(str(tmp_path / "s.sqlite"))
    try:
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 30_000
    finally:
        connection.close()
