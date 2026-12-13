"""G-077 kabul testi: finansal tablolar verisi (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import math

import pandas as pd
import pytest

import vela.data.fundamentals as fundamentals

YEARS = ["2024-12-31", "2023-12-31", "2022-12-31"]  # Yahoo'daki gibi yeniden eskiye


def table(rows, columns):
    return pd.DataFrame(rows, index=[pd.Timestamp(c) for c in columns]).T


class FakeSource:
    """Yahoo biçiminde tablolar; çağrı sayısını tutar."""

    def __init__(self, **overrides):
        self.calls = 0
        self.data = {
            "income_annual": table({
                "Total Revenue": [690.0, 474.0, 260.0],
                "Gross Profit": [148.0, 121.0, 78.0],
                "Operating Income": [92.0, 88.0, float("nan")],
                "Net Income": [98.0, 205.0, 89.0],
                "Diluted EPS": [71.0, 148.6, 64.6],
            }, YEARS),
            "income_quarterly": table({"Total Revenue": [180.0, 170.0]}, ["2025-09-30", "2025-06-30"]),
            "balance_annual": table({
                "Total Assets": [2000.0, 1500.0, 900.0],
                "Stockholders Equity": [700.0, 600.0, 400.0],
                "Total Debt": [980.0, 800.0, 500.0],
            }, YEARS),
            "balance_quarterly": None,
            "cashflow_annual": table({"Free Cash Flow": [-14.0, 22.0, 31.0]}, YEARS),
            "cashflow_quarterly": pd.DataFrame(),
            "info": {"marketCap": 404e9, "trailingPE": 4.1, "priceToBook": 0.9, "financialCurrency": "TRY"},
        }
        self.data.update(overrides)

    def __call__(self, symbol):
        self.calls += 1
        return self.data


def rows_by_key(result, table_name):
    return {row["key"]: row for row in result[table_name]}


def test_annual_columns_items_and_missing_values(tmp_path):
    result = fundamentals.get_financials("THYAO.IS", source=FakeSource(), cache_dir=tmp_path)
    assert result["available"] is True
    assert (result["symbol"], result["period"], result["currency"]) == ("THYAO.IS", "annual", "TRY")
    assert result["columns"] == ["2022", "2023", "2024"]

    income = rows_by_key(result, "income")
    assert [row["key"] for row in result["income"]] == ["revenue", "gross_profit", "ebitda", "operating_income",
                                                        "net_income", "eps"]
    assert income["revenue"]["title"] == "Hasılat"
    assert income["revenue"]["values"] == [260.0, 474.0, 690.0]
    assert income["ebitda"]["values"] == [None, None, None]  # kaynakta yok
    assert income["operating_income"]["values"] == [None, 88.0, 92.0]  # NaN → None
    assert [row["key"] for row in result["balance"]] == ["total_assets", "total_liabilities", "equity", "cash",
                                                         "total_debt"]
    assert [row["key"] for row in result["cashflow"]] == ["operating_cash_flow", "capex", "free_cash_flow"]
    assert rows_by_key(result, "cashflow")["free_cash_flow"]["values"] == [31.0, 22.0, -14.0]


def test_basic_eps_is_used_when_diluted_is_missing(tmp_path):
    income = table({"Total Revenue": [10.0, 9.0, 8.0], "Basic EPS": [1.5, 1.2, 1.0]}, YEARS)
    result = fundamentals.get_financials("THYAO.IS", source=FakeSource(income_annual=income), cache_dir=tmp_path)
    assert rows_by_key(result, "income")["eps"]["values"] == [1.0, 1.2, 1.5]


def test_column_limits_and_quarter_labels(tmp_path):
    years = [f"{year}-12-31" for year in range(2024, 2018, -1)]  # 6 yıl
    quarters = [str(d.date()) for d in pd.date_range("2023-03-31", periods=10, freq="QE")][::-1]  # 10 çeyrek
    source = FakeSource(
        income_annual=table({"Total Revenue": [float(i) for i in range(6)]}, years),
        income_quarterly=table({"Total Revenue": [float(i) for i in range(10)]}, quarters),
    )
    annual = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    assert annual["columns"] == ["2020", "2021", "2022", "2023", "2024"]
    quarterly = fundamentals.get_financials("THYAO.IS", period="quarterly", source=source, cache_dir=tmp_path)
    assert quarterly["columns"] == ["2023 Ç3", "2023 Ç4", "2024 Ç1", "2024 Ç2", "2024 Ç3", "2024 Ç4",
                                    "2025 Ç1", "2025 Ç2"]
    assert rows_by_key(quarterly, "income")["revenue"]["values"] == [7.0, 6.0, 5.0, 4.0, 3.0, 2.0, 1.0, 0.0]
    # Çeyreklik bilanço kaynakta yok (None) → bütün değerler None, kalemler yine sırayla var.
    assert all(v is None for row in quarterly["balance"] for v in row["values"])
    assert len(quarterly["balance"]) == 5
    with pytest.raises(ValueError):
        fundamentals.get_financials("THYAO.IS", period="aylik", source=source, cache_dir=tmp_path)


def test_stats_from_info_and_latest_annual_column(tmp_path):
    stats = fundamentals.get_financials("THYAO.IS", source=FakeSource(), cache_dir=tmp_path)["stats"]
    assert stats["market_cap"] == 404e9
    assert (stats["pe"], stats["pb"]) == (4.1, 0.9)
    assert stats["dividend_yield"] is None  # kaynakta yok
    assert stats["net_margin"] == pytest.approx(98 / 690)
    assert stats["roe"] == pytest.approx(98 / 700)
    assert stats["debt_to_equity"] == pytest.approx(980 / 700)


@pytest.mark.parametrize("symbol, asset_class", [("GC=F", "emtia"), ("XU100.IS", "endeks")])
def test_non_stock_assets_have_no_tables_and_do_not_call_source(symbol, asset_class, tmp_path):
    def source(_symbol):
        raise AssertionError("hisse olmayan varlıkta kaynak çağrılmamalı")

    result = fundamentals.get_financials(symbol, source=source, cache_dir=tmp_path)
    assert result["available"] is False
    assert result["asset_class"] == asset_class
    assert isinstance(result["message"], str) and result["message"]


def test_cache_avoids_second_download_and_expires(tmp_path):
    source = FakeSource()
    first = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    second = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    assert source.calls == 1
    assert second == first
    assert any(tmp_path.iterdir())
    fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path, max_age_days=0)
    assert source.calls == 2


def test_broken_cache_is_downloaded_again(tmp_path):
    source = FakeSource()
    fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            path.write_text("{bozuk", encoding="utf-8")
    result = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    assert source.calls == 2
    assert result["columns"] == ["2022", "2023", "2024"]


def test_unknown_symbol_and_source_error(tmp_path):
    with pytest.raises(KeyError):
        fundamentals.get_financials("BOYLE_BIR_SEMBOL_YOK", source=FakeSource(), cache_dir=tmp_path)

    def broken(_symbol):
        raise ConnectionError("kaynak yok")

    with pytest.raises(ConnectionError):
        fundamentals.get_financials("THYAO.IS", source=broken, cache_dir=tmp_path)


def test_values_are_plain_numbers_or_none(tmp_path):
    result = fundamentals.get_financials("THYAO.IS", source=FakeSource(), cache_dir=tmp_path)
    for name in ("income", "balance", "cashflow"):
        for row in result[name]:
            assert len(row["values"]) == len(result["columns"])
            for value in row["values"]:
                assert value is None or (isinstance(value, float) and not math.isnan(value))
