"""Geleceğe bakma (look-ahead) testi: hiçbir strateji ve gösterge t gününden sonraki veriyi kullanmaz.

Yöntem: veriyi t gününde kesip hesaplanan sonuç, bütün veriyle hesaplanan sonucun ilk t günüyle bit bit
aynı olmalı. Bir hesap sonraki günlere bakıyorsa (ör. shift(-1), center=True, bütün serinin ortalaması,
bfill) kesilmiş veride farklı sonuç verir ve bu test başarısız olur.

Kayıt sistemindeki her strateji (eklentiler dahil) ve kayıt sistemindeki her gösterge (bütün çıktı
sütunlarıyla) otomatik olarak teste girer. Varsayılan parametreyle çalışamayan yeni bir strateji
eklenirse EXAMPLE_ARGS'a örnek parametre eklenmelidir.
(Claude, 2026-11-29)
"""

import numpy as np
import pandas as pd
import pytest

import vela.strategies  # noqa: F401  (yerleşik stratejiler kayıt sistemine eklenir)
from vela.indicators import registry
from vela.strategies import registry as strategy_registry
from vela.strategies.rules import IndicatorSpec, indicator_series

strategy_registry.load_plugins()
registry.load_plugins()

N_DAYS = 700
CUTS = [260, 333, 480, 699]

# Varsayılan parametreyle çalışamayan stratejiler için örnek parametreler.
EXAMPLE_ARGS = {
    "kural": {
        "entry": {"left": {"name": "rsi", "params": {"window": 14}}, "op": "<", "right": 35},
        "exit": {"left": {"name": "close"}, "op": "crosses_above", "right": {"name": "sma", "params": {"window": 20}}},
    },
    "kombinasyon": {
        "method": "vote",
        "members": [{"name": "macd"}, {"name": "rsi_reversion"}, {"name": "bollinger_breakout"}],
        "gate": {"name": "ma_crossover", "params": {"fast": 20, "slow": 60}},
    },
    "formul": {
        "giris": "crosses_above(close, sma(close, 20)) and rsi(close, 14) < 70",
        "cikis": "close < sma(close, 20)",
    },
}


@pytest.fixture(scope="module")
def prices() -> pd.DataFrame:
    rng = np.random.default_rng(2026)
    idx = pd.bdate_range("2020-01-01", periods=N_DAYS)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, N_DAYS)))
    spread = np.abs(rng.normal(0, 0.01, N_DAYS)) * close
    open_ = close * (1 + rng.normal(0, 0.005, N_DAYS))
    high = np.maximum(close, open_) + spread
    low = np.minimum(close, open_) - spread
    volume = rng.integers(1_000, 100_000, N_DAYS).astype(float)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx)


def _assert_causal(compute, prices: pd.DataFrame):
    full = compute(prices)
    for cut in CUTS:
        part = compute(prices.iloc[:cut])
        expected = full.iloc[:cut]
        if isinstance(full, pd.DataFrame):
            pd.testing.assert_frame_equal(part, expected, check_exact=True, check_freq=False)
        else:
            pd.testing.assert_series_equal(part, expected, check_exact=True, check_freq=False)


@pytest.mark.parametrize("name", strategy_registry.names())
def test_registered_strategy_does_not_look_ahead(name, prices):
    func = strategy_registry.get(name).func
    args = EXAMPLE_ARGS.get(name, {})
    try:
        func(prices, **args)
    except TypeError as exc:  # zorunlu parametre eksik
        pytest.fail(f"'{name}' varsayılan parametreyle çalışamıyor; EXAMPLE_ARGS'a örnek ekleyin ({exc})")
    _assert_causal(lambda df: func(df, **args), prices)


def test_rule_builder_reads_registry_columns_without_adding_a_calculation(prices):
    """Kural kurucu (G-064) göstergeyi kayıt sisteminden hesaplatıp sütununu olduğu gibi alır.

    Her göstergenin her sütununun geleceğe bakmadığını aşağıdaki `test_registered_indicator_does_not_look_ahead`
    ölçer. Eskiden aynı ölçüm kural kurucu üzerinden sütun sütun bir kez daha yapılıyordu (125 test, her sütun
    için 5 hesap); kural kurucu araya hesap katmadığı sürece ikinci ölçüm aynı şeyi söyler. Bu test o koşulu
    korur: her göstergenin her sütunu kayıt sisteminin çıktısıyla bit bit aynı olmalı. (13.12, G-700)
    """
    pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec("close", {}, None)), prices["close"])
    for name in registry.names():
        frame = registry.compute(name, prices)
        outputs = registry.get(name).outputs
        assert sorted(frame.columns) == sorted(outputs), name
        for column in outputs:
            pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec(name, {}, column)), frame[column],
                                           check_exact=True)
        pd.testing.assert_series_equal(indicator_series(prices, IndicatorSpec(name, {}, None)), frame[outputs[0]],
                                       check_exact=True)


@pytest.mark.parametrize("name", registry.names())
def test_registered_indicator_does_not_look_ahead(name, prices):
    """Kayıtlı her göstergenin compute çıktısı (bütün sütunlar) teste girer (G-064)."""
    _assert_causal(lambda df: registry.compute(name, df), prices)


def test_lookahead_is_detected(prices):
    """Testin kendisi çalışıyor mu: yarının kapanışına bakan sahte strateji yakalanmalı."""
    def cheating(df):
        return (df["close"].shift(-1) > df["close"]).astype(int)

    with pytest.raises(AssertionError):
        _assert_causal(cheating, prices)
