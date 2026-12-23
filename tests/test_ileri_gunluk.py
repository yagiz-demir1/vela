"""İleri günlük: geç başlayan iş eksik günleri yazar, kapanmamış gün kaydedilmez (G-1069)."""

from datetime import UTC, datetime

import pandas as pd

from vela.forward import journal
from vela.forward.run import main

ENTRIES = [{"ticker": t, "strategy": "ma_crossover", "params": {"fast": 2, "slow": 3}} for t in ("THYAO.IS", "AAPL")]
DAYS = pd.bdate_range("2026-11-02", "2026-12-23")


class Live:
    """Kaynak: `until` gününe kadar mum verir; son günün fiyatı `last`."""

    def __init__(self, until, last=105.0):
        self.until, self.last = pd.Timestamp(until), last

    def __call__(self, ticker, start, end):
        days = DAYS[(DAYS <= self.until) & (DAYS >= start) & (DAYS < end)]
        close = pd.Series(100.0 + pd.RangeIndex(len(days)) * 0.0, index=days)
        if len(days) and days[-1] == self.until:
            close.iloc[-1] = self.last
        return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6})


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def rows(path):
    return pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["asof", "ticker", "close"])


def record(tmp_path, source, now):
    return journal.record_pending(tmp_path / "g.csv", now=utc(now), source=source, cache_dir=str(tmp_path / "c"), entries=ENTRIES)


def test_run_that_starts_after_midnight_records_the_day_that_just_ended(tmp_path):
    assert record(tmp_path, Live("2026-12-17"), "2026-12-18 01:30") == 2 * 6  # 10–17.12; eskiden 0: 18.12'yi arıyordu
    got = rows(tmp_path / "g.csv")
    assert got["asof"].max() == "2026-12-17" and set(got["ticker"]) == {"THYAO.IS", "AAPL"}
    assert record(tmp_path, Live("2026-12-17"), "2026-12-18 02:00") == 0  # iki kez yazılmaz


def test_days_missed_by_earlier_runs_are_filled(tmp_path):
    record(tmp_path, Live("2026-12-16"), "2026-12-16 23:00")
    assert record(tmp_path, Live("2026-12-22"), "2026-12-23 02:29") == 2 * 4  # 17, 18, 21, 22
    assert sorted(set(rows(tmp_path / "g.csv")["asof"]))[-4:] == ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"]


def test_open_market_is_recorded_only_after_its_close(tmp_path):
    record(tmp_path, Live("2026-12-21"), "2026-12-21 23:00")
    source = Live("2026-12-22", last=105.0)
    assert record(tmp_path, source, "2026-12-22 16:03") == 1  # İstanbul kapandı, New York açık
    today = rows(tmp_path / "g.csv").query("asof == '2026-12-22'")
    assert today["ticker"].tolist() == ["THYAO.IS"]
    source.last = 95.0
    assert record(tmp_path, source, "2026-12-22 22:17") == 1
    assert rows(tmp_path / "g.csv").query("asof == '2026-12-22' and ticker == 'AAPL'")["close"].item() == 95.0


def test_command_without_a_day_fills_the_missing_days(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(journal, "record_pending", lambda path, errors=None: seen.setdefault("path", path) and 3)
    monkeypatch.setattr(journal, "record_signals", lambda asof, path, errors=None: seen.setdefault("asof", asof) and 1)
    assert main(["--journal", "g.csv"]) == 0 and seen == {"path": "g.csv"}
    assert main(["--asof", "2026-12-18", "--journal", "g.csv"]) == 0 and seen["asof"] == "2026-12-18"
