"""G-069 kabul testi: formülle strateji (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

import vela.strategies.formula_strategy  # noqa: F401

import vela.strategies  # noqa: E402,F401
from vela.strategies import registry  # noqa: E402

GIRIS = "crosses_above(close, sma(close, 20)) and rsi(close, 14) < 70"
CIKIS = "close < sma(close, 20)"


def frame(close, start="2024-01-01"):
    close = pd.Series(close, index=pd.bdate_range(start, periods=len(close), name="date"), dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0})


def random_prices(seed=69, n=400):
    rng = np.random.default_rng(seed)
    return frame(100 * np.exp(np.cumsum(rng.normal(0, 0.015, n))), start="2018-01-01")


def positions(prices, **params):
    return registry.get("formul").func(prices, **params).astype(float).tolist()


def test_registered():
    assert "formul" in registry.names()


def test_six_day_example_by_hand():
    prices = frame([10, 12, 11, 13, 9, 14])
    # giriş: kapanış > 11,5 → gün 1, 3, 5; çıkış: kapanış < 10 → gün 4
    assert positions(prices, giris="close > 11.5", cikis="close < 10") == [0, 1, 1, 1, 0, 1]
    assert positions(prices, giris="close > 11.5", cikis="close < 10", yon="kisa") == [0, -1, -1, -1, 0, -1]


def test_entry_wins_when_both_true():
    prices = frame([10, 12, 11, 13])
    assert positions(prices, giris="close > 0", cikis="close > 0") == [1, 1, 1, 1]


def test_same_as_rule_builder_definition():
    from vela.strategies.rules import IndicatorSpec, Rule, rule_positions

    prices = random_prices()
    expected = rule_positions(prices, Rule(IndicatorSpec("close"), "crosses_above", IndicatorSpec("sma", {"window": 20})),
                              Rule(IndicatorSpec("close"), "crosses_below", IndicatorSpec("sma", {"window": 20})))
    result = registry.get("formul").func(prices, giris="crosses_above(close, sma(close, 20))",
                                         cikis="crosses_below(close, sma(close, 20))")
    assert result.astype(float).tolist() == expected.astype(float).tolist()
    assert result.index.equals(prices.index)


@pytest.mark.parametrize("bad", [
    {"giris": "close + 1", "cikis": CIKIS},          # mantıksal değil
    {"giris": GIRIS, "cikis": "sma(close, 20)"},     # mantıksal değil
    {"giris": "close[0] > 1", "cikis": CIKIS},       # hatalı formül
    {"giris": "shift(close, -1) > close", "cikis": CIKIS},  # geleceğe bakma
    {"giris": GIRIS, "cikis": CIKIS, "yon": "yukari"},
])
def test_invalid_definitions_raise(bad):
    with pytest.raises(ValueError):
        registry.get("formul").func(random_prices(), **bad)


def test_no_lookahead():
    prices = random_prices()
    full = registry.get("formul").func(prices, giris=GIRIS, cikis=CIKIS)
    for cut in (150, 233, 399):
        part = registry.get("formul").func(prices.iloc[:cut], giris=GIRIS, cikis=CIKIS)
        assert part.astype(float).tolist() == full.iloc[:cut].astype(float).tolist()


def test_run_selected_with_formula_strategy(tmp_path):
    from vela.ui.logic import run_selected

    prices = random_prices()
    result = run_selected("DENEME", "formul", "2018-01-01", "2020-01-01", 0.0,
                          source=lambda t, s, e: prices, cache_dir=str(tmp_path),
                          params={"giris": GIRIS, "cikis": CIKIS})
    expected = registry.get("formul").func(result["prices"], giris=GIRIS, cikis=CIKIS)
    assert result["positions"].astype(float).tolist() == expected.astype(float).tolist()
    assert result["metrics"]["İşlem Sayısı"] >= 1


def test_experiment_records_formulas(tmp_path):
    from vela.experiments.runner import run_experiment

    prices = random_prices(n=1600)
    spec = {"asset": "DENEME", "strategy": {"name": "formul", "params": {"giris": GIRIS, "cikis": CIKIS}},
            "start": "2018-01-01", "end": "2024-02-01", "cost_bps": 5.0}
    db = str(tmp_path / "sonuclar.sqlite")
    result = run_experiment(spec, db, source=lambda t, s, e: prices[(prices.index >= s) & (prices.index < e)],
                            cache_dir=str(tmp_path / "cache"))
    assert result["spec"]["strategy"]["params"] == {"giris": GIRIS, "cikis": CIKIS}
    with sqlite3.connect(db) as conn:
        params = [json.loads(row[0]) for row in conn.execute("SELECT params FROM trials")]
    assert any(p.get("giris") == GIRIS and p.get("cikis") == CIKIS for p in params)
