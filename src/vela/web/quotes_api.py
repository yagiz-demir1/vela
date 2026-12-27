"""Son fiyat ve günlük değişim API'si (G-114): izleme listesindeki fiyat sütunları için.

`GET /api/quotes?symbols=A,B,C`: her sembolün son günlük kapanışı ve bir önceki kapanışa göre değişimi.
Veri grafiğin kullandığı depodan okunur (gerekirse indirilir ya da yenilenir); gecikmeli günlük veridir, canlı
fiyat değildir. `spark=1` satıra son bir ayın kapanışlarını ekler (G-1971: küçük çizgi). Bir sembolün verisi alınamazsa o satır `close: null` ve `error` ile döner; diğerleri etkilenmez.
Ağ ya da kaynak hatasında `reason` sembolsüz nedendir (G-910).
"""

import threading
import time
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from vela.data.symbols import get_symbol
from vela.metrics import finite_or_none

MAX_SYMBOLS = 60
SPARK_DAYS = 22  # bir ay: işlem günü
CACHE_SECONDS = 300  # günlük veri: aynı sembol 5 dakika içinde yeniden okunmaz (her sayfa açılışında 30 okuma olmasın)


def quote(symbol: str, prices: pd.DataFrame) -> dict:
    """Günlük mumlardan son fiyat satırı. Veri yoksa `error` ile; tek mum varsa değişim None."""
    if prices.empty:
        return {"symbol": symbol, "close": None, "prev_close": None, "change": None, "date": None, "error": "Veri yok."}
    close = prices["close"].dropna()
    last = finite_or_none(close.iloc[-1]) if len(close) else None
    previous = finite_or_none(close.iloc[-2]) if len(close) > 1 else None
    change = last / previous - 1 if last is not None and previous else None
    return {"symbol": symbol, "close": last, "prev_close": previous, "change": finite_or_none(change),
            "date": close.index[-1].date().isoformat() if len(close) else None}


def month_line(prices: pd.DataFrame) -> list[float]:
    """Son bir ayın kapanışları, eskiden yeniye."""
    return [float(value) for value in prices["close"].dropna().tail(SPARK_DAYS)]


def common_reason(symbol: str, detail: str) -> str:
    """Hata cümlesinin sembolsüz hâli: aynı nedenle gelmeyen semboller listede tek not olur (G-910)."""
    for start, instead in ((f"{symbol} için veri alınamadı: ", ""), (f"{symbol} için veri ", "Veri "), (f"{symbol} verisi ", "Veri ")):
        if detail.startswith(start):
            return instead + detail[len(start):]
    return detail


def register_quote_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                          prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    """read_daily(sembol): grafiğin gördüğü günlük mumlar (gerekirse yenilenir)."""
    cache: dict[str, tuple[float, dict, list[float]]] = {}  # sembol → (okunduğu an, satır, ay çizgisi); sadece başarılılar
    guard = threading.Lock()

    @app.get("/api/quotes")
    def quotes(symbols: str = Query(..., min_length=1, max_length=2000), spark: bool = False) -> list[dict]:
        # async değil: indirme bekletmesin
        wanted = list(dict.fromkeys(part.strip() for part in symbols.split(",") if part.strip()))
        if not wanted:
            raise HTTPException(422, "En az bir sembol gerekli.")
        if len(wanted) > MAX_SYMBOLS:
            raise HTTPException(422, f"Bir istekte en fazla {MAX_SYMBOLS} sembol sorulabilir.")
        rows = []
        with guard:
            due = [s for s in wanted if not (s in cache and time.monotonic() - cache[s][0] < CACHE_SECONDS)]
        prefetch(due)  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in wanted:
            empty = {"symbol": symbol, "close": None, "prev_close": None, "change": None, "date": None}
            try:
                get_symbol(symbol)
            except KeyError:
                rows.append({**empty, "error": f"Bilinmeyen sembol: {symbol}"})
                continue
            with guard:
                cached = cache.get(symbol)
            if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
                rows.append({**cached[1], "spark": cached[2]} if spark else cached[1])
                continue
            try:
                prices = read_daily(symbol)
                row = quote(symbol, prices)
            except Exception as exc:  # indirilemeyen sembol listeyi bozmasın
                detail = getattr(exc, "detail", None) or str(exc)
                # G-910: `error` satırın ipucu (sembolü bir kez yazar), `reason` listenin altındaki ortak neden.
                rows.append({**empty, "error": detail if detail.startswith(f"{symbol} için ") else f"Veri alınamadı: {detail}",
                             "reason": common_reason(symbol, detail)})
                continue
            if row["close"] is not None:
                line = month_line(prices)
                with guard:
                    cache[symbol] = (time.monotonic(), row, line)
                if spark:
                    row = {**row, "spark": line}
            rows.append(row)
        return rows
