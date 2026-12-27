"""Hisseyi en çok oynatan günler, blok blok (G-1613). Paylar `vela.causal.influence`tan gelir.

- Sert gün: hareketi önceki 250 günün olağan hareketinin `SHARP` katını ya da şirkete özel payı kendi olağanının `SHARP_OWN` katını
  aşan gün. Aralarında en çok `GAP` işlem günü olan sert günler tek bloktur; arada ölçülemeyen gün varsa ayrılır. Her yılın en sert `PER_YEAR` bloğu kalır.
- `kind`: "company" (şirketin payı sektörden gelenden büyük), "against" (şirket sektörün tersine gitti), "sector".
- `cause`: yalnız "sector" blokta: payı en büyük, bağı bloktan önce ölçülebilen neden; öyle bir neden yoksa ya da sektörün kendi
  payı ondan büyükse None. Aynı gün oynamak neden olduğunu kanıtlamaz.
- `back_after`: bloktan sonra kaç işlem gününde önceki fiyata dönüldü; dönülmediyse None ve `waited` kadar gün beklendi.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.causal.influence import CAUSES, MIN_DAYS, WINDOW, Influence, real_closes

SHARP, SHARP_OWN = 1.9, 2.4
GAP = 3
LONGEST = 12
PER_YEAR = 10
AGAINST = 0.5
PARTS = (*CAUSES, "rest", "own")


def times_usual(moves: pd.Series) -> pd.Series:
    """Günün hareketi, önceki günlerin olağan hareketinin kaç katı (işaretiyle)."""
    return moves / moves.rolling(WINDOW, min_periods=MIN_DAYS).std().shift(1).replace(0.0, np.nan)


def _together(moves: np.ndarray, parts: np.ndarray) -> tuple[float, np.ndarray]:
    """(günlerin birleşik hareketi, payların toplamı): paylar birleşik harekete tam toplanır."""
    growth = np.log1p(np.maximum(moves, -99.0) / 100)
    total = np.expm1(growth.sum()) * 100
    per_point = np.where(np.abs(moves) > 1e-9, growth / np.where(np.abs(moves) > 1e-9, moves, 1.0), 0.01)
    scale = total / growth.sum() if abs(growth.sum()) > 1e-9 else 100.0
    return float(total), (parts * (per_point * scale)[:, None]).sum(axis=0)


def _groups(sharp: np.ndarray, years: np.ndarray, place: np.ndarray) -> list[list[int]]:
    """`place`: günün hissenin kapanışları içindeki sırası."""
    groups: list[list[int]] = []
    for row in sharp:
        whole = groups and place[row] - place[groups[-1][-1]] == row - groups[-1][-1]
        if whole and row - groups[-1][-1] <= GAP and row - groups[-1][0] <= LONGEST and years[row] == years[groups[-1][0]]:
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def _cause(shares: dict[str, float], known: dict[str, bool]) -> str | None:
    sector = sum(shares[name] for name in (*CAUSES, "rest"))
    named = sum(shares[name] for name in CAUSES)
    pushed = [name for name in CAUSES if known[name] and shares[name] * sector > 0]
    if not pushed or named * sector <= 0:
        return None
    most = max(pushed, key=lambda name: abs(shares[name]))
    return most if abs(shares[most]) >= abs(shares["rest"]) else None


def _back(level: pd.Series, start: pd.Timestamp, end: pd.Timestamp, move: float) -> tuple[int | None, int]:
    before, after = level[level.index < start], level[level.index > end]
    if before.empty:
        return None, len(after)
    there = np.flatnonzero(after >= before.iloc[-1] if move < 0 else after <= before.iloc[-1])
    return (int(there[0]) + 1 if len(there) else None), len(after)


def find(measured: Influence, level: pd.Series, since: str) -> list[dict]:
    """`measured.days` `since`ten en az `WINDOW` gün önce başlamalı (olağan hareket ondan ölçülür); `level`: hissenin kapanışı.

    Bloklar tarih sırasıyla. Paylar ve hareketler yüzde puan, `cause_move` nedenin kendi hareketi (faizde baz puan)."""
    days = measured.days
    level = real_closes(level)
    size = times_usual(days["move"]).abs().fillna(0.0).to_numpy()
    over = np.maximum(size / SHARP, times_usual(days["own"]).abs().fillna(0.0).to_numpy() / SHARP_OWN)
    chosen = np.flatnonzero((over > 1) & (days.index >= pd.Timestamp(since)))
    groups = _groups(chosen, days.index.year.to_numpy(), level.index.searchsorted(days.index))
    by_year: dict[int, list[list[int]]] = {}
    for group in groups:
        by_year.setdefault(days.index[group[0]].year, []).append(group)
    sharpest = [group for year in by_year.values() for group in sorted(year, key=lambda group: -over[group].max())[:PER_YEAR]]
    return [_block(measured, level, group, size, over) for group in sorted(sharpest)]


def _block(measured: Influence, level: pd.Series, group: list[int], size: np.ndarray, over: np.ndarray) -> dict:
    rows = measured.days.iloc[group[0]:group[-1] + 1]
    move, parts = _together(rows["move"].to_numpy(), rows[list(PARTS)].to_numpy())
    shares = dict(zip(PARTS, parts.tolist(), strict=True))
    own, sector = shares["own"], sum(value for name, value in shares.items() if name != "own")
    kind = "company" if abs(own) > abs(sector) else "against" if own * sector < 0 and abs(own) > AGAINST * abs(sector) else "sector"
    cause = _cause(shares, {name: bool(rows[f"{name}_known"].iloc[0]) for name in CAUSES}) if kind == "sector" else None
    start, end, peak = rows.index[0], rows.index[-1], max(group, key=lambda row: over[row])
    back, waited = _back(level, start, end, move)
    return {"start": str(start.date()), "end": str(end.date()), "peak": str(measured.days.index[peak].date()),
            "move": move, "times": float(size[peak]), "shares": shares, "kind": kind, "cause": cause,
            "cause_move": float(measured.factors[cause].loc[start:end].sum()) if cause else None, "back_after": back, "waited": waited}
