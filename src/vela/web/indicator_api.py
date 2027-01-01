"""Teknik göstergeler (G-078): kayıtlı göstergelerin listesi ve bir sembolde hesaplanmış değerleri.

- `GET /api/indicators`: kayıtlı göstergeler ve kendi göstergeleri (`ozel:<dosya>`).
- `GET /api/indicator`: grafiğin mumlarıyla hesaplanmış değerler; istenirse haftalık/aylık mumlardan (08.12).

13.12 (G-711): `app.py`'deki `create_app`'ten ayrıldı; davranış aynı.
"""

import math
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request

import vela.data.fundamentals_pit as fundamentals_pit
from vela.indicators import genislik, registry, relative
from vela.indicators.companions import BREADTH_INDICATORS, INDEX_INDICATORS, MARKET_SERIES, SECTOR_INDICATORS
from vela.indicators.fundamental_ratios import PERCENTILE_TITLES
from vela.indicators.timeframe import TIMEFRAME_NAMES, align, higher_bars, higher_indicator, is_higher
from vela.web.candles import (
    HOURLY_TIMEFRAMES,
    check_timeframe,
    clean_candles,
    known_symbol,
    unix_seconds,
)
from vela.web.custom_indicators_api import custom_definitions, custom_indicator_response

# Göstergenin parametresi olmayan sorgu adları.
FIXED_QUERY = ("symbol", "timeframe", "name", "source_timeframe", "currency", "price_source")
RATIO_PERCENTILES = frozenset(f"{name}_yuzdelik" for name in PERCENTILE_TITLES)  # fk_yuzdelik, pddd_yuzdelik…
CASTS = {"int": int, "float": float}


def parse_params(specs: dict, query) -> dict:
    """Sorgudaki gösterge parametreleri, türüne çevrilmiş; bilinmeyen ad ya da geçersiz sayı 400."""
    params = {}
    for key, value in query.items():
        if key in FIXED_QUERY:
            continue
        if key not in specs:
            raise HTTPException(400, f"Bilinmeyen parametre: {key}")
        try:
            params[key] = CASTS.get(specs[key]["type"], str)(value)
        except ValueError:
            raise HTTPException(400, f"{key} parametresi geçersiz bir sayı.") from None
    return params


def finite_points(times: list[int], values: pd.Series) -> list[dict]:
    """[{time, value}]; boş (NaN, sonsuz) değerler atlanır."""
    return [{"time": t, "value": float(v)} for t, v in zip(times, values.to_numpy(float)) if math.isfinite(v)]


def register_indicator_routes(app: FastAPI, *, read_in_currency: Callable, read_or_download: Callable,
                              check_own_page: Callable) -> None:
    @app.get("/api/indicators")
    def indicators() -> list[dict]:
        """Kayıtlı göstergeleri ve tanımlarını döndürür (G-078)."""
        return [
            {
                "name": defn.name,
                "title": defn.title,
                "display": defn.display,
                "levels": list(defn.levels),
                "outputs": defn.outputs,
                "params": defn.param_specs,
                "price_source": defn.name in registry.CLOSE_ONLY,  # G-1437: fiyat kaynağı seçilebilir mi
            }
            for name in registry.names()
            for defn in [registry.get(name)]
        ] + custom_definitions()  # 06.12: kendi göstergeleri

    @app.get("/api/indicator")
    def indicator(  # async değil: indirme ve hesap sunucunun diğer isteklerini bekletmesin
        request: Request,
        symbol: str = Query(...),
        timeframe: str = Query("1d"),
        name: str = Query(...)
    ) -> dict:
        """Belirli bir sembol ve parametreler için gösterge değerlerini hesaplar (G-078)."""
        known_symbol(symbol)
        check_timeframe(timeframe)

        # 08.12 çoklu zaman dilimi: göstergeyi haftalık/aylık mumlarda hesaplayıp bu grafiğin mumlarına yaz.
        # Grafikten büyük olmayan kaynak yok sayılır (ör. haftalık grafikte "haftalık").
        source_timeframe = request.query_params.get("source_timeframe") or None
        currency = request.query_params.get("currency") or None  # G-340: gösterge çevrilmiş mumlardan

        def read_candles(sym: str, tf: str) -> tuple[pd.DataFrame, str | None]:
            df, warning = read_in_currency(sym, tf, currency)
            return (clean_candles(df) if not df.empty else df), warning

        if source_timeframe is not None and source_timeframe not in TIMEFRAME_NAMES:
            raise HTTPException(400, f"Bilinmeyen kaynak zaman dilimi: {source_timeframe!r}. Geçerli: 1w, 1mo")
        if source_timeframe is not None and not is_higher(source_timeframe, timeframe):
            source_timeframe = None

        if name.startswith("ozel:"):  # 06.12: kayıtlı kendi göstergesi (kod ayrı süreçte çalışır)
            if source_timeframe:
                raise HTTPException(400, "Kendi göstergelerinde başka zaman dilimi henüz seçilemiyor.")
            check_own_page(request)
            query = {k: v for k, v in request.query_params.items() if k not in FIXED_QUERY}
            return custom_indicator_response(name, symbol, timeframe, query, read_candles=read_candles,
                                             unix_seconds=unix_seconds)

        try:
            defn = registry.get(name)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        params = parse_params(defn.param_specs, request.query_params)
        price_source = request.query_params.get("price_source") or None  # G-1437

        # 11.12 (G-231), G-601: endeks mumları sadece grafiğin diliminde
        if source_timeframe and name in (*INDEX_INDICATORS, *SECTOR_INDICATORS, *BREADTH_INDICATORS, *MARKET_SERIES):
            raise HTTPException(400, "Bu göstergede başka zaman dilimi henüz seçilemiyor.")

        # Verinin yüklenmesi ve hesaplama
        fundamentals_pit.want(name)  # G-285: finansal oran göstergesi istendiyse veri indirilir
        df, warning = read_candles(symbol, timeframe)  # grafiğin gördüğü mumlarla aynı (G-078, G-340)
        try:
            if timeframe in HOURLY_TIMEFRAMES and name in RATIO_PERCENTILES:
                # G-2266: saatlik geçmiş 2 yıl; yüzdelik günlük (ya da seçilen dilimdeki) mumlarda, 10 yıllık geçmişle
                # hesaplanır ve ertesi günden itibaren okunur: günün kapanışı gün içinde bilinmez.
                daily_df = read_candles(symbol, "1d")[0]
                bars = higher_bars(daily_df, source_timeframe) if source_timeframe else daily_df
                bars.attrs = dict(daily_df.attrs)
                result_df = align(registry.compute(name, bars, **params), df.index)
            elif source_timeframe and timeframe == "1w":
                # Haftalık grafikte aylık değer günlük veriden kurulur (haftalık mumlar ay sınırını aşar),
                # sonra her haftanın son işlem gününe okunur.
                daily_df = read_candles(symbol, "1d")[0]
                result_df = higher_indicator(daily_df, source_timeframe, name, price_source=price_source,
                                             **params).reindex(df.index)
            elif source_timeframe:
                result_df = higher_indicator(df, source_timeframe, name, price_source=price_source, **params)
            else:
                # 11.12 (G-231): endekse göre göreli güç endeksin mumlarını aynı yoldan okur.
                df.attrs.update(symbol=symbol, timeframe=timeframe)
                # G-630: sektöre göre farkta diğer hisseler de grafiğin para biriminde (aynı pazar, aynı para)
                peer_loader = ((lambda ticker, tf: read_candles(ticker, tf)[0]) if name in SECTOR_INDICATORS
                               else (lambda ticker, tf: clean_candles(read_or_download(ticker, tf)[0])))
                with relative.use_loader(peer_loader):
                    result_df = registry.compute(name, df, price_source=price_source, **params)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

        times = unix_seconds(result_df.index)
        series = [{"output": out, "points": finite_points(times, result_df[out]) if out in result_df.columns else []}
                  for out in defn.outputs]

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "name": name,
            "title": defn.title,
            "display": defn.display,
            "levels": list(defn.levels),
            "params": {key: params.get(key, spec.get("default")) for key, spec in defn.param_specs.items()},
            "source_timeframe": source_timeframe,
            "price_source": price_source,
            "series": series,
            "warning": warning,
            "note": genislik.note(symbol, params.get("endeks", 0)) if name in BREADTH_INDICATORS else None,
        }
