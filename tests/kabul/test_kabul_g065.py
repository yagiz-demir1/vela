"""G-065 kabul testi: formül dili (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.indicators.formula as formula

from vela.indicators.atr import atr  # noqa: E402
from vela.indicators.macd import macd  # noqa: E402
from vela.indicators.moving_averages import ema, sma  # noqa: E402
from vela.indicators.rsi import rsi  # noqa: E402


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(65)
    n = 400
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    spread = np.abs(rng.normal(0, 0.01, n)) * close
    index = pd.bdate_range("2023-01-02", periods=n, name="date")
    return pd.DataFrame({
        "open": close * (1 + rng.normal(0, 0.003, n)),
        "high": close + spread,
        "low": close - spread,
        "close": close,
        "volume": rng.integers(1_000, 10_000, n).astype(float),
    }, index=index)


def same(result, expected):
    pd.testing.assert_series_equal(result, expected, check_names=False, check_exact=True, check_freq=False)


# --- Güvenlik -----------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "shift(close, -1)",            # geleceğe bakma
    "__import__('os')",
    'close.__class__',             # öznitelik erişimi
    "close.rolling",
    "close[0]",                    # köşeli parantez
    "(lambda: 1)()",
    '"a"',                         # metin sabiti
    "close + 'a'",
    "bilinmeyen_ad + 1",
    "bilinmeyen_fonksiyon(close)",
    "open(1)",                     # fiyat adı fonksiyon değil
    "[close, open]",
    "close if close > open else open",
    "close +",                     # sözdizimi hatası da ValueError
    "close = 1",
    "sma(close, 20).mean()",
])
def test_unsafe_or_invalid_formulas_raise_value_error(text):
    with pytest.raises(ValueError):
        formula.parse_formula(text)


def test_error_message_names_the_offending_part():
    with pytest.raises(ValueError, match="bilinmeyen_ad"):
        formula.parse_formula("close + bilinmeyen_ad")


def test_column_keyword_is_the_only_allowed_string(prices):
    same(formula.evaluate('macd(12, 26, 9, column="signal")', prices), macd(prices["close"], 12, 26, 9)["signal"])


# --- Doğru sonuç ----------------------------------------------------------------

def test_ema_difference_equals_macd_line(prices):
    same(formula.evaluate("ema(close, 12) - ema(close, 26)", prices), macd(prices["close"], 12, 26, 9)["macd"])


def test_series_functions_match_existing_ones(prices):
    close = prices["close"]
    same(formula.evaluate("sma(close, 20)", prices), sma(close, 20))
    same(formula.evaluate("ema(high, 10)", prices), ema(prices["high"], 10))
    same(formula.evaluate("rsi(close, 14)", prices), rsi(close, 14))
    same(formula.evaluate("highest(high, 20)", prices), prices["high"].rolling(20).max())
    same(formula.evaluate("lowest(low, 20)", prices), prices["low"].rolling(20).min())
    same(formula.evaluate("shift(close, 3)", prices), close.shift(3))
    same(formula.evaluate("change(close, 3)", prices), close - close.shift(3))
    same(formula.evaluate("change(close)", prices), close - close.shift(1))
    same(formula.evaluate("log(close)", prices), np.log(close))
    same(formula.evaluate("abs(close - open)", prices), (close - prices["open"]).abs())


def test_arithmetic_and_registry_indicators(prices):
    close = prices["close"]
    same(formula.evaluate("atr(14) / close", prices), atr(prices["high"], prices["low"], close, 14) / close)
    same(formula.evaluate("atr(window=14) / close", prices), atr(prices["high"], prices["low"], close, 14) / close)
    expected = (ema(close, 12) - ema(close, 26)) / atr(prices["high"], prices["low"], close, 14)
    same(formula.evaluate("(ema(close, 12) - ema(close, 26)) / atr(14)", prices), expected)
    same(formula.evaluate("-close ** 2 + 2 * volume", prices), -close ** 2 + 2 * prices["volume"])


def test_comparison_and_logic_return_bool_without_nan(prices):
    close = prices["close"]
    result = formula.evaluate("rsi(close, 14) < 30 and close > sma(close, 200)", prices)
    assert result.dtype == bool
    expected = ((rsi(close, 14) < 30) & (close > sma(close, 200))).fillna(False).astype(bool)
    same(result, expected)
    either = formula.evaluate("rsi(close, 14) > 70 or not (close > open)", prices)
    same(either, ((rsi(close, 14) > 70) | ~(close > prices["open"])).fillna(False).astype(bool))
    assert not formula.evaluate("sma(close, 200) > 0", prices).iloc[:199].any()  # NaN günler False


def test_crosses_match_rule_builder_definition(prices):
    from vela.strategies.rules import IndicatorSpec, Rule, rule_signal

    for op in ("crosses_above", "crosses_below"):
        result = formula.evaluate(f"{op}(close, sma(close, 20))", prices)
        expected = rule_signal(prices, Rule(IndicatorSpec("close"), op, IndicatorSpec("sma", {"window": 20})))
        same(result, expected)


@pytest.mark.parametrize("text", [
    "crosses_above(ema(close, 12), sma(close, 50)) or rsi(close, 14) > 70",
    "(ema(close, 12) - ema(close, 26)) / atr(14)",
    "change(close, 5) / shift(close, 5) + highest(high, 30) - lowest(low, 30)",
])
def test_no_lookahead(prices, text):
    full = formula.evaluate(text, prices)
    for cut in (120, 257, 399):
        part = formula.evaluate(text, prices.iloc[:cut])
        same(part, full.iloc[:cut])


def test_parsed_formula_can_be_evaluated_again(prices):
    parsed = formula.parse_formula("sma(close, 5) - sma(close, 10)")
    same(formula.evaluate(parsed, prices), sma(prices["close"], 5) - sma(prices["close"], 10))
