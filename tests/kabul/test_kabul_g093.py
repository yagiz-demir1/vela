"""G-093 kabul testi: Python stratejisini ayrı süreçte, sınırlarla çalıştırma (Claude yazdı, 01.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import sys
import time

import numpy as np
import pandas as pd
import pytest

import vela.strategies.sandbox as sandbox

from vela.strategies.python_strategy import compile_strategy  # noqa: E402

RSI_CODE = '''
import numpy as np

@strateji(ad="RSI dönüşü", parametreler={"alt": 30, "ust": 70})
def rsi_donus(f, g, p):
    r = g.rsi(14)
    return r < p.alt, r > p.ust
'''

LOOKAHEAD_CODE = '''
@strateji(ad="Yarını bilen")
def yarin(f, g, p):
    yarin = f.close.shift(-1)
    return (yarin > f.close).fillna(False), (yarin < f.close).fillna(False)
'''


def body(lines):
    return '@strateji(ad="deneme")\ndef s(f, g, p):\n' + "".join(f"    {line}\n" for line in lines)


def prices(n=300, seed=93):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-01", periods=n, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, n)))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1000.0}, index=index)


def test_result_matches_compile_strategy_in_the_same_process():
    data = prices()
    result = sandbox.run_strategy_code(RSI_CODE, data, params={"alt": 40})
    expected = compile_strategy(RSI_CODE).positions(data, alt=40)
    assert result["name"] == "RSI dönüşü"
    assert result["direction"] == "uzun"
    assert result["params"] == {"alt": 40, "ust": 70}
    pd.testing.assert_series_equal(result["positions"], expected, check_names=False)
    assert result["lookahead"] == []


def test_lookahead_is_reported():
    result = sandbox.run_strategy_code(LOOKAHEAD_CODE, prices())
    assert len(result["lookahead"]) > 0


def test_endless_loop_is_stopped_by_the_time_limit():
    started = time.monotonic()
    with pytest.raises(ValueError, match="zaman sınırı"):
        sandbox.run_strategy_code(body(["while True:", "    pass"]), prices(), timeout=3)
    assert time.monotonic() - started < 3 + 10  # süreç başlatma payı


@pytest.mark.parametrize("line, name", [
    ("import os", "os"),
    ("import subprocess", "subprocess"),
    ("from pathlib import Path", "pathlib"),
    ("import urllib.request", "urllib"),
])
def test_disallowed_imports_are_rejected_before_running(line, name):
    code = line + "\n\n" + body(["return f.close > 0, f.close < 0"])
    with pytest.raises(ValueError, match=f"İzin verilmeyen içe aktarma: {name}"):
        sandbox.run_strategy_code(code, prices())


@pytest.mark.parametrize("line", ["x = __import__('os')", "x = open('dosya.txt')", "x = eval('1')",
                                  "exec('x = 1')"])
def test_dynamic_escape_hatches_are_rejected(line):
    with pytest.raises(ValueError, match="İzin verilmeyen ad"):
        sandbox.run_strategy_code(body([line, "return f.close > 0, f.close < 0"]), prices())


def test_allowed_imports_work():
    code = "import math\nimport statistics\nimport pandas as pd\nimport numpy as np\n\n" + body(
        ["ok = f.close > math.sqrt(4)", "return ok, ~ok"])
    result = sandbox.run_strategy_code(code, prices())
    assert set(result["positions"].unique()) <= {0, 1}


def test_syntax_error_reports_the_line():
    with pytest.raises(ValueError, match="satır 3"):
        sandbox.run_strategy_code(body(["return f.close >"]), prices())


def test_strategy_errors_come_back_as_turkish_value_errors():
    with pytest.raises(ValueError, match="Bilinmeyen gösterge"):
        sandbox.run_strategy_code(body(["r = g.olmayan_gosterge(5)", "return r > 0, r < 0"]), prices())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="bellek sınırı Linux'ta denetlenir")
def test_memory_limit():
    code = body(["x = [1.0] * (10 ** 9)", "return f.close > 0, f.close < 0"])
    with pytest.raises(ValueError, match="bellek"):
        sandbox.run_strategy_code(code, prices(), memory_mb=512)


def test_parent_keeps_working_after_failures():
    with pytest.raises(ValueError):
        sandbox.run_strategy_code(body(["while True:", "    pass"]), prices(), timeout=2)
    result = sandbox.run_strategy_code(RSI_CODE, prices())
    assert result["name"] == "RSI dönüşü"
