"""Ayarlar → Veri (10.12, Yağız): son güncelleme anı ve "Şimdi güncelle".

`GET /api/veri-guncelleme`: depodaki günlük verisi olan sembol sayısı, en son yazılan dosyanın anı (ms) ve
süren/biten işin durumu; `paket`: veri paketinin durumu (G-621, `pack_sync.status`). `POST /api/veri-guncelleme`: depodaki bütün sembolleri (taze olsalar da) arka planda
yeniden indirir; iş sürerken yeni iş başlamaz. `is.bekleme`: Yahoo istek sınırı dolduysa kalan saniye (G-915). Sadece kendi sayfamızdan (`check_own_page`).

G-1081 (hız): iş sürerken durum sorgusu depo dosyalarına `STATUS_SECONDS`'ta bir bakar; dosyası o an başka programda
olan sembol işin sonunda bir kez daha denenir (`BUSY_FILE`). İşçiler Yahoo'yu birlikte bekler, hesabı sırayla yapar
(`web/app.py` `force_download`, `data/turn.py`).
"""

from __future__ import annotations

import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from fastapi import FastAPI, Request

from vela.data import closing, pack_sync, yahoo_errors
from vela.data.store import store_path
from vela.data.symbols import load_symbols

WORKERS = 4
LIMIT_WAIT_SECONDS = 15 * 60  # Yahoo sınırında bir sembolün en uzun beklemesi (arka plan işi, G-915)
STATUS_SECONDS = 5  # iş sürerken depo dosyalarına en çok bu sıklıkta bakılır (G-1081)
# G-1081: dosyayı o an başka bir program tutuyordu (Windows "dosya kullanımda" 32, "erişim engellendi" 5; açarken 13).
# Yazma kendi içinde kısa süre bekler (`atomic.replace_patiently`); yine olmadıysa sembol işin sonunda bir kez daha denenir.
BUSY_FILE = re.compile(r"\[WinError (5|32|33)\]|\[Errno 13\]")
BUSY_RETRY_SECONDS = 2.0
BUSY_RETRY_LIMIT = 100  # daha çok sembol aynı hatayı verdiyse yeniden denenmez (Yahoo'ya boşuna bir tur daha gidilmez)


def register_data_refresh_routes(app: FastAPI, *, store_root, refresh_one: Callable[[str], str | None],
                                 check_own_page: Callable[[Request], None]) -> None:
    """refresh_one: sembolü kilitle yeniden indirir; döner: hata mesajı ya da None."""
    job = {"calisiyor": False, "toplam": 0, "biten": 0, "hatalar": {}, "basladi": None, "bitti": None}
    guard = threading.Lock()
    seen: dict = {"an": None, "dosyalar": []}  # iş sürerken son bakış (sayfa saniyede bir sorar)

    def stored() -> list[tuple[str, float]]:
        """Depoda günlük dosyası olan semboller ve dosyaların değişme anı.

        G-1081: iş sürerken sayfa her saniye sorar; her soruda kataloğun bütün dosyalarına bakmak (1.300 dosya, 60 ms)
        işi yavaşlatıyordu. İş sürerken son bakış `STATUS_SECONDS` kullanılır; iş bitince yeniden bakılır."""
        with guard:
            if job["calisiyor"] and seen["an"] is not None and time.monotonic() - seen["an"] < STATUS_SECONDS:
                return list(seen["dosyalar"])
        found = []
        for symbol in load_symbols()["symbol"]:
            try:
                found.append((symbol, store_path(symbol, "1d", root=store_root).stat().st_mtime))
            except OSError:
                continue
        with guard:
            seen.update(an=time.monotonic(), dosyalar=list(found))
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
        def attempt(symbol: str) -> str | None:
            try:
                with yahoo_errors.patient(LIMIT_WAIT_SECONDS):
                    return refresh_one(symbol)
            except Exception as exc:  # beklenmeyen hata sadece bu sembolü etkiler
                return str(exc)

        def one(symbol: str) -> None:
            if closing.begun():  # G-1393: pencere kapandı, sıradakiler indirilmez
                return
            error = attempt(symbol)
            with guard:
                job["biten"] += 1
                if error:
                    job["hatalar"][symbol] = error

        try:
            if symbols:
                with ThreadPoolExecutor(max_workers=min(WORKERS, len(symbols))) as pool:
                    list(pool.map(one, symbols))
            with guard:
                busy = [symbol for symbol in symbols if BUSY_FILE.search(job["hatalar"].get(symbol) or "")]
            if len(busy) > BUSY_RETRY_LIMIT:  # bu kadarı kısa süre tutulan dosya değil (ör. yazılamayan klasör)
                busy = []
            if busy:
                closing.sleep(BUSY_RETRY_SECONDS)
            for symbol in [] if closing.begun() else busy:  # dosyası başka programda olanlar: bir kez daha, sırayla
                error = attempt(symbol)
                with guard:
                    if error:
                        job["hatalar"][symbol] = error
                    else:
                        job["hatalar"].pop(symbol, None)
        finally:
            with guard:
                job["calisiyor"] = False
                job["bitti"] = round(time.time() * 1000)
                seen["an"] = None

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
