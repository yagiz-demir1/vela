"""08.12 optimizasyon: toplu test denemelerini tek seferde yazar (`log_trials`).

Önce her sembol için veritabanı ayrı açılıp ayrı kaydediliyordu: 100 sembolde 100 açma ve
100 kayıt onayı. Kayıtların içeriği ve sayısı aynı kalır; sadece tek işlemde yazılır.
"""

import sqlite3

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.results.db as db
from vela.results.db import count_trials, log_trial, log_trials
from vela.web.app import create_app

TRIALS = [
    {"ticker": "GARAN.IS", "strategy": "python:a", "params": {"n": 20}, "start": "2020-01-01", "end": "2024-01-01",
     "period": "gelistirme", "source": "ekran", "created_at": "2026-12-08T00:00:00+00:00"},
    {"ticker": "AKBNK.IS", "strategy": "python:a", "params": {"n": 50}, "start": "2020-01-01", "end": "2024-01-01",
     "period": "gelistirme", "source": "ekran", "created_at": "2026-12-08T00:00:01+00:00"},
    {"ticker": "ISCTR.IS", "strategy": "python:a", "start": "2020-01-01", "end": "2024-01-01", "period": "final",
     "created_at": "2026-12-08T00:00:02+00:00"},
]


def rows(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT created_at, ticker, strategy, params, start, end, period, source FROM trials "
                            "ORDER BY id").fetchall()


def test_log_trials_writes_the_same_rows_as_one_by_one(tmp_path):
    together, single = str(tmp_path / "birlikte.sqlite"), str(tmp_path / "tek_tek.sqlite")
    ids = log_trials(together, TRIALS)
    assert ids == [log_trial(single, trial) for trial in TRIALS] == [1, 2, 3]
    assert rows(together) == rows(single)
    assert count_trials(together, "gelistirme", source="ekran") == 2 and count_trials(together, "final") == 1


def test_log_trials_uses_one_connection_and_empty_list_writes_nothing(tmp_path, monkeypatch):
    opened = []
    real = db._get_connection
    monkeypatch.setattr(db, "_get_connection", lambda path: opened.append(path) or real(path))
    assert log_trials(str(tmp_path / "bos.sqlite"), []) == []
    assert opened == [] and not (tmp_path / "bos.sqlite").exists()
    log_trials(str(tmp_path / "a.sqlite"), TRIALS)
    assert len(opened) == 1


def test_failed_write_leaves_no_partial_trials(tmp_path):
    path = str(tmp_path / "a.sqlite")
    log_trial(path, TRIALS[0])
    with pytest.raises(sqlite3.Error):
        log_trials(path, [TRIALS[1], {**TRIALS[2], "ticker": object()}])  # ikinci satır yazılamaz
    assert len(rows(path)) == 1  # ya hepsi ya hiçbiri


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


CODE = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
OWN = {"Origin": "http://127.0.0.1:8000"}


def test_batch_writes_its_trials_in_one_go(tmp_path, monkeypatch):
    import vela.web.batch_api as batch_api

    database = str(tmp_path / "s.sqlite")
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=database),
                        base_url="http://127.0.0.1:8000")
    calls = []

    def counting(path, trials):
        calls.append(len(trials))
        return log_trials(path, trials)

    monkeypatch.setattr(batch_api, "log_trials", counting)
    batch = client.post("/api/strategy/batch", json={"code": CODE, "universe": "Emtia"}, headers=OWN)
    assert batch.status_code == 200, batch.text
    assert calls == [9] and len(batch.json()["rows"]) == 9
    assert count_trials(database, "gelistirme", source="ekran") == 9
