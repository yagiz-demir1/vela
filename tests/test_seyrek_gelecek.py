"""Geleceğe bakma denetimi seyrek sinyali de yakalar (G-1064)."""

import numpy as np
import pandas as pd
import pytest

import vela.indicators.builtin  # noqa: F401
from vela.indicators.custom import compile_indicator
from vela.indicators.custom import lookahead_dates as indicator_lookahead
from vela.strategies.python_strategy import compile_strategy, lookahead_dates

INDEX = pd.bdate_range("2005-01-03", periods=5000)


def prices(seed):
    close = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0003, 0.012, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6},
                        index=INDEX)


def strategy(body, direction="uzun"):
    return compile_strategy(f'@strateji("x", yon="{direction}")\ndef s(f, g, p):\n    {body}\n')


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("body", [
    "e = f.close.shift(-1) > f.close * 1.03; return e, e.shift(1, fill_value=False)",
    "e = f.close.shift(-1) > f.close * 1.04; return e, ~e",
    "e = f.close.shift(-5) > f.close * 1.07; return e, f.close < g.sma(50)",
    "return f.close > g.sma(50), f.close.shift(-1) < f.close * 0.965",
    "e = ~(f.close.shift(-1) < f.close * 0.965) & f.close.shift(-1).notna(); return e, ~e",
])
def test_rare_peek_is_found(seed, body):
    assert lookahead_dates(strategy(body), prices(seed))


@pytest.mark.parametrize("body", [
    "e = f.close > f.close.shift(1) * 1.03; return e, e.shift(1, fill_value=False)",
    "e = f.close > g.sma(200) * 1.2; return e, f.close < g.sma(200)",
    "e = f.close == f.close.cummax(); return e, f.close < f.close.shift(1) * 0.97",
    "e = pd.Series(False, index=f.close.index); return e, e",
    "e = f.close >= f.close.iloc[250]; e.iloc[:250] = False; return e & (f.close > f.close.shift(1) * 1.03), ~e",
])
def test_rare_honest_signal_is_not_accused(body):
    for seed in range(3):
        assert lookahead_dates(strategy(body), prices(seed)) == []


def test_extra_runs_are_limited_and_only_for_rare_signals():
    rare = strategy("e = f.close > f.close.shift(1) * 1.03; return e, e.shift(1, fill_value=False)")
    calls, original = [0], rare.func

    def counted(*args):
        calls[0] += 1
        return original(*args)
    rare.func = counted
    lookahead_dates(rare, prices(0))
    assert calls[0] <= 41  # tam veri + 20 sabit + giriş ve çıkış için en çok 10'ar


@pytest.mark.parametrize("line", [
    "(f.close.shift(-1) > f.close * 1.035).astype(float)",
    "f.close.where(f.close.shift(-3) > f.close * 1.05)",
])
def test_rare_peek_in_an_indicator_is_found(line):
    peek = compile_indicator(f'@gosterge("x")\ndef s(f, g, p):\n    return {line}\n')
    honest = compile_indicator(f'@gosterge("x")\ndef s(f, g, p):\n    return {line.replace("shift(-", "shift(")}\n')
    for seed in range(5):
        assert indicator_lookahead(peek, prices(seed)) and indicator_lookahead(honest, prices(seed)) == []
