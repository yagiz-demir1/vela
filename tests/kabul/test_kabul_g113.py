"""G-113 kabul testi: sonuç geçmişi ve karşılaştırma (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import sqlite3

import numpy as np
import pandas as pd
import pytest

import vela.results.history as history

from vela.results.db import log_trial  # noqa: E402
from vela.validation.dsr import expected_max_sharpe, probabilistic_sharpe  # noqa: E402


def entry(**changes) -> dict:
    base = {
        "kind": "tek", "strategy": "Ortalama kesişimi", "target": "THYAO.IS", "period": "gelistirme",
        "cost_bps": 10.0, "assumptions": {"execution": "next_open", "borrow_bps": 0.0, "currency": "local"},
        "params": {"hizli": 20, "yavas": 50},
        "metrics": {"total_return": 0.42, "sharpe": 1.1, "max_drawdown": -0.18, "trades": 7},
        "benchmark": {"total_return": 0.30, "sharpe": 0.8, "max_drawdown": -0.35},
        "stats": {"sr_daily": 0.07, "skew": -0.2, "kurt": 4.0, "n_days": 1500},
        "start": "2018-01-02", "end": "2024-11-28", "code": "@strateji(ad='Ortalama kesişimi')\ndef k(f, g, p): ...\n",
    }
    return {**base, **changes}


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "sonuc" / "sonuclar.sqlite")  # klasör yok: ilk kayıtta oluşturulmalı


def test_record_list_get_roundtrip(db):
    first = history.record_result(db, entry(created_at="2026-12-01T10:00:00+00:00"))
    second = history.record_result(db, entry(strategy="RSI dönüşü", target="BIST30", kind="toplu", params={},
                                             created_at="2026-12-02T10:00:00+00:00"))
    assert isinstance(first, int) and second != first
    rows = history.list_results(db)
    assert [row["id"] for row in rows] == [second, first]  # en yeni önce
    assert "code" not in rows[0]  # liste hafif: kod sadece get_result'ta
    expected = {key: value for key, value in entry(created_at="2026-12-01T10:00:00+00:00").items() if key != "code"}
    assert rows[1] == {"id": first, **expected}  # sözlükler JSON'dan geri sözlük olarak gelir
    full = history.get_result(db, first)
    assert full["code"] == entry()["code"] and full["metrics"]["trades"] == 7
    auto = history.get_result(db, history.record_result(db, entry()))
    assert pd.Timestamp(auto["created_at"]).tzinfo is not None  # verilmezse şimdi (UTC)


def test_list_filters_and_limit(db):
    ids = [history.record_result(db, entry(strategy=name, target=target, kind=kind, created_at=f"2026-12-0{day}T00:00:00+00:00"))
           for day, (name, target, kind) in enumerate([("A", "THYAO.IS", "tek"), ("A", "BIST30", "toplu"),
                                                      ("B", "THYAO.IS", "tek"), ("B", "THYAO.IS", "tarama")], start=1)]
    assert [r["id"] for r in history.list_results(db, strategy="A")] == [ids[1], ids[0]]
    assert [r["id"] for r in history.list_results(db, target="THYAO.IS", kind="tek")] == [ids[2], ids[0]]
    assert [r["id"] for r in history.list_results(db, limit=2)] == [ids[3], ids[2]]
    assert history.list_results(db, strategy="yok") == []


def test_missing_database_reads_as_empty_and_is_not_created(db, tmp_path):
    assert history.list_results(db) == []
    assert not (tmp_path / "sonuc").exists()
    with pytest.raises(KeyError):
        history.get_result(db, 1)


def test_delete(db):
    keep, drop = history.record_result(db, entry()), history.record_result(db, entry(strategy="Silinecek"))
    history.delete_result(db, drop)
    assert [r["id"] for r in history.list_results(db)] == [keep]
    with pytest.raises(KeyError):
        history.delete_result(db, drop)
    with pytest.raises(KeyError):
        history.get_result(db, drop)


@pytest.mark.parametrize("bad, message", [
    ({"kind": "baska"}, "kind"), ({"period": "yarin"}, "period"), ({"metrics": None}, "metrics"),
    ({"strategy": ""}, "strategy"), ({"cost_bps": -1}, "cost_bps"),
])
def test_invalid_entries_are_rejected(db, bad, message):
    with pytest.raises(ValueError, match=message):
        history.record_result(db, entry(**bad))
    missing = entry()
    del missing["target"]
    with pytest.raises(ValueError, match="target"):
        history.record_result(db, missing)
    assert history.list_results(db) == []


def test_stats_and_code_are_optional(db):
    rid = history.record_result(db, entry(stats=None, code=None))
    row = history.get_result(db, rid)
    assert row["stats"] is None and row["code"] is None


def test_daily_stats_from_equity():
    rng = np.random.default_rng(7)
    returns = pd.Series(rng.normal(0.0005, 0.01, 500))
    equity = (1 + returns).cumprod()
    stats = history.daily_stats(equity)
    daily = equity.pct_change().dropna()
    assert stats == {"sr_daily": pytest.approx(daily.mean() / daily.std()), "skew": pytest.approx(daily.skew()),
                     "kurt": pytest.approx(daily.kurt() + 3.0), "n_days": 499}
    assert all(type(value) in (float, int) for value in stats.values())  # numpy türü yok: JSON'a yazılır
    assert history.daily_stats(equity.iloc[:20]) is None  # 30 günden kısa
    assert history.daily_stats(pd.Series(1.0, index=range(100))) is None  # hiç hareket yok


def test_comparison_rows_and_deflated_sharpe(db):
    a = history.record_result(db, entry(stats={"sr_daily": 0.08, "skew": -0.1, "kurt": 3.5, "n_days": 1200}))
    b = history.record_result(db, entry(strategy="RSI dönüşü", metrics={"total_return": 0.1, "sharpe": 0.4,
                                                                         "max_drawdown": -0.3, "trades": 20},
                                        stats={"sr_daily": 0.02, "skew": 0.3, "kurt": 5.0, "n_days": 1200}))
    c = history.record_result(db, entry(strategy="İstatistiksiz", stats=None))
    history.record_result(db, entry(period="final", stats={"sr_daily": 0.5, "skew": 0.0, "kurt": 3.0, "n_days": 400}))
    for _ in range(5):  # ekrandan ve araştırmadan yapılan başka denemeler de sayılır
        log_trial(db, {"ticker": "X", "strategy": "y", "params": {}, "start": "2020-01-01", "end": "2021-01-01",
                       "period": "gelistirme", "source": "ekran"})

    rows = history.comparison(db, [b, a, c])
    assert [row["id"] for row in rows] == [b, a, c]  # istenen sırada
    assert set(rows[0]) == {"id", "created_at", "kind", "strategy", "target", "period", "params", "cost_bps",
                            "assumptions", "start", "end", "total_return", "sharpe", "max_drawdown", "trades",
                            "bench_total_return", "bench_sharpe", "excess_return", "beat", "deflated_sharpe", "n_trials"}
    assert rows[1]["excess_return"] == pytest.approx(0.42 - 0.30) and rows[1]["beat"] is True
    assert rows[0]["beat"] is False and rows[0]["trades"] == 20

    # Deflated Sharpe: aynı dönemdeki (geliştirme) istatistikli kayıtların günlük Sharpe varyansı; deneme sayısı =
    # max(trials tablosundaki o dönemin denemeleri, o dönemin geçmiş kayıtları) = max(5, 3) = 5.
    variance = float(np.var([0.08, 0.02], ddof=1))
    threshold = expected_max_sharpe(5, variance)
    assert rows[1]["n_trials"] == 5
    assert rows[1]["deflated_sharpe"] == pytest.approx(probabilistic_sharpe(0.08, threshold, 1200, -0.1, 3.5))
    assert rows[0]["deflated_sharpe"] == pytest.approx(probabilistic_sharpe(0.02, threshold, 1200, 0.3, 5.0))
    assert rows[2]["deflated_sharpe"] is None  # istatistiği yok
    with pytest.raises(KeyError):
        history.comparison(db, [a, 9999])


def test_deflated_sharpe_needs_two_records_with_stats(db):
    only = history.record_result(db, entry())
    assert history.comparison(db, [only])[0]["deflated_sharpe"] is None


def test_history_lives_next_to_trials_without_touching_them(db):
    log_trial(db, {"ticker": "X", "strategy": "y", "params": {}, "start": "2020-01-01", "end": "2021-01-01",
                   "period": "gelistirme", "source": "ekran"})
    history.record_result(db, entry())
    with sqlite3.connect(db) as conn:
        tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "history" in tables and "trials" in tables
        assert conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0] == 1
