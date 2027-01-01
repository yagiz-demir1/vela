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


def test_quarters_direct_and_from_cumulative_and_available_day_after_first_filing():
    quarters = by_end(sec.records(company()))
    assert quarters["2023-03-31"]["values"]["revenue"] == 100  # ilk başvurulan rakam (105 değil)
    assert quarters["2023-06-30"]["values"]["revenue"] == 120  # doğrudan 3 aylık
    assert quarters["2023-09-30"]["values"]["revenue"] == 140  # 9 ay − 6 ay
    assert quarters["2023-12-31"]["values"]["revenue"] == 140  # yıl − 9 ay
    assert [quarters[e]["values"]["net_income"] for e in ("2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31")] \
        == [10, 15, 20, 25]

    # available is day after latest first filing
    assert quarters["2023-03-31"]["available"] == "2023-05-02"
    assert quarters["2023-12-31"]["available"] == "2024-02-02"  # 10-K ile
    assert quarters["2023-03-31"]["basis"] == "sec_basvuru"


def test_tag_change_is_followed():
    assert by_end(sec.records(company()))["2024-03-31"]["values"]["revenue"] == 130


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


# ---------- G-1072: kiralama yükümlülükleri borcun içinde ----------

def debt_company(end, year, **balance):
    start = f"{int(end[:4]) - 1}{end[4:]}"
    filed = f"{year}-08-01"
    begin = (pd.Timestamp(start) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    data = {tag: usd(fact(None, end, value, filed, "10-K")) for tag, value in balance.items()}
    data["Revenues"] = usd(fact(begin, end, 1000, filed, "10-K"))
    return {"facts": {"us-gaap": data}}


def test_microsoft_debt_includes_finance_and_operating_leases():
    """Gerçek rakamlar (10-K, 30.06.2025, milyon $): borç 43.151, finansal kiralama 46.172, faaliyet kiralaması 22.861."""
    data = debt_company("2025-06-30", 2025, LongTermDebtNoncurrent=40152, LongTermDebtCurrent=2999, FinanceLeaseLiability=46172,
                        FinanceLeaseLiabilityNoncurrent=43000, FinanceLeaseLiabilityCurrent=3172, OperatingLeaseLiability=22861,
                        OperatingLeaseLiabilityNoncurrent=17437, OperatingLeaseLiabilityCurrent=5424)
    values = by_end(sec.records(data), "A")["2025-06-30"]["values"]
    assert values["total_debt"] == 112184 and values["operating_lease"] == 22861


def test_lease_parts_are_summed_and_never_counted_twice():
    parts = debt_company("2025-01-31", 2025, LongTermDebtNoncurrent=100, OperatingLeaseLiabilityNoncurrent=30,
                         OperatingLeaseLiabilityCurrent=5, CapitalLeaseObligationsNoncurrent=8, CapitalLeaseObligationsCurrent=2)
    values = by_end(sec.records(parts), "A")["2025-01-31"]["values"]
    assert values["total_debt"] == 145 and values["operating_lease"] == 35
    inside = debt_company("2025-01-31", 2025, LongTermDebtAndCapitalLeaseObligations=100, FinanceLeaseLiability=10)
    assert by_end(sec.records(inside), "A")["2025-01-31"]["values"]["total_debt"] == 100  # etiket kiralamayı içeriyor
    same = debt_company("2025-01-31", 2025, LongTermDebt=100, LongTermDebtAndCapitalLeaseObligations=100, FinanceLeaseLiability=10)
    assert by_end(sec.records(same), "A")["2025-01-31"]["values"]["total_debt"] == 100
    only_lease = debt_company("2025-01-31", 2025, OperatingLeaseLiability=30)
    values = by_end(sec.records(only_lease), "A")["2025-01-31"]["values"]
    assert values["total_debt"] is None and values["operating_lease"] is None  # borç başka etikette olabilir


def test_yearly_lease_is_carried_into_the_quarters():
    """Kiralamayı (ya da kısa vadeli parçasını) sadece yıllık raporda veren şirkette borç her çeyrek inip çıkmaz."""
    data = company()
    gaap = data["facts"]["us-gaap"]
    gaap["LongTermDebt"] = usd(*(fact(None, end, 100, filed) for end, filed in
                                 (("2022-12-31", "2023-02-01"), ("2023-03-31", "2023-05-01"), ("2023-06-30", "2023-08-01"))))
    gaap["FinanceLeaseLiability"] = usd(fact(None, "2022-12-31", 30, "2023-02-01", "10-K"))
    gaap["OperatingLeaseLiabilityCurrent"] = usd(fact(None, "2022-12-31", 5, "2023-02-01", "10-K"))
    gaap["OperatingLeaseLiabilityNoncurrent"] = usd(fact(None, "2022-12-31", 20, "2023-02-01", "10-K"),
                                                    fact(None, "2023-06-30", 25, "2023-08-01"))
    values = {end: row["values"] for end, row in by_end(sec.records(data)).items()}
    short = {end: item[0] for end, item in sec._instants(sec._facts(data, sec.SHORT_DEBT_TAGS), sec.SHORT_DEBT_TAGS).items()}
    q1, q2 = pd.Timestamp("2023-03-31").date(), pd.Timestamp("2023-06-30").date()
    assert values["2023-03-31"]["total_debt"] == 155 + short.get(q1, 0) and values["2023-03-31"]["operating_lease"] == 25
    assert values["2023-06-30"]["total_debt"] == 160 + short.get(q2, 0) and values["2023-06-30"]["operating_lease"] == 30


def test_financials_tab_drops_the_old_definition_from_the_cache(tmp_path):
    from vela.data import fundamentals

    path = tmp_path / "MSFT_annual.json"
    for version, fresh in ((sec.RECORDS_VERSION, True), (sec.RECORDS_VERSION - 1, False), (None, False)):
        path.write_text(json.dumps({"source": "SEC", "growth": {}, "detail": {}, "sec_version": version,
                                    "card_version": fundamentals.CARD_VERSION}), encoding="utf-8")
        assert fundamentals._cache_state(path, "MSFT", 7)[1] is fresh


def test_lease_filed_later_is_not_seen_early():
    data = debt_company("2025-06-30", 2025, LongTermDebt=100, OperatingLeaseLiability=30)
    data["facts"]["us-gaap"]["OperatingLeaseLiability"] = usd(fact(None, "2025-06-30", 30, "2026-08-01", "10-K"))
    record = by_end(sec.records(data), "A")["2025-06-30"]
    assert record["values"]["total_debt"] == 100 and "late" not in record


def lease_records(with_lease):
    def record(end, available, debt, lease):
        values = {"revenue": 1000, "net_income": 100, "ebitda": 200, "gross_profit": 400, "operating_cash_flow": 150,
                  "equity": 500, "cash": 50, "shares": 1000, "total_assets": 2000, "current_assets": 300,
                  "current_liabilities": 200, "total_debt": debt, "operating_lease": lease}
        return {"end": end, "kind": "A", "available": available, "basis": "sec_basvuru", "values": values}
    return [record("2018-12-31", "2019-02-02", 300, None),
            record("2019-12-31", "2020-02-02", 290 + (100 if with_lease else 0), 100 if with_lease else None)]


def test_ratios_use_the_right_debt():
    """Borç/özkaynak kiralamayı katar; FD/FAVÖK (kira FAVÖK'ten düşülmüş) ve Piotroski (2019 sıçraması) faaliyet kiralamasız."""
    index = pd.bdate_range("2019-01-02", "2020-06-30")
    close = pd.Series(1.0, index=index)
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0, "raw_close": close})
    plain, leased = (pit.on_bars(lease_records(flag), prices).iloc[-1] for flag in (False, True))
    assert plain["fin_borc_ozk"] == pytest.approx(0.58) and leased["fin_borc_ozk"] == pytest.approx(0.78)
    assert plain["fin_fd_favok"] == leased["fin_fd_favok"] == pytest.approx((1000 + 290 - 50) / 200)
    assert plain["fin_piotroski"] == leased["fin_piotroski"]
    shown = {ratio: pit.inputs_on_last_bar(lease_records(True), prices, ratio=ratio) for ratio in ("borc_ozk", "piotroski")}
    assert shown["borc_ozk"]["toplam_borc"] == 390 and shown["piotroski"]["toplam_borc"] == 290
    assert shown["borc_ozk"]["net_borc"] == 240


def test_merging_with_yahoo_keeps_the_lease_item():
    ours = lease_records(True)
    yahoo = [{"end": "2019-12-31", "kind": "A", "available": "2020-02-02", "basis": "yahoo", "values": {"revenue": 1000}}]
    assert pit.merge_records(ours, yahoo)[-1]["values"]["operating_lease"] == 100


def test_financials_tab_uses_the_same_rule(monkeypatch):
    from vela.data import fundamentals

    monkeypatch.setattr(sec, "_CIK", {})

    flows, balances = {"ebitda": 200}, {"equity": 500, "total_debt": 390, "cash": 50}
    with_lease = fundamentals._table_ratios(flows, balances, 1000, 100)
    assert with_lease["debt_to_equity"] == pytest.approx(0.78) and with_lease["ev_to_ebitda"] == pytest.approx(6.2)
    raw = sec.tables("MSFT", get=lambda url: json.dumps(
        debt_company("2025-06-30", 2025, LongTermDebt=100, OperatingLeaseLiability=30) if "companyfacts" in url
        else {"0": {"cik_str": 1, "ticker": "MSFT", "title": "x"}}))
    assert raw["balance_annual"].loc[fundamentals.OPERATING_LEASE_ROW].iloc[-1] == 30


# ---------- G-1073: uzun vadeli kısmı okunamayan borç bütün borç sanılmaz ----------

def test_short_part_alone_is_not_the_debt():
    for tags in ({"ShortTermBorrowings": 731}, {"CommercialPaper": 5}, {"LongTermDebtCurrent": 23},
                 {"LongTermDebtAndCapitalLeaseObligationsCurrent": 23}):
        record = by_end(sec.records(debt_company("2025-09-30", 2025, OperatingLeaseLiability=30, **tags)), "A")["2025-09-30"]
        assert record["values"]["total_debt"] is None and record["debt_unknown"]
        assert record["values"]["operating_lease"] == 30  # borç Yahoo'dan dolarsa içindeki kiralama bilinir
    for tags in ({}, {"ShortTermBorrowings": 0}):  # borç etiketi yok ya da 0: Piotroski borçsuz sayar
        nothing = by_end(sec.records(debt_company("2025-09-30", 2025, **tags)), "A")["2025-09-30"]
        assert nothing["values"]["total_debt"] is None and "debt_unknown" not in nothing


def test_a_small_debt_tag_does_not_hide_the_balance_sheet_debt():
    """Gerçek veri (G-1074): Marriott 30.09.2026 borcu 17,7 yerine 1,1 milyar $ çıkıyordu."""
    whole = {"LongTermDebtAndCapitalLeaseObligations": 16326, "LongTermDebtAndCapitalLeaseObligationsCurrent": 409,
             "FinanceLeaseLiability": 131}
    for small in ("LongTermDebt", "LongTermDebtNoncurrent"):
        record = by_end(sec.records(debt_company("2025-09-30", 2025, **whole, **{small: 20})), "A")["2025-09-30"]
        assert record["values"]["total_debt"] == 16735  # finansal kiralama zaten içinde
    close = by_end(sec.records(debt_company("2025-09-30", 2025, **whole, LongTermDebt=16500)), "A")["2025-09-30"]
    assert close["values"]["total_debt"] == 16631  # küçük fark seçimi değiştirmez


def test_parts_filed_later_neither_delay_nor_reveal():
    data = debt_company("2024-06-30", 2024, LongTermDebtNoncurrent=1000)
    late = usd(fact(None, "2024-06-30", 23, "2025-08-01", "10-K"))
    data["facts"]["us-gaap"]["LongTermDebtCurrent"] = late
    record = by_end(sec.records(data), "A")["2024-06-30"]
    assert record["values"]["total_debt"] == 1000 and "late" not in record
    only = debt_company("2024-06-30", 2024)
    only["facts"]["us-gaap"]["ShortTermBorrowings"] = late
    records = sec.records(only)
    flag = lambda day: pit.state_at(records, pd.Timestamp(day).date())["debt_unknown"]  # noqa: E731
    assert not flag("2025-07-01") and flag("2025-08-02")


def test_long_debt_in_one_tag_family_and_current_part_in_the_other():
    values = lambda **tags: by_end(sec.records(debt_company("2025-09-30", 2025, **tags)), "A")["2025-09-30"]["values"]  # noqa: E731
    assert values(LongTermDebtCurrent=23, LongTermDebtAndCapitalLeaseObligations=1000, FinanceLeaseLiability=9)["total_debt"] == 1023
    assert values(LongTermDebtNoncurrent=1000)["total_debt"] == 1000
    whole = "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"
    assert values(**{whole: 1000, "LongTermDebtCurrent": 23, "FinanceLeaseLiability": 9})["total_debt"] == 1000


def debt_record(end, debt, unknown=False):
    return {"end": end, "kind": "Q", "available": end, "basis": "sec_basvuru", **({"debt_unknown": True} if unknown else {}),
            "values": {"revenue": 1.0, "equity": 100.0, "total_debt": debt, "operating_lease": 5.0 if debt else None}}


def test_partial_debt_uses_the_last_full_debt_for_a_year():
    day = pd.Timestamp("2026-10-15").date()
    recent = pit.state_at([debt_record("2025-12-31", 50.0), debt_record("2026-09-30", None, True)], day)["balance"]
    assert recent["total_debt"] == 50 and recent["financial_debt"] == 45
    old = pit.state_at([debt_record("2024-12-31", 50.0), debt_record("2026-09-30", None, True)], day)["balance"]
    assert old["total_debt"] is None and old["financial_debt"] is None
    gap = [debt_record("2025-03-31", 50.0), debt_record("2025-12-31", None, True), debt_record("2026-09-30", None)]
    assert pit.state_at(gap, day)["balance"]["total_debt"] is None  # yaş en yeni dönemden sayılır


def test_an_old_unreadable_period_does_not_mark_later_years():
    rows = [debt_record("2011-03-31", None, True), debt_record("2025-09-30", None), debt_record("2026-09-30", None)]
    assert not pit.state_at(rows, pd.Timestamp("2026-10-15").date())["debt_unknown"]
    assert pit.state_at(rows[:1], pd.Timestamp("2011-05-01").date())["debt_unknown"]


def test_old_partial_debt_is_removed_on_refresh():
    new, old = [debt_record("2026-09-30", None, True)], [debt_record("2026-09-30", 0.7)]
    assert pit.merge_records(new, pit._without_stale(new, old))[0]["values"]["total_debt"] is None
    ready = [debt_record("2026-09-30", 0.7)]  # eski kuralla kurulmuş gece paketi yeni kaydı bozmaz
    assert pit.merge_records([debt_record("2026-09-30", None, True)], ready)[0]["values"]["total_debt"] is None
    yahoo = {**debt_record("2026-09-30", 100.0), "basis": "yahoo"}
    yahoo["values"]["operating_lease"] = None
    ours = debt_record("2026-09-30", None, True)
    ours["values"]["operating_lease"] = 30.0
    merged = pit.merge_records([ours], [yahoo])
    assert merged[0]["values"]["total_debt"] == 100 and pit._financial_debt(merged) == 70


# ---------- G-1094: net kârı yalnız "adi pay sahiplerine düşen" etiketiyle veren şirketler ----------

def test_net_income_is_read_from_the_common_stockholders_tag():
    """TGT 2013–2017, TMO 2014–2023, EW, PAYX: gelir tablosunda NetIncomeLoss yok (SEC verisi, 23.12)."""
    gaap = {"Revenues": usd(fact(*YEAR, 500, "2017-02-01", "10-K")),
            "NetIncomeLossAvailableToCommonStockholdersBasic": usd(fact(*YEAR, 68, "2017-02-01", "10-K"))}
    values, late = year_values({"facts": {"us-gaap": gaap}})
    assert values["net_income"] == 68 and not late


def test_own_net_income_tag_wins_when_filed_the_same_day():
    values, _ = year_values(annual(NetIncomeLossAvailableToCommonStockholdersBasic=66))  # imtiyazlı temettü düşülmüş
    assert values["net_income"] == 70


def test_common_stockholders_tag_fills_a_year_whose_minority_share_is_unknown():
    """PCG: toplam kâr var, azınlık payı ayrılamıyor; adi pay sahiplerine düşen kâr zaten ana ortaklığındır."""
    gaap = {"Revenues": usd(fact(*YEAR, 500, "2017-02-01", "10-K")),
            "ProfitLoss": usd(fact(*YEAR, 80, "2017-02-01", "10-K")),
            "MinorityInterest": usd(fact(None, YEAR[1], 40, "2017-02-01", "10-K")),
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": usd(fact(None, YEAR[1], 400, "2017-02-01", "10-K")),
            "NetIncomeLossAvailableToCommonStockholdersBasic": usd(fact(*YEAR, 68, "2017-02-01", "10-K"))}
    record = by_end(sec.records({"facts": {"us-gaap": gaap}}), "A")["2016-12-31"]
    assert record["values"]["net_income"] == 68 and "net_income" not in (record.get("unsplit") or {})


def test_common_tag_gives_the_day_when_both_tags_agree_and_never_the_amount_when_they_differ():
    same = annual(NetIncomeLoss=(70, "2018-02-01"), NetIncomeLossAvailableToCommonStockholdersBasic=70)
    values, late = year_values(same)
    assert values["net_income"] == 70 and "net_income" not in late  # ilk 10-K gününden beri biliniyor
    differs = annual(NetIncomeLoss=(80, "2018-02-01"), NetIncomeLossAvailableToCommonStockholdersBasic=68)
    values, late = year_values(differs)
    assert values["net_income"] == 80 and late["net_income"] == "2018-02-02"  # imtiyazlı temettü düşülmüş tutar yazılmaz


def test_capital_spending_written_as_a_negative_number_still_reduces_free_cash_flow():
    """G-1201: bazı şirketler yatırım harcaması etiketini eksi yazmış (WMB 2007: −2,868 mr); serbest nakit akışı
    işletme nakit akışı + harcama çıkıyordu."""
    values, _ = year_values(annual(NetCashProvidedByUsedInOperatingActivities=65,
                                   PaymentsToAcquirePropertyPlantAndEquipment=-12))
    assert (values["operating_cash_flow"], values["capex"], values["free_cash_flow"]) == (65, -12, 53)


def test_last_quarter_capex_is_the_nine_month_average_when_the_annual_report_counts_less():
    """G-1201: INTU yıllık raporda harcamayı dar tanımlar (74) ama 9 aylık birikim 100: yıl − 9 ay eksi ödeme olur."""
    def flow(tag, nine, year):
        return usd(fact("2016-01-01", "2016-09-30", nine, "2016-11-01"), fact(*YEAR, year, "2017-02-01", "10-K"))
    data = {"facts": {"us-gaap": {"Revenues": flow("r", 300, 500), "NetIncomeLoss": flow("n", 40, 70),
                                  "NetCashProvidedByUsedInOperatingActivities": flow("o", 60, 90),
                                  "PaymentsToAcquirePropertyPlantAndEquipment": flow("c", 100, 74)}}}
    last = by_end(sec.records(data))["2016-12-31"]["values"]
    assert last["operating_cash_flow"] == 30 and last["capex"] == pytest.approx(-100 / 3)
    assert last["free_cash_flow"] == pytest.approx(30 - 100 / 3)
    assert by_end(sec.records(data), "A")["2016-12-31"]["values"]["capex"] == -74
