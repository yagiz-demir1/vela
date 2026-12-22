"""Ayarlar → Veri (10.12, Yağız): son güncelleme anı ve "Şimdi güncelle".

`GET /api/veri-guncelleme`: depodaki günlük verisi olan sembol sayısı, en son yazılan dosyanın anı (ms) ve
süren/biten işin durumu; `paket`: veri paketinin durumu (G-621, `pack_sync.status`). `POST /api/veri-guncelleme`: depodaki bütün sembolleri (taze olsalar da) arka planda
yeniden indirir; iş sürerken yeni iş başlamaz. `is.bekleme`: Yahoo istek sınırı dolduysa kalan saniye (G-915). Sadece kendi sayfamızdan (`check_own_page`).

G-880 (Yağız 19.12): `POST /api/veri-anahtari` {"anahtar"} salt okunur veri anahtarını GitHub'a sorarak denetler
(`pack_sync.check_key`), geçerse `anahtarlar.env`'e yazar ve paketi beklemeden eşitletir; `DELETE` siler.
Anahtar hiçbir cevapta geri dönmez.
"""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from vela.data import news_sync, pack_sync, yahoo_errors
from vela.data.store import store_path
from vela.data.symbols import load_symbols
from vela.research import keys

WORKERS = 4
LIMIT_WAIT_SECONDS = 15 * 60  # Yahoo sınırında bir sembolün en uzun beklemesi (arka plan işi, G-915)


class DataKey(BaseModel):
    anahtar: str = ""


def register_data_refresh_routes(app: FastAPI, *, store_root, refresh_one: Callable[[str], str | None],
                                 check_own_page: Callable[[Request], None]) -> None:
    """refresh_one: sembolü kilitle yeniden indirir; döner: hata mesajı ya da None."""
    job = {"calisiyor": False, "toplam": 0, "biten": 0, "hatalar": {}, "basladi": None, "bitti": None}
    guard = threading.Lock()

    def stored() -> list[tuple[str, float]]:
        found = []
        for symbol in load_symbols()["symbol"]:
            try:
                found.append((symbol, store_path(symbol, "1d", root=store_root).stat().st_mtime))
            except OSError:
                continue
        return found

    def snapshot() -> dict:
        with guard:
            return {**job, "hatalar": dict(job["hatalar"]), "bekleme": math.ceil(yahoo_errors.gate.remaining())}

    def status() -> dict:
        files = stored()
        latest = max((mtime for _, mtime in files), default=None)
        return {"sembol_sayisi": len(files), "son_guncelleme": round(latest * 1000) if latest else None,
                "is": snapshot(), "paket": pack_sync.status()}

    def run(symbols: list[str]) -> None:
        def one(symbol: str) -> None:
            try:
                with yahoo_errors.patient(LIMIT_WAIT_SECONDS):
                    error = refresh_one(symbol)
            except Exception as exc:  # beklenmeyen hata sadece bu sembolü etkiler
                error = str(exc)
            with guard:
                job["biten"] += 1
                if error:
                    job["hatalar"][symbol] = error

        try:
            if symbols:
                with ThreadPoolExecutor(max_workers=min(WORKERS, len(symbols))) as pool:
                    list(pool.map(one, symbols))
        finally:
            with guard:
                job["calisiyor"] = False
                job["bitti"] = round(time.time() * 1000)

    @app.get("/api/veri-guncelleme")
    def refresh_status() -> dict:
        return status()

    @app.post("/api/veri-guncelleme")
    def start_refresh(request: Request) -> dict:
        check_own_page(request)
        symbols = [symbol for symbol, _ in stored()]
        with guard:
            if not job["calisiyor"]:
                job.update(calisiyor=True, toplam=len(symbols), biten=0, hatalar={},
                           basladi=round(time.time() * 1000), bitti=None)
                threading.Thread(target=run, args=(symbols,), daemon=True).start()
                # G-621: veri paketi de beklemeden denetlenir (12 saat sınırı olmadan).
                threading.Thread(target=pack_sync.sync, kwargs={"force": True}, daemon=True).start()
        return status()

    @app.post("/api/veri-anahtari")
    def save_data_key(body: DataKey, request: Request) -> dict:
        check_own_page(request)
        try:
            secret = pack_sync.check_key(body.anahtar)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        keys.save_value(news_sync.TOKEN_NAME, secret)
        threading.Thread(target=pack_sync.sync, kwargs={"force": True}, daemon=True).start()
        return status()

    @app.delete("/api/veri-anahtari")
    def delete_data_key(request: Request) -> dict:
        check_own_page(request)
        keys.save_value(news_sync.TOKEN_NAME, None)
        return status()
