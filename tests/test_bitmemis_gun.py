"""Gün ortası fiyatı kapanış sayılmaz (G-1061). Kaynak sahte: 14:00'te 105, gerçek kapanış 95."""

from datetime import UTC, datetime

import pandas as pd
import pytest

from vela.data import loader, market_close, nightly, pack
from vela.data.loader import load_prices
from vela.forward import paper

DAYS = pd.bdate_range("2026-11-02", "2026-12-23")
TODAY = pd.Timestamp("2026-12-22")
END = "2026-12-23"  # bitiş hariç


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


class Live:
    """Gün içi fiyatı değişen kaynak. `last`: 22.12'nin kapanışı; None ise kaynak o günü boş verir."""

    def __init__(self, last=105.0, until="2026-12-22", down=False):
        self.last, self.until, self.down, self.calls = last, until, down, []

    def __call__(self, symbol, start, end):
        self.calls.append((start, end))
        if self.down:
            raise OSError("kaynak kapalı")
        days = DAYS[(DAYS >= start) & (DAYS < end) & (DAYS <= self.until)]
        close = pd.Series(100.0, index=days)
        if TODAY in close.index:
            close[TODAY] = float("nan") if self.last is None else self.last
        close = close.dropna()
        return pd.DataFrame({name: close for name in ("open", "high", "low", "close")} | {"volume": 1000.0})


@pytest.fixture
def read(monkeypatch, tmp_path):
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))
    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path / "kagit"))

    def read(source, now, symbol="THYAO.IS", end=END):
        return load_prices(symbol, "2026-11-02", end, source=source, now=utc(now))["close"]

    return read


def test_midday_price_is_replaced_after_the_close(read):
    source = Live(105.0)
    assert read(source, "2026-12-22 11:00")[TODAY] == 105.0
    assert loader.unfinished_day("THYAO.IS") == TODAY
    source.last = 95.0
    assert read(source, "2026-12-22 15:45")[TODAY] == 95.0  # İstanbul 18:45
    assert loader.unfinished_day("THYAO.IS") is None
    assert len(source.calls) == 2 and source.calls[1] == ("2026-12-21", END)  # geçmiş yeniden indirilmedi


def test_finished_day_is_not_asked_again(read):
    source = Live(95.0)
    read(source, "2026-12-22 15:45")
    read(source, "2026-12-22 22:00")
    assert len(source.calls) == 1


def test_open_day_is_asked_again_at_most_once_an_hour(read):
    source = Live(105.0)
    read(source, "2026-12-22 09:00")
    source.last = 106.0
    assert read(source, "2026-12-22 09:30")[TODAY] == 105.0
    assert read(source, "2026-12-22 10:05")[TODAY] == 106.0
    assert len(source.calls) == 2


def test_empty_row_after_the_close_keeps_the_day_unfinished(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last = None
    assert read(source, "2026-12-22 15:45")[TODAY] == 105.0  # ekranda kalır, kapanış sayılmaz
    assert loader.unfinished_day("THYAO.IS") == TODAY
    assert not loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:00"))  # hemen yeniden sorulmaz
    assert loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:50"))
    source.last = 95.0
    assert read(source, "2026-12-22 16:50")[TODAY] == 95.0


def test_day_the_source_never_completes_is_dropped_when_a_newer_day_arrives(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.until = None, "2026-12-23"
    close = read(source, "2026-12-23 16:00", end="2026-12-24")
    assert TODAY not in close.index and close.index[-1] == pd.Timestamp("2026-12-23")


def test_store_is_not_fresh_once_the_market_closes(read):
    read(Live(105.0), "2026-12-22 11:00")
    assert not loader.needs_final_close("THYAO.IS", utc("2026-12-22 15:30"))  # 18:30: kapanış + 30 dk dolmadı
    assert loader.needs_final_close("THYAO.IS", utc("2026-12-22 15:45"))
    assert not loader.needs_final_close("YOK", utc("2026-12-22 15:45"))


def test_paper_portfolio_never_records_a_midday_price(read):
    tracking = paper.add_tracking(strategy_file="s", name="S", code="x", symbols=["THYAO.IS"], source="THYAO.IS",
                                  now=utc("2026-12-22 06:00"))
    source, moment = Live(105.0), {"now": "2026-12-22 11:00"}

    def daily(symbol):
        return read(source, moment["now"], end="2026-12-24").to_frame("close")

    def run(code, frames):
        return {"positions": {key: pd.Series(1.0, index=df.index) for key, df in frames.items()}, "errors": {}}

    daily("THYAO.IS")
    source.last, moment["now"] = None, "2026-12-22 16:00"  # akşam kaynak satırı boş veriyor
    assert paper.record_tracking(tracking, daily, run, now=utc(moment["now"]))["recorded"] == 0
    source.last, moment["now"] = 95.0, "2026-12-22 17:30"
    assert paper.record_tracking(tracking, daily, run, now=utc(moment["now"]))["recorded"] == 1
    assert [float(value) for value in paper.read_journal()["close"]] == [95.0]


def test_nightly_run_during_the_session_leaves_the_day_out(tmp_path):
    source = Live(105.0)
    nightly.run(tmp_path, ["THYAO.IS"], fetch=source, now=utc("2026-12-22 11:37"))
    assert nightly.read_prices(tmp_path / nightly.PRICES_FILE)["THYAO.IS"].index[-1] == pd.Timestamp("2026-12-21")
    assert pack.read_symbol(tmp_path / pack.PACK_DIR, "THYAO.IS").index[-1] == pd.Timestamp("2026-12-21")
    source.last = None  # akşam satır boş: yarım mum geri gelmez
    nightly.run(tmp_path, ["THYAO.IS"], fetch=source, now=utc("2026-12-22 21:05"))
    assert pack.read_symbol(tmp_path / pack.PACK_DIR, "THYAO.IS").index[-1] == pd.Timestamp("2026-12-21")
    source.last = 95.0
    nightly.run(tmp_path, ["THYAO.IS"], fetch=source, now=utc("2026-12-22 22:37"))
    stored = pack.read_symbol(tmp_path / pack.PACK_DIR, "THYAO.IS")["close"]
    assert stored.index[-1] == TODAY and stored.iloc[-1] == pytest.approx(95.0)


def test_each_market_finishes_at_its_own_close():
    evening = utc("2026-12-22 16:30")
    assert market_close.is_final("THYAO.IS", TODAY, evening) and market_close.is_final("7203.T", TODAY, evening)
    assert not market_close.is_final("AAPL", TODAY, evening)
    assert not market_close.is_final("USDTRY=X", TODAY, utc("2026-12-22 22:37"))
    assert not market_close.is_final("7203.T", pd.Timestamp("2026-12-23"), utc("2026-12-23 02:53"))
