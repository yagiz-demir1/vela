"""Tarayıcı API'si (G-101): formül koşuluyla bir evrendeki bütün sembolleri tarar (G-068 çekirdeği).

`GET /api/scan?condition=&universe=`: evrenin sembolleri önce güncellenir (grafikteki yenileme), sonra koşul her
sembolün son mumunda denenir. Formül dili G-065'tir (AST ile denetlenir, kod çalıştırmaz).
"""

import math
from typing import Callable

from fastapi import FastAPI, HTTPException, Query

import vela.ui.watchlists as watchlists
from vela.data.symbols import load_symbols
from vela.scan import presets, scan
import vela.data.fundamentals_pit as fundamentals_pit

# Her sonuç satırında gösterilen ek sütunlar (formül dilinde).
COLUMNS = {
    "degisim": "change(close) / shift(close, 1)",
    "rsi14": "rsi(close, 14)",
    "sma200_uzaklik": "close / sma(close, 200) - 1",
}


def _value(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    return number if math.isfinite(number) else None


def register_scan_routes(app: FastAPI, *, refresh_daily: Callable[[str], None], store_root,
                         prefetch: Callable[[list[str]], None] = lambda symbols: None,
                         enrich: Callable | None = None) -> None:
    """Tarayıcı yolunu ekler. refresh_daily(sembol): depodaki günlük veriyi gerekirse indirir ya da yeniler.
    enrich(sembol, tablo) -> (tablo, not): koşulda fk() gibi finansal oran varsa sütunları ekler (G-285)."""

    @app.get("/api/scan/presets")
    def scan_presets() -> dict:
        """Hazır koşul menüsü (G-520): gruplar ve her koşulun formül kalıbı, sayıları."""
        return {"groups": presets.catalog()}

    @app.get("/api/scan")
    def run_scan(condition: str = Query(..., min_length=1, max_length=500), universe: str = Query(...)) -> dict:
        lists = watchlists.load_watchlists()
        if universe not in lists or not lists[universe]:
            raise HTTPException(400, f"Bilinmeyen ya da boş evren: {universe}")
        symbols = lists[universe]
        errors = {}
        prefetch(symbols)  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in symbols:
            try:
                refresh_daily(symbol)
            except Exception as exc:  # indirilemeyen sembol taramada "veri yok" olarak görünür
                errors[symbol] = getattr(exc, "detail", None) or str(exc)
        prepare = None
        if enrich is not None and fundamentals_pit.want(condition):
            def prepare(symbol, frame):
                return enrich(symbol, frame)[0]
        try:
            table = scan([s for s in symbols if s not in errors], condition, columns=COLUMNS, root=store_root,
                         prepare=prepare)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        errors.update(table.attrs.get("errors", {}))
        listed = load_symbols()
        names = dict(zip(listed["symbol"], listed["name"]))
        results = [{
            "symbol": row["symbol"], "name": names.get(row["symbol"], ""), "date": row["date"],
            **{key: _value(row[key]) for key in ("close", *COLUMNS)},
        } for row in table.to_dict("records")]
        return {"universe": universe, "condition": condition, "count": len(results), "total": len(symbols),
                "results": results, "errors": errors}
