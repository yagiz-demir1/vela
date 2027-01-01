"""Endekslerin API'si: sektör gezgini (G-380) ve endeks sayfası (G-1620, G-1621: endeks açıkken "Bileşenler" sekmesi).

- `GET /api/explorer`: ülke → endeks/sektör → şirket, sembol listesinden.
- `GET /api/index?symbol=^GDAXI`: genel bilgiler, üyeler, son giriş ve çıkışlar (ağ yok, hemen gelir).
- `GET /api/index/weights?symbol=^GDAXI`: ağırlıklar ve kaynağı (`vela.data.index_weights`; ilk açılışta indirilir).
- `GET /api/index/stats?symbol=^GDAXI`: son 5 yılın oynaklığı ve zirveden uzaklığı (G-1725, `vela.data.index_stats`);
  `before` (G-1763) verilirse o günden önceki 5 yılın.
Üyelerin fiyatı ve piyasa değeri ısı haritasının isteğinden (`/api/heatmap`) gelir.
"""

from datetime import date
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from vela.data import index_weights
from vela.data.explorer import explorer_tree
from vela.data.heatmap import usable_prices
from vela.data.index_info import GAUGE, index_page
from vela.data.index_stats import index_stats
from vela.data.store import read_prices
from vela.web.assumptions import TOTAL_RETURN_INDEXES
from vela.web.candles import known_symbol


def register_index_routes(app: FastAPI, *, store_root, refresh_daily: Callable[[str], object],
                          fetch: index_weights.Fetch | None = None) -> None:
    @app.get("/api/explorer")
    def explorer() -> dict:
        return explorer_tree()

    def page_of(symbol: str) -> dict:
        known_symbol(symbol)
        try:
            return index_page(symbol, TOTAL_RETURN_INDEXES)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/index")
    def index_info(symbol: str = Query(...)) -> dict:
        return page_of(symbol)

    @app.get("/api/index/weights")
    def weights(symbol: str = Query(...)) -> dict:  # async değil: indirme sunucunun diğer isteklerini bekletmesin
        page = page_of(symbol)
        return index_weights.current(page["index"], [row["symbol"] for row in page["members"]],
                                     store_root=store_root, fetch=fetch)

    @app.get("/api/index/stats")
    def stats(symbol: str = Query(...), before: date | None = None) -> dict:  # async değil: fiyat eskiyse indirilir
        page = page_of(symbol)
        if page["kind"] == GAUGE:
            raise HTTPException(422, "Oynaklık ölçüsünün kendi oynaklığı hesaplanmaz.")
        refresh_daily(page["index"])
        try:
            prices, _ = usable_prices(read_prices(page["index"], timeframe="1d", root=store_root))
            close = prices["close"] if before is None else prices["close"][prices.index < pd.Timestamp(before)]
            return {"symbol": page["index"], **index_stats(close)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
