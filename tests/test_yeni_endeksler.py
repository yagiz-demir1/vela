"""G-1510…G-1512: 19 yeni ülke ve sektör endeksi, paralarının kuru ve politika faizi."""

import pandas as pd
import pytest

from vela.data import rates_fetch
from vela.data.chart_currency import FX_SYMBOLS as CHART_FX
from vela.data.history import DEFAULT_START, history_start
from vela.data.market_close import FALLBACK_CLOSE, MARKET_CLOSE
from vela.data.rates import currency_of
from vela.data.symbols import get_symbol, load_symbols, panel_skip
from vela.engine.market_rules import trade_cost_bps
from vela.web.assumptions import FX_SYMBOLS, TOTAL_RETURN_INDEXES, Assumptions, usd_window
from vela.web.research_api import asset_type_baskets

NEW = {"^TECDAX": "EUR", "^SDAXI": "EUR", "^FCHI": "EUR", "^SSMI": "CHF", "^SOX": "USD", "^AEX": "EUR", "^IBEX": "EUR",
       "FTSEMIB.MI": "EUR", "^STOXX": "EUR", "^IXIC": "USD", "^HSI": "HKD", "^KS11": "KRW", "^TWII": "TWD",
       "^NSEI": "INR", "^BSESN": "INR", "000001.SS": "CNY", "^GSPTSE": "CAD", "^AXJO": "AUD", "^BVSP": "BRL"}
NEW_FX = {"HKD=X": "HKD", "KRW=X": "KRW", "TWD=X": "TWD", "INR=X": "INR", "BRL=X": "BRL"}


@pytest.mark.parametrize("symbol, currency", NEW.items())
def test_index_is_in_the_catalog_with_currency_close_time_and_cost(symbol, currency):
    info = get_symbol(symbol)
    assert (info["asset_class"], info["group"], info["currency"], info["indices"]) == ("endeks", "endeksler", currency, [])
    assert currency_of(symbol) == currency
    zone, _ = MARKET_CLOSE.get(info["exchange"], FALLBACK_CLOSE)
    now = pd.Timestamp("2026-07-01 12:00")
    assert zone != "UTC" and now.tz_localize(zone) == now.tz_localize(info["timezone"])  # kapanış o piyasanın saatiyle
    assert trade_cost_bps(symbol) == trade_cost_bps("^GSPC")


def test_every_catalog_currency_converts_in_tests_and_on_the_chart():
    for currency in set(load_symbols()["currency"]) - {"USD"}:
        assert FX_SYMBOLS[currency] == CHART_FX[currency], currency
    for symbol, currency in NEW_FX.items():
        assert FX_SYMBOLS[currency] == (symbol, True)  # USD/x: 1 birim para = 1 / kur dolar
        assert get_symbol(symbol)["asset_class"] == "doviz" and get_symbol(symbol)["currency"] == currency


def test_rates_with_broken_early_years_start_at_the_first_reliable_day():
    """Yahoo'da TWD 2016'ya kadar günaşırı %3–4 oynuyor (iki gün 1,80 ve 3,67 yazıyor), BRL 2004–2006'da 19 ay boş."""
    assert history_start("TWD=X") == "2016-08-02" and history_start("BRL=X") == "2006-08-18"
    assert history_start("HKD=X") == "2003-12-01" and history_start("KRW=X") == DEFAULT_START
    days = pd.bdate_range("2016-07-01", "2016-09-01")
    prices = pd.DataFrame({"close": 9000.0}, index=days)
    fx = pd.DataFrame({"close": 31.0}, index=days[days >= history_start("TWD=X")])
    kept, note = usd_window(prices, "^TWII", Assumptions(currency="USD"), lambda name: fx)
    assert kept.index[0] == pd.Timestamp("2016-08-02") and "TWD=X" in note  # dönem kısalır ve yazılır


def test_performance_indexes_are_marked():
    assert {"^SDAXI", "^TECDAX", "^BVSP"} <= TOTAL_RETURN_INDEXES
    assert not {"^FCHI", "^SSMI", "^SOX", "^HSI"} & TOTAL_RETURN_INDEXES


def test_policy_rates_come_from_bis_except_taiwan():
    for currency, area in {"CHF": "CH", "HKD": "HK", "KRW": "KR", "INR": "IN", "CNY": "CN", "CAD": "CA", "AUD": "AU",
                           "BRL": "BR"}.items():
        assert rates_fetch.BIS_AREAS[currency] == (area, "1999-01-01")
        assert rates_fetch.SOURCES[currency] == f"BIS WS_CBPOL D.{area}"
    assert "TWD" not in rates_fetch.SOURCES  # kaynak eklenmedi: testte "TWD için faiz verisi yok" yazar


def test_old_baskets_and_the_causal_table_do_not_change():
    basket = next(item for item in asset_type_baskets() if item["key"] == "endeksler")
    assert basket["count"] == 12 and not set(basket["symbols"]) & set(NEW)
    assert set(NEW) | set(NEW_FX) <= panel_skip(load_symbols())
    assert not {"^GDAXI", "^NDX", "USDCHF=X", "JPY=X"} & panel_skip(load_symbols())
