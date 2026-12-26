"""Stratejinin bugünkü durumu (G-130): bir listenin her sembolünde strateji şu an içeride mi, ne zamandan beri.

`POST /api/strategy/status` `{"code", "universe", "params"?}` → her sembol için `results.status.position_status`
(G-125) ve özet sayıları. Takip içindir: bütün veri (final dönemi dahil) kullanılır, ama getiri ölçülmez,
deneme sayılmaz ve geçmişe yazılmaz. Sinyaller günün kapanışına göredir (pozisyon kaydırılmaz): "bugün değişti"
ertesi gün açılışında işlem demektir.
"""

from functools import partial
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.ui.watchlists as watchlists
from vela.data.symbols import display_name
from vela.results.status import position_status, summarize
from vela.strategies.sandbox import run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.batch_api import MAX_SYMBOLS
from vela.web.strategy_support import check_supported
import vela.data.fundamentals_pit as fundamentals_pit

NOTE = ("Sinyaller günün kapanışına göredir; \"bugün değişti\" satırlarında işlem ertesi gün açılışında yapılır. "
        "Bu görünüm takip içindir: deneme sayılmaz, geçmişe yazılmaz.")


class StrategyStatus(BaseModel):
    code: str = Field(min_length=1, max_length=MAX_CODE)
    universe: str
    params: dict | None = None



def register_status_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                           prefetch: Callable[[list[str]], None] = lambda symbols: None,
                           check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily)

    @app.post("/api/strategy/status")
    def strategy_status(request: Request, body: StrategyStatus) -> dict:  # async değil: hesap sunucuyu bekletmesin
        check_own_page(request)
        try:
            check_supported(body.code, "durum")
            fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        symbols = watchlists.load_watchlists().get(body.universe)
        if not symbols:
            raise HTTPException(400, f"Bilinmeyen ya da boş liste: {body.universe}")
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Durum en fazla {MAX_SYMBOLS} sembolde gösterilir ({body.universe}: {len(symbols)}).")
        frames, errors = {}, {}
        prefetch(list(symbols))  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in symbols:
            try:
                frame = read_daily(symbol)
            except Exception:
                frame = pd.DataFrame()
            if frame.empty:
                errors[symbol] = "Veri yüklenemedi."
            else:
                frames[symbol] = frame
        if not frames:
            raise HTTPException(502, f"{body.universe} listesindeki hiçbir sembolün verisi yüklenemedi.")
        extra = {} if runner else {"lookahead_symbols": 0}  # geleceğe bakma denetimi burada gerekmez (getiri yok)
        try:
            result = run_code(body.code, frames, params=body.params, **extra)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        errors.update(result.get("errors") or {})
        rows = []
        for symbol in symbols:
            row = {"symbol": symbol, "name": display_name(symbol), "status": None}
            positions = result["positions"].get(symbol)
            if positions is None:
                row["error"] = errors.get(symbol, "Strateji bu sembolde çalışmadı.")
            else:
                try:
                    close = frames[symbol]["close"].loc[positions.index]
                    row["status"] = position_status(positions, close)
                except (ValueError, KeyError) as exc:
                    row["error"] = str(exc)
            rows.append(row)
        last_dates = [row["status"]["last_date"] for row in rows if row["status"]]
        return {
            "name": result["name"],
            "params": result["params"],
            "direction": result["direction"],
            "universe": body.universe,
            "as_of": max(last_dates) if last_dates else None,
            "summary": summarize(rows),
            "rows": rows,
            "notes": [NOTE],
        }
