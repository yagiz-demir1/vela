"""G-1570…G-1572: borsa fonları, 17 endeks, 16 kur ve 5 kripto çifti."""

import pandas as pd
import pytest

from vela.data import binance, intraday, old_prices, rates_fetch
from vela.data.chart_currency import FX_SYMBOLS
from vela.data.history import DEFAULT_START, history_start
from vela.data.market_close import FALLBACK_CLOSE, MARKET_CLOSE
from vela.data.rates import currency_of
from vela.data.symbols import earns_short_interest, get_symbol, load_symbols, panel_skip, select_symbols
from vela.engine.market_rules import describe_cost
from vela.indicators.coverage import ROLL_GAPS
from vela.web.assumptions import Assumptions, TOTAL_RETURN_INDEXES, liquidity_cost, symbol_notes, usd_window
from vela.web.research_api import asset_type_baskets

INDEXES = {"^ATX": "EUR", "^BFX": "EUR", "^OMX": "SEK", "OSEBX.OL": "NOK", "^OMXC25": "DKK", "^OMXH25": "EUR",
           "PSI20.LS": "EUR", "^FTMC": "GBP", "^DJT": "USD", "^MXX": "MXN", "^STI": "SGD", "^KQ11": "KRW", "^NZ50": "NZD"}
VOLATILITY = ("^VIX3M", "^MOVE", "^OVX", "^GVZ")
RATES = {"NZDUSD=X": "USD", "SEK=X": "SEK", "NOK=X": "NOK", "DKK=X": "DKK", "MXN=X": "MXN", "ZAR=X": "ZAR", "PLN=X": "PLN",
         "SGD=X": "SGD", "EURJPY=X": "JPY", "EURGBP=X": "GBP", "EURCHF=X": "CHF", "EURSEK=X": "SEK", "EURNOK=X": "NOK",
         "GBPJPY=X": "JPY", "AUDJPY=X": "JPY", "AUDNZD=X": "NZD"}
FUNDS = select_symbols(asset_class="fon")


def test_every_roll_warning_names_a_fund_that_is_in_the_list():
    """Petrol, gaz ve tahılda vadeli serinin yerine gerçek fon seçilebilir."""
    assert {fund for fund, _, _ in ROLL_GAPS.values()} <= set(FUNDS)


def test_funds_have_their_own_group_and_cost():
    assert len(FUNDS) >= 75 and FUNDS == select_symbols(group="fon")
    table = load_symbols().set_index("symbol").loc[FUNDS]
    euro = table["exchange"] == "XETRA"  # G-2313
    assert set(table.loc[~euro, "currency"]) == {"USD"} and set(table.loc[~euro, "exchange"]) <= {"NYSE", "NASDAQ"}
    assert {"Emtia", "Tahvil", "Sektör", "Ülke"} <= set(table["sector"])
    assert describe_cost("USO") == "ABD borsa fonu 5 bps (komisyon 1 + kayma 4)"
    assert not earns_short_interest("USO")  # fon hisse gibi ödünç alınıp satılır


@pytest.mark.parametrize("symbol, currency", [*INDEXES.items(), *((symbol, "USD") for symbol in VOLATILITY)])
def test_index_has_currency_and_close_time(symbol, currency):
    info = get_symbol(symbol)
    assert (info["asset_class"], info["group"], info["currency"]) == ("endeks", "endeksler", currency)
    assert currency_of(symbol) == currency
    assert MARKET_CLOSE.get(info["exchange"], FALLBACK_CLOSE)[0] != "UTC"
    assert earns_short_interest(symbol) == (symbol not in VOLATILITY)  # oynaklık ölçüsü alınıp satılamaz


def test_new_currencies_convert_and_have_a_policy_rate_source():
    for symbol, currency in RATES.items():
        info = get_symbol(symbol)
        assert (info["asset_class"], info["currency"]) == ("doviz", currency)
    for currency, area in {"SEK": "SE", "NOK": "NO", "DKK": "DK", "MXN": "MX", "ZAR": "ZA", "PLN": "PL", "NZD": "NZ"}.items():
        assert FX_SYMBOLS[currency] == (("NZDUSD=X", False) if currency == "NZD" else (f"{currency}=X", True))
        assert rates_fetch.BIS_AREAS[currency] == (area, "1999-01-01") and currency in rates_fetch.SOURCES
    assert "SGD" not in rates_fetch.SOURCES  # Singapur'un politika faizi yok


def test_old_baskets_and_the_causal_table_do_not_change():
    counts = {item["key"]: item["count"] for item in asset_type_baskets()}
    assert counts == {"endeksler": 12, "emtialar": 9, "vadeliler": 13}
    assert {*FUNDS, *INDEXES, *VOLATILITY, *RATES} <= panel_skip(load_symbols())


def test_thin_first_years_of_a_fund_are_not_used():
    assert history_start("CANE") == "2017-07-07" and history_start("SPY") == DEFAULT_START


def _ecb(url, missing=()):
    codes = url.split("/D.")[1].split(".EUR")[0].split("+")
    days = pd.bdate_range("2000-01-03", "2026-12-23")
    return "\n".join(["CURRENCY,TIME_PERIOD,OBS_VALUE", *(f"{code},{day:%Y-%m-%d},{number}" for number, code in
                                                          enumerate(codes, start=1) if code not in missing for day in days)])


def test_new_rates_are_checked_against_the_ecb():
    today = pd.Timestamp("2026-12-24")
    full = old_prices.download_rates(today, _ecb)
    assert set(RATES) <= set(full)
    partial = old_prices.download_rates(today, lambda url: _ecb(url, missing=("NZD",)))
    assert set(full) - set(partial) == {"NZDUSD=X", "AUDNZD=X"}  # payı ya da paydası eksik olan kur düşer
    right = float(full["NOK=X"]["close"].iloc[0])
    days = pd.bdate_range("2003-12-01", "2021-12-31")
    df = pd.DataFrame({c: right for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    df.loc["2020-03-20", ["low", "close", "raw_close"]] = right * 0.68  # Yahoo: 7,74 yerine ~11,4
    assert old_prices.apply({"NOK=X": df}, full)[0]["NOK=X"]["close"].min() == pytest.approx(right)


def test_hourly_fund_prices_follow_the_daily_dividend_adjustment():
    days = pd.bdate_range("2026-01-05", periods=10)
    daily = pd.DataFrame({"open": 90.0, "high": 91.0, "low": 89.0, "close": 90.0, "raw_close": 100.0}, index=days)
    daily.iloc[5:] = [100.0, 101.0, 99.0, 100.0, 100.0]
    stamps = pd.DatetimeIndex([day + pd.Timedelta(hours=15) for day in days]).tz_localize("America/New_York").tz_convert("UTC")
    hourly = pd.DataFrame({"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": 1.0}, index=stamps)
    result = intraday.like_daily(hourly, daily, get_symbol("TLT"))
    assert result["close"].tolist() == pytest.approx([90.0] * 5 + [100.0] * 5)


@pytest.mark.parametrize("symbol, target", [("EURJPY=X", "EUR"), ("EURSEK=X", "EUR"), ("EURTRY=X", "EUR")])
def test_a_cross_measured_in_its_own_base_is_refused(symbol, target):
    """İki dolar kuru birbirini götürür: seri sabit 1 olurdu."""
    prices = pd.DataFrame({"close": 100.0}, index=pd.bdate_range("2020-01-01", periods=5))
    with pytest.raises(ValueError, match="sabit 1 olur"):
        usd_window(prices, symbol, Assumptions(currency=target), lambda name: prices)
    assert usd_window(prices, symbol, Assumptions(currency="USD"), lambda name: prices)[0] is prices  # üçüncü para anlamlı


def test_a_thin_fund_costs_more_with_volume_based_slippage():
    days = pd.bdate_range("2020-01-01", periods=300)
    close = pd.Series([10.0, 10.1] * 150, index=days)
    cost = {volume: liquidity_cost("CANE", pd.DataFrame({"close": close, "volume": volume}), "USD", None).iloc[-1]
            for volume in (10_000.0, 1e9)}
    assert cost[10_000.0] > 4 * cost[1e9] and cost[1e9] == pytest.approx(5.0, abs=1)


def test_gross_indexes_get_no_missing_dividend_warning():
    assert {"OSEBX.OL", "^NZ50"} <= TOTAL_RETURN_INDEXES and "^OMXH25" not in TOTAL_RETURN_INDEXES


def test_notes_state_the_missing_carry_and_the_hindsight_choice():
    assert symbol_notes(["SPY", "BTCUSDT", "ADAUSDT"]) == []
    assert symbol_notes(["MXN=X"], fx_note=False) == []  # vadelinin kendi notu var
    carry, = symbol_notes(["MXN=X"])
    assert carry.startswith("Döviz: tutulan paranın faizi hesapta yok; MXN=X testinde")
    gauge, = symbol_notes(["^VIX", "^MOVE"])
    assert gauge.startswith("^VIX, ^MOVE bir oynaklık ölçüsüdür, alınıp satılamaz")
    chosen, = symbol_notes(["BTCUSDT", "SOLUSDT"])
    assert chosen.startswith("SOLUSDT bugün büyük olduğu bilinen")
    assert set(binance.HINDSIGHT) < set(binance.FIRST_MONTH)
    assert all(month <= "2018-05" for pair, month in binance.FIRST_MONTH.items() if pair not in binance.HINDSIGHT)
