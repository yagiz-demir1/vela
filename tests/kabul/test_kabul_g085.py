"""G-085 kabul testi: Python'la yazılan strateji (Claude yazdı, 30.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.strategies.python_strategy as ps

import vela.indicators.builtin  # noqa: E402,F401
from vela.indicators import registry  # noqa: E402

RSI_CODE = '''
@strateji(ad="RSI dönüşü", parametreler={"alt": 30, "ust": 70})
def rsi_donus(f, g, p):
    r = g.rsi(14)
    return r < p.alt, r > p.ust
'''


def prices(n=300, seed=85):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-01", periods=n, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, n)))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1000.0}, index=index)


def small(closes):
    index = pd.bdate_range("2024-01-01", periods=len(closes), name="date")
    close = pd.Series(closes, index=index, dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def expected_positions(entry, exit, sign=1):
    events = np.where(entry, float(sign), np.where(exit, 0.0, np.nan))
    return pd.Series(events, index=entry.index).ffill().fillna(0.0).astype(int)


def test_name_parameters_and_rsi_positions_match_hand_computation():
    strategy = ps.compile_strategy(RSI_CODE)
    assert strategy.name == "RSI dönüşü"
    assert strategy.params == {"alt": 30, "ust": 70}
    df = prices()
    rsi = registry.compute("rsi", df, window=14)["rsi"]
    got = strategy.positions(df)
    pd.testing.assert_series_equal(got, expected_positions(rsi < 30, rsi > 70), check_names=False)
    assert set(got.unique()) <= {0, 1} and got.index.equals(df.index)


def test_six_day_example_entry_wins_on_the_same_day():
    code = '''
@strateji(ad="Eşik")
def esik(f, g, p):
    return f.close > 11.5, (f.close < 10) | (f.close > 12.5)
'''
    # gün:      0   1   2   3  4   5
    # giriş:    –   ✓   –   –  ✓   –        (13 hem giriş hem çıkış: giriş öncelikli)
    # çıkış:    –   –   –   ✓  ✓   ✓
    got = ps.compile_strategy(code).positions(small([10, 12, 11, 9, 13, 8]))
    assert got.tolist() == [0, 1, 1, 0, 1, 0]


def test_short_direction():
    code = '''
@strateji(ad="Kısa", yon="kisa")
def kisa(f, g, p):
    return f.close > 11.5, f.close < 10
'''
    assert ps.compile_strategy(code).positions(small([10, 12, 11, 9])).tolist() == [0, -1, -1, 0]


def test_parameters_can_be_overridden_and_unknown_ones_are_rejected():
    strategy = ps.compile_strategy(RSI_CODE)
    df = prices()
    rsi = registry.compute("rsi", df, window=14)["rsi"]
    got = strategy.positions(df, alt=45, ust=55)
    pd.testing.assert_series_equal(got, expected_positions(rsi < 45, rsi > 55), check_names=False)
    with pytest.raises(ValueError, match="parametre"):
        strategy.positions(df, esik=3)


def test_indicator_shortcuts_positional_keyword_and_multi_output():
    code = '''
@strateji(ad="Göstergeler")
def gostergeler(f, g, p):
    m = g.macd()
    b = g.bollinger(10, k=1.5)
    giris = (m["macd"] > m["signal"]) & (f.close > g.sma(5)) & (f.close < b["upper"])
    return giris, f.close < b["lower"]
'''
    df = prices()
    macd = registry.compute("macd", df)
    bands = registry.compute("bollinger", df, window=10, k=1.5)
    sma = registry.compute("sma", df, window=5)["sma"]
    entry = (macd["macd"] > macd["signal"]) & (df["close"] > sma) & (df["close"] < bands["upper"])
    got = ps.compile_strategy(code).positions(df)
    pd.testing.assert_series_equal(got, expected_positions(entry, df["close"] < bands["lower"]), check_names=False)


@pytest.mark.parametrize(("code", "text"), [
    ("@strateji(ad='A')\ndef a(f, g, p)\n    return f.close > 1, f.close < 1\n", "satır"),  # sözdizimi hatası
    ("def a(f, g, p):\n    return f.close > 1, f.close < 1\n", "@strateji"),  # işaretli fonksiyon yok
    ("@strateji(ad='A')\ndef a(f, g, p):\n    return f.close > 1, f.close < 1\n"
     "@strateji(ad='B')\ndef b(f, g, p):\n    return f.close > 1, f.close < 1\n", "bir"),  # iki fonksiyon
])
def test_compile_errors_are_turkish_value_errors(code, text):
    with pytest.raises(ValueError, match=text):
        ps.compile_strategy(code)


@pytest.mark.parametrize("body", [
    "return f.close > 1",  # tek değer
    "return f.close, f.close < 1",  # mantıksal değil
    "return f.close.iloc[:10] > 1, f.close.iloc[:10] < 1",  # uzunluk farklı
    "return g.boyle_bir_gosterge_yok(), f.close < 1",  # bilinmeyen gösterge
])
def test_wrong_results_are_value_errors(body):
    strategy = ps.compile_strategy(f"@strateji(ad='Yanlış')\ndef yanlis(f, g, p):\n    {body}\n")
    with pytest.raises(ValueError):
        strategy.positions(prices())


def test_signals_are_the_returned_boolean_series():
    entry, exit = ps.compile_strategy(RSI_CODE).signals(prices())
    rsi = registry.compute("rsi", prices(), window=14)["rsi"]
    assert entry.dtype == bool and exit.dtype == bool
    assert entry.tolist() == (rsi < 30).tolist() and exit.tolist() == (rsi > 70).tolist()


CHEAT = '''
@strateji(ad="Kahin")
def kahin(f, g, p):
    yarin = f.close.shift(-1)
    return yarin > f.close, yarin < f.close
'''


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_lookahead_check_flags_only_strategies_that_use_future_data(seed):
    df = prices(seed=seed)
    assert ps.lookahead_dates(ps.compile_strategy(RSI_CODE), df) == []
    # Sinyaller de karşılaştırıldığı için geleceğe bakan strateji her veride yakalanır (rastlantıya bağlı değil).
    found = ps.lookahead_dates(ps.compile_strategy(CHEAT), df)
    assert found and all(isinstance(day, pd.Timestamp) for day in found)


def test_lookahead_check_uses_explicit_cut_points():
    df = prices()
    found = ps.lookahead_dates(ps.compile_strategy(CHEAT), df, cuts=[100])
    assert found == [df.index[99]]  # 100 günlük kesimde son gün (yarın bilinmiyor)
