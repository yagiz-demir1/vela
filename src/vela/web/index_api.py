"""Endekslerin API'si: sektör gezgini (G-380) ve endeks sayfası (G-1620, G-1621: endeks açıkken "Bileşenler" sekmesi).

- `GET /api/explorer`: ülke → endeks/sektör → şirket, sembol listesinden.
- `GET /api/index?symbol=^GDAXI`: genel bilgiler, üyeler, son giriş ve çıkışlar (ağ yok, hemen gelir).
- `GET /api/index/weights?symbol=^GDAXI`: ağırlıklar ve kaynağı (`vela.data.index_weights`; ilk açılışta indirilir).
Üyelerin fiyatı ve piyasa değeri ısı haritasının isteğinden (`/api/heatmap`) gelir.
"""

from fastapi import FastAPI, HTTPException, Query

from vela.data import index_weights
from vela.data.explorer import explorer_tree
from vela.data.index_info import index_page
from vela.web.assumptions import TOTAL_RETURN_INDEXES
from vela.web.candles import known_symbol


def register_index_routes(app: FastAPI, *, store_root, fetch: index_weights.Fetch | None = None) -> None:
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
