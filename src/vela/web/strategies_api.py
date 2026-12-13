"""Kayıtlı stratejiler API'si (G-103). `create_app` bu yolları bağlar.

- `GET /api/strategies`: liste (en yeni önce). `GET /api/strategies/{dosya}`: kod.
- `POST /api/strategies` `{"code", "overwrite", "name"?}`: kaydeder (G-771: `name` verilirse adı değiştirerek) (aynı ad 409, hatalı kod 400); sadece kendi sayfamızdan.
- `DELETE /api/strategies/{dosya}`: siler; sadece kendi sayfamızdan.
Kod kaydedilirken çalıştırılmaz (`vela.ui.saved_strategies`).
"""

from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.ui.saved_strategies as saved


class StrategySave(BaseModel):
    code: str
    overwrite: bool = False
    name: str | None = Field(default=None, max_length=80)  # G-771: verilirse dekoratördeki ad değişir


def register_strategy_routes(app: FastAPI, *, check_own_page: Callable[[Request], None]) -> None:
    @app.get("/api/strategies")
    def strategies() -> list[dict]:
        return saved.list_strategies()

    @app.get("/api/strategies/{file}")
    def strategy(file: str) -> dict:
        try:
            return saved.load_strategy(file)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None

    @app.post("/api/strategies")
    def save(request: Request, body: StrategySave) -> dict:
        check_own_page(request)
        try:
            return saved.save_strategy(body.code, overwrite=body.overwrite, name=body.name)
        except FileExistsError as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.delete("/api/strategies/{file}")
    def delete(request: Request, file: str) -> dict:
        check_own_page(request)
        try:
            saved.delete_strategy(file)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None
        return {"status": "ok"}
