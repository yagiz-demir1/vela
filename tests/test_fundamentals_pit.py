"""Nokta-zamanlı finansal veri (G-284): açıklanma günü, TTM, günlük oranlar ve geleceğe bakmama."""

import json
import os
from datetime import date

import numpy as np
import pandas as pd
import pytest

from vela.data import fundamentals_pit as pit


def record(end, kind, available, **values):
    base = {key: None for key in pit.ROWS}
    base.update(values)
    return {"end": end, "kind": kind, "available": available, "basis": "test", "values": base}


def quarters(year_values, available_lag=45, shares=100.0):
    """[(dönem sonu, net kâr, hasılat)] → çeyrek kayıtları; açıklanma dönem sonundan `available_lag` gün sonra."""
    out = []
    for end, ni, revenue in year_values:
        available = (pd.Timestamp(end) + pd.Timedelta(days=available_lag)).date().isoformat()
        out.append(record(end, "Q", available, net_income=ni, revenue=revenue, ebitda=ni * 2, equity=1000.0,
                          total_debt=200.0, cash=50.0, shares=shares))
    return out


EIGHT = quarters([("2023-03-31", 10, 100), ("2023-06-30", 10, 100), ("2023-09-30", 10, 100),
                  ("2023-12-31", 10, 100), ("2024-03-31", 20, 120), ("2024-06-30", 20, 120),
                  ("2024-09-30", 20, 120), ("2024-12-31", 20, 120)])


def daily_prices(start="2023-01-02", end="2025-06-30", price=10.0):
    index = pd.bdate_range(start, end)
    close = pd.Series(price, index=index)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0,
                         "raw_close": close})


# ---------- Açıklanma günü ----------

def test_bist_available_uses_legal_deadline_plus_pad():
    assert pit.bist_available(date(2025, 3, 31)) == date(2025, 5, 21)  # 40 + 10 + 1
    assert pit.bist_available(date(2025, 6, 30)) == date(2025, 8, 30)  # 50 + 10 + 1
    assert pit.bist_available(date(2025, 12, 31)) == date(2026, 3, 22)  # 70 + 10 + 1


def test_bist_known_extension_is_used():
    assert pit.bist_available(date(2024, 3, 31)) == date(2024, 7, 2)  # 21.06.2024 + 11


def test_market_available_from_earnings_date_next_day():
    day, basis = pit.market_available(date(2025, 3, 31), "Q", [date(2025, 1, 30), date(2025, 5, 1)])
    assert (day, basis) == (date(2025, 5, 2), "aciklama")


def test_market_available_without_earnings_is_late_guess():
    assert pit.market_available(date(2025, 3, 31), "Q", []) == (date(2025, 6, 29), "tahmini")
    assert pit.market_available(date(2025, 12, 31), "A", None) == (date(2026, 4, 30), "tahmini")
    # pencere dışındaki açıklama (120 günden sonra) o döneme sayılmaz
    assert pit.market_available(date(2025, 3, 31), "Q", [date(2025, 9, 1)])[1] == "tahmini"


# ---------- Tablolar → kayıtlar ----------

def test_records_from_tables_reads_items_and_dates():
    columns = [pd.Timestamp("2025-03-31"), pd.Timestamp("2025-06-30")]
    income = pd.DataFrame({columns[0]: [100.0, 10.0], columns[1]: [110.0, 12.0]}, index=["Total Revenue", "Net Income"])
    balance = pd.DataFrame({columns[0]: [500.0, 50.0], columns[1]: [520.0, 50.0]},
                           index=["Stockholders Equity", "Ordinary Shares Number"])
    raw = {"income_quarterly": income, "balance_quarterly": balance}
    records = pit.records_from_tables("THYAO.IS", raw)
    assert [r["end"] for r in records] == ["2025-03-31", "2025-06-30"]
    assert records[1]["values"]["net_income"] == 12.0 and records[1]["values"]["shares"] == 50.0
    assert records[0]["available"] == "2025-05-21" and records[0]["basis"] == "yasal_sure"


def test_merge_keeps_first_seen_values_and_adds_new_periods():
    old = [record("2024-12-31", "A", "2025-03-01", net_income=10.0)]
    new = [record("2024-12-31", "A", "2025-03-01", net_income=99.0, revenue=5.0),
           record("2025-12-31", "A", "2026-03-01", net_income=20.0)]
    merged = pit.merge_records(old, new)
    assert merged[0]["values"]["net_income"] == 10.0  # o gün bilinen rakam
    assert merged[0]["values"]["revenue"] == 5.0  # boş kalem dolar
    assert merged[1]["end"] == "2025-12-31"


# ---------- Duruma göre TTM ----------

def test_period_invisible_before_available_day():
    state = pit.state_at(EIGHT, date(2025, 2, 13))  # 2024-12-31 + 45 = 2025-02-14
    assert state["flow_end"] == "2024-09-30"
    assert pit.state_at(EIGHT, date(2025, 2, 14))["flow_end"] == "2024-12-31"
    assert pit.state_at(EIGHT, date(2023, 5, 14)) is None  # ilk çeyrek 15.05.2023'te açıklanıyor


def test_ttm_sums_last_four_quarters_and_growth_vs_year_before():
    state = pit.state_at(EIGHT, date(2025, 3, 1))
    assert state["flows"]["net_income"] == 80 and state["flows"]["revenue"] == 480
    assert state["growth"]["net_income"] == pytest.approx(100.0)  # 80 / 40 − 1
    assert state["growth"]["revenue"] == pytest.approx(20.0)


def test_missing_quarter_breaks_ttm():
    gap = [r for r in EIGHT if r["end"] != "2024-06-30"]
    state = pit.state_at(gap, date(2025, 3, 1))
    assert state["flow_end"] is None and state["flows"]["net_income"] is None


def test_newer_annual_wins_over_older_ttm():
    records = EIGHT[:4] + [record("2024-12-31", "A", "2025-02-01", net_income=50.0, revenue=400.0)]
    state = pit.state_at(records, date(2025, 2, 1))
    assert state["flow_end"] == "2024-12-31" and state["flows"]["net_income"] == 50.0


# ---------- Günlük oranlar ----------

def test_on_bars_ratios_by_hand():
    prices = daily_prices()
    out = pit.on_bars(EIGHT, prices)
    row = out.loc[pd.Timestamp("2025-03-03")]
    # piyasa değeri 10 × 100 = 1000; TTM net kâr 80 → F/K 12,5; PD/DD 1000/1000 = 1
    assert row["fin_fk"] == pytest.approx(12.5)
    assert row["fin_pddd"] == pytest.approx(1.0)
    assert row["fin_net_marj"] == pytest.approx(80 / 480 * 100)
    assert row["fin_roe"] == pytest.approx(8.0)
    assert row["fin_fd_favok"] == pytest.approx((1000 + 150) / 160)
    assert row["fin_borc_ozk"] == pytest.approx(0.2)
    assert row["fin_kar_buyume"] == pytest.approx(100.0)
    assert np.isnan(out.loc[pd.Timestamp("2023-05-12"), "fin_fk"])  # henüz 4 çeyrek yok


def test_on_bars_no_lookahead_when_future_periods_change():
    """Gelecekte açıklanacak dönemin rakamı değişince geçmiş günlerin değeri değişmez."""
    prices = daily_prices()
    cut = pd.Timestamp("2024-09-01")
    changed = [dict(r, values={**r["values"], "net_income": 999.0, "equity": 1.0})
               if pd.Timestamp(r["available"]) > cut else r for r in EIGHT]
    a = pit.on_bars(EIGHT, prices).loc[:cut]
    b = pit.on_bars(changed, prices).loc[:cut]
    pd.testing.assert_frame_equal(a, b)
    assert not pit.on_bars(changed, prices).loc[cut:].equals(pit.on_bars(EIGHT, prices).loc[cut:])


def test_on_bars_same_on_truncated_prices():
    """Fiyat t gününde kesilince ilk t günün değerleri bütün veriyle aynı."""
    prices = daily_prices()
    prices["close"] = np.linspace(5, 15, len(prices))
    prices["raw_close"] = prices["close"]
    full = pit.on_bars(EIGHT, prices)
    for k in (300, 420, 500):
        pd.testing.assert_frame_equal(pit.on_bars(EIGHT, prices.iloc[:k]), full.iloc[:k])


def test_split_after_period_end_keeps_market_cap():
    """Dönem sonundan sonra 2'ye 1 bölünme: ham fiyat yarıya iner, pay sayısı açıklanmadan da F/K sıçramaz."""
    prices = daily_prices("2024-10-01", "2025-06-30")
    split = pd.Timestamp("2025-03-10")
    prices.loc[prices.index >= split, "raw_close"] = 5.0  # düzeltilmiş kapanış 10'da sabit
    out = pit.on_bars(EIGHT, prices)
    before = out.loc[pd.Timestamp("2025-03-07"), "fin_fk"]
    after = out.loc[pd.Timestamp("2025-03-11"), "fin_fk"]
    assert before == pytest.approx(after) == pytest.approx(12.5)


def test_loss_gives_empty_pe():
    records = quarters([("2024-03-31", -5, 100), ("2024-06-30", -5, 100), ("2024-09-30", -5, 100),
                        ("2024-12-31", -5, 100)])
    out = pit.on_bars(records, daily_prices("2024-01-02", "2025-06-30"))
    row = out.loc[pd.Timestamp("2025-03-03")]
    assert np.isnan(row["fin_fk"]) and row["fin_net_marj"] == pytest.approx(-5.0)


def test_intraday_bars_use_utc_date():
    index = pd.date_range("2024-09-02 10:00", "2025-02-14 22:00", freq="6h", tz="UTC")
    close = pd.Series(10.0, index=index)
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0,
                           "raw_close": close})
    out = pit.on_bars(EIGHT, prices)
    # 13.02'de son dönem 2024-09-30 (TTM 70), 14.02'de 2024-12-31 (TTM 80)
    assert out.loc[pd.Timestamp("2025-02-13 22:00", tz="UTC"), "fin_fk"] == pytest.approx(1000 / 70)
    assert out.loc[pd.Timestamp("2025-02-14 04:00", tz="UTC"), "fin_fk"] == pytest.approx(1000 / 80)


# ---------- Önbellek ----------

def test_load_caches_and_offline_read(tmp_path):
    calls = []

    def source(symbol, first):
        calls.append(first)
        column = pd.Timestamp("2025-03-31")
        income = pd.DataFrame({column: [10.0]}, index=["Net Income"])
        return {"income_quarterly": income, "source": "Sahte"}, [date(2025, 4, 25)]

    first = pit.load("AAPL", cache_dir=tmp_path, source=source)
    assert first["records"][0]["available"] == "2025-04-26" and first["source"] == "Sahte"
    again = pit.load("AAPL", cache_dir=tmp_path, source=source)
    assert again == first and calls == [True]
    assert pit.load("MSFT", cache_dir=tmp_path, refresh=False)["records"] == []  # ağsız: boş
    second = pit.load("AAPL", cache_dir=tmp_path, source=source, max_age_days=0)
    assert calls == [True, False] and len(second["records"]) == 1


def test_coverage_summary():
    summary = pit.coverage(EIGHT)
    assert summary["first"] == "2023-05-15" and summary["quarters"] == 8 and summary["years"] == 0


# ---------- İnceleme düzeltmeleri ----------

def test_year_counts_make_full_groups_of_four():
    """İş Yatırım 4'ten az dönemli isteğe boş döner: ilk ve yenileme istekleri hep tam 4 dönem."""
    from vela.data import fundamentals

    sizes = []

    def fetch(params):
        sizes.append(sum(1 for key in params if key.startswith("year")))
        return {"ok": True, "value": [{"itemCode": "1BL", "value1": "1", "value2": "1", "value3": "1", "value4": "1"}]}

    for years in (pit.PIT_YEARS, pit.REFRESH_YEARS):
        sizes.clear()
        fundamentals.isyatirim_tables("THYAO", fetch=fetch, today=date(2026, 12, 8), annual_years=years,
                                      quarter_years=years)
        assert sizes and set(sizes) == {4}


def test_long_history_is_retried_until_it_arrives(tmp_path):
    asked = []
    column = pd.Timestamp("2025-03-31")
    income = pd.DataFrame({column: [10.0]}, index=["Net Income"])

    def source(symbol, first):
        asked.append(first)
        return {"income_quarterly": income, "source": "Yahoo" if len(asked) == 1 else "İş Yatırım"}, []

    pit.load("THYAO.IS", cache_dir=tmp_path, source=source)  # İş Yatırım okunamadı: Yahoo'ya düştü
    pit.load("THYAO.IS", cache_dir=tmp_path, source=source, max_age_days=0)  # uzun geçmiş yeniden istenir
    third = pit.load("THYAO.IS", cache_dir=tmp_path, source=source, max_age_days=0)
    assert asked == [True, True, False] and third["full"]


def test_price_scale_by_currency():
    assert pit.price_scale("BP.L", {"price": "GBp", "financial": "GBP"}, "GBP") == 0.01
    assert pit.price_scale("BP.L", None, "GBP") == 0.01  # bilgi yoksa Londra fiyatı peni sayılır
    assert pit.price_scale("AAPL", {"price": "USD", "financial": "USD"}, "USD") == 1.0
    assert pit.price_scale("TSM", {"price": "USD", "financial": "TWD"}, "USD") is None


def test_different_currency_leaves_market_ratios_empty_but_margins_work():
    out = pit.on_bars(EIGHT, daily_prices(), price_scale=None)
    row = out.loc[pd.Timestamp("2025-03-03")]
    assert np.isnan(row["fin_fk"]) and np.isnan(row["fin_pddd"]) and np.isnan(row["fin_fd_favok"])
    assert row["fin_net_marj"] == pytest.approx(80 / 480 * 100)


def test_pence_prices_are_scaled_to_pounds():
    out = pit.on_bars(EIGHT, daily_prices(price=1000.0), price_scale=0.01)  # 1000 peni = 10 sterlin
    assert out.loc[pd.Timestamp("2025-03-03"), "fin_fk"] == pytest.approx(12.5)


def test_without_raw_close_market_ratios_are_empty():
    prices = daily_prices().drop(columns="raw_close")
    out = pit.on_bars(EIGHT, prices)
    assert out["fin_fk"].isna().all() and out["fin_roe"].notna().any()


def test_balance_items_come_from_newest_record_that_has_them():
    records = [dict(r, values=dict(r["values"])) for r in EIGHT]
    records[-1]["values"].update(equity=None, shares=None, total_debt=None, cash=None)  # bilanço bir çeyrek geride
    out = pit.on_bars(records, daily_prices())
    row = out.loc[pd.Timestamp("2025-03-03")]
    assert row["fin_fk"] == pytest.approx(12.5) and row["fin_pddd"] == pytest.approx(1.0)


# ---------- G-371: ek oranlar ----------

def test_extra_ratios_by_hand():
    records = [dict(r, values=dict(r["values"], gross_profit=r["values"]["revenue"] / 2, free_cash_flow=5.0,
                                   total_assets=2000.0, current_assets=300.0, current_liabilities=200.0))
               for r in EIGHT]
    row = pit.on_bars(records, daily_prices()).loc[pd.Timestamp("2025-03-03")]
    # TTM net kâr 80, hasılat 480, brüt kâr 240, serbest nakit 20; piyasa değeri 1000; kâr büyümesi %100
    assert row["fin_roa"] == pytest.approx(4.0)
    assert row["fin_brut_marj"] == pytest.approx(50.0)
    assert row["fin_brut_varlik"] == pytest.approx(12.0)  # G-1013: 240 / 2000
    assert row["fin_fcf_verim"] == pytest.approx(2.0)
    assert row["fin_peg"] == pytest.approx(12.5 / 100)
    assert row["fin_cari_oran"] == pytest.approx(1.5)


def test_peg_empty_when_earnings_shrink_and_extra_ratios_empty_without_items():
    shrinking = quarters([("2023-03-31", 20, 100), ("2023-06-30", 20, 100), ("2023-09-30", 20, 100),
                          ("2023-12-31", 20, 100), ("2024-03-31", 10, 100), ("2024-06-30", 10, 100),
                          ("2024-09-30", 10, 100), ("2024-12-31", 10, 100)])
    row = pit.on_bars(shrinking, daily_prices()).loc[pd.Timestamp("2025-03-03")]
    assert row["fin_fk"] == pytest.approx(25.0)
    for name in ("peg", "roa", "brut_marj", "brut_varlik", "fcf_verim", "cari_oran"):
        assert np.isnan(row[f"fin_{name}"]), name


def test_gross_profit_above_sales_is_not_used_against_assets():
    """G-1013, gerçek veri (SAHOL, IBKR): finans payı büyük şirkette brüt kâr satıştan büyük yazılıyor; ölçü boş kalır."""
    records = [dict(r, values=dict(r["values"], gross_profit=r["values"]["revenue"] * 1.4, total_assets=2000.0))
               for r in EIGHT]
    row = pit.on_bars(records, daily_prices()).loc[pd.Timestamp("2025-03-03")]
    assert np.isnan(row["fin_brut_varlik"]) and row["fin_roa"] == pytest.approx(4.0)


def test_records_read_cashflow_and_current_items():
    column = pd.Timestamp("2025-03-31")
    raw = {"income_quarterly": pd.DataFrame({column: [100.0, 40.0]}, index=["Total Revenue", "Gross Profit"]),
           "balance_quarterly": pd.DataFrame({column: [500.0, 120.0, 80.0]},
                                             index=["Total Assets", "Current Assets", "Current Liabilities"]),
           "cashflow_quarterly": pd.DataFrame({column: [7.0]}, index=["Free Cash Flow"])}
    values = pit.records_from_tables("AAPL", raw)[0]["values"]
    assert (values["gross_profit"], values["total_assets"], values["current_assets"], values["current_liabilities"],
            values["free_cash_flow"]) == (40.0, 500.0, 120.0, 80.0, 7.0)


def test_old_cache_without_new_items_is_downloaded_again_with_long_history(tmp_path):
    calls = []

    def source(symbol, first):
        calls.append(first)
        column = pd.Timestamp("2025-03-31")
        return {"income_quarterly": pd.DataFrame({column: [10.0, 4.0]}, index=["Net Income", "Gross Profit"]),
                "source": "İş Yatırım"}, []

    old = {"symbol": "THYAO.IS", "source": "İş Yatırım", "full": True, "updated": "2026-12-11T10:00:00",
           "records": [record("2025-03-31", "Q", "2025-05-21", net_income=10.0)]}
    (tmp_path / "THYAO.IS_pit.json").write_text(json.dumps(old), encoding="utf-8")
    fresh = pit.load("THYAO.IS", cache_dir=tmp_path, source=source)
    assert calls == [True]  # günü dolmamış olsa da yeni kalemler için uzun geçmiş yeniden istendi
    assert fresh["records"][0]["values"]["gross_profit"] == 4.0 and fresh["rows"] == pit.ROWS_VERSION
    pit.load("THYAO.IS", cache_dir=tmp_path, source=source)
    assert calls == [True]  # sonra önbellekten


# ---------- G-372: Piotroski F ve Altman Z ----------

def annual(end, available, **values):
    return record(end, "A", available, **values)


GOOD_YEAR = dict(net_income=10.0, operating_cash_flow=15.0, revenue=100.0, gross_profit=40.0, total_assets=200.0,
                 total_debt=40.0, current_assets=80.0, current_liabilities=40.0, shares=100.0, equity=120.0,
                 operating_income=14.0, total_liabilities=80.0, retained_earnings=50.0, cash=10.0, ebitda=20.0)


def test_piotroski_all_nine_points_by_hand():
    weak = dict(GOOD_YEAR, net_income=5.0, revenue=90.0, gross_profit=30.0, total_debt=50.0, current_assets=60.0,
                shares=100.0)
    records = [annual("2023-12-31", "2024-04-30", **weak), annual("2024-12-31", "2025-04-30", **GOOD_YEAR)]
    out = pit.on_bars(records, daily_prices())
    assert out.loc[pd.Timestamp("2025-05-02"), "fin_piotroski"] == 9.0
    # ilk yıl: karşılaştıracak önceki yıl yok → boş
    assert np.isnan(out.loc[pd.Timestamp("2024-05-02"), "fin_piotroski"])


def test_piotroski_counts_failures_and_needs_every_item():
    worse = dict(GOOD_YEAR, net_income=-5.0, operating_cash_flow=-1.0, shares=120.0)
    records = [annual("2023-12-31", "2024-04-30", **GOOD_YEAR), annual("2024-12-31", "2025-04-30", **worse)]
    row = pit.on_bars(records, daily_prices()).loc[pd.Timestamp("2025-05-02")]
    # sadece OCF > net kâr (−1 > −5) puan alır; borç, cari, marj ve devir aynı kaldığı için iyileşme sayılmaz → 1
    assert row["fin_piotroski"] == 1.0
    bank = [annual("2023-12-31", "2024-04-30", **dict(GOOD_YEAR, current_assets=None)),
            annual("2024-12-31", "2025-04-30", **dict(GOOD_YEAR, current_assets=None))]
    assert np.isnan(pit.on_bars(bank, daily_prices()).loc[pd.Timestamp("2025-05-02"), "fin_piotroski"])


def test_altman_z_by_hand_and_no_lookahead():
    records = [annual("2024-12-31", "2025-04-30", **GOOD_YEAR)]
    out = pit.on_bars(records, daily_prices())
    # piyasa değeri 10 × 100 = 1000
    expected = 1.2 * 40 / 200 + 1.4 * 50 / 200 + 3.3 * 14 / 200 + 0.6 * 1000 / 80 + 1.0 * 100 / 200
    assert out.loc[pd.Timestamp("2025-05-02"), "fin_altman_z"] == pytest.approx(expected)
    assert np.isnan(out.loc[pd.Timestamp("2025-04-29"), "fin_altman_z"])  # açıklanmadan önce boş


def test_score_items_are_read_from_tables():
    column = pd.Timestamp("2025-12-31")
    raw = {"income_annual": pd.DataFrame({column: [12.0]}, index=["Operating Income"]),
           "balance_annual": pd.DataFrame({column: [70.0, 30.0]},
                                          index=["Total Liabilities Net Minority Interest", "Retained Earnings"]),
           "cashflow_annual": pd.DataFrame({column: [9.0]}, index=["Operating Cash Flow"])}
    values = pit.records_from_tables("AAPL", raw)[0]["values"]
    assert (values["operating_income"], values["total_liabilities"], values["retained_earnings"],
            values["operating_cash_flow"]) == (12.0, 70.0, 30.0, 9.0)
def test_fiscal_quarters_spilling_into_next_month_are_consecutive():
    """52/53 haftalık mali yıl (Apple): çeyrekler 1 Nis, 1 Tem, 30 Eyl, 30 Ara biter; TTM yine 4 çeyrek."""
    records = quarters([("2023-04-01", 10, 100), ("2023-07-01", 10, 100), ("2023-09-30", 10, 100),
                        ("2023-12-30", 10, 100)])
    state = pit.state_at(records, date(2024, 3, 1))
    assert state["flows"]["net_income"] == 40


def test_piotroski_without_debt_in_both_years_counts_debt_as_zero():
    """Borçsuz şirket (iki yılda da borç kalemi yok): skor boş kalmaz, borç ölçütü puan almaz."""
    weak = dict(GOOD_YEAR, net_income=5.0, revenue=90.0, gross_profit=30.0, current_assets=60.0, total_debt=None)
    records = [annual("2023-12-31", "2024-04-30", **weak),
               annual("2024-12-31", "2025-04-30", **dict(GOOD_YEAR, total_debt=None))]
    assert pit.on_bars(records, daily_prices()).loc[pd.Timestamp("2025-05-02"), "fin_piotroski"] == 8.0


def test_old_version_stays_marked_until_the_long_source_answers(tmp_path):
    """G-950: sürüm yükselince İş Yatırım'a ulaşılamayıp Yahoo gelirse eski kayıt "düzeldi" sayılmaz; 1 saat sonra
    yeniden denenir ve İş Yatırım gelince yeni rakam öne geçer."""
    answers, calls = ["Yahoo", "İş Yatırım"], []

    def source(symbol, first):
        name = answers[len(calls)]
        calls.append(first)
        column = pd.Timestamp("2025-12-31")
        return {"income_annual": pd.DataFrame({column: [955.0]}, index=["Total Revenue"]), "source": name}, []

    old = {"symbol": "THYAO.IS", "source": "İş Yatırım (gece)", "full": True, "rows": pit.ROWS_VERSION - 1,
           "records": [record("2025-12-31", "A", "2026-03-22", revenue=1188.0)]}
    path = tmp_path / "THYAO.IS_pit.json"
    path.write_text(json.dumps(old), encoding="utf-8")
    first = pit.load("THYAO.IS", cache_dir=tmp_path, source=source)
    assert first["rows"] == pit.ROWS_VERSION - 1
    pit.load("THYAO.IS", cache_dir=tmp_path, source=source)
    assert len(calls) == 1  # bir saat dolmadan yeniden denenmez
    hours_ago = path.stat().st_mtime - 2 * 3600
    os.utime(path, (hours_ago, hours_ago))
    fixed = pit.load("THYAO.IS", cache_dir=tmp_path, source=source)
    assert calls == [True, True] and fixed["rows"] == pit.ROWS_VERSION
    assert fixed["records"][0]["values"]["revenue"] == 955.0


def test_bist_record_without_any_share_count_is_not_complete():
    """G-1174: sigorta şirketinin eski kaydında pay sayısı yok; eksik sayılır ki uzun geçmiş pay sayısıyla baştan insin."""
    record = {"end": "2025-12-31", "kind": "A", "values": {"equity": 5.0}}
    item = {"full": True, "rows": pit.ROWS_VERSION, "long": True, "records": [record]}
    assert not pit.complete("TURSG.IS", item)
    assert pit.complete("TURSG.IS", {**item, "share_rule": pit.SHARE_RULE})  # bir kez denendi: döngüye girmez
    record["values"]["shares"] = 10.0e9
    assert pit.complete("TURSG.IS", item)


def test_ebitda_is_estimated_from_annual_depreciation_between_annual_reports():
    """G-1195: çeyreklik amortisman yoksa FAVÖK = son 12 ay faaliyet kârı + son yıllık amortisman; işaretli."""
    def record(end, kind, operating, ebitda=None, available=None):
        values = {"revenue": operating * 4, "net_income": operating / 2, "operating_income": operating, "ebitda": ebitda}
        return {"end": end, "kind": kind, "available": available or end, "basis": "sec_basvuru", "values": values}

    records = [record("2024-12-31", "A", 400.0, 520.0, "2025-02-01")]  # yıllık amortisman 120
    records += [record(end, "Q", 100.0 + 10 * i) for i, end in enumerate(("2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"))]
    records += [record("2025-03-31", "Q", 150.0, None, "2025-05-01")]
    exact = pit.state_at(records, date(2025, 3, 1))
    assert exact["flows"]["ebitda"] == 520.0 and exact["estimated"] == ()  # yıl sonu: rapordaki kesin değer
    later = pit.state_at(records, date(2025, 6, 1))
    assert later["flows"]["ebitda"] == pytest.approx(110.0 + 120.0 + 130.0 + 150.0 + 120.0)
    assert later["estimated"] == ("ebitda",)
    no_annual = [r for r in records if r["kind"] == "Q"]  # yıllık amortisman da yok: tahmin yok, boş kalır
    assert pit.state_at(no_annual, date(2025, 6, 1))["flows"]["ebitda"] is None
    old = [record("2022-12-31", "A", 400.0, 520.0, "2023-02-01"), *no_annual]  # çok eski yıllık kullanılmaz
    assert pit.state_at(old, date(2025, 6, 1))["flows"]["ebitda"] is None
    yahoo = [{**r, "basis": "yasal_sure"} for r in records]  # Yahoo'nun FAVÖK'ü başka tanım: tahmin yok
    assert pit.state_at(yahoo, date(2025, 6, 1))["flows"]["ebitda"] is None
