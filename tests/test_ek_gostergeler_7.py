"""26.12 (Yağız, G-1690…G-1692): yedinci gösterge paketi (25 gösterge).

Beklenen değerler elle bulunan örnekle ya da formülün düz yazılmış hesabıyla karşılaştırılır. Geleceğe bakmama testi
(test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar; başka sembol okuyanlar burada ayrıca denenir.
"""

import json
import math

import numpy as np
import pandas as pd
import pytest

from vela.indicators import registry, relative
from vela.indicators import companions, seviyeler as s
from vela.indicators.extra import vwap
from vela.indicators.formula import evaluate
from vela.indicators.timeframe import higher_indicator
from vela.strategies.sandbox import run_strategy_code
from vela.web.app import STATIC_DIR

LEVELS = {"rsi_uyumsuzluk", "macd_uyumsuzluk", "hacim_seviyeleri", "vwap_bant", "fibonacci", "camarilla", "cpr",
          "likidite_avi", "emir_blogu", "bosluk", "dar_mum"}
TREND = {"halftrend", "kdj", "vidya", "mama", "elder_impulse", "ortalama_uzaklik", "seri", "islem_tutari", "takvim"}
MARKET = {"vix_vade", "move_endeksi", "kredi_istahi", "bakir_altin", "dolar_endeksi"}
OWN = LEVELS | TREND
NEW = OWN | MARKET


def make_prices(count, start="2015-01-01", seed=11):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, periods=count)
    close = pd.Series(100 * np.exp(rng.normal(0.0004, 0.012, count).cumsum()), index)
    opened = close.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.004, count))
    return pd.DataFrame({"open": opened, "high": np.maximum(opened, close) * (1 + 0.01 * rng.random(count)),
                         "low": np.minimum(opened, close) * (1 - 0.01 * rng.random(count)), "close": close,
                         "volume": rng.integers(1000, 9000, count).astype(float)})


def flat_bars(close, index=None):
    close = pd.Series(np.asarray(close, dtype=float), index)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


@pytest.fixture(scope="module")
def prices():
    return make_prices(1200)


# --- Ortak -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_is_registered_and_translated(name):
    definition = registry.get(name)
    for language in ("en", "de"):
        exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert definition.title in exact


@pytest.mark.parametrize("name", sorted(OWN))
def test_new_indicator_is_computed_and_usable_in_a_formula(name, prices):
    result = registry.compute(name, prices)
    assert list(result.columns) == registry.get(name).outputs
    assert result.notna().any().all()
    if name != "emir_blogu":  # açık blok yoksa boştur
        assert np.isfinite(result.iloc[-1]).all()
    assert evaluate(f"{name}() > 0", prices).dtype == bool


@pytest.mark.parametrize("name", sorted(OWN))
def test_new_indicator_survives_short_flat_and_volumeless_data(name):
    index = pd.bdate_range("2024-01-01", periods=300)
    flat = pd.DataFrame(10.0, index=index, columns=["open", "high", "low", "close"]).assign(volume=0.0)
    for table in (flat, flat.iloc[:1]):
        result = registry.compute(name, table)
        assert len(result) == len(table)
        assert not np.isinf(result.to_numpy(dtype=float)).any()


# --- Fiyat seviyeleri (G-1690) -----------------------------------------------------------------------------

def test_divergence_is_marked_when_the_second_swing_is_confirmed():
    price = pd.Series([5.0, 3.0, 5.0, 6.0, 5.0, 2.0, 4.0, 6.0, 4.0, 3.0, 5.0])
    line = pd.Series([50.0, 20, 50, 60, 50, 30, 50, 60, 50, 25, 40])
    table = s.divergence(price, price, line, pivot=1)
    # dipler 1 (3; 20) → 5 (2; 30): fiyat aşağı, gösterge yukarı → olağan boğa, onay 6. mumda
    assert table["boga"].tolist() == [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]
    # 5 (2; 30) → 9 (3; 25): fiyat yukarı, gösterge aşağı → gizli boğa, onay 10. mumda
    assert table["gizli_boga"].tolist() == [0] * 10 + [1]
    mirror = s.divergence(-price, -price, -line, pivot=1)
    assert mirror["ayi"].tolist() == table["boga"].tolist()
    assert mirror["gizli_ayi"].tolist() == table["gizli_boga"].tolist()


def test_divergence_ignores_swings_too_far_apart_or_without_a_value():
    price = pd.Series([5.0, 3.0, 5.0, 6.0, 5.0, 2.0, 4.0])
    line = pd.Series([50.0, 20, 50, 60, 50, 30, 50])
    assert s.divergence(price, price, line, pivot=1, lookback=4)["boga"].sum() == 1
    assert s.divergence(price, price, line, pivot=1, lookback=3)["boga"].sum() == 0
    assert s.divergence(price, price, line.where(line != 20), pivot=1)["boga"].sum() == 0


def plain_profile(bars, rows=24):
    """Hacim profilinin düz yazılmış hali: grafikteki çizim aracıyla aynı kural (js/drawing-geometry.js)."""
    low, high = bars["low"].min(), bars["high"].max()
    step = (high - low) / rows
    volumes = [0.0] * rows
    for bar in bars.itertuples():
        span = bar.high - bar.low
        for i in range(rows):
            overlap = min(bar.high, low + (i + 1) * step) - max(bar.low, low + i * step)
            volumes[i] += bar.volume * max(overlap, 0) / span
    top = bottom = max(range(rows), key=lambda i: volumes[i])
    poc, held = low + (top + 0.5) * step, volumes[top]
    while held < 0.7 * sum(volumes):
        above = volumes[top + 1] if top + 1 < rows else -1
        below = volumes[bottom - 1] if bottom > 0 else -1
        if above >= below:
            top, held = top + 1, held + above
        else:
            bottom, held = bottom - 1, held + below
    return poc, low + (top + 1) * step, low + bottom * step


def test_volume_levels_match_a_plain_profile_of_the_same_bars(prices):
    table = registry.compute("hacim_seviyeleri", prices, window=60)
    assert table.iloc[:59].isna().all().all()
    for row in (59, 300, 777, 1199):
        assert table.iloc[row].tolist() == pytest.approx(plain_profile(prices.iloc[row - 59:row + 1]))


def test_volume_levels_put_a_single_price_bar_in_its_own_row():
    bars = pd.DataFrame({"high": [10.0, 34.0, 20.5], "low": [10.0, 34.0, 20.5], "volume": [1.0, 1.0, 8.0]})
    table = s.volume_levels(bars["high"], bars["low"], bars["volume"], window=3)
    assert table.iloc[2].tolist() == [20.5, 21.0, 20.0]  # 10–34, 24 satır, satır boyu 1
    assert s.volume_levels(bars["high"], bars["low"], bars["volume"] * 0, window=3).isna().all().all()


def test_vwap_bands_are_the_weighted_deviation_of_the_period(prices):
    table = registry.compute("vwap_bant", prices, period=2, k=2.0)
    pd.testing.assert_series_equal(table["vwap"], vwap(prices["high"], prices["low"], prices["close"], prices["volume"], 2),
                                   check_names=False)
    month = prices[(prices.index.year == 2016) & (prices.index.month == 5)]
    typical = (month["high"] + month["low"] + month["close"]) / 3
    mean = np.average(typical, weights=month["volume"])
    deviation = math.sqrt(np.average((typical - mean) ** 2, weights=month["volume"]))
    assert table.loc[month.index[-1]].tolist() == pytest.approx([mean, mean + 2 * deviation, mean - 2 * deviation])


def test_fibonacci_levels_follow_the_direction_of_the_last_swing():
    close = pd.Series([15.0, 10.0, 15.0, 20.0, 18.0, 12.0, 14.0])
    table = s.fibonacci(close, close, pivot=1)
    assert table.iloc[:4].isna().all().all()  # tepe 4. mumda onaylanır
    assert table.iloc[4].tolist() == pytest.approx([17.64, 16.18, 15.0, 13.82, 12.14])  # 10 → 20: tepeden geri
    assert table.iloc[6].tolist() == pytest.approx([13.888, 15.056, 16.0, 16.944, 18.288])  # 20 → 12: dipten geri


def test_camarilla_and_cpr_come_from_the_finished_week():
    index = pd.bdate_range("2024-01-01", periods=15)  # üç tam hafta
    base = pd.Series(np.arange(15.0) + 10, index)
    bars = pd.DataFrame({"open": base, "high": base, "low": base - 5, "close": base - 1, "volume": 1.0})
    camarilla = registry.compute("camarilla", bars)  # önceki hafta: 19, 10, 18
    assert camarilla.iloc[:10].isna().all().all()
    assert camarilla.iloc[-1].to_dict() == pytest.approx(
        {"r4": 18 + 9 * 0.55, "r3": 18 + 9 * 0.275, "s3": 18 - 9 * 0.275, "s4": 18 - 9 * 0.55})
    cpr = registry.compute("cpr", bars)
    assert cpr.iloc[-1].to_dict() == pytest.approx({"ust": 2 * 47 / 3 - 14.5, "pivot": 47 / 3, "alt": 14.5})
    assert (cpr["ust"].dropna() >= cpr["alt"].dropna()).all()


def test_liquidity_sweep_needs_a_wick_beyond_the_swing_and_a_close_back_inside():
    high = pd.Series([4.0, 6.0, 5.0, 6.5, 5.0, 7.0, 6.0, 5.0])
    low = pd.Series([3.0, 5.0, 4.0, 4.5, 4.0, 4.0, 5.0, 4.0])
    close = pd.Series([3.5, 5.5, 4.5, 5.0, 4.5, 6.8, 5.5, 4.5])
    table = s.liquidity_sweep(high, low, close, pivot=1)
    # tepe 6 (onay 2) · 3. mum 6,5'e değip 5'te kapanır: av · tepe 6,5 (onay 4) · 5. mum 6,8'de kapanır: kırılım, av değil
    assert table["ayi"].tolist() == [0, 0, 0, 1, 0, 0, 0, 0]
    assert s.liquidity_sweep(-low, -high, -close, pivot=1)["boga"].tolist() == table["ayi"].tolist()


def test_order_block_is_the_lowest_bar_before_the_break_until_it_fails():
    high = pd.Series([4.0, 6.0, 5.0, 4.5, 5.5, 7.0, 7.5, 5.0, 3.5])
    low = pd.Series([3.0, 5.0, 4.0, 3.5, 4.4, 5.6, 6.0, 4.0, 2.0])
    close = pd.Series([3.5, 5.5, 4.2, 4.0, 5.4, 6.8, 7.0, 4.2, 3.0])
    table = s.order_blocks(high, low, close, pivot=1)
    # tepe 6 (1. mum) 5. mumda aşılır: 1–5 arasındaki en düşük mum 3. (3,5–4,5). 8. mumda 3 < 3,5: geçersiz
    assert table["boga_alt"].iloc[5:8].tolist() == [3.5] * 3 and table["boga_ust"].iloc[5:8].tolist() == [4.5] * 3
    assert table["boga_alt"].iloc[:5].isna().all() and math.isnan(table["boga_alt"].iloc[8])
    mirror = s.order_blocks(-low, -high, -close, pivot=1)
    assert mirror["ayi_ust"].iloc[5:8].tolist() == [-3.5] * 3 and mirror["ayi_alt"].iloc[5:8].tolist() == [-4.5] * 3


def test_opening_gap_and_narrow_bars():
    bars = pd.DataFrame({"open": [10.0, 11.0, 10.0], "high": [12.0, 11.5, 13.0], "low": [9.0, 9.5, 9.0],
                         "close": [10.0, 10.0, 12.0], "volume": 1.0})
    assert registry.compute("bosluk", bars)["bosluk"].tolist()[1:] == pytest.approx([10.0, 0.0])
    table = registry.compute("dar_mum", bars)
    assert table["ic_mum"].tolist() == [0, 1, 0] and table["dis_mum"].tolist() == [0, 0, 1]
    spread = pd.Series([5.0, 4, 6, 3, 7, 5, 2.9, 2.9])
    assert s.narrow_bars(spread, spread * 0)["nr7"].tolist() == [0, 0, 0, 0, 0, 0, 1, 0]  # eşitlik sayılmaz


# --- Trend, momentum, takvim (G-1691) ----------------------------------------------------------------------

def test_halftrend_climbs_in_a_rise_and_turns_only_after_the_low_is_broken():
    close = pd.Series([10.0, 11, 12, 13, 14, 15, 14.8, 12, 10, 8, 6])
    line = s.halftrend(close + 0.5, close - 0.5, close, 2).tolist()
    rising, falling = line[2:6], line[8:]
    assert all(b >= a for a, b in zip(rising, rising[1:])) and rising[-1] < 15
    assert all(b <= a for a, b in zip(falling, falling[1:])) and falling[-1] > 6


def test_kdj_starts_at_fifty_and_moves_a_third_of_the_way(prices):
    table = registry.compute("kdj", prices)
    k = d = 50.0
    low, high = prices["low"].rolling(9).min(), prices["high"].rolling(9).max()
    for place in (100 * (prices["close"] - low) / (high - low)).dropna():
        k = (2 * k + place) / 3
        d = (2 * d + k) / 3
    assert table.iloc[-1].tolist() == pytest.approx([k, d, 3 * k - 2 * d])


def test_vidya_matches_a_plain_loop(prices):
    close, change = prices["close"].tolist(), prices["close"].diff().tolist()
    line = None
    for i in range(9, len(close)):
        recent = change[i - 8:i + 1]
        speed = abs(sum(recent)) / sum(abs(value) for value in recent)
        line = close[i - 1] if line is None else line
        line += 2 / 15 * speed * (close[i] - line)
    assert registry.compute("vidya", prices)["vidya"].iloc[-1] == pytest.approx(line)


def test_mama_reference_values():
    """Beklenen değerler TA-Lib 0.8.4 ile hesaplandı (MAMA, 0,5 / 0,05; orta fiyat)."""
    steps = np.arange(2000)
    middle = pd.Series(100 + 10 * np.sin(2 * np.pi * steps / 20) + 0.05 * steps)
    table = s.mama(middle, 0.5, 0.05)
    assert table.iloc[:32].isna().all().all()
    assert table.iloc[-1].tolist() == pytest.approx([195.33015690, 197.43798874], rel=1e-8)


def test_impulse_distance_streak_and_turnover():
    rising = pd.Series(np.r_[np.full(30, 100.0), 100 * 1.02 ** np.arange(1, 11)])
    assert s.impulse(rising).iloc[-10:].tolist()[:5] == [1] * 5 and s.impulse(rising).iloc[5] == 0
    assert s.impulse(-rising + 300).iloc[31] == -1
    bars = flat_bars([10.0, 10, 13, 12, 11, 11])
    assert registry.compute("ortalama_uzaklik", bars, window=2)["ortalama_uzaklik"].iloc[2] == pytest.approx(100 * (13 / 11.5 - 1))
    assert registry.compute("seri", bars)["seri"].tolist() == [0, 0, 1, -1, -2, 0]
    bars["volume"] = 2e6
    assert registry.compute("islem_tutari", bars, window=2)["islem_tutari"].iloc[2] == pytest.approx(23.0)  # milyon


def test_calendar_counts_trading_days_and_weekdays_left():
    index = pd.bdate_range("2024-01-15", "2024-03-08").drop(pd.Timestamp("2024-02-06"))
    table = registry.compute("takvim", flat_bars(np.ones(len(index)), index))
    assert table["ay_gunu"][:"2024-01-31"].isna().all()  # ilk ay yarım olabilir
    assert table.loc["2024-02-01"].to_dict() == {"gun": 4, "ay": 2, "ay_gunu": 1, "kalan": 20}
    assert table.loc["2024-02-07", "ay_gunu"] == 4  # 6 Şubat'ta mum yok
    assert table.loc["2024-02-29", "kalan"] == 0
    hours = pd.date_range("2024-01-31", "2024-02-02 23:00", freq="h", tz="Europe/Berlin")
    hourly = registry.compute("takvim", flat_bars(np.ones(len(hours)), hours))
    assert hourly["ay_gunu"].iloc[-24:].tolist() == [2] * 24


def test_calendar_on_a_higher_timeframe_still_means_today(prices):
    pd.testing.assert_frame_equal(higher_indicator(prices, "1w", "takvim"), registry.compute("takvim", prices))


# --- Piyasanın geneli (G-1692) -----------------------------------------------------------------------------

DAYS = pd.bdate_range("2020-01-01", periods=300)
SYMBOLS = ("^VIX", "^VIX3M", "^MOVE", "HYG", "IEF", "HG=F", "GC=F", "DX-Y.NYB")


@pytest.fixture(scope="module")
def market():
    return {ticker: make_prices(300, "2020-01-01", seed) for seed, ticker in enumerate(SYMBOLS)}


def compute_for(symbol, name, market, **params):
    stock = make_prices(300, "2020-01-01", 77)
    stock.attrs.update(symbol=symbol, timeframe="1d")
    with relative.use_loader(lambda ticker, tf: market[ticker]):
        return registry.compute(name, stock, **params)[name]


def over_average(ratio, window=50):
    return 100 * (ratio / ratio.rolling(window).mean() - 1)


def test_market_series_use_only_closes_known_at_the_us_close(market):
    close = {ticker: frame["close"] for ticker, frame in market.items()}
    # Chicago (VIX) ile borsadan sonra kapananlar (MOVE, vadeli, dolar endeksi) bir önceki günden; fonlar aynı günden
    assert compute_for("AAPL", "vix_vade", market).iloc[100] == pytest.approx(close["^VIX"].iloc[99] / close["^VIX3M"].iloc[99])
    assert compute_for("AAPL", "move_endeksi", market).iloc[100] == close["^MOVE"].iloc[99]
    assert compute_for("AAPL", "dolar_endeksi", market).iloc[100] == close["DX-Y.NYB"].iloc[99]
    copper = over_average(close["HG=F"] / close["GC=F"])
    assert compute_for("AAPL", "bakir_altin", market).iloc[100] == pytest.approx(copper.iloc[99])
    credit = over_average(close["HYG"] / close["IEF"])
    assert compute_for("AAPL", "kredi_istahi", market).iloc[100] == pytest.approx(credit.iloc[100])
    assert compute_for("SAP.DE", "kredi_istahi", market, window=20).iloc[100] == pytest.approx(
        over_average(close["HYG"] / close["IEF"], 20).iloc[99])


@pytest.mark.parametrize("name", sorted(MARKET))
def test_market_series_work_in_a_strategy_and_fail_loudly_without_data(name, market):
    stock = make_prices(300, "2020-01-01", 77)
    code = f'@strateji(ad="x")\ndef x(f, g, p):\n    r = g.{name}()\n    return r > r.shift(5), r < r.shift(5)\n'
    result = run_strategy_code(code, stock, symbol="AAPL", read_daily=market.__getitem__)
    assert (result["positions"] != 0).any() and result["lookahead"] == []
    stock.attrs.update(symbol="AAPL", timeframe="1d")
    with relative.use_loader(lambda ticker, tf: None), pytest.raises(ValueError, match="okunamadı"):
        registry.compute(name, stock)


def test_alarm_waits_for_yesterdays_late_close(market):
    stock = make_prices(300, "2020-01-01", 77)
    stock.attrs.update(symbol="AAPL", timeframe="1d")
    with relative.use_loader(companions.AlarmLoader(lambda ticker: market[ticker].iloc[:-1])):
        assert registry.compute("dolar_endeksi", stock)["dolar_endeksi"].iloc[-1] == market["DX-Y.NYB"]["close"].iloc[-2]
    with relative.use_loader(companions.AlarmLoader(lambda ticker: market[ticker].iloc[:-2])), \
            pytest.raises(ValueError, match="henüz gelmedi"):
        registry.compute("dolar_endeksi", stock)
