"""Piyasa özeti API'si (06.12; hesaplar `vela.data.market_summary`, G-134).

- `GET /api/market-summary?group=endeksler|doviz|emtia|tahvil`: gruptaki her sembolün son kapanışı, dönem değişimleri
  (1g, 1h, 1a, 3a, ybb, 1y) ve son 90 günün küçük grafiği. Bir sembolün verisi alınamazsa o satır `error` ile
  döner; diğerleri etkilenmez. Veri grafiğin deposundan (gecikmeli günlük); satırlar 5 dakika önbellekte.
  G-1800: `country` satırın bayrağıdır (endeks ve tahvil). G-1802, G-1803: `emtia` ve `tahvil` gruplarına resmî günlük
  seriler de girer (`source` dolu, sembolü yok); dosyası olmayan seri satır olmaz. G-2231: son günleri `daily_recent` indirir.
- `GET /api/market-summary/rates`: TRY, USD ve EUR politika faizi: oran, hangi günden beri, bir önceki karar.
"""

import threading
import time
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from vela.data import daily_recent, daily_series
from vela.data.market_summary import period_changes, rate_summary, sparkline
from vela.data.rates import load_rates
from vela.data.symbols import select_symbols, get_symbol

GROUPS = {"endeksler": "Endeksler", "doviz": "Döviz", "emtia": "Emtia", "tahvil": "Tahvil getirileri"}
CURRENCIES = {"TRY": "Türkiye (TCMB)", "USD": "ABD (Fed)", "EUR": "Euro bölgesi (ECB)"}
CACHE_SECONDS = 300
# G-1800: endeksin ülkesi saat diliminden; STOXX'un Avrupa endeksleri Berlin saatiyle kayıtlıdır ama Almanya'nın değildir.
COUNTRY_BY_TIMEZONE = {
    "Europe/Istanbul": "tr", "Europe/Berlin": "de", "Europe/London": "gb", "Europe/Paris": "fr", "Europe/Zurich": "ch",
    "Europe/Amsterdam": "nl", "Europe/Madrid": "es", "Europe/Rome": "it", "Europe/Vienna": "at", "Europe/Brussels": "be",
    "Europe/Stockholm": "se", "Europe/Oslo": "no", "Europe/Copenhagen": "dk", "Europe/Helsinki": "fi",
    "Europe/Lisbon": "pt", "America/New_York": "us", "America/Chicago": "us", "America/Toronto": "ca",
    "America/Sao_Paulo": "br", "America/Mexico_City": "mx", "Asia/Tokyo": "jp", "Asia/Hong_Kong": "hk",
    "Asia/Shanghai": "cn", "Asia/Seoul": "kr", "Asia/Taipei": "tw", "Asia/Kolkata": "in", "Asia/Singapore": "sg",
    "Australia/Sydney": "au", "Pacific/Auckland": "nz",
}
FUTURES_SUFFIX = " (vadeli)"
FUTURES_NOTE = "Vadeli sözleşme fiyatı"
# G-1802, G-1803: resmî günlük seri hangi sembolün altına yazılır.
SERIES_AFTER = {"^IRX": ("getiri_usd_2",), "^TYX": tuple(f"getiri_{area}_{years}" for area in ("de", "eur", "jp") for years in (2, 10, 30)),
                "CL=F": ("petrol_wti",), "BZ=F": ("petrol_brent",)}
SERIES_SOURCES = {"getiri_usd": ("Fed", "us"), "getiri_eur": ("ECB", "eu"), "petrol": ("EIA", None),
                  "getiri_de": ("Bundesbank", "de"), "getiri_jp": ("MOF", "jp")}


def country_of(info: dict) -> str | None:
    """Endeks ve tahvil satırının bayrağı (`vendor/bayrak/<kod>.svg`); döviz ve emtiada yok."""
    if info["asset_class"] not in ("endeks", "tahvil"):
        return None
    return "eu" if info["exchange"] == "STOXX" else COUNTRY_BY_TIMEZONE.get(info["timezone"])


def display_name(info: dict) -> str:
    """Bu sayfada emtianın adı "(vadeli)" eki olmadan yazılır (G-1802); fiyatın türü `note` alanındadır."""
    return info["name"].removesuffix(FUTURES_SUFFIX) if info["asset_class"] == "emtia" else info["name"]


def series_row(name: str) -> dict | None:
    """Resmî günlük serinin satırı; dosya yoksa None."""
    item = daily_series.SERIES[name]
    source, country = SERIES_SOURCES[name.rsplit("_", 1)[0]]
    points = item.unit == "%"
    row = {"symbol": f"seri:{name}", "name": item.title, "currency": item.unit, "unit": "puan" if points else "oran",
           "country": country, "source": source}
    try:
        values = daily_recent.load(name)
    except ValueError as exc:
        return {**row, "error": str(exc)}
    if values.empty:
        return None
    return {**row, **period_changes(values, points=points), "spark": [value for _, value in sparkline(values)]}


def summary_row(symbol: str, prices: pd.DataFrame) -> dict:
    info = get_symbol(symbol)
    # Tahvil getirisi yüzde cinsinden bir seridir: değişimi oran değil puan olarak verilir (07.12).
    points = info["asset_class"] == "tahvil"
    row = {"symbol": symbol, "name": display_name(info), "currency": info["currency"], "unit": "puan" if points else "oran",
           "country": country_of(info)}
    if row["name"] != info["name"]:
        row["note"] = FUTURES_NOTE
    if prices.empty:
        return {**row, "error": "Veri yok."}
    close = prices["close"]
    return {**row, **period_changes(close, points=points), "spark": [value for _, value in sparkline(close)]}


def register_market_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                           prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    cache: dict[str, tuple[float, dict]] = {}
    guard = threading.Lock()

    def symbol_row(symbol: str) -> dict:
        with guard:
            cached = cache.get(symbol)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        try:
            row = summary_row(symbol, read_daily(symbol))
        except Exception as exc:  # indirilemeyen sembol sayfayı bozmasın
            detail = getattr(exc, "detail", None) or str(exc)
            info = get_symbol(symbol)
            return {"symbol": symbol, "name": display_name(info), "country": country_of(info),
                    "error": f"Veri alınamadı: {detail}"}
        if "error" not in row:
            with guard:
                cache[symbol] = (time.monotonic(), row)
        return row

    @app.get("/api/market-summary/rates")
    def market_rates() -> list[dict]:
        rows = []
        for currency, title in CURRENCIES.items():
            try:
                summary = rate_summary(load_rates(currency))
            except ValueError as exc:
                rows.append({"currency": currency, "title": title, "error": str(exc)})
                continue
            rows.append({"currency": currency, "title": title, **(summary or {"rate": None})})
        return rows

    @app.get("/api/market-summary")
    def market_summary(group: str = Query(...)) -> dict:  # async değil: indirme bekletmesin
        if group not in GROUPS:
            raise HTTPException(400, f"Bilinmeyen grup: {group}. Geçerli: {', '.join(GROUPS)}")
        rows = []
        symbols = select_symbols(group=group)
        with guard:
            due = [s for s in symbols if not (s in cache and time.monotonic() - cache[s][0] < CACHE_SECONDS)]
        if any(symbol in SERIES_AFTER for symbol in symbols):
            daily_recent.refresh()
        prefetch(due)  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in symbols:
            rows.append(symbol_row(symbol))
            rows += [row for name in SERIES_AFTER.get(symbol, ()) if (row := series_row(name))]
        return {"group": group, "title": GROUPS[group], "rows": rows}
