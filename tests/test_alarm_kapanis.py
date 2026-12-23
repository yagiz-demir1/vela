"""Alarm sadece kesinleşmiş kapanışa bakar; gün ortası fiyatı kapanış sayılmaz (G-1066)."""

from datetime import date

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
        df = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6}, index=DAYS)
        df.attrs[UNFINISHED] = "2026-12-22" if state["open"] or symbol in state["late"] else ""
        return df

    monkeypatch.setattr(webapp, "today", lambda: date(2026, 12, 22))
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


def test_alarm_set_on_stale_data_does_not_ring_for_days_before_it_existed(desk, monkeypatch):
    """Veri eskiyse (son kapanış bugünden önceki iş günü değilse) alarm eskisi gibi kuruluş gününden sonrasına bakar."""
    state, add, check = desk
    state.update(last=105.0, open=False)
    monkeypatch.setattr(webapp, "today", lambda: date(2026, 12, 21))  # veri 18.12'de kalmış gibi: araya iş günü girer
    monkeypatch.setattr("vela.web.alarms_api._finished", lambda prices: prices[prices.index <= "2026-12-17"])
    add(created=None, kind="fiyat", op="ustune", level=100)
    assert "watch_after" not in alarms.list_alarms()[0]
