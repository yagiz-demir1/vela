"""G-1510…G-1512: 19 yeni ülke ve sektör endeksi, paralarının kuru ve politika faizi."""

import pandas as pd
import pytest

from vela.data import chart_currency, old_prices, rates_fetch
from vela.data.chart_currency import FX_SYMBOLS as CHART_FX
from vela.data.history import DEFAULT_START, history_start
from vela.data.market_close import FALLBACK_CLOSE, MARKET_CLOSE
from vela.data.rates import currency_of
from vela.data.symbols import get_symbol, load_symbols, panel_skip
from vela.engine.layers import FUTURES, SPOT, Leg
from vela.engine.market_rules import trade_cost_bps
from vela.web import layered_measure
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


def test_sydney_hours_use_the_local_day_for_the_exchange_rate():
    """Sidney 10:00 açılışı UTC'de önceki gündür: aynı seansın mumları iki ayrı günün kuruyla çevrilmez."""
    days = pd.bdate_range("2026-01-05", "2026-01-09")
    fx = pd.DataFrame({"close": [0.60, 0.61, 0.62, 0.63, 0.64]}, index=days)
    session = pd.date_range("2026-01-08 10:00", periods=6, freq="h", tz="Australia/Sydney").tz_convert("UTC")
    prices = pd.DataFrame({c: 100.0 for c in ("open", "high", "low", "close")}, index=session)
    out, note = chart_currency.convert(prices, get_symbol("^AXJO"), "USD", lambda name: fx, intraday=True)
    assert out["close"].tolist() == pytest.approx([62.0] * 6) and note is None  # yerel günden önceki günün kuru


def test_futures_are_refused_when_the_currency_has_no_policy_rate(monkeypatch):
    """Vadelinin ve opsiyonun fiyatında faiz vardır: faiz dosyası olmayan parada 0 faizle ölçülmez."""
    days = pd.bdate_range("2020-01-01", periods=300)
    prices = pd.DataFrame({c: 100.0 for c in ("open", "high", "low", "close")}, index=days)
    weight = pd.Series(1.0, index=days)
    monkeypatch.setattr(layered_measure, "load_history", lambda currency: pd.Series(dtype="float64"))

    def account(kind):
        return layered_measure.account_for("^TWII", prices, [Leg(kind=kind, target=weight)], 5.0, Assumptions(cash="rate"),
                                           lambda name: prices, prices["close"], prices)

    with pytest.raises(ValueError, match="TWD için politika faizi verisi yok"):
        account(FUTURES)
    assert account(SPOT).rate is None  # sadece hissenin/endeksin kendisi: ölçülür, sonuçta "faiz verisi yok" yazar


def _ecb(url, starts={"INR": "2009-01-02", "BRL": "2008-01-02"}, missing=()):
    codes = url.split("/D.")[1].split(".EUR")[0].split("+")
    rows = ["CURRENCY,TIME_PERIOD,OBS_VALUE"]
    for number, code in enumerate(codes, start=1):
        if code not in missing:
            rows += [f"{code},{day:%Y-%m-%d},{number}" for day in pd.bdate_range(starts.get(code, "2000-01-03"), "2026-12-23")]
    return "\n".join(rows)


def test_new_rates_are_checked_against_the_ecb_and_never_block_the_others():
    today = pd.Timestamp("2026-12-24")
    full = old_prices.download_rates(today, _ecb)
    assert set(full) == set(old_prices.RATES) and {"HKD=X", "KRW=X", "INR=X", "BRL=X"} <= set(full)
    assert full["INR=X"].index[0] == pd.Timestamp("2009-01-02")
    partial = old_prices.download_rates(today, lambda url: _ecb(url, missing=("INR", "HKD")))
    assert set(full) - set(partial) == {"INR=X", "HKD=X"}  # eksik seri sadece kendi kurunu düşürür
    with pytest.raises(ValueError, match="CHF"):
        old_prices.download_rates(today, lambda url: _ecb(url, missing=("CHF",)))


def test_a_wrong_day_of_a_new_rate_is_corrected_without_adding_old_days():
    history = old_prices.download_rates(pd.Timestamp("2026-12-24"), _ecb)
    right = float(history["KRW=X"]["close"].iloc[0])
    days = pd.bdate_range("2003-12-01", "2010-12-31")
    df = pd.DataFrame({c: right for c in old_prices.COLUMNS}, index=days).assign(volume=0.0)
    df.loc["2008-06-02", ["high", "close", "raw_close"]] = right * 1.3
    result, _ = old_prices.apply({"KRW=X": df}, history)
    assert result["KRW=X"]["close"].max() == pytest.approx(right) and result["KRW=X"].index[0] == days[0]
