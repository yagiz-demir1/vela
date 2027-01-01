"""25.12 (Yağız, G-1580…G-1582): altıncı gösterge paketi (25 gösterge).

Beklenen değerler elle bulunan örnekle ya da formülün düz yazılmış hesabıyla karşılaştırılır. Geleceğe bakmama testi
(test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar; mevsimsellik 5 yıl istediği için burada ayrıca
uzun veriyle denenir.
"""

import json
import math

import numpy as np
import pandas as pd
import pytest

from vela.indicators import registry
from vela.indicators import yapi as y
from vela.indicators.atr import atr
from vela.indicators.formula import evaluate
from vela.indicators.rsi import rsi
from vela.indicators.timeframe import higher_indicator
from vela.web.app import STATIC_DIR

STRUCTURE = {"ibs", "onceki_donem", "deger_boslugu", "piyasa_yapisi", "td_sayim", "ayi_mum", "heikin_ashi"}
TREND = {"clenow", "r_kare", "momentum_12_1", "trend_sablonu", "super_smoother", "chande_kroll", "qqe", "laguerre_rsi",
         "dpo", "bop"}
RISK = {"wvf", "oynaklik_yuzdelik", "sharpe_kayan", "mevsimsellik", "pvo", "nvi", "pvi", "hacim_orani"}
NEW = STRUCTURE | TREND | RISK


def make_prices(count, start="2015-01-01", seed=11):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, periods=count)
    close = pd.Series(100 * np.exp(rng.normal(0.0004, 0.012, count).cumsum()), index)
    opened = close.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.004, count))
    return pd.DataFrame({"open": opened, "high": np.maximum(opened, close) * (1 + 0.01 * rng.random(count)),
                         "low": np.minimum(opened, close) * (1 - 0.01 * rng.random(count)), "close": close,
                         "volume": rng.integers(1000, 9000, count).astype(float)})


@pytest.fixture(scope="module")
def prices():
    return make_prices(2000)


def plain_ema(values, window):
    out, last = [], None
    for value in values:
        if value == value:
            last = value if last is None else last + 2 / (window + 1) * (value - last)
        out.append(math.nan if last is None else last)
    return out


# --- Ortak -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_is_computed_translated_and_usable_in_a_formula(name, prices):
    definition = registry.get(name)
    result = registry.compute(name, prices)
    assert list(result.columns) == definition.outputs
    if name != "deger_boslugu":  # açık boşluk yoksa boştur
        assert np.isfinite(result.iloc[-1]).all()
    assert result.notna().any().all()
    for language in ("en", "de"):
        exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert definition.title in exact
    assert evaluate(f"{name}() > 0", prices).dtype == bool


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_survives_short_flat_and_volumeless_data(name):
    index = pd.bdate_range("2024-01-01", periods=300)
    flat = pd.DataFrame(10.0, index=index, columns=["open", "high", "low", "close"]).assign(volume=0.0)
    for table in (flat, flat.iloc[:1]):
        result = registry.compute(name, table)
        assert len(result) == len(table)
        assert not np.isinf(result.to_numpy(dtype=float)).any()


# --- Fiyat yapısı (G-1580) ---------------------------------------------------------------------------------

def test_ibs_is_the_place_of_the_close_in_the_day():
    result = y.ibs(pd.Series([12.0, 5.0]), pd.Series([8.0, 5.0]), pd.Series([9.0, 5.0]))
    assert result.tolist() == [0.25, 0.5]  # (9 − 8) / 4; aralık yoksa orta


def test_previous_period_levels_change_only_when_the_week_ends():
    index = pd.bdate_range("2024-01-01", periods=15)  # üç tam hafta
    high = pd.Series(np.arange(15.0) + 10, index)
    table = registry.compute("onceki_donem", pd.DataFrame(
        {"open": high, "high": high, "low": high - 5, "close": high - 1, "volume": 1.0}), period=1)
    assert table.iloc[:10].isna().all().all()  # ilk hafta yarım olabilir: kullanılmaz
    assert (table["yuksek"].iloc[10:] == 19).all() and (table["dusuk"].iloc[10:] == 10).all()
    assert (table["kapanis"].iloc[10:] == 18).all()


def test_fair_value_gap_stays_until_price_fills_it():
    high = pd.Series([10.0, 12.0, 14.0, 15.0, 14.0, 12.0])
    low = pd.Series([9.0, 9.5, 11.0, 12.0, 10.5, 9.8])
    table = y.fair_value_gap(high, low)
    # 3. mumun dibi (11) 1. mumun tepesinin (10) üstünde: 10–11 boşluğu. 4. mumda 12 = 12, yeni boşluk yok.
    assert table["boga_alt"].tolist()[2:5] == [10, 10, 10] and table["boga_ust"].tolist()[2:5] == [11, 11, 11]
    assert table["boga_alt"].iloc[:2].isna().all() and math.isnan(table["boga_alt"].iloc[5])  # 9,8 ≤ 10: doldu
    mirror = y.fair_value_gap(-low, -high)
    assert mirror["ayi_ust"].tolist()[2:5] == [-10, -10, -10] and mirror["ayi_alt"].tolist()[2:5] == [-11, -11, -11]


def test_older_open_gap_returns_when_the_newer_one_is_filled():
    high = pd.Series([10.0, 12.0, 14.0, 16.0, 18.0, 17.0])
    low = pd.Series([9.0, 9.5, 11.0, 13.0, 15.0, 11.5])
    table = y.fair_value_gap(high, low)
    assert table["boga_alt"].tolist()[2:] == [10, 12, 14, 10]  # son mum 14 ve 12'yi doldurdu, 10'u doldurmadı


def test_market_structure_marks_break_and_change_of_character():
    #                 tepe 5 (2), onay 3. mumda ·  dip 2 (4), onay 5'te · 6: 6 > 5 yukarı · tepe 6, onay 7 · 9: 1 < 2 aşağı
    close = pd.Series([3.0, 4.0, 5.0, 3.0, 2.0, 4.0, 6.0, 4.0, 3.0, 1.0, 0.5])
    table = y.market_structure(close, close, close, 1)
    assert table["yapi"].tolist() == [0, 0, 0, 0, 0, 0, 1, 1, 1, -1, -1]
    assert table["kirilim"].tolist() == [0, 0, 0, 0, 0, 0, 1, 0, 0, -2, 0]  # ilk kırılım 1, dönüş −2; seviye bir kez kırılır


def test_new_swing_at_an_already_broken_price_can_break_again():
    # 5 kırılır (6) · tepe 7 onaylanır, kırılmaz · 3 kırılır: dönüş · yeni tepe yine 5 · 5,5: kırılım
    close = pd.Series([3.0, 5.0, 3.0, 6.0, 7.0, 4.0, 2.0, 5.0, 4.0, 5.5])
    table = y.market_structure(close, close, close, 1)
    assert table["kirilim"].tolist() == [0, 0, 0, 1, 0, 0, -2, 0, 0, 2]


def test_td_setup_counts_to_nine_and_waits_for_a_flip():
    close = pd.Series([10.0] * 4 + [11.0 + i for i in range(12)] + [5.0, 4.0])
    table = y.td_setup(close)
    assert table["yukselis"].tolist() == [0] * 4 + list(range(1, 10)) + [0] * 5
    assert table["dusus"].tolist() == [0] * 16 + [1, 2]


def test_bearish_candles_by_hand():
    def last(rows):
        base = [(90 + i, 91.2 + i, 89.8 + i, 91 + i) for i in range(10)]
        table = pd.DataFrame(base + rows, columns=["open", "high", "low", "close"])
        found = y.bear_candles(table["open"], table["high"], table["low"], table["close"]).iloc[-1]
        assert found["toplam"] == found.drop("toplam").sum()
        return {name for name, value in found.drop("toplam").items() if value}

    assert last([(100, 102.2, 99.8, 102), (102.5, 102.6, 98, 98.5)]) == {"yutan_ayi"}
    assert last([(100, 104.2, 99.8, 104), (103, 103.2, 101.8, 102)]) == {"harami_ayi"}
    assert last([(100, 101, 99, 100.5), (101, 105, 99.9, 100)]) == {"kayan_yildiz"}
    assert last([(100, 104.2, 99.8, 104), (104.5, 105, 104.2, 104.8), (104, 104.1, 100.5, 101)]) == {"aksam_yildizi"}
    assert last([(110, 110.2, 106.9, 107), (109, 109.1, 104.9, 105), (107, 107.1, 102.9, 103)]) == {"uc_karga"}


def test_heikin_ashi_by_hand():
    frame = pd.DataFrame({"open": [10.0, 12.0], "high": [14.0, 16.0], "low": [8.0, 10.0], "close": [12.0, 14.0]})
    table = registry.compute("heikin_ashi", frame)
    assert table["kapanis"].tolist() == [11.0, 13.0]
    assert table["acilis"].tolist() == [11.0, 11.0]  # (10+12)/2; sonra (11+11)/2


# --- Trend ve momentum (G-1581) ----------------------------------------------------------------------------

def test_clenow_score_and_r_squared(prices):
    logs = np.log(prices["close"].to_numpy()[-90:])
    slope, _ = np.polyfit(np.arange(90), logs, 1)
    r2 = np.corrcoef(np.arange(90), logs)[0, 1] ** 2
    assert registry.compute("clenow", prices)["clenow"].iloc[-1] == pytest.approx(
        100 * (math.exp(slope * 252) - 1) * r2)
    raw = np.corrcoef(np.arange(50), prices["close"].to_numpy()[-50:])[0, 1] ** 2
    assert registry.compute("r_kare", prices)["r_kare"].iloc[-1] == pytest.approx(raw)


def test_momentum_skips_the_last_month(prices):
    close = prices["close"].to_numpy()
    assert registry.compute("momentum_12_1", prices)["momentum_12_1"].iloc[-1] == pytest.approx(
        100 * (close[-22] / close[-253] - 1))
    with pytest.raises(ValueError, match="küçük"):
        registry.compute("momentum_12_1", prices, long=20, short=20)


@pytest.mark.parametrize(("rule", "year", "month"), [("W-FRI", 52, 4), ("ME", 12, 1)])
def test_year_long_windows_follow_the_candle_length(prices, rule, year, month):
    """G-2270: 12-1 momentum haftalık mumda 52 ve 4, aylıkta 12 ve 1 mumdur; 252 hafta değil."""
    close = prices["close"].resample(rule).last()
    longer = pd.Series(np.tile(close.to_numpy(), 4), pd.date_range("2000-01-31", periods=4 * len(close), freq=rule))
    frame = pd.DataFrame({name: longer for name in ("open", "high", "low", "close")})
    values = registry.compute("momentum_12_1", frame)["momentum_12_1"]
    pd.testing.assert_series_equal(values, 100 * (longer.shift(month) / longer.shift(year) - 1), check_names=False)
    chosen = registry.compute("momentum_12_1", frame, long=30, short=5)["momentum_12_1"]  # elle yazılan uzunluk mum sayısıdır
    pd.testing.assert_series_equal(chosen, 100 * (longer.shift(5) / longer.shift(30) - 1), check_names=False)


def test_gap_in_the_first_bars_does_not_stop_a_valid_daily_length():
    """İlk iki mumun arası bir ay: o mumlar aylık sanılır ve 12 aya 20 ay sığmaz; günlük 252 ve 20 yine hesaplanır."""
    days = pd.bdate_range("2020-02-06", periods=300).insert(0, pd.Timestamp("2020-01-02"))
    close = pd.Series(np.geomspace(100, 200, 301), days)
    found = y.skip_momentum(close, short=20)
    assert found.iloc[-1] == pytest.approx(100 * (close.iloc[-21] / close.iloc[-253] - 1)) and found.iloc[:3].isna().all()
    with pytest.raises(ValueError):
        y.skip_momentum(close, short=300)


def test_weekly_trend_template_uses_ten_thirty_forty_weeks():
    """Yıl 252 değil 52 haftada dolar."""
    weeks = pd.date_range("2015-01-02", periods=150, freq="W-FRI")
    rising = pd.Series(np.geomspace(100, 800, 150), weeks)
    up = registry.compute("trend_sablonu", pd.DataFrame({name: rising for name in ("open", "high", "low", "close")}))["trend_sablonu"]
    assert up.iloc[:51].isna().all() and up.iloc[51:].notna().all() and up.iloc[-1] == 7


def test_hourly_momentum_counts_trading_days():
    days = pd.bdate_range("2020-01-01", periods=300)
    index = pd.DatetimeIndex([day + pd.Timedelta(hours=hour) for day in days for hour in range(9, 16)])
    close = pd.Series(np.linspace(100, 300, len(index)), index)
    frame = pd.DataFrame({name: close for name in ("open", "high", "low", "close")})
    values = registry.compute("momentum_12_1", frame)["momentum_12_1"]
    assert values.iloc[-1] == pytest.approx(100 * (close.iloc[-1 - 21 * 7] / close.iloc[-1 - 252 * 7] - 1))
    early = registry.compute("momentum_12_1", frame.iloc[:-10])["momentum_12_1"]
    pd.testing.assert_series_equal(early, values.iloc[:-10])  # geleceğe bakmaz


def test_trend_template_counts_conditions():
    index = pd.bdate_range("2020-01-01", periods=400)
    rising = pd.Series(np.linspace(100, 300, 400), index)
    up = y.trend_template(rising, rising, rising)
    assert up.iloc[:251].isna().all() and up.iloc[-1] == 7
    falling = rising.iloc[::-1].set_axis(index)
    assert y.trend_template(falling, falling, falling).iloc[-1] == 0


def test_super_smoother_matches_the_plain_loop(prices):
    values = prices["close"].tolist()
    a = math.exp(-math.sqrt(2) * math.pi / 10)
    c2, c3 = 2 * a * math.cos(math.sqrt(2) * math.pi / 10), -a * a
    out = values[:2]
    for i in range(2, len(values)):
        out.append((1 - c2 - c3) * (values[i] + values[i - 1]) / 2 + c2 * out[-1] + c3 * out[-2])
    assert registry.compute("super_smoother", prices)["super_smoother"].iloc[-1] == pytest.approx(out[-1])


def test_chande_kroll_stop(prices):
    high, low = prices["high"], prices["low"]
    width = atr(high, low, prices["close"], 10)
    ends = range(len(prices) - 9, len(prices))
    long = max(high.iloc[i - 9:i + 1].max() - width.iloc[i] for i in ends)
    short = min(low.iloc[i - 9:i + 1].min() + width.iloc[i] for i in ends)
    assert registry.compute("chande_kroll", prices).iloc[-1].tolist() == pytest.approx([long, short])


def test_qqe_matches_the_plain_loop(prices):
    line = plain_ema(rsi(prices["close"], 14), 5)
    move = [abs(b - a) for a, b in zip([math.nan] + line, line)]
    width = [4.238 * w for w in plain_ema(plain_ema(move, 27), 27)]
    start = next(i for i, w in enumerate(width) if w == w)
    lower, upper, trend = line[start] - width[start], line[start] + width[start], 1
    for i in range(start + 1, len(line)):
        before, now = line[i - 1], line[i]
        new_lower = max(lower, now - width[i]) if before > lower and now > lower else now - width[i]
        new_upper = min(upper, now + width[i]) if before < upper and now < upper else now + width[i]
        trend = 1 if now > upper else -1 if now < lower else trend
        lower, upper = new_lower, new_upper
    table = registry.compute("qqe", prices)
    assert table.iloc[-1].tolist() == pytest.approx([line[-1], lower if trend == 1 else upper])


def test_laguerre_rsi_matches_the_plain_loop(prices):
    g, l0 = 0.5, prices["close"].iloc[0]
    l1 = l2 = l3 = l0
    for price in prices["close"].iloc[1:]:
        n0 = (1 - g) * price + g * l0
        n1 = -g * n0 + l0 + g * l1
        n2 = -g * n1 + l1 + g * l2
        n3 = -g * n2 + l2 + g * l3
        l0, l1, l2, l3 = n0, n1, n2, n3
    steps = [l0 - l1, l1 - l2, l2 - l3]
    expected = 100 * sum(s for s in steps if s > 0) / sum(abs(s) for s in steps)
    assert registry.compute("laguerre_rsi", prices)["laguerre_rsi"].iloc[-1] == pytest.approx(expected)


def test_dpo_and_balance_of_power(prices):
    close = prices["close"]
    assert registry.compute("dpo", prices)["dpo"].iloc[-1] == pytest.approx(close.iloc[-12] - close.iloc[-20:].mean())
    tail = prices.iloc[-14:]
    assert registry.compute("bop", prices)["bop"].iloc[-1] == pytest.approx(
        ((tail["close"] - tail["open"]) / (tail["high"] - tail["low"])).mean())


# --- Oynaklık, hacim, mevsim (G-1582) ----------------------------------------------------------------------

def test_vix_fix_and_its_band(prices):
    close, low = prices["close"], prices["low"]
    raw = [100 * (close.iloc[i - 21:i + 1].max() - low.iloc[i]) / close.iloc[i - 21:i + 1].max()
           for i in range(len(prices) - 20, len(prices))]
    assert registry.compute("wvf", prices).iloc[-1].tolist() == pytest.approx([raw[-1], np.mean(raw) + 2 * np.std(raw)])


def test_volatility_percentile_and_rolling_sharpe(prices):
    volatility = registry.compute("hv", prices)["hv"].iloc[-252:]
    expected = 100 * (volatility.iloc[:-1] < volatility.iloc[-1]).sum() / 251
    assert registry.compute("oynaklik_yuzdelik", prices)["oynaklik_yuzdelik"].iloc[-1] == pytest.approx(expected)
    returns = prices["close"].pct_change().iloc[-126:]
    assert registry.compute("sharpe_kayan", prices)["sharpe_kayan"].iloc[-1] == pytest.approx(
        returns.mean() / returns.std() * math.sqrt(252))


def test_volume_oscillator_and_volume_ratio(prices):
    volume = prices["volume"].tolist()
    slow = plain_ema(volume, 26)
    line = [100 * (a - b) / b for a, b in zip(plain_ema(volume, 12), slow)]
    signal = plain_ema(line, 9)[-1]
    assert registry.compute("pvo", prices).iloc[-1].tolist() == pytest.approx([line[-1], signal, line[-1] - signal])
    close, amount = pd.Series([10.0, 11.0, 10.0, 12.0]), pd.Series([5.0, 30.0, 20.0, 10.0])
    assert y.volume_ratio(close, amount, 3).iloc[-1] == pytest.approx(40 / 20)


def test_negative_and_positive_volume_index():
    close, volume = pd.Series([10.0, 11.0, 12.1, 6.05]), pd.Series([100.0, 50.0, 80.0, 70.0])
    assert y.volume_index(close, volume, False).tolist() == pytest.approx([1000, 1100, 1100, 550])  # hacim azalan günler
    assert y.volume_index(close, volume, True).tolist() == pytest.approx([1000, 1000, 1100, 1100])
    assert y.volume_index(close, volume * 0, True).isna().all()  # hacmi olmayan sembol


def test_seasonality_uses_only_earlier_years():
    index = pd.bdate_range("2010-01-01", "2017-01-31")
    close = pd.Series(100.0, index)
    for year, jump in zip(range(2011, 2018), (1, 2, 3, 4, 5, 6, 50)):  # her ocak ayının getirisi %
        close[index >= f"{year}-01-15"] *= 1 + jump / 100
    result = y.seasonality(close, 20)
    january = result[(index.year == 2017) & (index.month == 1)]
    assert january.tolist() == pytest.approx([3.5] * len(january))  # 2011–2016; 2017'nin %50'si girmez
    assert result[(index.year == 2015) & (index.month == 1)].isna().all()  # 2015'te 4 geçmiş ocak var: 5'ten az
    assert y.seasonality(close, 5).iloc[-1] == pytest.approx(4.0)  # son 5 yıl: 2–6
    assert result[(index.year == 2016) & (index.month == 6)].tolist() == pytest.approx([0.0] * 22)


def test_seasonality_from_monthly_bars_is_still_about_the_current_month(prices):
    """Aylık kaynak bir önceki ayın mumunu gösterir; mevsimsellik o ayın değil, içinde bulunulan ayın değeridir."""
    daily = registry.compute("mevsimsellik", prices)
    for timeframe in ("1w", "1mo"):
        pd.testing.assert_frame_equal(higher_indicator(prices, timeframe, "mevsimsellik"), daily)


@pytest.mark.parametrize("cut", [1400, 1711, 1999])
def test_seasonality_does_not_look_ahead(prices, cut):
    whole = y.seasonality(prices["close"])
    assert whole.iloc[:cut].notna().any()
    pd.testing.assert_series_equal(y.seasonality(prices["close"].iloc[:cut]), whole.iloc[:cut], check_exact=True,
                                   check_freq=False)
