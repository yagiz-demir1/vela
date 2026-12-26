"""Haberler → Olaylar ekranının sunucu yolu (G-1600).

- `GET /api/world-events/effects`: `static/olaylar.json`daki her kaydın piyasa etkisi (`vela.data.event_effect`).
  `effects`: kayıt → piyasa satırları; `missing`: fiyatı alınamayan semboller. Listenin kendisini sayfa doğrudan okur.
  `before` (G-1762): yalnız bu günden önceki fiyatlarla; yapay zekâ bağlantısı ayrılmış dönemi böyle görmez.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable

import pandas as pd
from fastapi import FastAPI

from vela.data import event_effect

EVENTS_FILE = Path(__file__).parent / "static" / "olaylar.json"


@lru_cache(maxsize=1)
def world_events() -> list[dict]:
    return json.loads(EVENTS_FILE.read_text(encoding="utf-8"))["records"]


def register_world_event_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                                prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    @app.get("/api/world-events/effects")
    def world_event_effects(before: date | None = None) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        prefetch(list(event_effect.SYMBOLS))
        closes, missing, now = {}, [], datetime.now(UTC)
        for symbol in event_effect.SYMBOLS:
            try:
                close = read_daily(symbol)["close"].dropna()
            except Exception:  # alınamayan piyasa öbürlerini düşürmesin; sayfa eksik olduğunu yazar
                missing.append(symbol)
                continue
            close = close[close > 0]  # WTI 20.04.2020'de eksiye indi; oran hesaplanamaz
            close = event_effect.finished(close, symbol, now)
            closes[symbol] = close if before is None else close[close.index < pd.Timestamp(before)]
        return {"effects": event_effect.effects(world_events(), closes), "missing": missing}
