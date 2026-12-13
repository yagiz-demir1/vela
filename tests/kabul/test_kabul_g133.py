"""G-133 kabul testi: alarmlar, kayıt ve tetiklenme (Claude yazdı, 06.12).


"""

import json
from datetime import datetime

import pandas as pd
import pytest

import vela.ui.alarms as alarms

CREATED = datetime(2026, 11, 3, 12, 0)
INDEX = pd.bdate_range("2026-11-02", periods=10)  # 2–6 ve 9–13 Kasım
CLOSES = [100.0, 101.0, 99.0, 102.0, 105.0, 104.0, 98.0, 97.0, 103.0, 106.0]


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "alarmlar.json"
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(path))
    return path


@pytest.fixture
def prices():
    close = pd.Series(CLOSES, index=INDEX)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def price_alarm(op="ustune", level=103.0, **extra):
    return alarms.add_alarm({"symbol": "THYAO.IS", "kind": "fiyat", "op": op, "level": level, **extra}, now=CREATED)


def test_add_list_toggle_delete_and_persist(store):
    first = price_alarm()
    assert first == {"id": 1, "user": "ben", "symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 103.0,
                     "note": "", "repeat": "her_sefer", "active": True, "created_at": "2026-11-03T12:00:00",
                     "last_checked": None}
    second = alarms.add_alarm({"symbol": "AKBNK.IS", "kind": "kosul", "formula": "rsi(close, 14) < 30",
                               "note": "dip", "repeat": "bir_kez"}, now=CREATED)
    assert second["id"] == 2 and second["formula"] == "rsi(close, 14) < 30" and second["repeat"] == "bir_kez"
    third = alarms.add_alarm({"symbol": "GARAN.IS", "kind": "strateji", "strategy": "ortalama_kesisimi"}, now=CREATED)
    assert third["strategy"] == "ortalama_kesisimi"
    assert [a["id"] for a in alarms.list_alarms()] == [1, 2, 3]
    assert alarms.list_alarms(user="arkadas") == []
    assert alarms.set_active(1, False)["active"] is False
    alarms.delete_alarm(2)
    assert [a["id"] for a in alarms.list_alarms()] == [1, 3]
    assert price_alarm()["id"] == 4  # numaralar tekrar kullanılmaz
    with pytest.raises(KeyError):
        alarms.delete_alarm(99)
    with pytest.raises(KeyError):
        alarms.set_active(99, True)
    assert json.loads(store.read_text(encoding="utf-8"))  # dosyaya yazıldı


@pytest.mark.parametrize("spec,match", [
    ({"kind": "fiyat", "op": "ustune", "level": 1}, "sembol"),
    ({"symbol": "X.IS", "kind": "baska"}, "baska"),
    ({"symbol": "X.IS", "kind": "fiyat", "op": "yukari", "level": 1}, "yukari"),
    ({"symbol": "X.IS", "kind": "fiyat", "op": "ustune", "level": 0}, "seviye"),
    ({"symbol": "X.IS", "kind": "kosul", "formula": "close >>> 1"}, ""),
    ({"symbol": "X.IS", "kind": "kosul", "formula": ""}, "koşul"),
    ({"symbol": "X.IS", "kind": "strateji"}, "strateji"),
    ({"symbol": "X.IS", "kind": "fiyat", "op": "ustune", "level": 1, "note": "x" * 201}, "not"),
    ({"symbol": "X.IS", "kind": "fiyat", "op": "ustune", "level": 1, "repeat": "hep"}, "hep"),
])
def test_validation(store, spec, match):
    with pytest.raises(ValueError, match=match):
        alarms.add_alarm(spec, now=CREATED)
    assert alarms.list_alarms() == []


def test_price_alarm_fires_when_the_close_crosses_after_creation(store, prices):
    up = price_alarm("ustune", 103)
    assert alarms.trigger_dates(up, prices) == ["2026-11-06", "2026-11-13"]  # eşitlik geçmek sayılmaz
    down = price_alarm("altina", 100)
    assert alarms.trigger_dates(down, prices) == ["2026-11-04", "2026-11-10"]
    checked = alarms.record_check(up["id"], "2026-11-09", ["2026-11-06"])
    assert checked["last_checked"] == "2026-11-09"
    assert alarms.trigger_dates(checked, prices) == ["2026-11-13"]  # sadece son kontrolden sonraki günler
    late = alarms.add_alarm({"symbol": "THYAO.IS", "kind": "fiyat", "op": "ustune", "level": 1},
                            now=datetime(2026, 11, 20))
    assert alarms.trigger_dates(late, prices) == []


def test_condition_alarm_uses_the_scanner_formula(store, prices):
    alarm = alarms.add_alarm({"symbol": "THYAO.IS", "kind": "kosul", "formula": "close > 103"}, now=CREATED)
    assert alarms.trigger_dates(alarm, prices) == ["2026-11-06", "2026-11-13"]


def test_strategy_alarm_fires_on_every_position_change(store, prices):
    alarm = alarms.add_alarm({"symbol": "THYAO.IS", "kind": "strateji", "strategy": "s"}, now=CREATED)
    positions = pd.Series([0, 0, 1, 1, 1, 0, 0, 0, 1, 1], index=INDEX)
    assert alarms.trigger_dates(alarm, prices, positions=positions) == ["2026-11-04", "2026-11-09", "2026-11-12"]
    with pytest.raises(ValueError, match="pozisyon"):
        alarms.trigger_dates(alarm, prices)


def test_events_unseen_count_and_one_shot_alarms(store, prices):
    once = price_alarm(repeat="bir_kez")
    updated = alarms.record_check(once["id"], "2026-11-13", ["2026-11-06", "2026-11-13"])
    assert updated["active"] is False and updated["last_checked"] == "2026-11-13"
    events = alarms.list_events()
    assert [e["date"] for e in events] == ["2026-11-13", "2026-11-06"]  # en yeni önce
    assert events[0]["alarm_id"] == once["id"] and events[0]["symbol"] == "THYAO.IS" and events[0]["seen"] is False
    assert events[0]["text"] == alarms.describe(once) == "THYAO.IS kapanışı 103 üstüne çıktı"
    assert alarms.list_events(limit=1)[0]["date"] == "2026-11-13"
    assert alarms.unseen_count() == 2
    alarms.mark_events_seen()
    assert alarms.unseen_count() == 0
    again = price_alarm()
    assert alarms.record_check(again["id"], "2026-11-13", [])["active"] is True  # tetik yoksa olay yok
    assert len(alarms.list_events()) == 2


def test_describe_texts(store):
    assert alarms.describe(price_alarm("altina", 99.5)) == "THYAO.IS kapanışı 99.5 altına indi"
    cond = alarms.add_alarm({"symbol": "AKBNK.IS", "kind": "kosul", "formula": "rsi(close, 14) < 30"}, now=CREATED)
    assert alarms.describe(cond) == "AKBNK.IS: rsi(close, 14) < 30 doğru oldu"
    strat = alarms.add_alarm({"symbol": "GARAN.IS", "kind": "strateji", "strategy": "macd"}, now=CREATED)
    assert alarms.describe(strat) == "GARAN.IS: macd stratejisinin sinyali değişti"


def test_only_the_newest_200_events_are_kept(store):
    alarm = price_alarm()
    days = [d.date().isoformat() for d in pd.bdate_range("2025-01-01", periods=210)]
    alarms.record_check(alarm["id"], days[-1], days)
    events = alarms.list_events(limit=1000)
    assert len(events) == 200 and events[0]["date"] == days[-1]
