"""BIST hisselerinin eski fiyatları İş Yatırım'dan (G-990); ağ yok, sahte kaynak."""

import json

import numpy as np
import pandas as pd
import pytest

from vela.data import old_prices, loader, nightly, pack, pack_sync

CUTOVER = old_prices.CUTOVER
TODAY = pd.Timestamp("2026-12-08")


def payload(start="2009-01-01", end="2012-12-31", price=10.0):
    """İş Yatırım'ın cevabı: her gün %0,1 artan düzeltilmiş kapanış, ham kapanış iki katı."""
    rows = []
    for i, day in enumerate(pd.bdate_range(start, end)):
        close = price * 1.001 ** i
        rows.append({"HGDG_TARIH": day.strftime("%d-%m-%Y"), "HGDG_KAPANIS": close, "HGDG_MIN": close * 0.99,
                     "HGDG_MAX": close * 1.01, "HGDG_AOF": close, "HGDG_HACIM": close * 500, "HG_KAPANIS": close * 2})
    return {"value": rows}


def yahoo(scale=3.0, start="2009-01-01", end="2013-06-28"):
    """Yahoo tablosu: 2012'den sonra İş Yatırım'ın `scale` katı, öncesi bozuk (eksi kapanış)."""
    good = old_prices.parse(payload(start, end))
    df = good.copy()
    df[["low", "high", "close"]] *= scale
    df["open"] = df["close"]
    df["volume"] = 1500.0  # Yahoo'nun hacmi İş Yatırım'ınkinin üç katı
    df.loc[df.index < CUTOVER, "close"] = -1.0
    return df


def test_parse_reads_adjusted_and_raw_prices_and_turns_turnover_into_shares():
    data = payload("2012-01-02", "2012-01-04")
    data["value"].append({**data["value"][0], "HGDG_TARIH": "05-01-2012", "HGDG_KAPANIS": None})
    df = old_prices.parse(data)
    assert list(df.index) == list(pd.to_datetime(["2012-01-02", "2012-01-03", "2012-01-04"]))
    assert df["close"].iloc[0] == 10.0 and df["raw_close"].iloc[0] == 20.0
    assert df["volume"].iloc[0] == pytest.approx(500) and df["open"].isna().all()
    assert old_prices.parse({"value": []}).empty


def test_rounded_adjusted_close_is_rebuilt_from_the_raw_price():
    days = pd.bdate_range("2003-01-01", periods=300)
    raw = pd.Series(5 + np.sin(np.arange(300) / 7), index=days).round(2)
    factor = pd.Series(np.where(np.arange(300) < 150, 0.0005, 0.001), index=days)  # 150. günde bedelsiz
    exact = raw * factor
    rebuilt = old_prices.precise_close(exact.round(4), raw)
    assert (exact.round(4) / exact - 1).abs().max() > 0.01  # yuvarlama hatası
    assert (rebuilt / exact - 1).abs().max() < 0.005
    np.testing.assert_allclose(rebuilt.pct_change().iloc[1:149], raw.pct_change().iloc[1:149], atol=1e-9)


def test_splice_replaces_the_old_days_in_the_yahoo_scale_without_a_jump():
    df, old = yahoo(), old_prices.parse(payload())
    joined = old_prices.splice(df, old)
    assert (joined["close"] > 0).all() and joined.index.is_monotonic_increasing and joined.index.is_unique
    np.testing.assert_allclose(joined["close"].pct_change().dropna(), 0.001, rtol=1e-6)  # birleşme günü dahil
    pd.testing.assert_frame_equal(joined[joined.index >= CUTOVER], df[df.index >= CUTOVER])
    assert joined["raw_close"].iloc[0] == 20.0  # ham fiyat ölçeklenmez
    np.testing.assert_allclose(joined["volume"], 1500.0)  # hacim de birleşme gününde sıçramaz
    pd.testing.assert_frame_equal(old_prices.splice(joined, old), joined)  # ikinci kez uygulamak değiştirmez


def test_splice_leaves_the_table_alone_when_the_sources_cannot_be_matched():
    df = yahoo()
    assert old_prices.splice(df, None) is df
    assert old_prices.splice(df, old_prices.parse(payload(end="2012-02-01"))) is df  # ortak gün az
    noisy = old_prices.parse(payload())
    noisy.loc[noisy.index >= CUTOVER, "close"] *= np.where(np.arange((noisy.index >= CUTOVER).sum()) % 2, 1.0, 1.5)
    assert old_prices.splice(df, noisy) is df  # oran sabit değil


def raw_pair(levels):
    """(Yahoo tablosu, İş Yatırım tablosu): Yahoo'nun ham kapanışı `levels` parçalarında o katsayıyla yanlış."""
    bist = old_prices.parse(payload("2012-01-02", "2013-12-31"))
    factor = np.repeat(levels, int(np.ceil(len(bist) / len(levels))))[:len(bist)]
    noise = 1 + 0.004 * np.sin(np.arange(len(bist)))  # yuvarlama farkı
    return bist.assign(raw_close=bist["raw_close"] * factor * noise), bist


def test_wrong_raw_close_is_corrected_piece_by_piece():
    df, old = raw_pair([0.06, 0.4, 1.0])
    fixed = old_prices.fix_raw(df, old)
    assert (fixed["raw_close"] / old["raw_close"] - 1).abs().max() < 0.01
    last = df.index[-100:]
    pd.testing.assert_series_equal(fixed.loc[last, "raw_close"], df.loc[last, "raw_close"])  # doğru parça aynı kalır
    pd.testing.assert_series_equal(fixed["close"], df["close"])


def test_small_daily_differences_do_not_change_the_raw_close():
    df, old = raw_pair([1.0])
    assert old_prices.fix_raw(df, old) is df


def test_days_after_the_second_source_ends_keep_the_yahoo_raw_close():
    df, old = raw_pair([11.0])
    fixed = old_prices.fix_raw(df, old[old.index < "2013-07-01"])
    assert fixed.loc["2013-06-28", "raw_close"] == pytest.approx(old.loc["2013-06-28", "raw_close"], rel=0.01)
    assert fixed.loc["2013-07-01", "raw_close"] == df.loc["2013-07-01", "raw_close"]


def no_rates(url):
    raise OSError("bu testte kur yok")


def test_update_downloads_only_missing_stocks_and_keeps_what_it_got(tmp_path):
    urls = []

    def get(url):
        urls.append(url)
        if "hisse=BBB" in url:
            raise OSError("zaman aşımı")
        return payload()

    today = pd.Timestamp("2013-01-15")
    result = old_prices.update(tmp_path, ["AAA.IS", "BBB.IS"], today, get, pause=0, get_text=no_rates)
    assert result["added"] == ["AAA.IS"] and "zaman aşımı" in result["failed"]["BBB.IS"]
    assert "enddate=15-01-2013" in urls[0]
    urls.clear()
    assert old_prices.update(tmp_path, ["AAA.IS", "BBB.IS"], today, get, pause=0, get_text=no_rates)["stored"] == 1
    assert urls and all("hisse=BBB" in url for url in urls)
    assert list(old_prices.read(tmp_path / old_prices.HISTORY_FILE)) == ["AAA.IS"]


def test_update_refreshes_a_few_of_the_oldest_records(tmp_path):
    names = [f"S{i}.IS" for i in range(8)]
    old_prices.write(tmp_path / old_prices.HISTORY_FILE, {n: old_prices.parse(payload()) for n in names},
                     {n: pd.Timestamp("2013-01-01") for n in names})
    asked = []

    def get(url):
        asked.append(url)
        return payload(end="2013-06-28")

    result = old_prices.update(tmp_path, names, pd.Timestamp("2013-06-28"), get, pause=0, get_text=no_rates)
    assert len(asked) == old_prices.REFRESH_LIMIT and result["stored"] == 8


def test_update_stops_asking_when_the_time_budget_is_spent(tmp_path):
    ticks = iter([0.0] + [10_000.0] * 10)
    result = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=no_rates, clock=lambda: next(ticks))
    assert result["failed"]["AAA.IS"] == "süre doldu"


def nightly_folder(tmp_path):
    old_prices.write(tmp_path / old_prices.HISTORY_FILE, {"AAA.IS": old_prices.parse(payload())}, {"AAA.IS": TODAY})
    df = yahoo()

    def fetch(symbol, start, end):
        return df[(df.index >= start) & (df.index < end)]

    return df, nightly.prepare(tmp_path, ["AAA.IS"], fetch=fetch, today=TODAY)


def test_nightly_stores_yahoo_as_is_but_pack_and_panel_get_the_spliced_prices(tmp_path):
    df, summary = nightly_folder(tmp_path)
    stored = nightly.read_prices(tmp_path / nightly.PRICES_FILE)["AAA.IS"]
    assert (stored.loc[stored.index < CUTOVER, "close"] == -1.0).all()  # karşılaştırma kaynağı bozulmaz
    packed = pack.read_symbol(tmp_path / pack.PACK_DIR, "AAA.IS")
    assert (packed["close"] > 0).all()
    table = pd.read_parquet(tmp_path / "hizali.parquet")
    column = next(c for c in table.columns if "AAA.IS" in c)
    assert (table[column].dropna() > 0).all()
    assert summary["eski_fiyat"] == {"symbols": ["AAA.IS"], "error": ""} and "Eski fiyat" in nightly.report(summary)
    manifest = json.loads((tmp_path / pack.PACK_DIR / pack.MANIFEST).read_text(encoding="utf-8"))
    assert list(manifest["spliced"]) == ["AAA.IS"]


def test_new_dividend_after_the_pack_does_not_bring_the_broken_history_back(tmp_path):
    df, _ = nightly_folder(tmp_path)
    fresh = pd.concat([df, df.iloc[[-1]].set_axis(pd.to_datetime(["2013-07-01"]))])
    fresh[["open", "high", "low", "close"]] *= 0.9  # paketten sonra temettü: Yahoo geçmişi yeniden ölçekledi

    def fetch(symbol, start, end):
        return fresh[(fresh.index >= start) & (fresh.index < end)]

    out = pack_sync.pack_first(fetch, tmp_path / pack.PACK_DIR)("AAA.IS", "2009-01-01", "2013-07-02")
    assert (out["close"] > 0).all() and out.index[-1] == pd.Timestamp("2013-07-01")
    assert out["close"].pct_change().abs().max() < 0.002
    assert out["close"].iloc[-2] == pytest.approx(df["close"].iloc[-1] * 0.9)
    late = pack_sync.pack_first(fetch, tmp_path / pack.PACK_DIR)("AAA.IS", "2013-01-01", "2013-07-02")
    assert late.index[0] == pd.Timestamp("2013-01-01")


def test_local_cache_from_before_the_fix_is_refreshed_once(tmp_path, monkeypatch):
    df = yahoo()
    calls = []

    def fetch(symbol, start, end):
        calls.append((start, end))
        return df[(df.index >= start) & (df.index < end)]

    monkeypatch.setattr("vela.data.loader._fetch_yfinance", fetch)
    cache = str(tmp_path / "onbellek")
    old = loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache)
    assert (old["close"] == -1.0).any()  # paket yokken eski davranış
    spliced = old_prices.splice(df, old_prices.parse(payload()))
    pack.write(pack_sync.default_dir(), {"AAA.IS": spliced}, TODAY, spliced={"AAA.IS": "v1"})
    calls.clear()
    new = loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache)
    assert (new["close"] > 0).all() and calls == []
    monkeypatch.setattr(pack_sync, "stored", lambda *args: pytest.fail("ikinci kez yenilenmemeli"))
    loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache)


# --- G-991: 2005 öncesi kurlar ECB'den ---

ECB = {"TRY": 1.8, "USD": 1.2, "GBP": 0.6, "JPY": 132.0, "CHF": 1.56, "AUD": 1.6, "CAD": 1.68, "CNY": 9.0}  # 1 euro karşılığı


def ecb(url, last=TODAY, drop=()):
    days = pd.bdate_range("1999-01-04", last)
    return "KEY,CURRENCY,TIME_PERIOD,OBS_VALUE\n" + "".join(
        f"x,{code},{day:%Y-%m-%d},{value}\n" for code, value in ECB.items() if code not in drop for day in days
    ) + "x,TRY,2000-05-01,\n"


def test_old_rates_are_crossed_from_the_euro_reference_rates():
    rates = old_prices.download_rates(TODAY, ecb)
    last = {symbol: table["close"].iloc[-1] for symbol, table in rates.items()}
    assert last == pytest.approx({"EURTRY=X": 1.8, "USDTRY=X": 1.5, "GBPTRY=X": 3.0, "EURUSD=X": 1.2, "GBPUSD=X": 2.0,
                                  "JPY=X": 110.0, "USDCHF=X": 1.3, "AUDUSD=X": 0.75, "USDCAD=X": 1.4, "USDCNY=X": 7.5,
                                  "EURJPY=X": 132.0, "EURGBP=X": 0.6, "EURCHF=X": 1.56, "GBPJPY=X": 220.0, "AUDJPY=X": 82.5})  # G-1571
    assert rates["USDTRY=X"].index[0] == pd.Timestamp("2000-01-03")


def test_old_rates_fill_the_days_before_yahoo_and_replace_old_lira(tmp_path):
    days = pd.DatetimeIndex(["2002-01-02", *pd.bdate_range("2005-01-03", "2005-12-30")])
    close = [2_000_000.0] + [3.01] * (len(days) - 1)  # 2005 öncesi eski lira
    yahoo_rate = pd.DataFrame({c: close for c in ["open", "high", "low", "close", "raw_close"]} | {"volume": 0.0},
                              index=days)
    history = old_prices.download_rates(TODAY, ecb)
    result, changed = old_prices.apply({"GBPTRY=X": yahoo_rate}, history)
    joined = result["GBPTRY=X"]
    assert list(changed) == ["GBPTRY=X"]
    assert joined.loc["2002-01-02", "close"] == pytest.approx(3.0) and joined["close"].max() < 3.02
    assert joined.loc["2004-12-31", "close"] == pytest.approx(3.0)  # kur ölçeklenmez: başka kaynağın gerçek değeri
    assert (joined["raw_close"] == joined["close"]).all()
    pd.testing.assert_frame_equal(joined[joined.index >= "2005-01-03"], yahoo_rate.iloc[1:])


def test_rates_that_disagree_with_yahoo_are_not_used():
    days = pd.bdate_range("2005-01-03", "2005-12-30")
    df = pd.DataFrame({c: 2.0 for c in old_prices.COLUMNS}, index=days)
    assert old_prices.apply({"GBPTRY=X": df}, old_prices.download_rates(TODAY, ecb))[1] == {}


def test_rates_are_downloaded_once_and_their_error_does_not_stop_the_stocks(tmp_path):
    def broken(url):
        raise OSError("ECB kapalı")

    result = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=broken)
    assert result["added"] == ["AAA.IS"] and "ECB kapalı" in result["failed"]["kurlar"]
    result = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=ecb)
    assert "USDTRY=X" in result["added"] and result["stored"] == 1 + sum(
        not old_prices.OPTIONAL_CODES & set(rate[:2]) for rate in old_prices.RATES.values())  # sahte ECB'de ek kurlar yok
    again = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=broken)
    assert "kurlar" not in again["failed"]  # aynı hafta yeniden sorulmaz


# --- G-993: Yahoo'nun hatalı kur günleri ---

def rate(values, symbol="EURUSD=X", start="2008-12-01", level=1.2):
    """Düz kur (`level`) + verilen günlerin satırları; ECB'nin aynı kuru `level`."""
    days = pd.bdate_range(start, periods=30)
    df = pd.DataFrame({c: level for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    for day, row in values.items():
        for column, value in row.items():
            df.loc[day, column] = value
    old = pd.DataFrame({c: level for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    return df, old


def test_a_rate_day_far_from_the_ecb_is_replaced_and_the_rest_is_untouched():
    df, old = rate({"2008-12-08": {"open": 1.49, "high": 1.4964, "low": 1.27, "close": 1.4918, "raw_close": 1.4918}})
    fixed = old_prices.fix_rate(df, old)
    assert fixed.loc["2008-12-08", ["high", "low", "close", "raw_close"]].tolist() == [1.2] * 4
    assert pd.isna(fixed.loc["2008-12-08", "open"])  # ECB açılış vermez
    pd.testing.assert_frame_equal(fixed.drop(pd.Timestamp("2008-12-08")), df.drop(pd.Timestamp("2008-12-08")))
    assert df.loc["2008-12-08", "close"] == 1.4918  # verilen tablo değişmez


def test_real_moves_are_kept():
    df, old = rate({"2008-12-08": {"close": 1.25, "high": 1.25}})  # %4: kriz günlerinde gerçek fark bu kadar olabilir
    assert old_prices.fix_rate(df, old) is df
    # Gün içinde ya da ECB'nin 14:15'inden sonra olan büyük hareket ertesi günün ECB kurunda görünür.
    df, old = rate({day: {c: 1.6 for c in ("open", "high", "low", "close", "raw_close")}
                    for day in pd.bdate_range("2008-12-08", "2009-01-09")})
    old.loc[old.index > "2008-12-08", ["open", "high", "low", "close", "raw_close"]] = 1.6
    assert old_prices.fix_rate(df, old) is df


def test_the_day_without_a_later_ecb_rate_is_not_judged():
    df, old = rate({})
    df.iloc[-1, df.columns.get_loc("close")] = 1.5
    assert old_prices.fix_rate(df, old) is df
    assert old_prices.fix_rate(df, old.iloc[:0]) is df


def test_impossible_highs_and_lows_are_clipped_to_the_candle():
    df, old = rate({"2008-12-08": {"high": 280.0, "open": 1.21}, "2008-12-10": {"low": 0.7},
                    "2008-12-12": {"low": 1.05}})  # son satır: 2015 frankı gibi gerçek gün içi hareket
    fixed = old_prices.fix_rate(df, old)
    assert fixed.loc["2008-12-08", "high"] == 1.21 and fixed.loc["2008-12-10", "low"] == 1.2
    assert fixed.loc["2008-12-12", "low"] == 1.05 and (fixed["close"] == 1.2).all()


def test_wrong_rate_days_are_corrected_in_the_pack_prices():
    days = pd.bdate_range("2008-01-01", "2008-12-31")
    df = pd.DataFrame({c: 1.2 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    history = old_prices.download_rates(TODAY, ecb)
    first = old_prices.apply({"EURUSD=X": df}, history)[1]
    df.loc["2008-12-08", ["high", "close", "raw_close"]] = 1.4918
    result, changed = old_prices.apply({"EURUSD=X": df}, history)
    assert result["EURUSD=X"]["close"].max() == pytest.approx(1.2)
    assert changed.keys() == first.keys() == {"EURUSD=X"}


def rate_table(end="2012-12-31"):
    days = pd.bdate_range("2003-12-01", end)
    return pd.DataFrame({c: 1.2 for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)


def test_correcting_only_a_high_changes_the_version():
    history = old_prices.download_rates(TODAY, ecb)
    clean = rate_table()
    wrong = clean.copy()
    wrong.loc["2012-06-01", "high"] = 280.54
    versions = [old_prices.apply({"EURUSD=X": df}, history)[1]["EURUSD=X"] for df in (clean, wrong, wrong)]
    assert versions[0] != versions[1] == versions[2]


def test_corrected_rate_days_survive_when_the_last_close_differs(tmp_path):
    wrong = rate_table()
    wrong.loc["2012-06-01", ["high", "close", "raw_close"]] = 1.5
    fixed, versions = old_prices.apply({"EURUSD=X": wrong}, old_prices.download_rates(TODAY, ecb))
    pack.write(tmp_path, fixed, pd.Timestamp("2012-12-31"), spliced=versions)
    fresh = pd.concat([wrong, rate_table("2013-01-03").loc["2013-01-01":]])
    fresh.loc["2012-12-31", ["high", "close", "raw_close"]] = 1.21  # paket gün bitmeden yazılmış
    fetch = pack_sync.pack_first(lambda s, a, b: fresh[(fresh.index >= a) & (fresh.index < b)], tmp_path)
    out = fetch("EURUSD=X", "2003-01-01", "2013-01-04")
    assert out.loc["2012-06-01", "close"] == pytest.approx(1.2)
    assert out.loc["2012-12-31", "close"] == 1.21 and str(out.index[-1].date()) == "2013-01-03"
    assert out.index.is_unique and out.index[0] == pd.Timestamp("2003-01-01")


def test_rates_are_refreshed_weekly_and_a_short_answer_is_refused(tmp_path):
    asked = []

    def get_text(url, **kwargs):
        asked.append(url)
        return ecb(url, **kwargs)

    def run(day, text=get_text):
        return old_prices.update(tmp_path, [], pd.Timestamp(day), lambda url: payload(), pause=0, get_text=text)

    run(TODAY)
    run(TODAY + pd.Timedelta(days=5))
    assert len(asked) == 1  # bütün kurlar tek istekte
    later = TODAY + pd.Timedelta(days=8)
    for wrong in ({"last": TODAY - pd.Timedelta(days=60)}, {"last": later, "drop": ("CHF",)}):
        assert "ECB" in run(later, lambda url: ecb(url, **wrong))["failed"]["kurlar"]
    assert old_prices.read(tmp_path / old_prices.HISTORY_FILE)["USDCHF=X"].index[-1] == TODAY  # saklanan durur
    assert "USDCHF=X" in run(later, lambda url: ecb(url, last=later))["added"]


# --- inceleme bulguları (22.12) ---

def test_parse_refuses_unexpected_answers_and_drops_zero_raw_prices():
    for answer in (None, [], {"value": "bakım"}):
        with pytest.raises(ValueError):
            old_prices.parse(answer)
    data = payload("2012-01-02", "2012-01-04")
    data["value"][1]["HG_KAPANIS"] = 0
    assert old_prices.parse(data)["raw_close"].isna().tolist() == [False, True, False]


def test_one_invalid_close_does_not_prevent_the_splice():
    df = yahoo()
    df.loc[df.index[df.index >= CUTOVER][5], "close"] = 0.0
    assert old_prices.splice(df, old_prices.parse(payload())) is not df


def test_event_just_before_the_second_source_ends_does_not_spoil_the_last_days():
    df, old = raw_pair([1.0])
    wrong = df["raw_close"].where(df.index >= df.index[-4], df["raw_close"] * 11)
    fixed = old_prices.fix_raw(df.assign(raw_close=wrong), old)
    assert (fixed["raw_close"] / old["raw_close"] - 1).abs().max() < 0.01


def test_halted_or_failing_stocks_do_not_block_the_refresh_queue(tmp_path):
    names = [f"S{i}.IS" for i in range(8)]
    path = tmp_path / old_prices.HISTORY_FILE
    old_prices.write(path, {n: old_prices.parse(payload()) for n in names}, {n: pd.Timestamp("2013-01-01") for n in names})
    asked = []

    def get(url):
        asked.append(url.split("hisse=")[1].split("&")[0])
        if "S0" in url:
            raise OSError("kapalı")
        return payload()  # yeni gün yok: işlem durmuş

    for _ in range(2):
        old_prices.update(tmp_path, names, pd.Timestamp("2013-06-28"), get, pause=0, get_text=no_rates)
    assert set(asked) == {n[:-3] for n in names}


def test_short_answer_does_not_replace_the_stored_history(tmp_path):
    path = tmp_path / old_prices.HISTORY_FILE
    old_prices.write(path, {"AAA.IS": old_prices.parse(payload())}, {"AAA.IS": pd.Timestamp("2012-12-31")})
    result = old_prices.update(tmp_path, ["AAA.IS"], pd.Timestamp("2013-06-28"),
                               lambda url: payload("2011-06-01", "2013-06-28"), pause=0, get_text=no_rates)
    assert "eksik" in result["failed"]["AAA.IS"]
    assert old_prices.read(path)["AAA.IS"].index[0] == pd.Timestamp("2009-01-01")


def test_stock_whose_recent_raw_close_is_wrong_is_refreshed_first():
    df, old = raw_pair([1.0])
    history = {"AAA.IS": old, "BBB.IS": old}
    checked = {"AAA.IS": pd.Timestamp("2013-01-01"), "BBB.IS": pd.Timestamp("2013-12-20")}
    prices = {"AAA.IS": df, "BBB.IS": df.assign(raw_close=df["raw_close"] * 5)}
    assert old_prices._due(history, checked, prices, pd.Timestamp("2013-12-31")) == ["BBB.IS", "AAA.IS"]
    assert old_prices._due(history, checked, prices, pd.Timestamp("2013-12-23")) == ["AAA.IS"]


def test_correction_version_changes_with_the_correction_but_not_with_a_dividend():
    df, old = yahoo(), old_prices.parse(payload())
    prices = ["open", "high", "low", "close"]
    version = old_prices.apply({"A": df}, {"A": old})[1]["A"]
    dividend = df.assign(**{c: df[c] * 0.95 for c in prices})
    assert old_prices.apply({"A": dividend}, {"A": old})[1]["A"] == version
    wrong = df.assign(raw_close=df["raw_close"].where(df.index >= "2012-08-01", df["raw_close"] * 4))
    assert old_prices.apply({"A": wrong}, {"A": old})[1]["A"] != version


def test_broken_old_price_file_keeps_the_night_running_but_red(tmp_path):
    (tmp_path / old_prices.HISTORY_FILE).write_bytes(b"yarim")
    df = yahoo()
    summary = nightly.prepare(tmp_path, ["AAA.IS"], fetch=lambda s, a, b: df[(df.index >= a) & (df.index < b)], today=TODAY)
    assert summary["eski_fiyat"]["error"] and summary["paket"]["files"] and not summary["panel"]["error"]
    assert nightly.exit_code(summary) == 1 and "HATA" in nightly.report(summary)


def test_new_dividend_keeps_the_corrected_raw_close(tmp_path):
    df = yahoo()
    df["raw_close"] = df["raw_close"].where(df.index >= "2012-10-01", df["raw_close"] * 11)
    used, versions = old_prices.apply({"AAA.IS": df}, {"AAA.IS": old_prices.parse(payload())})
    pack.write(tmp_path, used, TODAY, versions)
    fresh = df.assign(close=df["close"] * 0.9)
    fetch = pack_sync.pack_first(lambda s, a, b: fresh[(fresh.index >= a) & (fresh.index < b)], tmp_path)
    fresh.loc[pd.Timestamp("2013-07-01")] = fresh.iloc[-1]
    out = fetch("AAA.IS", "2009-01-01", "2013-07-02")
    assert out.loc["2012-03-01", "raw_close"] == pytest.approx(used["AAA.IS"].loc["2012-03-01", "raw_close"], rel=1e-4)


def test_empty_answer_after_a_new_dividend_is_passed_on(tmp_path):
    _, _ = nightly_folder(tmp_path)
    tail = yahoo().iloc[[-1]].assign(close=1.0)
    tail = pd.concat([tail, tail.set_axis(pd.to_datetime(["2013-07-01"]))])
    fetch = pack_sync.pack_first(lambda s, a, b: tail if a > "2013" else pd.DataFrame(), tmp_path / pack.PACK_DIR)
    assert fetch("AAA.IS", "2009-01-01", "2013-07-02").empty


def test_partly_failed_sync_keeps_the_old_correction_list(tmp_path):
    table = old_prices.parse(payload("2012-01-02", "2012-03-30"))
    remote_dir, local = tmp_path / "uzak", tmp_path / "yerel"
    remote, _ = pack.write(remote_dir, {"AAA.IS": table}, TODAY, {"AAA.IS": "v2"})
    failed = []

    def get(name, secret, accept):
        if name.startswith("fiyat"):
            raise OSError("zaman aşımı")
        return (remote_dir / name).read_bytes()

    local.mkdir()
    pack_sync._sync_manifest(local, pack.MANIFEST, remote, {n: n for n in remote["files"]}, get, "", failed)
    assert failed and pack_sync.spliced_version("AAA.IS", local) is None


def test_refresh_does_not_drop_newer_cached_days_when_yahoo_is_down(tmp_path, monkeypatch):
    df = yahoo()
    monkeypatch.setattr("vela.data.loader._fetch_yfinance", lambda s, a, b: df[(df.index >= a) & (df.index < b)])
    cache = str(tmp_path / "onbellek")
    loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache)
    behind = old_prices.splice(df, old_prices.parse(payload())).iloc[:-3]
    pack.write(pack_sync.default_dir(), {"AAA.IS": behind}, TODAY, {"AAA.IS": "v1"})

    def down(*args):
        raise OSError("Yahoo kapalı")

    monkeypatch.setattr("vela.data.loader._fetch_yfinance", down)
    assert loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache).index[-1] == df.index[-1]
    monkeypatch.setattr("vela.data.loader._fetch_yfinance", lambda s, a, b: df[(df.index >= a) & (df.index < b)])
    healed = loader.load_prices("AAA.IS", "2009-01-01", "2013-06-29", cache_dir=cache)
    assert (healed["close"] > 0).all() and healed.index[-1] == df.index[-1]


def test_truncated_rate_series_is_refused_and_asked_again(tmp_path):
    def short(url):
        return "\n".join(line for line in ecb(url).splitlines() if ",2005-" not in line and ",2006-" not in line)

    result = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=short)
    assert "eksik" in result["failed"]["kurlar"] and result["added"] == ["AAA.IS"]
    result = old_prices.update(tmp_path, ["AAA.IS"], TODAY, lambda url: payload(), pause=0, get_text=ecb)
    assert "USDTRY=X" in result["added"]


# --- G-995: borsadan çıkmış hisseler -----------------------------------------------------------------------------

def delisted_folder(tmp_path, monkeypatch, fetch):
    from vela.data import symbols

    monkeypatch.setattr(symbols, "DELISTED_BIST", frozenset({"ESKI.IS"}))
    old_prices.write(tmp_path / old_prices.HISTORY_FILE, {"ESKI.IS": old_prices.parse(payload())}, {"ESKI.IS": TODAY})
    return nightly.prepare(tmp_path, ["AAA.IS", "ESKI.IS"], fetch=fetch, today=TODAY, panel_skip={"ESKI.IS"})


def test_delisted_stock_comes_only_from_the_second_source(tmp_path, monkeypatch):
    df, asked = yahoo(), []

    def fetch(symbol, start, end):
        asked.append(symbol)
        return df[(df.index >= start) & (df.index < end)]

    summary = delisted_folder(tmp_path, monkeypatch, fetch)
    assert set(asked) == {"AAA.IS"}  # Yahoo'da yok: sorulmaz, hata sayılmaz
    assert summary["failed"] == [] and "ESKI.IS" not in summary["stale"]
    assert summary["symbols"]["ESKI.IS"]["status"] == "kapandi"
    packed = pack.read_symbol(tmp_path / pack.PACK_DIR, "ESKI.IS")
    source = old_prices.parse(payload())
    assert packed["close"].to_numpy() == pytest.approx(source["close"].to_numpy(), rel=1e-6)
    assert packed.index[-1] == source.index[-1]
    assert "ESKI.IS" in pack.read_manifest(tmp_path / pack.PACK_DIR)["spliced"]
    assert "ESKI.IS" not in nightly.read_prices(tmp_path / nightly.PRICES_FILE)
    assert not any("ESKI.IS" in c for c in pd.read_parquet(tmp_path / "hizali.parquet").columns)


def test_app_does_not_ask_yahoo_for_a_delisted_stock(tmp_path, monkeypatch):
    df = yahoo()
    delisted_folder(tmp_path, monkeypatch, lambda symbol, start, end: df[(df.index >= start) & (df.index < end)])
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda pack_dir: None)

    def fetch(ticker, start, end):
        raise AssertionError("Yahoo'ya soruldu")

    read = pack_sync.pack_first(fetch, tmp_path / pack.PACK_DIR)
    assert len(read("ESKI.IS", "2000-01-01", "2026-12-23")) == len(old_prices.parse(payload()))


def test_delisted_stock_is_not_refreshed_from_the_second_source(tmp_path, monkeypatch):
    from vela.data import symbols

    monkeypatch.setattr(symbols, "DELISTED_BIST", frozenset({"ESKI.IS"}))
    old_prices.write(tmp_path / old_prices.HISTORY_FILE, {"ESKI.IS": old_prices.parse(payload())},
                     {"ESKI.IS": pd.Timestamp("2013-01-01")})
    asked = []
    old_prices.update(tmp_path, ["ESKI.IS"], pd.Timestamp("2014-06-28"), lambda url: asked.append(url) or payload(),
                      pause=0, get_text=no_rates)
    assert asked == []  # geçmişi değişmez
