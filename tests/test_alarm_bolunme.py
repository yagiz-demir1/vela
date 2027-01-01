"""Fiyat alarmı hisse bölünmesinden sonra da doğru düzeyde çalar (G-1394)."""

from datetime import UTC, date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.web.app as webapp
from vela.data.loader import UNFINISHED
from vela.ui import alarms

DAYS = pd.bdate_range("2026-12-01", periods=10)
RISING = [100, 101, 102, 103, 104, 105, 106, 112, 115, 120]  # bölünme olmasaydı görülecek fiyatlar
FALLING = [100, 101, 102, 103, 104, 105, 95, 88, 85, 80]


def frame(path, split_day=None, factor=2.0, dividend_day=None):
    """Yahoo'nun verdiği gibi: bölünmede bütün geçmiş yeni ölçekte, `raw_close` o gün işlem gören fiyat."""
    close = pd.Series(path, DAYS, dtype=float)
    raw = close.copy()
    if split_day is not None:
        raw.iloc[split_day:] /= factor
        close = close / factor
    if dividend_day is not None:
        close.iloc[:dividend_day] *= 0.95
    return pd.DataFrame({"close": close, "raw_close": raw})


def alarm(op, level):
    return {"kind": "fiyat", "symbol": "AAPL", "op": op, "level": level, "created_at": "2026-12-02T09:00:00",
            "last_checked": None}


@pytest.mark.parametrize("op, level, path", [("ustune", 110, RISING), ("altina", 90, FALLING)])
@pytest.mark.parametrize("factor", [2.0, 10.0, 1.25, 0.1])
def test_split_does_not_change_the_day_the_alarm_rings(op, level, path, factor):
    expected = alarms.trigger_dates(alarm(op, level), frame(path))
    assert expected == ["2026-12-10"]
    assert alarms.trigger_dates(alarm(op, level), frame(path, split_day=5, factor=factor)) == expected


def test_split_before_the_alarm_was_set_changes_nothing():
    early = frame(RISING, split_day=1)  # alarm 02.12'de kuruldu, bölünme de o gün: düzey zaten yeni ölçekte
    assert alarms.current_level(alarm("ustune", 55), early) == 55


def test_dividend_and_missing_raw_close_leave_the_level_alone():
    assert alarms.current_level(alarm("ustune", 110), frame(RISING, dividend_day=5)) == 110
    assert alarms.current_level(alarm("ustune", 110), frame(RISING)[["close"]]) == 110
    empty = frame(RISING, split_day=5).assign(raw_close=float("nan"))
    assert alarms.current_level(alarm("ustune", 110), empty) == 110


def test_text_says_both_levels_after_a_split():
    assert alarms.describe(alarm("ustune", 110), 55.0) == "AAPL kapanışı 55 (bölünmeden önce 110) üstüne çıktı"
    assert alarms.describe(alarm("ustune", 110), 110.0) == "AAPL kapanışı 110 üstüne çıktı"


def test_no_false_alarm_on_the_split_day_before_the_close(tmp_path, monkeypatch):
    """Bölünme bugün, piyasa açık: geçmiş yarıya indi, bugünün satırı bitmedi. 'Altına 90' alarmı çalmaz."""
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(tmp_path / "alarmlar.json"))
    today = DAYS[-1]
    flat = [100] * 5 + [95, 96, 97, 98, 99]
    state = {"open": True}

    def prices(symbol, start, end, **kwargs):
        data = frame(flat, split_day=9)
        df = pd.DataFrame({"open": data["close"], "high": data["close"] + 1, "low": data["close"] - 1,
                           "close": data["close"], "volume": 1e6, "raw_close": data["raw_close"]})
        df.attrs[UNFINISHED] = today.strftime("%Y-%m-%d") if state["open"] else ""
        return df

    monkeypatch.setattr(webapp, "today", lambda: date(2026, 12, 14))
    monkeypatch.setattr("vela.web.alarms_api.now", lambda: datetime(2026, 12, 14, 16, tzinfo=UTC))
    monkeypatch.setattr("vela.data.store.load_prices", prices)
    client = TestClient(webapp.create_app(store_root=tmp_path / "depo", results_db=str(tmp_path / "s.sqlite")),
                        base_url="http://127.0.0.1:8000")
    headers = {"Origin": "http://127.0.0.1:8000"}
    for op, level in (("altina", 90), ("ustune", 98.5)):
        client.post("/api/alarms", headers=headers,
                    json={"symbol": "AAPL", "kind": "fiyat", "op": op, "level": level, "created": "2026-12-02"})
    body = client.post("/api/alarms/check", headers=headers).json()
    assert body["errors"] == {} and body["new_events"] == 0
    state["open"] = False
    for path in (tmp_path / "depo").rglob("*.parquet"):
        path.unlink()
    assert client.post("/api/alarms/check", headers=headers).json()["new_events"] == 1  # 98 → 99 (yeni ölçekte 49,5)
    events = client.get("/api/alarms/events").json()
    assert events[0]["text"] == "AAPL kapanışı 49.25 (bölünmeden önce 98.5) üstüne çıktı"
