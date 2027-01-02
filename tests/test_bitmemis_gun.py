"""Gün ortası fiyatı kapanış sayılmaz (G-1061). Kaynak sahte: 14:00'te 105, gerçek kapanış 95."""

import json
import os
from datetime import UTC, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import loader, market_close, nightly, pack, store
from vela.data.loader import load_prices
from vela.forward import paper
from vela.web.app import create_app

DAYS = pd.bdate_range("2026-11-02", "2026-12-23")
TODAY = pd.Timestamp("2026-12-22")
END = "2026-12-23"  # bitiş hariç


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def marked() -> list[str]:
    """Önbellek kaydındaki bitmemiş günler."""
    return json.loads(CACHE["dir"].joinpath("THYAO.IS.json").read_text(encoding="utf-8"))["unfinished"]


CACHE: dict = {}


class Live:
    """Gün içi fiyatı değişen kaynak. `last`: 22.12'nin kapanışı; None ise kaynak o günü boş verir."""

    def __init__(self, last=105.0, until="2026-12-22", down=False):
        self.last, self.until, self.down, self.calls, self.scale = last, until, down, [], 1.0

    def __call__(self, symbol, start, end):
        self.calls.append((start, end))
        if self.down:
            raise OSError("kaynak kapalı")
        days = DAYS[(DAYS >= start) & (DAYS < end) & (DAYS <= self.until)]
        close = pd.Series(100.0 * self.scale, index=days)
        if TODAY in close.index:
            close[TODAY] = float("nan") if self.last is None else self.last
        close = close.dropna()
        return pd.DataFrame({name: close for name in ("open", "high", "low", "close")} | {"volume": 1000.0})


def run_flat(code, frames, **kwargs):
    return {"positions": {key: pd.Series(1.0, index=df.index) for key, df in frames.items()}, "errors": {}}


@pytest.fixture
def read(monkeypatch, tmp_path):
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))
    monkeypatch.setitem(CACHE, "dir", tmp_path / "onbellek")
    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path / "kagit"))

    def read(source, now, symbol="THYAO.IS", end=END):
        return load_prices(symbol, "2026-11-02", end, source=source, now=utc(now))

    return read


def test_midday_price_is_replaced_after_the_close(read):
    source = Live(105.0)
    assert read(source, "2026-12-22 11:00")["close"][TODAY] == 105.0
    assert marked() == ["2026-12-22"]
    source.last = 95.0
    assert read(source, "2026-12-22 15:45")["close"][TODAY] == 95.0  # İstanbul 18:45
    assert marked() == []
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
    assert read(source, "2026-12-22 09:30")["close"][TODAY] == 105.0
    assert read(source, "2026-12-22 10:05")["close"][TODAY] == 106.0
    assert len(source.calls) == 2


def test_empty_row_after_the_close_keeps_the_day_unfinished(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last = None
    assert read(source, "2026-12-22 15:45")["close"][TODAY] == 105.0  # ekranda kalır, kapanış sayılmaz
    assert marked() == ["2026-12-22"]
    assert not loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:00"))  # hemen yeniden sorulmaz
    assert loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:50"))
    source.last = 95.0
    assert read(source, "2026-12-22 16:50")["close"][TODAY] == 95.0


def test_day_the_source_never_completes_is_dropped_when_a_newer_day_arrives(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.until = None, "2026-12-23"
    close = read(source, "2026-12-23 16:00", end="2026-12-24")["close"]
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
        return read(source, moment["now"], end="2026-12-24")

    daily("THYAO.IS")
    source.last, moment["now"] = None, "2026-12-22 16:00"  # akşam kaynak satırı boş veriyor
    assert paper.record_tracking(tracking, daily, run_flat, now=utc(moment["now"]))["recorded"] == 0
    source.last, moment["now"] = 95.0, "2026-12-22 17:30"
    assert paper.record_tracking(tracking, daily, run_flat, now=utc(moment["now"]))["recorded"] == 1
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


def test_closed_source_returns_the_cached_table_and_is_not_asked_every_time(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.down = True
    table = read(source, "2026-12-22 16:00")
    assert table["close"][TODAY] == 105.0 and table.attrs[loader.UNFINISHED] == "2026-12-22"
    assert not loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:10"))
    read(source, "2026-12-22 16:10")
    assert len(source.calls) == 2  # bir saat dolmadan yeniden sorulmaz
    with pytest.raises(OSError):  # yeni gün istendi: hata görünür, deneme yine kaydedilir
        read(source, "2026-12-23 09:00", end="2026-12-24")
    assert not loader.needs_final_close("THYAO.IS", utc("2026-12-23 09:10"))


def test_missing_day_is_asked_again_until_the_source_gives_it(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.until = None, "2026-12-23"
    assert TODAY not in read(source, "2026-12-23 16:00", end="2026-12-24").index
    assert marked() == ["2026-12-22"]
    source.last = 95.0
    assert read(source, "2026-12-24 09:00", end="2026-12-25")["close"][TODAY] == 95.0
    assert marked() == []


def test_missing_day_is_given_up_after_a_few_days(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.until = None, "2026-12-23"
    table = read(source, "2026-12-28 16:00", end="2026-12-29")
    assert TODAY not in table.index and loader.UNFINISHED not in table.attrs and marked() == []


def test_rescaled_history_does_not_lose_the_open_day(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.scale = None, 0.98
    assert read(source, "2026-12-22 16:00")["close"].iloc[-1] == 98.0
    assert marked() == ["2026-12-22"]
    source.last = 95.0
    assert read(source, "2026-12-22 20:00")["close"][TODAY] == 95.0


def test_cache_from_the_previous_version_uses_the_file_time(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    meta = CACHE["dir"] / "THYAO.IS.json"
    meta.write_text(json.dumps({"start": "2026-11-02", "end": END}), encoding="utf-8")
    os.utime(meta, (utc("2026-12-22 11:00").timestamp(),) * 2)
    assert loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:00"))
    source.last = 95.0
    assert read(source, "2026-12-22 16:00")["close"][TODAY] == 95.0


def test_mark_travels_with_the_stored_prices(read, tmp_path, monkeypatch):
    """Depo dosyası yazılamazsa önbellek yenilense de portföy depodaki gün içi fiyatını kaydetmez."""
    store.write_prices("THYAO.IS", read(Live(105.0), "2026-12-22 11:00"), root=tmp_path)
    read(Live(95.0), "2026-12-22 16:00")
    assert marked() == []
    paper.add_tracking(strategy_file="s", name="S", code="x", symbols=["THYAO.IS"], source="THYAO.IS",
                       now=utc("2026-12-22 06:00"))
    moment = {"now": "2026-12-22 17:00"}
    client = TestClient(create_app(store_root=tmp_path, source=Live(down=True), research_runner=run_flat,
                                   paper_clock=lambda: utc(moment["now"])), base_url="http://127.0.0.1")
    assert client.post("/api/paper/check").json() == {"recorded": 0, "remaining": 0, "errors": {}}
    store.write_prices("THYAO.IS", read(Live(95.0), "2026-12-22 17:30"), root=tmp_path)
    assert client.post("/api/paper/check").json()["recorded"] == 1
    assert [float(value) for value in paper.read_journal()["close"]] == [95.0]


def old_format(meta, at: str) -> None:
    meta.write_text(json.dumps({"start": "2026-11-02", "end": END}), encoding="utf-8")
    os.utime(meta, (utc(at).timestamp(),) * 2)


def test_old_record_survives_a_failed_retry_and_the_update_button(read):
    source, meta = Live(105.0), CACHE["dir"] / "THYAO.IS.json"
    read(source, "2026-12-22 11:00")
    old_format(meta, "2026-12-22 11:00")
    source.down = True
    assert read(source, "2026-12-22 16:00").attrs[loader.UNFINISHED] == "2026-12-22"
    source.down, source.last = False, None
    old_format(meta, "2026-12-22 11:00")
    assert loader.forget_latest_day("THYAO.IS")  # Ayarlar → Şimdi güncelle
    assert read(source, "2026-12-22 16:00").attrs[loader.UNFINISHED] == "2026-12-22"
    source.last = 95.0
    assert read(source, "2026-12-22 23:00")["close"][TODAY] == 95.0


def test_store_file_from_the_previous_version_uses_the_file_time(tmp_path):
    prices = Live(105.0)("THYAO.IS", "2026-11-02", END)
    store.write_prices("THYAO.IS", prices, root=tmp_path)
    path = store.store_path("THYAO.IS", root=tmp_path)
    prices.to_parquet(path)  # işaretsiz: eski sürüm
    for at, days in (("2026-12-22 11:00", {TODAY}), ("2026-12-22 16:00", set())):
        os.utime(path, (utc(at).timestamp(),) * 2)
        assert loader.unfinished_days(store.read_prices("THYAO.IS", root=tmp_path)) == days


def test_midday_price_is_not_accepted_after_a_long_break(read):
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last = 95.0
    assert read(source, "2026-12-30 09:00")["close"][TODAY] == 95.0


def test_broken_record_does_not_fail_the_request(read):
    read(Live(105.0), "2026-12-22 11:00")
    (CACHE["dir"] / "THYAO.IS.json").write_text("", encoding="utf-8")
    assert loader.needs_final_close("THYAO.IS", utc("2026-12-22 16:00")) is False


def test_a_day_the_source_skips_does_not_hold_back_the_next_day(read):
    """22.12 hiç gelmiyor, 23.12 öğlen iniyor: 23.12 de kapanmadan yazılmaz, kapanınca beklemeden yazılır."""
    tracking = paper.add_tracking(strategy_file="s", name="S", code="x", symbols=["THYAO.IS"], source="THYAO.IS",
                                  now=utc("2026-12-22 06:00"))
    source = Live(105.0)
    read(source, "2026-12-22 11:00")
    source.last, source.until = None, "2026-12-23"
    midday = read(source, "2026-12-23 11:00", end="2026-12-24")
    assert marked() == ["2026-12-22", "2026-12-23"] and TODAY not in midday.index

    def check(table, now):
        return paper.record_tracking(tracking, lambda symbol: table, run_flat, now=utc(now))["recorded"]

    assert check(midday, "2026-12-23 16:00") == 0
    evening = read(source, "2026-12-23 16:00", end="2026-12-24")
    assert check(evening, "2026-12-23 16:00") == 1
    assert list(paper.read_journal()["date"].astype(str)) == ["2026-12-23"]


def test_index_futures_close_with_the_other_cme_contracts():
    assert market_close.close_time("ES=F", TODAY) == market_close.close_time("GC=F", TODAY)


def test_future_keeps_trading_into_the_same_daily_bar_until_midnight_in_new_york():
    """G-2288: 30.12.2026'da ham petrol 03.05 UTC'de 78,49 göründü, kesin kapanış 76,36."""
    night, morning = utc("2026-12-23 03:05"), utc("2026-12-23 05:30")
    assert not market_close.is_final("CL=F", TODAY, night) and market_close.is_final("CL=F", TODAY, morning)
    assert not market_close.is_final("XYZ=F", TODAY, night)  # katalogda olmayan vadeli
    assert all(market_close.is_final(symbol, TODAY, night) for symbol in ("AAPL", "^MOVE"))
    assert market_close.has_closed("CL=F", TODAY, night)  # oturum bitmiştir; yalnız fiyatı kesin değildir


def test_paper_tracking_waits_for_the_final_close_of_a_future():
    tracking = {"created_at": "2026-12-21T12:00:00+00:00"}
    index = pd.DatetimeIndex(["2026-12-21", "2026-12-22"])
    assert paper.pending_days(tracking, "GC=F", index, None, utc("2026-12-23 03:05")) == [index[0]]
    assert paper.pending_days(tracking, "GC=F", index, None, utc("2026-12-23 05:30")) == list(index)


def test_friday_rate_is_not_final_before_the_buffer_of_sunday_night():
    friday = pd.Timestamp("2026-12-18")
    assert not market_close.is_final("EURUSD=X", friday, utc("2026-12-21 00:01"))
    assert market_close.is_final("EURUSD=X", friday, utc("2026-12-21 00:30"))
