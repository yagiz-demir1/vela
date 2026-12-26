"""Tek testte piyasa rejimine göre sonuç (07.12).

Hesap `vela.metrics.regime`'de; burada sadece günlük mumlar okunup ekranın beklediği biçime çevrilir.
"""

import pandas as pd

from vela.metrics import finite_or_none
from vela.metrics.regime import (
    METHOD_TEXT, MIN_DAYS, VOL_METHOD_TEXT, VOL_ORDER, market_regime, regime_breakdown, volatility_regime,
)


def strategy_regimes(close: pd.Series, equity: pd.Series, benchmark: pd.Series, positions: pd.Series) -> dict:
    """Tek test yanıtındaki `regimes` alanı: yöntem ve rejim başına strateji / al-tut getirisi.

    close: stratejinin gördüğü bütün yerel kapanışlar (rejim geçmişe bakarak hesaplanır, sonra dönemle hizalanır).
    """
    rows = _clean(regime_breakdown(equity, benchmark, market_regime(close), positions))
    # G-330: ikinci eksen, yüksek / düşük oynaklık (aynı hesap, farklı etiket).
    vol_rows = _clean(regime_breakdown(equity, benchmark, volatility_regime(close), positions, order=VOL_ORDER))
    return {"method": METHOD_TEXT, "rows": rows, "min_days": MIN_DAYS,
            "volatility": {"method": VOL_METHOD_TEXT, "rows": vol_rows}}


def _clean(rows: list[dict]) -> list[dict]:
    for row in rows:
        for key in ("strategy_return", "benchmark_return", "in_market", "share", "annual_strategy",
                    "annual_benchmark", "max_drawdown", "p_value"):
            row[key] = finite_or_none(row[key]) if row[key] is not None else None
    return rows
