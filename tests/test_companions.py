"""G-233, G-1071: endekse ve sektöre göre göstergeler strateji testinde değer verir; veri yoksa sessiz 0 işlem yerine hata."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.indicators import companions, registry, relative, sector
from vela.indicators.relative import INDEXES
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many
from vela.web.app import create_app

N = 600
INDEX = pd.bdate_range("2021-01-04", periods=N, name="date")
SYMBOL = "AKBNK.IS"
PEERS = sector.peers(SYMBOL)
CALLS = {"goreli_guc": "g.goreli_guc(0, 20)", "endeks_fark": "g.endeks_fark(0, 20)",
         "sektor_rsi_fark": "g.sektor_rsi_fark(14)", "sektor_getiri_fark": "g.sektor_getiri_fark(20)"}


def code(call):
    return f'@strateji(ad="x")\ndef x(f, g, p):\n    r = {call}\n    return r > 0, r < 0\n'


def candles(ticker):
    seed = sum(map(ord, ticker))
    close = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0002, 0.015, N)))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6}, index=INDEX)


def direct(name, call, symbol=SYMBOL, read=candles):
    """Beklenen pozisyon: gösterge aynı süreçte, bütün mumlarla."""
    prices = candles(symbol)
    prices.attrs.update(symbol=symbol, timeframe="1d")
    with relative.use_loader(lambda ticker, tf: read(ticker)):
        return compile_strategy(code(call)).positions(prices)


@pytest.mark.parametrize("name,call", CALLS.items())
def test_each_indicator_trades_in_the_sandbox(name, call):
    result = run_strategy_code(code(call), candles(SYMBOL), symbol=SYMBOL, read_daily=candles)
    pd.testing.assert_series_equal(result["positions"], direct(name, call), check_names=False)
    assert 0 < (result["positions"] != 0).mean() < 1
    assert result["lookahead"] == []


def test_many_symbols_use_their_own_index_and_sector():
    frames = {s: candles(s) for s in (SYMBOL, "AAPL")}
    result = run_strategy_code_many(code(CALLS["goreli_guc"]), frames, read_daily=candles)
    for symbol in frames:
        pd.testing.assert_series_equal(result["positions"][symbol], direct("goreli_guc", CALLS["goreli_guc"], symbol),
                                       check_names=False)
    keyed = run_strategy_code_many(code(CALLS["sektor_rsi_fark"]), {f"{SYMBOL}|2023-01-02": frames[SYMBOL]}, read_daily=candles)
    assert (keyed["positions"][f"{SYMBOL}|2023-01-02"] != 0).any()


@pytest.mark.parametrize("name,call", CALLS.items())
def test_missing_data_is_an_error_not_zero_trades(name, call):
    def broken(ticker):
        raise OSError("yok")

    for read in (None, broken):
        with pytest.raises(ValueError, match="okunamadı"):
            run_strategy_code(code(call), candles(SYMBOL), symbol=SYMBOL, read_daily=read)


def test_impossible_comparisons_are_explained():
    with pytest.raises(ValueError, match="başka bir endeks seç"):
        run_strategy_code(code(CALLS["goreli_guc"]), candles("^GDAXI"), symbol="^GDAXI", read_daily=candles)
    other = run_strategy_code(code("g.goreli_guc(2, 20)"), candles("^GDAXI"), symbol="^GDAXI", read_daily=candles)
    assert (other["positions"] != 0).any()
    with pytest.raises(ValueError, match="en az 3 başka hisse"):
        run_strategy_code(code(CALLS["sektor_rsi_fark"]), candles("^GDAXI"), symbol="^GDAXI", read_daily=candles)


def test_closes_stop_at_the_last_test_day_and_cover_what_the_code_can_read():
    end = INDEX[300]
    closes = companions.collect(code(CALLS["goreli_guc"]), [SYMBOL], end, candles)
    assert set(closes) == {ticker for ticker, _ in INDEXES.values() if ticker}
    assert all(frame.index[-1] == end and list(frame) == ["close"] for frame in closes.values())
    assert set(companions.collect(code(CALLS["sektor_rsi_fark"]), [SYMBOL], end, candles)) == set(PEERS)
    assert not companions.uses_companions(code("g.sma(20) - f.close"))


def test_no_look_ahead_with_index_data():
    prices = candles(SYMBOL)
    prices.attrs.update(symbol=SYMBOL, timeframe="1d")
    closes = companions.collect(code(CALLS["goreli_guc"]), [SYMBOL], INDEX[-1], candles)
    with relative.use_loader(companions.StrictLoader(closes)):
        assert lookahead_dates(compile_strategy(code(CALLS["goreli_guc"])), prices) == []


def test_strategy_test_and_batch_requests_trade(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    app = create_app(source=lambda ticker, start, end: candles(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    own = {"origin": "http://127.0.0.1:8000"}
    for call in (CALLS["endeks_fark"], CALLS["sektor_getiri_fark"]):
        answer = client.post("/api/strategy/test", headers=own, json={"symbol": SYMBOL, "code": code(call)})
        assert answer.status_code == 200, answer.text
        assert answer.json()["metrics"]["trades"] > 5
    refused = client.post("/api/strategy/test", headers=own, json={"symbol": "^GDAXI", "code": code(CALLS["endeks_fark"])})
    assert refused.status_code == 400 and "başka bir endeks seç" in refused.json()["detail"]


def test_rule_builder_offers_them():
    source = (Path(companions.__file__).parents[1] / "web/static/js/indicators.js").read_text(encoding="utf-8")
    hidden = re.search(r"CHART_ONLY_INDICATORS = new Set\(\[(.*?)\]\)", source, re.S).group(1)
    names = companions.INDEX_INDICATORS + companions.SECTOR_INDICATORS
    assert not [name for name in names if f"'{name}'" in hidden]
    assert all(registry.get(name) for name in names)


@pytest.mark.parametrize("call", ["g.haftalik.sektor_rsi_fark(5)", "g.aylik.sektor_getiri_fark(3)", "g.haftalik.endeks_fark(0, 5)"])
def test_weekly_and_monthly_compare_the_same_timeframe(call):
    """Diğerleri hissenin aynısı: fark hep 0 olmalı (günlük kapanışla haftalık karşılaştırılırsa olmaz)."""
    probe = f'@strateji(ad="x")\ndef x(f, g, p):\n    r = {call}\n    return r.abs() > 1e-6, r.abs() < -1\n'
    result = run_strategy_code(probe, candles(SYMBOL), symbol=SYMBOL, read_daily=lambda ticker: candles(SYMBOL))
    assert (result["positions"] == 0).all()
    varied = run_strategy_code(probe, candles(SYMBOL), symbol=SYMBOL, read_daily=candles)
    assert (varied["positions"] != 0).any() and varied["lookahead"] == []


def test_long_history_fits_in_memory():
    index = pd.bdate_range("2000-01-03", periods=6800, name="date")

    def long(ticker):
        close = 100 * np.exp(np.cumsum(np.random.default_rng(sum(map(ord, ticker))).normal(0.0002, 0.015, len(index))))
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e6}, index=index)

    result = run_strategy_code(code(CALLS["sektor_rsi_fark"]), long("AAPL"), symbol="AAPL", read_daily=long, timeout=30)
    assert (result["positions"] != 0).any()


def test_companions_are_read_without_fundamentals():
    from vela.data import fundamentals_pit

    seen = []
    def read(ticker):
        seen.append(fundamentals_pit.wanted())
        return candles(ticker)

    def job():
        fundamentals_pit.want("fk()")
        return companions.collect(code(CALLS["sektor_rsi_fark"]), [SYMBOL], INDEX[-1], read)

    assert set(fundamentals_pit.run_with(False, job)) == set(PEERS)
    assert seen and not any(seen)


@pytest.mark.parametrize("name", ["goreli_guc", "sektor_rsi_fark"])
def test_a_recorded_day_waits_for_the_companions(name):
    def late(ticker):
        return candles(ticker).iloc[:-1]

    frames = {f"{SYMBOL}|son": candles(SYMBOL)}
    assert run_strategy_code_many(code(CALLS[name]), frames, read_daily=late)["positions"]
    with pytest.raises(ValueError, match="henüz gelmedi"):
        run_strategy_code_many(code(CALLS[name]), frames, read_daily=late, fresh=True)
    assert run_strategy_code_many(code(CALLS[name]), frames, read_daily=candles, fresh=True)["positions"]
