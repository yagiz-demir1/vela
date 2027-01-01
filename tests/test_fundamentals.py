"""G-077 testleri: finansal tablo verisi ve temel oranlar."""

import json
import os
from datetime import datetime, timedelta
import pandas as pd
import pytest
from vela.data import fundamentals

YEARS = ["2024-12-31", "2023-12-31", "2022-12-31", "2021-12-31", "2020-12-31", "2019-12-31"]

def table(rows, columns):
    return pd.DataFrame(rows, index=[pd.Timestamp(c) for c in columns]).T

class FakeSource:
    def __init__(self, **overrides):
        self.calls = 0
        self.data = {
            "income_annual": table({
                "Total Revenue": [100.0, 80.0, 60.0],
                "Net Income": [10.0, 8.0, 5.0],
                "Diluted EPS": [1.0, 0.8, 0.5]
            }, YEARS[:3]),
            "balance_annual": table({
                "Stockholders Equity": [50.0, 40.0, 30.0],
                "Total Debt": [20.0, 15.0, 10.0]
            }, YEARS[:3]),
            "cashflow_annual": table({"Free Cash Flow": [5.0, 4.0, 3.0]}, YEARS[:3]),
            "info": {"marketCap": 1000.0, "financialCurrency": "USD"}
        }
        self.data.update(overrides)

    def __call__(self, symbol):
        self.calls += 1
        return self.data

def test_get_financials_period_validation(tmp_path):
    with pytest.raises(ValueError, match="Geçersiz dönem"):
        fundamentals.get_financials("AAPL", period="aylik", cache_dir=tmp_path)

def test_get_financials_column_limits(tmp_path):
    # 6 yıllık veri veriyoruz, 5 sütun dönmeli
    income = table({"Total Revenue": [float(i) for i in range(6)]}, YEARS)
    source = FakeSource(income_annual=income)
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert len(result["columns"]) == 5
    assert result["columns"] == ["2020", "2021", "2022", "2023", "2024"]

def test_get_financials_eps_fallback(tmp_path):
    # Diluted EPS yoksa Basic EPS kullanılmalı. 
    # Bütün tabloları tek güne sabitleyerek sütun uyumsuzluğunu engelliyoruz.
    dates = ["2024-12-31"]
    income = table({"Total Revenue": [10.0], "Basic EPS": [1.2]}, dates)
    balance = table({"Stockholders Equity": [5.0], "Total Debt": [2.0]}, dates)
    cashflow = table({"Free Cash Flow": [1.0]}, dates)
    source = FakeSource(income_annual=income, balance_annual=balance, cashflow_annual=cashflow)
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    eps_row = next(r for r in result["income"] if r["key"] == "eps")
    assert eps_row["values"] == [1.2]

def test_get_financials_non_stock_assets(tmp_path):
    # Endeks için available False olmalı, kaynak çağrılmamalı
    def error_source(_):
        raise AssertionError("Çağrılmamalı")
    
    result = fundamentals.get_financials("XU100.IS", source=error_source, cache_dir=tmp_path)
    assert result["available"] is False
    assert "Endeks" in result["message"]

def test_get_financials_calculated_stats(tmp_path):
    # net_margin = 10 / 100 = 0.1
    # roe = 10 / 50 = 0.2
    # debt_to_equity = 20 / 50 = 0.4
    source = FakeSource()
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    stats = result["stats"]
    assert stats["net_margin"] == pytest.approx(0.1)
    assert stats["roe"] == pytest.approx(0.2)
    assert stats["debt_to_equity"] == pytest.approx(0.4)

def test_bist_ratios_come_from_the_lira_tables_not_from_yahoo(tmp_path):
    """G-1191: Yahoo THYAO'nun dolar özkaynağını TL fiyata böler (PD/DD 20,27); tablolar TL: 1000 / 50 = 20, 1000 / 10."""
    info = {"marketCap": 1000.0, "trailingPE": 495.59, "priceToBook": 20.27, "financialCurrency": "TRY",
            "reportedCurrency": "USD"}
    source = FakeSource(info=info, source="İş Yatırım")
    stats = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)["stats"]
    assert stats["pb"] == pytest.approx(20.0) and stats["pe"] == pytest.approx(100.0)
    loss = FakeSource(info=info, source="İş Yatırım", income_annual=table({"Total Revenue": [100.0], "Net Income": [-4.0]}, YEARS[:1]))
    assert fundamentals.get_financials("PGSUS.IS", source=loss, cache_dir=tmp_path)["stats"]["pe"] is None  # zarar: F/K boş
    yahoo = fundamentals.get_financials("AAPL", source=FakeSource(info={**info, "financialCurrency": "USD"}), cache_dir=tmp_path)
    assert yahoo["stats"]["pb"] == 20.27  # kaynak Yahoo iken hazır oran kalır
    unknown = FakeSource(info={**info, "reportedCurrency": None, "priceToBook": 900.0}, source="İş Yatırım")
    assert fundamentals.get_financials("ASELS.IS", source=unknown, cache_dir=tmp_path)["stats"]["pb"] == pytest.approx(20.0)
    lira = FakeSource(info={**info, "reportedCurrency": "TRY"}, source="İş Yatırım")  # TL raporlayan: Yahoo'nun oranı doğru
    assert fundamentals.get_financials("GARAN.IS", source=lira, cache_dir=tmp_path)["stats"]["pb"] == 20.27


def test_bist_price_to_book_uses_the_newest_balance_sheet(tmp_path):
    """G-1497: yıllık görünümde kart 2025 sonu özkaynağını (0,51), grafik son bilançoyu (0,41) kullanıyordu."""
    info = {"marketCap": 1000.0, "priceToBook": 20.27, "financialCurrency": "TRY", "reportedCurrency": "USD"}
    newest = table({"Stockholders Equity": [80.0]}, [max(pd.to_datetime(YEARS)) + pd.DateOffset(months=9)])
    source = FakeSource(info=info, source="İş Yatırım", balance_quarterly=newest)
    result = fundamentals.get_financials("THYAO.IS", source=source, cache_dir=tmp_path)
    assert result["stats"]["pb"] == pytest.approx(1000 / 80) and result["ratios_from_tables"] is True


def test_period_without_any_value_is_not_a_column(tmp_path):
    """G-1497: SAP'de 2021 sütunu bütünüyle boştu."""
    full = fundamentals.get_financials("AAPL", source=FakeSource(), cache_dir=tmp_path / "a")
    empty_year = str(min(pd.to_datetime(YEARS)).year - 1)
    blank = table({"Total Revenue": [None], "Net Income": [None]}, [f"{empty_year}-12-31"])
    source = FakeSource()
    source.data["income_annual"] = pd.concat([blank, source.data["income_annual"]], axis=1)
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path / "b")
    assert empty_year not in result["columns"] and result["columns"] == full["columns"][-len(result["columns"]):]
    rows = [row for name in ("income", "balance", "cashflow") for row in result[name] + result["detail"][name]]
    assert all(len(row["values"]) == len(result["columns"]) for row in rows)
    assert all(len(values) == len(result["columns"]) for values in result["growth"].values() if values)


def test_get_financials_caching_and_expiration(tmp_path):
    source = FakeSource()
    # İlk çağrı
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert source.calls == 1
    
    # İkinci çağrı (önbellekten)
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert source.calls == 1
    
    # Süresi dolmuş çağrı
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path, max_age_days=0)
    assert source.calls == 2

def test_get_financials_missing_table_handling(tmp_path):
    source = FakeSource(income_annual=None)
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    # Tablo kalemleri gelmeli ama değerler None olmalı
    income_rows = result["income"]
    assert len(income_rows) > 0
    assert all(v is None for r in income_rows for v in r["values"])

def test_get_financials_source_error(tmp_path):
    # Bilinen bir sembol kullanıp sadece kaynağın hata vermesini sağlıyoruz.
    def broken_source(_):
        raise ConnectionError("Kaynak hatası")
    with pytest.raises(ConnectionError):
        fundamentals.get_financials("THYAO.IS", source=broken_source, cache_dir=tmp_path)


def test_union_of_table_dates_is_still_limited_to_five_years(tmp_path):
    """Bilanço gelir tablosundan bir yıl eskiyse de en fazla 5 sütun (inceleme, 30.11)."""
    def table(years, rows):
        cols = pd.to_datetime([f"{y}-12-31" for y in years])
        return pd.DataFrame({c: [1.0] * len(rows) for c in cols}, index=rows)

    def source(symbol):
        return {"income_annual": table(range(2021, 2026), ["Total Revenue", "Net Income"]),
                "balance_annual": table(range(2020, 2025), ["Stockholders Equity"]),
                "cashflow_annual": table(range(2021, 2026), ["Free Cash Flow"]),
                "info": None}

    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert result["columns"] == ["2021", "2022", "2023", "2024", "2025"]
    assert result["currency"] == "USD"  # şirket bilgisi boşsa sembol listesindeki para birimi


# ---------- 08.12: BIST tabloları İş Yatırım'dan ----------

TODAY = __import__("datetime").date(2026, 12, 8)


def isyatirim_fake(data_by_group):
    """İş Yatırım cevabını taklit eder: {grup: {(yıl, ay): {kod: değer}}}. Açıklanmamış dönem null döner."""
    calls = []

    def fetch(params):
        calls.append(params)
        periods = data_by_group.get(params["financialGroup"], {})
        if not periods:
            return {"ok": True, "value": []}
        codes = sorted({code for values in periods.values() for code in values})
        rows = []
        for code in codes:
            row = {"itemCode": code, "itemDescTr": code, "itemDescEng": code}
            for i in range(1, 5):
                if f"year{i}" in params:
                    value = periods.get((params[f"year{i}"], params[f"period{i}"]), {}).get(code)
                    row[f"value{i}"] = None if value is None else str(value)
            rows.append(row)
        return {"ok": True, "value": rows}
    fetch.calls = calls
    return fetch


def industrial(scale):
    """Sanayi biçiminde bir dönem (değerler `scale` ile çarpılır). 1BL olduğu için biçim "sanayi" tanınır."""
    return {"3C": 100 * scale, "3D": 40 * scale, "3DA": -10 * scale, "3DB": -5 * scale, "3DC": 0, "4B": 3 * scale,
            "3DF": 22 * scale, "3Z": 12 * scale, "1BL": 500.0, "2A": 100.0, "2B": 150.0, "2O": 240.0, "1AA": 30.0,
            "2AA": 50.0, "2AAG": 1.0, "2BA": 90.0, "2BB": 0.0, "4C": 20 * scale, "4CAI": -8 * scale,
            "4CB": 12 * scale, "2OA": 4.0}


def test_isyatirim_industrial_annual_items():
    """Sanayi biçimi: FAVÖK, toplam yükümlülük, borç ve hisse başı kâr kodlardan hesaplanır; boş yıl atlanır."""
    fetch = isyatirim_fake({"XI_29": {(2023, 12): industrial(1), (2024, 12): industrial(2), (2025, 12): industrial(3)}})
    raw = fundamentals.isyatirim_tables("THYAO", fetch=fetch, today=TODAY)
    assert raw["group"] == "XI_29" and raw["source"] == "İş Yatırım"
    income = raw["income_annual"]
    assert [ts.year for ts in income.columns] == [2023, 2024, 2025]  # 2026 henüz açıklanmadı: sütun yok
    assert income.loc["Total Revenue"].tolist() == [100.0, 200.0, 300.0]
    assert income.loc["EBITDA"].iloc[-1] == (40 - 10 - 5 + 0 + 3) * 3  # brüt kâr − giderler + amortisman
    assert income.loc["Basic EPS"].iloc[-1] == 36 / 4  # net kâr / ödenmiş sermaye
    balance = raw["balance_annual"]
    assert balance.loc["Total Liabilities Net Minority Interest"].iloc[-1] == 250.0
    assert balance.loc["Total Debt"].iloc[-1] == 141.0
    assert raw["cashflow_annual"].loc["Capital Expenditure"].iloc[-1] == -24.0
    assert all(call["exchange"] == "TRY" for call in fetch.calls)


def test_isyatirim_quarters_are_made_discrete():
    """Çeyrek akımları yıl başından birikimli gelir: Ç1 aynen, Ç2 = 6 ay − 3 ay; bilanço kalemleri değişmez."""
    periods = {(2026, 3): industrial(1), (2026, 6): industrial(3), (2026, 9): industrial(6), (2025, 12): industrial(10)}
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    income = raw["income_quarterly"]
    revenue = {f"{ts.year}-{ts.month}": value for ts, value in income.loc["Total Revenue"].items()}
    assert revenue["2026-3"] == 100.0 and revenue["2026-6"] == 200.0 and revenue["2026-9"] == 300.0
    assert "2025-12" not in revenue  # 9 aylık 2025 yok: Ç4 akımları hesaplanamaz (sütun boş kalır)
    assert raw["balance_quarterly"].loc["Total Assets"].tolist() == [500.0] * 4


def test_isyatirim_bank_format_is_used_when_industrial_is_empty():
    bank = {"1Z": 1000.0, "2O": 120.0, "1A": 80.0, "3CE": 60.0, "3CH": 25.0, "3Z": 20.0, "2C": 10.0, "2D": 5.0,
            "2E": 7.0, "2NBA": 3.0, "2OA": 4.0}
    fetch = isyatirim_fake({"XI_29": {}, "UFRS_K": {(2025, 12): bank}})
    raw = fundamentals.isyatirim_tables("GARAN", fetch=fetch, today=TODAY)
    assert raw["group"] == "UFRS_K"
    assert raw["balance_annual"].loc["Total Liabilities Net Minority Interest"].iloc[-1] == 880.0
    assert raw["balance_annual"].loc["Total Debt"].iloc[-1] == 25.0
    assert raw["income_annual"].loc["Total Revenue"].iloc[-1] == 60.0


def test_participation_bank_has_its_own_codes(tmp_path):
    """G-994: ALBRK bankayla aynı grupta, ama kodları başka kalemler. Rakamlar 2025 yıllığı ve 2026 9 ay, milyon TL."""
    year = {"1Z": 470998.7, "1A": 87151.8, "2A": 278038.9, "2AAC": 83864.0, "2AAD": 14021.5, "2AAE": 23384.5,
            "2ABJ": 18624.5, "2NA": 2500.0, "2O": 28680.6, "3A": 66673.7, "3ABH": 35064.4, "3ABK": 14823.0, "3Z": 15017.4}
    half, nine = {"3ABH": 16636.0, "3Z": 3964.0, "1Z": 541713.0}, {"3ABH": 24013.0, "3Z": 5783.0, "1Z": 589015.0}
    fetch = isyatirim_fake({"XI_29": {}, "UFRS_K": {(2025, 12): year, (2026, 6): half, (2026, 9): nine}})
    raw = fundamentals.isyatirim_tables("ALBRK", fetch=fetch, today=TODAY)
    balance, income = raw["balance_annual"].iloc[:, -1], raw["income_annual"].iloc[:, -1]
    assert balance["Total Assets"] == 470998.7 and balance["Stockholders Equity"] == 28680.6
    assert balance["Total Liabilities Net Minority Interest"] == pytest.approx(442318.1)
    assert balance["Total Debt"] == pytest.approx(139894.5)
    assert balance["Ordinary Shares Number"] == 2500.0
    assert (income["Total Revenue"], income["Operating Income"], income["Net Income"]) == (35064.4, 14823.0, 15017.4)
    assert income["Basic EPS"] == pytest.approx(6.007, abs=0.001)
    assert raw["income_quarterly"].loc["Total Revenue"].iloc[-1] == pytest.approx(7377.0)  # 3. çeyrek = 9 ay − 6 ay
    detail = raw["detail_balance_annual"].iloc[:, -1]
    assert detail["Toplanan fonlar"] == 278038.9 and detail["Ödenmiş sermaye"] == 2500.0
    assert "Mevduat" not in detail.index


def test_insurer_share_count_comes_from_nominal_capital():
    """G-1174: sigorta biçiminde ödenmiş sermaye "2MEB" kodunda (TURSG 2025 yıllığı ve 2026 9 ay, TL)."""
    year = {"1Z": 170.0e9, "1A": 16.0e9, "2I": 116.0e9, "2MDZ": 1.8e9, "2MEB": 10.0e9, "2O": 51.6e9, "3A": 80.0e9, "3K": 9.0e9,
            "3Z": 19.4e9}
    nine = {"1Z": 182.7e9, "2MEB": 20.0e9, "2O": 55.8e9, "3A": 70.0e9, "3K": 6.0e9, "3Z": 8.0e9}
    fetch = isyatirim_fake({"XI_29": {}, "UFRS_K": {}, "UFRS": {(2025, 12): year, (2026, 9): nine}})
    raw = fundamentals.isyatirim_tables("TURSG", fetch=fetch, today=TODAY)
    assert raw["balance_annual"].iloc[:, -1]["Ordinary Shares Number"] == 10.0e9
    assert raw["balance_quarterly"].loc["Ordinary Shares Number"].iloc[-1] == 20.0e9
    assert raw["income_annual"].iloc[:, -1]["Basic EPS"] == pytest.approx(1.94)


def test_isyatirim_unknown_company():
    with pytest.raises(LookupError):
        fundamentals.isyatirim_tables("YOKBOYLE", fetch=isyatirim_fake({}), today=TODAY)


def test_bist_financials_use_isyatirim_and_fall_back_to_yahoo(tmp_path, monkeypatch):
    """Kaynak verilmezse BIST hissesi İş Yatırım'dan gelir; İş Yatırım okunamazsa Yahoo'ya düşülür."""
    real = fundamentals.isyatirim_tables
    fetch = isyatirim_fake({"XI_29": {(2025, 12): industrial(1)}})
    monkeypatch.setattr(fundamentals, "isyatirim_tables", lambda company: real(company, fetch=fetch, today=TODAY))
    yahoo = FakeSource()
    monkeypatch.setattr(fundamentals, "_yfinance_source", yahoo)
    result = fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    assert result["source"] == "İş Yatırım" and result["currency"] == "TRY"
    assert result["columns"] == ["2025"]
    assert next(r for r in result["income"] if r["key"] == "revenue")["values"] == [100.0]
    assert yahoo.calls == 0  # piyasa oranları yfinance.Ticker ile alınır; tablolar Yahoo'dan alınmaz

    def broken(company):
        raise OSError("bağlantı yok")
    monkeypatch.setattr(fundamentals, "isyatirim_tables", broken)
    result = fundamentals.get_financials("GARAN.IS", cache_dir=tmp_path)
    assert result["source"] == "Yahoo" and yahoo.calls == 1
    us = fundamentals.get_financials("AAPL", cache_dir=tmp_path)  # BIST dışı hisse doğrudan Yahoo
    assert us["source"] == "Yahoo" and yahoo.calls == 2


def test_isyatirim_group_with_newest_year_wins():
    """AKGRT gibi: konsolide tablo 2023'te kalmış, solo tablo güncel → solo seçilir (08.12 gerçek veride görüldü)."""
    old = {"1Z": 100.0, "2O": 10.0, "3K": 1.0, "3Z": 1.0, "1A": 5.0}
    fetch = isyatirim_fake({"UFRS_K": {(2023, 12): old}, "UFRS": {(2023, 12): old, (2025, 12): {**old, "3Z": 7.0}}})
    raw = fundamentals.isyatirim_tables("AKGRT", fetch=fetch, today=TODAY)
    assert raw["group"] == "UFRS"
    assert raw["income_annual"].loc["Net Income"].iloc[-1] == 7.0


def test_isyatirim_requests_always_ask_four_periods():
    fetch = isyatirim_fake({"XI_29": {(2025, 12): industrial(1)}})
    fundamentals.isyatirim_tables("THYAO", fetch=fetch, today=TODAY)
    assert all("year4" in call and "period4" in call for call in fetch.calls)


def test_isyatirim_real_thyao_numbers():
    """08.12.2026'da İş Yatırım'dan okunan THYAO değerleri (TL). 2025 yıllık ve 2025 çeyrekleri."""
    annual = {(2025, 12): {"3C": 1187816196737, "3D": 193387862297, "3DA": -88577260070, "3DB": -25825658597,
                           "3DC": 0, "4B": 117706027115, "3DF": 112045864239, "3Z": 146952895515,
                           "1BL": 2482297808574, "2A": 549576578894, "2B": 799873133479, "2O": 1132805828348,
                           "2OA": 1380000000, "2AA": 201935914117, "2AAG": 1243172, "2BA": 748162144021, "2BB": 0}}
    quarters = {(2025, 3): {"3C": 176712000000, "3Z": -1818000000, "1BL": 1534946000000, "2OA": 1380000000},
                (2025, 6): {"3C": 408036000000, "3Z": 25013000000, "1BL": 1652589000000, "2OA": 1380000000}}
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": {**annual, **quarters}}), today=TODAY)
    income = raw["income_annual"]
    assert income.loc["Total Revenue", pd.Timestamp("2025-12-31")] == 1187816196737
    # FAVÖK: 193.39 − 88.58 − 25.83 + 117.71 = 196.69 milyar TL
    assert round(income.loc["EBITDA", pd.Timestamp("2025-12-31")] / 1e9, 2) == 196.69
    assert round(income.loc["Basic EPS", pd.Timestamp("2025-12-31")], 2) == 106.49  # 146.95 milyar / 1.38 milyar pay
    balance = raw["balance_annual"]
    assert round(balance.loc["Total Debt", pd.Timestamp("2025-12-31")] / 1e9, 1) == 950.1
    q = raw["income_quarterly"]
    assert q.loc["Total Revenue", pd.Timestamp("2025-06-30")] == 408036000000 - 176712000000  # Ç2 = 6 ay − 3 ay
    assert q.loc["Net Income", pd.Timestamp("2025-06-30")] == 25013000000 + 1818000000


def test_cache_from_before_source_field_is_refreshed(tmp_path):
    """08.12 öncesi önbellek (kaynak alanı yok, BIST için eski Yahoo tablosu) beklemeden yenilenir."""
    (tmp_path / "AAPL_annual.json").write_text('{"symbol": "AAPL", "columns": ["2022"]}', encoding="utf-8")
    source = FakeSource()
    result = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert source.calls == 1 and result["source"] == "Yahoo"
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert source.calls == 1  # yeni kayıt önbellekten


# ---------- G-203: ek oranlar, son 4 çeyrek (TTM) ve büyüme ----------

QUARTERS = ["2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30"]


def full_source(**overrides):
    """Yıllık 2023–2024 ve 5 art arda çeyrek; FAVÖK ve nakit dahil bütün kalemler."""
    data = {
        "income_annual": table({
            "Total Revenue": [200.0, 160.0], "Gross Profit": [80.0, 60.0], "EBITDA": [50.0, 40.0],
            "Operating Income": [40.0, 30.0], "Net Income": [30.0, 20.0]}, YEARS[:2]),
        "balance_annual": table({
            "Stockholders Equity": [150.0, 120.0], "Total Debt": [60.0, 50.0],
            "Cash And Cash Equivalents": [20.0, 25.0]}, YEARS[:2]),
        "cashflow_annual": table({"Free Cash Flow": [25.0, 15.0]}, YEARS[:2]),
        "income_quarterly": table({
            "Total Revenue": [40.0, 50.0, 55.0, 60.0, 65.0], "Gross Profit": [16.0, 20.0, 22.0, 24.0, 26.0],
            "EBITDA": [10.0, 12.0, 13.0, 14.0, 15.0], "Operating Income": [8.0, 10.0, 11.0, 12.0, 13.0],
            "Net Income": [5.0, 7.0, 8.0, 9.0, 10.0]}, QUARTERS),
        "balance_quarterly": table({
            "Stockholders Equity": [130.0, 150.0, 155.0, 160.0, 170.0], "Total Debt": [55.0, 60.0, 62.0, 64.0, 68.0],
            "Cash And Cash Equivalents": [22.0, 20.0, 18.0, 19.0, 14.0]}, QUARTERS),
        "cashflow_quarterly": table({"Free Cash Flow": [4.0, 6.0, 7.0, 8.0, 9.0]}, QUARTERS),
        "info": {"marketCap": 500.0, "financialCurrency": "USD"},
    }
    data.update(overrides)
    return lambda symbol: data


def test_annual_extra_ratios_and_growth(tmp_path):
    stats = fundamentals.get_financials("AAPL", source=full_source(), cache_dir=tmp_path)["stats"]
    assert stats["gross_margin"] == pytest.approx(80 / 200)
    assert stats["ebitda_margin"] == pytest.approx(50 / 200)
    assert stats["operating_margin"] == pytest.approx(40 / 200)
    assert stats["net_margin"] == pytest.approx(30 / 200)
    assert stats["roe"] == pytest.approx(30 / 150)
    assert stats["net_debt_to_ebitda"] == pytest.approx((60 - 20) / 50)
    assert stats["fcf_yield"] == pytest.approx(25 / 500)
    assert stats["ev_to_ebitda"] == pytest.approx((500 + 60 - 20) / 50)
    assert stats["revenue_growth"] == pytest.approx(200 / 160 - 1)
    assert stats["net_income_growth"] == pytest.approx(30 / 20 - 1)
    # Kaynak F/K vermezse piyasa değeri / net kâr.
    assert stats["pe"] == pytest.approx(500 / 30)


def test_stats_basis_names_the_period_and_growth_series_per_column(tmp_path):
    annual = fundamentals.get_financials("AAPL", source=full_source(), cache_dir=tmp_path)
    assert annual["stats_basis"] == {"kind": "annual", "from": "2024", "to": "2024"}
    assert annual["columns"] == ["2023", "2024"]
    assert annual["growth"]["revenue"] == [None, pytest.approx(0.25)]
    quarterly = fundamentals.get_financials("AAPL", period="quarterly", source=full_source(), cache_dir=tmp_path)
    assert quarterly["stats_basis"] == {"kind": "ttm", "from": "2024 Ç4", "to": "2025 Ç3"}
    # Çeyreklikte geçen yılın aynı çeyreğiyle: sadece 2025 Ç3'ün karşılığı (2024 Ç3) var.
    assert quarterly["growth"]["net_income"] == [None, None, None, None, pytest.approx(1.0)]


def test_quarterly_ratios_use_the_last_four_quarters(tmp_path):
    stats = fundamentals.get_financials("AAPL", period="quarterly", source=full_source(),
                                        cache_dir=tmp_path)["stats"]
    revenue, net, ebitda, fcf = 50 + 55 + 60 + 65, 7 + 8 + 9 + 10, 12 + 13 + 14 + 15, 6 + 7 + 8 + 9
    assert stats["net_margin"] == pytest.approx(net / revenue)
    assert stats["gross_margin"] == pytest.approx((20 + 22 + 24 + 26) / revenue)
    assert stats["roe"] == pytest.approx(net / 170)  # bilanço: son çeyrek
    assert stats["debt_to_equity"] == pytest.approx(68 / 170)
    assert stats["net_debt_to_ebitda"] == pytest.approx((68 - 14) / ebitda)
    assert stats["fcf_yield"] == pytest.approx(fcf / 500)
    assert stats["pe"] == pytest.approx(500 / net)
    # Büyüme: son çeyrek, geçen yılın aynı çeyreğine göre (2025 Ç3 / 2024 Ç3).
    assert stats["revenue_growth"] == pytest.approx(65 / 40 - 1)
    assert stats["net_income_growth"] == pytest.approx(10 / 5 - 1)


def test_quarterly_ratios_need_four_consecutive_quarters(tmp_path):
    """Arada eksik çeyrek varsa son 4 çeyrek toplamı yapılmaz: oranlar boş, dayanak yok."""
    gap = ["2024-06-30", "2025-03-31", "2025-06-30", "2025-09-30"]
    source = full_source(
        income_quarterly=table({"Total Revenue": [1.0, 2.0, 3.0, 4.0], "Net Income": [1.0, 1.0, 1.0, 1.0]}, gap),
        balance_quarterly=table({"Stockholders Equity": [9.0, 9.0, 9.0, 9.0]}, gap),
        cashflow_quarterly=table({"Free Cash Flow": [1.0, 1.0, 1.0, 1.0]}, gap))
    result = fundamentals.get_financials("AAPL", period="quarterly", source=source, cache_dir=tmp_path)
    assert result["stats"]["net_margin"] is None
    assert result["stats"]["roe"] is None
    assert result["stats_basis"] is None
    # Piyasa oranları (kaynaktan gelen) yine görünür.
    assert result["stats"]["market_cap"] == 500.0


def test_growth_from_a_loss_is_not_a_percentage(tmp_path):
    """Zarardan kâra geçişte yüzde değişim anlamsız: boş kalır."""
    income = table({"Total Revenue": [200.0, 160.0], "Net Income": [30.0, -10.0]}, YEARS[:2])
    stats = fundamentals.get_financials("AAPL", source=full_source(income_annual=income), cache_dir=tmp_path)["stats"]
    assert stats["net_income_growth"] is None
    assert stats["revenue_growth"] == pytest.approx(0.25)


def test_negative_ebitda_gives_no_multiple(tmp_path):
    income = table({"Total Revenue": [200.0, 160.0], "EBITDA": [-5.0, 4.0], "Net Income": [-8.0, 2.0]}, YEARS[:2])
    stats = fundamentals.get_financials("AAPL", source=full_source(income_annual=income), cache_dir=tmp_path)["stats"]
    assert stats["ev_to_ebitda"] is None
    assert stats["net_debt_to_ebitda"] is None
    assert stats["pe"] is None  # zararda F/K yok
    assert stats["ebitda_margin"] == pytest.approx(-5 / 200)


def test_cache_without_new_fields_is_refreshed(tmp_path):
    import json
    (tmp_path / "AAPL_annual.json").write_text(json.dumps({"symbol": "AAPL", "source": "Yahoo", "stats": {}}),
                                               encoding="utf-8")
    result = fundamentals.get_financials("AAPL", source=full_source(), cache_dir=tmp_path)
    assert "growth" in result


# ---------- G-204: benzer şirketlerle karşılaştırma ----------

def symbols_csv(tmp_path, rows):
    path = tmp_path / "semboller.csv"
    lines = ["symbol,name,group,exchange,currency,asset_class,sector,indices,timezone"]
    lines += [f"{s},{n},{g},X,{c},{a},{sec},,UTC" for s, n, g, c, a, sec in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


PEER_ROWS = [
    ("AAA", "A Şirketi", "nasdaq", "USD", "hisse", "Yazılım"),
    ("BBB", "B Şirketi", "nyse", "USD", "hisse", "Yazılım"),  # ABD: NASDAQ ve NYSE tek pazar
    ("CCC", "C Şirketi", "nasdaq", "USD", "hisse", "Banka"),  # başka sektör
    ("DDD.IS", "D", "bist", "TRY", "hisse", "Yazılım"),  # başka pazar
    ("EEE", "E Şirketi", "nasdaq", "USD", "hisse", "Yazılım"),
    ("FFF", "F Endeksi", "nasdaq", "USD", "endeks", "Yazılım"),  # hisse değil
    ("MSFT", "Microsoft", "nasdaq", "USD", "hisse", "Bulut"),  # elle eklenecek
]


def test_peer_symbols_are_same_market_and_sector(tmp_path):
    path = symbols_csv(tmp_path, PEER_ROWS)
    assert fundamentals.peer_symbols("AAA", symbols_path=path) == ["BBB", "EEE"]
    assert fundamentals.peer_symbols("DDD.IS", symbols_path=path) == []
    assert fundamentals.peer_symbols("AAA", limit=1, symbols_path=path) == ["BBB"]


def scaled_source(scales):
    """Her şirkette `full_source` değerleri `scales[sembol]` ile çarpılır; listede yoksa hata."""
    def source(symbol):
        if symbol not in scales:
            raise ConnectionError(f"{symbol}: kaynak hatası")
        data = full_source()(symbol)
        k = scales[symbol]
        out = {key: (value * k if isinstance(value, pd.DataFrame) else value) for key, value in data.items()}
        out["info"] = {"marketCap": 500.0 * k, "financialCurrency": "USD"}
        return out
    return source


def test_compare_financials_rows_median_and_failures(tmp_path):
    path = symbols_csv(tmp_path, PEER_ROWS)
    source = scaled_source({"AAA": 1.0, "BBB": 2.0, "MSFT": 3.0})  # EEE okunamıyor
    result = fundamentals.compare_financials("AAA", extra=["MSFT", "AAA", "CCC"], source=source,
                                             cache_dir=tmp_path / "c", symbols_path=path)
    assert result["sector"] == "Yazılım"
    # Önce şirketin kendisi, sonra sektör benzerleri, sonra eklenenler; tekrar yok.
    assert [row["symbol"] for row in result["rows"]] == ["AAA", "BBB", "MSFT"]
    assert result["rows"][0]["selected"] is True and result["rows"][1]["selected"] is False
    assert result["rows"][1]["name"] == "B Şirketi"
    assert [f["symbol"] for f in result["failed"]] == ["EEE", "CCC"]
    # Ölçek oranları değiştirmez; piyasa değeri değişir. Ortanca şirketin kendisi hariç benzerlerden.
    assert result["rows"][1]["stats"]["net_margin"] == pytest.approx(30 / 200)
    assert result["median"]["market_cap"] == pytest.approx((1000 + 1500) / 2)
    assert result["median"]["net_margin"] == pytest.approx(30 / 200)


def test_compare_financials_skips_non_stocks_and_unknown_symbols(tmp_path):
    path = symbols_csv(tmp_path, PEER_ROWS)
    source = scaled_source({"AAA": 1.0, "BBB": 1.0, "EEE": 1.0})
    result = fundamentals.compare_financials("AAA", extra=["FFF", "YOKBU"], source=source,
                                             cache_dir=tmp_path / "c", symbols_path=path)
    assert [row["symbol"] for row in result["rows"]] == ["AAA", "BBB", "EEE"]
    assert {f["symbol"] for f in result["failed"]} == {"FFF", "YOKBU"}


def test_compare_financials_for_non_stock_is_unavailable(tmp_path):
    path = symbols_csv(tmp_path, PEER_ROWS)
    result = fundamentals.compare_financials("FFF", source=scaled_source({}), cache_dir=tmp_path,
                                             symbols_path=path)
    assert result["available"] is False


def test_median_ignores_missing_values():
    rows = [{"stats": {"pe": 10.0}}, {"stats": {"pe": None}}, {"stats": {"pe": 20.0}}, {"stats": {"pe": 40.0}}]
    assert fundamentals.median_stats(rows)["pe"] == 20.0
    assert fundamentals.median_stats([])["pe"] is None


def test_compare_financials_fails_when_the_company_itself_fails(tmp_path):
    path = symbols_csv(tmp_path, PEER_ROWS)
    with pytest.raises(LookupError, match="AAA"):
        fundamentals.compare_financials("AAA", source=scaled_source({"BBB": 1.0}), cache_dir=tmp_path,
                                        symbols_path=path)


# ---------- G-284: nokta-zamanlı geçmiş için uzun dönem ve pay sayısı ----------

def test_isyatirim_longer_history_and_shares_row():
    """İstenen yıl sayısı kadar geriye gidilir; ödenmiş sermaye bilançoda pay sayısı satırı olarak gelir."""
    periods = {(2014, 12): industrial(1), (2025, 12): industrial(2)}
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY,
                                        annual_years=15, quarter_years=1)
    years = [ts.year for ts in raw["income_annual"].columns]
    assert years == [2014, 2025]
    assert raw["balance_annual"].loc[fundamentals.SHARES_ROW].tolist() == [4.0, 4.0]
    default = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    assert [ts.year for ts in default["income_annual"].columns] == [2025]  # varsayılan 8 yıl: 2014 yok


# ---------- G-360: Finansallar sekmesi hızlı açılır ----------

import threading
import time


@pytest.fixture(autouse=True)
def isyatirim_breaker_reset(monkeypatch):
    """İş Yatırım'ın "cevap vermiyor" hafızası testler arasında taşınmasın."""
    monkeypatch.setattr(fundamentals, "_isyatirim_down_until", 0.0)


def test_isyatirim_requests_run_in_parallel():
    """11.12 ölçüm: İş Yatırım isteği başına ~10 sn. 7 istek sırayla ~70 sn sürüyordu; aynı anda gönderilir."""
    slow = isyatirim_fake({"XI_29": {(2025, 12): industrial(1), (2025, 9): industrial(1)}})
    active, peak, lock = [0], [0], threading.Lock()

    def fetch(params):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.3)
        with lock:
            active[0] -= 1
        return slow(params)

    start = time.monotonic()
    raw = fundamentals.isyatirim_tables("THYAO", fetch=fetch, today=TODAY)
    elapsed = time.monotonic() - start
    assert len(slow.calls) == 7  # 3 biçim yoklaması + 1 eski yıllık + 3 çeyreklik
    assert peak[0] >= 3
    assert elapsed < 1.0  # sırayla 7 × 0,3 = 2,1 sn
    assert raw["group"] == "XI_29" and not raw["income_quarterly"].empty


def test_isyatirim_parallel_requests_for_a_bank_use_the_bank_group():
    """Tahminle istenen sanayi çeyrekleri boş döner; banka biçimi seçilince kendi istekleri kullanılır."""
    bank = {"1Z": 1000.0, "2O": 120.0, "1A": 80.0, "3CE": 60.0, "3CH": 25.0, "3Z": 20.0, "2OA": 4.0}
    fetch = isyatirim_fake({"XI_29": {}, "UFRS_K": {(2025, 12): bank, (2026, 3): bank}})
    raw = fundamentals.isyatirim_tables("GARAN", fetch=fetch, today=TODAY)
    assert raw["group"] == "UFRS_K"
    assert raw["balance_quarterly"].loc["Total Assets"].iloc[-1] == 1000.0


def test_one_download_serves_both_periods(tmp_path):
    """Yıllık açılınca çeyreklik de aynı indirmeden önbelleğe yazılır: Çeyreklik düğmesi beklemez."""
    calls = []
    data = full_source()

    def source(symbol):
        calls.append(symbol)
        return data(symbol)

    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    quarterly = fundamentals.get_financials("AAPL", period="quarterly", source=source, cache_dir=tmp_path)
    assert len(calls) == 1
    assert quarterly["stats_basis"] == {"kind": "ttm", "from": "2024 Ç4", "to": "2025 Ç3"}


def test_same_company_at_once_is_downloaded_once(tmp_path):
    """Sekme ve karşılaştırma aynı şirketi aynı anda isterse tek indirme yapılır."""
    calls = []
    data = full_source()

    def source(symbol):
        calls.append(symbol)
        time.sleep(0.3)
        return data(symbol)

    threads = [threading.Thread(target=fundamentals.get_financials, args=("AAPL",),
                                kwargs={"source": source, "cache_dir": tmp_path}) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls) == 1


def test_old_cache_is_shown_at_once_and_refreshed_in_background(tmp_path):
    """Süresi geçmiş kayıt beklemeden döner (`stale`); yenisi arka planda indirilip önbelleğe yazılır."""
    import os
    fundamentals.get_financials("AAPL", source=full_source(), cache_dir=tmp_path)
    path = tmp_path / "AAPL_annual.json"
    old = time.time() - 30 * 86400
    os.utime(path, (old, old))
    release = threading.Event()
    newer = full_source(info={"marketCap": 999.0, "financialCurrency": "USD"})

    def slow(symbol):
        release.wait(5)
        return newer(symbol)

    start = time.monotonic()
    result = fundamentals.get_financials("AAPL", source=slow, cache_dir=tmp_path, stale_ok=True)
    assert time.monotonic() - start < 1.0
    assert result["stale"] is True and result["stats"]["market_cap"] == 500.0
    release.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and path.stat().st_mtime <= old:
        time.sleep(0.05)
    fresh = fundamentals.get_financials("AAPL", source=slow, cache_dir=tmp_path, stale_ok=True)
    assert fresh["stats"]["market_cap"] == 999.0 and "stale" not in fresh


def test_isyatirim_not_answering_is_remembered(tmp_path, monkeypatch):
    """İş Yatırım zaman aşımına düşerse Yahoo'ya geçilir ve 10 dk boyunca başka şirkette de beklenmez."""
    tries = []

    def timeout(company):
        tries.append(company)
        raise TimeoutError("timed out")
    monkeypatch.setattr(fundamentals, "isyatirim_tables", timeout)
    monkeypatch.setattr(fundamentals, "_yfinance_source", FakeSource())
    assert fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)["source"] == "Yahoo"
    assert fundamentals.get_financials("GARAN.IS", cache_dir=tmp_path)["source"] == "Yahoo"
    assert tries == ["THYAO"]
    monkeypatch.setattr(fundamentals, "_isyatirim_down_until", 0.0)  # süre doldu: yeniden denenir
    fundamentals.get_financials("AKBNK.IS", cache_dir=tmp_path)
    assert tries == ["THYAO", "AKBNK"]


def test_bist_yahoo_fallback_is_kept_only_one_day(tmp_path, monkeypatch):
    """İş Yatırım'a ulaşılamadığında Yahoo'dan gelen BIST tablosu 1 gün saklanır (7 değil): ertesi gün yeniden denenir."""
    import os
    monkeypatch.setattr(fundamentals, "isyatirim_tables", lambda company: (_ for _ in ()).throw(OSError("yok")))
    yahoo = FakeSource()
    monkeypatch.setattr(fundamentals, "_yfinance_source", yahoo)
    fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    two_days = time.time() - 2 * 86400
    os.utime(tmp_path / "THYAO.IS_annual.json", (two_days, two_days))
    monkeypatch.setattr(fundamentals, "_isyatirim_down_until", 0.0)
    fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    assert yahoo.calls == 2

def test_isyatirim_current_items_hidden_rows_for_point_in_time():
    """G-371: dönen varlık (1A) ve kısa vadeli yükümlülük (2A) bilançoya gizli satır olarak gelir; ekran kalemleri aynı."""
    period = dict(industrial(1), **{"1A": 180.0})
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": {(2025, 12): period}}), today=TODAY)
    balance = raw["balance_annual"]
    assert balance.loc["Current Assets"].tolist() == [180.0]
    assert balance.loc["Current Liabilities"].tolist() == [100.0]
    assert "current_assets" not in fundamentals.YAHOO_NAMES  # Finansallar sekmesinde satır yok

# ---------- G-375: İş Yatırım istek sınırı ve hata ayrımı (11.12 inceleme) ----------

def test_http_error_does_not_pause_isyatirim(tmp_path, monkeypatch):
    """404/429/500 sitenin cevap verdiğini gösterir: sadece o şirket Yahoo'ya düşer, sonraki şirket denenir."""
    import urllib.error
    tries = []

    def http_error(company):
        tries.append(company)
        raise urllib.error.HTTPError("u", 500, "sunucu hatası", {}, None)
    monkeypatch.setattr(fundamentals, "isyatirim_tables", http_error)
    monkeypatch.setattr(fundamentals, "_yfinance_source", FakeSource())
    assert fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)["source"] == "Yahoo"
    fundamentals.get_financials("GARAN.IS", cache_dir=tmp_path)
    assert tries == ["THYAO", "GARAN"] and not fundamentals.isyatirim_paused()
    fundamentals.isyatirim_failed(urllib.error.URLError("bağlantı yok"))
    assert fundamentals.isyatirim_paused()


def test_fallback_does_not_wait_for_yahoo_info(monkeypatch):
    """İş Yatırım düşünce Yahoo yolu hemen başlar; paralel şirket bilgisi isteği beklenmez."""
    release = threading.Event()

    def slow_info(symbol):
        release.wait(5)
        return {}
    monkeypatch.setattr(fundamentals, "_yahoo_info", slow_info)
    monkeypatch.setattr(fundamentals, "isyatirim_tables", lambda company: (_ for _ in ()).throw(LookupError("yok")))
    monkeypatch.setattr(fundamentals, "_yfinance_source", FakeSource())
    start = time.monotonic()
    assert fundamentals._bist_source("THYAO.IS")["source"] == "Yahoo"
    release.set()
    assert time.monotonic() - start < 2.0


def test_isyatirim_requests_capped_across_program(monkeypatch):
    """Aynı anda en çok ISYATIRIM_SLOTS istek: üç şirket birden açılsa da site boğulmaz."""
    active, peak, lock = [0], [0], threading.Lock()

    class Answer:
        def __enter__(self):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            return self

        def __exit__(self, *args):
            with lock:
                active[0] -= 1
            return False

        def read(self):
            return b'{"ok": true, "value": []}'
    monkeypatch.setattr(fundamentals.urllib.request, "urlopen", lambda request, timeout: Answer())
    threads = [threading.Thread(target=fundamentals._isyatirim_fetch, args=({"companyCode": str(i)},))
               for i in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert 1 < peak[0] <= fundamentals.ISYATIRIM_SLOTS


def test_background_refresh_once_per_company(tmp_path):
    """Yıllık ve çeyreklik aynı anda eskimişse şirket arka planda bir kez indirilir (iki dönem tek indirmede yazılır)."""
    import os
    fundamentals.get_financials("AAPL", source=full_source(), cache_dir=tmp_path)
    old = time.time() - 30 * 86400
    for name in ("annual", "quarterly"):
        os.utime(tmp_path / f"AAPL_{name}.json", (old, old))
    calls, release = [], threading.Event()

    def slow(symbol):
        calls.append(symbol)
        release.wait(5)
        return full_source()(symbol)
    fundamentals.get_financials("AAPL", source=slow, cache_dir=tmp_path, stale_ok=True)
    fundamentals.get_financials("AAPL", period="quarterly", source=slow, cache_dir=tmp_path, stale_ok=True)
    release.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and (tmp_path / "AAPL_annual.json").stat().st_mtime <= old:
        time.sleep(0.05)
    time.sleep(0.2)
    assert calls == ["AAPL"]


def test_point_in_time_load_honours_pause(tmp_path, monkeypatch):
    """Nokta-zamanlı yükleme de site cevap vermezken her hissede beklemez ve hatayı hatırlar."""
    from vela.data import fundamentals_pit as pit
    tries = []

    def timeout(company, **kwargs):
        tries.append(company)
        raise TimeoutError("timed out")
    monkeypatch.setattr(fundamentals, "isyatirim_tables", timeout)
    monkeypatch.setattr(fundamentals, "_yfinance_source", lambda symbol: {"source": "Yahoo"})
    pit._default_source("THYAO.IS", True)
    pit._default_source("GARAN.IS", True)
    assert tries == ["THYAO"] and fundamentals.isyatirim_paused()

def test_isyatirim_retained_earnings_hidden_row():
    """G-372: birikmiş kâr = geçmiş yıllar kârı (2OCE) + dönem kârı (2OCF), gizli bilanço satırı."""
    period = dict(industrial(1), **{"2OCE": 30.0, "2OCF": 12.0})
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": {(2025, 12): period}}), today=TODAY)
    assert raw["balance_annual"].loc["Retained Earnings"].tolist() == [42.0]


# ---------- G-287: Finansallar sekmesinde bütün geçmiş, ABD'de SEC ----------

def test_full_history_shows_every_period_default_stays_five(tmp_path):
    years = [f"{year}-12-31" for year in range(2024, 2012, -1)]  # 12 yıl
    source = FakeSource(income_annual=table({"Total Revenue": [float(i) for i in range(12)]}, years))
    full = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path, full_history=True)
    short = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert len(short["columns"]) == 5 and full["columns"][0] == "2013" and len(full["columns"]) == 12
    assert source.calls == 1  # "Tüm geçmiş" indirmesi varsayılan görünümü de yazar


def test_us_source_prefers_sec_and_falls_back_to_yahoo(monkeypatch):
    from vela.data import sec_financials
    yahoo = FakeSource()
    monkeypatch.setattr(fundamentals, "_yfinance_source", yahoo)
    monkeypatch.setattr(fundamentals, "_yahoo_info", lambda symbol: {"marketCap": 5.0})
    monkeypatch.setattr(sec_financials, "available", lambda: True)
    monkeypatch.setattr(sec_financials, "tables", lambda symbol: {"source": "SEC"})
    raw = fundamentals._us_source("AAPL")
    assert raw["source"] == "SEC" and raw["info"]["marketCap"] == 5.0 and yahoo.calls == 0
    monkeypatch.setattr(sec_financials, "tables", lambda symbol: (_ for _ in ()).throw(OSError("403")))
    fundamentals._us_source("AAPL")
    monkeypatch.setattr(sec_financials, "available", lambda: False)
    fundamentals._us_source("AAPL")
    assert yahoo.calls == 2
    assert fundamentals._default_fetch("AAPL") is fundamentals._us_source
    assert fundamentals._default_fetch("THYAO.IS") is fundamentals._bist_source


# ---------- G-950: enflasyon muhasebesi kullanmayan şirketin büyütülmüş yıllığı ----------

def cash_period(scale, opening, closing, factor=1.0):
    """Nakit akışında dönem başı/sonu nakdi olan dönem; `factor`: İş Yatırım'ın yıllığı büyüttüğü katsayı."""
    values = {**industrial(scale), "4CBK": opening, "4CBL": closing}
    return {code: value if code == "2OA" else value * factor for code, value in values.items()}


def thy_like(factor_2025=1.25, factor_2024=1.3):
    """Dönem başı nakdi yıl içinde sabit (dolar bilançolu, THYAO gibi); 2024 ve 2025 yıllıkları büyütülmüş."""
    return {
        (2023, 12): cash_period(8, 60.0, 80.0),
        (2024, 3): cash_period(1, 80.0, 81.0), (2024, 6): cash_period(3, 80.0, 82.0),
        (2024, 9): cash_period(6, 80.0, 83.0), (2024, 12): cash_period(10, 80.0, 90.0, factor_2024),
        (2025, 3): cash_period(1, 90.0, 91.0), (2025, 6): cash_period(3, 90.0, 92.0),
        (2025, 9): cash_period(6, 90.0, 93.0), (2025, 12): cash_period(10, 90.0, 100.0, factor_2025),
        (2026, 3): cash_period(2, 100.0, 101.0), (2026, 6): cash_period(4, 100.0, 102.0),
    }


def test_isyatirim_scaled_annual_of_unadjusted_company_is_undone():
    """Yıllık katsayısı geri alınır: yıl, Ç4 ve bilanço şirketin açıkladığı rakam; ödenmiş sermaye değişmez."""
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": thy_like()}), today=TODAY)
    annual, quarterly = raw["income_annual"], raw["income_quarterly"]
    revenue = annual.loc["Total Revenue"]
    assert [round(v, 6) for v in revenue] == [800.0, 1000.0, 1000.0]  # 2023 büyütülmemişti, aynı kalır
    for year in (2024, 2025):
        end = pd.Timestamp(year, 12, 31)
        assert quarterly.loc["Total Revenue", end] == pytest.approx(400.0)  # 1000 − 600
        assert raw["balance_quarterly"].loc["Stockholders Equity", end] == pytest.approx(240.0)
        assert raw["balance_annual"].loc[fundamentals.SHARES_ROW, end] == 4.0
        assert raw["detail_income_annual"][end].dropna().abs().max() == pytest.approx(1000.0)


def test_isyatirim_scale_when_next_year_is_not_out_or_quarters_are_missing():
    """Sonraki yılın çeyreği yoksa katsayı yıl içindeki dönem başı nakitten; çeyreği olmayan eski yılda zincirden."""
    periods = {p: v for p, v in thy_like().items() if p[0] < 2026 and p not in {(2024, 3), (2024, 6), (2024, 9)}}
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    assert [round(v, 6) for v in raw["income_annual"].loc["Total Revenue"]] == [800.0, 1000.0, 1000.0]


def test_isyatirim_restated_company_is_left_alone():
    """Enflasyon muhasebesi kullanan şirkette dönem başı nakit her çeyrek büyür: rakamlara dokunulmaz (BIMAS gibi)."""
    periods = {(2025, 3): cash_period(1, 100.0, 90.0), (2025, 6): cash_period(3, 107.0, 95.0),
               (2025, 9): cash_period(6, 113.0, 97.0), (2025, 12): cash_period(10, 113.0, 124.0),
               (2026, 3): cash_period(1, 110.0, 99.0), (2026, 6): cash_period(3, 117.7, 99.0)}
    raw = fundamentals.isyatirim_tables("BIMAS", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    assert raw["income_annual"].loc["Total Revenue"].tolist() == [1000.0]


def test_isyatirim_single_interim_is_not_enough_to_decide():
    """Yılda tek ara dönem varsa şirketin yöntemi anlaşılamaz: rakam değişmez."""
    periods = {(2025, 9): cash_period(6, 90.0, 93.0), (2025, 12): cash_period(10, 90.0, 100.0, 1.25)}
    raw = fundamentals.isyatirim_tables("YENI", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    assert raw["income_annual"].loc["Total Revenue"].tolist() == [1250.0]


def revenue_by_year(periods, company="THYAO"):
    raw = fundamentals.isyatirim_tables(company, fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    return {ts.year: round(v, 6) for ts, v in raw["income_annual"].loc["Total Revenue"].items()}


def test_isyatirim_scale_is_decided_year_by_year():
    """2024'te enflasyon muhasebesi kullanıp 2025'te bırakan şirkette sadece 2025 düzelir."""
    periods = thy_like()
    for month, opening in ((3, 80.0), (6, 85.6), (9, 90.4)):
        periods[(2024, month)] = {**periods[(2024, month)], "4CBK": opening}
    assert revenue_by_year(periods) == {2023: 800.0, 2024: 1300.0, 2025: 1000.0}


def test_isyatirim_scale_needs_both_measures_to_agree():
    """Nakit yeniden sınıflanmışsa (iki ölçü farklı) katsayı güvenilmez: yıl olduğu gibi kalır."""
    periods = thy_like(factor_2025=1.0)
    for month in (3, 6):
        periods[(2026, month)] = {**periods[(2026, month)], "4CBK": 80.0}
    assert revenue_by_year(periods)[2025] == 1000.0


def test_isyatirim_years_before_the_scaling_are_left_alone():
    periods = thy_like()
    for month in (3, 6, 9):
        periods[(2024, month)] = {**periods[(2024, month)], "4CBK": 70.0}
    periods[(2024, 12)] = {**periods[(2024, 12)], "4CBK": 70.0 * 1.3}
    assert revenue_by_year(periods)[2023] == 800.0


def test_isyatirim_cache_from_old_version_is_refreshed(tmp_path, monkeypatch):
    """Finansallar sekmesindeki eski İş Yatırım kaydı süresi dolmadan yenilenir; yeni kayıt önbellekten okunur."""
    calls = []
    real, fetch = fundamentals.isyatirim_tables, isyatirim_fake({"XI_29": thy_like()})

    def tables(company):
        calls.append(company)
        return real(company, fetch=fetch, today=TODAY)
    monkeypatch.setattr(fundamentals, "isyatirim_tables", tables)
    monkeypatch.setattr(fundamentals, "_yahoo_info", lambda symbol: {})
    fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    assert len(calls) == 1
    path = tmp_path / fundamentals._cache_name("THYAO.IS", "annual")
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["isyatirim_version"]
    path.write_text(json.dumps(old), encoding="utf-8")
    fundamentals.get_financials("THYAO.IS", cache_dir=tmp_path)
    assert len(calls) == 2


def test_former_index_members_are_not_peers():
    """G-995: endeksten çıkmış BIST hisseleri geçmişe dönük test içindir; bugünkü hisselerin sektörüne karışmaz."""
    from vela.data.symbols import DELISTED_BIST, former_bist, load_symbols

    former = former_bist(load_symbols())
    assert DELISTED_BIST < former
    for symbol in ("CIMSA.IS", "AKBNK.IS", "BIMAS.IS"):  # çimento, banka, perakende: eski üyesi olan sektörler
        peers = fundamentals.peer_symbols(symbol, limit=100)
        assert peers and not former & set(peers)


# --- G-1493: kaynak piyasa değerini boş döndürünce ---------------------------------------------------

MARKET_INFO = {"marketCap": 1000.0, "trailingPE": 27.2, "priceToBook": 4.8, "financialCurrency": "USD"}


def _aged(tmp_path, **age):
    old = time.time() - timedelta(**age).total_seconds()
    for path in tmp_path.glob("AAPL_*.json"):
        os.utime(path, (old, old))


def _read(tmp_path, info):
    return fundamentals.get_financials("AAPL", source=FakeSource(info=info), cache_dir=tmp_path)


def test_empty_market_answer_keeps_the_last_value_and_is_retried_soon(tmp_path):
    _read(tmp_path, MARKET_INFO)
    _aged(tmp_path, days=8)
    taken = (datetime.now() - timedelta(days=8)).date().isoformat()
    kept = _read(tmp_path, {})
    assert (kept["stats"]["market_cap"], kept["stats"]["pe"], kept["stats"]["pb"]) == (1000.0, 27.2, 4.8)
    assert kept["market_from"] == taken
    _aged(tmp_path, hours=2)
    assert _read(tmp_path, {})["market_from"] == taken  # ikinci boş cevap tarihi yenilemez
    _aged(tmp_path, hours=2)
    fresh = _read(tmp_path, {**MARKET_INFO, "marketCap": 1100.0})
    assert fresh["stats"]["market_cap"] == 1100.0 and "market_from" not in fresh


def test_empty_market_answer_keeps_the_currency_of_the_tables(tmp_path):
    def read(info):
        return fundamentals.get_financials("AZN.L", source=FakeSource(info=info), cache_dir=tmp_path, max_age_days=0)

    assert read({**MARKET_INFO, "currency": "USD"})["currency"] == "USD"
    assert read({})["currency"] == "USD"


def test_full_history_view_also_keeps_the_last_market_value(tmp_path):
    _read(tmp_path, MARKET_INFO)
    _aged(tmp_path, days=8)
    full = fundamentals.get_financials("AAPL", source=FakeSource(info={}), cache_dir=tmp_path, full_history=True)
    assert full["stats"]["market_cap"] == 1000.0 and full["market_from"]


def test_market_value_is_not_taken_from_tables_of_another_source(tmp_path):
    """THYAO: Yahoo yedeğinin dolar kaydı, İş Yatırım'ın lira tablosuna para birimi ve oran vermez."""
    def read(info, **extra):
        return fundamentals.get_financials("THYAO.IS", source=FakeSource(info=info, **extra), cache_dir=tmp_path, max_age_days=0)

    read(MARKET_INFO)
    lira = read({"financialCurrency": "TRY"}, source="İş Yatırım")
    assert lira["currency"] == "TRY" and lira["stats"]["market_cap"] is None and "market_from" not in lira


def test_card_left_empty_by_an_older_version_recovers_after_an_hour(tmp_path):
    """24.12: SAP, BASF, Allianz, AstraZeneca ve Akbank'ın boş yazılmış kayıtları 7 gün beklemeden toparlanır."""
    assert _read(tmp_path, {})["stats"]["market_cap"] is None
    _aged(tmp_path, minutes=30)
    assert _read(tmp_path, MARKET_INFO)["stats"]["market_cap"] is None  # her açılışta yeniden indirilmez
    _aged(tmp_path, minutes=61)
    assert _read(tmp_path, MARKET_INFO)["stats"]["market_cap"] == 1000.0


def test_very_old_market_value_is_not_kept(tmp_path):
    _read(tmp_path, MARKET_INFO)
    _aged(tmp_path, days=45)
    empty = _read(tmp_path, {})
    assert empty["stats"]["market_cap"] is None and "market_from" not in empty
