"""G-120 kabul testi: tarama raporunda ve sonuç istatistiğinde Sharpe faize göre (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.results.history import daily_stats


INDEX = pd.bdate_range("2018-01-01", "2023-12-29")
COST = 5.0


def make_close() -> pd.Series:
    rng = np.random.default_rng(11)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0012, 0.0125, len(INDEX)))), index=INDEX)


def make_rf() -> pd.Series:
    rf = pd.Series(0.0006, index=INDEX)  # günlük %0,06 (yılda ~%16)
    rf.iloc[0] = 0.0
    return rf


def test_daily_stats_over_the_risk_free_rate():
    close, rf = make_close(), make_rf()
    equity = run_backtest(close, pd.Series(1.0, index=INDEX), cost_bps=COST)["equity"]
    plain = daily_stats(equity)
    stats = daily_stats(equity, risk_free=rf)
    excess = equity.pct_change().dropna() - rf.reindex(equity.index[1:])
    assert stats["n_days"] == len(excess) == plain["n_days"]
    assert stats["sr_daily"] == pytest.approx(float(excess.mean() / excess.std()))
    assert stats["skew"] == pytest.approx(float(excess.skew()))
    assert stats["kurt"] == pytest.approx(float(excess.kurt() + 3.0))
    assert stats["sr_daily"] < plain["sr_daily"]
    assert daily_stats(equity, risk_free=None) == plain

    cash_only = (1 + rf).cumprod()  # hep nakitte: fazla getiri yok → istatistik yok
    assert daily_stats(cash_only, risk_free=rf) is None
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=rf.iloc[:-5])
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=rf.where(rf.index != INDEX[100]))
