"""SEC companyfacts → nokta-zamanlı dönem kayıtları (G-286). SEC'e gidilmez: sahte cevap."""

import json

import pandas as pd
import pytest

from vela.data import fundamentals_pit as pit
from vela.data import sec_financials as sec


def fact(start, end, val, filed, form="10-Q"):
    row = {"end": end, "val": val, "filed": filed, "form": form}
    if start:
        row["start"] = start
    return row


def company():
    usd = lambda rows: {"units": {"USD": rows}}  # noqa: E731
    return {"facts": {
        "us-gaap": {
            "Revenues": usd([
                fact("2023-01-01", "2023-03-31", 100, "2023-05-01"),
                fact("2023-04-01", "2023-06-30", 120, "2023-08-01"),
                fact("2023-01-01", "2023-06-30", 220, "2023-08-01"),
                fact("2023-01-01", "2023-09-30", 360, "2023-11-01"),
                fact("2023-01-01", "2023-12-31", 500, "2024-02-01", "10-K"),
                fact("2023-01-01", "2023-03-31", 105, "2024-05-01"),  # sonraki raporda karşılaştırma (düzeltilmiş)
            ]),
            "RevenueFromContractWithCustomerExcludingAssessedTax": usd([  # şirket etiket değiştirdi
                fact("2024-01-01", "2024-03-31", 130, "2024-05-01"),
            ]),
            "NetIncomeLoss": usd([
                fact("2023-01-01", "2023-03-31", 10, "2023-05-01"),
                fact("2023-01-01", "2023-06-30", 25, "2023-08-01"),
                fact("2023-01-01", "2023-09-30", 45, "2023-11-01"),
                fact("2023-01-01", "2023-12-31", 70, "2024-02-01", "10-K"),
                fact("2024-01-01", "2024-03-31", 30, "2024-05-01"),
            ]),
            "OperatingIncomeLoss": usd([fact("2023-01-01", "2023-03-31", 15, "2023-05-01")]),
            "DepreciationDepletionAndAmortization": usd([fact("2023-01-01", "2023-03-31", 5, "2023-05-01")]),
            "StockholdersEquity": usd([fact(None, "2023-03-31", 400, "2023-05-01"),
                                       fact(None, "2023-06-30", 410, "2023-08-01")]),
            "LongTermDebtNoncurrent": usd([fact(None, "2023-03-31", 50, "2023-05-01")]),
            "LongTermDebtCurrent": usd([fact(None, "2023-03-31", 10, "2023-05-01")]),
            "CommonStockSharesOutstanding": {"units": {"shares": [fact(None, "2023-03-31", 1000, "2023-05-01")]}},
        },
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            fact(None, "2023-07-20", 990, "2023-08-01")]}}},
    }}


def by_end(records, kind="Q"):
    return {r["end"]: r for r in records if r["kind"] == kind}


def test_quarters_direct_and_from_cumulative():
    quarters = by_end(sec.records(company()))
    assert quarters["2023-03-31"]["values"]["revenue"] == 100  # ilk başvurulan rakam (105 değil)
    assert quarters["2023-06-30"]["values"]["revenue"] == 120  # doğrudan 3 aylık
    assert quarters["2023-09-30"]["values"]["revenue"] == 140  # 9 ay − 6 ay
    assert quarters["2023-12-31"]["values"]["revenue"] == 140  # yıl − 9 ay
    assert [quarters[e]["values"]["net_income"] for e in ("2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31")] \
        == [10, 15, 20, 25]


def test_tag_change_is_followed():
    assert by_end(sec.records(company()))["2024-03-31"]["values"]["revenue"] == 130


def test_available_is_day_after_latest_first_filing():
    quarters = by_end(sec.records(company()))
    assert quarters["2023-03-31"]["available"] == "2023-05-02"
    assert quarters["2023-12-31"]["available"] == "2024-02-02"  # 10-K ile
    assert quarters["2023-03-31"]["basis"] == "sec_basvuru"


def test_balance_items_ebitda_debt_and_shares():
    quarters = by_end(sec.records(company()))
    q1 = quarters["2023-03-31"]["values"]
    assert q1["equity"] == 400 and q1["total_debt"] == 60 and q1["ebitda"] == 20 and q1["shares"] == 1000
    q2 = quarters["2023-06-30"]["values"]
    assert q2["shares"] == 990  # kapak sayfası sayımı
    assert q2["total_debt"] is None and q2["ebitda"] is None


def test_annual_record():
    annual = by_end(sec.records(company()), "A")
    assert annual["2023-12-31"]["values"]["revenue"] == 500 and annual["2023-12-31"]["available"] == "2024-02-02"


def test_records_feed_daily_ratios_without_lookahead():
    records = sec.records(company())
    index = pd.bdate_range("2023-01-02", "2024-06-28")
    close = pd.Series(1.0, index=index)
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0,
                           "raw_close": close})
    out = pit.on_bars(records, prices)
    # 2024-02-02: 4 çeyrek (100+120+140+140 = 500 hasılat, 70 kâr) biliniyor; bir gün önce bilinmiyor
    assert out.loc[pd.Timestamp("2024-02-01"), "fin_net_marj"] != pytest.approx(14.0)
    assert out.loc[pd.Timestamp("2024-02-02"), "fin_net_marj"] == pytest.approx(14.0)


def test_source_uses_cik_and_reports_sec(monkeypatch):
    monkeypatch.setattr(sec, "_CIK", {})
    asked = []

    def get(url):
        asked.append(url)
        if url == sec.sec_edgar.TICKERS_URL:
            return json.dumps({"0": {"ticker": "AAPL", "cik_str": 320193}})
        return json.dumps(company())

    data = sec.source("AAPL", get)
    assert data["source"] == "SEC" and data["records"]
    assert asked[-1].endswith("CIK0000320193.json")
    with pytest.raises(LookupError):
        sec.cik_of("YOKBOYLE", get)


def test_available_needs_contact(monkeypatch, tmp_path):
    monkeypatch.delenv("VELA_SEC_KULLANICI", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    assert not sec.available()
    keys = tmp_path / "anahtarlar.env"
    keys.write_text("VELA_SEC_KULLANICI=Vela arastirma vela@example.com\n", encoding="utf-8")
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(keys))
    assert sec.available()  # anahtarlar.env'den de okunur


def test_load_uses_sec_records_and_marks_full(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_SEC_KULLANICI", "Vela arastirma vela@example.com")

    def source(symbol, first):
        return {"records": sec.records(company()), "source": "SEC", "info": {}}, []

    data = pit.load("AAPL", cache_dir=tmp_path, source=source)
    assert data["full"] and data["source"] == "SEC" and len(data["records"]) >= 5


def test_items_for_extra_ratios_and_scores():
    """G-371/G-372 kalemleri: brüt kâr (yoksa satış − satış maliyeti), işletme nakdi, serbest nakit, bilanço."""
    data = company()
    gaap = data["facts"]["us-gaap"]
    usd = lambda rows: {"units": {"USD": rows}}  # noqa: E731
    gaap["CostOfRevenue"] = usd([fact("2023-01-01", "2023-03-31", 60, "2023-05-01")])
    gaap["GrossProfit"] = usd([fact("2023-04-01", "2023-06-30", 50, "2023-08-01")])
    gaap["NetCashProvidedByUsedInOperatingActivities"] = usd([
        fact("2023-01-01", "2023-03-31", 12, "2023-05-01"), fact("2023-01-01", "2023-06-30", 30, "2023-08-01")])
    gaap["PaymentsToAcquirePropertyPlantAndEquipment"] = usd([
        fact("2023-01-01", "2023-03-31", 4, "2023-05-01"), fact("2023-01-01", "2023-06-30", 9, "2023-08-01")])
    for tag, value in (("Assets", 900), ("AssetsCurrent", 300), ("LiabilitiesCurrent", 150), ("Liabilities", 500),
                       ("RetainedEarningsAccumulatedDeficit", 200)):
        gaap[tag] = usd([fact(None, "2023-03-31", value, "2023-05-01")])
    quarters = by_end(sec.records(data))
    q1, q2 = quarters["2023-03-31"]["values"], quarters["2023-06-30"]["values"]
    assert q1["gross_profit"] == 40 and q2["gross_profit"] == 50  # 100 − 60; doğrudan
    assert (q1["operating_cash_flow"], q1["free_cash_flow"]) == (12, 8)
    assert (q2["operating_cash_flow"], q2["free_cash_flow"]) == (18, 13)  # birikimliden: 30−12, (30−9)−(12−4)
    assert (q1["total_assets"], q1["current_assets"], q1["current_liabilities"], q1["total_liabilities"],
            q1["retained_earnings"], q1["operating_income"]) == (900, 300, 150, 500, 200, 15)


def test_debt_tag_groups_and_liabilities_fallback():
    """11.12 gerçek veri: KO uzun vadeli borcu başka etiketle veriyor; çoğu şirkette "Liabilities" yok."""
    data = company()
    gaap = data["facts"]["us-gaap"]
    usd = lambda rows: {"units": {"USD": rows}}  # noqa: E731
    del gaap["LongTermDebtNoncurrent"], gaap["LongTermDebtCurrent"]
    gaap["LongTermDebtAndCapitalLeaseObligations"] = usd([fact(None, "2023-03-31", 40, "2023-05-01")])
    gaap["LongTermDebtAndCapitalLeaseObligationsCurrent"] = usd([fact(None, "2023-03-31", 5, "2023-05-01")])
    gaap["CommercialPaper"] = usd([fact(None, "2023-03-31", 3, "2023-05-01")])
    gaap["LiabilitiesAndStockholdersEquity"] = usd([fact(None, "2023-03-31", 1000, "2023-05-01")])
    gaap["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"] = usd(
        [fact(None, "2023-03-31", 420, "2023-05-01")])
    q1 = by_end(sec.records(data))["2023-03-31"]["values"]
    assert q1["total_debt"] == 48 and q1["total_liabilities"] == 580
    gaap["LongTermDebt"] = usd([fact(None, "2023-03-31", 44, "2023-05-01")])  # toplam etiket varsa o (çift sayım yok)
    assert by_end(sec.records(data))["2023-03-31"]["values"]["total_debt"] == 47


def test_tables_for_financials_tab():
    """G-287: kayıtlar → sekme tabloları (Yahoo satır adları, bütün dönemler)."""
    raw = sec.tables("AAPL", get=lambda url: json.dumps(company() if "companyfacts" in url else {
        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple"}}))
    assert raw["source"] == "SEC"
    income = raw["income_quarterly"]
    assert income.loc["Total Revenue", pd.Timestamp("2023-06-30")] == 120
    assert income.loc["Diluted EPS", pd.Timestamp("2023-03-31")] == pytest.approx(10 / 1000)
    assert raw["balance_quarterly"].loc["Stockholders Equity", pd.Timestamp("2023-03-31")] == 400
    assert raw["income_annual"].loc["Total Revenue", pd.Timestamp("2023-12-31")] == 500


# ---------- G-943: dönem gerçek açıklama gününde görünür ----------

def usd(*rows):
    return {"units": {"USD": list(rows)}}


def year_company(**extra):
    """2016 yılı kendi 10-K'sında eski etiketle, 2018'deki 10-K'da karşılaştırma olarak yeni etiketle verildi."""
    year = ("2016-01-01", "2016-12-31")
    return {"facts": {"us-gaap": {
        "SalesRevenueNet": usd(fact(*year, 500, "2017-02-01", "10-K")),
        "RevenueFromContractWithCustomerExcludingAssessedTax": usd(fact(*year, 480, "2019-02-01", "10-K")),
        "NetIncomeLoss": usd(fact(*year, 70, "2017-02-01", "10-K")), **extra}}}


def test_first_filed_tag_wins_over_later_comparison_column():
    record = by_end(sec.records(year_company()), "A")["2016-12-31"]
    assert record["values"]["revenue"] == 500 and record["available"] == "2017-02-02" and "late" not in record


def test_same_day_filing_keeps_tag_preference():
    data = year_company(Revenues=usd(fact("2016-01-01", "2016-12-31", 510, "2017-02-01", "10-K")))
    assert by_end(sec.records(data), "A")["2016-12-31"]["values"]["revenue"] == 510


def test_balance_uses_first_filed_tag():
    data = year_company(
        CashAndCashEquivalentsAtCarryingValue=usd(fact(None, "2016-12-31", 40, "2019-02-01", "10-K")),
        CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents=usd(
            fact(None, "2016-12-31", 42, "2017-02-01", "10-K")))
    record = by_end(sec.records(data), "A")["2016-12-31"]
    assert record["values"]["cash"] == 42 and record["available"] == "2017-02-02"


def test_late_item_waits_alone():
    """Bir kalem ilk kez sonraki yılın raporunda verildiyse sadece o kalem bekler; dönem kâr ve satışla görünür."""
    data = year_company(GrossProfit=usd(fact("2016-01-01", "2016-12-31", 200, "2018-02-01", "10-K")))
    record = by_end(sec.records(data), "A")["2016-12-31"]
    assert record["available"] == "2017-02-02" and record["late"] == {"gross_profit": "2018-02-02"}
    before, after = (pit.state_at([record], pd.Timestamp(day).date())["flows"] for day in ("2018-02-01", "2018-02-02"))
    assert before["net_income"] == 70 and before["gross_profit"] is None and after["gross_profit"] == 200
    index = pd.bdate_range("2016-12-01", "2018-03-01")
    close = pd.Series(1.0, index=index)
    out = pit.on_bars([record], pd.DataFrame({"close": close, "raw_close": close}))["fin_brut_marj"]
    assert out[:"2018-02-01"].isna().all() and out["2018-02-02"] == pytest.approx(40.0)


def test_quarter_prefers_earlier_filed_difference():
    """4. çeyrek: yıl − 9 ay 10-K gününde bilinir; doğrudan rakam ancak sonraki yılın raporunda geçer."""
    data = company()
    data["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(
        fact("2023-10-01", "2023-12-31", 139, "2025-02-01", "10-K"))
    record = by_end(sec.records(data))["2023-12-31"]
    assert record["values"]["revenue"] == 140 and record["available"] == "2024-02-02"


def test_rolling_twelve_months_is_not_a_fiscal_year():
    """Amazon 10-Q'da son 12 ayın kârını da verir: yıllık dönem sayılırsa satışı boş bir yıl oluşur."""
    data = company()
    data["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(
        fact("2023-04-01", "2024-03-31", 90, "2024-05-01", "10-Q"))
    assert set(by_end(sec.records(data), "A")) == {"2023-12-31"}


def test_merged_blank_keeps_its_own_day():
    old = [{"end": "2016-12-31", "kind": "A", "available": "2017-02-02", "basis": "sec_basvuru",
            "values": {"net_income": 70, "gross_profit": None}}]
    new = [{"end": "2016-12-31", "kind": "A", "available": "2018-02-02", "basis": "sec_basvuru",
            "values": {"net_income": 71, "gross_profit": 200}}]
    merged = pit.merge_records(old, new)[0]
    assert merged["values"] == {"net_income": 70, "gross_profit": 200} and merged["late"] == {"gross_profit": "2018-02-02"}


def test_records_from_older_sec_reading_are_fetched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.setenv("VELA_SEC_KULLANICI", "Vela arastirma vela@example.com")
    monkeypatch.setattr(sec, "_CIK", {"AAPL": 1})
    source = lambda symbol, first: (sec.source(symbol, lambda url: json.dumps(year_company())), [])  # noqa: E731
    fresh = pit.load("AAPL", cache_dir=tmp_path, source=source)
    assert pit.complete("AAPL", fresh)
    old = {k: v for k, v in fresh.items() if k != "sec_version"}
    assert not pit.complete("AAPL", old)
    late = [{**r, "available": "2019-02-02"} for r in old["records"]]
    (tmp_path / "AAPL_pit.json").write_text(json.dumps({**old, "records": late}), encoding="utf-8")
    again = pit.load("AAPL", cache_dir=tmp_path, source=source, max_age_days=0)
    assert again["records"][0]["available"] == "2017-02-02" and pit.complete("AAPL", again)


def test_cover_share_count_is_used_until_the_late_tag():
    data = year_company(CommonStockSharesOutstanding={"units": {"shares": [
        fact(None, "2016-12-31", 1000, "2018-02-01", "10-K")]}})
    data["facts"]["dei"] = {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        fact(None, "2017-01-20", 990, "2017-02-01", "10-K")]}}}
    record = by_end(sec.records(data), "A")["2016-12-31"]
    assert record["values"]["shares"] == 990 and "late" not in record


# ---------- G-946: geç ya da boş kalan kalemlere yedek etiketler ----------

YEAR = ("2016-01-01", "2016-12-31")


def annual(**tags):
    """2016 yılı: verilen etiketler 10-K gününde (2017-02-01) ya da (değer, gün) ile verilen günde."""
    gaap = {"Revenues": usd(fact(*YEAR, 500, "2017-02-01", "10-K")),
            "NetIncomeLoss": usd(fact(*YEAR, 70, "2017-02-01", "10-K"))}
    for tag, value in tags.items():
        value, filed = value if isinstance(value, tuple) else (value, "2017-02-01")
        instant = tag.startswith(("Stockholders", "Minority", "LongTerm", "ShortTerm", "CommercialPaper"))
        gaap[tag] = usd(fact(None if instant else YEAR[0], YEAR[1], value, filed, "10-K"))
    return {"facts": {"us-gaap": gaap}}


def year_values(company_data):
    record = by_end(sec.records(company_data), "A")["2016-12-31"]
    return record["values"], record.get("late") or {}


def test_operating_cash_flow_falls_back_to_continuing_operations():
    """Apple 2015–2016: toplam etiketi ancak sonraki 10-K'da karşılaştırma olarak verdi."""
    values, late = year_values(annual(
        NetCashProvidedByUsedInOperatingActivities=(66, "2018-02-01"),
        NetCashProvidedByUsedInOperatingActivitiesContinuingOperations=65,
        PaymentsToAcquirePropertyPlantAndEquipment=(13, "2018-02-01"), PaymentsToAcquireProductiveAssets=12))
    assert (values["operating_cash_flow"], values["capex"], values["free_cash_flow"]) == (65, -12, 53) and not late


def test_net_income_without_its_tag_excludes_minority_share():
    data = annual(ProfitLoss=80, NetIncomeLossAttributableToNoncontrollingInterest=6)
    assert year_values(data)[0]["net_income"] == 70  # ana etiket varsa o
    del data["facts"]["us-gaap"]["NetIncomeLoss"]
    assert year_values(data)[0]["net_income"] == 74
    del data["facts"]["us-gaap"]["NetIncomeLossAttributableToNoncontrollingInterest"]
    assert year_values(data)[0]["net_income"] == 80


def test_equity_without_its_tag_excludes_minority_share():
    total = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    assert year_values(annual(**{total: 100, "MinorityInterest": 10}))[0]["equity"] == 90
    assert year_values(annual(**{total: 100, "MinorityInterest": 10, "StockholdersEquity": 91}))[0]["equity"] == 91


def test_cost_of_goods_and_services_are_added_together():
    assert year_values(annual(CostOfGoodsSold=200))[0]["gross_profit"] == 300
    assert year_values(annual(CostOfGoodsSold=200, CostOfServices=50))[0]["gross_profit"] == 250
    assert year_values(annual(CostOfGoodsSold=200, CostOfServices=50, CostOfRevenue=260))[0]["gross_profit"] == 240
    assert year_values(annual(CostOfServices=50))[0]["gross_profit"] is None  # tek başına toplam maliyet olmayabilir


def test_ebitda_adds_depreciation_and_amortization_only_without_a_combined_tag():
    parts = {"OperatingIncomeLoss": 100, "Depreciation": 20, "AmortizationOfIntangibleAssets": 5}
    assert year_values(annual(**parts))[0]["ebitda"] == 125
    assert year_values(annual(**parts, DepreciationDepletionAndAmortization=27))[0]["ebitda"] == 127
    assert year_values(annual(OperatingIncomeLoss=100, Depreciation=20))[0]["ebitda"] is None


def test_short_debt_first_given_later_does_not_delay_the_total():
    values, late = year_values(annual(LongTermDebt=50, CommercialPaper=(3, "2017-08-01"), ShortTermBorrowings=4))
    assert values["total_debt"] == 54 and not late


def test_total_with_minority_is_used_early_only_when_it_is_the_same_number():
    values, late = year_values(annual(ProfitLoss=80, NetIncomeLoss=(74, "2018-02-01")))
    assert values["net_income"] == 74 and late == {"net_income": "2018-02-02"}
    values, late = year_values(annual(ProfitLoss=80, NetIncomeLoss=(80, "2018-02-01")))
    assert values["net_income"] == 80 and not late


TOTAL_EQUITY = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"


def test_equity_stays_blank_when_the_minority_share_cannot_be_split():
    """G-947: azınlık kârı var ama azınlık payının tutarı yok (OI, SANM, WEC): toplam, ana ortaklığın özkaynağı değildir."""
    assert year_values(annual(**{TOTAL_EQUITY: 100, "ProfitLoss": 70}))[0]["equity"] == 100  # azınlık yok
    for extra in ({"ProfitLoss": 80}, {"NetIncomeLossAttributableToNoncontrollingInterest": 6}):
        assert year_values(annual(**{TOTAL_EQUITY: 100, **extra}))[0]["equity"] is None
        assert year_values(annual(**{TOTAL_EQUITY: 100, "MinorityInterest": 10, **extra}))[0]["equity"] == 90
        assert year_values(annual(**{TOTAL_EQUITY: 100, "StockholdersEquity": 91, **extra}))[0]["equity"] == 91


def test_net_income_stays_blank_when_the_minority_share_cannot_be_split():
    data = annual(**{"ProfitLoss": 80, "MinorityInterest": 10})
    del data["facts"]["us-gaap"]["NetIncomeLoss"]
    assert year_values(data)[0]["net_income"] is None
    del data["facts"]["us-gaap"]["Revenues"]  # dönem yine de görünür
    assert year_values(data)[0]["net_income"] is None


def test_net_income_uses_the_total_when_the_minority_share_is_negligible():
    """G-949: ITW, PH, VNT kârını sadece toplam olarak verir; azınlık payları özkaynağın binde birinden az."""
    data = annual(**{"ProfitLoss": 80, "MinorityInterest": 1, TOTAL_EQUITY: 1000})
    del data["facts"]["us-gaap"]["NetIncomeLoss"]
    values, late = year_values(data)
    assert values["net_income"] == 80 and values["equity"] == 999 and not late
    data["facts"]["us-gaap"]["MinorityInterest"] = usd(fact(None, YEAR[1], 11, "2017-02-01", "10-K"))
    assert year_values(data)[0]["net_income"] is None  # %1'den büyük


def test_small_balance_does_not_hide_a_large_minority_share_of_profit():
    """Azınlık payı yıl içinde satın alındı: bakiye küçük, yıllık kârdan aldığı pay büyük; 4. çeyrek toplamı kullanılmaz."""
    data = annual(**{"ProfitLoss": 80, "MinorityInterest": 1, TOTAL_EQUITY: 1000})
    quarter = fact("2016-10-01", YEAR[1], 30, "2017-02-01", "10-K")
    data["facts"]["us-gaap"]["ProfitLoss"]["units"]["USD"].append(quarter)
    records = sec.records(data)  # yılda ana ortaklık 70, toplam 80
    assert by_end(records, "Q")["2016-12-31"]["values"]["net_income"] is None
    assert by_end(records, "A")["2016-12-31"]["values"]["net_income"] == 70


def test_wrong_total_from_the_older_reading_does_not_refill_the_blank():
    new = sec.records(annual(**{TOTAL_EQUITY: 100, "ProfitLoss": 80}))

    def old(equity):
        return [{**record, "values": {**record["values"], "equity": equity}} for record in new]

    def merged(equity):
        fresh = [{**record, "values": dict(record["values"])} for record in new]
        return by_end(pit.merge_records(fresh, pit._without_stale(new, old(equity))), "A")["2016-12-31"]["values"]["equity"]

    assert merged(100) is None
    assert merged(91) == 91  # Yahoo'nun doldurduğu ana ortaklık rakamı kalır


def test_blank_equity_does_not_fall_back_to_an_older_period():
    old = {"end": "2013-12-31", "kind": "A", "available": "2014-02-02", "basis": "sec_basvuru", "values": {"equity": 60}}
    new = sec.records(annual(**{TOTAL_EQUITY: 100, "ProfitLoss": 80}))
    day = pd.Timestamp("2018-06-01").date()
    assert pit.state_at([old, *new], day)["balance"]["equity"] is None
    yahoo = [{"end": "2016-12-31", "kind": "A", "available": "2017-02-02", "basis": "tahmini", "values": {"equity": 91}}]
    assert pit.state_at(pit.merge_records([old, *new], yahoo), day)["balance"]["equity"] == 91
