"""24.12 (Yağız, G-1500…G-1502): piyasa genişliği, seçilen günden VWAP, endekse göre beta/korelasyon, VIX ve getiri eğrisi.

Fiyat paketi sahtedir (DAX'ın bugünkü 40 üyesi + 1 eski üye); üyelik kayıtları testin kendi dosyasından okunur.
Gerçek paketle ayrıca denetlendi (KARARLAR.md, 24.12): S&P 500'de 200 günlük ortalamanın üstündeki hisseler
23.03.2020'de %3, 15.04.2021'de %96.
"""

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.indicators import registry  # noqa: I001  (önce kayıt: gösterge modülleri birbirini oradan yükler)
from vela.data import breadth, market_close, pack, pack_sync
from vela.data.symbols import load_symbols
from vela.indicators import companions, genislik, relative
from vela.strategies.sandbox import run_strategy_code
from vela.web.app import STATIC_DIR, create_app

DAYS = pd.bdate_range("2023-01-02", periods=420, name="date")
OUT_DAY = "2023-06-01"
BREADTH = ("genislik", "yukselen_dusen", "mcclellan", "yeni_zirve_dip")
NEW = (*BREADTH, "vwap_gun", "vwap_zirve_dip", "endeks_beta", "endeks_korelasyon", "vix", "getiri_egrisi")


def frame(close, index=DAYS, volume=1000.0):
    close = pd.Series(np.asarray(close, dtype=float), index=index)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": volume})


def walk(seed, n=len(DAYS)):
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0003, 0.015, n)))


def dax_now():
    table = load_symbols()
    return sorted(table.loc[table["indices"].map(lambda tags: "DAX40" in tags), "symbol"])


@pytest.fixture
def dax(tmp_path, monkeypatch):
    """Sahte paket: her üyenin rastgele yürüyüşü; WDI.HM 01.06.2023'e kadar üyeydi."""
    prices = {symbol: frame(walk(i)) for i, symbol in enumerate([*dax_now(), "WDI.HM"])}
    prices["SAP.DE"].iloc[200:, :] = np.nan  # kapanışı olmayan günler (işlemi durmuş hisse)
    prices["SAP.DE"] = prices["SAP.DE"].dropna()
    events = tmp_path / "uyelik.csv"
    events.write_text(f"date,index,symbol,change\n{OUT_DAY},DAX40,WDI.HM,cikis\n", encoding="utf-8")
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "depo"))
    pack.write(tmp_path / "depo" / pack.PACK_DIR, prices, DAYS[-1])
    return prices


def on_dax(prices=None):
    prices = frame(walk(99)) if prices is None else prices
    prices.attrs.update(symbol="^GDAXI", timeframe="1d")
    return prices


# --- Genişlik (G-1500) ----------------------------------------------------------------------------------------

def test_bulk_closes_equal_the_single_symbol_read(tmp_path):
    prices = frame(walk(1))
    prices["raw_close"] = prices["close"] * np.where(DAYS < DAYS[100], 2.0, 1.0)  # 100. günde 2'ye 1 bölünme
    pack.write(tmp_path, {"A": prices, "B": frame(walk(2)).iloc[50:]}, DAYS[-1])
    wide = pack.read_closes(tmp_path, ["A", "B", "YOK"])
    for symbol in ("A", "B"):
        pd.testing.assert_series_equal(wide[symbol].dropna(), pack.read_symbol(tmp_path, symbol)["close"],
                                       check_names=False, check_freq=False)
    assert list(wide) == ["A", "B"]


def test_level_counts_the_members_of_that_day(dax):
    result = registry.compute("genislik", on_dax(), window=50)["genislik"]
    closes = pd.DataFrame({s: p["close"] for s, p in dax.items()}).reindex(DAYS)
    above = closes > closes.rolling(50).mean()
    before, after = DAYS[90], DAYS[300]  # WDI.HM üyeyken ve çıktıktan sonra; SAP.DE sonra sayılmaz
    assert before < pd.Timestamp(OUT_DAY) < after
    assert result[before] == pytest.approx(100 * above.loc[before].sum() / 41)
    now = [s for s in dax_now() if s != "SAP.DE"]
    assert result[after] == pytest.approx(100 * above.loc[after, now].sum() / 39)
    assert result.iloc[:40].isna().all()


def test_advance_decline_mcclellan_and_new_highs(dax):
    closes = pd.DataFrame({s: p["close"] for s, p in dax.items()}).reindex(DAYS)
    now = [s for s in dax_now() if s != "SAP.DE"]
    moves = np.sign(closes[now].diff())
    line = registry.compute("yukselen_dusen", on_dax())["yukselen_dusen"]
    assert line.iloc[300] - line.iloc[299] == pytest.approx(100 * moves.iloc[300].sum() / 39)
    ratio = moves.iloc[210:].sum(axis=1) / moves.iloc[210:].abs().sum(axis=1) * 1000
    result = registry.compute("mcclellan", on_dax())["mcclellan"]
    assert result.iloc[:38].isna().all() and np.isfinite(result.iloc[-1])
    fast, slow = (ratio.ewm(span=n, adjust=False).mean().iloc[-1] for n in (19, 39))
    assert result.iloc[-1] == pytest.approx(fast - slow, abs=0.2)  # başlangıcın etkisi 210 günde sönmüştür
    net = registry.compute("yeni_zirve_dip", on_dax(), window=20)["yeni_zirve_dip"]
    past = closes[now].shift(1).rolling(19)
    expected = (closes[now] > past.max()).sum(axis=1) - (closes[now] < past.min()).sum(axis=1)
    assert net.iloc[300] == pytest.approx(100 * expected.iloc[300] / 39)


def test_too_few_priced_members_leave_the_value_empty(dax, tmp_path):
    few = dax_now()[:20]  # 40 üyenin yarısı
    pack.write(tmp_path / "depo" / pack.PACK_DIR, {s: dax[s] for s in few}, DAYS[-1])
    assert registry.compute("genislik", on_dax(), window=50)["genislik"].isna().all()


def test_a_day_when_few_members_traded_is_skipped():
    closes = pd.DataFrame({s: walk(i) for i, s in enumerate("ABCDEFGHIJ")}, index=DAYS)
    closes.iloc[100, 3:] = np.nan
    found = breadth.build("DAX40", closes, set("ABCDEFGHIJ"), pd.DataFrame(columns=["date", "index", "symbol", "change"]))
    assert DAYS[100] not in found.closes.index and len(found.closes) == len(DAYS) - 1


def test_another_market_sees_the_previous_day(dax):
    own = registry.compute("genislik", on_dax(), endeks=4, window=50)["genislik"]
    stock = frame(walk(5))
    stock.attrs.update(symbol="AAPL", timeframe="1d")
    other = registry.compute("genislik", stock, endeks=4, window=50)["genislik"]
    pd.testing.assert_series_equal(other.iloc[60:], own.shift(1).iloc[60:], check_names=False)
    ahead = frame(walk(5, 421), pd.bdate_range(DAYS[0], periods=421))  # paketten bir gün ileride
    ahead.attrs.update(symbol="AAPL", timeframe="1d")
    assert registry.compute("genislik", ahead, endeks=4, window=50)["genislik"].iloc[-1] == own.iloc[-1]
    hourly = frame(walk(6, 48), pd.date_range(DAYS[300], periods=48, freq="h", tz="Europe/Berlin"))
    hourly.attrs.update(symbol="SIE.DE", timeframe="1h")
    seen = registry.compute("genislik", hourly, window=50)["genislik"]  # o günün değeri gün içinde bilinmez
    assert seen.iloc[:24].tolist() == pytest.approx([own[DAYS[299]]] * 24)


CODE = '@strateji(ad="x")\ndef x(f, g, p):\n    r = {}\n    return r > 50, r < 45\n'


def test_strategy_test_reads_the_members_and_never_the_days_after_the_test(dax, monkeypatch):
    prices = on_dax()
    result = run_strategy_code(CODE.format("g.genislik(0, 50)"), prices, symbol="^GDAXI", read_daily=lambda s: prices)
    assert 0 < (result["positions"] != 0).mean() < 1 and result["lookahead"] == []
    weekly = run_strategy_code(CODE.format("g.haftalik.genislik(0, 50)"), prices, symbol="^GDAXI", read_daily=lambda s: prices)
    assert (weekly["positions"] != 0).any() and weekly["lookahead"] == []
    cut = breadth.members("DAX40").until(DAYS[200])
    assert cut.closes.index[-1] == DAYS[200] and len(cut.member) == len(cut.total) == 201
    own = registry.compute("genislik", on_dax(), window=50)["genislik"]
    entry = (own.shift(1) > 50)  # test, paketin gece gelmesine uyar: bir önceki günün genişliği
    assert (result["positions"][entry] == 1).all()

    def live(days):
        longer = on_dax(frame(walk(99, days), pd.bdate_range(DAYS[0], periods=days, name="date")))
        return run_strategy_code(CODE.format("g.genislik(0, 50)"), longer, symbol="^GDAXI", read_daily=lambda s: longer, live=True)
    live(421)  # paket dünkü kapanışı taşıyor: yeterli
    with pytest.raises(ValueError, match="henüz gelmedi"):  # bugünün kararı daha eski genişlikle kaydedilmez
        live(422)


def test_strategy_test_refuses_an_index_without_past_members_and_a_missing_pack(dax, monkeypatch, tmp_path):
    prices = on_dax()
    with pytest.raises(ValueError, match="NASDAQ-100 genişliği strateji testinde kullanılamaz"):
        run_strategy_code(CODE.format("g.genislik(3, 50)"), prices, symbol="^GDAXI", read_daily=lambda s: prices)
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "bos"))
    with pytest.raises(ValueError, match="okunamadı"):
        run_strategy_code(CODE.format("g.genislik(0, 50)"), prices, symbol="^GDAXI", read_daily=lambda s: prices)


def test_chart_answer_has_a_note_and_explains_a_missing_pack(dax, tmp_path, monkeypatch):
    client = TestClient(create_app(source=lambda ticker, start, end: frame(walk(7)), store_root=tmp_path / "depo2",
                                   results_db=tmp_path / "s.sqlite"))
    ask = {"symbol": "^GDAXI", "timeframe": "1d", "name": "genislik", "window": 50}
    answer = client.get("/api/indicator", params=ask).json()
    assert answer["note"] is None and len(answer["series"][0]["points"]) > 300
    assert "bugünkü üyelerle" in genislik.note("^NDX", 0) and "S&P 500" in genislik.note("AAPL", 0) and genislik.note("THYAO.IS", 0) is None
    assert client.get("/api/indicator", params={**ask, "source_timeframe": "1w"}).status_code == 400
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "bos"))
    missing = client.get("/api/indicator", params=ask)
    assert missing.status_code == 400 and "veri paketi" in missing.json()["detail"]


def test_members_are_read_again_only_when_the_pack_changes(dax, monkeypatch):
    first = breadth.members("DAX40")
    monkeypatch.setattr(pack_sync, "closes", lambda *a: pytest.fail("paket yeniden okundu"))
    assert breadth.members("DAX40") is first


def test_an_old_pack_is_an_error_not_an_empty_line(dax):
    def last(days):
        prices = on_dax(frame(walk(9, 420 + days), pd.bdate_range(DAYS[0], periods=420 + days, name="date")))
        return registry.compute("genislik", prices, window=50)["genislik"].iloc[-1]
    assert np.isfinite(last(5))
    with pytest.raises(ValueError, match="güncel değil"):
        last(6)


def test_nasdaq_stock_uses_the_sp500_by_default():
    assert genislik.index_code("AAPL", 0) == genislik.index_code("KO", 0) == 2
    assert genislik.index_code("AAPL", 3) == genislik.index_code("^NDX", 0) == 3


# --- VWAP (G-1501) --------------------------------------------------------------------------------------------

def test_vwap_from_the_chosen_day():
    prices = frame([10, 20, 30, 40, 50], DAYS[:5], [1.0, 2.0, 3.0, 4.0, 5.0])
    prices["high"] = prices["low"] = prices["close"]
    saturday = 20230107  # 3–6 ocak: 2.–5. mum; cumartesi seçilirse sonraki ilk mum
    line = registry.compute("vwap_gun", prices, baslangic=20230103)["vwap_gun"]
    assert np.isnan(line.iloc[0]) and line.iloc[1:].tolist() == pytest.approx([20, 26, 290 / 9, 540 / 14])
    assert registry.compute("vwap_gun", prices)["vwap_gun"].iloc[-1] == pytest.approx(550 / 15)  # 0: verinin başı
    assert registry.compute("vwap_gun", prices, baslangic=saturday)["vwap_gun"].isna().all()
    with pytest.raises(ValueError, match="YYYYAAGG"):
        registry.compute("vwap_gun", prices, baslangic=20231345)
    assert registry.compute("vwap_gun", prices.assign(volume=0.0))["vwap_gun"].isna().all()  # hacimsiz endeks


def test_vwap_from_the_last_high_and_low():
    prices = frame([10, 30, 20, 5, 15, 12], DAYS[:6], [1.0, 1.0, 2.0, 1.0, 3.0, 1.0])
    prices["high"] = prices["low"] = prices["close"]
    result = registry.compute("vwap_zirve_dip", prices, window=3)
    assert result.iloc[:2].isna().all(axis=None)
    assert result["zirve"].iloc[2:].tolist() == pytest.approx([70 / 3, 75 / 4, 90 / 6, 57 / 4])
    assert result["dip"].iloc[2:].tolist() == pytest.approx([80 / 4, 5, 50 / 4, 62 / 5])


# --- Beta, korelasyon, VIX, getiri eğrisi (G-1502) --------------------------------------------------------------

def test_beta_and_correlation_against_the_index():
    bench = frame(walk(3))
    moves = bench["close"].pct_change().fillna(0)
    noise = np.random.default_rng(4).normal(0, 0.004, len(DAYS))
    stock = frame(100 * (1 + 1.5 * moves + noise).cumprod())
    stock.attrs.update(symbol="SAP.DE", timeframe="1d")
    with relative.use_loader(lambda ticker, tf: {"^GDAXI": bench}[ticker]):
        beta = registry.compute("endeks_beta", stock, window=60)["endeks_beta"]
        correlation = registry.compute("endeks_korelasyon", stock, window=60)["endeks_korelasyon"]
    own, other = stock["close"].pct_change().iloc[-60:], moves.iloc[-60:]
    assert beta.iloc[-1] == pytest.approx(np.cov(own, other)[0, 1] / np.var(other, ddof=1))
    assert correlation.iloc[-1] == pytest.approx(np.corrcoef(own, other)[0, 1])
    assert 1.2 < beta.iloc[-1] < 1.8


def test_vix_and_yield_curve_use_the_last_known_close():
    data = {"^VIX": frame(walk(1)), "^TNX": frame(np.full(len(DAYS), 4.0)),
            "^IRX": frame(np.where(DAYS < DAYS[200], 5.0, -0.1))}
    stock = frame(walk(2))
    stock.attrs.update(symbol="SAP.DE", timeframe="1d")
    with relative.use_loader(lambda ticker, tf: data[ticker]):
        vix = registry.compute("vix", stock)["vix"]
        curve = registry.compute("getiri_egrisi", stock)["getiri_egrisi"]
    assert vix.iloc[100] == pytest.approx(data["^VIX"]["close"].iloc[99])  # Chicago sonra kapanır
    assert curve.iloc[200] == pytest.approx(-1.0) and curve.iloc[201] == pytest.approx(4.1)  # eksi getiri silinmez
    result = run_strategy_code('@strateji(ad="x")\ndef x(f, g, p):\n    r = g.vix() + g.getiri_egrisi()\n    return r > 0, r < 0\n',
                               stock, symbol="SAP.DE", read_daily=data.__getitem__)
    assert (result["positions"] != 0).any() and result["lookahead"] == []


def one_symbol_per_exchange():
    table = load_symbols()
    return list(table[table["exchange"].isin(market_close.MARKET_CLOSE)].groupby("exchange")["symbol"].first())


def other_series():
    """(gösterge, parametreleri, okuduğu sembol): başka sembolün kapanışını okuyan bütün göstergeler."""
    short = {"kredi_istahi": {"window": 5}, "bakir_altin": {"window": 5}}
    yield from ((name, short.get(name, {}), ticker) for name, tickers in companions.MARKET_SERIES.items() for ticker in tickers)
    yield from (("goreli_guc", {"endeks": code, "window": 5}, ticker) for code, (ticker, _) in relative.INDEXES.items() if ticker)


@pytest.mark.parametrize("day", ["2024-01-10", "2024-03-20"])  # ikincisinde ABD yaz saatinde, Avrupa değil
@pytest.mark.parametrize(("name", "params", "ticker"), list(other_series()))
def test_a_close_that_comes_after_the_symbols_own_close_is_not_seen_that_day(name, params, ticker, day):
    days = pd.bdate_range("2023-10-02", "2024-04-30")
    day = pd.Timestamp(day)
    data = {t: frame(walk(i, len(days)), days) for i, t in enumerate(sorted({t for *_, t in other_series()}))}
    changed = {**data, ticker: data[ticker].copy()}
    changed[ticker].loc[day, "close"] *= 2
    for symbol in one_symbol_per_exchange():
        if symbol == ticker:
            continue
        prices = frame(walk(99, len(days)), days)
        prices.attrs.update(symbol=symbol, timeframe="1d")
        seen = []
        for closes in (data, changed):
            with relative.use_loader(lambda t, _, closes=closes: closes[t]):
                seen.append(registry.compute(name, prices, **params).iloc[:, 0])
        first = (seen[0] - seen[1]).abs().gt(1e-9).idxmax()
        assert first in (day, day + pd.offsets.BDay(1)), symbol
        if market_close.close_time(ticker, day) > market_close.close_time(symbol, day):
            assert first > day, f"{symbol}, {ticker} kapanışını kapanmadan görüyor"


def test_hourly_bars_of_the_same_city_end_together():
    hours = pd.date_range("2024-01-10 09:00", periods=8, freq="h", tz="Europe/Berlin")
    dax, stoxx = frame(walk(1, 8), hours), frame(walk(2, 8), hours)
    stoxx.attrs.update(symbol="^STOXX50E", timeframe="1h")
    with relative.use_loader(lambda ticker, tf: dax):
        seen = relative.aligned_index_close(stoxx, 4)
    assert relative.INDEXES[4][0] == "^GDAXI" and seen.tolist() == dax["close"].tolist()


def test_us_stocks_read_yesterdays_vix_and_term_structure():
    data = {"^VIX": frame(walk(1)), "^VIX3M": frame(walk(3))}
    for symbol in ("AAPL", "^GSPC", "SPY"):  # New York 16.00'da, VIX 16.15'te kapanır
        prices = frame(walk(2))
        prices.attrs.update(symbol=symbol, timeframe="1d")
        with relative.use_loader(lambda ticker, tf: data[ticker]):
            vix = registry.compute("vix", prices)["vix"]
            term = registry.compute("vix_vade", prices)["vix_vade"]
        ratio = data["^VIX"]["close"] / data["^VIX3M"]["close"]
        assert vix.iloc[1:].tolist() == pytest.approx(data["^VIX"]["close"].iloc[:-1].tolist())
        assert term.iloc[1:].tolist() == pytest.approx(ratio.iloc[:-1].tolist())


def test_vix_is_an_error_when_unreadable_and_full_on_hourly_bars():
    days = pd.bdate_range("2026-01-05", periods=15)
    vix = frame(np.arange(15.0) + 10, days)
    hours = frame(walk(1, 24 * 14), pd.date_range("2026-01-06", periods=24 * 14, freq="h", tz="UTC"))
    hours.attrs.update(symbol="BTC-USD", timeframe="1h")
    with relative.use_loader(lambda ticker, tf: {"1d": vix}[tf]):
        seen = registry.compute("vix", hours)["vix"]
    assert seen.notna().all() and seen.iloc[0] == 10 and seen.iloc[24] == 11
    with relative.use_loader(lambda ticker, tf: None), pytest.raises(ValueError, match="okunamadı"):
        registry.compute("vix", hours)


def test_alarm_reads_other_symbols_and_waits_for_yesterdays_close():
    prices = frame(walk(1, 10), pd.bdate_range("2026-01-05", periods=10))
    prices.attrs.update(symbol="AAPL", timeframe="1d")
    vix = frame(np.arange(10.0) + 10, prices.index)
    with relative.use_loader(companions.AlarmLoader(lambda s: vix.iloc[:-1])):  # bugünün VIX'i yok, dünkü var
        assert registry.compute("vix", prices)["vix"].iloc[-1] == 18
    with relative.use_loader(companions.AlarmLoader(lambda s: vix.iloc[:-2])), pytest.raises(ValueError, match="henüz gelmedi"):
        registry.compute("vix", prices)


def test_condition_alarm_on_vix_rings(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_ALARM_DOSYASI", str(tmp_path / "alarm.json"))
    days = pd.bdate_range("2026-01-05", periods=10)
    data = {"AAPL": frame(walk(1, 10), days), "^VIX": frame([15.0] * 8 + [35, 35], days)}
    client = TestClient(create_app(source=lambda ticker, start, end: data[ticker], store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite"), base_url="http://127.0.0.1:8501",
                        headers={"Origin": "http://127.0.0.1:8501"})
    client.post("/api/alarms", json={"symbol": "AAPL", "kind": "kosul", "formula": "vix() > 30", "created": "2026-01-08"})
    answer = client.post("/api/alarms/check").json()
    assert (answer["new_events"], answer["errors"]) == (1, {})


def test_formula_and_rule_strategies_refuse_them():
    from vela.strategies.formula_strategy import formula_positions
    from vela.strategies.rules import IndicatorSpec, Rule, rule_signal

    with pytest.raises(ValueError, match="genislik hazır formül"):
        formula_positions(frame(walk(1)), "genislik(3, 50) > 50", "close < 5")
    with pytest.raises(ValueError, match="vix hazır formül"):
        rule_signal(frame(walk(1)), Rule(IndicatorSpec("vix"), ">", 0.0))


def test_modules_load_on_their_own():
    subprocess.run([sys.executable, "-c", "import vela.web.indicator_api"], check=True)


@pytest.mark.parametrize("name", NEW)
def test_every_new_indicator_is_translated_and_in_the_menu(name):
    definition = registry.get(name)
    for language in ("en", "de"):
        exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert definition.title in exact
    assert f"'{name}'" in (STATIC_DIR / "js" / "indicator-panel.js").read_text(encoding="utf-8")


def test_daily_values_are_refused_in_the_hourly_test():
    from vela.indicators.external_series import external_names_in

    assert external_names_in("x = g.genislik() + g.vix() + g.endeks_beta()") == ["endeks_beta", "genislik", "vix"]
    assert external_names_in("x = g.vwap_gun(20260101)") == []
