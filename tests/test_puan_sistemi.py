"""G-603 (12.12, Yağız): Kıvanç'ın puan sistemi (70 koşul) ve eksik göstergeleri.

Geleceğe bakmama testi (test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar; hazır taramanın doğru/yanlış
vermesi ve çevirileri test_topluluk_taramalari.py'de bütün grup için denetlenir. Tarayıcı sütunu test_scan_api.py'de.
"""

import numpy as np
import pandas as pd
import pytest

from vela.indicators import puan, registry
from vela.indicators.moving_averages import sma
from vela.indicators.oscillators import stochastic
from vela.scan import presets


def _random(n=400, seed=1):
    rng = np.random.default_rng(seed)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, n))), index=pd.bdate_range("2022-01-03", periods=n))
    open_ = close.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.005, n))
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.01, "low": np.minimum(open_, close) * 0.99,
                         "close": close, "volume": rng.integers(100_000, 1_000_000, n).astype(float)})


def _flat(n=120, close=100.0):
    c = pd.Series(close, index=pd.bdate_range("2022-01-03", periods=n))
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0})


def test_oscp_is_short_minus_long_simple_average():
    close = _random()["close"]
    assert puan.oscp(close, 5, 22).equals(sma(close, 5) - sma(close, 22))
    with pytest.raises(ValueError):
        puan.oscp(close, 22, 5)


def test_slow_stochastic_smooths_fast_k():
    prices = _random()
    slow = puan.slow_stochastic(prices["high"], prices["low"], prices["close"], 5, 5, 3)
    fast_k = stochastic(prices["high"], prices["low"], prices["close"], 5, 1)["k"]
    expected = sma(fast_k, 5)
    pd.testing.assert_series_equal(slow["k"], expected, check_names=False)
    pd.testing.assert_series_equal(slow["d"], sma(expected, 3), check_names=False)


def test_smi_is_100_when_close_stays_at_the_top_of_the_range():
    c = pd.Series(np.arange(100.0, 200.0), index=pd.bdate_range("2022-01-03", periods=100))
    line = puan.smi(c, c - 2, c, 5, 3, 3)  # yüksek = kapanış, düzenli yükseliş
    assert line.iloc[-1] == pytest.approx(100.0)
    assert line.dropna().between(-100, 100).all()


def test_pmo_converges_to_ten_times_steady_daily_change():
    c = pd.Series(100 * 1.01 ** np.arange(400), index=pd.bdate_range("2021-01-04", periods=400))
    line = puan.pmo(c, 35, 20, 10)
    assert line["pmo"].iloc[-1] == pytest.approx(10.0, rel=1e-3)
    assert line["sinyal"].iloc[-1] == pytest.approx(10.0, rel=1e-3)


def test_groups_cover_69_conditions_once_and_temv_is_never_counted():
    numbers = [n for group in puan.GROUPS.values() for n in group]
    assert sorted(numbers) == [n for n in range(1, 71) if n != 10]
    assert puan.MAX_SCORE == 69
    assert not puan.conditions(_random())["k10"].any()


def test_score_is_sum_of_conditions_and_empty_during_warmup():
    prices = _random()
    table = registry.compute("puan_sistemi", prices)
    conditions = puan.conditions(prices).astype(float)
    expected = conditions.sum(axis=1)
    assert table["puan"].iloc[: puan.WARMUP].isna().all()
    assert (table["puan"].iloc[puan.WARMUP:] == expected.iloc[puan.WARMUP:]).all()
    parts = ["osilator", "ortalama", "ichimoku", "hacim", "mum"]
    assert (table[parts].sum(axis=1).iloc[puan.WARMUP:] == table["puan"].iloc[puan.WARMUP:]).all()
    assert table["puan"].max() <= 69


def test_volume_conditions_on_hand_built_example():
    prices = _flat()
    prices.loc[prices.index[-5:], "volume"] = [1000.0, 1300.0, 1400.0, 3000.0, 12_500.0]
    last = puan.conditions(prices).iloc[-1]
    assert last["k17"] and last["k18"] and last["k19"]  # 4 mumdur art arda artış
    assert last["k48"] and last["k49"] and last["k50"] and last["k51"]  # 12.500 / 3.000 ≥ 4
    prices.loc[prices.index[-4], "volume"] = 900.0  # 4 mum önce düşüş: 4'lü seri bozulur, 3'lü kalır
    last = puan.conditions(prices).iloc[-1]
    assert not last["k17"] and last["k18"] and last["k19"]


def test_gap_up_candle_condition():
    prices = _flat()
    prices.iloc[-2, :4] = [100.0, 101.0, 97.0, 98.0]  # kırmızı mum
    prices.iloc[-1, :4] = [102.0, 104.0, 101.5, 103.0]  # dünkü tepenin üstünde açılan yeşil mum
    assert puan.conditions(prices).iloc[-1]["k66"]
    prices.iloc[-1, 2] = 100.5  # en düşük dünkü tepenin altında: boşluk yok
    assert not puan.conditions(prices).iloc[-1]["k66"]


def test_golden_cross_conditions():
    c = pd.Series([10.0] * 210 + [9.0] * 5 + [20.0] * 3, index=pd.bdate_range("2022-01-03", periods=218))
    prices = pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6})
    table = puan.conditions(prices)
    cross = np.flatnonzero(table["k33"].to_numpy())
    assert len(cross) == 1 and table["k34"].iloc[cross[0]:].all() and not table["k34"].iloc[cross[0] - 1]


def test_score_scan_is_in_the_community_group():
    item = next(i for g in presets.catalog() for i in g["items"] if i["id"] == "tt_puan")
    assert item["params"][0]["max"] == 69 and "TEMV" in item["note"]
    assert presets.render("tt_puan", [30]) == "puan_sistemi() >= 30"


def test_zero_volume_days_give_no_volume_points():
    prices = _flat()
    prices.loc[prices.index[-5:], "volume"] = [0.0, 0.0, 500.0, 600.0, 700.0]
    last = puan.conditions(prices).iloc[-1]
    assert last["k19"] and not last["k18"]  # 0'dan 500'e geçiş artış sayılmaz
    prices.loc[prices.index[-1], "volume"] = 0.0
    prices.loc[prices.index[-2], "volume"] = 0.0
    prices.loc[prices.index[-1], "volume"] = 1000.0
    last = puan.conditions(prices).iloc[-1]
    assert not (last["k48"] or last["k49"] or last["k50"] or last["k51"])  # dün 0: oran yok


def test_screener_columns_use_recent_bars_and_a_failing_column_keeps_the_row(tmp_path):
    from vela.data.store import write_prices
    from vela.scan import screener

    prices = _random(n=1500)
    write_prices("AAA", prices, root=tmp_path)
    table = screener.scan(["AAA"], "close > 0", columns={"puan": "puan_sistemi()", "bozuk": "ultimate(14, 7, 28)",
                                                        "uzaklik": "close / sma(close, 200) - 1"}, root=tmp_path)
    row = table.iloc[0]
    full = registry.compute("puan_sistemi", prices)["puan"].iloc[-1]
    assert row["puan"] == full  # son 1000 mumla aynı sonuç
    assert row["uzaklik"] == pytest.approx(prices["close"].iloc[-1] / prices["close"].iloc[-200:].mean() - 1)
    assert row["bozuk"] is None


def test_score_scan_default_threshold_is_18():
    # Yağız 12.12: BIST 100 testinde puan günlerin %99'unda ≤ 21 → 25 varsayılanı çoğu gün boş liste veriyordu
    item = next(i for g in presets.catalog() for i in g["items"] if i["id"] == "tt_puan")
    assert item["params"][0]["default"] == 18
