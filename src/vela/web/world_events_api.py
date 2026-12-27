"""Haberler → Olaylar ekranının sunucu yolu (G-1600).

- `GET /api/world-events/effects`: `static/olaylar.json`daki her kaydın piyasa etkisi (`vela.data.event_effect`).
  `effects`: kayıt → piyasa satırları; `missing`: fiyatı alınamayan semboller. Listenin kendisini sayfa doğrudan okur.
- `GET /api/world-events/details/effects` (G-1960): `static/olaylar-detay.json`daki kayıtların kendi piyasaları, aynı biçimde.
- `GET /api/world-events/types/{kind}` (G-1606): bir türün bütün örnekleri, piyasa piyasa (`vela.data.event_type_table`);
  `until`: özet bu günden önceki fiyatlarla hesaplanır; `luck`: bütün türlerde yalnız şansla beklenen düşük olasılık sayısı.
- `before` (G-1762, hepsinde): yalnız bu günden önceki fiyatlarla; yapay zekâ bağlantısı ayrılmış dönemi böyle görmez.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable, Sequence

import pandas as pd
from fastapi import FastAPI, HTTPException

from vela.data import event_effect, event_type_table
from vela.validation.holdout import holdout_start

EVENTS_FILE = Path(__file__).parent / "static" / "olaylar.json"
DETAILS_FILE = EVENTS_FILE.with_name("olaylar-detay.json")


@lru_cache(maxsize=1)
def _event_list() -> dict:
    return json.loads(EVENTS_FILE.read_text(encoding="utf-8"))


def world_events() -> list[dict]:
    return _event_list()["records"]


@lru_cache(maxsize=1)
def detailed_events() -> list[dict]:
    """Ayrıntılı liste: küçük ama önemli olaylar; `world_events` kayıtları burada yinelenmez."""
    return json.loads(DETAILS_FILE.read_text(encoding="utf-8"))["records"]


def event_types() -> list[dict]:
    return _event_list()["types"]


def register_world_event_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                                prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    def read_closes(before: date | None, symbols: Sequence[str] = event_effect.SYMBOLS) -> tuple[dict[str, pd.Series], list[str]]:
        prefetch(list(symbols))
        closes, missing, now = {}, [], datetime.now(UTC)
        for symbol in symbols:
            try:
                close = read_daily(symbol)["close"].dropna()
            except Exception:  # alınamayan piyasa öbürlerini düşürmesin; sayfa eksik olduğunu yazar
                missing.append(symbol)
                continue
            close = close[close > 0]  # WTI 20.04.2020'de eksiye indi; oran hesaplanamaz
            close = event_effect.finished(close, symbol, now)
            closes[symbol] = close if before is None else close[close.index < pd.Timestamp(before)]
        return closes, missing

    @app.get("/api/world-events/effects")
    def world_event_effects(before: date | None = None) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        closes, missing = read_closes(before)
        return {"effects": event_effect.effects(world_events(), closes), "missing": missing}

    @app.get("/api/world-events/details/effects")
    def detailed_event_effects(before: date | None = None) -> dict:
        used = [symbol for record in detailed_events() for symbol in record.get("markets", [])]
        closes, missing = read_closes(before, list(dict.fromkeys([*used, event_effect.OLD_OIL])))
        return {"effects": event_effect.effects(detailed_events(), closes), "missing": missing}

    @app.get("/api/world-events/types/{kind}")
    def world_event_type(kind: str, before: date | None = None) -> dict:
        if kind not in {row["id"] for row in event_types()}:
            raise HTTPException(404, "Böyle bir olay türü yok")
        closes, missing = read_closes(before)
        until = holdout_start()
        tables = {row["id"]: event_type_table.tables(row["id"], world_events(), closes, until) for row in event_types()}
        return {"type": kind, "until": until, "markets": tables[kind], "missing": [symbol for symbol in missing if symbol != event_effect.FEAR],
                "luck": event_type_table.luck([market for markets in tables.values() for market in markets])}
