"""Fiyat geçmişindeki yanlış basamaklar ve başıboş kapanışlar (G-1067)."""

import numpy as np
import pandas as pd
import pytest

from vela.data import breadth, loader, nightly, old_prices, pack, pack_sync, store
from vela.data import symbols as catalog
from vela.data.closed_days import CLOSED_DAYS
from vela.data.loader import FIRST_DAY, STEP_RETURNS, own_days
from vela.data.quality import clean_prices, fix_stray_close

DAYS = pd.bdate_range("2012-01-02", periods=400)


def table(close, days=DAYS, volume=1000.0):
    close = pd.Series(np.asarray(close, dtype=float), index=days)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": volume,
                         "raw_close": close})


@pytest.fixture
def true_close():
    return 50 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.015, 400)))


def broken(close, at, factor):
    """Yahoo tablosu: `at`. günden önceki fiyatlar `factor` kat (işlenmemiş bölünme), hacim ham. Küçük kat işlenmemiş
    temettüdür: hacim zaten doğrudur."""
    scale = np.where(np.arange(400) < at, factor, 1.0)
    return table(close * scale, volume=1000.0 / (scale if max(factor, 1 / factor) > 1.15 else 1.0))


@pytest.mark.parametrize("factor", [4.7, 1 / 1.8, 1.06])
def test_missing_or_double_adjustment_is_removed(true_close, factor):
    fixed = old_prices.fix_close(broken(true_close, 200, factor), table(true_close))
    np.testing.assert_allclose(fixed["close"], true_close, rtol=2e-6)  # katsayı altı basamağa yuvarlı
    np.testing.assert_allclose(fixed["high"], true_close * 1.01, rtol=2e-6)
    np.testing.assert_allclose(fixed["volume"], 1000.0, rtol=2e-6)  # bölünmede fiyat × hacim korunur, temettüde hacim


def test_events_close_to_each_other_are_corrected_on_their_own_days(true_close):
    df = broken(true_close, 200, 2.5)
    df.loc[df.index[200:206], ["open", "high", "low", "close"]] *= 1.07  # birkaç gün sonra küçük bir ikinci basamak
    fixed = old_prices.fix_close(df, table(true_close))
    assert fixed["close"].pct_change().abs().max() < 0.13


def test_second_source_does_not_win_when_its_own_move_is_the_larger(true_close):
    other = table(true_close * np.where(np.arange(400) < 200, 0.7, 1.0))
    assert old_prices.fix_close(table(true_close), other)["close"].tolist() == pytest.approx(list(true_close))


def test_noise_and_the_last_days_are_left_alone(true_close):
    noisy = table(true_close * (1 + np.random.default_rng(2).normal(0, 0.002, 400)))
    assert old_prices.fix_close(noisy, table(true_close)) is noisy
    late = broken(true_close, 397, 2.0)  # üç gün kalıcı sayılmaz
    assert old_prices.fix_close(late, table(true_close)) is late
    assert old_prices.fix_close(noisy, None) is noisy


def test_pack_prices_use_it_and_the_version_changes_only_with_the_correction(true_close):
    good, bad = table(true_close), broken(true_close, 200, 3.0)
    used, done = old_prices.apply({"FENER.IS": bad}, {"FENER.IS": good})
    np.testing.assert_allclose(used["FENER.IS"]["close"], true_close, rtol=2e-6)
    dividend = bad.assign(**{c: bad[c] * 0.97 for c in ("open", "high", "low", "close")})
    assert old_prices.apply({"FENER.IS": dividend}, {"FENER.IS": good})[1] == done
    assert old_prices.apply({"FENER.IS": broken(true_close, 230, 3.0)}, {"FENER.IS": good})[1] != done


def test_volume_of_a_stock_with_a_repaired_dividend_reaches_old_copies(true_close, monkeypatch):
    good, bad = table(true_close), broken(true_close, 200, 1.06)
    now = old_prices.apply({"ADEL.IS": bad}, {"ADEL.IS": good})[1]
    split = old_prices.apply({"ADEL.IS": broken(true_close, 200, 3.0)}, {"ADEL.IS": good})[1]
    monkeypatch.setattr(old_prices, "SPLIT_STEP", 1.0)  # eski kural: hacim her basamakta ölçeklenirdi
    assert old_prices.apply({"ADEL.IS": bad}, {"ADEL.IS": good})[1] != now
    assert old_prices.apply({"ADEL.IS": broken(true_close, 200, 3.0)}, {"ADEL.IS": good})[1] == split


def test_stock_with_an_unprocessed_split_is_asked_again_until_it_can_be_corrected():
    close = np.full(400, 50.0)
    close[380:] = 20.0  # Yahoo'da işlenmemiş bölünme
    prices = {"A.IS": table(np.full(400, 50.0)), "B.IS": table(close), "C.IS": table(close)}

    def due(stored_days, asked):
        old = {s: table(np.full(stored_days, 50.0), DAYS[:stored_days]) for s in prices}
        old["B.IS"] = table(np.full(stored_days, 20.0), DAYS[:stored_days]).assign(raw_close=close[:stored_days])
        old["C.IS"] = table(close[:stored_days], DAYS[:stored_days])  # ikinci kaynakta da aynı hareket: gerçek
        today = DAYS[asked] + pd.Timedelta(days=old_prices.URGENT_DAYS + 1)
        return old_prices._due(old, {s: DAYS[asked] for s in prices}, prices, today)

    assert due(381, 380) == ["B.IS"]  # bölünme günü sorulmuş olsa da
    assert due(387, 386) == ["B.IS"]  # düzeltmeye yetecek gün birikene kadar
    assert due(392, 391) == []


def test_new_dividend_does_not_change_the_corrected_volume(true_close):
    bad, good = broken(true_close, 200, 2.5), table(true_close)
    later = bad.assign(**{c: bad[c] * 0.97 for c in ("open", "high", "low", "close")})
    pd.testing.assert_series_equal(old_prices.fix_close(bad, good)["volume"], old_prices.fix_close(later, good)["volume"])


def test_known_wrong_days_get_their_return_and_old_companies_are_cut():
    days = pd.bdate_range("2016-06-01", "2016-08-31")
    close = np.where(days < "2016-07-05", 42.0, 67.6)
    once = own_days("DHR", table(close, days))
    assert once["close"].pct_change()["2016-07-05"] == pytest.approx(0.9932 - 1)
    assert once["close"].iloc[-1] == 67.6 and once["raw_close"].iloc[0] == 42.0
    pd.testing.assert_frame_equal(own_days("DHR", once), once)
    assert own_days("AAPL", once) is once and once["volume"].eq(1000.0).all()  # ayrılma: hacim aynı kalır
    split = own_days("DB1.DE", table(np.where(np.arange(400) < 200, 100.0, 50.6), pd.bdate_range("2006-09-04", periods=400)))
    assert split["close"].iloc[0] == pytest.approx(50.0) and split["volume"].iloc[0] == pytest.approx(2000.0)
    part = table(close, days).loc["2016-07-05":]
    assert own_days("DHR", part) is part  # önceki gün yoksa bir şey yapılmaz
    assert own_days("9201.T", table(np.ones(400))).index[0] == pd.Timestamp("2012-09-19")


def test_years_with_negative_adjusted_prices_are_cut():
    # G-1590: Yahoo'nun temettü çarpanı eski TL ile yeni fiyatı karıştırıp eksiye düşüyor; dört yılın fiyatı eksiydi.
    days = pd.bdate_range("2004-05-03", "2004-06-30")
    cut = own_days("ERBOS.IS", table(np.where(days < "2004-05-31", -11607.6, 0.92), days))
    assert cut.index[0] == pd.Timestamp("2004-05-31") and (cut["close"] > 0).all()


def test_fixed_days_are_trading_days_after_the_first_day():
    for symbol, moves in STEP_RETURNS.items():
        for day, move in moves.items():
            assert pd.Timestamp(day).weekday() < 5 and 0.95 < move < 1.09
            assert pd.Timestamp(day) > FIRST_DAY.get(symbol, pd.Timestamp("2000-01-01")), symbol


def psh():
    df = table([3904.0, 3946.0, 6113.47, 3976.0], pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"]))
    df.loc["2026-12-21", ["open", "high", "low"]] = [3990.0, 4000.0, 3940.0]
    return df


def test_close_far_outside_the_range_is_pulled_to_its_edge():
    fixed, notes = clean_prices(psh())
    assert fixed["close"]["2026-12-21"] == fixed["raw_close"]["2026-12-21"] == fixed["high"]["2026-12-21"] == 4000.0
    assert any("aralığının" in note for note in notes)
    assert clean_prices(psh().iloc[:3])[0]["close"].iloc[-1] == 4000.0  # ertesi gün henüz yokken
    small = psh()
    small.loc["2026-12-21", ["close", "raw_close"]] = 4000.0 * 1.03  # %3 dışarıda: hissede hata, endekste olabilir
    used = nightly._with_old_prices("yok", {"PSH.L": small, "XU100.IS": small, "^GDAXI": small, "YOK": psh()})[0]
    assert [used[s]["close"]["2026-12-21"] for s in used] == [4000.0, 4120.0, 4120.0, 4000.0]


def test_app_reads_the_corrected_close_and_keeps_using_the_pack(tmp_path):
    """Paketin son günü düzeltilmiş kapanışsa kaynak bütün geçmiş için yeniden sorulmaz; önbellekteki eski gün de düzelir."""
    calls = []

    def yahoo(ticker, start, end):
        calls.append(start)
        df = psh()
        return df[(df.index >= start) & (df.index < end)]

    packed = fix_stray_close(psh().iloc[:3])[0]
    pack.write(tmp_path, {"PSH.L": packed}, pd.Timestamp("2026-12-21"), {})
    got = pack_sync.pack_first(yahoo, tmp_path)("PSH.L", "2026-12-01", "2026-12-23")
    assert got["close"].tolist() == [3904.0, 3946.0, 4000.0, 3976.0] and calls == ["2026-12-21"]
    read = loader.load_prices("PSH.L", "2026-12-01", "2026-12-23", source=yahoo, cache_dir=str(tmp_path / "onbellek"))
    assert read["close"]["2026-12-21"] == 4000.0


def test_real_close_is_kept_when_the_range_is_the_wrong_one():
    df = psh()
    df.loc["2026-12-22", ["open", "high", "low", "close"]] = 6100.0  # fiyat orada kaldı
    assert fix_stray_close(df)[1] == []
    zero = psh()
    zero.loc["2026-12-21", ["open", "high", "low"]] = 0.0  # aralık yok: yargılanmaz
    assert fix_stray_close(zero)[1] == []


HALT = pd.to_datetime(["2023-02-07", "2023-02-08", "2023-02-15"])  # G-2120: borsa 08.02 işlemlerinin hepsini iptal etti


def halted():
    return table([100.0, 93.0, 110.0], HALT)


def test_cancelled_session_is_not_a_trading_day_in_istanbul():
    """15.02.2023'ün baz fiyatı 07.02 kapanışıdır: getiri %10 (fiyat sınırı), iptal edilen günden sayılınca %18,3 idi."""
    for symbol in ("AKBNK.IS", "XU100.IS", "LISTEDE-YOK.IS"):
        kept = own_days(symbol, halted())
        assert kept.index.tolist() == [HALT[0], HALT[2]], symbol
        assert kept["close"].pct_change().iloc[-1] == pytest.approx(0.10)
        assert own_days(symbol, kept) is kept  # ikinci kez uygulanınca değişmez
    for symbol in ("AAPL", "SAP.DE", "USDTRY=X"):
        same = halted()
        assert own_days(symbol, same) is same, symbol


def test_cancelled_session_is_dropped_from_source_cache_and_night_job(tmp_path):
    """Kaynaktan yeni inen, eski sürümün önbelleğinde ya da gece dosyasında duran gün aynı şekilde çıkar; paket de onsuz yazılır."""
    source = lambda ticker, start, end: halted().loc[start:end]  # noqa: E731
    asked = ("AKBNK.IS", "2023-02-01", "2023-02-16")
    days = [HALT[0], HALT[2]]
    cache = tmp_path / "onbellek"
    assert loader.load_prices(*asked, source=source, cache_dir=str(cache)).index.tolist() == days
    loader._save_cache_csv(cache / "AKBNK.IS.csv", halted())  # eski sürümün yazdığı önbellek
    refuse = lambda *_: pytest.fail("önbellekteki aralık yeniden sorulmaz")  # noqa: E731
    assert loader.load_prices(*asked, source=refuse, cache_dir=str(cache)).index.tolist() == days

    night = tmp_path / "gece"
    night.mkdir()
    nightly.write_prices(night / nightly.PRICES_FILE, {"AKBNK.IS": halted()})
    nightly.run(night, ["AKBNK.IS"], source, today=pd.Timestamp("2023-02-15"))
    assert nightly.read_prices(night / nightly.PRICES_FILE)["AKBNK.IS"].index.tolist() == days
    assert pack.read_symbol(night / pack.PACK_DIR, "AKBNK.IS").index.tolist() == days


def test_cancelled_session_does_not_come_back_from_the_second_source(monkeypatch):
    """Borsadan çıkmış hissenin bütün geçmişi ikinci kaynaktan gelir."""
    gone = next(iter(catalog.DELISTED_BIST))
    monkeypatch.setattr(old_prices, "read", lambda path: {gone: halted()})
    used, done, error = nightly._with_old_prices("yok", {gone: halted().iloc[:0]})
    assert used[gone].index.tolist() == [HALT[0], HALT[2]] and gone in done and error == ""


def test_cancelled_session_in_an_older_price_file_is_not_read(tmp_path):
    """Eski sürümün yazdığı günlük dosya, yenilenene kadar (internet yoksa hep) böyle okunur; işaretleri kaybolmaz."""
    for symbol in ("AKBNK.IS", "SAP.DE"):
        store.write_prices(symbol, halted(), root=tmp_path)
    kept = store.read_prices("AKBNK.IS", root=tmp_path)
    assert kept.index.tolist() == [HALT[0], HALT[2]] and loader.UNFINISHED in kept.attrs
    assert store.read_prices("SAP.DE", root=tmp_path).index.tolist() == HALT.tolist()


def test_cancelled_session_in_an_older_pack_does_not_count_in_breadth(tmp_path):
    """Düzeltmeden önce inen paketten okunan endeks genişliği de o günü saymaz."""
    members = ["AKBNK.IS", "GARAN.IS", "THYAO.IS"]
    pack.write(tmp_path, {symbol: halted() for symbol in members}, pd.Timestamp("2023-02-16"))
    assert len(pack_sync.closes(members, tmp_path)) == 3
    assert breadth.members("BIST30", tmp_path).closes.index.tolist() == [HALT[0], HALT[2]]


def test_breadth_keeps_a_listed_day_that_has_volume(tmp_path):
    """Kapanış tablosunda hacim yok: listedeki gün fiyat okuyucusunda nasıl kalıyorsa genişlikte de öyle kalır."""
    days = pd.DatetimeIndex(["2018-06-14", "2018-06-15", "2018-06-18"])  # 15.06.2018 listede
    assert days[1] in CLOSED_DAYS["BIST"]
    traded = halted().set_axis(days).assign(volume=1000.0)
    members = ["AKBNK.IS", "GARAN.IS", "THYAO.IS"]
    pack.write(tmp_path, {symbol: traded for symbol in members}, pd.Timestamp("2018-06-19"))
    assert breadth.members("BIST30", tmp_path).closes.index.tolist() == days.tolist()


def holidays(listed, volume=0.0):
    """Listedeki kapalı günlerin çevresi: o günler önceki kapanışın hacimsiz kopyası, öteki günler gerçek işlem."""
    days = pd.bdate_range(listed[0] - pd.Timedelta(days=10), listed[-1] + pd.Timedelta(days=10))
    shut = days.isin(listed)
    close = pd.Series(50 + np.arange(len(days)) * 0.1, index=days).mask(shut).ffill()
    return table(close, days, volume=np.where(shut, volume, 1000.0)), shut


@pytest.mark.parametrize(("symbols", "year"), [
    (("AKBNK.IS", "XU100.IS", "LISTEDE-YOK.IS"), 2016), (("7203.T", "^N225"), 2018), (("SAP.DE",), 2003), (("VOD.L",), 2005)])
def test_copied_rows_on_exchange_holidays_are_removed(symbols, year):
    """G-2131: kaynak tatil gününe önceki kapanışı yazmış; ortalama ve oynaklık o günleri sayıyordu."""
    days = CLOSED_DAYS[loader.get_symbol(symbols[0])["exchange"]]
    prices, shut = holidays(days[days.year == year])
    for symbol in symbols:
        kept = own_days(symbol, prices)
        assert shut.sum() >= 8 and kept.index.equals(prices.index[~shut]), symbol
        assert kept["close"].pct_change().add(1).prod() == pytest.approx(prices["close"].iloc[-1] / prices["close"].iloc[0])
        assert own_days(symbol, kept) is kept


def test_real_trading_days_are_never_removed_as_holidays():
    days = CLOSED_DAYS["BIST"]
    prices, shut = holidays(days[days.year == 2016])
    halted_stock = prices.assign(volume=0.0)  # borsa açık, hisse işleme kapalı: o günler kalır
    assert own_days("AKBNK.IS", halted_stock).index.equals(prices.index[~shut])
    traded, _ = holidays(days[days.year == 2016], volume=5.0)  # hacim varsa listede yanlışlık vardır
    assert own_days("AKBNK.IS", traded) is traded
    assert own_days("AAPL", prices) is prices  # başka borsanın tatili


def test_listed_holidays_are_unique_weekdays():
    assert {name: len(days) for name, days in CLOSED_DAYS.items()} == {"BIST": 117, "LSE": 50, "TSE": 124, "XETRA": 44}
    for name, days in CLOSED_DAYS.items():
        assert days.is_monotonic_increasing and days.is_unique and (days.dayofweek < 5).all(), name
