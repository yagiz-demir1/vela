"""Soru sor (G-1616): bir neden bir haftada oynayınca bir varlık aynı hafta ya da sonrasında ne yaptı.

`chance`: aynı sayıda ve aynı aralıklarla dizilmiş hafta takvimde kaydırılınca (her kaydırma denenir) ortalamanın kaç kez bu kadar uzak
çıktığı. Dönemlerin olağan ortalaması önce çıkarılır; yoksa örneklerin çoğu yükseliş yıllarına denk gelen soru "etki var" görünürdü.
Sonraki haftaya bakan sorular tahmin sayılır: ayrılmış dönem açılmaz. Aynı hafta geçmişi açıklar, orada açılır.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SIZES = {"any": 0.25, "clear": 1.0, "hard": 2.0}  # nedenin olağan haftasının (standart sapma) katı
FEW = 8  # daha az örnekte sayı verilmez
SPLIT = "2018-01-01"
MEASURED = 20  # bundan az haftası olan dönem yazılmaz


def period_numbers(index: pd.DatetimeIndex, until: str) -> np.ndarray:
    """Her haftanın dönemi: 0 = 2018'den önce, 1 = ayrılmış döneme kadar, 2 = sonrası."""
    return np.searchsorted([pd.Timestamp(SPLIT), pd.Timestamp(until)], index.to_numpy(), side="right")


def later(changes: pd.Series, weeks: int, unit: str) -> pd.Series:
    """O haftadan sonraki `weeks` haftanın toplam değişimi; eksik hafta varsa boş."""
    ahead = [changes.shift(-i) for i in range(1, weeks + 1)]
    if unit == "bp":
        return sum(ahead)
    grown = 1.0
    for one in ahead:
        grown = grown * (1 + one / 100)
    return (grown - 1) * 100


def usual_size(changes: pd.Series, until: str) -> float:
    """Olağan haftanın boyu; ayrılmış dönem ölçüyü değiştirmez."""
    known = changes[changes.index < until].dropna()
    return float(np.sqrt((known**2).mean()))


def _chance(values: np.ndarray, events: np.ndarray, period: np.ndarray) -> float:
    plain = values.astype(float).copy()
    for one in np.unique(period):
        plain[period == one] -= plain[period == one].mean()
    moves = np.arange(len(plain))[:, None]
    shifted = plain[(np.flatnonzero(events)[None, :] + moves) % len(plain)].mean(axis=1)
    return float((np.abs(shifted) >= abs(shifted[0]) - 1e-12).mean())  # 0. kaydırma ölçümün kendisidir


def _summary(values: np.ndarray) -> dict:
    low, high, wide_low, wide_high = np.percentile(values, [25, 75, 10, 90])
    return {"n": len(values), "median": float(np.median(values)), "mean": float(values.mean()), "low": float(low), "high": float(high),
            "wide_low": float(wide_low), "wide_high": float(wide_high), "worst": float(values.min()), "best": float(values.max()),
            "down": float((values < 0).mean()), "up": float((values > 0).mean())}


def ask(weeks: pd.DataFrame, cause: str, target: str, *, size: str, up: bool, ahead: int, until: str, target_unit: str) -> dict:
    """`weeks`: `weekly.table` (iki sütunu yeter); `until`: ayrılmış dönemin ilk günü."""
    sign = 1 if up else -1
    limit = 0.01 if cause == "tcmb" else SIZES[size] * usual_size(weeks[cause], until)
    value = weeks[target] if not ahead else later(weeks[target][weeks.index < until], ahead, target_unit)
    known = pd.DataFrame({"cause": weeks[cause], "value": value}).dropna()
    events = (known["cause"] * sign >= limit).to_numpy()
    answer = {"n": int(events.sum()), "threshold": limit * sign, "cause": cause, "target": target}
    if answer["n"] < FEW:
        return answer | {"few": True, "weeks": _weeks(known[events])}
    period = period_numbers(known.index, until)
    periods, signs = [], []
    for place in range(3):
        inside = known[period == place]
        if len(inside) < MEASURED:
            continue
        chosen = inside["value"].to_numpy()[events[period == place]]
        usual = inside["value"].to_numpy()
        periods.append({"since": str(inside.index[0].date()), "until": str(inside.index[-1].date()), "n": len(chosen), "mean": float(chosen.mean()) if len(chosen) else None,
                        "usual_low": float(np.percentile(usual, 10)), "usual_high": float(np.percentile(usual, 90)), "usual": float(usual.mean())})
        if len(chosen) >= FEW:
            signs.append(np.sign(chosen.mean() - usual.mean()))
    values = known["value"].to_numpy()
    total = sum(one["n"] for one in periods)
    return answer | _summary(values[events]) | {
        "few": False, "usual": sum(one["usual"] * one["n"] for one in periods) / total if total else float(values.mean()),
        "chance": _chance(values, events, period), "steady": len(set(signs)) == 1, "measured": len(signs), "periods": periods,
        "weeks": _weeks(known[events])}


def _weeks(rows: pd.DataFrame) -> list[dict]:
    return [{"date": str(day.date()), "cause": float(row.cause), "value": float(row.value)} for day, row in rows[::-1].iterrows()]
