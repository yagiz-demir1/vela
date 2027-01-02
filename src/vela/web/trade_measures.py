"""İşlem ölçülerinin ortak hesabı (G-1420, G-1460): tek test ile toplu testin sembol satırı aynı sayıyı verir."""

import numpy as np
import pandas as pd

from vela.metrics.trades import net_trade_returns, profit_factor


def cost_table(cost_bps: "float | pd.Series", index: pd.DatetimeIndex) -> "float | pd.DataFrame":
    """Maliyet (bps): tek sayı olduğu gibi; günlük seri (hacme göre kayma, G-310) `index` günlerine yayılmış tek sütun."""
    return cost_bps.reindex(index, method="ffill").to_frame() if isinstance(cost_bps, pd.Series) else cost_bps


def paid_returns(filled: pd.Series, positions: pd.Series, cost_bps: "float | pd.Series", borrow_bps: float,
                 next_open: bool, fx: pd.Series | None = None) -> np.ndarray:
    """İşlem başına net getiri, tek varlıkta. `filled`: motorun kazandığı fiyatlar. `next_open`: işlem ertesi gün, o
    günün maliyetiyle yapılır; son sinyal henüz işlem görmedi. `fx`: `filled` fiyatlarının kuru (`net_trade_returns`).

    Kısmi pozisyonun kayması burada açılıştan açılışa ölçülür; motor onu günün kapanışında geri çeker (G-2249): işlem başına
    maliyet, eğridekinden biraz ayrılabilir."""
    paid = np.broadcast_to(np.asarray(cost_table(cost_bps, filled.index), dtype=float) / 10000, (len(filled), 1)).copy()
    if next_open:
        paid[:-1], paid[-1] = paid[1:].copy(), 0.0
    return net_trade_returns(filled.to_frame("close"), positions.to_frame("close"), paid, borrow_bps,
                             fx=None if fx is None else fx.to_frame("close"))


def trade_summary(trades: pd.DataFrame) -> dict[str, float | None]:
    """İşlem listesinden kâr faktörü ile en kötü ve en iyi noktanın işlem başına ortalaması (MAE / MFE); işlem yoksa None."""
    return measure_summary(trades["net_getiri"], trades["en_kotu"], trades["en_iyi"])


def measure_summary(net, worst, best) -> dict[str, float | None]:
    """`trade_summary`'nin sayıları, işlem tablosu kurmadan (G-1299; toplu testte sembol başına): işlem başına net getiri
    ile en kötü ve en iyi nokta ayrı ayrı verilir."""
    if len(net) != len(worst):  # tablo yolunun kendisi: dolu tabloda pandas reddeder, boş tabloya boş ölçülü satır ekler
        table = pd.DataFrame({"en_kotu": worst, "en_iyi": best})
        table["net_getiri"] = net
        net, worst, best = table["net_getiri"], table["en_kotu"], table["en_iyi"]
    return {"profit_factor": profit_factor(net),
            "avg_worst": float(pd.Series(worst).mean()) if len(worst) else None,
            "avg_best": float(pd.Series(best).mean()) if len(best) else None}
