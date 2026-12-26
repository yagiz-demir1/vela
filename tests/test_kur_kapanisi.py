"""G-1596: Yahoo Ağustos 2010'dan beri kurların günlük kapanışına günün açılışını yazar; doğrusu ertesi günün açılışıdır."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from vela.causal import workspace
from vela.data import fx_close, loader, nightly, old_prices, yahoo_errors
from vela.data.loader import _fetch_yfinance as real_fetch  # testlerde kapatılmadan önceki gerçek işlev

DAYS = pd.bdate_range("2016-06-20", periods=9)  # pazartesi … ertesi perşembe
OPENS = [1.13, 1.131, 1.125, 1.133, 1.134, 1.103, 1.101, 1.107, 1.112]
LATER = datetime(2016, 12, 1, 12, tzinfo=UTC)


def yahoo(opens=OPENS, days=DAYS, spread=0.001):
    """Yahoo'nun `auto_adjust=False` tablosu, hatasıyla: kapanış = açılış, en yüksek ve en düşük gerçek."""
    opens = pd.Series(opens, index=days, dtype=float)
    after = opens.shift(-1).fillna(opens)
    high, low = np.maximum(opens, after) + spread, np.minimum(opens, after) - spread
    return pd.DataFrame({"Open": opens, "High": high, "Low": low, "Close": opens, "Adj Close": opens, "Volume": 0.0})


@pytest.fixture
def served(monkeypatch):
    """Yahoo'nun cevabı: `served["table"]`in istenen günleri; istenen aralıklar `served["asked"]`."""
    state = {"table": yahoo(), "asked": []}

    def download(ticker, start=None, end=None, **options):
        state["asked"].append((start, end))
        table = state["table"]
        return table[(table.index >= start) & (table.index < end)]

    monkeypatch.setattr(yahoo_errors, "download", download)
    monkeypatch.setattr("yfinance.Ticker", lambda ticker: type("T", (), {"splits": pd.Series(dtype=float)})())
    return state


def test_the_close_of_a_day_is_the_open_of_the_next_day():
    fixed = fx_close.true_closes("EURUSD=X", yahoo(), LATER)
    assert fixed["Close"].tolist()[:-1] == OPENS[1:]
    assert fixed["Adj Close"].tolist()[:-1] == OPENS[1:]
    assert fixed["Open"].tolist()[:-1] == OPENS[:-1]
    # Brexit oylaması 23.06.2016 gecesi sayıldı: düşüş cuma 24'ünün getirisidir, pazartesi 27'nin değil.
    returns = fixed["Close"].pct_change()
    assert returns.idxmin() == pd.Timestamp("2016-06-24")


def test_the_candle_contains_its_new_close():
    raw = yahoo(spread=0.0)
    raw["High"], raw["Low"] = raw["Open"], raw["Open"]  # hafta sonu boşluğu cuma mumunun dışında kalabilir
    fixed = fx_close.true_closes("EURUSD=X", raw, LATER).iloc[:-1]  # son günün kapanışı henüz bilinmiyor
    assert (fixed["High"] >= fixed["Close"]).all() and (fixed["Low"] <= fixed["Close"]).all()


def test_days_before_the_fault_and_other_symbols_are_untouched():
    old = yahoo(days=pd.bdate_range("2010-07-19", periods=9))
    old["Close"] += 0.002
    pd.testing.assert_frame_equal(fx_close.true_closes("EURUSD=X", old, LATER), old)
    pd.testing.assert_frame_equal(fx_close.true_closes("AAPL", yahoo(), LATER), yahoo())
    empty = yahoo().iloc[:0]
    pd.testing.assert_frame_equal(fx_close.true_closes("EURUSD=X", empty, LATER), empty)


def test_a_day_without_a_close_still_gives_its_open():
    raw = yahoo()
    raw.iloc[4, raw.columns.get_indexer(["Close", "Adj Close"])] = np.nan  # Yahoo'nun yarım satırı
    fixed = fx_close.true_closes("EURUSD=X", raw, LATER)
    assert fixed["Close"].iloc[3] == OPENS[4] and fixed["Close"].iloc[4] == OPENS[5]


def test_the_running_day_keeps_its_live_price_and_a_finished_last_day_with_the_open_is_dropped():
    raw = yahoo()
    last = raw.index[-1]
    running = datetime(2016, 6, 30, 9, tzinfo=UTC)
    assert fx_close.true_closes("EURUSD=X", raw, running)["Close"].iloc[-1] == OPENS[-1]
    finished = datetime(2016, 7, 1, 9, tzinfo=UTC)
    assert pd.isna(fx_close.true_closes("EURUSD=X", raw, finished).loc[last, "Close"])  # açılış, kapanış değildir
    raw.loc[last, ["Close", "Adj Close"]] = 1.1125  # canlı satırdan kalan gerçek son fiyat
    assert fx_close.true_closes("EURUSD=X", raw, finished).loc[last, "Close"] == 1.1125


def test_an_open_after_a_long_gap_is_not_the_close():
    raw = yahoo(days=[*DAYS[:5], *(DAYS[5:] + pd.Timedelta(days=21))])
    fixed = fx_close.true_closes("EURUSD=X", raw, LATER)
    assert fixed["Close"].iloc[3] == OPENS[4]
    assert pd.isna(fixed["Close"].iloc[4])


def test_download_asks_for_the_next_day_and_returns_the_asked_days(served):
    out = real_fetch("EURUSD=X", "2016-06-20", "2016-06-25")
    assert out.index[-1] == pd.Timestamp("2016-06-24") and len(out) == 5
    assert out["close"].tolist() == OPENS[1:6] and out["raw_close"].tolist() == OPENS[1:6]
    served["asked"].clear()
    real_fetch("AAPL", "2016-06-20", "2016-06-25")
    assert served["asked"] == [("2016-06-20", "2016-06-25")]


def test_the_cache_written_with_the_fault_is_downloaded_again(served, tmp_path):
    def faulty(ticker, start, end):
        table = served["table"]
        return loader.from_yahoo(table[(table.index >= start) & (table.index < end)])

    now = datetime(2016, 6, 28, 12, tzinfo=UTC)
    before = loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-28", source=faulty, cache_dir=tmp_path, now=now)
    assert before["close"].tolist() == OPENS[:6]
    after = loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-30", source=real_fetch, cache_dir=tmp_path, now=LATER)
    assert after["close"].tolist() == OPENS[1:9]


def test_the_nightly_file_written_with_the_fault_is_downloaded_again(served):
    old = nightly._normalize(loader.from_yahoo(served["table"].iloc[:8]))
    table, status, _ = nightly.update_symbol("EURUSD=X", old, real_fetch, pd.Timestamp("2016-06-29"))
    assert status == "yeniden"
    assert table["close"].tolist()[:7] == OPENS[1:8]


def test_every_corrected_rate_carries_a_version_so_the_app_renews_its_cache():
    days = pd.bdate_range("2009-01-01", "2012-12-31")
    frames = []
    for level in (1.2, 1.21):  # 2010 sonrası kapanışlar değişti: sürüm de değişir
        df = pd.DataFrame({c: 1.2 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
        df.loc["2010-08-02":, ["close", "raw_close", "high"]] = level
        frames.append(df)
    ecb = pd.DataFrame({c: 1.2 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    versions = [old_prices.apply({"JPY=X": df}, {"JPY=X": ecb})[1].get("JPY=X") for df in frames]
    assert all(versions) and versions[0] != versions[1]


def test_a_wrong_open_is_dropped_with_its_candle_ends():
    """Yahoo'nun hatalı günü artık iki satıra yayılır: önceki günün kapanışı ve o günün açılışı."""
    days = pd.bdate_range("2012-01-02", periods=30)
    good = pd.DataFrame({c: 1.2 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    df = good.copy()
    df.loc[days[10], ["open", "high"]] = 1.49
    df.loc[days[15], ["open", "low"]] = 0.9
    fixed = old_prices.fix_rate(df, good)
    for day in (days[10], days[15]):
        assert pd.isna(fixed.loc[day, "open"])
        assert fixed.loc[day, ["high", "low", "close"]].tolist() == [1.2] * 3
    pd.testing.assert_frame_equal(fixed.drop([days[10], days[15]]), df.drop([days[10], days[15]]))


def test_the_local_causality_table_is_rebuilt():
    assert workspace.SCHEMA >= 11
