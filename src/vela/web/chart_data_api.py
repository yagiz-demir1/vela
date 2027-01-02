"""Kullanıcının grafik verileri: izleme listeleri (G-083) ve çizimler (G-096).

13.12 (G-711): `app.py`'deki `create_app`'ten ayrıldı; davranış aynı.
"""

from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, model_validator

import vela.data.chart_currency as chart_currency
import vela.ui.drawings as drawings
import vela.ui.watchlists as watchlists
from vela.web.baskets_api import register_basket_routes
from vela.web.candles import known_symbol


class _Update(BaseModel):
    @model_validator(mode="after")
    def _known_field(self):
        """Hiçbir alanı tanınmayan gövde boş değişiklik sayılmasın."""
        if not self.model_fields_set:
            raise ValueError("Değişiklik yok.")
        return self


class WatchlistUpdate(_Update):
    """İzleme listesi güncelleme verisi (G-083): listenin tamamı (`symbols`) ya da sadece değişiklik (G-980)."""
    symbols: list[str] | None = None
    ekle: list[str] = []
    cikar: list[str] = []


class DrawingsUpdate(_Update):
    """Sembolün bütün çizimleri (G-096); her çizimin biçimi `vela.ui.drawings` içinde denetlenir.

    `drawings` yerine sadece değişiklik de gönderilebilir (G-980): `degisen` çizimler ve `silinen` kimlikler."""
    drawings: list[Any] | None = None
    degisen: list[Any] = []
    silinen: list[str] = []


def register_chart_data_routes(app: FastAPI, *, check_own_page: Callable) -> None:
    register_basket_routes(app, check_own_page=check_own_page)  # G-2310: Uzun Vade sepetleri

    @app.get("/api/watchlists")
    def get_watchlists():
        """Hazır ve kullanıcı izleme listelerini döndürür (G-083)."""
        all_lists = watchlists.load_watchlists()
        return [
            {"name": name, "symbols": syms, "builtin": name in watchlists.BUILTIN}
            for name, syms in all_lists.items()
        ]

    @app.put("/api/watchlists/{name}")
    def put_watchlist(name: str, data: WatchlistUpdate):
        """Kullanıcı izleme listesini kaydeder veya günceller (G-083)."""
        try:
            if data.symbols is None:
                symbols = watchlists.change_watchlist(name, data.ekle, data.cikar)
            else:
                symbols = data.symbols
                watchlists.save_watchlist(name, symbols)
            return {"name": name, "symbols": symbols, "builtin": False}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/watchlists/{name}")
    def delete_watchlist(name: str):
        """Kullanıcı izleme listesini siler (G-083)."""
        if name in watchlists.BUILTIN:
            raise HTTPException(400, f"{name} hazır bir liste; silinemez.")

        # ui/watchlists.delete_watchlist olmayan listeyi sessizce geçer, ancak API 404 dönmeli.
        all_lists = watchlists.load_watchlists()
        if name not in all_lists:
            raise HTTPException(404, f"Liste bulunamadı: {name}")

        watchlists.delete_watchlist(name)
        return {"status": "ok"}

    def drawing_key(symbol: str, currency: str | None) -> str:
        """G-340: başka para biriminde gösterilen grafiğin çizimleri ayrı saklanır (fiyat seviyeleri farklı)."""
        own_currency = known_symbol(symbol)["currency"]
        if not currency or currency == own_currency:  # kendi parası: aynı çizimler
            return symbol
        if currency not in chart_currency.CHART_CURRENCIES:
            raise HTTPException(400, f"Bilinmeyen para birimi: {currency!r}")
        return f"{symbol}@{currency}"

    @app.get("/api/drawings")
    def get_drawings(symbol: str = Query(...), currency: str | None = Query(None)) -> dict:
        """Sembolün grafikteki çizimleri (G-096)."""
        return {"symbol": symbol, "drawings": drawings.load_drawings(drawing_key(symbol, currency))}

    @app.put("/api/drawings")
    def put_drawings(request: Request, body: DrawingsUpdate, symbol: str = Query(...),
                     currency: str | None = Query(None)) -> dict:
        """Sembolün bütün çizimlerini kaydeder (G-096). Dosyaya yazan istek sadece kendi sayfamızdan."""
        check_own_page(request)
        key = drawing_key(symbol, currency)
        try:
            if body.drawings is None:
                saved = drawings.change_drawings(key, body.degisen, body.silinen)
            else:
                saved = drawings.save_drawings(key, body.drawings)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"symbol": symbol, "drawings": saved}
