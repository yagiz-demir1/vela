"""G-1710, G-1711: atölye testinin mum boyu. Haftalık karar hafta bitince verilir ve günlük ölçülür; saatlik test grafiğin
altındaki saatlik testle aynı sonucu verir, yalnız kriptoda ve geliştirme döneminde çalışır. Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_research_api import wait_done
from test_saatlik_test import FAST, PEEK, hourly_candles
from test_saatlik_test import run as chart_run
from vela.data.intraday import resample_hours
from vela.data.store import write_prices
from vela.indicators.custom import embedded_source
from vela.research import bars
from vela.strategies.sandbox import run_strategy_code_many
from vela.web.app import create_app
from vela.web.assumptions import Assumptions, describe_for_model
from vela.web.portfolio_measure import evaluate_universe

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
ABOVE = '@strateji(ad="Ortalama üstü", parametreler={"n": 4})\ndef o(f, g, p):\n    ust = f.close > g.sma(p.n)\n    return ust, ~ust\n'
# Aynı kural günlük mumlarda: karar yalnız cuma kapanışında (verideki her haftanın son günü cumadır)
BY_HAND = ('@strateji(ad="Elle")\ndef o(f, g, p):\n'
           '    cuma = f.close[f.close.index.dayofweek == 4]\n    ust = cuma > cuma.rolling(4).mean()\n'
           '    return ust.reindex(f.close.index, fill_value=False), (~ust).reindex(f.close.index, fill_value=False)\n')


def daily_candles(seed=3, start="2016-01-01", end="2025-12-31"):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, end, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    opens = np.append(100.0, close[:-1]) * np.exp(rng.normal(0, 0.003, len(index)))
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.004, "low": np.minimum(opens, close) * 0.996,
                         "close": close, "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2023-04-01")
    hourly = hourly_candles()
    for count in (1, 2, 4):
        write_prices("BTCUSDT", resample_hours(hourly, count, "UTC"), timeframe=f"{count}h", root=tmp_path / "d")
    app = create_app(source=lambda ticker, start, end: (bars.day_candles(hourly.tz_localize(None)) if ticker == "BTCUSDT"
                                                        else daily_candles(sum(map(ord, ticker)))),
                     hourly_source=lambda symbol: hourly, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    return TestClient(app, base_url=BASE)


def start(client, code=ABOVE, symbols=("GC=F",), **body):
    return client.post("/api/research/start", headers=OWN, json={
        "source": "kendi", "code": code, "symbols": list(symbols), "cost_bps": 12, **body})


def measure(client, code=ABOVE, symbols=("GC=F",), **body):
    response = start(client, code, symbols, **body)
    assert response.status_code == 200, response.text
    data = wait_done(client, response.json()["session_id"], 90)
    assert data["session"]["status"] == "bitti", data["session"]["message"]
    return data, data["candidates"][0]


def close_to(ours, theirs, rel=1e-9):
    for key in ("total_return", "annual_return", "sharpe", "sortino", "max_drawdown", "trades"):
        assert ours[key] == pytest.approx(theirs[key], rel=rel), key


# --- Haftalık -------------------------------------------------------------------------


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_weekly_equals_the_same_rule_decided_on_the_last_day_of_the_week(client, execution):
    assumptions = {"execution": execution, "cash": "rate"}
    data, weekly = measure(client, timeframe="1w", assumptions=assumptions)
    _, by_hand = measure(client, BY_HAND, assumptions=assumptions)
    assert data["session"]["timeframe"] == "1w"
    assert weekly["result"]["metrics"]["trades"] > 20
    close_to(weekly["result"]["metrics"], by_hand["result"]["metrics"])
    assert weekly["result"]["benchmark"] == by_hand["result"]["benchmark"]
    assert weekly["result"]["lookahead"] == [] and "Haftalık mum" in weekly["result"]["notes"][0]
    _, daily = measure(client, assumptions=assumptions)
    assert daily["result"]["metrics"]["total_return"] != pytest.approx(weekly["result"]["metrics"]["total_return"])


def test_weekly_bar_is_dated_on_its_last_trading_day_and_an_unfinished_week_is_dropped():
    prices = daily_candles(start="2024-01-01", end="2024-02-29").drop(pd.Timestamp("2024-01-19"))  # tatil cuma; son gün perşembe
    weeks = bars.weekly_bars(prices)
    assert list(weeks.index[:4]) == [pd.Timestamp(day) for day in ("2024-01-05", "2024-01-12", "2024-01-18", "2024-01-26")]
    assert weeks.index[-1] == pd.Timestamp("2024-02-23")
    assert weeks["open"].iloc[1] == prices["open"][pd.Timestamp("2024-01-08")]


def test_weekly_peeking_is_caught(client):
    _, candidate = measure(client, PEEK, timeframe="1w")
    assert candidate["result"]["lookahead"] and candidate["decision"] == "geleceğe bakıyor"


@pytest.mark.parametrize("code, reason", [
    ('@strateji(ad="A", zaman="gun_ici")\ndef k(f, g, p):\n    return f.open > 0\n', "zaman="),
    ('@strateji(ad="A")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0, emir(stop=5)\n', "emir"),
    ('@strateji(ad="A")\ndef k(f, g, p):\n    return [spot(1.0)]\n', "Katmanlı"),
])
def test_unmeasurable_code_is_refused_with_a_reason(client, code, reason):
    _, candidate = measure(client, code, timeframe="1w")
    assert candidate["result"] is None and reason in candidate["error"]


def test_weekly_reads_the_index_known_on_that_day():
    """Endeks haftalıkta da son işlem gününün kapanışıdır; bir hafta gecikmez (G-1530 kuralı)."""
    frames = {"THYAO.IS": bars.weekly_bars(daily_candles(1))}
    code = '@strateji(ad="E")\ndef k(f, g, p):\n    v = g.endeks_fark(window=1)\n    return v > 0, v <= 0\n'
    stock, index = daily_candles(1), daily_candles(2)
    held = run_strategy_code_many(code, frames, read_daily=lambda symbol: index)["positions"]["THYAO.IS"]
    weeks = [bars.weekly_bars(table)["close"].pct_change() for table in (stock, index)]
    expected = (weeks[0] > weeks[1]).astype(float)
    assert (held.iloc[2:] == expected.iloc[2:]).mean() > 0.99


def test_weekly_reads_the_sector_peers():
    """Sektör göstergesi haftalıkta da çalışır: öteki hisselerin yalnız kapanışları okunur."""
    code = '@strateji(ad="S")\ndef k(f, g, p):\n    v = g.sektor_rsi_fark()\n    return v > 0, v <= 0\n'
    held = run_strategy_code_many(code, {"GARAN.IS": bars.weekly_bars(daily_candles(1))},
                                  read_daily=lambda symbol: daily_candles(sum(map(ord, symbol))))["positions"]["GARAN.IS"]
    assert 0.2 < held.mean() < 0.8


# --- Saatlik ----------------------------------------------------------------------------


@pytest.mark.parametrize("assumptions", [{}, {"cash": "rate", "costs": "market"}])
@pytest.mark.parametrize("span", [{}, {"start": "2022-05-10"}])
def test_hourly_equals_the_chart_panels_hourly_test(client, assumptions, span):
    _, candidate = measure(client, FAST, ["BTCUSDT"], timeframe="1h", assumptions=assumptions, **span)
    panel = chart_run(client, FAST, assumptions=assumptions, **span).json()
    ours = candidate["result"]
    assert ours["metrics"]["trades"] > 100
    close_to(ours["metrics"], panel["metrics"], 1e-6)
    # Al-tut atölyede ilk günün kapanışında, panelde bir sonraki açılışta alır: aradaki tek saatlik fark kalır
    assert ours["benchmark"]["total_return"] == pytest.approx(panel["benchmark"]["total_return"], rel=0.01)
    hours = sum(trade["saat"] for trade in panel["trades"])
    assert ours["details"]["avg_hold_days"] == pytest.approx(hours / 24 / len(panel["trades"]), rel=0.02)
    assert 0.2 < ours["details"]["exposure"] < 0.8
    assert ours["last_date"] == "2023-03-31"  # final dönemi hiç okunmaz


def test_time_in_the_market_counts_bars_not_steps():
    """Gün sonu adımı fazladandır: yalnız günün son 4 saatinde pozisyonda olan strateji zamanın altıda birinde piyasadadır."""
    index = pd.date_range("2024-01-01", periods=600, freq="4h")
    table = pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0}, index=index)
    decided = pd.Series((index.hour == 16).astype(float), index=index)
    days = index.normalize().unique()
    frames = {"BTCUSDT": bars.day_candles(table.assign(volume=1.0))}
    positions = {"BTCUSDT": pd.Series(0.0, index=days)}
    details = evaluate_universe(frames, positions, 0, Assumptions(), None, hours={"BTCUSDT": (table, decided)})["details"]
    assert details["exposure"] == details["symbols"][0]["exposure"] == pytest.approx(1 / 6, abs=0.01)


def test_hanging_code_cannot_lock_the_workshop_for_long():
    limits = []
    hours = {f"C{i}": hourly_candles() for i in range(50)}

    def run(code, frames, timeout):
        limits.append(timeout)
        return {"positions": {symbol: pd.Series(0.0, index=frame.index) for symbol, frame in frames.items()}}
    frames = {symbol: bars.day_candles(table) for symbol, table in hours.items()}
    bars.hourly_runner(run, hours, "1h")(FAST, frames)
    assert limits == [300.0]


@pytest.mark.parametrize("timeframe, expected", [("4h", "sonraki mumun açılışında"), ("1w", "haftanın son işlem gününün")])
def test_model_is_told_the_real_execution_time(timeframe, expected):
    text = "\n".join([describe_for_model(Assumptions(), 10, bars.UNITS[timeframe]), *bars.for_model(timeframe)])
    assert expected in text and "sinyal günün kapanışında" not in text and bars.NAMES[timeframe] in text


@pytest.mark.parametrize("timeframe, count", [("2h", 2), ("4h", 4)])
def test_two_and_four_hour_bars(client, timeframe, count):
    _, hourly = measure(client, FAST, ["BTCUSDT"], timeframe="1h")
    _, wider = measure(client, FAST, ["BTCUSDT"], timeframe=timeframe)
    assert wider["result"]["metrics"]["trades"] < hourly["result"]["metrics"]["trades"] / (count * 0.6)
    assert wider["result"]["benchmark"]["total_return"] == pytest.approx(hourly["result"]["benchmark"]["total_return"])
    assert f"{count} saatlik mum" in wider["result"]["notes"][0]


def test_hourly_peeking_is_caught_and_the_final_period_stays_closed(client):
    _, candidate = measure(client, PEEK, ["BTCUSDT"], timeframe="1h")
    assert candidate["decision"] == "geleceğe bakıyor"
    _, candidate = measure(client, FAST, ["BTCUSDT"], timeframe="1h")
    answer = client.post(f"/api/research/candidates/{candidate['id']}/final", headers=OWN)
    assert answer.status_code == 400 and "final dönemi kapalı" in answer.json()["detail"]


@pytest.mark.parametrize("body, reason", [
    ({"symbols": ["BTCUSDT", "THYAO.IS"]}, "THYAO.IS"),
    ({"symbols": ["BTCUSDT"], "assumptions": {"currency": "EUR"}}, "para birimini"),
    ({"symbols": ["BTCUSDT"], "code": '@strateji(ad="F")\ndef k(f, g, p):\n    return g.faiz_usd() > 1, f.close < 0\n'}, "faiz_usd"),
])
def test_hourly_requests_that_cannot_be_measured_are_refused(client, body, reason):
    answer = start(client, timeframe="1h", **body)
    assert answer.status_code == 400 and reason in answer.json()["detail"]


def test_history_shows_the_bar_size_and_the_scan_repeats_for_another_bar_size(client):
    measure(client, timeframe="1w")
    measure(client)
    rows = client.get("/api/history?kind=atolye").json()
    assert [row["assumptions"].get("timeframe") for row in rows] == [None, "1w"]
    for timeframe in ("1d", "1w"):  # aynı kalıplar öteki mumda denenmiş sayılmaz
        data, _ = measure(client, source="sablon", timeframe=timeframe, budget=2)
        assert data["evaluated"] == 2
    codes = [[c["code"] for c in client.get(f"/api/research/{number}").json()["candidates"]] for number in (3, 4)]
    assert codes[0] == codes[1]


@pytest.mark.parametrize("timeframe, symbol", [("1w", "GC=F"), ("4h", "BTCUSDT")])
def test_own_indicator_is_calculated_on_the_tests_bars(client, timeframe, symbol):
    """Kullanıcının göstergesi stratejinin koduna gömülüdür: 5 mumluk ortalaması testin 5 mumudur."""
    source = '@gosterge(ad="Ortalamam", parametreler={"n": 5})\ndef ort(f, g, p):\n    return f.close.rolling(p.n).mean()\n'
    own = (embedded_source(source, "ortalamam") + '\n\n@strateji(ad="Kendi")\ndef k(f, g, p):\n'
           '    o = ortalamam(f, g, Ayar_ortalamam(5), None)\n    return f.close > o, f.close < o\n')
    ready = '@strateji(ad="Hazır")\ndef k(f, g, p):\n    o = g.sma(5)\n    return f.close > o, f.close < o\n'
    candidates = [measure(client, code, [symbol], timeframe=timeframe)[1] for code in (own, ready)]
    assert [c["error"] for c in candidates] == [None, None]
    close_to(*(c["result"]["metrics"] for c in candidates))
