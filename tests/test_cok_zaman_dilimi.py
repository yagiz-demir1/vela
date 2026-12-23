"""Çoklu zaman dilimi (08.12, Yağız): günlük grafikte ve stratejide haftalık / aylık değerler.

Kural: bir haftanın (ayın) değeri ancak o hafta (ay) takvimde bittikten sonraki ilk günden itibaren kullanılır.
Böylece kesilmiş veriyle hesap, tam veriyle hesabın aynı günlerdeki değerini verir (geleceğe bakmaz).
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.indicators.builtin  # noqa: F401  (gösterge kaydını doldurur)
from vela.data.fundamentals_pit import RATIOS
from vela.indicators import registry
from vela.indicators.timeframe import higher_bars, higher_indicator, higher_prices, is_higher
from vela.strategies import rule_code
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import check_code
from vela.web.app import create_app


def daily(n=300, start="2024-01-01", seed=1):
    """İş günü fiyatları (rastgele yürüyüş)."""
    index = pd.bdate_range(start, periods=n, name="date")
    rng = np.random.default_rng(seed)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=index)
    return pd.DataFrame({"open": close * 0.999, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": rng.integers(1000, 2000, n).astype(float)})


def three_weeks():
    """2024-01-01 pazartesi … 2024-01-19 cuma: 15 iş günü, kapanış 1, 2, …, 15."""
    index = pd.bdate_range("2024-01-01", periods=15, name="date")
    close = pd.Series(np.arange(1.0, 16.0), index=index)
    return pd.DataFrame({"open": close, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1.0})


# --- Motor -------------------------------------------------------------------------------------------

def test_every_financial_ratio_is_carried_to_weekly_and_monthly_bars():
    """G-1013: liste elle yazılıydı; sonradan eklenen oranlar (ROA, Piotroski …) haftalıkta hep boştu."""
    prices = daily(60)
    for name in RATIOS:
        prices[f"fin_{name}"] = np.arange(60.0)
    for timeframe in ("1w", "1mo"):
        bars = higher_bars(prices, timeframe)
        assert all(bars[f"fin_{name}"].iloc[-1] == 59 for name in RATIOS), timeframe


def test_weekly_close_is_known_only_from_the_next_week():
    prices = three_weeks()
    weekly = higher_prices(prices, "1w")
    assert weekly.index.equals(prices.index)
    assert weekly["close"].iloc[:5].isna().all()          # 1. hafta: henüz biten hafta yok
    assert (weekly["close"].iloc[5:10] == 5.0).all()      # 2. hafta: 1. haftanın kapanışı (cuma = 5)
    assert (weekly["close"].iloc[10:15] == 10.0).all()    # 3. hafta: 2. haftanın kapanışı
    assert (weekly["high"].iloc[5:10] == 5.5).all() and (weekly["low"].iloc[5:10] == 0.5).all()
    assert (weekly["volume"].iloc[5:10] == 5.0).all()


def test_week_ending_on_a_holiday_is_still_used_from_monday():
    prices = three_weeks().drop(pd.Timestamp("2024-01-12"))  # 2. haftanın cuması tatil
    weekly = higher_prices(prices, "1w")
    assert weekly.loc["2024-01-11", "close"] == 5.0       # perşembe: hafta bitmedi, önceki hafta
    assert weekly.loc["2024-01-15", "close"] == 9.0       # pazartesi: 2. haftanın son günü perşembe (9)


def test_monthly_values_come_from_the_previous_month():
    prices = daily(80, start="2024-01-01")
    monthly = higher_prices(prices, "1mo")
    assert monthly.loc["2024-01-31"].isna().all()
    january_close = prices.loc["2024-01", "close"].iloc[-1]
    assert monthly.loc["2024-02-01", "close"] == january_close
    assert (monthly.loc["2024-02", "close"] == january_close).all()


def test_higher_bars_are_the_calendar_periods():
    bars = higher_bars(three_weeks(), "1w")
    assert list(bars["close"]) == [5.0, 10.0, 15.0]
    assert list(bars["open"]) == [1.0, 6.0, 11.0]


@pytest.mark.parametrize("timeframe", ["1w", "1mo"])
@pytest.mark.parametrize(("name", "params"), [("sma", {"window": 3}), ("rsi", {"window": 5}), ("macd", {})])
def test_truncated_data_gives_the_same_values(timeframe, name, params):
    """Geleceğe bakmama: her kesimde değerler tam verideki aynı günlerin değerleriyle aynı."""
    prices = daily(400)
    full = higher_indicator(prices, timeframe, name, **params)
    assert list(full.columns) == registry.get(name).outputs
    assert full.notna().any().all()
    for cut in (37, 101, 102, 103, 104, 105, 250, 399):
        part = higher_indicator(prices.iloc[:cut], timeframe, name, **params)
        pd.testing.assert_frame_equal(part, full.iloc[:cut])


def test_weekly_sma_matches_sma_of_weekly_closes():
    prices = daily(200)
    weekly_closes = higher_bars(prices, "1w")["close"]
    expected = weekly_closes.rolling(4).mean()
    aligned = higher_indicator(prices, "1w", "sma", window=4)["sma"]
    day = pd.Timestamp("2024-06-05")  # çarşamba: değer önceki haftanın (31.05'te biten) ortalaması
    assert aligned.loc[day] == pytest.approx(expected.loc[pd.Timestamp("2024-06-02")])


def test_is_higher():
    assert is_higher("1w", "1d") and is_higher("1mo", "1d") and is_higher("1mo", "1w") and is_higher("1w", "4h")
    assert not is_higher("1w", "1w") and not is_higher("1w", "1mo") and not is_higher("1d", "1d")
    with pytest.raises(ValueError):
        higher_prices(daily(20), "1d")


def test_intraday_bars_use_their_own_calendar_day():
    index = pd.date_range("2026-11-02 10:00", periods=24 * 10, freq="h", tz="Europe/Istanbul", name="date")
    index = index[(index.hour >= 10) & (index.hour < 18) & (index.dayofweek < 5)]
    close = pd.Series(np.arange(1.0, len(index) + 1), index=index)
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
    weekly = higher_prices(prices, "1w")
    friday = weekly.loc["2026-11-06"]
    monday = weekly.loc["2026-11-09"]
    assert friday["close"].isna().all()
    assert (monday["close"] == prices.loc["2026-11-06", "close"].iloc[-1]).all()


# --- Strateji kodu ------------------------------------------------------------------------------------

WEEKLY_CODE = '''
@strateji(ad="Haftalık trend", parametreler={"hizli": 10, "haftalik": 10})
def strategy(f, g, p):
    trend = f.haftalik.close > g.haftalik.sma(p.haftalik)
    return (g.sma(p.hizli) > g.sma(30)) & trend, ~trend | (g.sma(p.hizli) < g.sma(30))
'''


def test_strategy_code_can_use_weekly_and_monthly_values():
    check_code(WEEKLY_CODE)
    strategy = compile_strategy(WEEKLY_CODE)
    prices = daily(400)
    entry, exit_ = strategy.signals(prices)
    assert entry.any() and exit_.any()
    expected = higher_indicator(prices, "1w", "sma", window=10)["sma"]
    seen = {}

    def spy(f, g, p):
        seen["weekly"] = g.haftalik.sma(10)
        seen["monthly"] = g.aylik.macd()
        seen["close"] = f.aylik.close
        return f.close > 0, f.close < 0

    strategy.func = spy
    strategy.signals(prices)
    pd.testing.assert_series_equal(seen["weekly"], expected, check_names=False)
    assert list(seen["monthly"].columns) == ["macd", "signal", "hist"]
    pd.testing.assert_series_equal(seen["close"], higher_prices(prices, "1mo")["close"], check_names=False)


def test_weekly_strategy_passes_the_lookahead_check():
    strategy = compile_strategy(WEEKLY_CODE)
    assert lookahead_dates(strategy, daily(400)) == []


def test_a_weekly_value_without_delay_would_be_caught():
    """Karşı örnek: haftanın kapanışını aynı haftanın günlerine yazan kod denetime takılır."""
    code = '''
@strateji(ad="Geleceğe bakan", parametreler={})
def strategy(f, g, p):
    week = f.close.groupby(f.close.index.to_period("W")).transform("last")
    return f.close < week, f.close > week
'''
    assert lookahead_dates(compile_strategy(code), daily(400)) != []


# --- Kural kurucu ------------------------------------------------------------------------------------

def ind(name, column=None, timeframe=None, **params):
    spec = {"name": name, "params": params, "column": column}
    if timeframe:
        spec["timeframe"] = timeframe
    return spec


def rule(left, op, right):
    return {"left": left, "op": op, "right": right}


def test_rule_builder_writes_weekly_and_monthly_parts():
    entry = [rule(ind("close", timeframe="1w"), ">", ind("sma", timeframe="1w", window=10)),
             rule(ind("sma", window=10), "crosses_above", ind("sma", window=30))]
    exit_ = [rule(ind("rsi", timeframe="1mo", window=14), ">", 70)]
    code = rule_code.rules_to_code("Haftalık filtre", entry, exit_)
    assert "f.haftalik.close" in code
    assert "g.haftalik.sma(window=p.haftalik_sma_window)" in code
    assert "g.sma(window=p.sma_window)" in code
    assert "g.aylik.rsi(window=p.aylik_rsi_window)" in code
    assert "haftalık" in code.splitlines()[1]  # okunur açıklama
    check_code(code)
    strategy = compile_strategy(code)
    assert strategy.params["haftalik_sma_window"] == 10 and strategy.params["sma_window"] == 10
    prices = daily(400)
    entry_signal, exit_signal = strategy.signals(prices)
    weekly_up = higher_prices(prices, "1w")["close"] > higher_indicator(prices, "1w", "sma", window=10)["sma"]
    assert not (entry_signal & ~weekly_up).any()  # giriş sadece haftalık trend yukarıyken
    assert lookahead_dates(strategy, prices) == []


def test_rule_builder_rejects_unknown_timeframes():
    with pytest.raises(ValueError, match="zaman dilimi"):
        rule_code.rules_to_code("x", [rule(ind("sma", timeframe="1d", window=5), ">", 1)],
                                [rule(ind("sma", window=5), "<", 1)])


# --- Web: grafikte haftalık gösterge ve kural kurucu ucu -----------------------------------------------

@pytest.fixture
def client(tmp_path):
    prices = daily(300)
    return TestClient(create_app(source=lambda ticker, start, end: prices, store_root=tmp_path / "depo"))


def test_indicator_api_returns_weekly_values_on_daily_bars(client):
    plain = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "window": 4}).json()
    body = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "window": 4,
                                                "source_timeframe": "1w"})
    assert body.status_code == 200
    data = body.json()
    assert data["source_timeframe"] == "1w" and plain["source_timeframe"] is None
    candles = client.get("/api/candles", params={"symbol": "AAPL"}).json()["candles"]
    points = data["series"][0]["points"]
    assert {p["time"] for p in points} <= {c["time"] for c in candles}
    assert len(points) > len(candles) - 30  # her güne bir değer (ilk 4 hafta + 1 gün hariç)
    values = [p["value"] for p in points]
    assert len(set(values)) < len(values) / 3  # hafta boyunca aynı değer
    assert values != [p["value"] for p in plain["series"][0]["points"]][-len(values):]


def test_indicator_api_ignores_a_source_that_is_not_higher(client):
    plain = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "timeframe": "1w"}).json()
    same = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "timeframe": "1w",
                                                "source_timeframe": "1w"}).json()
    assert same["series"] == plain["series"] and same["source_timeframe"] is None


def test_indicator_api_rejects_a_bad_source(client):
    response = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "source_timeframe": "2d"})
    assert response.status_code == 400
    assert "zaman dilimi" in response.json()["detail"]


def test_rules_code_endpoint_accepts_timeframes(client):
    body = {"name": "Haftalık", "entry": [rule(ind("close", timeframe="1w"), ">", ind("ema", timeframe="1w"))],
            "exit": [rule(ind("close", timeframe="1w"), "<", ind("ema", timeframe="1w"))]}
    response = client.post("/api/strategy/rules-code", json=body)
    assert response.status_code == 200
    assert "g.haftalik.ema(" in response.json()["code"]
    body["entry"][0]["left"]["timeframe"] = "2d"
    assert client.post("/api/strategy/rules-code", json=body).status_code == 422


# --- İnceleme bulguları: veri zaten haftalık/aylıksa ------------------------------------------------

def test_weekly_value_on_weekly_bars_is_the_bar_itself():
    """Haftalık mumlarda "haftalık" değer mumun kendisidir (bir mum gecikme yok)."""
    from vela.data.store import resample_prices
    weekly_bars = resample_prices(daily(200), "1w")
    pd.testing.assert_frame_equal(higher_prices(weekly_bars, "1w"), weekly_bars[higher_prices(weekly_bars, "1w").columns])
    own = registry.compute("sma", weekly_bars, window=4)
    pd.testing.assert_frame_equal(higher_indicator(weekly_bars, "1w", "sma", window=4), own)


def test_monthly_value_cannot_be_built_from_weekly_bars():
    """Ay sınırını aşan hafta yanlış aya düşerdi: haftalık veriden aylık değer istenince açık hata."""
    from vela.data.store import resample_prices
    weekly_bars = resample_prices(daily(200), "1w")
    with pytest.raises(ValueError, match="günlük"):
        higher_prices(weekly_bars, "1mo")


def test_indicator_api_monthly_on_weekly_chart_uses_daily_data(client):
    """Haftalık grafikte aylık gösterge günlük veriden kurulur: ocak kapanışı 31 Ocak kapanışıdır."""
    prices = daily(300)
    body = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "window": 1, "timeframe": "1w",
                                                "source_timeframe": "1mo"}).json()
    assert body["source_timeframe"] == "1mo"
    weekly = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1w"}).json()["candles"]
    points = {p["time"]: p["value"] for p in body["series"][0]["points"]}
    first_feb_week = next(c["time"] for c in weekly if pd.Timestamp(c["time"], unit="s") >= pd.Timestamp("2024-02-02"))
    assert points[first_feb_week] == pytest.approx(prices.loc["2024-01", "close"].iloc[-1])
