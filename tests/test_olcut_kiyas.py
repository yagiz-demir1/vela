"""G-2134: temel ölçütler bağımsız bir kütüphaneyle (QuantStats) aynı sonucu verir.

Kütüphane projeye eklenmedi: aynı üç getiri serisinden bir kez üretilen sayılar `fixtures/quantstats_kiyas.json`'dadır. Yeniden
üretmek için serilere `qs.stats.sharpe / sortino / volatility / cagr(periods=252 ya da 365)` ve `max_drawdown` uygulanır.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.metrics import basic

EXPECTED = json.loads((Path(__file__).parent / "fixtures" / "quantstats_kiyas.json").read_text(encoding="utf-8"))["degerler"]
CASES = {  # ad: (günlük ortalama, dalga, günler, yıldaki gün)
    "hisse": (0.0006, 0.012, pd.bdate_range("2019-01-02", periods=1260), 252),
    "kaybeden": (-0.0009, 0.02, pd.bdate_range("2015-01-02", periods=900), 252),
    "kripto": (0.0012, 0.035, pd.date_range("2020-01-01", periods=800), 365),
}


@pytest.mark.parametrize("name", CASES)
def test_metrics_match_quantstats(name):
    drift, size, days, year = CASES[name]
    i = np.arange(1, len(days) + 1)
    returns = pd.Series(drift + size * np.sin(i * i * 0.7) * (1 + 0.5 * np.sin(i / 40)), index=days)
    start = pd.Series([1.0], index=[days[0] - pd.Timedelta(days=1)])  # QuantStats ilk günün getirisini de sayar
    equity = pd.concat([start, (1 + returns).cumprod()])
    cash = pd.Series(1.03 ** (1 / year) - 1, index=equity.index)
    measured = {"sharpe": basic.sharpe(equity), "sharpe_faiz_3": basic.sharpe(equity, cash_returns=cash),
                "sortino": basic.sortino(equity), "max_drawdown": basic.max_drawdown(equity),
                "annual_return": basic.annual_return(equity),
                "annual_volatility": basic.annual_volatility(equity)}
    assert measured == pytest.approx(EXPECTED[name], rel=1e-6, abs=1e-6)
