"""Sonuç geçmişi ve karşılaştırma (history) modülü testleri (G-113)."""

import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from vela.data import pack, pack_sync
from vela.results import history


def sample_entry(**overrides) -> dict:
    """Testler için geçerli örnek sonuç girdisi üretir."""
    base = {
        "kind": "tek",
        "strategy": "Momentum",
        "target": "GARAN.IS",
        "period": "gelistirme",
        "cost_bps": 10.0,
        "assumptions": {"execution": "next_open", "borrow_bps": 0.0, "currency": "local"},
        "params": {"pencere": 20},
        "metrics": {"total_return": 0.50, "sharpe": 1.2, "max_drawdown": -0.15, "trades": 12},
        "benchmark": {"total_return": 0.25, "sharpe": 0.7, "max_drawdown": -0.30},
        "stats": {"sr_daily": 0.06, "skew": -0.1, "kurt": 3.2, "n_days": 1000},
        "start": "2019-01-01",
        "end": "2024-11-28",
        "code": "# python strateji kodu\n",
    }
    return {**base, **overrides}


def test_record_validation_errors(tmp_path):
    db_path = str(tmp_path / "sonuc" / "test.sqlite")
    required_keys = [
        "kind", "strategy", "target", "period", "cost_bps",
        "assumptions", "params", "metrics", "benchmark", "start", "end"
    ]
    for key in required_keys:
        bad = sample_entry()
        del bad[key]
        with pytest.raises(ValueError, match=key):
            history.record_result(db_path, bad)

    # Geçersiz alan değerleri
    with pytest.raises(ValueError, match="kind"):
        history.record_result(db_path, sample_entry(kind="gecersiz"))
    with pytest.raises(ValueError, match="period"):
        history.record_result(db_path, sample_entry(period="gecersiz"))
    with pytest.raises(ValueError, match="strategy"):
        history.record_result(db_path, sample_entry(strategy="   "))
    with pytest.raises(ValueError, match="cost_bps"):
        history.record_result(db_path, sample_entry(cost_bps=-5.0))
    with pytest.raises(ValueError, match="metrics"):
        history.record_result(db_path, sample_entry(metrics="gecersiz"))
    with pytest.raises(ValueError, match="assumptions"):
        history.record_result(db_path, sample_entry(assumptions="gecersiz"))
    with pytest.raises(ValueError, match="params"):
        history.record_result(db_path, sample_entry(params="gecersiz"))
    with pytest.raises(ValueError, match="benchmark"):
        history.record_result(db_path, sample_entry(benchmark="gecersiz"))


def test_record_get_and_list(tmp_path):
    db_path = str(tmp_path / "test.sqlite")
    rec_id = history.record_result(db_path, sample_entry(code="def test(): pass", stats=None))
    assert isinstance(rec_id, int)

    # get_result code alanını da içerir
    row = history.get_result(db_path, rec_id)
    assert row["id"] == rec_id
    assert row["code"] == "def test(): pass"
    assert row["stats"] is None
    assert pd.Timestamp(row["created_at"]).tzinfo is not None

    # list_results code alanını içermez
    rows = history.list_results(db_path)
    assert len(rows) == 1
    assert "code" not in rows[0]
    assert rows[0]["strategy"] == "Momentum"


def test_list_filters_and_missing_db(tmp_path):
    missing_db = str(tmp_path / "yok" / "yok.sqlite")
    assert history.list_results(missing_db) == []
    assert not (tmp_path / "yok").exists()

    db_path = str(tmp_path / "filter_test.sqlite")
    history.record_result(db_path, sample_entry(strategy="S1", target="T1", kind="tek", created_at="2026-12-01T10:00:00+00:00"))
    history.record_result(db_path, sample_entry(strategy="S2", target="T1", kind="toplu", created_at="2026-12-02T10:00:00+00:00"))
    history.record_result(db_path, sample_entry(strategy="S1", target="T2", kind="tarama", created_at="2026-12-03T10:00:00+00:00"))

    assert len(history.list_results(db_path, strategy="S1")) == 2
    assert len(history.list_results(db_path, target="T1")) == 2
    assert len(history.list_results(db_path, kind="toplu")) == 1
    assert len(history.list_results(db_path, limit=2)) == 2


def test_delete_result(tmp_path):
    db_path = str(tmp_path / "delete_test.sqlite")
    r1 = history.record_result(db_path, sample_entry())
    r2 = history.record_result(db_path, sample_entry(strategy="Sil"))

    history.delete_result(db_path, r2)
    items = history.list_results(db_path)
    assert len(items) == 1 and items[0]["id"] == r1

    with pytest.raises(KeyError):
        history.delete_result(db_path, r2)
    with pytest.raises(KeyError):
        history.delete_result(db_path, 99999)
    with pytest.raises(KeyError):
        history.delete_result(str(tmp_path / "yok.sqlite"), 1)


def test_daily_stats():
    rng = np.random.default_rng(42)
    rets = pd.Series(rng.normal(0.001, 0.02, 100))
    equity = (1 + rets).cumprod()

    stats = history.daily_stats(equity)
    assert stats is not None
    assert "sr_daily" in stats and "skew" in stats and "kurt" in stats and "n_days" in stats
    assert all(isinstance(v, (float, int)) for v in stats.values())
    assert stats["n_days"] == 99

    # <30 gün getiri
    assert history.daily_stats(equity.iloc[:15]) is None
    # Değişmeyen sermaye eğrisi (std = 0)
    flat = pd.Series(100.0, index=range(50))
    assert history.daily_stats(flat) is None


def test_comparison_logic(tmp_path):
    db_path = str(tmp_path / "comp.sqlite")
    r1 = history.record_result(db_path, sample_entry(metrics={"total_return": 0.40, "sharpe": 1.2, "max_drawdown": -0.1, "trades": 5},
                                                     benchmark={"total_return": 0.20, "sharpe": 0.8, "max_drawdown": -0.2},
                                                     stats={"sr_daily": 0.07, "skew": 0.1, "kurt": 3.4, "n_days": 800}))
    r2 = history.record_result(db_path, sample_entry(metrics={"total_return": 0.10, "sharpe": 0.5, "max_drawdown": -0.3, "trades": 8},
                                                     benchmark={"total_return": 0.20, "sharpe": 0.8, "max_drawdown": -0.2},
                                                     stats={"sr_daily": 0.03, "skew": -0.2, "kurt": 4.1, "n_days": 800}))
    r3 = history.record_result(db_path, sample_entry(stats=None))

    rows = history.comparison(db_path, [r2, r1, r3])
    assert [r["id"] for r in rows] == [r2, r1, r3]
    assert rows[0]["beat"] is False
    assert rows[1]["beat"] is True
    assert rows[1]["excess_return"] == pytest.approx(0.20)
    assert rows[0]["excess_return"] == pytest.approx(-0.10)
    assert rows[2]["deflated_sharpe"] is None
    assert isinstance(rows[0]["deflated_sharpe"], float)
    assert isinstance(rows[1]["deflated_sharpe"], float)

    with pytest.raises(KeyError):
        history.comparison(db_path, [r1, 9999])


def test_isolated_databases(tmp_path):
    db1 = str(tmp_path / "db1.sqlite")
    db2 = str(tmp_path / "db2.sqlite")

    history.record_result(db1, sample_entry(strategy="Strategy1"))
    history.record_result(db2, sample_entry(strategy="Strategy2"))

    assert len(history.list_results(db1)) == 1
    assert history.list_results(db1)[0]["strategy"] == "Strategy1"
    assert len(history.list_results(db2)) == 1
    assert history.list_results(db2)[0]["strategy"] == "Strategy2"


def test_order_preservation_50_records(tmp_path):
    db_path = str(tmp_path / "50_records.sqlite")
    ids = []
    for i in range(50):
        rid = history.record_result(db_path, sample_entry(target=f"T{i}", created_at=f"2026-12-01T12:{i:02d}:00+00:00"))
        ids.append(rid)

    listed = history.list_results(db_path, limit=100)
    assert len(listed) == 50
    assert [row["id"] for row in listed] == list(reversed(ids))


# G-671: liste ve tek kayıt aynı alanları verir.
def test_history_list_and_single_result_share_the_same_fields(tmp_path):
    db = str(tmp_path / "sonuclar.sqlite")
    entry = {"kind": "tek", "strategy": "Momentum", "target": "GARAN.IS", "period": "gelistirme", "cost_bps": 10,
             "assumptions": {"execution": "close"}, "params": {"n": 20},
             "metrics": {"total_return": 0.5, "sharpe": 1.2, "max_drawdown": -0.15, "trades": 12},
             "benchmark": {"total_return": 0.25, "sharpe": 0.7, "max_drawdown": -0.3},
             "stats": None, "start": "2019-01-01", "end": "2024-11-28", "code": "# kod\n"}
    first = history.record_result(db, entry)
    history.record_result(db, {**entry, "stats": {"n_days": 1000}, "strategy": "RSI"})
    listed = history.list_results(db)
    assert [row["strategy"] for row in listed] == ["RSI", "Momentum"]  # en yeni önce
    single = history.get_result(db, first)
    assert single == {**listed[1], "code": "# kod\n"}  # tek kayıt = listedeki satır + kod
    assert "code" not in listed[0]
    assert single["cost_bps"] == 10.0 and isinstance(single["cost_bps"], float)
    assert single["stats"] is None and listed[0]["stats"] == {"n_days": 1000}
    assert single["assumptions"] == {"execution": "close"} and single["params"] == {"n": 20}


# G-2123: her kayıt, hangi veri paketi ve programla üretildiğini taşır.
def test_record_keeps_data_and_app_version_and_old_records_stay_without(tmp_path):
    db = str(tmp_path / "sonuclar.sqlite")
    old = history.record_result(db, sample_entry(strategy="Eski"))
    with closing(sqlite3.connect(db)) as conn:  # önceki sürümün tablosu
        for name in ("data_version", "app_version"):
            conn.execute(f"ALTER TABLE history DROP COLUMN {name}")
        conn.commit()
    before = history.comparison(db, [old])[0]
    stamp = {"data_version": "2026-12-31 0a1b2c3d", "app_version": "15e88d2 2027-01-01"}
    assert [row["strategy"] for row in history.list_results(db)] == ["Eski"]
    assert not set(stamp) & set(history.get_result(db, old))  # bilinmiyor: uydurulmaz
    new = history.record_result(db, sample_entry(strategy="Yeni", **stamp))
    assert stamp.items() <= history.get_result(db, new).items() and stamp.items() <= history.list_results(db)[0].items()
    assert history.get_result(db, old)["metrics"] == sample_entry()["metrics"]
    after = history.comparison(db, [old])[0]
    assert after["n_trials"] == before["n_trials"] + 1  # deneme sayısını kaydın kendisi artırır, damga değil


def test_data_version_changes_with_price_content_only(tmp_path):
    days = pd.bdate_range("2024-01-01", periods=5)
    close = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=days)
    prices = {"AAA": pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0, "raw_close": close})}
    assert pack_sync.data_version(tmp_path) == "yok"
    pack.write(tmp_path, prices, pd.Timestamp("2024-01-06"))
    first = pack_sync.data_version(tmp_path)
    pack.write(tmp_path, prices, pd.Timestamp("2024-01-07"))
    later = pack_sync.data_version(tmp_path)
    assert first.startswith("2024-01-06 ") and later == first.replace("2024-01-06", "2024-01-07")  # gün değişti, içerik aynı
    prices["AAA"].loc[days[1], "close"] = 2.5
    pack.write(tmp_path, prices, pd.Timestamp("2024-01-07"))
    assert pack_sync.data_version(tmp_path) != later


def test_data_version_waits_while_a_new_pack_is_being_put_in_place(tmp_path):
    """G-2123: dosyalar yerine konurken liste kısa süre yoktur; o anda alınan sürüm "yok" yazılmaz."""
    import threading

    from vela.data import pack, pack_sync

    prices = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0, "raw_close": 1.0},
                          index=pd.bdate_range("2024-01-01", periods=3, name="date"))
    pack.write(tmp_path, {"AAPL": prices}, pd.Timestamp("2027-01-04"))
    text, found = (tmp_path / pack.MANIFEST).read_bytes(), []
    with pack_sync._SWAP_LOCK:
        (tmp_path / pack.MANIFEST).unlink()
        reader = threading.Thread(target=lambda: found.append(pack_sync.data_version(tmp_path)))
        reader.start()
        reader.join(0.3)
        (tmp_path / pack.MANIFEST).write_bytes(text)
    reader.join(10)
    assert found[0].startswith("2027-01-04 ")
