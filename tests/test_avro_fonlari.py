"""G-2313: Xetra'da avroyla işlem gören borsa fonları (Uzun Vade sepetleri için)."""

import numpy as np
import pandas as pd
import pytest

from vela.data.history import RELIABLE_STARTS, history_start
from vela.data.loader import own_days
from vela.data.rates import currency_of
from vela.data.symbols import load_symbols, panel_skip
from vela.engine.market_rules import describe_cost

TABLE = load_symbols().set_index("symbol")
FUNDS = TABLE[(TABLE["asset_class"] == "fon") & (TABLE["exchange"] == "XETRA")]


def test_wide_list_of_euro_funds():
    """Karar 02.01.2027: geniş liste, 50 ve üzeri."""
    assert len(FUNDS) >= 50 and set(FUNDS["currency"]) == {"EUR"} and set(FUNDS["timezone"]) == {"Europe/Berlin"}
    assert {"Endeks", "Ülke", "Sektör", "Strateji", "Tahvil", "Emtia"} == set(FUNDS["sector"])
    assert not FUNDS["name"].duplicated().any() and all(currency_of(symbol) == "EUR" for symbol in FUNDS.index)
    assert {"EUNL.DE", "VWCE.DE", "SXR8.DE", "EXS1.DE", "4GLD.DE", "EUNH.DE"} <= set(FUNDS.index)


def test_funds_with_unusable_data_are_left_out():
    """Ters çalışan, yıllardır az işlem gören ya da bayat kapanışlı fonlar (ölçüm: iş notu)."""
    assert not {"XUKS.DE", "EXX5.DE", "IQQJ.DE", "XEOD.DE", "EUNR.DE", "EXHA.DE", "EXHE.DE", "IUS7.DE"} & set(TABLE.index)


def test_every_euro_fund_has_a_measured_start():
    assert set(FUNDS.index) <= set(RELIABLE_STARTS)
    assert history_start("EUNL.DE") == "2013-07-04"


def test_distributing_funds_start_where_their_dividends_start():
    """Yahoo bu fonların temettüsünü 2013–2014'ten önce vermiyor: daha eski yıllar getiriyi yılda yaklaşık %3 eksik gösterirdi."""
    paying = FUNDS.index[FUNDS["name"].str.contains("(Dist)", regex=False)]
    assert len(paying) >= 30 and min(history_start(symbol) for symbol in paying) >= "2014-01-01"


def test_euro_fund_cost_and_old_tables():
    assert describe_cost("EUNL.DE") == "Avro borsa fonu 10 bps (komisyon 5 + kayma 5)"
    assert describe_cost("SPY") == "ABD borsa fonu 5 bps (komisyon 1 + kayma 4)"
    assert set(FUNDS.index) <= panel_skip(load_symbols())


def _bars(volume):
    days = pd.bdate_range("2025-10-22", periods=4)
    close = [620.0, 622.0, 722.0, 625.0]
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": volume}, index=days)


def test_day_without_a_trade_is_dropped_because_yahoo_writes_the_dollar_price():
    """SXR8.DE 24.10.2025: hacim 0, fiyat avro yerine dolar (%16 yukarıda)."""
    clean = own_days("SXR8.DE", _bars([100.0, 90.0, 0.0, 80.0]))
    assert clean["close"].tolist() == [620.0, 622.0, 625.0]
    assert own_days("SXR8.DE", clean) is clean


@pytest.mark.parametrize("symbol, volume", [("SPY", 0.0), ("SAP.DE", 0.0), ("SXR8.DE", np.nan)])
def test_other_symbols_and_unknown_volume_keep_their_days(symbol, volume):
    assert len(own_days(symbol, _bars([100.0, 90.0, volume, 80.0]))) == 4
