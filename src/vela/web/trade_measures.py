"""İşlem ölçülerinin ortak hesabı (G-1420, G-1460): tek test ile toplu testin sembol satırı aynı sayıyı verir."""

import numpy as np
import pandas as pd

from vela.metrics.trades import net_trade_returns, profit_factor


def cost_table(cost_bps: "float | pd.Series", index: pd.DatetimeIndex) -> "float | pd.DataFrame":
    """Maliyet (bps): tek sayı olduğu gibi; günlük seri (hacme göre kayma, G-310) `index` günlerine yayılmış tek sütun."""
    return cost_bps.reindex(index, method="ffill").to_frame() if isinstance(cost_bps, pd.Series) else cost_bps


def paid_returns(filled: pd.Series, positions: pd.Series, cost_bps: "float | pd.Series", borrow_bps: float,
                 next_open: bool) -> np.ndarray:
    """İşlem başına net getiri, tek varlıkta. `filled`: motorun kazandığı fiyatlar. `next_open`: işlem ertesi gün, o
    günün maliyetiyle yapılır; son sinyal henüz işlem görmedi."""
    paid = np.broadcast_to(np.asarray(cost_table(cost_bps, filled.index), dtype=float) / 10000, (len(filled), 1)).copy()
    if next_open:
        paid[:-1], paid[-1] = paid[1:].copy(), 0.0
    return net_trade_returns(filled.to_frame("close"), positions.to_frame("close"), paid, borrow_bps)


def trade_summary(trades: pd.DataFrame) -> dict[str, float | None]:
    """İşlem listesinden kâr faktörü ile en kötü ve en iyi noktanın işlem başına ortalaması (MAE / MFE); işlem yoksa None."""
    return {"profit_factor": profit_factor(trades["net_getiri"]),
            "avg_worst": float(trades["en_kotu"].mean()) if len(trades) else None,
            "avg_best": float(trades["en_iyi"].mean()) if len(trades) else None}
