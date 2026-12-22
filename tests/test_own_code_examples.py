"""G-970: "Kendi stratejini yaz" kutusundaki hazır örnekler çalışır, işlem üretir ve geleceğe bakmaz."""

import re

import pytest

from test_sessions import noisy
from vela.research.own_code import checked_code
from vela.research.param_grid import code_params
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import STATIC_DIR

SOURCE = (STATIC_DIR / "js" / "own-code-examples.js").read_text(encoding="utf-8")
EXAMPLES = re.findall(r"name: '([^']+)', code: `([^`]+)`", SOURCE)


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
