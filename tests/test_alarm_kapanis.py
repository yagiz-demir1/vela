"""Alarm sadece kesinleşmiş kapanışa bakar; gün ortası fiyatı kapanış sayılmaz (G-1066)."""

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.web.app as webapp
from vela.data.loader import UNFINISHED
from vela.ui import alarms

DAYS = pd.bdate_range("2026-11-02", "2026-12-22", tz=None)
HEADERS = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """`state`: son günün fiyatı ve gün bitti mi. Depo dosyasının işareti gerçek okuma yolundan geçer."""
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(tmp_path / "alarmlar.json"))
    state = {"last": 105.0, "open": True, "late": ()}

    def prices(symbol, start, end, **kwargs):
        close = np.full(len(DAYS), 95.0)
        close[-1] = state["last"]
        if symbol.startswith("^"):
            close = 1000 + np.arange(len(DAYS)) * 1.0
        elif "crossed" in state:
            close = np.where(DAYS >= state["crossed"], 105.0, 95.0)
        df = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6}, index=DAYS)
        df.attrs[UNFINISHED] = "2026-12-22" if state["open"] or symbol in state["late"] else ""
        return df

    monkeypatch.setattr(webapp, "today", lambda: date(2026, 12, 22))
    # New York 11:00 ya da kapanıştan sonra 17:00
    monkeypatch.setattr("vela.web.alarms_api.now", lambda: datetime(2026, 12, 22, 16 if state["open"] else 22, tzinfo=UTC))
    monkeypatch.setattr("vela.data.store.load_prices", prices)
    client = TestClient(webapp.create_app(store_root=tmp_path / "depo", results_db=str(tmp_path / "s.sqlite")),
                        base_url="http://127.0.0.1:8000")

    def check():
        for path in (tmp_path / "depo").rglob("*.parquet"):
            path.unlink()
        body = client.post("/api/alarms/check", headers=HEADERS).json()
        assert bool(body["errors"]) == bool(state["late"])
        return body["new_events"]

    def add(created="2026-12-01", **spec):
        body = {"symbol": "AAPL", **({"created": created} if created else {}), **spec}
        assert client.post("/api/alarms", json=body, headers=HEADERS).status_code == 200

    return state, add, check


SPECS = [{"kind": "fiyat", "op": "ustune", "level": 100}, {"kind": "kosul", "formula": "close > 100"}]


@pytest.mark.parametrize("spec", SPECS, ids=["fiyat", "kosul"])
def test_midday_price_does_not_trigger(desk, spec):
    state, add, check = desk
    add(**spec)
    assert check() == 0
    assert alarms.list_alarms()[0]["last_checked"] == "2026-12-21"  # bugün henüz kontrol edilmiş sayılmaz
    state.update(last=95.0, open=False)
    assert check() == 0 and alarms.list_events() == []


@pytest.mark.parametrize("spec", SPECS, ids=["fiyat", "kosul"])
def test_close_triggers_even_if_midday_price_was_seen_first(desk, spec):
    state, add, check = desk
    state["last"] = 95.0
    add(**spec)
    assert check() == 0
    state.update(last=105.0, open=False)
    assert check() == 1
    assert [event["date"] for event in alarms.list_events()] == ["2026-12-22"]
    assert check() == 0


def test_midday_event_of_the_old_version_is_not_written_twice(desk):
    state, add, check = desk
    add(**SPECS[0])
    alarms.record_check(alarms.list_alarms()[0]["id"], "2026-12-22", ["2026-12-22"])
    assert check() == 0
    state["open"] = False
    assert check() == 0 and len(alarms.list_events()) == 1


def test_strategy_waits_for_the_close_of_the_index_it_reads(desk, tmp_path, monkeypatch):
    state, add, check = desk
    code = "@strateji('t')\ndef s(f, g, p):\n    r = g.goreli_guc(0, 5)\n    return r > 5, r < 0\n"
    monkeypatch.setattr("vela.web.alarms_api.saved_strategies.load_strategy", lambda file: {"code": code, "name": "t"})
    add(kind="strateji", strategy="t.json")
    state.update(open=False, late=("^NDX", "^GSPC", "^DJI"))
    assert check() == 0 and alarms.list_alarms()[0]["last_checked"] is None  # hata: gün kontrol edilmiş sayılmaz
    state["late"] = ()
    assert check() == 1


def test_two_checks_at_once_write_the_event_once(desk):  # G-1092
    state, add, check = desk
    add(**SPECS[0])
    alarm = alarms.list_alarms()[0]
    first = alarms.new_dates(alarm, ["2026-12-22"])
    second = alarms.new_dates(alarm, ["2026-12-22"])  # ikisi de günü yeni görür
    alarms.record_check(alarm["id"], "2026-12-22", first)
    alarms.record_check(alarm["id"], "2026-12-22", second)
    assert len(alarms.list_events()) == 1


@pytest.mark.parametrize("spec", SPECS, ids=["fiyat", "kosul"])
def test_alarm_set_during_the_day_rings_on_that_days_close(desk, spec):
    """G-1203: gün içinde kurulan alarm o günün kapanışını da izler; yoksa fiyat geri dönene kadar susardı."""
    state, add, check = desk
    state["last"] = 95.0
    add(created=None, **spec)
    assert check() == 0
    state.update(last=105.0, open=False)
    assert check() == 1
    assert [event["date"] for event in alarms.list_events()] == ["2026-12-22"]


@pytest.mark.parametrize("spec", SPECS, ids=["fiyat", "kosul"])
def test_alarm_set_after_the_close_does_not_ring_for_that_day(desk, spec):
    state, add, check = desk
    state.update(last=105.0, open=False)
    add(created=None, **spec)
    assert check() == 0 and alarms.list_events() == []


def test_alarm_set_on_stale_data_does_not_ring_for_days_before_it_existed(desk):
    """Kurulurken veri eskiyse sonradan gelen eski günler (18.12'deki kesişme) alarm çaldırmaz."""
    state, add, check = desk
    state["crossed"] = "2026-12-18"
    add(created=None, kind="fiyat", op="ustune", level=100)
    state["open"] = False
    assert check() == 0 and alarms.list_alarms()[0]["last_checked"] == "2026-12-22"


@pytest.mark.parametrize("day, symbol, opens, closed", [
    ("2026-12-28", "SAP.DE", 10, "2026-12-24"),  # 24 ve 25 Aralık tatil
    ("2027-01-19", "AAPL", 16, "2027-01-18"),  # 18 Ocak tatil
])
def test_alarm_set_on_the_first_day_after_a_holiday_rings_on_that_close(tmp_path, monkeypatch, day, symbol, opens, closed):
    """G-1285: son kapanış ile bugün arasında tatil varken gün içinde kurulan alarm o günün kapanışını kaçırıyordu."""
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(tmp_path / "alarmlar.json"))
    days = pd.bdate_range("2026-11-02", day).difference(pd.DatetimeIndex([closed, "2026-12-25"]))
    state = {"open": True}

    def prices(ticker, start, end, **kwargs):
        close = np.append(np.full(len(days) - 1, 95.0), 95.0 if state["open"] else 105.0)
        df = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6}, index=days)
        df.attrs[UNFINISHED] = day if state["open"] else ""
        return df

    today = date.fromisoformat(day)
    monkeypatch.setattr(webapp, "today", lambda: today)
    monkeypatch.setattr("vela.web.alarms_api.now", lambda: datetime(today.year, today.month, today.day, opens, tzinfo=UTC))
    monkeypatch.setattr("vela.data.store.load_prices", prices)
    client = TestClient(webapp.create_app(store_root=tmp_path / "depo", results_db=str(tmp_path / "s.sqlite")),
                        base_url="http://127.0.0.1:8000")
    spec = {"symbol": symbol, "kind": "fiyat", "op": "ustune", "level": 100}
    assert client.post("/api/alarms", json=spec, headers=HEADERS).status_code == 200
    state["open"] = False
    for path in (tmp_path / "depo").rglob("*.parquet"):
        path.unlink()
    assert client.post("/api/alarms/check", headers=HEADERS).json()["new_events"] == 1
    assert [event["date"] for event in alarms.list_events()] == [day]
