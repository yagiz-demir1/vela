"""G-310: hacme göre kayma (`costs="liquidity"`). Ağa çıkılmaz.

Kayma = max(piyasanın sabit kayması, işlem görme tahmini); tahmin Kyle-Obizhaeva (2016) değişmezlik modelinin
yarım makas terimi: 8,21 bps · (σ / %2) · (W / W*)^(-1/3), W = σ · günlük dolar hacmi, W* = 0,02 · 40 milyon $.
σ ve hacim önceki günlerden (geleceğe bakmaz).
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from vela.data import old_prices
from vela.engine.backtest import run_backtest
from vela.engine.market_rules import (MAX_SLIPPAGE_BPS, liquidity_slippage, spread_estimate_bps)
from vela.engine.portfolio import run_portfolio
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app
from vela.web.assumptions import Assumptions, cost_note, effective_cost, portfolio_cost, traded_close

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2016-01-01", "2020-12-31", name="date")
LONG = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
LIQUID_VOLUME = 5e7  # ~100 $ × 5e7 = 5 milyar $/gün: sabit kayma geçerli
THIN_VOLUME = 2000.0  # ~2 bin lot: binlerce dolar/gün, kayma tavana yakın


def frame(ticker: str, volume: float | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, len(INDEX))))
    if ticker == "USDTRY=X":
        close = np.full(len(INDEX), 10.0)  # 1 $ = 10 TL
    open_ = close * (1 + rng.normal(0, 0.006, len(INDEX)))
    if volume is None:
        volume = THIN_VOLUME if ticker in ("ASELS.IS", "AMZN") else LIQUID_VOLUME
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.004, "low": np.minimum(open_, close) * 0.996,
                         "close": close, "volume": volume}, index=INDEX)


# --- Model -----------------------------------------------------------------------------------------------------

def test_spread_estimate_matches_benchmark_stock():
    # Kyle-Obizhaeva kıyas hissesi: σ = %2, 40 milyon $/gün → yarım makas 8,21 bps
    assert spread_estimate_bps(0.02, 40e6) == pytest.approx(8.21)
    # 8 kat az hacim → 2 kat makas (küp kök); 2 kat oynaklık → 2^(2/3) kat
    assert spread_estimate_bps(0.02, 5e6) == pytest.approx(16.42)
    assert spread_estimate_bps(0.04, 40e6) == pytest.approx(8.21 * 2 ** (2 / 3))


def test_thin_stock_pays_more_and_liquid_stock_keeps_market_slippage():
    thin = liquidity_slippage(frame("X", THIN_VOLUME)["close"], frame("X", THIN_VOLUME)["volume"], None, base_bps=10)
    liquid = liquidity_slippage(frame("X")["close"], frame("X")["volume"], None, base_bps=10)
    assert (liquid == 10.0).all()  # büyük hissede eski değer
    later = thin.iloc[60:]
    assert (later > 30).all() and (later <= MAX_SLIPPAGE_BPS).all()  # ~200 bin $/gün: ~48 bps
    assert (thin.iloc[:20] == 10.0).all()  # yeterli geçmiş yokken piyasanın sabit kayması


def test_no_lookahead():
    data = frame("X", 2e5)
    before = liquidity_slippage(data["close"], data["volume"], None, base_bps=0)
    changed = data.copy()
    changed.loc[INDEX[500]:, "volume"] = 1.0  # 500. günden sonra hacim çöker
    after = liquidity_slippage(changed["close"], changed["volume"], None, base_bps=0)
    pd.testing.assert_series_equal(before.iloc[:501], after.iloc[:501])  # o gün ve öncesi değişmez
    assert after.iloc[540] > before.iloc[540]  # medyan: hacim çöküşü yarım pencereden sonra görünür


def as_listed_today(traded: pd.DataFrame, dividends=(), splits=()) -> pd.DataFrame:
    """O gün işlem gören fiyat ve adetten, kaynağın bugün verdiği tablo: fiyatlar sonraki temettü (oran) ve bölünmeye (kat),
    hacim yalnız bölünmeye göre düzeltilmiş; `raw_close` o günkü fiyat."""
    table = traded.assign(raw_close=traded["close"])
    prices = ["open", "high", "low", "close"]
    for day, share in dividends:
        table.loc[table.index < day, prices] *= 1 - share
    for day, times in splits:
        table.loc[table.index < day, prices] /= times
        table.loc[table.index < day, "volume"] *= times
    return table


def test_later_dividends_do_not_raise_past_slippage():
    """G-2130 (B-7): her yıl %6 temettü, on yıl sonra eski günlerin kaymasını değiştirmemeli."""
    traded = frame("X", 2e5)
    years = [(INDEX[INDEX.searchsorted(pd.Timestamp(f"{year}-05-15"))], 0.06) for year in range(2016, 2021)]
    liquidity = Assumptions(costs="liquidity")
    plain = effective_cost("KO", 0, liquidity, as_listed_today(traded), lambda symbol: as_listed_today(traded))
    paid = as_listed_today(traded, dividends=years)
    pd.testing.assert_series_equal(traded_close("KO", paid, paid), traded["close"], check_names=False)
    after = effective_cost("KO", 0, liquidity, paid, lambda symbol: paid)
    quiet = ~INDEX.isin([day for day, _ in years])
    # Oynaklık temettü günündeki düşüşü getiriden sayar; ondan uzak günlerde iki sonuç aynı olmalı
    far = pd.Series(quiet, index=INDEX).rolling(70, min_periods=1).min().astype(bool)
    pd.testing.assert_series_equal(after[far], plain[far])
    assert far.sum() > 800 and plain[far].iloc[100:].min() > 6


@pytest.mark.parametrize("times", [2, 10, 1.5, 0.1, 1.150001])  # sonuncusu iki kuralın sınırında: bir kez sayılır
def test_splits_do_not_change_the_dollar_volume(times):
    traded = frame("X", 2e5)
    day = INDEX[700]
    traded.loc[day:, ["open", "high", "low", "close"]] /= times  # bölünme günü yeni fiyattan işlem görür
    traded.loc[day:, "volume"] *= times
    listed = as_listed_today(traded, dividends=[(INDEX[900], 0.053), (INDEX[300], 0.053)], splits=[(day, times)])
    dollars = traded_close("KO", listed, listed) * listed["volume"]
    pd.testing.assert_series_equal(dollars, traded["close"] * traded["volume"], check_names=False)
    early = listed.loc[:INDEX[500]]  # bölünmeden önce biten test dönemi: hacim sonraki bölünmeye göre düzeltilmiş
    dollars = traded_close("KO", early, listed) * early["volume"]
    pd.testing.assert_series_equal(dollars, (traded["close"] * traded["volume"]).loc[:INDEX[500]], check_names=False)


@pytest.mark.parametrize(("dividends", "splits"), [
    ([(f"{year}-05-15", 0.12) for year in range(2017, 2021)], []),  # dönemden sonra toplam %40 temettü: bölünme değil
    ([], [("2019-05-15", 1.25)]),  # dönemden sonra küçük bölünme: temettü değil
])
def test_past_slippage_does_not_depend_on_where_the_test_period_ends(dividends, splits):
    traded = frame("KO", 2e5)
    listed = as_listed_today(traded, dividends=[(INDEX[INDEX.searchsorted(pd.Timestamp(d))], share) for d, share in dividends],
                             splits=[(pd.Timestamp(d), times) for d, times in splits])
    liquidity = Assumptions(costs="liquidity")
    whole = effective_cost("KO", 0, liquidity, listed, lambda symbol: listed)
    early = effective_cost("KO", 0, liquidity, listed.loc[:"2016-12-30"], lambda symbol: listed)
    pd.testing.assert_series_equal(early, whole.loc[:"2016-12-30"])
    assert early.iloc[100:].min() > 6


@pytest.mark.parametrize("share", [0.123, 0.061, pytest.param(0.12, marks=pytest.mark.xfail(
    strict=True, reason="sınır: 1/(1-0,12) tam 25/22; tek başına fiyattan 25/22 bölünmeden ayrılamaz (en çok %13 fark)"))])
def test_turnover_before_a_later_dividend_is_the_real_one(share):
    traded = frame("KO", 2e5)
    listed = as_listed_today(traded, dividends=[(INDEX[800], share)])
    early = listed.loc[:INDEX[500]]
    dollars = traded_close("KO", early, listed) * early["volume"]
    pd.testing.assert_series_equal(dollars, (traded["close"] * traded["volume"]).loc[early.index], check_names=False)


@pytest.mark.parametrize("missed", [0.103, 0.25])
def test_a_dividend_or_split_the_source_missed_does_not_inflate_the_turnover(missed):
    """Yahoo'nun işlemediği %10 temettü ya da bölünme (`old_prices.fix_close` onarır) gerçek tutarı değiştirmez."""
    traded, day = frame("X", 2e5), INDEX[700]
    split = missed > 0.15
    traded.loc[day:, ["open", "high", "low", "close"]] *= 1 - missed
    if split:
        traded.loc[day:, "volume"] /= 1 - missed
    right = as_listed_today(traded, dividends=[(day, missed)])
    repaired = old_prices.fix_close(as_listed_today(traded), right)
    np.testing.assert_allclose(repaired["close"], right["close"], rtol=1e-5)
    dollars = traded_close("ADEL.IS", repaired, repaired) * repaired["volume"]
    np.testing.assert_allclose(dollars, traded["close"] * traded["volume"], rtol=1e-5)


@pytest.mark.parametrize("times", [1.1, 1.142857, 1.095238])  # 11/10, 8/7, 23/21
def test_small_bonus_issues_are_not_taken_for_dividends(times):
    """Dört küçük bedelsiz ve arada nakit temettü: hacim yalnız bedelsizlere göre düzeltilmiştir."""
    traded = frame("X", 2e5)
    days = [INDEX[i] for i in (200, 450, 700, 950)]
    for day in days:
        traded.loc[day:, ["open", "high", "low", "close"]] /= times
        traded.loc[day:, "volume"] *= times
    listed = as_listed_today(traded, dividends=[(INDEX[330], 0.043), (INDEX[800], 0.061)], splits=[(day, times) for day in days])
    dollars = traded_close("ENKAI.IS", listed, listed) * listed["volume"]
    pd.testing.assert_series_equal(dollars, traded["close"] * traded["volume"], check_names=False)


def test_old_istanbul_days_already_carry_the_dividends_in_their_volume():
    """İş Yatırım'ın hacmi temettüye göre de düzeltilmiş (tutar / düzeltilmiş ortalama fiyat): 2012 öncesine ikinci düzeltme yok."""
    days = pd.bdate_range("2009-01-01", periods=len(INDEX))
    traded = frame("X", 2e5).set_axis(days)
    dividends = [(pd.Timestamp(day), 0.103) for day in ("2010-05-14", "2011-05-16", "2013-05-15")]
    listed = as_listed_today(traded, dividends=dividends)
    old = days < "2012-01-01"
    raw_ratio = listed["raw_close"] / listed["close"]
    listed.loc[old, "volume"] *= (raw_ratio / raw_ratio[~old].iloc[0])[old]
    dollars, real = traded_close("EREGL.IS", listed, listed) * listed["volume"], traded["close"] * traded["volume"]
    pd.testing.assert_series_equal(dollars, real, check_names=False)
    early = listed[old]  # 2012'den önce biten tablo: kat bilinmiyor, ölçek sabit kalır
    share = traded_close("EREGL.IS", early, early) * early["volume"] / real[old]
    assert share.max() / share.min() == pytest.approx(1)


def test_without_a_raw_close_the_adjusted_one_is_used():
    data = frame("X", 2e5)
    pd.testing.assert_series_equal(traded_close("KO", data, data), data["close"])
    pd.testing.assert_series_equal(traded_close("KO", data, data.assign(raw_close=np.nan)), data["close"])


def test_usd_conversion_is_used_for_volume():
    data = frame("X", 2e5)
    in_usd = liquidity_slippage(data["close"], data["volume"], None, base_bps=0)
    in_try = liquidity_slippage(data["close"], data["volume"], pd.Series(0.1, index=INDEX), base_bps=0)
    # 10 kat az dolar hacmi → makas 10^(1/3) kat
    assert in_try.iloc[100] == pytest.approx(min(in_usd.iloc[100] * 10 ** (1 / 3), MAX_SLIPPAGE_BPS))


# --- Motor -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_backtest_accepts_cost_per_day(execution):
    data = frame("X")
    positions = (data["close"] > data["close"].rolling(20).mean()).astype(float)
    options = {"execution": execution, "open_prices": data["open"]}
    flat = run_backtest(data["close"], positions, cost_bps=20.0, **options)["equity"]
    same = run_backtest(data["close"], positions, cost_bps=pd.Series(20.0, index=INDEX), **options)["equity"]
    pd.testing.assert_series_equal(flat, same, rtol=1e-12)
    dearer = pd.Series(20.0, index=INDEX)
    dearer.iloc[600:] = 80.0
    worse = run_backtest(data["close"], positions, cost_bps=dearer, **options)["equity"]
    assert worse.iloc[599] == pytest.approx(flat.iloc[599])
    assert worse.iloc[-1] < flat.iloc[-1]
    window = slice(100, 700)  # tarama pencereleri gibi kesit: maliyet tarihe göre eşlenir
    part = run_backtest(data["close"].iloc[window], positions.iloc[window], cost_bps=dearer,
                        open_prices=data["open"].iloc[window], execution=execution)["equity"]
    assert len(part) == 600


def test_portfolio_accepts_cost_series():
    index = pd.bdate_range("2020-01-01", periods=6)
    closes = pd.DataFrame({"A": [10, 11, 12, 11, 12, 13.0], "B": [5, 5, 6, 6, 7, 7.0]}, index=index)
    weights = pd.DataFrame({"A": [0.5, 0.5, 0, 0, 0.5, 0.5], "B": [0, 0.5, 0.5, 0, 0, 0.5]}, index=index)
    flat = run_portfolio(closes, weights, cost_bps={"A": 10.0, "B": 10.0})["equity"]
    series = run_portfolio(closes, weights, cost_bps={"A": pd.Series(10.0, index=index), "B": 10.0})["equity"]
    pd.testing.assert_series_equal(flat, series, rtol=1e-12)
    dear = run_portfolio(closes, weights, cost_bps={"A": pd.Series([10, 10, 10, 10, 90, 90.0], index=index),
                                                     "B": 10.0})["equity"]
    assert dear.iloc[3] == pytest.approx(flat.iloc[3]) and dear.iloc[-1] < flat.iloc[-1]


# --- Varsayımlar ------------------------------------------------------------------------------------------------

def read_daily(symbol):
    return frame(symbol)


def test_effective_cost_liquidity_mode():
    liquidity = Assumptions(costs="liquidity")
    liquid = effective_cost("GARAN.IS", 10, liquidity, frame("GARAN.IS"), read_daily)
    assert (liquid == 20.0).all()  # komisyon 10 + kayma 10: eski piyasa değeri
    thin = effective_cost("ASELS.IS", 10, liquidity, frame("ASELS.IS"), read_daily)
    assert thin.iloc[100:].min() > 60
    # hisse olmayanlarda (endeks) hacim anlamsız: piyasa değeri
    assert effective_cost("XU100.IS", 10, liquidity, frame("XU100.IS"), read_daily) == 10.0
    assert effective_cost("GARAN.IS", 10, Assumptions(costs="market")) == 20.0  # eski modlar aynı
    note = cost_note(["ASELS.IS"], liquidity, {"ASELS.IS": thin})
    assert "hacme göre" in note and "ortalama" in note
    local = {"ASELS.IS": frame("ASELS.IS"), "GARAN.IS": frame("GARAN.IS")}
    costs = portfolio_cost(local, 10, liquidity, read_daily, local)
    assert isinstance(costs["ASELS.IS"], pd.Series) and (costs["GARAN.IS"] == 20.0).all()
    pd.testing.assert_series_equal(costs["ASELS.IS"], thin)  # portföy ve tek test aynı değer
    # USD ölçümünde de yerel fiyattan: kapanışı dolara çevrilmiş tablo verilse de sonuç aynı
    in_usd = {symbol: frame.assign(close=frame["close"] / 10) for symbol, frame in local.items()}
    usd = portfolio_cost(in_usd, 10, Assumptions(costs="liquidity", currency="USD"), read_daily, local)
    pd.testing.assert_series_equal(usd["ASELS.IS"], thin)


# --- Web -------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    # Toplu testler hazır BIST30 listesi (45 sembol indirme) yerine dört hisselik listeyle çalışır: ölçülen kural aynı (G-1120).
    watchlists.save_watchlist("Dörtlü", ["GARAN.IS", "ASELS.IS", "AKBNK.IS", "THYAO.IS"])

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite", research_runner=runner)
    return TestClient(app, base_url=BASE)


def single(client, symbol, **assumptions):
    body = {"symbol": symbol, "timeframe": "1d", "code": LONG, "cost_bps": 10, "period": "gelistirme",
            "assumptions": assumptions}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def test_single_test_liquidity(client):
    market = single(client, "ASELS.IS", costs="market")
    thin = single(client, "ASELS.IS", costs="liquidity")
    assert thin["metrics"]["total_return"] < market["metrics"]["total_return"]
    assert isinstance(thin["cost_bps"], float) and thin["cost_bps"] > 60  # dönem ortalaması
    assert any("hacme göre" in note for note in thin["notes"])
    liquid = single(client, "GARAN.IS", costs="liquidity")
    assert liquid["metrics"]["sharpe"] == pytest.approx(single(client, "GARAN.IS", costs="market")["metrics"]["sharpe"])


def test_batch_and_portfolio_accept_liquidity(client):
    body = {"code": LONG, "universe": "Dörtlü", "cost_bps": 10, "assumptions": {"costs": "liquidity"}}
    response = client.post("/api/strategy/batch", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    rows = {row["symbol"]: row for row in response.json()["rows"]}
    market = client.post("/api/strategy/batch", json={**body, "assumptions": {"costs": "market"}}, headers=OWN).json()
    market_rows = {row["symbol"]: row for row in market["rows"]}
    assert rows["ASELS.IS"]["total_return"] < market_rows["ASELS.IS"]["total_return"]
    assert rows["GARAN.IS"]["total_return"] == pytest.approx(market_rows["GARAN.IS"]["total_return"])
    assert response.json()["summary"]["portfolio"]["total_return"] < market["summary"]["portfolio"]["total_return"]

    body = {"sleeves": [{"code": LONG, "symbol": "ASELS.IS"}, {"code": LONG, "symbol": "GARAN.IS"}], "cost_bps": 10,
            "assumptions": {"costs": "liquidity"}}
    response = client.post("/api/strategy/portfolio", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    market = client.post("/api/strategy/portfolio", json={**body, "assumptions": {"costs": "market"}},
                         headers=OWN).json()
    assert response.json()["portfolio"]["total_return"] < market["portfolio"]["total_return"]
    assert any("hacme göre" in note for note in response.json()["notes"])


def test_london_prices_are_in_pence():
    def gbp(symbol):
        return frame(symbol) if symbol != "GBPUSD=X" else frame("X").assign(close=1.0)
    data = frame("X", 2e5)
    london = effective_cost("III.L", 10, Assumptions(costs="liquidity"), data, gbp)
    # fiyat peni: dolar hacmi 100 kat küçük → makas 100^(1/3) kat (komisyon 5 + vergi 25 hariç)
    usd = liquidity_slippage(data["close"], data["volume"], None, base_bps=0)
    assert london.iloc[200] - 30 == pytest.approx(max(min(usd.iloc[200] * 100 ** (1 / 3), 300.0), 5.0))


def test_missing_volume_is_unknown_not_zero():
    data = frame("X")
    data.loc[INDEX[300]:INDEX[420], "volume"] = np.nan  # veri yok: işlem yok demek değil
    slip = liquidity_slippage(data["close"], data["volume"], None, base_bps=10)
    assert (slip == 10.0).all()
    data.loc[INDEX[300]:INDEX[420], "volume"] = 0.0  # gerçekten işlem yok: tavan
    assert liquidity_slippage(data["close"], data["volume"], None, base_bps=10).iloc[400] == MAX_SLIPPAGE_BPS


def test_flat_price_with_volume_is_expensive():
    data = frame("X", 100.0)
    data.loc[INDEX[300]:INDEX[420], "close"] = 50.0  # fiyat hiç oynamıyor (askıda gibi)
    assert liquidity_slippage(data["close"], data["volume"], None, base_bps=10).iloc[400] == MAX_SLIPPAGE_BPS


def test_final_period_uses_earlier_history(client, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2019-01-01")
    final = client.post(final_url(client), json={"symbol": "ASELS.IS", "timeframe": "1d", "code": LONG,
                                                    "cost_bps": 10, "period": "final",
                                                    "assumptions": {"costs": "liquidity"}}, headers=OWN)
    assert final.status_code == 200, final.text
    note = next(note for note in final.json()["notes"] if "hacme göre" in note)
    assert "en az 20)" not in note  # dönemin ilk günleri de geçmişten: sabit değere düşmedi
