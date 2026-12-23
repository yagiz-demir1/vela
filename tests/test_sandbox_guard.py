"""G-1310: strateji ve gösterge kodu dosya okuyamaz, yazamaz, süreçten kaçamaz; dürüst kod çalışmaya devam eder.

Windows'ta da çalışır (`Windows programı` iş akışı bu dosyayı orada koşar). `raw_run` kodun metin denetimini atlar:
çalışma anı korumasının tek başına da yettiğini ölçer."""

import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from vela.engine.layers import Leg, leg_settings
from vela.strategies import guard, sandbox, transfer

RETURN = "\n    return f.close > 0, f.close < 0"


def wrap(body: str, top: str = "") -> str:
    return f"{top}\n@strateji(ad='t', parametreler={{'n': 2}})\ndef s(f, g, p):\n    {body}{RETURN}"


@pytest.fixture
def prices():
    index = pd.bdate_range("2023-01-02", periods=60, name="date")
    close = 100.0 + np.arange(60)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e6}, index=index)


def raw_run(code: str, prices: pd.DataFrame) -> dict:
    return sandbox._run_in_subprocess(sandbox._worker, (code, prices, None, 1024, None), 60)


# --- Kodun metni ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line", [
    'x = f.close.to_frame().query("close > 1")', "x = f.close.to_frame().style", "x = int.mro()", "x = q.gi_frame",
    "x = q.tb_frame", "x = q.f_globals", "x = q.f_builtins", "x = q.f_back", "x = f.close.to_numpy().ctypes",
    'x = "{0.__doc__}".format(f)', 'x = "{0:{1.__doc__}}".format(1, f)', 'x = "{0[__doc__]}".format(f)',
    "x = str.format", "x = p.kalip.format(f)", 'x = "{a}".format_map({})',
])
def test_check_code_rejects_text_evaluation_and_frames(line):
    with pytest.raises(ValueError, match="İzin verilmeyen ad"):
        sandbox.check_code(wrap(line))


@pytest.mark.parametrize("body", [
    "match f:\n        case Exception(args=a): pass",
    "match f:\n        case __x: pass",
    "match f:\n        case {'a': 1, **__x}: pass",
    "class A:\n        def __getattr__(self, name): return 1",
    "class A:\n        def __reduce__(self): return 1",
    "import math as __x",
    "x = dict(__x=1)",
])
def test_check_code_rejects_hidden_names_given_as_text(body):
    with pytest.raises(ValueError, match="İzin verilmeyen"):
        sandbox.check_code(wrap(body))


@pytest.mark.parametrize("body", [
    'x = f"{p.n:.2f}"', 'x = "{:.2f} {p.n}".format(1.0, p=p)', "x = f.close.agg('mean')", "x = p.test",
    "class A:\n        def __init__(self): self.x = 1\n        def __len__(self): return 1",
    "match p.n:\n        case 2: pass\n        case _: pass",
])
def test_check_code_still_allows_ordinary_python(body):
    sandbox.check_code(wrap(body))


# --- Çalışma anı: metin denetimi atlansa bile -------------------------------------------------------------------

@pytest.mark.parametrize("template", [
    "f.close.to_frame('a').query('@pd.read_csv(\"{path}\").a > 0')",
    "f.close.agg('to_' + 'csv', 0, '{path}')",
    "f.close.to_frame().apply('to_' + 'csv', 0, None, path_or_buf='{path}')",
    "f.close.groupby(f.close > 1).apply('to_' + 'csv')",
    "f.close.resample('ME').agg('__cl' + 'ass__')",
    "f.close.agg(['mean', 'to_' + 'csv'])",
    "f.close.groupby(f.close > 1).filter('to_' + 'csv')",
    "f.close.to_frame('a').assign(b=1).to_parquet('{path}2', partition_cols=['b'])",
    "pd.api.extensions", "pd.api.typing", "pd.tseries.holiday",
    "pd.show_versions(as_json='{path}')",
    "pd.set_option('plotting.backend', 'x')",
    "f.close.plot(backend='x')",
    "pd.core", "pd.errors.ctypes", "np.test", "np.ndarray((1,), dtype='O', buffer=bytes(8))",
])
def test_runtime_refuses_even_without_the_text_check(template, prices, tmp_path):
    path = tmp_path / "gizli.csv"
    path.write_text("a\n1\n", encoding="utf-8")
    msg = raw_run(wrap("x = " + template.replace("{path}", path.as_posix())), prices)
    assert not msg["ok"]
    assert any(text in msg["error"] for text in ("İzin verilmeyen ad", "has no attribute", "np.array")), msg["error"]
    assert path.read_text(encoding="utf-8") == "a\n1\n"


@pytest.mark.parametrize("call", ["to_csv('{path}')", "to_pickle('{path}')", "to_string('{path}')"])
def test_process_cannot_write_files(call, prices, tmp_path):
    path = tmp_path / "yeni.csv"
    msg = raw_run(wrap("f.close." + call.replace("{path}", path.as_posix())), prices)
    assert not msg["ok"] and guard.REFUSED in msg["error"]
    assert not path.exists()


def test_armed_process_refuses_files_network_and_programs(tmp_path, monkeypatch):
    """Kilitlenen süreçte gerçek Python çağrıları da reddedilir; göstergelerin program verisi sadece okunabilir."""
    monkeypatch.delenv("VELA_FAIZ_DIR")  # depodaki gerçek faiz dosyaları
    secret = tmp_path / "gizli.txt"
    secret.write_text("x", encoding="utf-8")
    script = f"""
import os, socket, subprocess, sys
from vela.strategies import guard
from vela.data import macro, rates
guard.prepare()
guard.arm()
rate = str(rates.default_rates_dir() / 'USD.csv')
path = {str(secret)!r}
tries = [lambda: open(path), lambda: open(path, "w"), lambda: os.open(path, os.O_RDONLY), lambda: os.listdir({str(tmp_path)!r}),
         lambda: os.remove(path), lambda: os.rename(path, path + "2"), lambda: os.system("echo x"),
         lambda: subprocess.run([sys.executable, "-c", "1"]), lambda: socket.create_connection(("127.0.0.1", 9)),
         lambda: open(os.__file__, "a"), lambda: open(rate, "a")]
for number, attempt in enumerate(tries):
    try:
        attempt()
    except PermissionError as exc:
        assert str(exc) == guard.REFUSED, (number, exc)
    else:
        raise SystemExit(f"{{number}} reddedilmedi")
assert open(rate).read()
print("tamam")
"""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}  # Windows iş akışında paket kurulu değil
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8", env=env)
    assert done.stdout.strip() == "tamam", done.stderr


# --- Dürüst kod -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, top", [
    ("x = f.close.rolling(5).agg(['mean', 'std'])['mean']", ""),
    ("x = f.close.groupby(f.close.index.year).transform('mean')", ""),
    ("x = f.close.groupby(f.close.index.month).agg('max')", ""),
    ("x = f.close.resample('W').last().reindex(f.close.index).ffill()", ""),
    ("x = f.close.to_frame('a').pivot_table(index='a', aggfunc='size')", ""),
    ("x = f.close.to_frame('a').agg({'a': 'mean'})", ""),
    ("x = f.close.tz_localize('Europe/Istanbul').tz_convert('America/New_York')", ""),
    ("x = np.random.default_rng(1).normal(size=3) @ np.linalg.inv(np.eye(3))", ""),
    ("x = isinstance(f.close.to_numpy(), np.ndarray) and not isinstance(1, np.ndarray)\n    assert x", ""),
    ("x = BDay(2), sqrt(4), mean([1, 2]), o.MonthEnd(1), default_rng(1)",
     "from pandas.tseries.offsets import BDay\nfrom math import sqrt\nfrom statistics import mean\n"
     "import pandas.tseries.offsets as o\nfrom numpy.random import default_rng"),
    ("x = pd.api.types.is_numeric_dtype(f.close), pd.offsets.BMonthEnd(1)", ""),
])
def test_ordinary_pandas_and_numpy_code_still_runs(body, top, prices):
    sandbox.run_strategy_code(wrap(body, top), prices, timeout=60)


def test_indicators_still_read_program_data(prices, monkeypatch):
    """Faiz gibi göstergeler veriyi alt süreçte dosyadan okur."""
    monkeypatch.delenv("VELA_FAIZ_DIR")  # depodaki gerçek faiz dosyaları
    code = "@gosterge(ad='t')\ndef s(f, g, p):\n    return g.faiz_usd()"
    assert sandbox.run_indicator_code(code, prices, timeout=60)["values"].iloc[:, 0].notna().any()


def test_indicator_code_is_guarded_too(prices, tmp_path):
    path = tmp_path / "yeni.csv"
    code = f"@gosterge(ad='t')\ndef s(f, g, p):\n    f.close.agg('to_' + 'csv', 0, {path.as_posix()!r})\n    return f.close"
    with pytest.raises(ValueError, match="İzin verilmeyen ad: to_csv"):
        sandbox.run_indicator_code(code, prices, timeout=60)
    assert not path.exists()


@pytest.mark.parametrize("params", ["{'__a__': 1}", "{'a b': 1}", "{'n': {'x': 1}}", "{'n': len}"])
def test_parameters_must_be_plain_names_and_values(params, prices):
    code = f"@strateji(ad='t', parametreler={params})\ndef s(f, g, p):\n    pass{RETURN}"
    with pytest.raises(ValueError, match="parametre"):
        sandbox.run_strategy_code(code, prices, timeout=60)


def test_parameters_changed_after_the_decorator_are_not_used(prices):
    code = f"P = {{'n': 2}}\n@strateji(ad='t', parametreler=P)\ndef s(f, g, p):\n    pass{RETURN}\nP['x'] = np.random.default_rng(1)"
    assert sandbox.run_strategy_code(code, prices, timeout=60)["params"] == {"n": 2}


# --- Sonucun ana sürece dönüşü ----------------------------------------------------------------------------------

def _sends(conn, value):
    conn.send(value)


@pytest.mark.parametrize("value", [
    {"ok": True, "x": pd.Series([1.0])}, {"ok": True, "x": np.float64(1)}, {"ok": True, "x": len}, ["ok"],
])
def test_parent_accepts_only_plain_data(value):
    with pytest.raises(ValueError, match="beklenmeyen veri"):
        sandbox._run_in_subprocess(_sends, (value,), 60)


def test_parent_accepts_plain_data():
    value = {"ok": True, "x": [1, 2.5, "a", None, (True, b"x")]}
    assert sandbox._run_in_subprocess(_sends, (value,), 60) == value


def test_packed_values_come_back_unchanged(prices):
    legs = [Leg("spot", prices["close"], rebalance=5), Leg("opsiyon", prices["close"], vol=prices["high"], call=True)]
    back = transfer.unpack_legs(transfer.pack_legs(legs), prices.index)
    for leg, other in zip(legs, back, strict=True):
        pd.testing.assert_series_equal(other.target, leg.target, check_names=False)
        assert leg_settings(other) == leg_settings(leg)
    pd.testing.assert_series_equal(back[1].vol, prices["high"], check_names=False)
    assert back[0].vol is None
    days = list(prices.index[[3, 7]])
    assert transfer.unpack_days(transfer.pack_days(days, prices.index), prices.index) == days
    pd.testing.assert_frame_equal(transfer.unpack_frame(transfer.pack_frame(prices), prices.index), prices)


@pytest.mark.parametrize("packed", [("|O", bytes(480)), ("<f8", b"123"), ("<f8", bytes(8)), 5, None])
def test_wrong_series_from_the_child_is_refused(packed, prices):
    with pytest.raises(ValueError, match="beklenmeyen veri"):
        transfer.unpack_series(packed, prices.index)


@pytest.mark.parametrize("worker, args", [
    (sandbox._worker, ("x = 1", None, None, 1024, None)), (sandbox._worker_many, ("x = 1", {}, None, 1024, 0, None)),
    (sandbox._worker_indicator, ("x = 1", None, None, 1024, False)),
])
def test_modules_are_loaded_before_the_memory_limit_and_the_lock(worker, args, monkeypatch):
    """Bellek sınırından sonra yüklenen modül yer bulamazsa geçerli strateji "bellek sınırı aşıldı" derdi."""
    order = []
    monkeypatch.setattr(guard, "prepare", lambda: order.append("hazırlık"))
    monkeypatch.setattr(sandbox, "_apply_memory_limit", lambda memory_mb: order.append("sınır"))
    monkeypatch.setattr(guard, "arm", lambda: order.append("kilit"))
    worker(SimpleNamespace(send=lambda value: order.append(value["ok"]), close=lambda: None), *args)
    assert order == ["hazırlık", "sınır", "kilit", False]
