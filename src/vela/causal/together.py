"""Sebepler birlikte ve Zincir (G-1617): aynı haftanın hareketi, haftalık serilerle (`causal.weekly`).

`together`: bir varlığın oynamasının ne kadarını hangi sebep açıklıyor. Sebepler birbirine bağlı olduğu için pay, sebebin bütün
sıralamalarda getirdiği ek açıklamanın ortalamasıdır (Shapley); payların toplamı açıklanan oranı verir. Oran, sebep sayısına göre
düzeltilir: ilgisiz bir sebep de rastgele birkaç puan "açıklar".
`chain`: A → B → C yolunda her halkanın eğimi ve çarpımı; yanında A → C'nin doğrudan ölçümü.
Aralıklar %90'dır, 8 haftalık blokları yeniden çekerek bulunur (oynak haftalar art arda gelir).
"""

from __future__ import annotations

from itertools import combinations
from math import factorial

import numpy as np
import pandas as pd

from vela.causal.questions import period_numbers

ENOUGH = 40  # hafta
BLOCK = 8
DRAWS = 400
AGAINST = 0.4  # "ters" haftada sebep, olağan haftasının en az bu kadarı kadar oynar
MOST_CAUSES, MOST_LINKS = 4, 5
STRONG, MIDDLE = 0.4, 0.15
MEASURED_PERIOD = 1  # zincir 2018'den ayrılmış döneme kadar ölçülür
STEPS = {"tcmb": 100, "bp": 25, "%": 5}  # zincirin ilk halkası bu kadar oynar


def usual_sizes(weeks: pd.DataFrame, names: list[str], until: str) -> dict[str, float]:
    """Olağan haftanın boyu. Hareketsiz haftalar sayılmaz: TCMB çoğu hafta karar vermez."""
    known = weeks.loc[weeks.index < until, names]
    return {name: float(np.sqrt((known[name][known[name] != 0].dropna() ** 2).mean())) for name in names}


def _slopes(cov: np.ndarray, target: int, causes: list[int]) -> np.ndarray:
    """En küçük kareler; `cov` tek tablo ya da tablo yığını olabilir."""
    inner = cov[..., causes, :][..., :, causes]
    scale = np.trace(inner, axis1=-2, axis2=-1)[..., None, None] * 1e-10 + 1e-12
    return np.linalg.solve(inner + scale * np.eye(len(causes)), cov[..., causes, target][..., None])[..., 0]


def _explained(cov: np.ndarray, causes: list[int], n: int) -> float:
    """Açıklanan oran, sebep sayısına göre düzeltilmiş (0. sütun hedeftir)."""
    if not causes:
        return 0.0
    raw = float(_slopes(cov, 0, causes) @ cov[causes, 0] / cov[0, 0])
    return 1 - (1 - raw) * (n - 1) / (n - len(causes) - 1)


def _shares(cov: np.ndarray, count: int, n: int) -> list[float]:
    everyone = range(1, count + 1)
    value = {group: _explained(cov, list(group), n) for size in range(count + 1) for group in combinations(everyone, size)}
    found = []
    for one in everyone:
        others = [group for group in value if one not in group]
        found.append(sum(factorial(len(group)) * factorial(count - len(group) - 1) / factorial(count)
                         * (value[tuple(sorted((*group, one)))] - value[group]) for group in others))
    return found


def _resampled(rows: np.ndarray) -> np.ndarray:
    """Yeniden çekilen haftaların kovaryans tabloları (DRAWS × sütun × sütun). Aynı soru aynı aralığı verir."""
    n = len(rows)
    starts = np.random.default_rng(11).integers(0, n - BLOCK + 1, (DRAWS, -(-n // BLOCK)))
    drawn = rows[(starts[:, :, None] + np.arange(BLOCK)).reshape(DRAWS, -1)[:, :n]]
    drawn = drawn - drawn.mean(axis=1, keepdims=True)
    return np.einsum("bni,bnj->bij", drawn, drawn) / n


def _range(values: np.ndarray, center: float, weeks: int) -> tuple[float, float]:
    """%90 aralık. Az blokta çekilişler gerçek belirsizliği küçük gösterir (110 haftada ilgisiz sebep %10 yerine %15 "belirgin" çıkıyordu):
    uçlar, t dağılımının normalden genişliği kadar açılır."""
    blocks = weeks / BLOCK
    wider = (1 + (1.645**2 + 1) / (4 * (blocks - 1))) * np.sqrt(blocks / (blocks - 1))
    low, high = np.percentile(values, [5, 95])
    return float(center - (center - low) * wider), float(center + (high - center) * wider)


def _by_period(weeks: pd.DataFrame, names: list[str], until: str) -> list[pd.DataFrame]:
    known = weeks[names].dropna()
    number = period_numbers(known.index, until)
    return [known[number == one] for one in range(3)]


def _cov(rows: pd.DataFrame) -> np.ndarray:
    return np.cov(rows.to_numpy(), rowvar=False, bias=True)


def together(weeks: pd.DataFrame, target: str, causes: list[str], *, period: int, until: str) -> dict:
    """`period`: hangi dönem ölçülür (`period_numbers`)."""
    names, places = [target, *causes], list(range(1, len(causes) + 1))
    parts = _by_period(weeks, names, until)
    rows = parts[period]
    answer = {"n": len(rows), "target": target, "few": len(rows) < ENOUGH}
    if answer["few"]:
        return answer
    cov = _cov(rows)
    slopes, sizes = _slopes(cov, 0, places), usual_sizes(weeks, causes, until)
    drawn = _resampled(rows.to_numpy())
    drawn_slopes = _slopes(drawn, 0, places)
    raw = np.einsum("bi,bi->b", drawn_slopes, drawn[:, places, 0]) / drawn[:, 0, 0]
    explained = _explained(cov, places, len(rows))
    low, high = _range(1 - (1 - raw) * (len(rows) - 1) / (len(rows) - len(causes) - 1), explained, len(rows))
    signs = np.array([np.sign(_slopes(_cov(part), 0, places)) for part in parts if len(part) >= ENOUGH])
    found = []
    for i, (name, share) in enumerate(zip(causes, _shares(cov, len(causes), len(rows)), strict=True)):
        size = sizes[name]
        edge = _range(drawn_slopes[:, i], slopes[i], len(rows))
        state = "unclear" if edge[0] * edge[1] <= 0 else "single" if len(signs) < 2 else "steady" if len(set(signs[:, i])) == 1 else "varies"
        found.append({"name": name, "share": max(share, 0.0), "size": size, "effect": float(slopes[i] * size), "low": edge[0] * size,
                      "high": edge[1] * size, "state": state})
    return answer | {"explained": max(explained, 0.0), "low": max(low, 0.0), "high": min(max(high, 0.0), 1.0), "causes": found,
                     "against": _against(rows, slopes, [sizes[name] for name in causes]), "weeks": _notable(rows, slopes)}


def _against(rows: pd.DataFrame, slopes: np.ndarray, sizes: list[float]) -> list[dict]:
    """Kaç sebep aynı hafta varlığı belirgin biçimde aşağı itti, o haftalarda varlık ne yaptı."""
    pushes = rows.iloc[:, 1:].to_numpy() * np.sign(slopes)
    count = (pushes < -AGAINST * np.array(sizes)).sum(axis=1)
    values = rows.iloc[:, 0].to_numpy()
    groups = [(one, values[count == one]) for one in range(len(slopes) + 1)]
    return [{"count": one, "n": len(found), "mean": float(found.mean()), "down": float((found < 0).mean())} for one, found in groups if len(found) > 3]


def _notable(rows: pd.DataFrame, slopes: np.ndarray) -> list[dict]:
    """Son hafta, en kötü 5 ve en iyi 3 hafta: hareketi sebeplere bölünmüş. Payların toplamı haftanın hareketidir."""
    parts = slopes * rows.iloc[:, 1:].to_numpy()
    values = rows.iloc[:, 0].to_numpy()
    order = np.argsort(values)
    places = dict.fromkeys([len(rows) - 1, *order[:5].tolist(), *order[-3:].tolist()])
    return [{"date": str(rows.index[row].date()), "move": float(values[row]), "parts": parts[row].tolist(),
             "rest": float(values[row] - parts[row].sum())} for row in places]


def chain(weeks: pd.DataFrame, links: list[str], *, first_unit: str, until: str) -> dict:
    """`links`: ilk halkadan sonuca. İlk halka `step` kadar oynayınca her halkada ne beklenir."""
    parts = _by_period(weeks, links, until)
    rows = parts[MEASURED_PERIOD]
    if len(rows) < ENOUGH:
        return {"n": len(rows), "few": True}
    after = np.arange(1, len(links))

    def slopes_of(cov: np.ndarray) -> np.ndarray:
        return cov[..., after, after - 1] / cov[..., after - 1, after - 1]

    def direct_of(cov: np.ndarray) -> np.ndarray:
        return cov[..., -1, 0] / cov[..., 0, 0]

    cov, drawn = _cov(rows), _resampled(rows.to_numpy())
    drawn = drawn[(np.diagonal(drawn, axis1=1, axis2=2) > 0).all(axis=1)]  # hiç kararı olmayan çekiliş ölçülemez
    slopes, spread = slopes_of(cov), slopes_of(drawn)
    signs = np.array([np.sign(slopes_of(_cov(part))) for part in parts if len(part) >= ENOUGH and (part.std() > 0).all()])
    step = STEPS.get(links[0], STEPS[first_unit])
    reached, found = step * np.cumprod(slopes), []
    for i, slope in enumerate(slopes):
        edge = _range(spread[:, i], slope, len(rows))
        fit = float(cov[i + 1, i] ** 2 / cov[i, i] / cov[i + 1, i + 1])
        state = "broken" if edge[0] * edge[1] <= 0 else "varies" if len(set(signs[:, i])) > 1 else "strong" if fit > STRONG else "middle" if fit > MIDDLE else "weak"
        ends = sorted(reached[i] / slope * side if slope else 0.0 for side in edge)
        found.append({"value": float(reached[i]), "low": ends[0], "high": ends[1], "fit": fit, "state": state})
    straight = float(direct_of(cov) * step)
    total, direct = _range(spread.prod(axis=1) * step, reached[-1], len(rows)), _range(direct_of(drawn) * step, straight, len(rows))
    return {"n": len(rows), "few": False, "step": step, "since": str(rows.index[0].date()), "until": str(rows.index[-1].date()), "links": found,
            "total": {"value": float(reached[-1]), "low": total[0], "high": total[1]},
            "direct": {"value": straight, "low": direct[0], "high": direct[1]},
            "weakest": int(np.argmin([one["fit"] for one in found])), "fit": float(cov[-1, 0] ** 2 / cov[0, 0] / cov[-1, -1])}
