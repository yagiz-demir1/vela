"""Sert hareketler (G-2000): bir hissenin olağanın çok dışında oynadığı günler ve birkaç güne yayılan dönemler.

Commerzbank 17–30 Kasım 2026'da on işlem gününde %19 düştü; hiçbir günü tek başına sert değildi. Bu yüzden 1–`LONGEST` günlük bütün
dönemlere bakılır. Dönemin skoru, hareketinin olağan büyüklüğe oranıdır: önceki 250 günün oynaklığı × gün sayısının karekökü. En yüksek
skorludan başlanır; onu içine alan ve skoru `AS_SHARP` kadar yakın olan en uzun dönem seçilir, örtüşen ötekiler atılır. Önce şirkete özel
pay taranır (`own`), sonra toplam hareketler; onların şirkete kalmayan günleri ayrı dönemdir, katmanı en büyük payınındır. Commerzbank'ta
17–20 Kasım borsanın, 23–30 Kasım şirketindir.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from vela.causal.influence import CAUSES, WINDOW

LONGEST = 10  # işlem günü
ONE_DAY, MANY_DAYS = 3.0, 3.5  # skor eşiği; çok sayıda dönem denendiği için birkaç günlükte daha yüksek
ON_CHART = 3.0  # toplam hareketin birkaç günlük eşiği: grafikte görünen düşüş yazısız kalmasın
AS_SHARP = 0.95  # daha uzun dönem, skoru en iyisinin en az bu kadarıysa seçilir
LEFT, LEFT_SCORE = 1 / 3, 1.75  # toplam hareketin şirkete kalmayan günleri: hareketin en az üçte biri ve kendi skoru
SEEN = 0.5  # şirkete özel payın en az bu kadarı grafikte de görünmeli: borsa çökerken az düşen hisse "yükselmiş" sayılmaz
MIN_BEFORE = 60  # olağan büyüklük en az bu kadar günden


@dataclass(frozen=True)
class SharpMove:
    first: pd.Timestamp
    last: pd.Timestamp
    layer: str  # "company", "market" ya da "sector"
    score: float


def _periods(share: pd.Series, since: pd.Timestamp, many_days: float = MANY_DAYS) -> list[tuple[float, int, int]]:
    """(skor, ilk gün, son gün), örtüşmeyen, günlere göre sıralı."""
    usual = share.rolling(WINDOW, min_periods=MIN_BEFORE).std().shift(1).to_numpy()
    values = np.nan_to_num(share.to_numpy(dtype=float))
    total = np.concatenate(([0.0], values.cumsum()))
    start, found = int(share.index.searchsorted(since)), []
    for length in range(1, LONGEST + 1):
        first = np.arange(start, len(values) - length + 1)
        last, moved = first + length - 1, total[first + length] - total[first]
        with np.errstate(divide="ignore", invalid="ignore"):
            score = np.abs(moved) / (usual[first] * length**0.5)
        # Dönem kendi yönünde bir günle başlar ve biter: önündeki, ardındaki ters günler içine girmez.
        kept = (score >= (ONE_DAY if length == 1 else many_days)) & (values[first] * moved > 0) & (values[last] * moved > 0) & (usual[first] > 0)
        found += zip(score[kept].tolist(), first[kept].tolist(), last[kept].tolist(), strict=True)
    taken, periods = np.zeros(len(values), dtype=bool), []
    found = np.array(sorted(found, reverse=True)).reshape(-1, 3)
    scores, starts, ends = found[:, 0], found[:, 1].astype(int), found[:, 2].astype(int)
    sign = np.sign(total[ends + 1] - total[starts])
    for best, (score, first, last) in enumerate(zip(scores, starts, ends, strict=True)):
        if taken[first : last + 1].any():
            continue
        around = np.flatnonzero((starts <= first) & (ends >= last) & (scores >= AS_SHARP * score) & (sign == sign[best]))
        wider = max((place for place in around if not taken[starts[place] : ends[place] + 1].any()), key=lambda place: (ends[place] - starts[place], scores[place]))
        first, last = int(starts[wider]), int(ends[wider])
        taken[first : last + 1] = True
        periods.append((float(scores[wider]), first, last))
    return sorted(periods, key=lambda period: period[1])


def _left(move: np.ndarray, usual: np.ndarray, taken: np.ndarray, first: int, last: int) -> list[tuple[float, int, int]]:
    """Toplam hareketin şirkete ait olmayan günleri: (skor, ilk gün, son gün)."""
    whole = move[first : last + 1].sum()
    free, runs = [place for place in range(first, last + 1) if not taken[place]], []
    for place in free:
        if runs and runs[-1][-1] == place - 1:
            runs[-1].append(place)
        else:
            runs.append([place])
    kept = []
    for run in runs:
        while run and move[run[0]] * whole <= 0:
            run.pop(0)
        while run and move[run[-1]] * whole <= 0:
            run.pop()
        if not run:
            continue
        moved = move[run].sum()
        score = abs(moved) / (usual[run[0]] * len(run) ** 0.5)
        if moved / whole >= LEFT and score >= LEFT_SCORE:
            kept.append((float(score), run[0], run[-1]))
    return kept


def find(days: pd.DataFrame, since: pd.Timestamp) -> list[SharpMove]:
    """`days`: `influence.measure(...).days`; `since` gününden sonuna kadarki sert hareketler, günlere göre sıralı."""
    sector = days[[name for name in (*CAUSES, "rest") if name != "market"]].sum(axis=1)
    own, move = days["own"].to_numpy(), days["move"].to_numpy()
    moves = [(first, last, "company", score) for score, first, last in _periods(days["own"], since)
             if move[first : last + 1].sum() / own[first : last + 1].sum() >= SEEN]
    taken = np.zeros(len(days), dtype=bool)
    for first, last, *_ in moves:
        taken[first : last + 1] = True
    usual = days["move"].rolling(WINDOW, min_periods=MIN_BEFORE).std().shift(1).to_numpy()
    for score, first, last in _periods(days["move"], since, ON_CHART):
        whole = not taken[first : last + 1].any()
        for score, first, last in [(score, first, last)] if whole else _left(move, usual, taken, first, last):
            market, field, own = (abs(share.iloc[first : last + 1].sum()) for share in (days["market"], sector, days["own"]))
            layer = "company" if own > max(market, field) else "market" if market >= field else "sector"
            moves.append((first, last, layer, score))
    return [SharpMove(days.index[first], days.index[last], layer, score) for first, last, layer, score in sorted(moves)]
