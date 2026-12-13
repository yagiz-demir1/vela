"""G-126 kabul testi: kural kurucudan Python strateji kodu (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.strategies.rule_code as rule_code

import vela.indicators.builtin  # noqa: E402,F401  (yerleşik göstergeler kayda girer)
from vela.strategies.python_strategy import compile_strategy  # noqa: E402
from vela.strategies.rules import IndicatorSpec, Rule, rule_positions, rule_signal  # noqa: E402
from vela.strategies.sandbox import check_code  # noqa: E402


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(7)
    n = 400
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    high = close * (1 + rng.uniform(0, 0.02, n))
    low = close * (1 - rng.uniform(0, 0.02, n))
    open_ = low + (high - low) * rng.uniform(0, 1, n)
    volume = rng.integers(1_000, 10_000, n).astype(float)
    index = pd.bdate_range("2023-01-02", periods=n)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=index)


def ind(name, column=None, **params):
    return {"name": name, "params": params, "column": column}


def rule(left, op, right):
    return {"left": left, "op": op, "right": right}


def to_rule(d):
    def spec(s):
        return IndicatorSpec(s["name"], dict(s.get("params") or {}), s.get("column"))
    right = d["right"] if isinstance(d["right"], (int, float)) else spec(d["right"])
    return Rule(spec(d["left"]), d["op"], right)


def test_single_rule_pair_matches_rule_positions(prices):
    entry = rule(ind("sma", window=20), "crosses_above", ind("sma", window=50))
    exit_ = rule(ind("sma", window=20), "crosses_below", ind("sma", window=50))
    code = rule_code.rules_to_code("Ortalama kesişimi", [entry], [exit_])
    check_code(code)
    strategy = compile_strategy(code)
    assert strategy.name == "Ortalama kesişimi"
    assert strategy.direction == "uzun"
    expected = rule_positions(prices, to_rule(entry), to_rule(exit_))
    pd.testing.assert_series_equal(strategy.positions(prices), expected, check_names=False)


@pytest.mark.parametrize("entry,exit_", [
    (rule(ind("rsi", window=14), "<", 30), rule(ind("rsi", window=14), ">", 70)),
    (rule(ind("close"), "crosses_above", ind("bollinger", "upper", window=20, k=2.0)),
     rule(ind("close"), "crosses_below", ind("bollinger", "mid", window=20, k=2.0))),
    (rule(ind("macd", "macd", fast=12, slow=26, signal=9), ">", ind("macd", "signal", fast=12, slow=26, signal=9)),
     rule(ind("macd"), "<", 0)),  # sütunsuz çok çıktılı gösterge: ilk çıktı (macd)
    (rule(ind("close"), ">", ind("donchian", "mid")), rule(ind("stochastic", "k"), "crosses_below", 20)),
])
def test_various_indicators_match_rule_positions(prices, entry, exit_):
    code = rule_code.rules_to_code("Deneme", [entry], [exit_])
    check_code(code)
    expected = rule_positions(prices, to_rule(entry), to_rule(exit_))
    pd.testing.assert_series_equal(compile_strategy(code).positions(prices), expected, check_names=False)


def test_several_conditions_joined_with_and_or(prices):
    entries = [rule(ind("close"), ">", ind("sma", window=50)), rule(ind("rsi", window=14), "<", 60)]
    exits = [rule(ind("close"), "<", ind("sma", window=50)), rule(ind("rsi", window=14), ">", 75)]
    code = rule_code.rules_to_code("Çoklu", entries, exits, entry_join="ve", exit_join="veya")
    entry_signal = rule_signal(prices, to_rule(entries[0])) & rule_signal(prices, to_rule(entries[1]))
    exit_signal = rule_signal(prices, to_rule(exits[0])) | rule_signal(prices, to_rule(exits[1]))
    events = np.where(entry_signal, 1.0, np.where(exit_signal, 0.0, np.nan))
    expected = pd.Series(events, index=prices.index).ffill().fillna(0.0).astype(int)
    pd.testing.assert_series_equal(compile_strategy(code).positions(prices), expected, check_names=False)
    code_or = rule_code.rules_to_code("Çoklu", entries, exits, entry_join="veya", exit_join="ve")
    assert code_or != code


def test_parameters_are_exposed_and_can_be_overridden(prices):
    entries = [rule(ind("sma", window=20), "crosses_above", ind("sma", window=50)), rule(ind("rsi", window=14), "<", 70)]
    exits = [rule(ind("sma", window=20), "crosses_below", ind("sma", window=50)), rule(ind("rsi", window=14), ">", 80)]
    strategy = compile_strategy(rule_code.rules_to_code("Parametreli", entries, exits))
    # Aynı gösterge tanımı tek parametre; aynı ad farklı tanım "_2"; eşikler sırayla esik_1, esik_2.
    assert strategy.params == {"sma_window": 20, "sma_window_2": 50, "rsi_window": 14, "esik_1": 70, "esik_2": 80}
    changed = rule_code.rules_to_code(
        "Parametreli",
        [rule(ind("sma", window=10), "crosses_above", ind("sma", window=50)), rule(ind("rsi", window=14), "<", 65)],
        [rule(ind("sma", window=10), "crosses_below", ind("sma", window=50)), rule(ind("rsi", window=14), ">", 80)],
    )
    expected = compile_strategy(changed).positions(prices)
    pd.testing.assert_series_equal(strategy.positions(prices, sma_window=10, esik_1=65), expected)


def test_short_direction_and_defaults_not_exposed(prices):
    entry = rule(ind("adx", "plus_di"), "crosses_below", ind("adx", "minus_di"))
    exit_ = rule(ind("adx", "plus_di"), "crosses_above", ind("adx", "minus_di"))
    code = rule_code.rules_to_code("Kısa", [entry], [exit_], direction="kisa")
    strategy = compile_strategy(code)
    assert strategy.direction == "kisa"
    assert strategy.params == {}  # parametre verilmeyen gösterge varsayılanıyla hesaplanır
    expected = -rule_positions(prices, to_rule(entry), to_rule(exit_))
    pd.testing.assert_series_equal(strategy.positions(prices), expected, check_names=False)


def test_name_with_quotes_is_safe_and_output_is_deterministic():
    entry = [rule(ind("close"), ">", 10)]
    exit_ = [rule(ind("close"), "<", 5)]
    name = 'Ali\'nin "test" stratejisi\nyeni satır'
    code = rule_code.rules_to_code(name, entry, exit_)
    check_code(code)
    assert compile_strategy(code).name == name
    assert rule_code.rules_to_code(name, entry, exit_) == code


@pytest.mark.parametrize("kwargs,match", [
    ({"entry": []}, "giriş"),
    ({"exit": []}, "çıkış"),
    ({"entry": [rule(ind("close"), "==", 1)]}, "=="),
    ({"entry": [rule(ind("yok_gosterge"), ">", 1)]}, "yok_gosterge"),
    ({"entry": [rule(ind("macd", "olmayan"), ">", 0)]}, "olmayan"),
    ({"entry_join": "and"}, "and"),
    ({"direction": "yukari"}, "yukari"),
    ({"name": "  "}, "ad"),
])
def test_errors(kwargs, match):
    args = {
        "name": "Hata",
        "entry": [rule(ind("close"), ">", 1)],
        "exit": [rule(ind("close"), "<", 1)],
    }
    args.update(kwargs)
    name, entry, exit_ = args.pop("name"), args.pop("entry"), args.pop("exit")
    with pytest.raises(ValueError, match=match):
        rule_code.rules_to_code(name, entry, exit_, **args)
