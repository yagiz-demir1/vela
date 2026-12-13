"""Kendi göstergeleri API'si (06.12; derleme ve hesap `vela.indicators.custom`, G-132).

- `GET /api/custom-indicators`: kayıtlı göstergeler. `GET /api/custom-indicators/{dosya}`: kod.
- `POST /api/custom-indicators` `{"code", "overwrite"}`: kaydeder (aynı ad 409, hatalı kod 400).
- `DELETE /api/custom-indicators/{dosya}`.
- `POST /api/custom-indicators/try` `{"code", "symbol", "timeframe"}`: kodu kaydetmeden çalıştırır; ad, panel,
  çıktılar, son değerler ve geleceğe bakan gün sayısı döner (editördeki "Dene").
Kayıtlı göstergeler `/api/indicators` listesine `ozel:<dosya>` adıyla eklenir ve `/api/indicator` onları da
hesaplar (`custom_definitions`, `custom_indicator_response`); böylece grafik, ayar penceresi ve gösterge listesi
yerleşik göstergeler gibi çalışır. Kod her zaman ayrı süreçte çalışır (`run_indicator_code`). Değiştiren ve kod
çalıştıran istekler sadece kendi sayfamızdan (`check_own_page`).
"""

import math
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from vela.web.candles import known_symbol
from vela.strategies.sandbox import run_indicator_code
import vela.ui.saved_indicators as saved
import vela.data.fundamentals_pit as fundamentals_pit

PANELS = {"alt": "panel", "fiyat": "fiyat"}  # gösterge kodundaki panel → grafiğin `display` değeri


class IndicatorSave(BaseModel):
    code: str
    overwrite: bool = False


class IndicatorTry(BaseModel):
    code: str = Field(max_length=saved.MAX_CODE)
    symbol: str = Field(min_length=1, max_length=40)
    timeframe: str = "1d"


def custom_definitions() -> list[dict]:
    """Kayıtlı göstergeler, `/api/indicators` biçiminde. Çıktı adları kod çalışmadan bilinmez: boş liste;
    grafik `/api/indicator` cevabındaki `outputs`'u kullanır."""
    return [{"name": saved.PREFIX + item["file"], "title": item["name"], "display": PANELS[item["panel"]],
             "levels": item["levels"], "outputs": [], "params": saved.param_specs(item["params"]), "custom": True}
            for item in saved.list_indicators()]


def _series(values: pd.DataFrame, unix_seconds: Callable) -> list[dict]:
    times = unix_seconds(values.index)
    out = []
    for column in values.columns:
        points = [{"time": t, "value": float(v)} for t, v in zip(times, values[column].to_numpy(float))
                  if math.isfinite(v)]
        out.append({"output": column, "points": points})
    return out


def custom_indicator_response(name: str, symbol: str, timeframe: str, query: dict, *,
                              read_candles: Callable, unix_seconds: Callable) -> dict:
    """`/api/indicator?name=ozel:<dosya>`: kayıtlı göstergeyi sembolün mumlarında hesaplar."""
    file = name[len(saved.PREFIX):]
    try:
        item = saved.load_indicator(file)
    except KeyError as exc:
        raise HTTPException(404, exc.args[0]) from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    specs = saved.param_specs(item["params"])
    params = {}
    for key, value in query.items():
        if key not in specs:
            raise HTTPException(400, f"Bilinmeyen parametre: {key}")
        try:
            params[key] = int(value) if specs[key]["type"] == "int" else float(value)
        except ValueError:
            raise HTTPException(400, f"{key} parametresi geçersiz bir sayı.") from None
    fundamentals_pit.want(item["code"])  # G-285: g.fk() gibi oran varsa finansal veri indirilir
    df, warning = read_candles(symbol, timeframe)
    if df.empty:
        raise HTTPException(404, f"{symbol} için veri yok.")
    try:
        result = run_indicator_code(item["code"], df, params, check_lookahead=False)
    except ValueError as exc:
        raise HTTPException(400, f"{item['name']}: {exc}") from None
    return {"symbol": symbol, "timeframe": timeframe, "name": name, "title": item["name"],
            "display": PANELS[result["panel"]], "levels": result["levels"], "params": result["params"],
            "outputs": list(result["values"].columns), "series": _series(result["values"], unix_seconds),
            "warning": warning}


def register_custom_indicator_routes(app: FastAPI, *, check_own_page: Callable[[Request], None],
                                     read_candles: Callable, valid_timeframes) -> None:
    @app.get("/api/custom-indicators")
    def custom_list() -> list[dict]:
        return saved.list_indicators()

    @app.get("/api/custom-indicators/{file}")
    def custom_get(file: str) -> dict:
        try:
            return saved.load_indicator(file)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.post("/api/custom-indicators/try")
    def custom_try(request: Request, body: IndicatorTry) -> dict:  # async değil: alt süreç beklenir
        check_own_page(request)
        known_symbol(body.symbol)
        if body.timeframe not in valid_timeframes:
            raise HTTPException(400, f"Bilinmeyen zaman dilimi: {body.timeframe!r}")
        fundamentals_pit.want(body.code)  # G-285
        df, _ = read_candles(body.symbol, body.timeframe)
        if df.empty:
            raise HTTPException(404, f"{body.symbol} için veri yok.")
        try:
            result = run_indicator_code(body.code, df)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        values = result["values"]
        last = {column: (float(v) if math.isfinite(v) else None)
                for column, v in values.iloc[-1].astype(float).items()}
        return {"name": result["name"], "panel": result["panel"], "levels": result["levels"],
                "params": result["params"], "outputs": list(values.columns), "last": last,
                "date": values.index[-1].date().isoformat(), "lookahead": len(result["lookahead"]),
                "lookahead_first": result["lookahead"][0].date().isoformat() if result["lookahead"] else None}

    @app.post("/api/custom-indicators")
    def custom_save(request: Request, body: IndicatorSave) -> dict:
        check_own_page(request)
        try:
            return saved.save_indicator(body.code, overwrite=body.overwrite)
        except FileExistsError as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.delete("/api/custom-indicators/{file}")
    def custom_delete(request: Request, file: str) -> dict:
        check_own_page(request)
        try:
            saved.delete_indicator(file)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None
        return {"deleted": file}
