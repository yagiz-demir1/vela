"""G-061 kabul testi: Sharpe farkının anlamlılık testi (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import math

import numpy as np
import pandas as pd
import pytest

import vela.validation.sharpe_test as sharpe_test


def returns(seed, n=1000, mean=0.0003, sd=0.01, start="2020-01-01"):
    rng = np.random.default_rng(seed)
    return pd.Series(rng.normal(mean, sd, n), index=pd.bdate_range(start, periods=n))


def annual_sharpe(r, ddof):
    return math.sqrt(252) * r.mean() / r.std(ddof=ddof)


def test_result_keys_and_default_block():
    result = sharpe_test.sharpe_diff_test(returns(1), returns(2), n_boot=200)
    assert {"diff", "p_value", "ci_low", "ci_high", "block"} <= set(result)
    assert result["block"] == round(1000 ** (1 / 3))  # 10
    assert sharpe_test.sharpe_diff_test(returns(1, n=30), returns(2, n=30), n_boot=50)["block"] == 3
    assert sharpe_test.sharpe_diff_test(returns(1), returns(2), n_boot=50, block=5)["block"] == 5


def test_diff_is_annualized_sharpe_difference():
    a, b = returns(3), returns(4)
    result = sharpe_test.sharpe_diff_test(a, b, n_boot=100)
    # std'nin ddof'u görevde belirtilmedi; ikisi de kabul (fark ~%0,05).
    assert result["diff"] == pytest.approx(annual_sharpe(a, 1) - annual_sharpe(b, 1), rel=2e-3)


def test_identical_series_give_zero_diff_and_p_one():
    r = returns(5)
    result = sharpe_test.sharpe_diff_test(r, r.copy())
    assert result["diff"] == 0.0
    assert result["p_value"] == 1.0


def test_constant_daily_edge_is_significant():
    b = returns(6)
    a = b + 0.001  # aynı gürültü, günlük +%0,1
    result = sharpe_test.sharpe_diff_test(a, b, n_boot=2000, seed=1)
    assert result["diff"] > 0
    assert result["p_value"] < 0.01
    assert result["ci_low"] > 0
    assert result["ci_low"] <= result["ci_high"]


def test_independent_pairs_from_same_distribution_rarely_significant():
    significant = 0
    for k in range(20):
        result = sharpe_test.sharpe_diff_test(returns(1000 + k), returns(2000 + k), n_boot=1000, seed=k)
        assert 0.0 <= result["p_value"] <= 1.0
        assert result["ci_low"] <= result["ci_high"]
        significant += result["p_value"] < 0.05
    assert significant <= 3


def test_same_seed_same_result():
    a, b = returns(7), returns(8)
    first = sharpe_test.sharpe_diff_test(a, b, n_boot=500, seed=42)
    second = sharpe_test.sharpe_diff_test(a, b, n_boot=500, seed=42)
    assert first == second


def test_zero_std_series_gives_nan_diff_and_p_one():
    b = returns(9)
    a = pd.Series(0.0, index=b.index)
    result = sharpe_test.sharpe_diff_test(a, b, n_boot=100)
    assert math.isnan(result["diff"])
    assert result["p_value"] == 1.0


@pytest.mark.parametrize("case", ["length", "dates", "short", "nan"])
def test_invalid_inputs_raise(case):
    a, b = returns(10), returns(11)
    if case == "length":
        b = b.iloc[:-1]
    elif case == "dates":
        b = returns(11, start="2021-01-01")
    elif case == "short":
        a, b = a.iloc[:29], b.iloc[:29]
    else:
        a = a.copy()
        a.iloc[5] = np.nan
    with pytest.raises(ValueError):
        sharpe_test.sharpe_diff_test(a, b, n_boot=50)
