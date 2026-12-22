"""G-120: Günlük istatistiklerde risksiz getiri (risk_free) testleri."""

import numpy as np
import pandas as pd
import pytest

from vela.results.history import daily_stats

@pytest.fixture
def data():
    index = pd.bdate_range("2023-01-01", periods=100)
    close = pd.Series(100.0 * np.exp(np.cumsum(np.random.normal(0.001, 0.01, 100))), index=index)
    # Günlük %0,05 faiz (~%13 yıllık)
    rf = pd.Series(0.0005, index=index)
    rf.iloc[0] = 0.0
    return close, rf

def test_daily_stats_risk_free(data):
    close, rf = data
    equity = close / close.iloc[0] # Al-tut sermayesi
    
    # 1. Nominal hesap
    plain = daily_stats(equity)
    assert plain is not None
    
    # 2. Risksiz getiriye göre hesap
    stats = daily_stats(equity, risk_free=rf)
    assert stats is not None
    assert stats["sr_daily"] < plain["sr_daily"]
    assert stats["n_days"] == plain["n_days"]
    
    # 3. Hatalar
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=rf.iloc[:-1])
    
    bad_rf = rf.copy()
    bad_rf.iloc[10] = np.nan
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=bad_rf)
