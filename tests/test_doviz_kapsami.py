"""G-894: Döviz listesi önemli kurları içerir; her biri maliyet, para birimi ve çevrimle birlikte çalışır.

Yahoo'da gerçek günlük veri olduğunu `Sembol kontrolü (gerçek veri)` iş akışı doğrular: `veri/semboller.csv` değişen her
öneride ve her gün, her sembolü 1d/1w/1mo açar.
"""

import pandas as pd
import pytest

from vela.data.symbols import get_symbol, select_symbols
from vela.engine.market_rules import trade_cost_bps
from vela.web.assumptions import currency_usd_value, symbol_currency

OLD = {"USDTRY=X", "EURTRY=X", "GBPTRY=X", "EURUSD=X", "GBPUSD=X", "JPY=X"}
# sembol → (ad, kurun yazıldığı para)
NEW = {"USDCHF=X": ("USD/CHF", "CHF"), "AUDUSD=X": ("AUD/USD", "USD"), "USDCAD=X": ("USD/CAD", "CAD"),
       "USDCNY=X": ("USD/CNY", "CNY")}


def test_currency_list_has_the_major_pairs_and_keeps_the_old_ones():
    pairs = select_symbols(asset_class="doviz")
    assert len(pairs) >= 10 and len(pairs) == len(set(pairs))
    assert OLD | set(NEW) <= set(pairs)
    assert "USDJPY=X" not in pairs  # aynı kur JPY=X olarak listede: iki kez yazılmaz


@pytest.mark.parametrize("symbol", sorted(NEW))
def test_new_pairs_have_name_currency_and_cost(symbol):
    name, currency = NEW[symbol]
    info = get_symbol(symbol)
    assert (info["name"], info["currency"]) == (name, currency)
    assert symbol_currency(symbol) == currency
    assert trade_cost_bps(symbol) == trade_cost_bps("EURUSD=X")


@pytest.mark.parametrize("symbol, currency", [("USDCHF=X", "CHF"), ("USDCAD=X", "CAD"), ("USDCNY=X", "CNY")])
def test_quote_currency_converts_to_dollars_with_the_past_rate(symbol, currency):
    days = pd.bdate_range("2024-01-01", periods=4)
    asked = []

    def read_daily(name):
        asked.append(name)
        return pd.DataFrame({"close": [2.0, 4.0]}, index=days[[0, 2]])

    value = currency_usd_value(currency, days, read_daily, symbol)
    assert asked == [symbol]
    assert value.tolist() == [0.5, 0.5, 0.25, 0.25]  # 1 / kur; eksik gün önceki kurla dolar
