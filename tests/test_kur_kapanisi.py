"""G-1596: Yahoo Ağustos 2010'dan beri kurların günlük kapanışına günün açılışını yazar; doğrusu ertesi günün açılışıdır."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fx_close, loader, market_close, nightly, old_prices, pack, pack_sync, yahoo_errors
from vela.data.loader import _fetch_yfinance as real_fetch  # testlerde kapatılmadan önceki gerçek işlev
from vela.indicators import relative
from vela.web.app import create_app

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
    raw["High"], raw["Low"] = raw["Open"], raw["Open"]
    fixed = fx_close.true_closes("EURUSD=X", raw, LATER).iloc[:-1]  # son günün kapanışı henüz bilinmiyor
    assert (fixed["High"] >= fixed["Close"]).all() and (fixed["Low"] <= fixed["Close"]).all()
    assert fixed["Close"].iloc[0] == OPENS[1]


def test_the_close_before_a_weekend_is_mondays_open_even_outside_the_days_range():
    """G-1750: cumanın aralığı 1,133–1,136; pazartesi 1,103'te açılır. Kapanış aralığın ucuna çekilirse (1,133) "kapanış =
    dip" pazartesinin düşüşünü önceden söyler; kapanış o açılışsa pazartesinin getirisi açılıştan başlar."""
    raw = yahoo()
    friday, monday = DAYS[4], DAYS[5]
    raw.loc[friday, ["High", "Low"]] = [1.136, 1.133]
    fixed = fx_close.true_closes("EURUSD=X", raw, LATER)
    assert fixed.loc[friday, ["High", "Low", "Close"]].tolist() == [1.136, 1.103, 1.103]
    assert fixed.loc[monday, "Open"] == 1.103


def test_the_close_does_not_tell_the_weekend_gap():
    """Rastgele yürüyüş: cuma kapanışı günün ucundayken sonraki günün getirisinin beklentisi sıfır olmalı."""
    days = pd.bdate_range("2011-01-03", periods=4000)
    rng = np.random.default_rng(1750)
    gaps = np.where(days.dayofweek == 0, rng.normal(0, 0.004, len(days)), 0.0)  # hafta sonu sıçraması kalıcıdır
    level = np.cumsum(gaps + rng.normal(0, 0.004, len(days)))
    path, opens = np.exp(level), np.exp(np.r_[0.0, level[:-1]] + gaps)
    high, low = np.maximum(opens, path) * 1.0005, np.minimum(opens, path) * 0.9995
    raw = pd.DataFrame({"Open": opens, "High": high, "Low": low, "Close": opens, "Adj Close": opens, "Volume": 0.0}, index=days)
    fixed = fx_close.true_closes("EURUSD=X", raw, datetime(2030, 1, 1, tzinfo=UTC))
    later = fixed["Close"].pct_change().shift(-1)
    friday = fixed.index.dayofweek == 4
    top, bottom = friday & (fixed["Close"] >= raw["High"]), friday & (fixed["Close"] <= raw["Low"])
    assert min(top.sum(), bottom.sum()) > 50
    signed = pd.concat([later[top], -later[bottom]]).dropna()
    assert abs(signed.mean()) < 2.5 * signed.std() / len(signed) ** 0.5


@pytest.mark.parametrize("bad", [44.0, 0.0])
def test_a_wrong_open_does_not_become_the_previous_close(bad):
    raw = yahoo()
    raw.loc[DAYS[2], "Open"] = bad
    before = raw.loc[DAYS[1]]
    fixed = fx_close.true_closes("TWD=X", raw, LATER).loc[DAYS[1]]
    assert fixed["High"] == before["High"] and fixed["Low"] == before["Low"]
    assert before["Low"] <= fixed["Close"] <= before["High"]


@pytest.mark.parametrize("bad, back", [(1.06, 1.134), (1.2, 1.135)])
def test_a_wrong_open_after_a_weekend_is_pulled_into_the_range(bad, back):
    """Aralıktan %1'den çok taşan pazartesi açılışı, sonraki açılış eski düzeye döndüyse hatalıdır (KRW, TWD, CNY'de sık)."""
    raw = yahoo()
    friday, monday, tuesday = DAYS[4], DAYS[5], DAYS[6]
    raw.loc[friday, ["High", "Low"]] = [1.136, 1.133]
    raw.loc[monday, "Open"], raw.loc[tuesday, "Open"] = bad, back
    fixed = fx_close.true_closes("KRW=X", raw, LATER)
    assert fixed.loc[friday, ["High", "Low"]].tolist() == [1.136, 1.133]
    assert fixed.loc[friday, "Close"] == (1.133 if bad < 1.1 else 1.136)
    raw = raw.loc[:monday]  # sonraki açılış henüz yok: büyük sıçrama doğrulanamaz
    assert pd.isna(fx_close.true_closes("KRW=X", raw, LATER).loc[friday, "Close"])


def test_a_saturday_row_does_not_become_fridays_close():
    raw = yahoo()
    saturday = DAYS[4] + pd.Timedelta(days=1)
    extra = raw.loc[[DAYS[4]]].set_axis([saturday]).assign(Open=1.129)
    fixed = fx_close.true_closes("EURUSD=X", pd.concat([raw, extra]).sort_index(), LATER)
    pd.testing.assert_frame_equal(fixed, fx_close.true_closes("EURUSD=X", raw, LATER), check_freq=False)
    alone = pd.concat([raw.drop(DAYS[4]), extra]).sort_index()  # cuması yok: cumartesi satırı onun yerindedir
    assert fx_close.true_closes("EURUSD=X", alone, LATER).loc[saturday, "Close"] == 1.103


def test_a_missing_weekday_is_not_a_holiday():
    raw = yahoo()
    tuesday = DAYS[1]
    raw.loc[tuesday, ["High", "Low"]] = [1.1315, 1.1305]
    fixed = fx_close.true_closes("EURUSD=X", raw.drop(DAYS[2]), LATER)  # çarşamba yok; perşembe 1,133'te açılır
    assert fixed.loc[tuesday, ["High", "Close"]].tolist() == [1.1315, 1.1315]
    holiday = pd.DatetimeIndex(["2014-12-24", "2014-12-26", "2014-12-29"])  # noel perşembe: aradaki gün tatildir
    raw = yahoo([1.22, 1.215, 1.214], holiday)
    raw.loc[holiday[0], ["High", "Low"]] = [1.221, 1.219]
    assert fx_close.true_closes("EURUSD=X", raw, LATER).loc[holiday[0], ["Low", "Close"]].tolist() == [1.215, 1.215]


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


def test_the_running_day_keeps_its_live_price_and_a_finished_last_day_stays_blank_until_the_next_open():
    raw = yahoo()
    last = raw.index[-1]
    running = datetime(2016, 6, 30, 9, tzinfo=UTC)
    assert fx_close.true_closes("EURUSD=X", raw, running)["Close"].iloc[-1] == OPENS[-1]
    finished = datetime(2016, 7, 1, 9, tzinfo=UTC)
    assert pd.isna(fx_close.true_closes("EURUSD=X", raw, finished).loc[last, "Close"])  # açılış, kapanış değildir
    raw.loc[last, ["Close", "Adj Close"]] = 1.1125  # açılışın kopyası değil; yine de ertesi açılışla değişir (G-1755)
    assert fx_close.true_closes("EURUSD=X", raw, running).loc[last, "Close"] == 1.1125
    assert fx_close.true_closes("EURUSD=X", raw, finished)[["Close", "Adj Close"]].loc[last].isna().all()


def test_a_finished_close_never_changes_when_later_days_arrive():
    """G-1755: canlı takip ve alarm kapanışı yazıldığı gün okur; sonraki günler onu değiştirirse geçmiş testten ayrılır."""
    rng = np.random.default_rng(1755)
    days = pd.bdate_range("2016-05-02", periods=60)
    raw = yahoo(list(1.1 + rng.normal(0, 0.004, 60).cumsum()), days)
    own = rng.random(60) < 0.4  # Yahoo'nun kapanışı bu günlerde açılışın kopyası değil (EURTRY'de olduğu gibi)
    for column in ("Close", "Adj Close"):
        raw[column] = raw[column].where(~own, raw["Low"] + 0.9 * (raw["High"] - raw["Low"]))
    final = fx_close.true_closes("EURTRY=X", raw, LATER)["Close"]
    for size in range(5, 60):
        now = (days[size - 1] + pd.Timedelta(days=1, hours=9)).tz_localize("UTC").to_pydatetime()
        seen = fx_close.true_closes("EURTRY=X", raw.iloc[:size], now)["Close"].dropna()
        assert len(seen) >= size - 3
        pd.testing.assert_series_equal(seen, final[seen.index], check_freq=False)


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


def test_friday_is_final_only_when_the_next_session_opens():
    friday = pd.Timestamp("2016-06-24")
    assert market_close.close_time("EURUSD=X", friday) == datetime(2016, 6, 26, 22, 59, tzinfo=UTC)  # Londra yaz saati
    assert market_close.close_time("TRY=X", friday) == datetime(2016, 6, 26, 22, 59, tzinfo=UTC)  # katalogda olmayan kur
    assert not market_close.is_final("EURUSD=X", friday, datetime(2016, 6, 26, 12, tzinfo=UTC))
    assert market_close.is_final("EURUSD=X", friday, datetime(2016, 6, 27, 0, tzinfo=UTC))
    thursday = pd.Timestamp("2016-06-23")
    assert market_close.close_time("EURUSD=X", thursday) == datetime(2016, 6, 23, 22, 59, tzinfo=UTC)
    assert market_close.close_time("AAPL", friday) == datetime(2016, 6, 24, 20, tzinfo=UTC)


def test_over_the_weekend_friday_is_not_asked_again_and_old_history_stays(served, tmp_path, monkeypatch):
    served["table"] = yahoo().iloc[:5]
    served["table"].loc["2016-06-24", ["Close", "Adj Close"]] = 1.12  # cuma öğlen: canlı fiyat
    friday_noon, saturday = datetime(2016, 6, 24, 12, tzinfo=UTC), datetime(2016, 6, 25, 12, tzinfo=UTC)
    options = dict(source=real_fetch, cache_dir=tmp_path)
    monkeypatch.setattr(fx_close, "datetime", type("Saat", (), {"now": staticmethod(lambda zone: friday_noon)}))  # süren gün
    loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-25", now=friday_noon, **options)
    assert not loader.needs_final_close("EURUSD=X", saturday, str(tmp_path))
    served["table"] = yahoo()
    monday = datetime(2016, 6, 27, 9, tzinfo=UTC)
    assert loader.needs_final_close("EURUSD=X", monday, str(tmp_path))
    served["asked"].clear()
    table = loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-28", now=monday, **options)
    assert table.loc["2016-06-24", "close"] == 1.103  # pazartesinin açılışı
    assert len(served["asked"]) == 1  # cumanın değişmesi "geçmiş yeniden ölçeklendi" sayılmaz


def write_pack(folder, table, version):
    pack.write(folder, {"EURUSD=X": table}, table.index[-1], spliced={"EURUSD=X": version})


def test_a_new_correction_renews_the_cache_even_on_a_weekend(served, tmp_path, monkeypatch):
    monkeypatch.setattr(pack_sync, "default_dir", lambda: tmp_path / "paket")
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda *a, **k: None)
    monkeypatch.setattr(loader, "_fetch_yfinance", real_fetch)
    served["table"] = yahoo().iloc[:5]
    wrong = nightly._normalize(loader.from_yahoo(served["table"]))
    right = nightly._normalize(loader.from_yahoo(fx_close.true_closes("EURUSD=X", served["table"], LATER)))
    saturday, cache = datetime(2016, 6, 25, 12, tzinfo=UTC), tmp_path / "onbellek"
    write_pack(tmp_path / "paket", wrong, "eski")
    loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-26", cache_dir=cache, now=saturday)
    assert not loader.needs_final_close("EURUSD=X", saturday, str(cache))
    write_pack(tmp_path / "paket", right, "yeni")
    assert loader.needs_final_close("EURUSD=X", saturday, str(cache))
    table = loader.load_prices("EURUSD=X", "2016-06-20", "2016-06-26", cache_dir=cache, now=saturday)
    assert table["close"].tolist()[:3] == pytest.approx(OPENS[1:4])  # paket float32 saklar
    assert not loader.needs_final_close("EURUSD=X", saturday, str(cache))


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


def test_the_nightly_file_written_with_clipped_fridays_is_downloaded_again(served):
    """G-1750: son 10 günde uçtan taşan cuma olmasa da eski düzeltmeyle yazılmış geçmiş baştan iner; yenisi bir daha inmez."""
    days = pd.bdate_range("2016-01-04", periods=90)
    fridays = np.flatnonzero(days.dayofweek == 4)[:12]
    opens = np.full(90, 1.1)
    opens[fridays + 1] = 1.105
    raw = yahoo(opens, days, spread=0.0005)
    for i in fridays:  # pazartesi aralığın üstünde açılır
        raw.iloc[i, raw.columns.get_loc("High")] = 1.102
    served["table"] = raw
    new = nightly._normalize(loader.from_yahoo(fx_close.true_closes("EURUSD=X", raw, LATER))).iloc[:-2]
    clipped = new.copy()
    for i in fridays:
        clipped.iloc[i, clipped.columns.get_loc("high")] = raw.iloc[i]["High"]
        for column in ("close", "raw_close"):
            clipped.iloc[i, clipped.columns.get_loc(column)] = min(new.iloc[i]["close"], raw.iloc[i]["High"])
    today = days[-1]
    assert nightly.update_symbol("EURUSD=X", clipped, real_fetch, today)[1] == "yeniden"
    assert nightly.update_symbol("EURUSD=X", new, real_fetch, today)[1] == "guncel"
    assert nightly.update_symbol("AAPL", clipped, real_fetch, today)[1] == "guncel"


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


def test_a_rate_without_an_ecb_series_also_carries_a_version(monkeypatch):
    """TWD: kapanış kuralı değişince sürüm de değişir, yeni günler gelince değişmez."""
    days = pd.bdate_range("2012-01-02", periods=60)
    df = pd.DataFrame({c: 30.0 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    first = old_prices.apply({"TWD=X": df.iloc[:-5], "AAPL": df}, {})[1]
    assert set(first) == {"TWD=X"} and old_prices.apply({"TWD=X": df}, {})[1] == first
    monkeypatch.setattr(old_prices, "RULE", "sonraki")
    assert old_prices.apply({"TWD=X": df}, {})[1] != first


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


# --- Açılışta işlem yapan stratejiler: kurda açılış dünkü kapanıştır, kopya değildir ---

INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
ALWAYS = '@strateji(ad="Hep", zaman="gun_ici")\ndef h(f, g, p):\n    return f.open > 0\n'


def continuous(ticker, start=None, end=None):
    close = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.005, len(INDEX))))
    opens = np.concatenate([[100.0], close[:-1]])
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.004,
                         "low": np.minimum(opens, close) * 0.996, "close": close, "volume": 0.0}, index=INDEX)


@pytest.mark.parametrize("code", [ALWAYS, ALWAYS.replace("f.open > 0", 'g.dun.goreli_guc(0, 20) > -1e9')])
def test_open_strategies_trade_on_currencies(tmp_path, monkeypatch, code):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    client = TestClient(create_app(source=continuous, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite"),
                        base_url="http://127.0.0.1:8000")
    trades = {}
    for symbol in ("EURUSD=X", "^FTSE"):
        answer = client.post("/api/strategy/test", headers={"Origin": "http://127.0.0.1:8000"},
                             json={"symbol": symbol, "code": code, "cost_bps": 0})
        trades[symbol] = answer.json()["metrics"]["trades"] if answer.status_code == 200 else answer.text
    assert trades["EURUSD=X"] > 1000, trades
    assert not isinstance(trades["^FTSE"], int) or trades["^FTSE"] == 0  # endekste aynı desen kopyadır


def test_a_london_stock_does_not_see_the_same_days_midnight_rate():
    assert not relative.same_zone("VOD.L", "EURUSD=X") and not relative.same_zone("EURUSD=X", "^FTSE")
    assert relative.same_zone("EURUSD=X", "GBPUSD=X") and relative.same_zone("VOD.L", "^FTSE")
