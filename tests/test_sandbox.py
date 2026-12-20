"""Korumalı strateji çalıştırma ortamı (sandbox) testleri (G-093)."""

import sys
import numpy as np
import pandas as pd
import pytest

from vela.strategies import sandbox


def sample_prices(n=100):
    idx = pd.bdate_range("2024-01-01", periods=n, name="date")
    c = 100.0 + np.arange(n)
    return pd.DataFrame(
        {"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0},
        index=idx,
    )


def test_check_code_disallows_forbidden_imports():
    code = "import os\n\n@strateji(ad='test')\ndef s(f, g, p): return f.close > 0, f.close < 0"
    with pytest.raises(ValueError, match="İzin verilmeyen içe aktarma: os"):
        sandbox.check_code(code)

    code_from = "from sys import argv\n\n@strateji(ad='test')\ndef s(f, g, p): return f.close > 0, f.close < 0"
    with pytest.raises(ValueError, match="İzin verilmeyen içe aktarma: sys"):
        sandbox.check_code(code_from)


def test_check_code_disallows_forbidden_names():
    names = ["open", "eval", "exec", "compile", "__import__", "importlib"]
    for name in names:
        code = f"@strateji(ad='test')\ndef s(f, g, p):\n    {name}('x')\n    return f.close > 0, f.close < 0"
        with pytest.raises(ValueError, match="İzin verilmeyen ad"):
            sandbox.check_code(code)


def test_check_code_allows_open_price_attribute_but_not_open_call():
    """f.open açılış fiyatıdır (G-085); sadece open(...) çağrısı yasak (G-103'te bulunan hata)."""
    sandbox.check_code("@strateji(ad='Boşluk')\ndef b(f, g, p):\n    return f.open > f.close.shift(1), f.close < f.open")
    for code in ("x = open('dosya.txt')", "x = f.eval('1')", "x = pd.io.common.__import__"):
        with pytest.raises(ValueError, match="İzin verilmeyen ad"):
            sandbox.check_code(f"@strateji(ad='t')\ndef s(f, g, p):\n    {code}\n    return f.close > 0, f.close < 0")


def test_check_code_reports_syntax_error():
    code = "@strateji(ad='test')\ndef s(f, g, p):\n    return f.close >\n"
    with pytest.raises(ValueError, match="satır 3"):
        sandbox.check_code(code)


def test_check_code_allowed_imports_pass():
    code = """
import math
import statistics
import numpy as np
import pandas as pd

@strateji(ad="İzinli")
def izinli(f, g, p):
    return f.close > 0, f.close < 0
"""
    sandbox.check_code(code)


def test_run_strategy_code_basic_execution():
    code = """
@strateji(ad="Basit", parametreler={"esik": 105})
def basit(f, g, p):
    return f.close > p.esik, f.close < p.esik
"""
    df = sample_prices(20)
    res = sandbox.run_strategy_code(code, df, params={"esik": 110})
    assert res["name"] == "Basit"
    assert res["direction"] == "uzun"
    assert res["params"] == {"esik": 110}
    assert isinstance(res["positions"], pd.Series)
    assert len(res["positions"]) == len(df)
    assert isinstance(res["lookahead"], list)


def test_run_strategy_code_timeout():
    code = """
@strateji(ad="Sonsuz")
def sonsuz(f, g, p):
    while True:
        pass
    return f.close > 0, f.close < 0
"""
    df = sample_prices(20)
    with pytest.raises(ValueError, match="zaman sınırı"):
        sandbox.run_strategy_code(code, df, timeout=1.0)


def test_run_strategy_code_runtime_error_passed_through():
    code = """
@strateji(ad="Hata")
def hata(f, g, p):
    x = 1 / 0
    return f.close > 0, f.close < 0
"""
    df = sample_prices(20)
    with pytest.raises(ValueError, match="division by zero"):
        sandbox.run_strategy_code(code, df)


def test_run_strategy_code_lookahead_reported():
    code = """
@strateji(ad="Lookahead")
def la(f, g, p):
    yarin = f.close.shift(-1)
    return (yarin > f.close).fillna(False), (yarin < f.close).fillna(False)
"""
    df = sample_prices(100)
    res = sandbox.run_strategy_code(code, df)
    assert len(res["lookahead"]) > 0


def test_subsequent_runs_work_after_failure():
    code_err = """
@strateji(ad="Hata")
def h(f, g, p):
    return f.close > 0, f.close < 0
"""
    df = sample_prices(20)
    with pytest.raises(ValueError):
        sandbox.run_strategy_code("@strateji(ad='err')\ndef e(f, g, p):\n    while True: pass", df, timeout=1.0)

    res = sandbox.run_strategy_code(code_err, df)
    assert res["name"] == "Hata"


# --- G-112: parametre ızgarası ----------------------------------------------------------------------

GRID_CODE = ('@strateji(ad="Kesişim", parametreler={"hizli": 5, "yavas": 20})\ndef k(f, g, p):\n'
             '    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')


def _grid_prices(n=300):
    import numpy as np
    index = pd.bdate_range("2020-01-01", periods=n)
    close = pd.Series(100 + 10 * np.sin(np.arange(n) / 9.0) + np.arange(n) * 0.05, index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


def test_grid_runs_every_combination_in_order():
    prices = _grid_prices()
    combos = [{"hizli": 5, "yavas": 20}, {"hizli": 10}, {}]
    out = sandbox.run_strategy_code_grid(GRID_CODE, prices, combos)
    assert out["name"] == "Kesişim" and out["direction"] == "uzun" and out["params"] == {"hizli": 5, "yavas": 20}
    assert [r["params"] for r in out["results"]] == [{"hizli": 5, "yavas": 20}, {"hizli": 10, "yavas": 20},
                                                      {"hizli": 5, "yavas": 20}]
    assert all(r["error"] is None and len(r["positions"]) == len(prices) for r in out["results"])
    single = sandbox.run_strategy_code(GRID_CODE, prices, params={"hizli": 10})
    pd.testing.assert_series_equal(out["results"][1]["positions"], single["positions"])
    assert not out["results"][0]["positions"].equals(out["results"][1]["positions"])  # parametre sonucu değiştirir
    assert list(out["lookahead"]) == []


def test_grid_keeps_going_when_one_combination_fails():
    out = sandbox.run_strategy_code_grid(GRID_CODE, _grid_prices(), [{"hizli": 0}, {"hizli": 5}])
    assert out["results"][0]["positions"] is None and out["results"][0]["error"]
    assert out["results"][1]["error"] is None


def test_grid_rejects_unknown_parameters_empty_grids_and_bad_code():
    prices = _grid_prices()
    with pytest.raises(ValueError, match="'yok' adında parametre yok; tanımlı parametreler: hizli, yavas"):
        sandbox.run_strategy_code_grid(GRID_CODE, prices, [{"yok": 1}])
    with pytest.raises(ValueError, match="En az bir parametre kombinasyonu"):
        sandbox.run_strategy_code_grid(GRID_CODE, prices, [])
    with pytest.raises(ValueError, match="hiçbir kombinasyonda çalışmadı"):
        sandbox.run_strategy_code_grid(GRID_CODE, prices, [{"hizli": 0}, {"yavas": 0}])
    with pytest.raises(ValueError, match="İzin verilmeyen içe aktarma: os"):
        sandbox.run_strategy_code_grid("import os\n" + GRID_CODE, prices, [{}])


def test_grid_reports_lookahead():
    code = ('@strateji(ad="Yarın", parametreler={"n": 1})\ndef y(f, g, p):\n'
            '    return f.close.shift(-p.n) > f.close, f.close.shift(-p.n) < f.close\n')
    out = sandbox.run_strategy_code_grid(code, _grid_prices(), [{"n": 1}])
    assert len(out["lookahead"]) > 0



# --- Hazır bekleyen süreç (G-182) ---------------------------------------------------------------------------------

SIMPLE = '@strateji(ad="Basit", parametreler={"esik": 105})\ndef basit(f, g, p):\n    return f.close > p.esik, f.close < p.esik\n'
# Kullanıcı kodu modül durumunu değiştirir; bir sonraki çalıştırma bunu görmemeli (süreç tek kullanımlık).
DIRTY = ('import pandas as pd\n@strateji(ad="Kirli")\ndef kirli(f, g, p):\n    pd.vela_izi = 1\n'
         '    return f.close > 0, f.close < 0\n')
CHECK = ('import pandas as pd\n@strateji(ad="Bak")\ndef bak(f, g, p):\n    iz = 1 if hasattr(pd, "vela_izi") else 0\n'
         '    return f.close > 0 if iz == 0 else f.close < 0, f.close < 0\n')


def _standby_pid():
    entry = sandbox._standby
    return None if entry is None else entry[0].pid


def test_next_run_uses_the_waiting_process_and_a_new_one_takes_its_place(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.stop_standby()
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    waiting = sandbox._standby[0]
    assert waiting.is_alive()
    res = sandbox.run_strategy_code(SIMPLE, sample_prices(20), params={"esik": 110})
    assert res["params"] == {"esik": 110}
    assert sandbox.last_pid == waiting.pid  # iş bekleyen süreçte çalıştı
    waiting.join(timeout=5)
    assert not waiting.is_alive()  # kullanılan süreç kapandı (tek kullanımlık)
    assert _standby_pid() not in (None, waiting.pid)  # yerine yenisi bekliyor
    sandbox.stop_standby()
    assert sandbox._standby is None


def test_user_code_does_not_leak_into_the_next_run(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.run_strategy_code(DIRTY, sample_prices(20))
    res = sandbox.run_strategy_code(CHECK, sample_prices(20))
    assert bool(res["positions"].iloc[-1] > 0)  # pd.vela_izi yok: temiz süreç


def test_waiting_process_is_dropped_when_environment_changes(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    old = sandbox._standby[0]
    monkeypatch.setenv("VELA_DENEME_ORTAMI", "degisti")  # ör. testlerde klasör yolları
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    old.join(timeout=5)
    assert not old.is_alive() and old.exitcode != 0  # iş almadan kapatıldı
    assert sandbox.last_pid != old.pid
    assert sandbox._standby[2][0]["VELA_DENEME_ORTAMI"] == "degisti"


def test_timeout_and_errors_still_work_with_the_waiting_process(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))  # hazır süreç oluşur
    loop = '@strateji(ad="Sonsuz")\ndef s(f, g, p):\n    while True:\n        pass\n'
    with pytest.raises(ValueError, match="zaman sınırı"):
        sandbox.run_strategy_code(loop, sample_prices(20), timeout=1.0)
    with pytest.raises(ValueError, match="sıfır|zero|division"):
        sandbox.run_strategy_code('@strateji(ad="H")\ndef h(f, g, p):\n    return 1 / 0, None\n', sample_prices(20))
    assert sandbox.run_strategy_code(SIMPLE, sample_prices(20))["name"] == "Basit"


def test_waiting_process_can_be_turned_off(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    waiting = sandbox._standby[0]
    monkeypatch.setenv(sandbox.STANDBY_ENV, "0")
    assert sandbox.run_strategy_code(SIMPLE, sample_prices(20))["name"] == "Basit"
    assert sandbox._standby is None
    waiting.join(timeout=5)
    assert not waiting.is_alive()  # kapatılınca bekleyen süreç de kapanır


def test_waiting_process_is_dropped_when_working_folder_changes(monkeypatch, tmp_path):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    old = sandbox._standby[0]
    monkeypatch.chdir(tmp_path)
    sandbox.run_strategy_code(SIMPLE, sample_prices(20))
    old.join(timeout=5)
    assert not old.is_alive() and old.exitcode != 0
    assert sandbox._standby[2][1] == str(tmp_path)


# --- Art arda birkaç iş için önceden ısıtma (G-246) -------------------------------------------------------------

def _extra_pids():
    return [entry[0].pid for entry in sandbox._extra]


def test_prewarm_opens_waiting_processes_and_sequential_runs_use_them(monkeypatch):
    """Karşılaştırma gibi art arda N iş çalıştıran istek N süreci baştan, aynı anda açar: her iş kendi (tek
    kullanımlık) sürecinde çalışır ama ikinci ve sonraki işler yeni süreç açılmasını beklemez."""
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.stop_standby()
    sandbox.prewarm(3)
    warm = [sandbox._standby[0].pid, *_extra_pids()]
    assert len(set(warm)) == 3
    used = []
    for _ in range(3):
        assert sandbox.run_strategy_code(SIMPLE, sample_prices(20))["name"] == "Basit"
        used.append(sandbox.last_pid)
    assert used == warm  # sırayla, her biri bir kez
    assert _extra_pids() == []
    assert _standby_pid() not in (None, *warm)  # sonraki istek için yine bir süreç bekliyor
    sandbox.stop_standby()


def test_prewarm_keeps_isolation_between_runs(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.stop_standby()
    sandbox.prewarm(2)
    sandbox.run_strategy_code(DIRTY, sample_prices(20))
    res = sandbox.run_strategy_code(CHECK, sample_prices(20))
    assert bool(res["positions"].iloc[-1] > 0)  # önceki işin izi yok
    sandbox.stop_standby()


def test_prewarm_is_capped_counts_existing_and_can_be_released(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.stop_standby()
    sandbox.prewarm(50)
    assert 1 + len(sandbox._extra) == sandbox.MAX_WARM
    before = [sandbox._standby[0].pid, *_extra_pids()]
    sandbox.prewarm(2)  # zaten yeterince var: yeni süreç açılmaz
    assert [sandbox._standby[0].pid, *_extra_pids()] == before
    extras = [entry[0] for entry in sandbox._extra]
    sandbox.release_extra()  # istek bitti: kullanılmayan fazlalar kapanır, bir tane bekler
    assert sandbox._extra == [] and _standby_pid() == before[0]
    for process in extras:
        process.join(timeout=5)
        assert not process.is_alive()
    sandbox.stop_standby()
    assert sandbox._standby is None


def test_prewarm_does_nothing_when_turned_off(monkeypatch):
    sandbox.stop_standby()
    monkeypatch.setenv(sandbox.STANDBY_ENV, "0")
    sandbox.prewarm(3)
    assert sandbox._standby is None and sandbox._extra == []


def test_stale_extra_processes_are_dropped_when_environment_changes(monkeypatch):
    monkeypatch.delenv(sandbox.STANDBY_ENV, raising=False)
    sandbox.stop_standby()
    sandbox.prewarm(3)
    old = [sandbox._standby[0], *(entry[0] for entry in sandbox._extra)]
    monkeypatch.setenv("VELA_DENEME_ORTAMI", "degisti")
    for _ in range(2):
        assert sandbox.run_strategy_code(SIMPLE, sample_prices(20))["name"] == "Basit"
        assert sandbox.last_pid not in [process.pid for process in old]  # eski ortamla açılan süreç iş almaz
    for process in old:
        process.join(timeout=5)
        assert not process.is_alive()
    sandbox.stop_standby()


# --- G-907: strateji kodu dosya okuyamaz, yazamaz, kod çalıştıramaz ---------------------------------------------

def _wrap(line: str) -> str:
    return f"@strateji(ad='t')\ndef s(f, g, p):\n    {line}\n    return f.close > 0, f.close < 0"


DANGEROUS = [
    'x = pd.read_csv("a")', 'x = pd.read_pickle("a")', 'x = pd.read_parquet("a")', 'x = np.load("a")',
    'np.save("a", f.close)', 'np.savetxt("a", [1])', 'x = np.fromfile("a")', 'f.close.to_csv("a")',
    'f.close.to_pickle("a")', 'f.close.to_string("a")', 'f.close.values.tofile("a")', 'f.close.values.dump("a")',
    'x = pd.HDFStore("a")', 'x = pd.ExcelWriter("a")', 'x = np.DataSource()', 'x = pd.io', 'x = np.lib',
    'x = ().__class__', 'x = f.__dict__', 'x = f._y', 'x = getattr(f, "close")', 'setattr(f, "x", 1)',
    'delattr(f, "x")', 'x = globals()', 'x = locals()', 'x = vars()', 'x = __builtins__', 'breakpoint()',
    'x = input()', 'x = __name__',
]


@pytest.mark.parametrize("line", DANGEROUS)
def test_check_code_rejects_file_access_and_escapes(line):
    with pytest.raises(ValueError, match="İzin verilmeyen"):
        sandbox.check_code(_wrap(line))


@pytest.mark.parametrize("line", [
    "x = f.close.to_numpy()", "x = f.close.tolist()", "x = f.close.to_list()", 'x = pd.to_datetime(["2024-01-02"])',
    'x = pd.to_numeric(["1"])', "x = f.close.to_frame()", "x = f.open > f.close", "x = np.where(f.close > 0, 1, 0)",
])
def test_check_code_still_allows_normal_strategy_code(line):
    sandbox.check_code("import math\nimport numpy as np\nfrom pandas import Series\n" + _wrap(line))


def test_compiled_code_has_no_dangerous_builtins_even_without_the_ast_check():
    """AST denetimi atlatılsa bile (doğrudan compile_strategy) çalışma anında tehlikeli yerleşikler yoktur."""
    from vela.strategies.python_strategy import compile_strategy

    for name in ("open", "getattr", "eval", "exec", "compile", "globals", "vars", "input", "breakpoint"):
        with pytest.raises(ValueError, match="(not defined|tanımlı değil)"):
            compile_strategy(f"x = {name}\n" + _wrap("pass"))
    for module in ("os", "sys", "subprocess", "importlib", "builtins"):
        with pytest.raises(ValueError, match="(İzin verilmeyen içe aktarma|import)"):
            compile_strategy(f"import {module}\n" + _wrap("pass"))
    strat = compile_strategy("import math\nimport numpy as np\nfrom pandas import Series\n" + _wrap("x = abs(-1)"))
    assert strat.name == "t"


def test_compiled_indicator_has_no_dangerous_builtins_either():
    from vela.indicators.custom import compile_indicator

    code = "x = {}\n@gosterge(ad='g')\ndef g(f, g, p):\n    return f.close\n"
    with pytest.raises(ValueError, match="(not defined|tanımlı değil)"):
        compile_indicator(code.format("open"))
    with pytest.raises(ValueError, match="(İzin verilmeyen içe aktarma|import)"):
        compile_indicator("import os\n" + code.format("1"))


def test_run_strategy_code_cannot_read_a_file(tmp_path):
    secret = tmp_path / "gizli.csv"
    secret.write_text("a\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="İzin verilmeyen"):
        sandbox.run_strategy_code(_wrap(f"x = pd.read_csv({str(secret)!r})"), sample_prices(20))


@pytest.mark.parametrize("line", [
    "from pandas import read_csv", "from numpy import load, save", "from statistics import __builtins__ as b",
    "import numpy.f2py", "import pandas.io.common", "from numpy.lib import npyio", "from pandas import *",
    "from math import open",
])
def test_check_code_rejects_forbidden_import_forms(line):
    """CodeRabbit (#514): içe aktarılan adlar ve alt modüller de denetlenir."""
    with pytest.raises(ValueError, match="İzin verilmeyen içe aktarma"):
        sandbox.check_code(line + "\n" + _wrap("pass"))


def test_runtime_import_rejects_forbidden_names_and_submodules():
    from vela.strategies.python_strategy import compile_strategy

    for line in ("from statistics import __builtins__ as b", "from pandas import read_csv", "import numpy.f2py"):
        with pytest.raises(ValueError, match="İzin verilmeyen içe aktarma"):
            compile_strategy(line + "\n" + _wrap("pass"))
    compile_strategy("from pandas import Series\nimport numpy.linalg\n" + _wrap("x = issubclass(bool, int)"))
