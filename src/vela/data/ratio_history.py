"""Finansallar sekmesinin oran geçmişi (G-923): F/K, PEG, PD/DD, FD/FAVÖK, marjlar ve son 12 ay toplamları gün gün.

Hesap strateji testlerindekiyle aynıdır (`fundamentals_pit.on_bars`): her gün yalnız o gün açıklanmış dönemler
kullanılır. Burada sadece sayfanın çizeceği diziler hazırlanır.
"""

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from vela.data import fundamentals_pit as pit

RATIOS = ("fk", "peg", "pddd", "fd_favok", "brut_marj", "favok_marj", "net_marj")
TOTALS = ("revenue", "net_income", "free_cash_flow")  # son 4 çeyreğin toplamı (yoksa son yıl)
NO_DATA = "Bu şirket için oran geçmişi yok: kaynakta dönem ya da fiyat bulunamadı."


def _plain(values: np.ndarray) -> list[float | None]:
    """5 anlamlı basamak yeter (cevap küçülür); NaN ve sonsuz → None."""
    return [float(f"{value:.5g}") if np.isfinite(value) else None for value in values]


def build(symbol: str, daily: pd.DataFrame, data: dict[str, Any], catalog_currency: str | None) -> dict[str, Any]:
    """`data`: `fundamentals_pit.load` cevabı. Döner: tarihler ve aynı uzunlukta diziler; hiç değer yoksa
    `available: False`."""
    records = data.get("records") or []
    if not records or daily.empty:
        return {"available": False, "message": NO_DATA}
    scale = pit.price_scale(symbol, data.get("currency"), catalog_currency)
    ratios = pit.on_bars(records, daily, scale, pit.current_rows(data))
    index = pd.DatetimeIndex(daily.index)
    days = (index.tz_convert("UTC").tz_localize(None) if index.tz is not None else index).normalize()
    columns = {name: ratios[pit.COLUMN_PREFIX + name].to_numpy(dtype=float) for name in RATIOS}
    columns |= {name: np.full(len(days), np.nan) for name in TOTALS}
    estimated = np.zeros(len(days), dtype=bool)  # G-1195: o gün FAVÖK tahmini mi (yıllık amortismanla)
    missing = np.zeros(len(days), dtype=bool)  # faaliyet kârı var, amortisman yok: FAVÖK hesaplanamıyor
    for known in pit.known_days(records):
        state = pit.state_at(records, date.fromisoformat(known))
        flows = state["flows"]
        start = days.searchsorted(pd.Timestamp(known))
        estimated[start:] = "ebitda" in state["estimated"]
        missing[start:] = flows.get("ebitda") is None and flows.get("operating_income") is not None
        for name in TOTALS:
            columns[name][start:] = np.nan if flows.get(name) is None else flows[name]
    filled = np.flatnonzero(np.any([np.isfinite(values) for values in columns.values()], axis=0))
    if not len(filled):
        return {"available": False, "message": NO_DATA}
    first = filled[0]
    return {
        "available": True,
        "source": data.get("source"),
        "currency": (data.get("currency") or {}).get("financial") or catalog_currency,
        "note": None if scale is not None else "Fiyat ve tablo para birimi farklı: F/K, PEG, PD/DD ve FD/FAVÖK hesaplanmadı.",
        "dates": list(days[first:].strftime("%Y-%m-%d")),
        "series": {name: _plain(values[first:]) for name, values in columns.items()},
        # FD/FAVÖK ve FAVÖK marjının tahmini olduğu günler (noktalı çizilir); kesin değer yıllık rapordan
        "estimated": {"favok": [bool(flag) for flag in estimated[first:]]},
        "missing": {"favok": [bool(flag) for flag in missing[first:]]},
    }
