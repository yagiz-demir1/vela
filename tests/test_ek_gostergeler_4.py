"""24.12 (Yağız, G-1437, G-1440): dördüncü gösterge paketi (20 gösterge) ve fiyat kaynağı.

Beklenen değerler formülün düz yazılmış hesabıyla ya da elle bulunan örnekle karşılaştırılır. Yazılırken ayrıca
pandas-ta 0.4.71 ve TA-Lib ile de karşılaştırıldı. Geleceğe bakmama testi (test_no_lookahead.py) kayıttaki her
göstergeyi kendiliğinden kapsar.
"""

import json

import numpy as np
import pandas as pd
import pytest

from vela.indicators import klasikler as k
from vela.indicators import registry
from vela.indicators.atr import atr
from vela.indicators.timeframe import align, higher_bars, higher_indicator
from vela.web.app import STATIC_DIR

NEW = {"smma", "alligator", "zarf", "ema_serit", "atr_stop", "fraktal", "stc", "tsi", "kst", "cmo", "wavetrend",
       "verimlilik", "goreli_hacim", "eom", "pvt", "klinger", "atr_yuzde", "yang_zhang", "mass", "dusus"}


@pytest.fixture(scope="module")
def prices():
    rng = np.random.default_rng(5)
    index = pd.bdate_range("2022-01-03", periods=320)
    close = pd.Series(100 + rng.normal(0, 1, 320).cumsum(), index)
    opened = close.shift(1).fillna(100.0) + rng.normal(0, 0.3, 320)
    return pd.DataFrame({"open": opened, "high": np.maximum(opened, close) + rng.random(320),
                         "low": np.minimum(opened, close) - rng.random(320), "close": close,
                         "volume": rng.integers(1000, 9000, 320).astype(float)})


def plain_ema(values, window):
    out, last = [], None
    for value in values:
        if value != value:
            out.append(value)
            continue
        last = value if last is None else last + 2 / (window + 1) * (value - last)
        out.append(last)
    return out


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_indicator_is_computed_and_translated(name, prices):
    definition = registry.get(name)
    result = registry.compute(name, prices)
    assert list(result.columns) == definition.outputs
    assert np.isfinite(result.iloc[-1]).all()
    for language in ("en", "de"):
        exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
        assert definition.title in exact


def test_smma_by_hand():
    line = k.smma(pd.Series([np.nan, 1.0, 2.0, 3.0, 8.0]), 3)
    assert line.isna().tolist() == [True, True, True, False, False]
    assert line.iloc[3:].tolist() == pytest.approx([2.0, 4.0])  # (2·2 + 8) / 3


def test_alligator_shows_older_averages(prices):
    middle = (prices["high"] + prices["low"]) / 2
    table = registry.compute("alligator", prices)
    assert table["cene"].iloc[-1] == pytest.approx(k.smma(middle, 13).iloc[-9])
    assert table["dis"].iloc[-1] == pytest.approx(k.smma(middle, 8).iloc[-6])
    assert table["dudak"].iloc[-1] == pytest.approx(k.smma(middle, 5).iloc[-4])


def test_envelope_and_ribbon(prices):
    table = registry.compute("zarf", pd.DataFrame({"close": [10.0, 20.0]}), window=2, percent=10)
    assert table.iloc[1].tolist() == pytest.approx([15.0, 16.5, 13.5])
    ribbon = registry.compute("ema_serit", prices, n1=3)
    assert ribbon["e1"].iloc[-1] == pytest.approx(plain_ema(prices["close"], 3)[-1])
    assert ribbon["e5"].iloc[-1] == pytest.approx(plain_ema(prices["close"], 55)[-1])


def test_atr_stop_only_moves_with_the_trend_and_flips():
    close = pd.Series([10.0, 12.0, 11.5, 14.0, 9.0, 9.5])
    high, low = close + 0.5, close - 0.5
    width = atr(high, low, close, 1)  # window 1: ATR = gerçek aralık → 1, 2.5, 1, 3, 5.5, 1
    assert width.tolist() == pytest.approx([1, 2.5, 1, 3, 5.5, 1])
    # 10−1=9 · max(9, 9.5) · max(9.5, 10.5) · max(10.5, 11) · kapanış altına indi: 9+5.5 · min(14.5, 10.5)
    assert k.atr_stop(high, low, close, 1, 1.0).tolist() == pytest.approx([9, 9.5, 10.5, 11, 14.5, 10.5])


def test_fractal_level_appears_only_after_confirmation():
    high = pd.Series([1.0, 2.0, 5.0, 3.0, 2.0, 2.0, 9.0])
    table = k.fractal(high, high - 1, 2)
    assert table["ust"].isna().tolist() == [True] * 4 + [False] * 3
    assert table["ust"].iloc[4:].tolist() == [5.0, 5.0, 5.0]


def test_schaff_matches_the_plain_loop(prices):
    values = prices["close"].tolist()
    line = [a - b for a, b in zip(plain_ema(values, 23), plain_ema(values, 50))]

    def smooth(series):
        place, last, out = 0.0, None, []
        for i, value in enumerate(series):
            window = series[max(0, i - 9):i + 1]
            if max(window) > min(window):
                place = 100 * (value - min(window)) / (max(window) - min(window))
            last = place if last is None else last + 0.5 * (place - last)
            out.append(last)
        return out

    expected = smooth(smooth(line))[-100:]
    assert registry.compute("stc", prices)["stc"].iloc[-100:].tolist() == pytest.approx(expected, abs=1e-6)


def test_tsi_and_wavetrend_match_the_plain_loop(prices):
    change = prices["close"].diff().tolist()
    up = plain_ema(plain_ema(change, 25), 13)
    size = plain_ema(plain_ema([abs(value) for value in change], 25), 13)
    assert registry.compute("tsi", prices)["tsi"].iloc[-1] == pytest.approx(100 * up[-1] / size[-1])
    typical = ((prices["high"] + prices["low"] + prices["close"]) / 3).tolist()
    base = plain_ema(typical, 10)
    spread = plain_ema([abs(a - b) for a, b in zip(typical, base)], 10)
    index = [(a - b) / (0.015 * s) if s > 0 else np.nan for a, b, s in zip(typical, base, spread)]
    line = plain_ema(index, 21)
    table = registry.compute("wavetrend", prices)
    assert table["wt1"].iloc[-1] == pytest.approx(line[-1])
    assert table["wt2"].iloc[-1] == pytest.approx(np.mean(line[-4:]))


def test_kst_weights(prices):
    close = prices["close"].to_numpy()

    def part(length, window):
        return np.mean([100 * (close[i] / close[i - length] - 1) for i in range(len(close) - window, len(close))])

    expected = part(10, 10) + 2 * part(15, 10) + 3 * part(20, 10) + 4 * part(30, 15)
    assert registry.compute("kst", prices)["kst"].iloc[-1] == pytest.approx(expected)


def test_cmo_and_efficiency_by_hand():
    close = pd.Series([10.0, 13.0, 12.0, 14.0])  # +3, −1, +2
    assert k.cmo(close, 3).iloc[-1] == pytest.approx(100 * 4 / 6)
    assert k.efficiency(close, 3).iloc[-1] == pytest.approx(4 / 6)


def test_volume_indicators_by_hand():
    volume = pd.Series([100.0, 300.0, 400.0])
    assert k.relative_volume(volume, 2).iloc[-1] == pytest.approx(2.0)  # bu mum ortalamaya girmez
    close = pd.Series([10.0, 11.0, 5.5])
    assert k.price_volume_trend(close, volume).tolist() == pytest.approx([0, 30, 30 - 200])
    high, low = pd.Series([12.0, 14.0]), pd.Series([10.0, 10.0])
    assert k.ease_of_movement(high, low, volume[:2], 1).iloc[-1] == pytest.approx(1 * 4 * k.EOM_SCALE / 300)


def test_klinger_signs_volume_by_direction(prices):
    typical = ((prices["high"] + prices["low"] + prices["close"]) / 3).diff()
    signed = [np.nan] + [v if d >= 0 else -v for v, d in zip(prices["volume"][1:], typical[1:])]
    expected = plain_ema(signed, 34)[-1] - plain_ema(signed, 55)[-1]
    assert registry.compute("klinger", prices)["klinger"].iloc[-1] == pytest.approx(expected)


def test_volatility_indicators(prices):
    last = prices.iloc[-1]
    expected = 100 * atr(prices["high"], prices["low"], prices["close"], 14).iloc[-1] / last["close"]
    assert registry.compute("atr_yuzde", prices)["atr_yuzde"].iloc[-1] == pytest.approx(expected)
    tail = prices.iloc[-20:]
    gap = np.log(prices["open"] / prices["close"].shift(1)).iloc[-20:]
    body, up, down = (np.log(tail[c] / tail["open"]) for c in ("close", "high", "low"))
    weight = 0.34 / (1.34 + 21 / 19)
    variance = gap.var() + weight * body.var() + (1 - weight) * (up * (up - body) + down * (down - body)).mean()
    assert registry.compute("yang_zhang", prices)["yang_zhang"].iloc[-1] == pytest.approx(100 * np.sqrt(252 * variance))
    spread = pd.Series([2.0] * 60)  # aralık sabitse oran hep 1 → toplam 25
    assert k.mass_index(spread, spread * 0).iloc[-1] == pytest.approx(25.0)


def test_drawdown_window_and_full_history():
    close = pd.Series([100.0, 50.0, 40.0, 40.0])
    assert k.drawdown(close, 0).tolist() == pytest.approx([0, -50, -60, -60])
    assert k.drawdown(close, 2).tolist() == pytest.approx([0, -50, -20, 0])


# --- Fiyat kaynağı (G-1437) ---------------------------------------------------------------------------------

def test_price_source_replaces_the_close(prices):
    typical = prices[["high", "low", "close"]].mean(axis=1)
    result = registry.compute("sma", prices, price_source="hlc3", window=5)["sma"]
    assert result.iloc[-1] == pytest.approx(typical.iloc[-5:].mean())
    pd.testing.assert_frame_equal(registry.compute("sma", prices), registry.compute("sma", prices, price_source=None))
    with pytest.raises(ValueError, match="kaynağı"):
        registry.compute("sma", prices, price_source="uydurma")
    with pytest.raises(ValueError, match="seçilemez"):
        registry.compute("atr", prices, price_source="open")


def test_price_source_list_holds_only_indicators_that_read_just_the_close(prices):
    for name in registry.CLOSE_ONLY:
        assert registry.compute(name, prices[["close"]]).iloc[-1].notna().any(), name


def test_weekly_price_source_uses_the_weekly_bar(prices):
    bars = higher_bars(prices, "1w")
    expected = align(((bars["high"] + bars["low"]) / 2).rolling(3).mean(), prices.index)
    result = higher_indicator(prices, "1w", "sma", price_source="hl2", window=3)["sma"]
    assert result.iloc[-1] == pytest.approx(expected.iloc[-1])
