"""Soru sor (G-1616): bir neden bir haftada oynayınca bir varlık aynı hafta ya da sonrasında ne yaptı.

`chance`: aynı sayıda ve aynı aralıklarla dizilmiş hafta takvimde kaydırılınca (her kaydırma denenir) ortalamanın kaç kez bu kadar uzak
çıktığı. Dönemlerin olağan ortalaması önce çıkarılır; yoksa örneklerin çoğu yükseliş yıllarına denk gelen soru "etki var" görünürdü.
Hafta, o güne kadarki oynaklığa, ortalama da kendi haftalarının boyuna bölünür (`calm_sizes`, `pull`, G-2148): kriz haftalarında iki seri de
büyük oynar, kaydırılan haftalar ise sakindir; bölünmeyince yönleri ilişkisiz seriler soruların %38'ine kadarında "etki var" görünüyordu.
Sonraki haftaya bakan sorular tahmin sayılır: ayrılmış dönem açılmaz, soru kaydedilir ve neden bir daha bu kadar oynayınca puanlanır
(`forecast`, `after`; G-2149). Aynı hafta geçmişi açıklar, orada açılır.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.causal.forecasts import FORECAST, RELATION

SIZES = {"any": 0.25, "clear": 1.0, "hard": 2.0}  # nedenin olağan haftasının (standart sapma) katı
CLAIM, CLAIM_EXAMPLES = 0.0012, 20  # kayıtta "etki var" sayılan soru: ekrandaki sınırın (`questions.js`) çok soru sorulunca indiği en sıkı hâli
FEW = 8  # daha az örnekte sayı verilmez
SPLIT = "2018-01-01"
HALF_LIFE = 8  # hafta: oynaklık ölçüsünde bir haftanın ağırlığı bu kadar sonra yarıya iner
MEASURED = 20  # bundan az haftası olan dönem yazılmaz


def period_numbers(index: pd.DatetimeIndex, until: str) -> np.ndarray:
    """Her haftanın dönemi: 0 = 2018'den önce, 1 = ayrılmış döneme kadar, 2 = sonrası."""
    return (index >= SPLIT).astype(int) + (index >= until)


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


def calm_sizes(changes: np.ndarray, half_life: float) -> np.ndarray:
    """Her güne (haftaya) kadarki olağan hareket, o gün dahil. Uzun süre duran seride sıfıra inmez: bütün dönemin dörtte birinden az olmaz."""
    squares = pd.Series(np.asarray(changes, dtype=float) ** 2)
    usual = float(np.sqrt(squares.mean()))
    known = np.sqrt(squares.ewm(halflife=half_life, ignore_na=True).mean().fillna(squares.mean()).to_numpy())  # baştaki boş gün: olağan
    return np.maximum(known, max(usual / 4, 1e-12))


def pull(values: np.ndarray) -> np.ndarray:
    """Satır başına ortalamanın, kendi değerlerinin boyuna oranı (−1…1): tek sert gün ya da oynak dönem onu büyütmez. Hiç değeri yoksa boş."""
    known = np.isfinite(values)
    count, values = known.sum(axis=-1), np.where(known, values, 0.0)
    size = np.sqrt((values**2).sum(axis=-1) * count)
    return np.where(count > 0, values.sum(axis=-1) / np.where(size > 0, size, 1.0), np.nan)


def _chance(values: np.ndarray, events: np.ndarray, period: np.ndarray, sizes: np.ndarray) -> float:
    plain = values.astype(float).copy()
    for one in np.unique(period):
        plain[period == one] -= plain[period == one].mean()
    moves = np.arange(len(plain))[:, None]
    shifted = pull((plain / sizes)[(np.flatnonzero(events)[None, :] + moves) % len(plain)])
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
    before = weeks[target][weeks.index < until] if ahead else weeks[target].shift(1)  # aynı haftanın kendi hareketi ölçüsüne girmez
    sizes = pd.Series(calm_sizes(before, HALF_LIFE), before.index)
    known = pd.DataFrame({"cause": weeks[cause], "value": value}).dropna()
    events = (known["cause"] * sign >= limit).to_numpy()
    answer = {"n": int(events.sum()), "threshold": limit * sign, "cause": cause, "target": target, "kind": FORECAST if ahead else RELATION}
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
        "chance": _chance(values, events, period, sizes[known.index].to_numpy()), "steady": len(set(signs)) == 1, "measured": len(signs), "periods": periods,
        "weeks": _weeks(known[events])}


def _weeks(rows: pd.DataFrame) -> list[dict]:
    return [{"date": str(day.date()), "cause": float(row.cause), "value": float(row.value)} for day, row in rows[::-1].iterrows()]


def forecast(found: dict, weeks: pd.DataFrame, *, size: str, up: bool, ahead: int, symbol: str | None, unit: str) -> list[dict]:
    """`ask`in kaydedilecek tahmini; `weeks`: bitmiş bütün haftalar (sorunun ölçüldüğü haftalar daha erken bitmiş olabilir)."""
    cause, target = found["cause"], found["target"]
    known = weeks[[cause, target]].dropna().index
    if not ahead or found["few"] or not len(known) or known[-1] != weeks.index[-1]:
        return []
    return [{"source": "ask", "symbol": symbol, "sector": False, "about": {"cause": cause, "target": target, "size": size, "up": up, "weeks": ahead},
             "base": str(known[-1].date()), "due": None, "expected": found["median"], "direction": int(np.sign(found["mean"] - found["usual"])),
             "low": found["wide_low"], "high": found["wide_high"], "usual": found["usual"], "unit": unit, "claims": found["chance"] < CLAIM and found["n"] >= CLAIM_EXAMPLES,
             "threshold": found["threshold"]}]


def after(one: dict, weeks: pd.DataFrame) -> tuple[str, str, float] | None:
    """Tahminin sonucu: nedenin, tahminin yazıldığı haftadan başlayarak sınırı ilk geçtiği haftadan sonra hedef ne yaptı.

    Sonrası ölçülemeyen hafta (fiyatı eksik) ve sonrası tahmin yazılırken başlamış olan hafta atlanır."""
    about, limit = one["about"], one["threshold"]
    weeks = weeks.asfreq("W-FRI")  # tablodan düşmüş hafta boş satırdır: süre takvim haftasıyla sayılır
    passed = weeks[about["cause"]] * np.sign(limit) >= abs(limit)
    starts = weeks.index[passed & (weeks.index >= one["base"]) & (weeks.index + pd.Timedelta(days=2) >= one["made"][:10])]
    moves = later(weeks[about["target"]], about["weeks"], one["unit"])
    for start in starts:
        end = weeks.index.get_loc(start) + about["weeks"]
        if end >= len(weeks):
            return None
        if np.isfinite(moves[start]):
            return str(start.date()), str(weeks.index[end].date()), float(moves[start])
    return None
