"""G-951: enflasyon muhasebeli BIST tablolarında rakamların para ayı ve aynı parayla çeyrek, toplam, büyüme."""

from datetime import date

import pandas as pd
import pytest

from vela.data import fundamentals, money_month
from vela.data import fundamentals_pit as pit

TODAY = date(2026, 12, 22)
CPI = {"2022-03": 50.0, "2022-06": 60.0, "2022-09": 70.0, "2022-12": 80.0, "2023-12": 160.0, "2025-03": 340.0, "2025-06": 370.0,
       "2025-09": 400.0,
       "2025-12": 440.0, "2026-03": 500.0, "2026-06": 550.0, "2026-09": 600.0, "2026-11": 640.0}


@pytest.fixture(autouse=True)
def cpi(tmp_path, monkeypatch):
    folder = tmp_path / "makro"
    folder.mkdir()
    rows = [f"{month}-01,{value},{pd.Timestamp(month + '-01') + pd.offsets.MonthEnd(0):%Y-%m-%d}"
            for month, value in CPI.items()]
    (folder / "tufe_tr.csv").write_text("period,value,published\n" + "\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setenv("VELA_MAKRO_DIR", str(folder))
    return folder


def period(sales, opening, equity=1000.0):
    """Hasılat (birikimli), net kâr = hasılatın %10'u, özkaynak, ödenmiş sermaye ve dönem başı nakit."""
    return {"1BL": 5000.0, "3C": sales, "3Z": sales / 10, "2O": equity, "2OA": 100.0, "4CBK": opening, "4CBL": 50.0}


# Şirket her çeyrek, o çeyrek sonunun parasıyla 100 satıyor. 2025 dönemleri 2026 raporlarının parasıyla gelir:
# 9 ay 2025 ve 12 ay 2025 → Eylül 2026 parası; 2026 birikimleri kendi ayının parasıyla.
Q25 = ["2025-03", "2025-06", "2025-09", "2025-12"]


@pytest.fixture
def periods():
    def total(ends, target):
        return sum(100.0 * CPI[target] / CPI[end] for end in ends)
    return {
        (2025, 3): period(total(Q25[:1], "2026-03"), 10.0), (2025, 6): period(total(Q25[:2], "2026-06"), 11.0),
        (2025, 9): period(total(Q25[:3], "2026-09"), 12.0), (2025, 12): period(total(Q25, "2026-09"), 12.0),
        (2026, 3): period(100.0, 20.0), (2026, 6): period(total(["2026-03", "2026-06"], "2026-06"), 22.0),
        (2026, 9): period(total(["2026-03", "2026-06", "2026-09"], "2026-09"), 24.0),
    }


def fake(periods):
    def fetch(params):
        if params["financialGroup"] != "XI_29":
            return {"ok": True, "value": []}
        rows = {}
        for i in range(1, 5):
            for code, value in periods.get((params[f"year{i}"], params[f"period{i}"]), {}).items():
                rows.setdefault(code, {"itemCode": code})[f"value{i}"] = str(value)
        return {"ok": True, "value": list(rows.values())}
    return fetch


def tables(periods):
    return fundamentals.isyatirim_tables("BIMAS", fetch=fake(periods), today=TODAY)


def test_factor_is_the_index_ratio_and_carries_only_a_few_months():
    assert money_month.factor("2025-12", "2026-06") == pytest.approx(550 / 440)
    assert money_month.factor("2026-11", "2027-01") == 1.0  # endeksi henüz çıkmamış ay
    assert money_month.factor("2026-11", "2027-06") is None
    assert money_month.factor("2026-03", "2026-03") == 1.0


def test_factor_without_series_is_unknown(cpi):
    (cpi / "tufe_tr.csv").unlink()
    assert money_month.factor("2025-12", "2026-06") is None


def test_flow_months_follow_the_next_report():
    periods = {(2021, 12), (2022, 9), (2022, 12), (2023, 9), (2023, 12), (2024, 9), (2024, 12), (2025, 3), (2025, 6)}
    months = money_month.flow_months(periods, {2023: False, 2024: False})
    assert months == {(2021, 12): None, (2022, 9): None, (2022, 12): "2023-12", (2023, 9): "2024-09",
                      (2023, 12): "2024-12", (2024, 9): "2024-09", (2024, 12): "2025-06", (2025, 3): "2025-03",
                      (2025, 6): "2025-06"}
    assert set(money_month.flow_months(periods, {2023: True, 2024: True}).values()) == {None}
    assert set(money_month.flow_months(periods, {}).values()) == {None}  # yöntem anlaşılamadı: dokunma


def test_old_years_without_interims_follow_the_nearest_known_year():
    """2027'de çeyrekler 2025'ten başlar, yıllıklar 2020'den: 2022 ve 2023 yıllığının parası yine bilinir."""
    periods = {(2021, 12), (2022, 12), (2023, 12), (2024, 12), (2025, 12), (2026, 9)}
    months = money_month.flow_months(periods, {2025: False, 2026: False})
    assert months[(2021, 12)] is None
    assert (months[(2022, 12)], months[(2023, 12)], months[(2025, 12)]) == ("2023-12", "2024-12", "2026-09")
    assert money_month.is_flat({2022: True}, 2024) is None  # 2022'de herkes nominal yazdı


def test_quarters_are_subtracted_in_the_same_money(periods):
    """2026 çeyreklerinin her biri kendi parasıyla 100'dür; düz çıkarma Ç2'yi 110, Ç3'ü 119 gösterirdi."""
    raw = tables(periods)
    revenue = raw["income_quarterly"].loc["Total Revenue"]
    assert [round(v, 6) for v in revenue.iloc[-3:]] == [100.0, 100.0, 100.0]
    assert revenue[pd.Timestamp("2025-12-31")] == pytest.approx(100 * 600 / 440)  # Eylül 2026 parasıyla
    assert raw["money"]["2025-12-31"] == {"flow": "2026-09", "balance": "2026-09"}
    assert raw["money"]["2025-09-30"] == {"flow": "2026-09", "balance": "2025-09"}
    assert raw["money"]["2026-06-30"] == {"flow": "2026-06", "balance": "2026-06"}


def test_company_without_inflation_accounting_is_not_converted(periods):
    flat = {p: {**v, "4CBK": 10.0} for p, v in periods.items()}
    raw = tables(flat)
    assert raw["money"] == {}
    assert raw["income_quarterly"].loc["Total Revenue"].iloc[-1] == pytest.approx(
        flat[(2026, 9)]["3C"] - flat[(2026, 6)]["3C"])


def test_first_restated_year_end_minus_nominal_quarters():
    """2022: yıl Aralık 2023 parasıyla, ilk 9 ay nominal. Her nominal çeyrek kendi ayından çevrilip çıkarılır."""
    months = {(2022, 3): None, (2022, 6): None, (2022, 9): None, (2022, 12): "2023-12"}
    values = {(2022, 3): {"3C": 100.0}, (2022, 6): {"3C": 200.0}, (2022, 9): {"3C": 300.0}, (2022, 12): {"3C": 1.0}}
    before = money_month.previous_totals(values, months)
    assert before[(2022, 12)]["3C"] == pytest.approx(100 * 160 / 50 + 100 * 160 / 60 + 100 * 160 / 70)
    assert before[(2022, 9)] == {"3C": 200.0}
    cash = {p: {**v, "4CBL": 30.0} for p, v in values.items()}  # dönem sonu nakdi birikmez: sadece eylül değeri çevrilir
    assert money_month.previous_totals(cash, months, {"4CBL"})[(2022, 12)]["4CBL"] == pytest.approx(30 * 160 / 70)
    assert before[(2022, 3)] is None


def test_point_in_time_totals_are_in_the_newest_periods_money(periods):
    """Son 4 çeyrek, açıklanan birikimlerden elle: 9 ay 2026 + yıl 2025 − 9 ay 2025 (hepsi Eylül 2026 parası)."""
    records = pit.records_from_tables("BIMAS.IS", tables(periods))
    state = pit.state_at(records, date(2026, 12, 22))
    expected = periods[(2026, 9)]["3C"] + periods[(2025, 12)]["3C"] - periods[(2025, 9)]["3C"]
    assert state["flows"]["revenue"] == pytest.approx(expected)
    assert state["balance"]["shares"] == 100.0  # pay sayısı çevrilmez


def test_past_test_day_sees_that_days_money(periods):
    """Mart 2026'da son dönem 2025 yılıdır: rakam Eylül 2026 değil Aralık 2025 parasıyla görünür."""
    records = pit.records_from_tables("BIMAS.IS", tables(periods))
    state = pit.state_at(records, date(2026, 4, 1))
    assert state["flow_end"] == "2025-12-31"
    assert state["flows"]["revenue"] == pytest.approx(periods[(2025, 12)]["3C"] * 440 / 600)
    assert state["balance"]["equity"] == pytest.approx(1000 * 440 / 600)


def test_records_without_money_month_stay_nominal():
    """Banka, dolar bilançolu şirket ve yabancı hisse: hiçbir kayıtta para ayı yoksa hiçbir şey çevrilmez."""
    values = {key: None for key in pit.ROWS} | {"revenue": 100.0, "equity": 50.0}
    records = [{"end": f"{y}-12-31", "kind": "A", "available": f"{y + 1}-03-11", "basis": "x", "values": dict(values)}
               for y in (2024, 2025)]
    state = pit.state_at(records, date(2026, 12, 1))
    assert (state["flows"]["revenue"], state["balance"]["equity"], state["growth"]["revenue"]) == (100.0, 50.0, 0.0)


def test_merge_fills_blanks_in_the_kept_records_money():
    """Sonraki yılın raporu aynı dönemi başka parayla verir: ilk görülen kalır, boş kalem onun parasına çevrilir."""
    base = {"end": "2025-09-30", "kind": "Q", "available": "2025-11-20", "basis": "x"}
    old = {**base, "values": {"revenue": 100.0, "net_income": None, "shares": None},
           "money": {"flow": "2025-09", "balance": "2025-09"}}
    new = {**base, "values": {"revenue": 150.0, "net_income": 15.0, "shares": 7.0},
           "money": {"flow": "2026-09", "balance": "2025-09"}}
    merged, = pit.merge_records([old], [new])
    assert merged["values"] == {"revenue": 100.0, "net_income": pytest.approx(10.0), "shares": 7.0}
    assert merged["money"] == old["money"]


def test_financials_tab_shows_every_column_in_the_last_periods_money(tmp_path, periods, monkeypatch):
    real = fundamentals.isyatirim_tables
    monkeypatch.setattr(fundamentals, "isyatirim_tables", lambda company: real(company, fetch=fake(periods), today=TODAY))
    monkeypatch.setattr(fundamentals, "_yahoo_info", lambda symbol: {})
    quarterly = fundamentals.get_financials("BIMAS.IS", period="quarterly", cache_dir=tmp_path)
    revenue = next(r["values"] for r in quarterly["income"] if r["key"] == "revenue")
    assert quarterly["money_month"] == "2026-09"
    assert revenue[-3:] == pytest.approx([100 * 600 / 500, 100 * 600 / 550, 100.0])
    assert quarterly["growth"]["revenue"][-1] == pytest.approx(400 / 600 - 1)
    capital = next(r["values"] for r in quarterly["detail"]["balance"] if r["title"] == "Ödenmiş sermaye")
    assert set(capital) == {100.0}
    annual = fundamentals.get_financials("BIMAS.IS", period="annual", cache_dir=tmp_path)
    assert annual["money_month"] == "2025-12"  # yıl açıklandığı parayla
    assert next(r["values"] for r in annual["income"] if r["key"] == "revenue")[-1] == pytest.approx(
        periods[(2025, 12)]["3C"] * 440 / 600)


# ---------- G-953: enflasyon muhasebesi yapmayan BIST şirketinin büyümesi ----------

def nominal_years(basis="yasal_sure", years=(2024, 2025)):
    blank = {key: None for key in pit.ROWS}
    sales = {2021: 50.0, 2022: 100.0, 2024: 100.0, 2025: 150.0}
    return [{"end": f"{y}-12-31", "kind": "A", "available": f"{y + 1}-03-22", "basis": basis,
             "values": {**blank, "revenue": sales[y], "equity": 40.0}} for y in years]


@pytest.fixture
def cpi_2024(cpi, monkeypatch):
    monkeypatch.setattr(money_month, "_index", lambda: {**CPI, "2021-12": 40.0, "2024-12": 352.0})


def test_nominal_bist_company_growth_is_deflated_but_its_figures_are_not(cpi_2024):
    """Satış 100 → 150, TÜFE 352 → 440 (+%25): büyüme %50 değil %20."""
    state = pit.state_at(nominal_years(), date(2026, 12, 1))
    assert state["growth"]["revenue"] == pytest.approx(20.0)
    assert (state["flows"]["revenue"], state["balance"]["equity"], state["before"]["flows"]["revenue"]) == (150.0, 40.0, 100.0)


def test_growth_stays_nominal_abroad_in_other_currencies_and_before_2022(cpi_2024):
    day = date(2026, 12, 1)
    assert pit.state_at(nominal_years("aciklama"), day)["growth"]["revenue"] == pytest.approx(50.0)
    assert pit.state_at(nominal_years(), day, real_growth=False)["growth"]["revenue"] == pytest.approx(50.0)
    assert pit.state_at(nominal_years(years=(2021,)), day)["deflated"] is False
    assert pit.state_at(nominal_years(years=(2021, 2022)), day)["deflated"] is True


def test_shown_inputs_reproduce_the_deflated_growth(cpi_2024):
    prices = pd.DataFrame({"close": [10.0]}, index=pd.DatetimeIndex(["2026-12-01"]))
    inputs = pit.inputs_on_last_bar(nominal_years(), prices, ratio="satis_buyume")
    assert (inputs["satis"], inputs["onceki_satis"]) == (pytest.approx(150.0), pytest.approx(125.0))


def test_shown_inputs_when_the_deflated_total_changes_sign(cpi_2024):
    """Eski çeyrekteki zarar enflasyonla büyür: nominal kâr artı, arındırılmış toplam eksi olabilir."""
    blank = {key: None for key in pit.ROWS}
    ends = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
    base = ["2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30"]
    records = [{"end": e, "kind": "Q", "available": "2026-11-20", "basis": "yasal_sure", "values": {**blank, "net_income": v}}
               for e, v in [*zip(base, [10.0] * 4), *zip(ends, [-100.0, 40.0, 40.0, 40.0])]]
    prices = pd.DataFrame({"close": [10.0]}, index=pd.DatetimeIndex(["2026-12-01"]))
    inputs = pit.inputs_on_last_bar(records, prices, ratio="kar_buyume")
    assert inputs["net_kar"] < 0 < inputs["onceki_net_kar"]
    assert (inputs["net_kar"] / inputs["onceki_net_kar"] - 1) * 100 == pytest.approx(inputs["kar_buyume"])
    assert pit.inputs_on_last_bar(records, prices, ratio="fk")["net_kar"] == pytest.approx(20.0)


def test_financials_tab_deflates_growth_of_nominal_company(tmp_path, periods, monkeypatch):
    flat = {p: {**v, "4CBK": 10.0} for p, v in periods.items()}
    real = fundamentals.isyatirim_tables
    monkeypatch.setattr(fundamentals, "isyatirim_tables", lambda company: real(company, fetch=fake(flat), today=TODAY))
    monkeypatch.setattr(fundamentals, "_yahoo_info", lambda symbol: {})
    data = fundamentals.get_financials("BIMAS.IS", period="quarterly", cache_dir=tmp_path)
    revenue = next(r["values"] for r in data["income"] if r["key"] == "revenue")
    assert data["money_month"] is None and data["real_growth"] is True
    assert data["growth"]["revenue"][-1] == pytest.approx(revenue[-1] / (revenue[-5] * 600 / 400) - 1)


def test_records_of_an_older_version_are_not_deflated(cpi_2024, tmp_path, monkeypatch):
    """Eski sürüm kayıtta para ayı yazmaz ama geçen yıl zaten çevrilmiş olabilir: ikinci kez arındırılmaz."""
    prices = pd.DataFrame({"close": [10.0], "raw_close": [10.0]}, index=pd.DatetimeIndex(["2026-12-01"]))
    seen = {}
    for version in (pit.ROWS_VERSION - 1, pit.ROWS_VERSION):
        data = {"records": nominal_years(), "rows": version, "currency": {"price": "TRY", "financial": "TRY"}}
        monkeypatch.setattr(pit, "load", lambda *a, _data=data, **k: _data)
        inputs = {i["key"]: i["value"] for i in pit.ratio_inputs("X.IS", prices, "satis_buyume")}
        growth = pit.on_bars(data["records"], prices, real_growth=pit.current_rows(data))["fin_satis_buyume"].iloc[-1]
        assert (inputs["satis"] / inputs["onceki_satis"] - 1) * 100 == pytest.approx(growth)
        seen[version] = growth
    assert seen == {pit.ROWS_VERSION - 1: pytest.approx(50.0), pit.ROWS_VERSION: pytest.approx(20.0)}
