"""Yanlış ölçekli bilanço dönemleri ve kuruluş bilançoları (G-1090). Sayılar gerçek kayıtlardan alındı."""

import json

from vela.data import fundamentals_pit, statement_scale

QUARTERS = ("2010-03-31", "2010-06-30", "2010-09-30", "2010-12-31", "2011-03-31", "2011-06-30", "2011-09-30")


def record(end, kind="Q", **values):
    return {"end": end, "kind": kind, "available": end, "basis": "sec_basvuru", "values": values}


def company(**changed):
    """Yedi çeyrek: toplam varlık 7 milyar, ciro 1 milyar dolayında; `changed`: {dönem: kalemler}."""
    rows = [record(end, revenue=1.0e9 + i * 1e7, net_income=7.0e7, total_assets=7.0e9 + i * 1e8, equity=2.2e9,
                   total_liabilities=4.8e9 + i * 1e8, current_assets=1.0e9, current_liabilities=1.1e9, cash=1.5e8,
                   total_debt=2.3e9, shares=9.0e7) for i, end in enumerate(QUARTERS)]
    return [record(r["end"], **changed[r["end"]]) if r["end"] in changed else r for r in rows]


def values(records, end, kind="Q"):
    return next(r["values"] for r in records if r["end"] == end and r["kind"] == kind)


def test_period_written_in_thousands_is_scaled_back():  # ATO 31.12.2010
    wrong = dict(revenue=None, net_income=73997.0, total_assets=7221623.0, equity=2274853.0, total_liabilities=4946770.0,
                 current_assets=1263255.0, current_liabilities=1460426.0, cash=129892.0, total_debt=2407746.0, shares=90648911.0)
    got = values(statement_scale.repair(company(**{"2010-12-31": wrong})), "2010-12-31")
    assert got["total_assets"] == 7221623000.0 and got["net_income"] == 73997000.0 and got["cash"] == 129892000.0
    assert got["shares"] == 90648911.0  # pay sayısı para değil


def test_period_written_in_millions_is_scaled_back():  # KMB 31.03.2010; yalnız gelir kalemleri olan kayıt da
    wrong = dict(revenue=1035.0, net_income=84.0, total_assets=7297.0, equity=2396.0, total_liabilities=4901.0, cash=169.0)
    flows = dict(revenue=1093.0, net_income=107.0, cash=192.0)
    got = statement_scale.repair(company(**{"2010-12-31": wrong, "2011-03-31": flows}))
    assert values(got, "2010-12-31")["total_assets"] == 7297.0e6 and values(got, "2010-12-31")["revenue"] == 1035.0e6
    assert values(got, "2011-03-31") == dict(revenue=1093.0e6, net_income=107.0e6, cash=192.0e6)


def test_founding_balance_sheets_are_emptied_but_real_flows_stay():  # SW, FTI, ETN: art arda da gelir
    shell = dict(revenue=2.9e9, net_income=1.0e8, total_assets=111.0, equity=111.0, total_liabilities=0.0, cash=111.0)
    got = statement_scale.repair(company(**{"2010-03-31": shell, "2010-06-30": {**shell, "total_assets": 108.0}}))
    for end in ("2010-03-31", "2010-06-30"):
        row = values(got, end)
        assert row["total_assets"] is None and row["equity"] is None and row["cash"] is None
        assert row["revenue"] == 2.9e9 and row["net_income"] == 1.0e8


def test_shell_that_happens_to_fit_after_scaling_is_not_scaled():  # SW 30.06.2024: 26.762 dolar, tamamı nakit
    shell = dict(revenue=1.0e9, total_assets=7000.0, cash=7000.0, equity=3000.0, total_liabilities=4000.0)
    assert values(statement_scale.repair(company(**{"2010-12-31": shell})), "2010-12-31")["total_assets"] is None
    odd = dict(revenue=0.0, total_assets=7134086.0, total_liabilities=29835011.0, equity=-16700925.0, cash=135.0)  # PRGO
    assert values(statement_scale.repair(company(**{"2010-12-31": odd})), "2010-12-31")["total_assets"] is None


def test_revenue_read_from_a_wrong_line_is_emptied_alone():  # NWS 30.09.2018: 12 milyon (komşuları 2,7 milyar)
    rows = company()
    rows[3] = record("2010-12-31", **{**rows[3]["values"], "revenue": 4.0e6})
    got = values(statement_scale.repair(rows), "2010-12-31")
    assert got["revenue"] is None and got["total_assets"] == rows[3]["values"]["total_assets"]


def test_small_profit_and_cash_flow_are_real():  # GILD 2018 4. çeyrek kârı gerçekten 3 milyon dolardı
    rows = company()
    rows[3] = record("2010-12-31", **{**rows[3]["values"], "net_income": 3.0e6, "cash": 2.0e5})
    assert statement_scale.repair(rows) is rows


def test_annual_revenue_and_the_quarter_derived_from_it():  # SHA0.DE 2025: yıllık 23,5 milyon; 4. çeyrek −17,6 milyar
    years = [record(f"{y}-12-31", "A", revenue=r, total_assets=2.1e10) for y, r in
             ((2022, 1.58e10), (2023, 1.63e10), (2024, 1.82e10), (2025, 2.3492e7))]
    quarters = [record(end, revenue=r, total_assets=2.1e10) for end, r in
                (("2025-03-31", 5.9e9), ("2025-06-30", 5.9e9), ("2025-09-30", 5.848508e9),
                 ("2025-12-31", 2.3492e7 - 17.648508e9 - 2.3492e7), ("2026-03-31", 5.764e9), ("2026-06-30", 5.903e9))]
    got = statement_scale.repair(years + quarters)
    assert values(got, "2025-12-31", "A")["revenue"] == 2.3492e10
    assert abs(values(got, "2025-12-31")["revenue"] - 5.82e9) < 1e6


def test_sound_company_and_growing_company_are_untouched():
    rows = company()
    assert statement_scale.repair(rows) is rows
    growing = [record(f"{2005 + i}-12-31", "A", revenue=1e6 * 3 ** i, total_assets=2e6 * 3 ** i, equity=1e6 * 3 ** i)
               for i in range(12)]  # 11 yılda 177 bin kat büyüyen şirket: her yıl komşusuna yakın
    assert statement_scale.repair(growing) is growing


def test_ratios_read_the_repaired_records(tmp_path):
    wrong = dict(revenue=None, net_income=73997.0, total_assets=7221623.0, equity=2274853.0, total_liabilities=4946770.0)
    data = {"symbol": "ATO", "records": company(**{"2010-12-31": wrong}), "source": "SEC", "updated": "2099-01-01T00:00:00",
            "full": True, "long": True}
    path = tmp_path / "ATO_pit.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = fundamentals_pit.load("ATO", cache_dir=tmp_path, refresh=False)
    assert values(loaded["records"], "2010-12-31")["total_assets"] == 7221623000.0
    assert json.loads(path.read_text(encoding="utf-8")) == data  # diskteki kayıt değişmez
