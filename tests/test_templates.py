"""G-129: hazır stratejiler; ilk beş şablon yerleşik stratejiyle aynı pozisyonları verir (varsayılan parametrelerle).

G-200: 13 şablon, gruplar, parametre tanımları ve kod yazmadan parametre değiştirme (`render_code`).
"""

import numpy as np
import pandas as pd
import pytest

import vela.indicators.builtin  # noqa: F401  (yerleşik göstergeler kayda girer)
from vela.forward.journal import DEFAULT_PARAMS
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.rule_code import rules_to_code
from vela.strategies.sandbox import check_code
from vela.strategies.templates import GROUPS, TEMPLATES, render_code, template_list
from vela.ui.params import build_strategy

BUILTIN = {  # şablon → yerleşik strateji adı
    "ortalama-kesisimi": "ma_crossover",
    "rsi-donusu": "rsi_reversion",
    "momentum-12-1": "momentum_12_1",
    "bollinger-kirilimi": "bollinger_breakout",
    "macd": "macd",
}


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(11)
    n = 900
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.018, n)))
    index = pd.bdate_range("2020-01-01", periods=n)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1000.0}, index=index)


def test_keys_are_unique_and_every_builtin_has_a_template():
    keys = [item["key"] for item in TEMPLATES]
    assert len(set(keys)) == len(keys) == 13
    assert set(BUILTIN) <= set(keys)
    assert all(item["title"] and item["description"] and item["code"] for item in template_list())


@pytest.mark.parametrize("item", [t for t in TEMPLATES if t["key"] in BUILTIN], ids=list(BUILTIN))
def test_template_matches_the_builtin_strategy(item, prices):
    check_code(item["code"])
    strategy = compile_strategy(item["code"])
    builtin = build_strategy(BUILTIN[item["key"]], DEFAULT_PARAMS[BUILTIN[item["key"]]])
    expected = builtin(prices["close"])
    got = strategy.positions(prices)
    assert got.sum() > 0  # örnek veride en az bir gün içeride
    np.testing.assert_array_equal(got.to_numpy(), expected.to_numpy())
    assert lookahead_dates(strategy, prices) == []


# --- G-200 ---------------------------------------------------------------------------

@pytest.mark.parametrize("item", TEMPLATES, ids=[item["key"] for item in TEMPLATES])
def test_every_template_runs_without_lookahead_and_declares_its_params(item, prices):
    assert item["group"] in GROUPS
    assert item["how"] and item["weak"]  # nasıl çalışır, nerede zorlanır
    check_code(item["code"])
    strategy = compile_strategy(item["code"])
    assert strategy.name and strategy.direction == "uzun"
    # Formdaki parametreler koddaki sözlükle aynı (ad, sıra ve varsayılan değer).
    assert {p["key"]: p["default"] for p in item["params"]} == strategy.params
    assert list(strategy.params) == [p["key"] for p in item["params"]]
    for p in item["params"]:
        assert p["label"] and p["min"] <= p["default"] <= p["max"]
    got = strategy.positions(prices)
    assert 0 < got.sum() < len(got)  # örnek veride hem içeride hem nakitte gün var
    assert lookahead_dates(strategy, prices) == []


@pytest.mark.parametrize("item", TEMPLATES, ids=[item["key"] for item in TEMPLATES])
def test_render_code_writes_new_values_into_the_code(item, prices):
    values = {}
    for p in item["params"]:  # her parametre varsayılandan farklı, sınırların içinde
        value = p["min"] if p["default"] != p["min"] else p["max"]
        values[p["key"]] = value
    code = render_code(item["key"], values)
    check_code(code)
    strategy = compile_strategy(code)
    assert strategy.params == values
    assert all(isinstance(strategy.params[p["key"]], type(p["default"])) for p in item["params"])
    strategy.positions(prices)  # çalışır
    # Boş değer: varsayılan kalır.
    assert compile_strategy(render_code(item["key"], {})).params == compile_strategy(item["code"]).params


def test_render_code_rejects_bad_values():
    with pytest.raises(ValueError, match="Bilinmeyen hazır strateji"):
        render_code("yok", {})
    with pytest.raises(ValueError, match="en az 2"):
        render_code("ortalama-kesisimi", {"hizli": 1})
    with pytest.raises(ValueError, match="Bilinmeyen parametre"):
        render_code("ortalama-kesisimi", {"zzz": 3})
    with pytest.raises(ValueError, match="Kısa ortalama"):  # kısa ortalama uzundan kısa olmalı
        render_code("ortalama-kesisimi", {"hizli": 200, "yavas": 50})
    # Tam sayı parametresine kesirli sayı yuvarlanır.
    assert compile_strategy(render_code("rsi-donusu", {"pencere": 9.6})).params["pencere"] == 10


def test_texts_do_not_read_as_investment_advice():
    for item in TEMPLATES:
        text = " ".join([item["title"], item["description"], item["how"], item["weak"]]).lower()
        for word in ("tavsiye", "garanti", "kazandırır", "al sinyali", "sat sinyali"):
            assert word not in text, (item["key"], word)


@pytest.fixture(scope="module")
def uneven_prices():
    """Mumların boyu günden güne değişir: "bugün hariç" kanal gibi ayrıntılar da fark ettirir."""
    rng = np.random.default_rng(11)
    n = 3000
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.018, n)))
    high, low = 1 + np.abs(rng.normal(0, 0.01, (2, n)))
    return pd.DataFrame({"open": close, "high": close * high, "low": close / low, "close": close,
                         "volume": rng.uniform(500, 2000, n)}, index=pd.bdate_range("2010-01-01", periods=n))


@pytest.mark.parametrize("item", TEMPLATES, ids=[t["key"] for t in TEMPLATES])
def test_rules_give_the_same_positions_as_the_code(item, uneven_prices):
    """G-1642: "Kalıplarla backtest"te forma yazılan koşullar, kalıbın koduyla günü gününe aynıdır."""
    code = rules_to_code(item["title"], item["rules"]["entry"], item["rules"]["exit"])
    check_code(code)
    got = compile_strategy(code).positions(uneven_prices)
    assert got.any()
    pd.testing.assert_series_equal(got, compile_strategy(item["code"]).positions(uneven_prices), check_names=False)
