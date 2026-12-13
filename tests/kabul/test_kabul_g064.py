"""G-064 kabul testi: gösterge kayıt sistemi (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import inspect
import subprocess
import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

import vela.indicators.registry as registry
import vela.indicators.builtin  # noqa: F401

from vela.indicators.atr import atr  # noqa: E402
from vela.indicators.bollinger import bollinger  # noqa: E402
from vela.indicators.channels import donchian, keltner  # noqa: E402
from vela.indicators.macd import macd  # noqa: E402
from vela.indicators.moving_averages import ema, sma  # noqa: E402
from vela.indicators.oscillators import cci, stochastic, williams_r  # noqa: E402
from vela.indicators.rsi import rsi  # noqa: E402
from vela.indicators.trend import adx, ichimoku  # noqa: E402
from vela.indicators.volume import obv  # noqa: E402

PRICE_INPUTS = {"series", "close", "high", "low", "volume"}

# Gösterge adı → (fonksiyon, fiyat tablosundan girdileri seçen fonksiyon)
DIRECT = {
    "sma": (sma, lambda p: (p["close"],)),
    "ema": (ema, lambda p: (p["close"],)),
    "rsi": (rsi, lambda p: (p["close"],)),
    "macd": (macd, lambda p: (p["close"],)),
    "bollinger": (bollinger, lambda p: (p["close"],)),
    "atr": (atr, lambda p: (p["high"], p["low"], p["close"])),
    "donchian": (donchian, lambda p: (p["high"], p["low"])),
    "keltner": (keltner, lambda p: (p["high"], p["low"], p["close"])),
    "stochastic": (stochastic, lambda p: (p["high"], p["low"], p["close"])),
    "williams_r": (williams_r, lambda p: (p["high"], p["low"], p["close"])),
    "cci": (cci, lambda p: (p["high"], p["low"], p["close"])),
    "adx": (adx, lambda p: (p["high"], p["low"], p["close"])),
    "ichimoku": (ichimoku, lambda p: (p["high"], p["low"], p["close"])),
    "obv": (obv, lambda p: (p["close"], p["volume"])),
}

DISPLAY = {
    "rsi": ("panel", (30, 70)),
    "stochastic": ("panel", (20, 80)),
    "williams_r": ("panel", (-20, -80)),
    "cci": ("panel", (-100, 100)),
    "adx": ("panel", (25,)),
    "macd": ("panel", ()),
    "atr": ("panel", ()),
    "obv": ("panel", ()),
    "sma": ("fiyat", ()),
    "ema": ("fiyat", ()),
    "bollinger": ("fiyat", ()),
    "donchian": ("fiyat", ()),
    "keltner": ("fiyat", ()),
    "ichimoku": ("fiyat", ()),
}


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(64)
    n = 320
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, n)))
    spread = np.abs(rng.normal(0, 0.008, n)) * close
    index = pd.bdate_range("2024-01-01", periods=n, name="date")
    return pd.DataFrame({
        "open": close * (1 + rng.normal(0, 0.002, n)),
        "high": close + spread,
        "low": close - spread,
        "close": close,
        "volume": rng.integers(1_000, 10_000, n).astype(float),
    }, index=index)


def defaults(name):
    return {key: spec["default"] for key, spec in registry.get(name).param_specs.items()}


def test_all_14_builtin_indicators_registered():
    assert set(DIRECT) <= set(registry.names())


@pytest.mark.parametrize("name", sorted(DIRECT))
def test_param_names_match_function(name):
    func, _ = DIRECT[name]
    expected = {p for p in inspect.signature(func).parameters if p not in PRICE_INPUTS}
    assert set(registry.get(name).param_specs) == expected
    for spec in registry.get(name).param_specs.values():
        assert "default" in spec


@pytest.mark.parametrize("name", sorted(DIRECT))
def test_compute_with_defaults_is_identical_to_direct_call(name, prices):
    func, inputs = DIRECT[name]
    result = registry.compute(name, prices)
    expected = func(*inputs(prices), **defaults(name))
    defn = registry.get(name)
    assert isinstance(result, pd.DataFrame)
    assert list(result.columns) == list(defn.outputs)
    if isinstance(expected, pd.Series):
        assert len(defn.outputs) == 1
        pd.testing.assert_series_equal(result[defn.outputs[0]], expected, check_names=False, check_exact=True)
    else:
        # Sütun sırası serbest (ilk çıktı kural kurucunun varsayılan sütunudur); değerler bit bit aynı.
        assert set(defn.outputs) == set(expected.columns)
        pd.testing.assert_frame_equal(result, expected[list(defn.outputs)], check_exact=True)


@pytest.mark.parametrize(("name", "column"), [("adx", "adx"), ("stochastic", "k"), ("macd", "macd")])
def test_old_rules_without_column_keep_their_meaning(name, column, prices):
    """G-042'deki kural kurucu sütun verilmeyince bu sütunları kullanıyordu; kayıtlı kurallar aynı sonucu vermeli
    (inceleme, 29.11: ADX'in ilk çıktısı plus_di olunca "adx > 25" kuralı sessizce +DI'ya dönüyordu)."""
    from vela.strategies.rules import IndicatorSpec, indicator_series

    assert registry.get(name).outputs[0] == column
    func, inputs = DIRECT[name]
    pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec(name)),
                                   func(*inputs(prices))[column], check_names=False, check_exact=True)


def test_indicator_names_function_and_list_are_plain_lists():
    """Arayüz INDICATOR_NAMES.index("rsi") çağırır; liste içe aktarınca dolu olmalı (inceleme, 29.11)."""
    from vela.strategies import rules

    assert type(rules.INDICATOR_NAMES) is list
    assert rules.INDICATOR_NAMES.index("rsi") > 0
    assert rules.indicator_names()[0] == "close"


def test_compute_passes_given_params(prices):
    pd.testing.assert_series_equal(registry.compute("rsi", prices, window=7)["rsi"], rsi(prices["close"], 7),
                                   check_names=False, check_exact=True)
    result = registry.compute("macd", prices, fast=5)  # eksik olanlar varsayılandan
    expected = macd(prices["close"], **{**defaults("macd"), "fast": 5})
    pd.testing.assert_frame_equal(result, expected, check_exact=True)


def test_rsi_example_from_task(prices):
    assert list(registry.compute("rsi", prices).columns) == ["rsi"]
    assert tuple(registry.get("rsi").levels) == (30, 70)


@pytest.mark.parametrize("name", sorted(DISPLAY))
def test_display_and_levels(name):
    display, levels = DISPLAY[name]
    defn = registry.get(name)
    assert defn.display == display
    assert sorted(defn.levels) == sorted(levels)  # sıra serbest (RSI'nın sırası ayrıca test ediliyor)


def test_unknown_indicator_and_bad_params_raise(prices):
    with pytest.raises(ValueError):
        registry.get("yok_boyle_gosterge")
    with pytest.raises(ValueError):
        registry.compute("yok_boyle_gosterge", prices)
    with pytest.raises(ValueError):
        registry.compute("rsi", prices, pencere=14)  # bilinmeyen parametre
    spec = registry.get("rsi").param_specs["window"]
    with pytest.raises(ValueError):
        registry.compute("rsi", prices, window=spec["max"] + 1)
    with pytest.raises(ValueError):
        registry.compute("rsi", prices, window=spec["min"] - 1)


def test_rule_builder_uses_registry(prices):
    from vela.strategies.rules import INDICATOR_NAMES, IndicatorSpec, indicator_series

    assert INDICATOR_NAMES[0] == "close"
    assert set(DIRECT) <= set(INDICATOR_NAMES)
    pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec("rsi", {"window": 9})),
                                   rsi(prices["close"], 9), check_names=False, check_exact=True)
    first_bollinger = registry.get("bollinger").outputs[0]
    pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec("bollinger")),
                                   registry.compute("bollinger", prices)[first_bollinger], check_names=False)


def test_plugin_indicator_is_usable_everywhere(tmp_path):
    """Eklenti ayrı bir süreçte yüklenir; böylece kayıt bu test oturumunda kirlenmez."""
    pkg = tmp_path / "kabul_eklentileri"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "iki_kat.py").write_text(textwrap.dedent("""\
        import pandas as pd
        from vela.indicators.registry import IndicatorDef, register

        def iki_kat(prices, carpan=2.0):
            return pd.DataFrame({"iki_kat": prices["close"] * carpan})

        register(IndicatorDef("iki_kat", iki_kat,
                              {"carpan": {"type": "float", "min": 0.5, "max": 5.0, "step": 0.5, "default": 2.0}},
                              ["iki_kat"], "fiyat"))
        """), encoding="utf-8")
    script = textwrap.dedent(f"""\
        import sys
        sys.path.insert(0, {str(tmp_path)!r})
        import pandas as pd
        import vela.indicators.builtin  # noqa: F401
        from vela.indicators import registry
        loaded = registry.load_plugins("kabul_eklentileri")
        assert "iki_kat" in loaded, loaded
        assert "iki_kat" in registry.names()
        prices = pd.DataFrame({{"open": [1.0, 2.0], "high": [1.0, 2.0], "low": [1.0, 2.0],
                                "close": [1.0, 2.0], "volume": [1.0, 1.0]}})
        assert registry.compute("iki_kat", prices)["iki_kat"].tolist() == [2.0, 4.0]
        try:
            registry.compute("iki_kat", prices, carpan=9.0)
        except ValueError:
            pass
        else:
            raise AssertionError("max dışı değer kabul edildi")
        from vela.strategies.rules import IndicatorSpec, indicator_series
        assert indicator_series(prices, IndicatorSpec("iki_kat", {{"carpan": 3.0}})).tolist() == [3.0, 6.0]
        print("tamam")
        """)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert proc.stdout.strip().endswith("tamam")
