"""G-1471: kripto çiftleri Binance arşivinden, her kurulumda ayrı indirilir; öteki sembollerin yolu değişmez."""

import io
import zipfile
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from vela.data import binance, intraday, loader, nightly
from vela.data.symbols import get_symbol, load_symbols, select_symbols
from vela.data.yahoo_errors import SourceError
from vela.engine.market_rules import allow_shorts, describe_cost
from vela.engine.sessions import usable_opens
from vela.forward.scorecard import judge, line_stats
from vela.indicators.extra import bars_per_year_each

NOW = datetime(2024, 11, 20, 12, tzinfo=UTC)


def archive(stamps, unit="ms", header=False):
    """Arşivdeki gibi zip: başlıksız csv, 12 sütun."""
    lines = ["open_time,open,high,low,close,volume,close_time,a,b,c,d,e"] if header else []
    for stamp in stamps:
        i = (pd.Timestamp(stamp) - pd.Timestamp("2025-01-01")) // pd.Timedelta(days=1)  # fiyat güne bağlı, dosyaya değil
        lines.append(f"{pd.Timestamp(stamp).as_unit(unit).value // 10 ** (9 if unit == 's' else 6 if unit == 'ms' else 3)},"
                     f"{10000 + i},{10003 + i},{9999 + i},{10001 + i},{5000 + i},0,0,0,0,0,0")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        target.writestr("x.csv", "\n".join(lines))
    return out.getvalue()


class Archive:
    """Sahte arşiv: istenen dosyaları yazar; `missing` içindekiler yoktur."""

    def __init__(self, missing=()):
        self.asked, self.missing = [], missing

    def __call__(self, url):
        name = url.rsplit("/", 1)[1].removesuffix(".zip")
        self.asked.append(name)
        if name in self.missing:
            return None
        _, interval, first = name.split("-", 2)
        monthly = "/monthly/" in url
        start = pd.Timestamp(first)
        end = start + (pd.offsets.MonthBegin(1) if monthly else pd.Timedelta(days=1))
        return archive(pd.date_range(start, end, freq="D" if interval == "1d" else "h", inclusive="left"))


def test_catalog_lists_the_pairs_in_their_own_group():
    assert select_symbols(asset_class="kripto") == select_symbols(group="kripto") == list(binance.FIRST_MONTH)
    row = get_symbol("BTCUSDT")
    assert (row["exchange"], row["currency"], row["timezone"], row["indices"]) == ("BINANCE", "USD", "UTC", [])
    assert "BTCUSDT" not in select_symbols(asset_class="doviz")


@pytest.mark.parametrize("unit, header", [("ms", False), ("us", False), ("ms", True)])
def test_archive_file_is_read_in_both_time_units(unit, header):
    table = binance.parse(archive(["2025-01-01", "2025-01-02"], unit, header))
    assert list(table.index) == [pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2025-01-02", tz="UTC")]
    assert table.iloc[1].tolist() == [10001, 10004, 10000, 10002, 5001]


def test_whole_history_uses_monthly_files_then_daily_ones(monkeypatch):
    source = Archive()
    monkeypatch.setattr(binance, "_get", source)
    table = binance.fetch("XRPUSDT", "1d", "2000-01-01", "2024-11-21", NOW)
    assert sorted(source.asked)[0] == "XRPUSDT-1d-2018-05"
    monthly = [name for name in source.asked if name.count("-") == 3]
    assert len(monthly) == 78 and len(source.asked) == 78 + 19  # 05.2018–10.2024 ve 1–19 Kasım
    assert table.index.equals(pd.date_range("2018-05-01", "2024-11-19", tz="UTC", name="date"))


def test_new_days_ask_only_their_own_files(monkeypatch):
    source = Archive()
    monkeypatch.setattr(binance, "_get", source)
    table = binance.fetch("BTCUSDT", "1h", "2024-10-31", "2024-11-02", NOW)
    assert sorted(source.asked) == ["BTCUSDT-1h-2024-10-31", "BTCUSDT-1h-2024-11-01"] and len(table) == 48


def test_unpublished_yesterday_is_not_an_error_but_an_old_hole_is(monkeypatch):
    monkeypatch.setattr(binance, "_get", Archive(missing=["BTCUSDT-1d-2024-11-19"]))
    assert binance.fetch("BTCUSDT", "1d", "2024-11-17", "2024-11-21", NOW).index[-1] == pd.Timestamp("2024-11-18", tz="UTC")
    for hole, start in (("BTCUSDT-1d-2024-11-05", "2024-11-01"), ("BTCUSDT-1d-2020-03", "2020-01-01")):
        monkeypatch.setattr(binance, "_get", Archive(missing=[hole]))
        with pytest.raises(SourceError, match="Binance"):
            binance.fetch("BTCUSDT", "1d", start, "2024-11-21", NOW)


def test_loader_reads_crypto_from_the_archive_and_adds_new_days(tmp_path, monkeypatch):
    source = Archive()
    monkeypatch.setattr(binance, "_get", source)
    first = loader.load_prices("BTCUSDT", "2024-01-01", "2024-03-10", cache_dir=str(tmp_path))
    assert first.index.equals(pd.date_range("2024-01-01", "2024-03-09")) and (first["raw_close"] == first["close"]).all()
    source.asked.clear()
    more = loader.load_prices("BTCUSDT", "2024-01-01", "2024-03-12", cache_dir=str(tmp_path))
    assert more.index[-1] == pd.Timestamp("2024-03-11")
    assert min(source.asked) >= "BTCUSDT-1d-2024-03"  # eski aylar yeniden inmez


def test_loader_keeps_the_old_path_for_other_symbols(tmp_path, monkeypatch):
    monkeypatch.setattr(binance, "fetch_daily", lambda *a: pytest.fail("Binance'e soruldu"))
    days = pd.bdate_range("2024-01-01", "2024-02-01")
    frame = pd.DataFrame(100.0, index=days, columns=["open", "high", "low", "close", "volume", "raw_close"])
    monkeypatch.setattr(loader, "_fetch_yfinance", lambda *a: frame)
    assert len(loader.load_prices("AAPL", "2024-01-01", "2024-02-02", cache_dir=str(tmp_path))) == len(days)


def test_hourly_store_downloads_only_from_the_last_stored_day(tmp_path, monkeypatch):
    calls = []

    def fetch(symbol, interval, start, end, now=None):
        calls.append(start)
        index = pd.date_range(max(start, "2024-10-01"), "2024-10-05" if len(calls) == 1 else "2024-10-07", freq="h", tz="UTC",
                              inclusive="left", name="date")
        return pd.DataFrame(float(len(calls)), index=index, columns=binance.COLUMNS)

    monkeypatch.setattr(binance, "fetch", fetch)
    for _ in range(2):
        assert intraday.update_hourly_store(["BTCUSDT"], root=tmp_path) == {"yazilan": ["BTCUSDT"], "hatalar": {}}
    assert calls == ["2000-01-01", "2024-10-04"]
    stored = intraday.read_hourly("BTCUSDT", "1h", tmp_path)
    assert len(stored) == 6 * 24 and stored["close"].iloc[0] == 1 and stored["close"].iloc[-1] == 2
    assert len(intraday.read_hourly("BTCUSDT", "4h", tmp_path)) == 6 * 6


def test_resampling_starts_at_the_first_bar_of_each_local_day():
    # Yaz saatine geçilen gün (31.03.2024, Berlin) ve sabah eksik mum: grup günün ilk mumundan sayılır.
    index = pd.date_range("2024-03-30 08:00", "2024-04-01 12:00", freq="h", tz="UTC", name="date").delete([1, 20])
    values = np.random.default_rng(0).random((len(index), 5))
    table = pd.DataFrame(values, index=index, columns=binance.COLUMNS)
    expected = [day.resample("4h", origin="start", label="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        for _, day in table.tz_convert("Europe/Berlin").groupby(table.index.tz_convert("Europe/Berlin").date)]
    pd.testing.assert_frame_equal(intraday.resample_hours(table, 4, "Europe/Berlin"),
                                  pd.concat(expected).tz_convert("UTC"), check_exact=True, check_freq=False)


def test_crypto_never_enters_the_nightly_pack(monkeypatch, tmp_path):
    asked = {}
    monkeypatch.setattr(nightly, "prepare", lambda folder, symbols, **options: asked.update(symbols=symbols) or {})
    monkeypatch.setattr(nightly, "report", lambda summary: "")
    monkeypatch.setattr(nightly, "exit_code", lambda summary: 0)
    nightly.main(["--dir", str(tmp_path)])
    assert not set(binance.FIRST_MONTH) & set(asked["symbols"])
    assert len(asked["symbols"]) == len(load_symbols()) - len(binance.FIRST_MONTH)


def test_cost_is_the_exchange_fee_plus_slippage():
    assert describe_cost("BTCUSDT") == "kripto 12 bps (komisyon 10 + kayma 2)" and allow_shorts("BTCUSDT")


def test_indicator_year_is_365_only_for_days_without_weekends():
    every = pd.date_range("2024-01-01", periods=400)
    assert (bars_per_year_each(every)[10:] == 365).all()
    assert (bars_per_year_each(pd.bdate_range("2024-01-01", periods=400)) == 252).all()
    assert (bars_per_year_each(pd.date_range("2024-01-01", periods=24 * 40, freq="h", tz="UTC"))[24 * 10:] == 365 * 24).all()


@pytest.mark.parametrize("days, year", [(pd.date_range("2024-01-01", periods=120), 365),
                                        (pd.bdate_range("2024-01-01", periods=120), 252)])
def test_paper_scorecard_uses_the_market_year(days, year):
    returns = np.random.default_rng(1).normal(0.001, 0.01, len(days))
    daily = pd.DataFrame({"symbol": "X", "date": days.strftime("%Y-%m-%d"), "prev_position": 1.0, "price_return": 0.0,
                          "strat_return": returns})
    assert judge(line_stats(daily), 1)["excess_annual"] == pytest.approx(returns[1:].mean() * year)


def test_open_equal_to_the_last_close_is_real_only_in_a_market_that_never_closes():
    def table(days):
        close = 100 + np.random.default_rng(2).normal(0, 1, len(days)).cumsum()
        start = np.r_[close[0], close[:-1]]
        return pd.DataFrame({"open": start, "high": np.maximum(start, close) + 1, "low": np.minimum(start, close) - 1,
                             "close": close}, index=days)

    assert usable_opens(table(pd.date_range("2024-01-01", periods=366))).notna().all()
    assert usable_opens(table(pd.bdate_range("2024-01-01", periods=250))).isna().all()
    copied = table(pd.date_range("2024-01-01", periods=366))
    assert usable_opens(copied.assign(open=copied["close"])).isna().all()  # o günün kapanışının kopyası kriptoda da hata


def test_month_that_just_ended_is_read_day_by_day(monkeypatch):
    source = Archive(missing=["BTCUSDT-1d-2024-11"])  # aylık dosya henüz çıkmadı
    monkeypatch.setattr(binance, "_get", source)
    table = binance.fetch("BTCUSDT", "1d", "2024-11-01", "2024-12-08", datetime(2024, 12, 7, 12, tzinfo=UTC))
    assert len(table) == 36 and "BTCUSDT-1d-2024-11" not in source.asked


def test_rows_stop_at_the_first_unpublished_day(monkeypatch):
    monkeypatch.setattr(binance, "_get", Archive(missing=["BTCUSDT-1h-2024-11-18"]))
    table = binance.fetch("BTCUSDT", "1h", "2024-11-10", "2024-11-21", NOW)
    assert table.index[-1] == pd.Timestamp("2024-11-17 23:00", tz="UTC")  # 19'u var ama 18'i yok


def test_sunday_published_later_on_monday_arrives_the_same_day(tmp_path, monkeypatch):
    def load(hour, missing):
        now = datetime(2026, 12, 14, hour, tzinfo=UTC)
        monkeypatch.setattr(binance, "_get", Archive(missing))
        monkeypatch.setattr(binance, "fetch_daily", lambda symbol, start, end: (
            lambda t: t.set_axis(t.index.tz_localize(None)).assign(raw_close=t["close"].to_numpy()))(
                binance.fetch(symbol, "1d", start, end, now)))
        return loader.load_prices("BTCUSDT", "2026-11-20", "2026-12-15", cache_dir=str(tmp_path), now=now).index[-1]

    assert load(1, ["BTCUSDT-1d-2026-12-13"]) == pd.Timestamp("2026-12-12")
    assert load(12, []) == pd.Timestamp("2026-12-13")
