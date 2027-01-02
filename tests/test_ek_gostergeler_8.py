"""G-2349: sekizinci gösterge paketi (12 gösterge).

Beklenen değerler formülün düz yazılmış hesabıyla ya da davranışıyla karşılaştırılır. Geleceğe bakmama testi
(test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar.
"""

import json
import math

import numpy as np
import pandas as pd
import pytest

from vela.indicators import donusler as d
from vela.indicators import registry
from vela.indicators.formula import evaluate
from vela.web.app import STATIC_DIR

PRICE = {"alphatrend", "pmax", "tott", "trend_magic", "ssl", "range_filter", "gauss_kanali", "coral"}
NEW = PRICE | {"sott", "ters_fisher_rsi", "rmi", "waddah"}


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(5)
    index = pd.bdate_range("2015-01-01", periods=1200)
    close = pd.Series(100 * np.exp(rng.normal(0.0004, 0.014, 1200).cumsum()), index)
    opened = close.shift(1).fillna(100.0)
    return pd.DataFrame({"open": opened, "high": np.maximum(opened, close) * (1 + 0.01 * rng.random(1200)),
                         "low": np.minimum(opened, close) * (1 - 0.01 * rng.random(1200)), "close": close,
                         "volume": rng.integers(1000, 9000, 1200).astype(float)})


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_is_registered_translated_and_usable_in_a_formula(name, prices):
    definition = registry.get(name)
    assert definition.display == ("fiyat" if name in PRICE else "panel")
    for language in ("en", "de"):
        exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert definition.title in exact
    result = registry.compute(name, prices)
    assert list(result.columns) == definition.outputs
    assert np.isfinite(result.iloc[-1]).all()
    assert evaluate(f"{name}() > 0", prices).dtype == bool


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_survives_short_flat_and_volumeless_data(name):
    index = pd.bdate_range("2024-01-01", periods=300)
    flat = pd.DataFrame(10.0, index=index, columns=["open", "high", "low", "close"]).assign(volume=0.0)
    for table in (flat, flat.iloc[:1]):
        result = registry.compute(name, table)
        assert len(result) == len(table)
        assert not np.isinf(result.to_numpy(dtype=float)).any()


@pytest.mark.parametrize("name", sorted(PRICE))
def test_price_lines_stay_near_the_price(name, prices):
    table = registry.compute(name, prices).iloc[300:]
    assert (table.div(prices["close"].iloc[300:], axis=0) - 1).abs().max().max() < 0.45


def test_trailing_lines_only_climb_while_their_power_is_up(prices):
    from vela.indicators.extra import mfi
    line = registry.compute("alphatrend", prices)
    up = mfi(prices["high"], prices["low"], prices["close"], prices["volume"], 14) >= 50
    step = line["alphatrend"].diff().iloc[30:]
    assert (step[up.iloc[30:]] >= 0).all() and (step[~up.iloc[30:]] <= 0).all()
    assert line["onceki"].iloc[-1] == line["alphatrend"].iloc[-3]


def test_alphatrend_uses_rsi_when_there_is_no_volume(prices):
    line = registry.compute("alphatrend", prices.assign(volume=0.0))["alphatrend"]
    assert line.iloc[30:].notna().all() and line.nunique() > 50


def test_pmax_is_the_supertrend_rule_on_an_average(prices):
    table = registry.compute("pmax", prices)
    below = table["pmax"] < table["ortalama"]
    step = table["pmax"].diff()
    same = below & below.shift(1, fill_value=False)
    assert (step[same] >= 0).all() and 3 < (below != below.shift(1)).sum() < 60


def test_twin_ott_is_a_band_around_the_ott(prices):
    table = registry.compute("tott", prices)
    assert (table["ust"] / table["alt"]).iloc[10:].to_numpy() == pytest.approx(1.001 / 0.999)
    assert abs(table["ortalama"].iloc[0] / prices["close"].iloc[0] - 1) < 1e-9  # sıfırdan tırmanmaz


def test_ssl_lines_swap_when_the_close_leaves_the_channel():
    close = pd.Series([10.0] * 5 + [14.0] * 5 + [6.0] * 5)
    table = d.ssl(pd.DataFrame({"high": close + 1, "low": close - 1, "close": close}), 3)
    assert table["yukari"].iloc[6] > table["asagi"].iloc[6]
    assert table["yukari"].iloc[11] < table["asagi"].iloc[11]


def test_range_filter_ignores_small_moves():
    close = pd.Series([100.0 + (0.5 if i % 2 else 0) for i in range(200)] + [120.0])
    table = d.range_filter(close, 20, 3.0)
    assert table["filtre"].iloc[50:200].nunique() == 1 and table["filtre"].iloc[-1] > 105


def test_coral_matches_its_six_averages(prices):
    alpha, layers, line = 4 / 26, [], prices["close"].tolist()
    for _ in range(6):
        out = [line[0]]
        for value in line[1:]:
            out.append(alpha * value + (1 - alpha) * out[-1])
        layers.append(out)
        line = out
    c = 0.4
    last = [layer[-1] for layer in layers]
    wanted = (-c ** 3 * last[5] + 3 * (c ** 2 + c ** 3) * last[4] - 3 * (2 * c ** 2 + c + c ** 3) * last[3]
              + (1 + 3 * c + 3 * c ** 2 + c ** 3) * last[2])
    assert registry.compute("coral", prices)["coral"].iloc[-1] == pytest.approx(wanted)


def test_stochastic_ott_starts_near_its_average(prices):
    table = d.stochastic_ott(prices, 50, 20).dropna()
    assert (table["ott"] - table["k"]).abs().max() < 60


def test_gauss_channel_follows_a_straight_price():
    close = pd.Series(50.0, index=range(400))
    table = d.gauss_channel(pd.DataFrame({"high": close + 1, "low": close - 1, "close": close}), 40, 2.0)
    assert table.iloc[-1].tolist() == pytest.approx([50.0, 54.0, 46.0])


def test_panel_values_stay_in_their_range(prices):
    fisher = registry.compute("ters_fisher_rsi", prices)["ters_fisher_rsi"].dropna()
    assert fisher.between(-1, 1).all() and fisher.max() > 0.9 and fisher.min() < -0.9
    assert registry.compute("rmi", prices)["rmi"].dropna().between(0, 100).all()
    assert registry.compute("sott", prices)["k"].dropna().between(0, 100).all()
    rising = pd.Series(np.arange(1.0, 80.0))
    assert d.rmi(rising, 20, 5).iloc[-1] == 100.0


def test_waddah_bars_are_the_change_of_the_macd(prices):
    table = registry.compute("waddah", prices)
    fast = prices["close"].ewm(span=20, adjust=False).mean()
    slow = prices["close"].ewm(span=40, adjust=False).mean()
    change = 150 * (fast - slow).diff().iloc[-1]
    row = table.iloc[-1]
    assert math.isclose(row["hist_yukari"] - row["hist_asagi"], change, rel_tol=1e-3)
    assert min(row["hist_yukari"], row["hist_asagi"]) == 0
