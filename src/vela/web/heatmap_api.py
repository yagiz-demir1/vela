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
from vela.data.store import read_prices
from vela.data.symbols import get_symbol
from vela.web.assumptions import measure_per_unit

MAX_SYMBOLS = 60  # büyük endeksi sayfa parça parça ister; ilerleme görünür
CACHE_SECONDS = 300
LONDON = "GBP"  # Londra'da dolar/euro ile fiyatlanan hisselerin (CPG, IHG, MTLN) kutusu da sterlinle ölçülür


def in_index_currency(row: dict, read_daily: Callable[[str], pd.DataFrame]) -> dict:
    """Piyasa değeri endeksteki ötekilerle aynı parada (son günün kuru); kur yoksa değer bilinmiyor sayılır.
    `comparable`: fiyat, endeksteki öteki fiyatlarla sıralanabilsin diye aynı birimde (Londra'da peni)."""
    row = {**row, "value_currency": row["currency"], "comparable": row["last"]}
    if not row["symbol"].endswith(".L") or row["currency"] == LONDON:
        return row
    try:
        rate = measure_per_unit(row["symbol"], pd.DatetimeIndex([row["last_date"]]), LONDON, read_daily)
        pounds = float(rate.iloc[-1])
    except ValueError:
        return {**row, "market_value": None, "value_currency": LONDON, "comparable": None}
    return {**row, "market_value": row["market_value"] and row["market_value"] * pounds, "value_currency": LONDON,
            "comparable": row["last"] * pounds * 100}


def register_heatmap_routes(app: FastAPI, *, store_root, refresh_daily: Callable[[str], object],
                            read_daily: Callable[[str], pd.DataFrame],
                            read_record: Callable[[str], dict | None],
                            prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    """refresh_daily(sembol): depodaki günlük mumları gerekirse yeniler; mumlar depodan temizlenmeden okunur. read_daily: kur için."""
    cache: dict[str, tuple[float, dict]] = {}  # sembol → (okunduğu an, satır); sadece piyasa değeri bilinen satırlar
    guard = threading.Lock()

    def remembered(symbol: str) -> dict | None:
        with guard:
            saved = cache.get(symbol)
        return saved[1] if saved and time.monotonic() - saved[0] < CACHE_SECONDS else None

    def fresh(symbol: str) -> dict:
        try:
            refresh_daily(symbol)
            candles = read_prices(symbol, timeframe="1d", root=store_root)
            row = in_index_currency(heat_row(symbol, candles, read_record(symbol), get_symbol(symbol)["currency"]),
                                    read_daily)
        except KeyError:
            return {"symbol": symbol, "error": f"Bilinmeyen sembol: {symbol}"}
        except Exception as exc:  # indirilemeyen hisse haritayı bozmasın
            return {"symbol": symbol, "error": f"Veri alınamadı: {getattr(exc, 'detail', None) or exc}"}
        if row["market_value"] is not None:  # veri paketi arkada iniyor olabilir: değeri bilinmeyen satır tekrar okunur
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
