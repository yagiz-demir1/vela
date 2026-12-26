"""Veri sağlığı sayfasının API'si (G-136, Yağız 08.12): `GET /api/data-health?universe=<liste>&refresh=<bool>`.

Bir listenin her sembolünde depodaki günlük veriyi `data.health.check_symbols` ile denetler. `refresh=false`
(varsayılan) hiçbir şey indirmez, sadece depodakini okur; `refresh=true` önce eskimiş ya da eksik verileri
indirir (piyasa sayfalarındaki gibi aynı anda), indirilemeyenlerin hata mesajı satıra yazılır.
"""

from datetime import date
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

import vela.ui.watchlists as watchlists
from vela.data.health import check_symbols, summarize
from vela.data.store import read_prices, store_path
from vela.data.symbols import get_symbol

NOTE = ("Veri yalnız denetlenir. Hata: veri yok ya da fiyat ≤0. Uyarı: eski veri, eksik gün, %40'ı aşan hareket, "
        "hacimsizlik. Bilgi: notlar.")


def _info(symbol: str) -> dict:
    try:
        return dict(get_symbol(symbol))
    except KeyError:
        return {}


def _text(value) -> str:
    """Sembol dosyasındaki boş alan (NaN, None) boş metin olur: "nan" diye sahte bir borsa grubu oluşmasın."""
    return value if isinstance(value, str) else ""


def register_health_routes(app: FastAPI, *, store_root, clock: Callable[[], date],
                           prefetch: Callable[[list[str]], None], refresh_one: Callable[[str], str | None]) -> None:
    """refresh_one: sembolü kilitle günceller (eskiyse indirir); döner: indirme hatası ya da None."""
    def stored(symbol: str) -> pd.DataFrame | None:
        if not store_path(symbol, "1d", root=store_root).is_file():
            return None
        try:
            return read_prices(symbol, timeframe="1d", root=store_root)
        except Exception:  # bozuk dosya da "veri yok" sayılır
            return None

    @app.get("/api/data-health")
    def data_health(universe: str = Query(...), refresh: bool = Query(False)) -> dict:  # async değil: dosya okuma
        symbols = watchlists.load_watchlists().get(universe)
        if not symbols:
            raise HTTPException(400, f"Bilinmeyen ya da boş liste: {universe}")
        symbols = list(dict.fromkeys(symbols))
        errors: dict[str, str] = {}
        infos = {symbol: _info(symbol) for symbol in symbols}
        if refresh:
            prefetch(symbols)  # eskimiş semboller aynı anda indirilir
            for symbol in symbols:  # tek kalan eskiyi de indirir; ön indirmenin hatasını okur
                if infos[symbol]:
                    error = refresh_one(symbol)
                    if error:
                        errors[symbol] = error
        frames = {symbol: stored(symbol) for symbol in symbols}
        today = clock()
        rows = check_symbols(frames, today,
                             exchanges={symbol: _text(info.get("exchange")) for symbol, info in infos.items()},
                             errors=errors,
                             asset_classes={symbol: _text(info.get("asset_class")) for symbol, info in infos.items()})
        for row in rows:
            row["name"] = _text(infos[row["symbol"]].get("name")) or row["symbol"]
        return {"universe": universe, "as_of": today.isoformat(), "refreshed": refresh,
                "summary": summarize(rows), "rows": rows, "notes": [NOTE]}
