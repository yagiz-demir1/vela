"""Finansallar sekmesinin oran geçmişi (G-923): F/K, PEG, PD/DD, FD/FAVÖK, marjlar ve son 12 ay toplamları gün gün.

Hesap strateji testlerindekiyle aynıdır (`fundamentals_pit.on_bars`): her gün yalnız o gün açıklanmış dönemler
kullanılır. Burada sadece sayfanın çizeceği diziler hazırlanır.
"""

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from vela.data import dollar_view
from vela.data import fundamentals_pit as pit
from vela.data.fundamentals import _format_col

RATIOS = ("fk", "peg", "pddd", "fd_favok", "brut_marj", "favok_marj", "net_marj")
TOTALS = ("revenue", "net_income", "free_cash_flow")  # son 4 çeyreğin toplamı (yoksa son yıl)
MARGINS = {"brut_marj": "gross_profit", "favok_marj": "ebitda", "net_marj": "net_income"}
NO_DATA = "Bu şirket için oran geçmişi yok: kaynakta dönem ya da fiyat bulunamadı."

NO_RATE = "Fiyat ve tablo para birimi farklı, kur yok: F/K, PEG, PD/DD ve FD/FAVÖK hesaplanmadı."
CONVERTED = "Tablo para birimi fiyatınkinden farklı: F/K, PEG, PD/DD ve FD/FAVÖK'te piyasa değeri her günün kuruyla çevrildi."


def _plain(values: np.ndarray) -> list[float | None]:
    """5 anlamlı basamak yeter (cevap küçülür); NaN ve sonsuz → None."""
    return [float(f"{value:.5g}") if np.isfinite(value) else None for value in values]


def points(symbol: str, records: list[dict], first: date, last: date, usd: pd.Series | None) -> list[dict[str, Any]]:
    """Her bilanço bir nokta (G-1887): açıklandığı gün, son 12 ayın toplamları ve marjları. Aynı dönemin sonradan
    verilen kalemi yeni nokta olmaz, eksik değeri doldurur. `usd`: o günün dolar kuru (çevirme yoksa None)."""
    out: list[dict[str, Any]] = []
    newest = ""
    for known in pit.known_days(records):
        end = max(r["end"] for r in records if r["available"] <= known)
        if end < newest:
            continue
        state = pit.state_at(records, date.fromisoformat(known))
        flows = state["flows"]
        revenue = flows.get("revenue")
        values = {name: flows.get(name) for name in TOTALS}
        for name, key in MARGINS.items():
            part = flows.get(key)
            values[name] = part / revenue * 100 if part is not None and revenue and revenue > 0 else None
        if end == newest and out:
            point, guess = out[-1], "ebitda" in state["estimated"]
            old = point["values"]
            if old["favok_marj"] is None or (point["estimated"] and not guess):  # kesin değer tahminin yerine geçer
                old["favok_marj"], point["estimated"] = values["favok_marj"], guess
            point["values"] = {name: value if old[name] is None else old[name] for name, value in values.items()}
            continue
        newest = end
        when = date.fromisoformat(end)
        day, guessed = dollar_view.report_day(symbol, when, records, last)
        quarterly = any(r["end"] == end and r["kind"] == "Q" for r in records)
        out.append({"known": known, "day": day.isoformat(), "period": _format_col(pd.Timestamp(when), "quarterly" if quarterly else "annual"),
                    "guessed": guessed, "estimated": "ebitda" in state["estimated"], "values": values,
                    "usd": None if usd is None else dollar_view.rate_on(usd, day)})
    # Dizilerin ilk günü, o gün geçerli olan bilançonun açıklanmasından sonradır: o bilanço da noktadır.
    start = max((point["known"] for point in out if point["known"] <= first.isoformat()), default="")
    kept = [point for point in out if point["known"] >= start and point["day"] <= last.isoformat()
            and any(value is not None for value in point["values"].values())]
    return [{**{key: value for key, value in point.items() if key != "known"}, "values": {name: None if value is None else float(f"{value:.5g}")
                                 for name, value in point["values"].items()}} for point in kept]


def latest_pe(symbol: str, daily: pd.DataFrame, data: dict[str, Any], catalog_currency: str | None,
              read_fx: pit.ReadFx | None = None) -> tuple[bool, float | None]:
    """(hesaplanabildi mi, F/K): grafikteki F/K'nın son değeri (G-2329). Zararda (True, None); kâr, pay sayısı ya da kur
    bilinmiyorsa (False, None)."""
    daily = daily.dropna(subset=["close"]) if not daily.empty else daily
    records = data.get("records") or []
    if not records or daily.empty:
        return False, None
    scale = pit.money_scale(symbol, data.get("currency"), catalog_currency, daily, read_fx)
    values = pit.inputs_on_last_bar(records, daily, scale, "fk", pit.current_rows(data))
    profit, worth = values.get("net_kar"), values.get("piyasa_degeri")
    if profit is not None and profit <= 0:
        return True, None
    return (True, worth / profit) if profit and worth else (False, None)


def build(symbol: str, daily: pd.DataFrame, data: dict[str, Any], catalog_currency: str | None,
          read_fx: pit.ReadFx | None = None) -> dict[str, Any]:
    """`data`: `fundamentals_pit.load` cevabı; `read_fx`: kur mumları (tablosu başka para biriminde olan şirket). Döner: tarihler ve aynı uzunlukta diziler; hiç değer yoksa
    `available: False`."""
    records = data.get("records") or []
    if not records or daily.empty:
        return {"available": False, "message": NO_DATA}
    scale = pit.money_scale(symbol, data.get("currency"), catalog_currency, daily, read_fx)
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
    currency = (data.get("currency") or {}).get("financial") or catalog_currency
    try:
        usd = dollar_view.rates(currency, read_fx)
    except ValueError:  # kur okunamadı: noktalar kendi parasıyla
        usd = None
    return {
        "available": True,
        "source": data.get("source"),
        "currency": currency,
        "note": NO_RATE if scale is None else CONVERTED if isinstance(scale, np.ndarray) else None,
        "dates": list(days[first:].strftime("%Y-%m-%d")),
        "series": {name: _plain(values[first:]) for name, values in columns.items()},
        # FD/FAVÖK ve FAVÖK marjının tahmini olduğu günler (noktalı çizilir); kesin değer yıllık rapordan
        "estimated": {"favok": [bool(flag) for flag in estimated[first:]]},
        "points": points(symbol, records, days[first].date(), days[-1].date(), usd),
        "missing": {"favok": [bool(flag) for flag in missing[first:]]},
    }
