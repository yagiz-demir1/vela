"""G-970, G-1222: "Kendi stratejini yaz" kutusundaki hazır örnekler çalışır, işlem üretir ve geleceğe bakmaz."""

import re

import pandas as pd
import pytest

from test_sessions import noisy
from vela.engine.layers import run_layers
from vela.research.own_code import checked_code
from vela.research.param_grid import code_params
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import STATIC_DIR

SOURCE = (STATIC_DIR / "js" / "own-code-examples.js").read_text(encoding="utf-8")
EXAMPLES = re.findall(r"group: \d, name: '([^']+)', code: `([^`]+)`", SOURCE)
LAYERED = re.findall(r"group: 1, name: '([^']+)', code: `([^`]+)`", SOURCE)


def test_every_timing_has_an_example():
    assert len(EXAMPLES) == SOURCE.count("name: '")
    timings = [compile_strategy(code).timing for _, code in EXAMPLES]
    assert {"gun_ici", "gecelik", "acilis", "kapanis"} == set(timings)


@pytest.mark.parametrize("code", [code for _, code in EXAMPLES], ids=[name for name, _ in EXAMPLES])
def test_example_runs_trades_and_does_not_look_ahead(code):
    checked, name = checked_code(code)
    assert name and code.startswith("# ")
    strategy = compile_strategy(checked)
    assert code_params(checked) == strategy.params  # Parametre arama bütün sayıları bulur
    prices = strategy.prepared(noisy(900))
    assert strategy.positions(prices).sum() > 0
    assert lookahead_dates(strategy, prices) == []


@pytest.mark.parametrize("code", [code for _, code in LAYERED], ids=[name for name, _ in LAYERED])
def test_layered_example_trades_in_every_layer(code):
    """Kaldıraç, vadeli ve opsiyon örnekleri (G-1222): her katman en az bir kez işlem yapar, sermaye bitmez."""
    prices = noisy(900)
    legs = compile_strategy(code).outcome(prices).legs
    result = run_layers(prices["close"], legs, 5, index_vol=pd.Series(20.0, index=prices.index))
    assert {at for at, _, _ in result.trades} == set(range(len(legs)))
    assert result.stats["ruined"] is None and result.stats["margin_calls"] == []


def test_layered_examples_cover_every_kind_of_layer():
    kinds = {leg.kind for _, code in LAYERED for leg in compile_strategy(code).outcome(noisy(300)).legs}
    assert kinds == {"spot", "vadeli", "opsiyon"}
