"""Alarm kayıt, doğrulama ve tetiklenme birim testleri (G-133)."""

from datetime import date, datetime
import pandas as pd
import pytest

from vela.ui import alarms


@pytest.fixture
def store_file(tmp_path, monkeypatch):
    path = tmp_path / "test_alarmlar.json"
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(path))
    return path


def test_add_and_list_alarms(store_file):
    created = datetime(2026, 11, 1, 10, 0)
    a1 = alarms.add_alarm(
        {"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 250.5},
        user="ben",
        now=created,
    )
    assert a1["id"] == 1
    assert a1["user"] == "ben"
    assert a1["symbol"] == "THYAO.IS"
    assert a1["kind"] == "fiyat"
    assert a1["op"] == "ustune"
    assert a1["level"] == 250.5
    assert a1["repeat"] == "her_sefer"
    assert a1["active" ] is True
    assert a1["created_at"] == "2026-11-01T10:00:00"
    assert a1["last_checked"] is None

    a2 = alarms.add_alarm(
        {"symbol": "GARAN.IS", "kind": "kosul", "formula": "close > 100"},
        user="ali",
        now=created,
    )
    assert a2["id"] == 2

    assert len(alarms.list_alarms(user="ben")) == 1
    assert len(alarms.list_alarms(user="ali")) == 1
    assert len(alarms.list_alarms(user="diger")) == 0


def test_validation_errors(store_file):
    with pytest.raises(ValueError, match="sembol"):
        alarms.add_alarm({"kind": "fiyat", "op": "ustune", "level": 10})

    with pytest.raises(ValueError, match="tür"):
        alarms.add_alarm({"symbol": "THYAO.IS", "kind": "gecersiz"})

    with pytest.raises(ValueError, match="op"):
        alarms.add_alarm({"symbol": "THYAO.IS", "kind": "fiyat", "op": "yukari", "level": 10})

    with pytest.raises(ValueError, match="seviye"):
        alarms.add_alarm({"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": -5})

    with pytest.raises(ValueError, match="koşul"):
        alarms.add_alarm({"symbol": "THYAO.IS", "kind": "kosul", "formula": ""})

    with pytest.raises(ValueError, match="strateji"):
        alarms.add_alarm({"symbol": "THYAO.IS", "kind": "strateji", "strategy": ""})

    with pytest.raises(ValueError, match="not"):
        alarms.add_alarm({
            "symbol": "THYAO.IS",
            "kind": "fiyat",
            "op": "ustune",
            "level": 10,
            "note": "x" * 201,
        })

    with pytest.raises(ValueError, match="repeat"):
        alarms.add_alarm({
            "symbol": "THYAO.IS",
            "kind": "fiyat",
            "op": "ustune",
            "level": 10,
            "repeat": "surekli",
        })


def test_set_active_and_delete(store_file):
    a = alarms.add_alarm({"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 100})
    updated = alarms.set_active(a["id"], False)
    assert updated["active"] is False

    alarms.delete_alarm(a["id"])
    assert alarms.list_alarms() == []

    with pytest.raises(KeyError):
        alarms.set_active(999, True)

    with pytest.raises(KeyError):
        alarms.delete_alarm(999)


def test_trigger_dates_price_condition_strategy(store_file):
    idx = pd.bdate_range("2026-11-01", periods=5)  # 02, 03, 04, 05, 06 Kasım
    prices = pd.DataFrame({
        "close": [10.0, 11.0, 9.0, 12.0, 11.5],
    }, index=idx)

    # 2026-11-02'de eklenmiş alarm (Pazartesi)
    created = datetime(2026, 11, 2, 12, 0)
    alarm_price = alarms.add_alarm(
        {"symbol": "TEST", "kind": "fiyat", "op": "ustune", "level": 10.5},
        now=created,
    )

    # 11-02 (Mon): 10.0
    # 11-03 (Tue): 11.0 (prev 10.0, 10.5 üstüne çıktı -> tetiklenir)
    # 11-04 (Wed): 9.0
    # 11-05 (Thu): 12.0 (prev 9.0, 10.5 üstüne çıktı -> tetiklenir)
    # 11-06 (Fri): 11.5
    trigs = alarms.trigger_dates(alarm_price, prices)
    assert trigs == ["2026-11-03", "2026-11-05"]

    # Koşul alarmı
    alarm_cond = alarms.add_alarm(
        {"symbol": "TEST", "kind": "kosul", "formula": "close < 10"},
        now=created,
    )
    # 11-04: 9.0 (önceki 11.0 >= 10, şimdi 9 < 10 -> tetiklenir)
    trigs_cond = alarms.trigger_dates(alarm_cond, prices)
    assert trigs_cond == ["2026-11-04"]

    # Strateji alarmı
    alarm_strat = alarms.add_alarm(
        {"symbol": "TEST", "kind": "strateji", "strategy": "deneme"},
        now=created,
    )
    positions = pd.Series([0, 0, 1, 1, 0], index=idx)
    # 11-04 (indeks 2): 0 -> 1 değişti
    # 11-06 (indeks 4): 1 -> 0 değişti
    trigs_strat = alarms.trigger_dates(alarm_strat, prices, positions=positions)
    assert trigs_strat == ["2026-11-04", "2026-11-06"]

    with pytest.raises(ValueError, match="pozisyon"):
        alarms.trigger_dates(alarm_strat, prices)


def test_events_flow(store_file):
    created = datetime(2026, 11, 1)
    alarm = alarms.add_alarm(
        {"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 100, "repeat": "bir_kez"},
        now=created,
    )
    updated = alarms.record_check(alarm["id"], "2026-11-05", ["2026-11-03", "2026-11-05"])
    assert updated["active"] is False
    assert updated["last_checked"] == "2026-11-05"

    events = alarms.list_events()
    assert len(events) == 2
    assert [e["date"] for e in events] == ["2026-11-05", "2026-11-03"]
    assert alarms.unseen_count() == 2

    alarms.mark_events_seen()
    assert alarms.unseen_count() == 0


def test_once_alarm_writes_only_the_first_crossing(store_file):
    """G-1203: program günlerce açılmadıysa "bir kez" alarmı birikmiş her kesişmeyi yazmaz."""
    a = alarms.add_alarm({"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 100, "repeat": "bir_kez"})
    alarms.record_check(a["id"], "2026-12-22", alarms.new_dates(a, ["2026-12-02", "2026-12-09", "2026-12-22"]))
    assert [event["date"] for event in alarms.list_events()] == ["2026-12-02"]
    assert alarms.list_alarms()[0]["active"] is False


def test_reopened_alarm_does_not_ring_for_the_days_it_was_off(store_file):
    """G-1203: yerel düğme de eşitleme yolu gibi davranır: kapalıyken geçen günler sayılmaz."""
    a = alarms.add_alarm({"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 100}, now=datetime(2026, 11, 2))
    alarms.set_active(a["id"], False)
    alarms.set_active(a["id"], True, today=date(2026, 12, 22))
    alarm = alarms.list_alarms()[0]
    days = pd.bdate_range("2026-11-02", "2026-12-22")
    close = pd.Series(95.0, index=days)
    close.loc["2026-12-02"] = 105.0
    close.loc["2026-12-22"] = 105.0
    assert alarms.trigger_dates(alarm, pd.DataFrame({"close": close})) == ["2026-12-22"]


def test_a_check_on_old_data_does_not_bring_the_off_days_back(store_file):
    """G-1285: yeniden açılan alarm, veri o gün eskiyse, sonradan gelen kapalı günler için çalıyordu."""
    a = alarms.add_alarm({"symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 100}, now=datetime(2026, 11, 2))
    alarms.set_active(a["id"], False)
    alarms.set_active(a["id"], True, today=date(2026, 12, 22))
    alarms.record_check(a["id"], "2026-12-17", [])
    assert alarms.list_alarms()[0]["last_checked"] == "2026-12-21"
