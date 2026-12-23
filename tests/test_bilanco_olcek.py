"""Yanlış ölçekli bilanço dönemleri ve kuruluş bilançoları (G-1090). Sayılar gerçek kayıtlardan alındı."""

import json

from vela.data import fundamentals_pit, statement_scale

QUARTERS = ("2010-03-31", "2010-06-30", "2010-09-30", "2010-12-31", "2011-03-31", "2011-06-30", "2011-09-30")


def record(end, kind="Q", **values):
    return {"end": end, "kind": kind, "available": end, "basis": "sec_basvuru", "values": values}


def company(**changed):
    """Yedi çeyrek: toplam varlık 7 milyar, ciro 1 milyar dolayında; `changed`: {dönem: kalemler}."""
    rows = [record(end, revenue=1.0e9 + i * 1e7, gross_profit=3.7e8, net_income=7.0e7, total_assets=7.0e9 + i * 1e8, equity=2.2e9,
                   total_liabilities=4.8e9 + i * 1e8, current_assets=1.0e9, current_liabilities=1.1e9, cash=1.5e8,
                   total_debt=2.3e9, shares=9.0e7) for i, end in enumerate(QUARTERS)]
    return [record(r["end"], **changed[r["end"]]) if r["end"] in changed else r for r in rows]


def values(records, end, kind="Q"):
    return next(r["values"] for r in records if r["end"] == end and r["kind"] == kind)


def test_period_written_in_thousands_is_scaled_back():  # ATO 31.12.2010
    wrong = dict(revenue=None, gross_profit=373560.0, net_income=73997.0, total_assets=7221623.0, equity=2274853.0, total_liabilities=4946770.0,
                 current_assets=1263255.0, current_liabilities=1460426.0, cash=129892.0, total_debt=2407746.0, shares=90648911.0)
    got = values(statement_scale.repair(company(**{"2010-12-31": wrong})), "2010-12-31")
    assert got["total_assets"] == 7221623000.0 and got["net_income"] == 73997000.0 and got["cash"] == 129892000.0
    assert got["shares"] == 90648911.0  # pay sayısı para değil


def test_period_written_in_millions_is_scaled_back():  # KMB 31.03.2010; yalnız gelir kalemleri olan kayıt da
    wrong = dict(revenue=1035.0, gross_profit=380.0, net_income=84.0, total_assets=7297.0, equity=2396.0, total_liabilities=4901.0, cash=169.0)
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


def test_first_period_of_a_shell_before_the_merger_is_emptied():  # LIN 2017: 9,2 milyon; sonraki yıl 93 milyar
    shell = dict(revenue=1.0e9, gross_profit=3.7e8, total_assets=921442.4, equity=-193184.5, total_liabilities=1114626.9, cash=8486.2)
    got = values(statement_scale.repair(company(**{"2010-03-31": shell})), "2010-03-31")
    assert got["total_assets"] is None and got["equity"] is None and got["revenue"] == 1.0e9


def test_shell_that_happens_to_fit_after_scaling_is_not_scaled():  # SW 30.06.2024: 26.762 dolar, tamamı nakit
    shell = dict(revenue=1.0e9, total_assets=7000.0, cash=7000.0, equity=3000.0, total_liabilities=4000.0)
    assert values(statement_scale.repair(company(**{"2010-12-31": shell})), "2010-12-31")["total_assets"] is None
    odd = dict(revenue=0.0, total_assets=7134086.0, total_liabilities=29835011.0, equity=-16700925.0, cash=135.0)  # PRGO
    assert values(statement_scale.repair(company(**{"2010-12-31": odd})), "2010-12-31")["total_assets"] is None


def test_revenue_read_from_a_wrong_line_is_emptied_alone():  # NWS 30.09.2018: ciro 12 milyon, kâr 101 milyon
    rows = company()
    rows[3] = record("2010-12-31", **{**rows[3]["values"], "revenue": 4.0e6, "gross_profit": None})
    got = values(statement_scale.repair(rows), "2010-12-31")
    assert got["revenue"] is None and got["total_assets"] == rows[3]["values"]["total_assets"]


def test_small_profit_and_cash_flow_are_real():  # GILD 2018 4. çeyrek kârı gerçekten 3 milyon dolardı
    rows = company()
    rows[3] = record("2010-12-31", **{**rows[3]["values"], "net_income": 3.0e6, "cash": 2.0e5})
    assert statement_scale.repair(rows) is rows


def test_annual_revenue_and_the_quarter_derived_from_it():  # SHA0.DE 2025: yıllık 23,5 milyon; 4. çeyrek −17,6 milyar
    years = [record(f"{y}-12-31", "A", revenue=r, gross_profit=4.2e9, net_income=-4.24e8, total_assets=2.1e10) for y, r in
             ((2022, 1.58e10), (2023, 1.63e10), (2024, 1.82e10), (2025, 2.3492e7))]
    quarters = [record(end, revenue=r, total_assets=2.1e10) for end, r in
                (("2025-03-31", 5.9e9), ("2025-06-30", 5.9e9), ("2025-09-30", 5.848508e9),
                 ("2025-12-31", 2.3492e7 - 17.648508e9), ("2026-03-31", 5.764e9), ("2026-06-30", 5.903e9))]
    got = statement_scale.repair(years + quarters)
    assert values(got, "2025-12-31", "A")["revenue"] == 2.3492e10
    assert abs(values(got, "2025-12-31")["revenue"] - 5.843492e9) < 1e3  # yıllık − ilk üç çeyrek
    assert values(got, "2025-12-31", "A")["net_income"] == -4.24e8  # yerinde duran kalem çarpılmaz


def test_real_small_numbers_are_left_alone():
    def with_row(position, **changed):
        rows = company()
        rows[position] = record(rows[position]["end"], **{**rows[position]["values"], **changed})
        return rows

    for rows in (
        with_row(3, revenue=9.0e6, gross_profit=4.0e6, net_income=-5.0e7),  # durmuş çeyrek: cirosu gerçekten küçük
        with_row(3, revenue=8.12e5, gross_profit=None, net_income=-5.0e7),
        with_row(6, revenue=1.2e6, gross_profit=5.0e5, net_income=-2.0e7),  # en yeni çeyrek
        with_row(0, revenue=1.2e6, gross_profit=5.0e5, net_income=-2.0e7),  # ilk çeyrek
        with_row(6, total_assets=8.0e6, cash=5.0e6, equity=6.0e6, total_liabilities=2.0e6, current_assets=6.0e6,
                 current_liabilities=1.0e6, total_debt=None),  # tasfiye olmuş şirketin son bilançosu
    ):
        assert statement_scale.repair(rows) is rows


def test_balance_in_thousands_beside_a_sound_income_statement():
    rows = company()
    small = {key: value / 1000 for key, value in rows[3]["values"].items()
             if key in ("total_assets", "equity", "total_liabilities", "current_assets", "current_liabilities", "cash", "total_debt")}
    rows[3] = record("2010-12-31", **{**rows[3]["values"], **small, "net_income": 3.0e6, "free_cash_flow": 5.0e6})
    got = values(statement_scale.repair(rows), "2010-12-31")
    assert got["total_assets"] == company()[3]["values"]["total_assets"]
    assert got["net_income"] == 3.0e6 and got["free_cash_flow"] == 5.0e6 and got["revenue"] == rows[3]["values"]["revenue"]


def test_negative_equity_company_written_in_thousands_is_scaled():
    rows = [record(r["end"], **{**r["values"], "equity": -2.2e9, "total_liabilities": r["values"]["total_assets"] + 2.2e9})
            for r in company()]
    small = {key: (value / 1000 if key != "shares" else value) for key, value in rows[3]["values"].items()}
    rows[3] = record("2010-12-31", **small)
    got = values(statement_scale.repair(rows), "2010-12-31")
    assert got["equity"] == -2.2e9 and got["total_assets"] == 7.3e9


def test_round_total_in_millions_is_scaled_not_emptied():
    wrong = dict(revenue=1035.0, gross_profit=380.0, net_income=84.0, total_assets=7300.0, equity=2396.0, total_liabilities=4904.0, cash=169.0)
    got = values(statement_scale.repair(company(**{"2010-12-31": wrong})), "2010-12-31")
    assert got["total_assets"] == 7300.0e6 and got["equity"] == 2396.0e6 and got["revenue"] == 1035.0e6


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
    published = fundamentals_pit.load("ATO", cache_dir=tmp_path, refresh=False, as_published=True)
    assert values(published["records"], "2010-12-31")["total_assets"] == 7221623.0  # gece işi pakete bunu yazar


def test_nightly_job_writes_the_published_numbers_to_the_package(tmp_path):
    from datetime import datetime

    import pandas as pd

    from vela.data import finansal_gece

    def source(symbol, first):
        years = [pd.Timestamp(f"{y}-12-31") for y in (2021, 2022, 2023, 2024, 2025)]
        balance = pd.DataFrame([[7.0e9, 7.1e9, 7221.0, 7.3e9, 7.4e9], [2.2e9, 2.2e9, 2275.0, 2.3e9, 2.3e9],
                                [4.8e9, 4.9e9, 4946.0, 5.0e9, 5.1e9]], columns=years,
                               index=["Total Assets", "Stockholders Equity", "Total Liabilities Net Minority Interest"])
        return {"balance_annual": balance, "source": "İş Yatırım"}, []

    path = tmp_path / finansal_gece.FILE
    finansal_gece.run(path, ["THYAO.IS"], source=source, now=datetime(2026, 12, 11, 23, 0))
    stored = finansal_gece.read(path)["symbols"]["THYAO.IS"]["records"]
    assert values(stored, "2023-12-31", "A")["total_assets"] == 7221.0  # paket kaynağın sayısını taşır
    assert values(statement_scale.repair(stored), "2023-12-31", "A")["total_assets"] == 7221.0e6  # okuyan onarır



def test_quarters_in_millions_and_the_last_quarter_derived_from_them():  # LUV 2011: 4. çeyrek cirosu 15,7 milyar
    years = [record(f"{y}-12-31", "A", revenue=1.6e10, net_income=4.0e8, total_assets=1.8e10, equity=7e9, total_liabilities=1.1e10)
             for y in (2010, 2011, 2012)]
    ends = [f"{y}-{md}" for y in (2010, 2011, 2012) for md in ("03-31", "06-30", "09-30", "12-31")]
    quarters = [record(end, revenue=4.0e9, net_income=1.0e8, total_assets=1.8e10, equity=7e9, total_liabilities=1.1e10) for end in ends]
    for i in (5, 6):  # 2011'in 2. ve 3. çeyreği milyon dolar cinsinden
        quarters[i] = record(ends[i], revenue=4000.0, net_income=100.0, total_assets=18000.0, equity=7000.0, total_liabilities=11000.0)
    quarters[7] = record(ends[7], revenue=1.6e10 - 4.0e9 - 8000.0, net_income=4.0e8 - 1.0e8 - 200.0, total_assets=1.8e10,
                         equity=7e9, total_liabilities=1.1e10)
    got = statement_scale.repair(years + quarters)
    assert values(got, "2011-06-30")["revenue"] == 4.0e9 and values(got, "2011-06-30")["total_assets"] == 1.8e10
    assert values(got, "2011-12-31")["revenue"] == 4.0e9 and values(got, "2011-12-31")["net_income"] == 1.0e8


# ---------- G-1099: yalnız özkaynağı yanlış dönemler (4. tur yeniden kontrolü) ----------

def _quarter(end, assets, equity, debts, revenue=1e9):
    return {"end": end, "kind": "Q", "available": end, "basis": "sec_basvuru",
            "values": {"total_assets": assets, "equity": equity, "total_liabilities": debts, "revenue": revenue}}


def test_equity_alone_in_the_wrong_unit_is_emptied():
    """VST 2018-03-31: özkaynak 4 milyon dolar yazılmış, varlık − borç 6 milyar dolar."""
    rows = [_quarter("2017-09-30", 15.0e9, 6.9e9, 8.1e9), _quarter("2017-12-31", 14.6e9, 6.3e9, 8.3e9),
            _quarter("2018-03-31", 14.8e9, 4.0e6, 8.7e9), _quarter("2018-06-30", 26.5e9, 8.4e9, 18.1e9),
            _quarter("2018-09-30", 25.9e9, 8.4e9, 17.5e9)]
    got = statement_scale.repair(rows)[2]["values"]
    assert got["equity"] is None and got["total_assets"] == 14.8e9 and got["total_liabilities"] == 8.7e9


def test_shell_record_between_two_real_quarters_is_emptied():
    """MDT 2015-01-23: yeni kurulan Medtronic plc'nin kabuk bilançosu (özkaynak −37 milyon, ciro 0)."""
    rows = [_quarter("2014-04-25", 37.9e9, 19.4e9, 18.5e9, 4.6e9), _quarter("2014-07-25", 38.0e9, 19.6e9, 18.4e9, 4.3e9),
            _quarter("2015-01-23", None, -36954000.0, 37000000.0, 0.0), _quarter("2015-04-24", 106.7e9, 53.2e9, 53.5e9, 7.3e9),
            _quarter("2015-07-31", 104.6e9, 52.8e9, 51.8e9, 7.3e9)]
    got = statement_scale.repair(rows)[2]["values"]
    assert (got["equity"], got["total_liabilities"], got["revenue"]) == (None, None, None)


def test_equity_really_falling_towards_zero_is_kept():
    """Geri alım yapan şirket: özkaynak küçülür ama varlık − borç de aynı şeyi söyler."""
    rows = [_quarter("2017-09-30", 15.0e9, 6.0e9, 9.0e9), _quarter("2017-12-31", 15.0e9, 5.0e9, 10.0e9),
            _quarter("2018-03-31", 15.0e9, 3.0e7, 14.97e9), _quarter("2018-06-30", 15.0e9, 4.0e9, 11.0e9),
            _quarter("2018-09-30", 15.0e9, 5.0e9, 10.0e9)]
    assert statement_scale.repair(rows) is rows


def test_small_equity_without_assets_is_kept_when_liabilities_are_real():
    rows = [_quarter("2017-09-30", 15.0e9, 6.0e9, 9.0e9), _quarter("2017-12-31", 15.0e9, 5.0e9, 10.0e9),
            _quarter("2018-03-31", None, 3.0e7, 14.97e9), _quarter("2018-06-30", 15.0e9, 4.0e9, 11.0e9),
            _quarter("2018-09-30", 15.0e9, 5.0e9, 10.0e9)]
    assert statement_scale.repair(rows) is rows
