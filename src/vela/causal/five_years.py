"""Nedensellik ekranının cevabı (G-1615): bir hissenin ya da sektörünün son beş yılı ve bloklar.

- `parts`: beş yılın hareketi nereden geldi, yüzde puan; toplamı `move`dur. Bağı günlerin yarısından azında ölçülebilen nedenler
  "other"da birleşir. Sektörü ölçülemeyen hissede yalnız "market" ve "own" vardır.
- `blocks`: `vela.causal.blocks` satırları, ayrıca `moves` (nedenlerin blok boyunca kendi hareketi; faizde baz puan), `known` (bağı bloktan önce
  ölçülebiliyor mu) ve `field` (sektörün kendi hareketi ve payları). Kaynakları `block_sources` ekler.
- `events`: `vela.causal.news_effects` satırları: haberin seçtiği borsa, sektör ve şirket olayları (G-1938).
- `days`, `change`, `close`: grafik; `change` ilk günden önceki kapanışa göre yüzde, `close` kapanış (sektörde 100'den başlayan seri).
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from vela.causal import blocks, company_events, influence, news_effects, sharp_moves
from vela.causal.influence import CAUSES, Influence

HISTORY = "2006-01-01"  # benzer günler buradan başlar; faiz, petrol ve altının fiyatı ondan önce eksik
MEASURED = 20  # gün: bundan azı ölçülebilen hisse gösterilmez


class TooShort(ValueError):
    """Hissenin geçmişi ölçüm penceresinden kısa."""


def begins(last: pd.Timestamp) -> str:
    """Beş yıl, yıl başından: 27.12.2026'da ve 04.01.2027'de 2022, 2027 temmuzundan sonra 2023."""
    return f"{(last - pd.DateOffset(months=54)).year}-01-01"


def measure(symbol: str, closes: dict[str, pd.Series], *, sector: bool) -> tuple[Influence, pd.Series]:
    """(paylar, kapanışlar); sektörün kapanışı günlük hareketlerinden kurulur."""
    if not sector:
        found = influence.measure(symbol, closes, HISTORY)
        if len(found.days) < MEASURED:
            raise TooShort(symbol)
        return found, influence.real_closes(closes[symbol])
    found = influence.measure_sector(symbol, closes, HISTORY)
    if len(found.days) < MEASURED:
        raise TooShort(symbol)
    return found, (1 + found.days["move"] / 100).cumprod() * 100


def history(moves: pd.Series, level: pd.Series) -> dict:
    """Ekranın grafiği ve yılları: `moves` gösterilen günlerin hareketi, yüzde; `level` kapanışlar."""
    growth = 1 + moves / 100
    change = ((growth.cumprod() - 1) * 100).round(2)
    yearly = (growth.groupby(moves.index.year).prod() - 1) * 100
    return {"since": str(moves.index[0].date()), "until": str(moves.index[-1].date()), "move": float((growth.prod() - 1) * 100),
            "years": [{"year": int(year), "move": float(value)} for year, value in yearly.items()],
            "days": [str(day.date()) for day in moves.index], "change": change.tolist(), "close": [float(f"{value:.6g}") for value in level.loc[moves.index]]}


def _parts(days: pd.DataFrame, *, own: bool) -> tuple[float, list[dict]]:
    move, points = blocks.together(days["move"].to_numpy(), days[list(blocks.PARTS)].to_numpy())
    shares = dict(zip(blocks.PARTS, points.tolist(), strict=True))
    if not days["by_sector"].any():
        named, rest = ["market"], {}
    else:
        named = [name for name in CAUSES if name == "market" or days[f"{name}_known"].mean() >= 0.5]
        others = [name for name in CAUSES if name not in named]
        rest = {"other": sum(shares[name] for name in others)} if others else {}
        rest["rest"] = shares["rest"]
    kept = {name: shares[name] for name in named} | rest | ({"own": shares["own"]} if own else {})
    return move, [{"name": name, "points": points} for name, points in kept.items()]


def _field(rows: pd.DataFrame) -> dict | None:
    """Sektörün kendi hareketi ve payları: hissenin payları, hissenin sektöre duyarlılığına bölünür."""
    beta = rows["beta"]
    if not rows["by_sector"].all() or (beta.abs() < 0.05).any():
        return None
    move, points = blocks.together((rows["sector"] / beta).to_numpy(), rows[[*CAUSES, "rest"]].div(beta, axis=0).to_numpy())
    return {"move": move, "shares": dict(zip((*CAUSES, "rest"), points.tolist(), strict=True))}


def _block(measured: Influence, block: dict) -> dict:
    rows = measured.days.loc[block["start"]:block["end"]]
    factors = measured.factors.loc[block["start"]:block["end"], list(CAUSES)]
    moves = {name: float(factors[name].sum() if name == "rate" else ((1 + factors[name] / 100).prod() - 1) * 100) for name in CAUSES}
    return {**block, "moves": moves, "known": {name: bool(rows[f"{name}_known"].iloc[0]) for name in CAUSES},
            "beta": float(rows["beta"].iloc[0]), "by_sector": bool(rows["by_sector"].all()), "field": _field(rows)}


def answer(symbol: str, closes: dict[str, pd.Series], *, sector: bool = False, layers: dict[str, list[dict]] | None = None,
           reasons: dict[str, dict] | None = None, filed: Iterable[dict] = (), read: list[dict] | None = None, unfiled: bool = False,
           areas: dict[str, list[dict]] | None = None) -> dict:
    """`closes`: `influence.symbols_needed` serileri; `layers` ve `reasons`: `news_effects.events`; `filed`: `company_events.choose`;
    `read`: `company_reasons.of`; `areas`: `area_reasons.of`; `unfiled`: bilanço ya da bildirim okunamadı. Kısa geçmişte `TooShort`."""
    measured, level = measure(symbol, closes, sector=sector)
    days = measured.days
    since = begins(days.index[-1])
    recent = days.loc[since:]
    move, parts = _parts(recent, own=not sector)
    group = measured.peers
    return {"symbol": symbol, "country": influence.country(symbol), **history(recent["move"], level),
            "sector": {"name": group.name, "shared": group.shared, "count": len(group.members)} if group else None,
            "move": move, "parts": parts,
            "events": [event for event in news_effects.events(level.index, symbol, days, layers or {}, company=not sector, reasons=reasons,
                                                              own=company_events.choose(filed, days), sharp=sharp_moves.find(days, since), read=read, unfiled=unfiled, areas=areas,
                                                              market=closes[influence.MARKET[influence.country(symbol)]].pct_change())
                       if event["day"] >= since],
            "blocks": [_block(measured, block) for block in blocks.find(measured, level, since)]}
