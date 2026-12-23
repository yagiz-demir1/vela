"""G-1220: katman döndüren strateji kodu: derleme, pozisyon, geleceğe bakma denetimi, hangi bölümlerin kabul ettiği."""

import numpy as np
import pandas as pd
import pytest

from test_sessions import noisy
from vela.research.own_code import checked_code
from vela.research.param_grid import code_params
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many

HEDGED = '''@strateji(ad="Korumalı", parametreler={"n": 50, "pay": 0.5})
def k(f, g, p):
    riskli = f.close < g.sma(p.n)
    return [spot(1.0), vadeli(-p.pay * riskli), opsiyon("satim", kullanim=95, vade=30, kosul=riskli)]
'''


def variant(line):
    return f'@strateji(ad="X", parametreler={{}})\ndef k(f, g, p):\n    {line}\n'


def test_layers_become_daily_targets():
    prices = noisy(300)
    strategy = compile_strategy(HEDGED)
    outcome = strategy.outcome(prices)
    risky = prices["close"] < prices["close"].rolling(50).mean()
    assert [leg.kind for leg in outcome.legs] == ["spot", "vadeli", "opsiyon"]
    assert np.allclose(outcome.positions, 1.0 - 0.5 * risky)
    assert (outcome.legs[2].target.to_numpy() == risky.astype(float).to_numpy()).all()
    assert strategy.positions(prices).equals(outcome.positions)
    with pytest.raises(ValueError, match="katman"):
        strategy.signals(prices)


def test_parameters_are_found_and_change_the_result():
    code, name = checked_code(HEDGED)
    assert name == "Korumalı" and code_params(code) == {"n": 50, "pay": 0.5}
    assert compile_strategy(code).outcome(noisy(300), pay=1.0).positions.min() == 0


def test_honest_layers_pass_the_lookahead_check():
    prices = noisy(400)
    assert lookahead_dates(compile_strategy(HEDGED), prices) == []
    scaled = variant("return vadeli((15 / g.hv(20)).clip(0, 2).fillna(0))")  # ondalıklı hedef: yuvarlama farkı bulgu değil
    assert lookahead_dates(compile_strategy(scaled), prices) == []


@pytest.mark.parametrize("line", [
    "return [spot(1.0), opsiyon('satim', kosul=f.close.shift(-5) < f.close * 0.95)]",  # sadece opsiyon geleceğe bakıyor
    "return vadeli((f.close.shift(-1) > f.close) * 0.5)",
    "return [spot(1.0), opsiyon('satim', oynaklik=f.close.rolling(20, center=True).std().fillna(20))]",
    "return [spot(1.0), vadeli(-0.5 * (f.close < f.close.mean()))]"])
def test_layers_that_look_ahead_are_caught(line):
    assert lookahead_dates(compile_strategy(variant(line)), noisy(400))


def test_changing_number_of_layers_is_reported():
    code = variant("return [spot(1.0)] * (1 + (len(f.close) > 390) * 0) if len(f.close) > 390 else [spot(0.5), vadeli(0.5)]")
    assert lookahead_dates(compile_strategy(code), noisy(400))


def test_layers_trade_at_the_close_only():
    code = '@strateji(ad="X", parametreler={}, zaman="acilis")\ndef k(f, g, p):\n    return spot(1.0)\n'
    with pytest.raises(ValueError, match="kapanışta"):
        compile_strategy(code).positions(noisy(100))


def test_only_callers_that_can_measure_layers_accept_them():
    """Toplu test, sanal takip, alarm ve bugünkü durum pozisyonu tek sayı sanır: onlarda açıklamalı hata."""
    prices = noisy(200)
    with pytest.raises(ValueError, match="katmanlı"):
        run_strategy_code(HEDGED, prices)
    with pytest.raises(ValueError, match="katmanlı"):
        run_strategy_code_many(HEDGED, {"AAPL": prices})
    single = run_strategy_code(HEDGED, prices, layers=True)
    many = run_strategy_code_many(HEDGED, {"AAPL": prices}, layers=True)
    assert len(single["legs"]) == len(many["legs"]["AAPL"]) == 3
    pd.testing.assert_series_equal(single["legs"][1].target, many["legs"]["AAPL"][1].target)


def test_ordinary_strategies_carry_no_layers():
    code = variant("return f.close > g.sma(20), f.close < g.sma(20)")
    assert run_strategy_code(code, noisy(100), layers=True)["legs"] is None
    assert run_strategy_code_many(code, {"A": noisy(100)}, layers=True)["legs"] is None


@pytest.mark.parametrize("line", [
    'return [spot(1.0), opsiyon("satim" if f.close.iloc[-1] < f.close.iloc[0] * 1.5 else "alim")]',
    'return vadeli(1.0, teminat=10 if f.close.iloc[-1] < f.close.iloc[0] * 1.5 else 20)'])
def test_layer_settings_chosen_from_the_last_price_are_caught(line):
    """Hedefler her gün aynı kalsa da opsiyonun türü ya da teminat son fiyattan seçiliyorsa geleceğe bakıyor."""
    prices = noisy(400)
    for column in ("open", "high", "low", "close"):
        prices[column] = 100 * np.linspace(1, 2, 400)  # başta %50'nin altında, sonda üstünde
    assert lookahead_dates(compile_strategy(variant(line)), prices)
