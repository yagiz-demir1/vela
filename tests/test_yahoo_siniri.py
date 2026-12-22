"""G-915: veri paketi olmayan bilgisayar her şeyi Yahoo'dan indirir. İstek sınırı dolunca bütün indirmeler birlikte durur;
toplu işler bekleyip kaldığı yerden sürer, tek grafik isteği beklemeden nedenini söyler."""

import logging
import threading
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import yahoo_errors
from vela.data.loader import _fetch_yfinance as REAL_FETCH
from vela.web.app import create_app


class Clock:
    def __init__(self):
        self.now, self.slept, self.guard = 1000.0, [], threading.Lock()

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        with self.guard:
            self.slept.append(seconds)
            self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(yahoo_errors, "gate", yahoo_errors.LimitGate(clock=clock, sleep=clock.sleep))
    return clock


def fake_yahoo(monkeypatch, limited):
    """İlk `limited` istek sınır hatası verir, sonrakiler fiyat döner. Döner: istenen semboller."""
    asked, guard = [], threading.Lock()

    def download(ticker, **_):
        with guard:
            asked.append(ticker)
            refuse = len(asked) <= limited
        if refuse:
            logging.getLogger("yfinance").error("['%s']: YFRateLimitError('Too Many Requests')", ticker)
            return pd.DataFrame()
        index = pd.bdate_range("2024-01-01", periods=5, name="Date")
        return pd.DataFrame({"Open": 10.0, "High": 11.0, "Low": 9.0, "Close": 10.0, "Adj Close": 10.0, "Volume": 5.0,
                             "Dividends": 0.0, "Stock Splits": 0.0}, index=index)
    monkeypatch.setattr("yfinance.download", download)
    return asked


def test_after_a_limit_other_symbols_do_not_ask_yahoo_until_the_pause_ends(monkeypatch, clock):
    asked = fake_yahoo(monkeypatch, 1)
    for symbol in ("AAPL", "MSFT"):
        with pytest.raises(yahoo_errors.SourceError) as caught:
            yahoo_errors.download(symbol)
        assert caught.value.kind == "limit"
    assert asked == ["AAPL"]
    assert clock.slept == []  # ekrandaki tek istek bekletilmez
    clock.now += yahoo_errors.FIRST_PAUSE
    assert not yahoo_errors.download("MSFT").empty


def test_bulk_work_waits_and_then_gets_the_symbol(monkeypatch, clock):
    asked = fake_yahoo(monkeypatch, 2)
    with yahoo_errors.patient(600):
        assert not yahoo_errors.download("AAPL").empty
    assert asked == ["AAPL"] * 3
    first = yahoo_errors.FIRST_PAUSE
    assert sum(clock.slept) == pytest.approx(first + 2 * first)  # arka arkaya sınırda bekleme uzar


def test_bulk_work_gives_up_when_its_time_is_over(monkeypatch, clock):
    asked = fake_yahoo(monkeypatch, 1000)
    with yahoo_errors.patient(100), pytest.raises(yahoo_errors.SourceError) as caught:
        yahoo_errors.download("AAPL")
    assert caught.value.kind == "limit"
    assert sum(clock.slept) <= 100 and len(asked) < 5


def test_requests_that_were_already_running_do_not_lengthen_the_pause(clock):
    gate = yahoo_errors.gate
    started = clock()
    for _ in range(4):  # dört işçi aynı anda sınıra takıldı: tek sınır sayılır
        gate.hit(started)
    assert gate.remaining() == yahoo_errors.FIRST_PAUSE


def test_a_successful_answer_resets_the_pause_length(monkeypatch, clock):
    gate = yahoo_errors.gate
    gate.hit(clock())
    clock.now += gate.remaining()
    gate.passed()
    gate.hit(clock())
    assert gate.remaining() == yahoo_errors.FIRST_PAUSE


def test_refresh_all_continues_after_the_limit_and_reports_the_wait(monkeypatch, clock, tmp_path):
    asked = fake_yahoo(monkeypatch, 0)
    monkeypatch.setattr("vela.data.loader._fetch_yfinance", REAL_FETCH)
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    for symbol in ("AAPL", "MSFT"):
        assert client.get("/api/candles", params={"symbol": symbol}).status_code == 200
    yahoo_errors.gate.hit(clock())  # sınır doldu
    assert client.get("/api/veri-guncelleme").json()["is"]["bekleme"] == yahoo_errors.FIRST_PAUSE
    asked.clear()
    client.post("/api/veri-guncelleme")
    for _ in range(100):
        state = client.get("/api/veri-guncelleme").json()["is"]
        if state["bitti"]:
            break
        time.sleep(0.1)
    assert state["hatalar"] == {} and state["biten"] == 2
    assert set(asked) == {"AAPL", "MSFT"} and clock.slept
    assert state["bekleme"] == 0


def test_bulk_test_prefetch_waits_but_a_watchlist_does_not(monkeypatch, clock, tmp_path):
    from vela.data import loader
    from vela.web import universe

    fake_yahoo(monkeypatch, 0)
    monkeypatch.setattr(loader, "_fetch_yfinance", REAL_FETCH)
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    yahoo_errors.gate.hit(clock())
    rows = client.get("/api/quotes", params={"symbols": "AAPL,MSFT"}).json()
    assert all(row["close"] is None for row in rows) and clock.slept == []

    seen = []
    with pytest.raises(universe.HTTPException):
        universe.load_development(lambda s: pd.DataFrame(), ["AAPL"], lambda _: seen.append(yahoo_errors.deadline()), "boş")
    assert seen == [clock() + universe.LIMIT_WAIT_SECONDS]
    assert yahoo_errors.deadline() is None
