"""Isı haritası API'si (G-1110; hesap `vela.data.heatmap`).

`GET /api/heatmap?symbols=A,B,C`: her hissenin son kapanışı, dönem değişimleri (1g, 1h, 1a, 3a, ybb, 1y) ve piyasa değeri.
Fiyat grafiğin deposundan (gecikmeli günlük; eskiyse indirilir). Pay sayısı gece hazırlanmış ya da önbellekteki kayıttan:
harita için şirket başına finansal tablo indirilmez. Verisi alınamayan hisse `error` ile döner; diğerleri etkilenmez.
"""

import threading
import time
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from vela.data.heatmap import heat_row
from vela.data.symbols import get_symbol

MAX_SYMBOLS = 60  # büyük endeksi sayfa parça parça ister; ilerleme görünür
CACHE_SECONDS = 300


def register_heatmap_routes(app: FastAPI, *, read_stored: Callable[[str], pd.DataFrame],
                            read_record: Callable[[str], dict | None],
                            prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    """read_stored(sembol): depodaki temizlenmemiş günlük mumlar (gerekirse yenilenir)."""
    cache: dict[str, tuple[float, dict]] = {}  # sembol → (okunduğu an, satır); sadece başarılı satırlar
    guard = threading.Lock()

    def remembered(symbol: str) -> dict | None:
        with guard:
            saved = cache.get(symbol)
        return saved[1] if saved and time.monotonic() - saved[0] < CACHE_SECONDS else None

    def fresh(symbol: str) -> dict:
        try:
            row = heat_row(symbol, read_stored(symbol), read_record(symbol), get_symbol(symbol)["currency"])
        except KeyError:
            return {"symbol": symbol, "error": f"Bilinmeyen sembol: {symbol}"}
        except Exception as exc:  # indirilemeyen hisse haritayı bozmasın
            return {"symbol": symbol, "error": f"Veri alınamadı: {getattr(exc, 'detail', None) or exc}"}
        with guard:
            cache[symbol] = (time.monotonic(), row)
        return row

    @app.get("/api/heatmap")
    def heatmap(symbols: str = Query(..., min_length=1, max_length=2000)) -> list[dict]:  # async değil: indirme bekletmesin
        wanted = list(dict.fromkeys(part.strip() for part in symbols.split(",") if part.strip()))
        if not wanted:
            raise HTTPException(422, "En az bir sembol gerekli.")
        if len(wanted) > MAX_SYMBOLS:
            raise HTTPException(422, f"Bir istekte en fazla {MAX_SYMBOLS} sembol sorulabilir.")
        prefetch([symbol for symbol in wanted if remembered(symbol) is None])
        return [remembered(symbol) or fresh(symbol) for symbol in wanted]
