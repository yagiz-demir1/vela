"""Bir güne benzeyen geçmiş günler ve sonrasında ne oldu (G-1613).

Benzer gün: aynı yönde, aynı kaynaktan (sektör ya da şirketin kendisi), boyu `SMALLER`–`LARGER` kat. Yalnız o günden ve ayrılmış
dönemden önceki günler sayılır; sonrasına bakan aralık da ayrılmış döneme girmez. Aynı gün birkaç şirkette olduysa tek örnektir.

`chance`: bütün örnek günler takvimde birlikte kaydırılınca (aralarındaki uzaklık korunur) sonrası kaç kez bu kadar uç çıkıyor.
Sonrası, o güne kadarki oynaklığa ve örneklerin kendi boyuna bölünerek karşılaştırılır (`questions.calm_sizes`, `pull`, G-2148): sert günler
oynak dönemlerde toplanır, bölünmeyince hiçbir ilişki yokken %47'ye kadar yanlış alarm veriyordu.
Sonrası tahmindir: ölçülen gün son kapanışsa kaydedilir, süresi dolunca puanlanır (`forecasts`, `after`; G-2149).
`FEW`ten az örnekte aralık verilmez, yalnız günler listelenir.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.causal.blocks import times_usual
from vela.causal.forecasts import FORECAST
from vela.causal.influence import real_closes
from vela.causal.questions import calm_sizes, pull

SPANS = (1, 5, 20, 60)
CLAIM = 0.01  # dört aralığa birden bakıldığı için %5 değil
SMALLER, LARGER = 0.67, 1.5
FEW = 8
APART = 5  # aynı şirketin iki örneği, son örnek ile ölçülen gün arasında en az bu kadar işlem günü
SHIFTS = 500
AT_ONCE = 50  # kaydırma: kalabalık sektörde bellek şişmesin
HALF_LIFE = 10  # işlem günü
BACK_WITHIN, MONTH = 250, 20
LISTED = 8
LISTED_SPANS = (5, 20)


def _alike(days: pd.DataFrame, target: pd.Series, times: float, before: pd.Timestamp) -> list[tuple[pd.Timestamp, float]]:
    size = times_usual(days["move"]).abs()
    own = days["own"].abs() > days["sector"].abs()
    same = (days["move"] * target["move"] > 0) & (own == (abs(target["own"]) > abs(target["sector"])))
    fits = same & size.between(times * SMALLER, max(times * LARGER, times + 1)) & (days.index < before)
    kept, last = [], -APART
    for row in np.flatnonzero(fits):
        if row - last >= APART:
            kept.append((days.index[row], float(days["move"].iloc[row])))
            last = row
    return kept


def _each_after(after: np.ndarray, rows: np.ndarray, who: np.ndarray) -> np.ndarray:
    """`after`: gün × şirket; örnek başına o günün şirketlerinin ortalaması, hiçbiri yoksa boş. `rows` birkaç kaydırma da olabilir."""
    picked = np.where(who, after[rows], np.nan)
    count = np.isfinite(picked).sum(axis=-1)
    return np.where(count > 0, np.nansum(picked, axis=-1) / np.maximum(count, 1), np.nan)


def _after(levels: np.ndarray, rows: np.ndarray, who: np.ndarray, end: int) -> list[dict]:
    found = []
    moves = np.vstack([np.full(levels.shape[1], np.nan), levels[1:end] / levels[:end - 1] - 1]) * 100
    sizes = np.column_stack([calm_sizes(column, HALF_LIFE) for column in moves.T])
    for span in SPANS:
        after = (levels[span:end] / levels[:end - span] - 1) * 100
        inside = rows < len(after)
        each = _each_after(after, rows[inside], who[inside])
        each = each[np.isfinite(each)]
        if len(each) < FEW:
            continue
        first = int(np.flatnonzero(np.isfinite(after).any(axis=1))[0])
        width = len(after) - first
        steps = np.unique(np.linspace(0, width - 1, min(SHIFTS, width - 1) + 1).astype(int))  # 0. kaydırma ölçümün kendisidir
        plain = (after - pd.DataFrame(after).median().to_numpy()) / sizes[:len(after)]  # ortanca: tek kriz bütün dönemin olağanını kaydırmasın
        shifted = first + (rows[inside] - first + steps[:, None]) % width
        parts = np.array_split(shifted, -(-len(shifted) // AT_ONCE))
        pulls = np.concatenate([pull(_each_after(plain, part, who[inside])) for part in parts])
        pulls = pulls[np.isfinite(pulls)]
        usual_pull = np.median(pulls[1:])
        medians = pd.concat([pd.DataFrame(_each_after(after, part, who[inside])).median(axis=1) for part in parts]).iloc[1:]
        found.append({"days": span, "n": len(each), "median": float(np.median(each)), "low": float(np.percentile(each, 25)), "high": float(np.percentile(each, 75)),
                      "worst": float(each.min()), "best": float(each.max()),
                      "wide_low": float(np.percentile(each, 10)), "wide_high": float(np.percentile(each, 90)), "down": float((each < 0).mean()), "usual": float(medians.median()),
                      "chance": float((np.abs(pulls - usual_pull) >= abs(pulls[0] - usual_pull) - 1e-12).mean())})
    return found


def _back(levels: np.ndarray, rows: np.ndarray, who: np.ndarray, end: int, down: bool) -> dict | None:
    """Önceki fiyata dönüş: `BACK_WITHIN` günü tamamlanan örneklerde."""
    waits = []
    for row, members in zip(rows, who, strict=True):
        if row < 1 or row + BACK_WITHIN >= end:
            continue
        later, before = levels[row + 1:row + BACK_WITHIN + 1, members], levels[row - 1, members]
        there = later >= before if down else later <= before
        waits.append(float(np.median(np.where(there.any(axis=0), there.argmax(axis=0) + 1, BACK_WITHIN + 1))))
    if len(waits) < FEW:
        return None
    middle = float(np.median(waits))
    return {"n": len(waits), "median": int(middle) if middle <= BACK_WITHIN else None, "within": float(np.mean(np.array(waits) <= BACK_WITHIN)),
            "month": float(np.mean(np.array(waits) <= MONTH))}


def _next_days(levels: np.ndarray, row: int, members: np.ndarray) -> dict[str, float | None]:
    """Listelenen bir örneğin kendi sonrası; ölçülen günden ya da ayrılmış dönemden sonraya düşen boştur."""
    found = {}
    for span in LISTED_SPANS:
        change = (levels[row + span, members] / levels[row, members] - 1) * 100 if row + span < len(levels) else np.array([])
        change = change[np.isfinite(change)]
        found[str(span)] = float(change.mean()) if len(change) else None
    return found


def similar(companies: list[tuple[str, pd.DataFrame, pd.Series]], day: str, *, until: str) -> dict:
    """`companies`: (sembol, `Influence.days`, kapanış); ilki ölçülen hisse, öbürleri istenirse aynı sektörden. `until`: ayrılmış
    dönemin ilk günü."""
    own_days = companies[0][1]
    moment = pd.Timestamp(day)
    target, times = own_days.loc[moment], abs(float(times_usual(own_days["move"]).loc[moment]))
    companies = [(symbol, days, real_closes(level)) for symbol, days, level in companies]
    own_level = companies[0][2]
    earlier = own_level.index[own_level.index <= moment]
    before = min(earlier[max(len(earlier) - APART, 0)], pd.Timestamp(until))
    events: dict[pd.Timestamp, dict[int, float]] = {}
    for place, (_, days, _) in enumerate(companies):
        for when, move in _alike(days, target, times, before):
            events.setdefault(when, {})[place] = move
    calendar = own_level.index[own_level.index < before]
    events = {when: moves for when, moves in sorted(events.items()) if when in calendar}
    levels = np.column_stack([level.reindex(calendar.union(level.index)).ffill().where(lambda known: known.index <= level.index[-1])
                              .reindex(calendar).to_numpy(dtype=float) for _, _, level in companies])
    rows = calendar.get_indexer(list(events))
    who = np.array([[place in moves for place in range(len(companies))] for moves in events.values()]).reshape(len(events), len(companies))
    few = len(events) < FEW
    moved = np.array([np.mean(list(moves.values())) for moves in events.values()])
    listed = [{"date": str(when.date()), "move": float(move), "count": len(moves), "symbol": companies[next(iter(moves))][0],
               "after": _next_days(levels, row, members)}
              for (when, moves), move, row, members in list(zip(events.items(), moved, rows, who, strict=True))[-LISTED:]]
    return {"kind": FORECAST, "n": len(events), "few": few, "times": times, "source": "company" if abs(target["own"]) > abs(target["sector"]) else "sector",
            "days": listed[::-1], "down": bool(target["move"] < 0), "milder": int((np.abs(moved) < abs(target["move"])).sum()),
            "typical": {"median": float(np.median(moved)), "low": float(moved.min()), "high": float(moved.max())} if events else None,
            "after": [] if few else _after(levels, rows, who, len(calendar)),
            "back": None if few else _back(levels, rows, who, len(calendar), target["move"] < 0)}


def forecasts(symbol: str, found: dict, day: str, *, sector: bool, peers: bool) -> list[dict]:
    """`similar`ın kaydedilecek tahminleri, aralık başına bir tane; `day`: son kapanış."""
    return [{"source": "similar", "symbol": symbol, "sector": sector, "about": {"peers": peers, "days": row["days"]}, "base": day,
             "due": str((pd.Timestamp(day) + pd.offsets.BDay(row["days"])).date()), "expected": row["median"], "direction": int(np.sign(row["median"] - row["usual"])),
             "low": row["wide_low"], "high": row["wide_high"], "usual": row["usual"], "unit": "%", "claims": row["chance"] < CLAIM} for row in found["after"]]


def after(one: dict, level: pd.Series) -> tuple[str, str, float] | None:
    """Tahminin sonucu: o günün kapanışından `days` işlem günü sonrasına, yüzde.

    Sonuç bir kez yazılır: sonrasında kapanış yoksa son fiyat yarım inmiş olabilir, beklenir."""
    known = real_closes(level)[one["base"]:]
    days = one["about"]["days"]
    if len(known) <= days + 1 or str(known.index[0].date()) != one["base"]:
        return None
    return one["base"], str(known.index[days].date()), float((known.iloc[days] / known.iloc[0] - 1) * 100)
