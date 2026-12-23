"""G-1038: endeks ve vadelide açığa satışın teminatı ile satış tutarı da faiz kazanır; hissede eski hesap kalır."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_research_api import BASE, OWN, in_process, start, wait_done

from vela.data.symbols import earns_short_interest
from vela.engine.backtest import run_backtest
from vela.engine.portfolio import run_portfolio
from vela.metrics.trades import without_best_trades
from vela.validation.luck import annual_edge, timing_returns
from vela.research.evaluate import evaluate_candidate
from vela.ui import watchlists
from vela.web.app import create_app

DAYS = pd.bdate_range("2001-01-01", periods=1500)
RATE = 0.04 / 252


def prices(seed=1, drift=0.0003):
    steps = np.random.default_rng(seed).normal(drift, 0.01, len(DAYS))
    return pd.Series(100 * np.exp(np.cumsum(steps)), index=DAYS)


def cash():
    return pd.Series(RATE, index=DAYS)


def frame(close):
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_which_symbols_earn_interest_on_a_short():
    assert all(earns_short_interest(s) for s in ("^GDAXI", "^NDX", "XU100.IS", "ES=F", "GC=F", "CL=F"))
    # hisse: satış tutarına faizi aracı kurum genelde vermez; döviz: borç alınan paranın faizi bilinmez; VIX alınıp satılamaz
    assert not any(earns_short_interest(s) for s in ("SAP.DE", "AAPL", "EURUSD=X", "DX-Y.NYB", "^VIX", "^TNX", "YOK"))


def test_flat_price_short_earns_twice_the_rate():
    """Fiyat hiç oynamazsa: sermaye + satış tutarı faizde → günde 2 × faiz; eski hesapta 0."""
    flat = pd.Series(100.0, index=DAYS)
    short = pd.Series(-1.0, index=DAYS)
    new = run_backtest(flat, short, cash_returns=cash(), short_interest=True)["equity"]
    old = run_backtest(flat, short, cash_returns=cash())["equity"]
    np.testing.assert_allclose(new, (1 + 2 * RATE) ** np.arange(len(DAYS)), rtol=1e-12)
    assert (old == 1.0).all()


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_matches_a_futures_account(execution):
    """Bağımsız hesap: 120 gün açık, 60 gün kapalı vadeli satış; adet sabit, kâr/zarar her gün hesaba geçer, bütün para
    faizde. Vadelinin günlük hareketi = endeksin hareketi − o günkü faiz (temettü endeksin içinde)."""
    close = prices()
    short = pd.Series(np.where(np.arange(len(DAYS)) % 180 < 120, -1.0, 0.0), index=DAYS)
    result = run_backtest(close, short, cash_returns=cash(), short_interest=True, execution=execution,
                          open_prices=close)["equity"]
    held = short if execution == "close" else short.shift(1).fillna(0.0)
    price, account, contracts = close.to_numpy(), 1.0, 0.0
    for i in range(len(DAYS)):
        if i:
            account = account * (1 + RATE) - contracts * (price[i] - price[i - 1] * (1 + RATE))
        if held.iloc[i] == 0:
            contracts = 0.0
        elif contracts == 0:
            contracts = account / price[i]
    years = len(DAYS) / 252
    assert abs(result.iloc[-1] ** (1 / years) - account ** (1 / years)) < 0.002  # yılda 0,2 puandan az
    old = run_backtest(close, short, cash_returns=cash(), execution=execution, open_prices=close)["equity"]
    assert account ** (1 / years) - old.iloc[-1] ** (1 / years) > 0.04  # eski hesap yılda ~5 puan (2/3 × 2 × %4) eksikti


def test_longs_and_stocks_do_not_change():
    close = prices()
    long = pd.Series(np.where(np.arange(len(DAYS)) % 60 < 40, 0.7, 0.0), index=DAYS)
    for options in ({}, {"execution": "next_open", "open_prices": close}):
        pd.testing.assert_frame_equal(run_backtest(close, long, 5, cash(), short_interest=True, **options),
                                      run_backtest(close, long, 5, cash(), **options))
    table = pd.DataFrame({"HISSE": close, "ENDEKS": prices(2)})
    weights = pd.DataFrame({"HISSE": -0.5, "ENDEKS": 0.5}, index=DAYS)
    pd.testing.assert_frame_equal(run_portfolio(table, weights, 5, cash(), short_interest={"ENDEKS"}),
                                  run_portfolio(table, weights, 5, cash()))


def test_portfolio_engine_agrees_with_the_single_engine():
    close = prices()
    short = pd.Series(np.where(np.arange(len(DAYS)) % 60 < 40, -1.0, 0.0), index=DAYS)
    single = run_backtest(close, short, 5, cash(), short_interest=True)["equity"]
    basket = run_portfolio(close.to_frame("E"), short.to_frame("E"), 5, cash(), short_interest={"E"})["equity"]
    np.testing.assert_allclose(basket, single, rtol=1e-12)
    # iki sembollü sepette kısa endeks: boştaki pay 1 − w
    table = pd.DataFrame({"A": 100.0, "B": 100.0}, index=DAYS)
    weights = pd.DataFrame({"A": -0.5, "B": 0.5}, index=DAYS)
    both = run_portfolio(table, weights, 0, cash(), short_interest={"A", "B"})["equity"]
    np.testing.assert_allclose(both, (1 + RATE) ** np.arange(len(DAYS)), rtol=1e-12)


def test_ruin_is_not_undone_by_interest():
    close = pd.Series([100.0, 150.0, 210.0, 100.0], index=DAYS[:4])
    result = run_backtest(close, pd.Series(-1.0, index=close.index), cash_returns=pd.Series(0.5, index=close.index),
                          short_interest=True)["equity"]
    assert result.iloc[2] == result.iloc[3] == 0.0


def test_best_trade_gain_counts_the_interest_the_short_earned():
    """Düz fiyatta kısa pozisyon nakitten iyi kazandırır (2 × faiz); eski hesapta nakitten kötüydü ve çıkarılmazdı."""
    flat = pd.DataFrame({"E": 100.0}, index=DAYS)
    weights = pd.DataFrame({"E": np.where(np.arange(len(DAYS)) < 500, -1.0, 0.0)}, index=DAYS)
    left, _ = without_best_trades(flat, weights, 1, cash=cash(), short_interest={"E"})
    assert (left["E"] == 0).all()
    left, _ = without_best_trades(flat, weights, 1, cash=cash())
    assert (left["E"] == weights["E"]).all()


def test_constant_index_short_has_no_skill():
    """Hep açığa satmak beceri değildir: şans testinin avantajı ~0 olmalı. Eski hesapta yılda 2 × faiz eksik çıkıyordu."""
    close = prices()
    frames = {"^GDAXI": frame(close)}
    rebalanced = pd.Series(np.where(np.arange(len(DAYS)) % 2, -1.0, -0.999), index=DAYS)  # her gün hedefe dönen kısa

    def edge(symbols):
        curves = evaluate_candidate(frames, {"^GDAXI": rebalanced}, 0.0, cash_returns=cash(),
                                    short_interest=symbols)["curves"]
        return annual_edge(timing_returns(curves["equity"], curves["benchmark_equity"], curves["cash_equity"]))

    assert abs(edge({"^GDAXI"})) < 0.006
    assert edge(frozenset()) < -0.07


NOTE = "teminat ve satış tutarı da faiz kazandı"
SHORT = '@strateji(ad="Hep kısa", yon="kisa")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0\n'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    for currency in ("EUR", "USD"):
        (Path(os.environ["VELA_FAIZ_DIR"]) / f"{currency}.csv").write_text("date,annual_pct\n2010-01-01,4\n", encoding="utf-8")

    def flat(ticker, start, end):
        days = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
        return pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1000.0}, index=days)

    return TestClient(create_app(source=flat, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite",
                                 research_runner=in_process), base_url=BASE)


@pytest.mark.parametrize("cash_choice,symbol,yearly", [("rate", "^GDAXI", 0.08), ("rate", "ES=F", 0.08),
                                                       ("rate", "SAP.DE", 0.0), ("none", "^GDAXI", 0.0)])
def test_every_screen_uses_the_same_rule(client, cash_choice, symbol, yearly):
    """Düz fiyatta hep kısa: endeks ve vadelide yılda ~2 × %4 (8 yılda ~%90), hissede ve faiz kapalıyken 0."""
    assumptions = {"cash": cash_choice, "costs": "fixed"}
    body = {"code": SHORT, "cost_bps": 0, "assumptions": assumptions}
    watchlists.save_watchlist("Tek", [symbol])
    single = client.post("/api/strategy/test", json={**body, "symbol": symbol, "period": "gelistirme"}, headers=OWN).json()
    batch = client.post("/api/strategy/batch", json={**body, "universe": "Tek"}, headers=OWN).json()
    sleeves = [{"code": SHORT, "symbol": symbol}, {"code": SHORT.replace("kisa", "uzun"), "symbol": "KO"}]
    mix = client.post("/api/strategy/portfolio", json={"sleeves": sleeves, "cost_bps": 0, "assumptions": assumptions},
                      headers=OWN).json()
    session = start(client, universe="", symbols=[symbol], source="kendi", budget=1, **body).json()["session_id"]
    found = wait_done(client, session)["candidates"][0]["result"]
    totals = [single["metrics"]["total_return"], batch["rows"][0]["total_return"], batch["summary"]["portfolio"]["total_return"],
              mix["sleeves"][0]["metrics"]["total_return"], found["metrics"]["total_return"]]
    assert totals == pytest.approx([np.exp(yearly * 8) - 1] * 5, abs=0.04)
    for notes in (single["notes"], batch["notes"], mix["notes"], found["notes"]):
        assert any(NOTE in text for text in notes) == (yearly > 0)
        assert any("Fiyat endeksinde temettü" in text for text in notes) == (symbol == "ES=F")
