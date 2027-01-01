"""rule_code modülü için birim testler (G-126)."""

import pytest
import pandas as pd
import numpy as np
from vela.strategies import rule_code
from vela.indicators.custom import compile_indicator
from vela.indicators.rsi import rsi as rsi_series
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import check_code
import vela.indicators.builtin  # Kayıt sistemini doldur

@pytest.fixture
def prices():
    index = pd.date_range("2023-01-01", periods=100)
    return pd.DataFrame({
        "open": np.linspace(100, 110, 100),
        "high": np.linspace(101, 111, 100),
        "low": np.linspace(99, 109, 100),
        "close": np.linspace(100, 110, 100),
        "volume": [1000] * 100
    }, index=index)

def ind(name, column=None, **params):
    return {"name": name, "params": params, "column": column}

def rule(left, op, right):
    return {"left": left, "op": op, "right": right}

def test_rules_to_code_basic():
    entry = [rule(ind("sma", window=20), ">", 50)]
    exit = [rule(ind("sma", window=20), "<", 40)]
    code = rule_code.rules_to_code("Basit", entry, exit)
    
    check_code(code)
    strat = compile_strategy(code)
    assert strat.name == "Basit"
    assert strat.params == {"sma_window": 20, "esik_1": 50.0, "esik_2": 40.0}

def test_rules_to_code_complex_joins(prices):
    entry = [
        rule(ind("close"), ">", ind("sma", window=50)),
        rule(ind("rsi", window=14), "<", 30)
    ]
    exit = [
        rule(ind("close"), "<", ind("sma", window=50)),
        rule(ind("rsi", window=14), ">", 70)
    ]
    code = rule_code.rules_to_code("Karma", entry, exit, entry_join="ve", exit_join="veya")
    check_code(code)
    strat = compile_strategy(code)
    pos = strat.positions(prices)
    assert isinstance(pos, pd.Series)

def test_parameter_deduplication():
    # Aynı gösterge tanımı tekrar ederse tek parametre
    r1 = rule(ind("sma", window=20), ">", 50)
    r2 = rule(ind("sma", window=20), "<", 30)
    code = rule_code.rules_to_code("Tekrar", [r1], [r2])
    strat = compile_strategy(code)
    assert "sma_window" in strat.params
    assert "sma_window_2" not in strat.params

def test_parameter_suffixing():
    # Farklı tanım için ek
    r1 = rule(ind("sma", window=20), ">", 50)
    r2 = rule(ind("sma", window=50), "<", 30)
    code = rule_code.rules_to_code("Suffix", [r1], [r2])
    strat = compile_strategy(code)
    assert "sma_window" in strat.params
    assert "sma_window_2" in strat.params

def test_variable_naming_collisions():
    # Giriş ve çıkış kurallarının değişken adları çakışmamalı
    entry = [rule(ind("sma", window=20), ">", 50), rule(ind("rsi", window=14), "<", 30)]
    exit = [rule(ind("sma", window=20), "<", 40), rule(ind("rsi", window=14), ">", 70)]
    code = rule_code.rules_to_code("Collision", entry, exit)
    # Kodun içinde c1, c2, c3, c4 gibi benzersiz adlar olmalı
    assert "c1 =" in code
    assert "c2 =" in code
    assert "c3 =" in code
    assert "c4 =" in code

def test_errors():
    valid_r = rule(ind("close"), ">", 10)
    # Boş ad
    with pytest.raises(ValueError, match="ad"):
        rule_code.rules_to_code(" ", [valid_r], [valid_r])
    # Boş giriş
    with pytest.raises(ValueError, match="giriş"):
        rule_code.rules_to_code("T", [], [valid_r])
    # Boş çıkış
    with pytest.raises(ValueError, match="çıkış"):
        rule_code.rules_to_code("T", [valid_r], [])
    # Bilinmeyen işlem
    with pytest.raises(ValueError, match="=="):
        rule_code.rules_to_code("T", [rule(ind("close"), "==", 10)], [valid_r])
    # Bilinmeyen gösterge
    with pytest.raises(ValueError, match="olmayan"):
        rule_code.rules_to_code("T", [rule(ind("olmayan"), ">", 1)], [valid_r])
    # Geçersiz yön
    with pytest.raises(ValueError, match="yön"):
        rule_code.rules_to_code("T", [valid_r], [valid_r], direction="flat")


def test_unknown_parameter_names_and_non_numbers_are_rejected():
    """Parametre adı ve değeri koda yazılır: göstergenin parametresi ve sayı olmayan girdi reddedilir (Claude, inceleme)."""
    close = {"name": "close", "params": {}, "column": None}
    bad_key = {"name": "sma", "params": {"window=1); x = (1": 5}, "column": None}
    with pytest.raises(ValueError, match="bilinmeyen parametre"):
        rule_code.rules_to_code("x", [{"left": bad_key, "op": ">", "right": 1}], [{"left": close, "op": "<", "right": 1}])
    bad_value = {"name": "sma", "params": {"window": "20"}, "column": None}
    with pytest.raises(ValueError, match="sayı olmalı"):
        rule_code.rules_to_code("x", [{"left": bad_value, "op": ">", "right": 1}], [{"left": close, "op": "<", "right": 1}])
    with pytest.raises(ValueError, match="eşik"):
        rule_code.rules_to_code("x", [{"left": close, "op": ">", "right": "1; import os"}], [{"left": close, "op": "<", "right": 1}])


# --- G-1640: önceki mumun değeri ------------------------------------------------------------------------------------

def _wave(n=400):
    rng = np.random.default_rng(5)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1000.0},
                        index=pd.bdate_range("2020-01-01", periods=n))


def test_lag_uses_the_value_of_earlier_bars_and_never_looks_ahead():
    prices = _wave()
    before = {**ind("sma", window=10), "lag": 5}
    code = rule_code.rules_to_code("Yükselen ortalama", [rule(ind("sma", window=10), ">", before)],
                                   [rule(ind("close"), "<", {**ind("close"), "lag": 3})])
    check_code(code)
    assert "5 mum önce" in code
    strategy = compile_strategy(code)
    entry, exit = strategy.signals(prices)
    average = prices["close"].rolling(10).mean()
    pd.testing.assert_series_equal(entry, average > average.shift(5), check_names=False)
    pd.testing.assert_series_equal(exit, prices["close"] < prices["close"].shift(3), check_names=False)
    assert lookahead_dates(strategy, prices) == []


@pytest.mark.parametrize("lag", [-1, 251, 1.5, True, "2"])
def test_lag_must_be_a_small_whole_number(lag):
    with pytest.raises(ValueError, match="kaç mum önce"):
        rule_code.rules_to_code("x", [rule({**ind("close"), "lag": lag}, ">", 1)], [rule(ind("close"), "<", 1)])


def test_lag_is_refused_for_weekly_values():
    with pytest.raises(ValueError, match="haftalık ya da aylık"):
        rule_code.rules_to_code("x", [rule({**ind("close"), "lag": 1, "timeframe": "1w"}, ">", 1)], [rule(ind("close"), "<", 1)])


# --- G-1641: kullanıcının kendi göstergesi ---------------------------------------------------------------------------

SMOOTH = '''def yardim(s, n):
    return s.rolling(n).mean()

@gosterge(ad="Yumuşak RSI", parametreler={"n": 14, "yumusatma": 3})
def yumusak_rsi(f, g, p):
    # RSI'ın ortalaması
    return yardim(g.rsi(p.n), p.yumusatma)
'''
BAND = '''p = 0.02  # göstergenin kendi adları stratejininkilerle karışmaz

def yardim(s, n):
    return s.ewm(span=n).mean()

@gosterge("Bant", {"n": 10}, panel="fiyat")
def bant(f, g, ayar):
    orta = yardim(f.close, ayar.n)
    return {"ust": orta * (1 + p), "alt": orta * (1 - p)}
'''
PEEK = '''@gosterge(ad="Bakan")
def bakan(f, g, p):
    return f.close.shift(-1) > f.close
'''


def own(file, code, **params):
    return {f"ozel:{file}": {"file": file, "code": code, "params": params}}


def test_own_indicators_give_the_values_they_have_on_the_chart():
    prices = _wave()
    custom = {**own("yumusak-rsi", SMOOTH, n=14, yumusatma=3), **own("bant", BAND, n=10)}
    code = rule_code.rules_to_code(
        "Kendi", [rule(ind("ozel:yumusak-rsi", n=7, yumusatma=2), "<", 45), rule(ind("close"), "<", ind("ozel:bant", "alt", n=5))],
        [rule(ind("ozel:yumusak-rsi", n=21, yumusatma=2), ">", 50), rule(ind("close"), ">", ind("ozel:bant", n=5))], custom=custom)
    check_code(code)
    strategy = compile_strategy(code)
    assert strategy.params["ozel_yumusak_rsi_n"] == 7 and strategy.params["ozel_yumusak_rsi_n_2"] == 21
    entry, exit = strategy.signals(prices)
    smooth, band = compile_indicator(SMOOTH), compile_indicator(BAND).compute(prices, n=5)
    low = smooth.compute(prices, n=7, yumusatma=2)["deger"] < 45
    high = smooth.compute(prices, n=21, yumusatma=2)["deger"] > 50
    assert entry.any() and exit.any()
    pd.testing.assert_series_equal(entry, low & (prices["close"] < band["alt"]), check_names=False)
    pd.testing.assert_series_equal(exit, high | (prices["close"] > band["ust"]), check_names=False)  # çıktı yazılmadı: ilki
    assert lookahead_dates(strategy, prices) == []


def test_own_indicator_that_looks_ahead_is_caught_in_the_strategy():
    code = rule_code.rules_to_code("Bakan", [rule(ind("ozel:bakan"), ">", 0)], [rule(ind("ozel:bakan"), "<", 1)],
                                   custom=own("bakan", PEEK))
    check_code(code)
    assert lookahead_dates(compile_strategy(code), _wave())


def test_own_indicator_refuses_unknown_settings_and_weekly_values():
    custom = own("bant", BAND, n=10)
    with pytest.raises(ValueError, match="bilinmeyen parametre"):
        rule_code.rules_to_code("x", [rule(ind("ozel:bant", m=1), ">", 1)], [rule(ind("close"), "<", 1)], custom=custom)
    with pytest.raises(ValueError, match="haftalık ya da aylık"):
        rule_code.rules_to_code("x", [rule({**ind("ozel:bant"), "timeframe": "1w"}, ">", 1)], [rule(ind("close"), "<", 1)],
                                custom=custom)
    with pytest.raises(ValueError, match="bilinmeyen gösterge"):
        rule_code.rules_to_code("x", [rule(ind("ozel:yok"), ">", 1)], [rule(ind("close"), "<", 1)], custom=custom)


STATEFUL = '''K = 1

if True:
    @gosterge(ad="Sayan", parametreler={"n": 5, "n_2": 9})
    def sayan(f, g, p):
        global K, SONRA
        K = K + 1
        SONRA = p.n_2
        return f.close.rolling(p.n).mean() * K + SONRA
'''


def test_own_indicator_with_module_state_and_numbered_settings_equals_the_chart():
    """Kod incelemesi: `global`, `if` içindeki tanım ve "n_2" adlı ayar grafikte çalışır; kuralda da aynısını vermeli."""
    prices = _wave()
    code = rule_code.rules_to_code(
        "Sayan", [rule(ind("ozel:sayan", n=5, n_2=9), ">", ind("ozel:sayan", n=20, n_2=9))], [rule(ind("close"), "<", 0)],
        custom=own("sayan", STATEFUL, n=5, n_2=9))
    check_code(code)
    strategy = compile_strategy(code)
    assert sorted(strategy.params.values()) == [0.0, 5, 9, 9, 20]
    expected = [compile_indicator(STATEFUL).compute(prices, n=n, n_2=9)["deger"] for n in (5, 20)]
    pd.testing.assert_series_equal(strategy.signals(prices)[0], expected[0] > expected[1], check_names=False)


def test_own_indicator_output_name_cannot_add_code():
    with pytest.raises(ValueError, match="Geçersiz çıktı adı"):
        rule_code.rules_to_code("x", [rule(ind("ozel:bant", "ust\nprint(1)"), ">", 1)], [rule(ind("close"), "<", 1)],
                                custom=own("bant", BAND, n=10))


def test_two_marked_functions_are_refused():
    twice = SMOOTH + SMOOTH.replace("Yumuşak RSI", "İkinci")
    with pytest.raises(ValueError, match="Birden fazla @gosterge"):
        rule_code.rules_to_code("x", [rule(ind("ozel:iki"), ">", 1)], [rule(ind("close"), "<", 1)], custom=own("iki", twice, n=1))


def test_without_an_exit_the_position_lasts_while_the_entry_holds():
    """G-1643: "Kendi koşulların" (basit) ayrı çıkış sormaz; koşullardan biri bozulunca çıkılır."""
    index = pd.date_range("2023-01-02", periods=300, freq="B")
    close = pd.Series(100 + 10 * np.sin(np.arange(300) / 9), index=index)
    prices = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000}, index=index)
    entry = [rule(ind("close"), ">", ind("sma", window=20)), rule(ind("rsi", window=14), "<", 70)]
    code = rule_code.rules_to_code("Basit", entry, None)
    check_code(code)
    assert "# Çıkış: giriş koşulu bozulunca." in code
    strategy = compile_strategy(code)
    assert strategy.params == {"sma_window": 20, "rsi_window": 14, "esik_1": 70.0}  # her sayı bir kez
    strength = rsi_series(close, 14)
    wanted = (close > close.rolling(20).mean()) & (strength < 70)
    assert 20 < wanted.sum() < 280
    assert (strategy.positions(prices).astype(bool) == wanted).all()
    assert len(lookahead_dates(strategy, prices)) == 0
    with pytest.raises(ValueError):
        rule_code.rules_to_code("Boş", entry, [])  # unutulan çıkış, "çıkış yok" sayılmaz
