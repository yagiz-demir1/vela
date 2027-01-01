"""Gösterge kayıt sistemi testleri (G-064)."""

import sys
import pandas as pd
import numpy as np
import pytest
from vela.indicators import registry
import vela.indicators.builtin  # noqa: F401  (yerleşik göstergeler kaydedilir)

@pytest.fixture
def prices():
    idx = pd.date_range("2020-01-01", periods=50)
    return pd.DataFrame({
        "open": np.linspace(100, 110, 50),
        "high": np.linspace(105, 115, 50),
        "low": np.linspace(95, 105, 50),
        "close": np.linspace(100, 110, 50),
        "volume": np.linspace(1000, 2000, 50)
    }, index=idx)

def test_indicator_def_structure():
    """IndicatorDef yapısı ve get fonksiyonu doğrulanır."""
    defn = registry.get("rsi")
    assert defn.name == "rsi"
    assert callable(defn.func)
    assert "window" in defn.param_specs
    assert defn.outputs == ["rsi"]
    assert defn.display == "panel"
    assert defn.levels == (30, 70)

def test_compute_equivalence(prices):
    """compute sonucunun doğrudan fonksiyon çağrısıyla aynı olduğu doğrulanır."""
    from vela.indicators.rsi import rsi
    # rsi varsayılan 14
    res_compute = registry.compute("rsi", prices)
    res_direct = rsi(prices["close"], window=14)
    pd.testing.assert_frame_equal(res_compute, res_direct.to_frame("rsi"))

def test_compute_default_parameters(prices):
    """Eksik parametrelerin varsayılanlarla doldurulduğu doğrulanır."""
    # bollinger varsayılan window=20, k=2.0
    res = registry.compute("bollinger", prices)
    assert "mid" in res.columns
    assert "upper" in res.columns
    assert "lower" in res.columns

def test_compute_parameter_validation(prices):
    """Geçersiz parametrelerin ValueError fırlattığı doğrulanır."""
    # rsi window min 2 (builtin'de tanımlanacak)
    with pytest.raises(ValueError, match="window"):
        registry.compute("rsi", prices, window=1)
    
    # Bilinmeyen parametre
    with pytest.raises(ValueError, match="Bilinmeyen parametre"):
        registry.compute("rsi", prices, unknown_param_xyz=10)

def test_get_unknown_indicator():
    """Bilinmeyen gösterge için ValueError fırlatıldığı doğrulanır."""
    with pytest.raises(ValueError, match="Bilinmeyen gösterge"):
        registry.get("non_existent")

def test_load_plugins(tmp_path, prices):
    """Dinamik eklenti yükleme doğrulanır."""
    plugin_dir = tmp_path / "vela_test_plugins"
    plugin_dir.mkdir()
    (plugin_dir / "__init__.py").touch()
    
    # Test göstergesi dosyası
    plugin_code = """
from vela.indicators.registry import IndicatorDef, register
import pandas as pd

def my_ind(prices, constant=1.0):
    return pd.DataFrame({"val": prices["close"] * constant}, index=prices.index)

register(IndicatorDef(
    name="my_plugin_ind",
    func=my_ind,
    param_specs={"constant": {"type": "float", "default": 1.0, "min": 0.1}},
    outputs=["val"],
    display="fiyat"
))
"""
    (plugin_dir / "my_plugin.py").write_text(plugin_code, encoding="utf-8")
    
    sys.path.insert(0, str(tmp_path))
    try:
        registry.load_plugins(package="vela_test_plugins")
        assert "my_plugin_ind" in registry.names()
        res = registry.compute("my_plugin_ind", prices, constant=2.0)
        pd.testing.assert_series_equal(res["val"], (prices["close"].astype(float) * 2.0).rename("val"))
    finally:
        sys.path.pop(0)
