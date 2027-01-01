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


def test_failing_ticker_is_asked_once_per_run_and_reported_once(tmp_path):
    calls = []

    def source(ticker, start, end):
        calls.append(ticker)
        if ticker == "AAPL":
            raise ConnectionError("kaynak kapalı")
        return Live("2026-12-17")(ticker, start, end)

    errors = []
    journal.record_pending(tmp_path / "g.csv", now=utc("2026-12-18 01:30"), source=source,
                           cache_dir=str(tmp_path / "c"), entries=ENTRIES, errors=errors)
    assert calls.count("AAPL") == 1 and len(errors) == 1  # eskiden her gün yeniden: 7 istek, 7 hata satırı


def test_summary_keeps_assets_whose_last_day_is_not_written_yet(tmp_path):
    from vela.web.forward_api import summarize

    record(tmp_path, Live("2026-12-21"), "2026-12-21 23:00")
    record(tmp_path, Live("2026-12-22", last=110.0), "2026-12-22 16:03")  # yalnız İstanbul'un 22.12'si yazıldı
    path = tmp_path / "g.csv"
    frame = pd.read_csv(path)
    frame["position"] = 1.0
    frame.to_csv(path, index=False)
    strategy = summarize(path)["strategies"][0]
    assert strategy["in_position"] == 2  # New York satırı son günde yok ama pozisyonda
    assert abs(strategy["curve"][-1]["bench"] - 1.1025) < 1e-9  # (1.155 + 1.05) / 2; eskiden yalnız İstanbul: 1.155


def test_rows_written_before_the_close_are_left_out_of_the_result_but_stay_in_the_file(tmp_path):
    from vela.forward import scorecard
    from vela.web.forward_api import summarize

    path = tmp_path / "g.csv"
    row = {"ticker": "AAPL", "strategy": "ma_crossover", "params": "{}", "position": 1.0, "prev_date": "", "prev_close": ""}
    pd.DataFrame([
        {**row, "asof": "2026-12-01", "close": 100.0, "recorded_at": "2026-12-01T22:17:00+00:00"},
        {**row, "asof": "2026-12-02", "close": 150.0, "recorded_at": "2026-12-02T15:10:00+00:00"},  # New York açıkken
        {**row, "asof": "2026-12-03", "close": 110.0, "recorded_at": "2026-12-03T22:17:00+00:00"},
    ]).to_csv(path, index=False)
    summary = summarize(path)
    assert summary["days"] == 2 and summary["early"] == 1
    assert [point["date"] for point in summary["strategies"][0]["curve"]] == ["2026-12-01", "2026-12-03"]
    assert abs(summary["strategies"][0]["bench_return"] - 0.10) < 1e-9  # 100 -> 110; gün ortası 150 sayılmaz
    (line,) = scorecard.journal_lines(path)
    assert abs(line["bench_return"] - 0.10) < 1e-9
    assert len(pd.read_csv(path)) == 3  # dosyadan satır silinmez
