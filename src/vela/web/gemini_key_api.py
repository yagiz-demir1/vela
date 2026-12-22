"""Ayarlar → Yapay zeka (G-920): Gemini anahtarını dosya düzenlemeden girme.

`GET /api/gemini-anahtari`: {"var", "ucretli", "yer": "ortam" | "dosya" | null}. `POST` {"anahtar"}: Google'a sorarak
denetler (`keys.check_gemini_key`), geçerse `anahtarlar.env`'e yazar; `DELETE` siler. Anahtar hiçbir cevapta dönmez;
sadece kendi sayfamızdan (`check_own_page`).
"""

from __future__ import annotations

from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from vela.research import keys


class GeminiKey(BaseModel):
    anahtar: str = ""


def register_gemini_key_routes(app: FastAPI, *, check_own_page: Callable[[Request], None]) -> None:
    @app.get("/api/gemini-anahtari")
    def state() -> dict:
        return keys.key_state()

    @app.post("/api/gemini-anahtari")
    def save(body: GeminiKey, request: Request) -> dict:
        check_own_page(request)
        try:
            secret = keys.check_gemini_key(body.anahtar)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        keys.save_value(keys.FREE_NAME, secret)
        return keys.key_state()

    @app.delete("/api/gemini-anahtari")
    def delete(request: Request) -> dict:
        check_own_page(request)
        keys.save_value(keys.FREE_NAME, None)
        return keys.key_state()
