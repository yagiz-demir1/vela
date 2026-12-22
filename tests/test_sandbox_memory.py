"""G-908: strateji kodunun bellek sınırı. Windows'ta da çalışır (`Windows programı` iş akışı bu dosyayı orada koşar):
eskiden sınır orada hiç konmuyordu, bütün belleği dolduran kod bilgisayarı kilitleyebiliyordu."""

import numpy as np
import pandas as pd
import pytest

from vela.strategies.sandbox import run_indicator_code, run_strategy_code, run_strategy_code_grid, run_strategy_code_many

LIMIT_MB = 1024
HEAD = 'import numpy as np\n@strateji(ad="Bellek", parametreler={"n": 1})\ndef b(f, g, p):\n'
# 3 GB: sınırsız çalışırsa GitHub'ın makinesinde (16 GB) başarılı olur, yani test sınırın kendisini ölçer.
GREEDY = HEAD + "    x = np.ones(3 * 1024 ** 3 // 8)\n    return f.close > x[0], f.close < x[1]\n"
MODEST = HEAD + "    x = np.ones(50 * 1024 ** 2 // 8)\n    return f.close > x[0], f.close < x[1]\n"


@pytest.fixture
def prices():
    index = pd.bdate_range("2023-01-02", periods=300, name="date")
    close = 100 + np.arange(300) * 0.1
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6}, index=index)


RUNNERS = {
    "tek": lambda code, prices: run_strategy_code(code, prices, timeout=60, memory_mb=LIMIT_MB),
    "evren": lambda code, prices: run_strategy_code_many(code, {"A": prices}, timeout=60, memory_mb=LIMIT_MB),
    "izgara": lambda code, prices: run_strategy_code_grid(code, prices, [{"n": 1}], timeout=60, memory_mb=LIMIT_MB),
}


@pytest.mark.parametrize("standby", ["0", "1"])
@pytest.mark.parametrize("runner", RUNNERS)
def test_code_over_the_memory_limit_is_stopped_and_modest_code_runs(prices, monkeypatch, runner, standby):
    monkeypatch.setenv("VELA_HAZIR_SUREC", standby)
    with pytest.raises(ValueError, match="bellek sınırı"):
        RUNNERS[runner](GREEDY, prices)
    assert RUNNERS[runner](MODEST, prices)["name"] == "Bellek"


def test_indicator_over_the_memory_limit_is_stopped(prices):
    code = ('import numpy as np\n@gosterge(ad="Bellek")\ndef b(f, g, p):\n'
            "    x = np.ones(3 * 1024 ** 3 // 8)\n    return f.close * x[0]\n")
    with pytest.raises(ValueError, match="bellek sınırı"):
        run_indicator_code(code, prices, timeout=60, memory_mb=LIMIT_MB)
