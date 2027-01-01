"""Nedensellik'in tahmin kaydı (G-2149, `causal.forecasts`).

- `GET /api/forecasts`: kaydedilen tahminler, yeniden eskiye; `state`: scored, waiting, condition (neden henüz o kadar oynamadı), late (süresi
  doldu, sonucu okunamıyor). `damaged`: dosyada sonradan değişmiş ya da eksilmiş yer sayısı.
- `POST /api/forecasts/score`: süresi dolanların sonucunu fiyatlardan okuyup ekler. Yalnız kendi sayfamızdan.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable

from fastapi import FastAPI, HTTPException, Request

from vela.causal import forecasts

Outcome = Callable[[dict], tuple[str, str, float] | None]


def _now() -> datetime:
    return datetime.now(UTC)


def register_forecast_routes(app: FastAPI, outcomes: dict[str, Outcome], *, check_own_page: Callable[[Request], None]) -> None:
    """`outcomes`: tahminin kaynağı (`source`) → sonucunu okuyan işlev."""

    @app.get("/api/forecasts")
    def listed() -> dict:
        try:
            return forecasts.rows(_now())
        except OSError as error:
            raise HTTPException(503, "Tahmin kaydı okunamadı.") from error

    @app.post("/api/forecasts/score")
    def score(request: Request) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        check_own_page(request)
        try:
            return {"scored": forecasts.score(outcomes, _now())}
        except OSError as error:
            raise HTTPException(503, "Tahmin kaydı yazılamadı.") from error
