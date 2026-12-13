"""G-132 kabul testi: kendi göstergesini Python'la yazmak, derleme ve hesap (Claude yazdı, 06.12).


"""

import numpy as np
import pandas as pd
import pytest

import vela.indicators.custom as custom

import vela.indicators.builtin  # noqa: E402,F401
from vela.indicators import registry  # noqa: E402
from vela.strategies.sandbox import check_code  # noqa: E402

SMOOTH_RSI = '''@gosterge(ad="Yumuşak RSI", parametreler={"n": 14, "yumusatma": 3}, panel="alt", seviyeler=[30, 70])
def yumusak_rsi(f, g, p):
    return g.rsi(p.n).rolling(p.yumusatma).mean()
'''
CHANNEL = '''@gosterge(ad="Kanal", parametreler={"n": 20, "k": 1.5}, panel="fiyat")
def kanal(f, g, p):
    orta = f.close.rolling(p.n).mean()
    sapma = f.close.rolling(p.n).std()
    return {"ust": orta + p.k * sapma, "orta": orta, "alt": orta - p.k * sapma}
'''


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(3)
    n = 300
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    index = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": rng.integers(1_000, 5_000, n).astype(float)}, index=index)


def test_single_output_indicator(prices):
    check_code(SMOOTH_RSI)
    ind = custom.compile_indicator(SMOOTH_RSI)
    assert ind.name == "Yumuşak RSI"
    assert ind.params == {"n": 14, "yumusatma": 3}
    assert ind.panel == "alt" and ind.levels == (30.0, 70.0)
    out = ind.compute(prices)
    assert list(out.columns) == ["deger"] and out.index.equals(prices.index) and out["deger"].dtype == np.float64
    expected = registry.compute("rsi", prices, window=14).iloc[:, 0].rolling(3).mean()
    np.testing.assert_allclose(out["deger"].to_numpy(), expected.to_numpy(), equal_nan=True)
    other = ind.compute(prices, n=5)  # parametre geçersiz kılınır
    expected5 = registry.compute("rsi", prices, window=5).iloc[:, 0].rolling(3).mean()
    np.testing.assert_allclose(other["deger"].to_numpy(), expected5.to_numpy(), equal_nan=True)


def test_several_outputs_keep_their_order_and_defaults(prices):
    ind = custom.compile_indicator(CHANNEL)
    assert ind.panel == "fiyat" and ind.levels == ()
    out = ind.compute(prices)
    assert list(out.columns) == ["ust", "orta", "alt"]
    assert (out["ust"].dropna() >= out["alt"].dropna()).all()
    plain = custom.compile_indicator('@gosterge(ad="Kapanış")\ndef k(f, g, p):\n    return f.close\n')
    assert plain.params == {} and plain.panel == "alt" and plain.levels == ()


def test_param_specs_follow_the_default_types():
    specs = custom.compile_indicator(CHANNEL).param_specs()
    assert specs["n"]["type"] == "int" and specs["n"]["default"] == 20
    assert specs["k"]["type"] == "float" and specs["k"]["default"] == 1.5
    for spec in specs.values():
        assert spec["min"] < spec["default"] < spec["max"] and spec["step"] > 0


def test_boolean_series_become_zero_and_one(prices):
    ind = custom.compile_indicator('@gosterge(ad="Yükseldi")\ndef y(f, g, p):\n    return f.close > f.close.shift(1)\n')
    values = ind.compute(prices)["deger"]
    assert values.dtype == np.float64 and set(values.unique()) <= {0.0, 1.0}


@pytest.mark.parametrize("code,match", [
    ("def (", "Sözdizimi"),
    ("def k(f, g, p):\n    return f.close\n", "@gosterge"),
    ('@gosterge(ad="a")\ndef a(f, g, p):\n    return f.close\n@gosterge(ad="b")\ndef b(f, g, p):\n    return f.close\n', "Birden fazla"),
    ('@gosterge(ad="a", panel="yan")\ndef a(f, g, p):\n    return f.close\n', "yan"),
    ('@gosterge(ad="  ")\ndef a(f, g, p):\n    return f.close\n', "ad"),
    ('@gosterge(ad="a", parametreler={"n": "14"})\ndef a(f, g, p):\n    return f.close\n', "parametre"),
])
def test_compile_errors(code, match):
    with pytest.raises(ValueError, match=match):
        custom.compile_indicator(code)


@pytest.mark.parametrize("body,match", [
    ("return 5", "Series"),
    ("return f.close.iloc[:-1]", "fiyat verisi"),
    ('return f.close.astype(str)', "sayı"),
    ('return {"Üst!": f.close}', "Üst!"),
    ("return {}", "çıktı"),
    ("return {" + ", ".join(f'"c{i}": f.close' for i in range(9)) + "}", "çıktı"),
    ("return 1 / 0", "çalışırken"),
])
def test_compute_errors(prices, body, match):
    ind = custom.compile_indicator(f'@gosterge(ad="Hatalı")\ndef h(f, g, p):\n    {body}\n')
    with pytest.raises(ValueError, match=match):
        ind.compute(prices)


def test_unknown_parameter_is_rejected(prices):
    with pytest.raises(ValueError, match="Bilinmeyen parametre"):
        custom.compile_indicator(SMOOTH_RSI).compute(prices, pencere=3)


def test_lookahead_is_detected(prices):
    future = custom.compile_indicator('@gosterge(ad="Yarın")\ndef y(f, g, p):\n    return f.close.shift(-1)\n')
    assert len(custom.lookahead_dates(future, prices)) > 0
    assert custom.lookahead_dates(custom.compile_indicator(SMOOTH_RSI), prices) == []
