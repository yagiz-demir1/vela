"""Makbuzla işlem gören yabancı şirket: pay sayısı ve karışık para birimi (G-1093). Sayılar PDD'nin gerçek kaydından."""

import json
from datetime import date

import pandas as pd

from vela.data import fundamentals_pit


def row(end, kind, basis, **values):
    return {"end": end, "kind": kind, "available": end, "basis": basis, "values": values}


def pdd():
    return [
        row("2022-12-31", "A", "sec_basvuru", revenue=18.9e9, total_assets=34.4e9, equity=17.1e9, shares=5278348396.0),
        row("2023-12-31", "A", "sec_basvuru", revenue=34.9e9, total_assets=49.0e9, equity=26.4e9, shares=5503491148.0),
        row("2024-12-31", "A", "sec_basvuru", revenue=54.0e9, total_assets=69.2e9, equity=42.9e9, shares=5568585848.0),
        row("2025-06-30", "Q", "aciklama", revenue=104.0e9),
        row("2025-09-30", "Q", "aciklama", revenue=108.3e9, total_assets=613.7e9, equity=391.4e9, shares=5693585848.0),
        row("2025-12-31", "A", "sec_basvuru", revenue=61.8e9, total_assets=90.1e9, equity=59.1e9, shares=5693585848.0),
        row("2026-03-31", "Q", "aciklama", revenue=106.2e9, total_assets=637.7e9, equity=423.4e9, shares=5693585848.0),
    ]


def data(symbol, records):
    return {"symbol": symbol, "records": records, "source": "SEC", "updated": "2099-01-01T00:00:00", "full": True,
            "long": True, "currency": {"price": "USD", "financial": "USD"}}


def test_yuan_quarters_mixed_into_dollar_years_are_left_out():
    got = fundamentals_pit._listed_class("PDD", data("PDD", pdd()))["records"]
    assert [r["end"] for r in got] == ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]
    assert max(r["values"]["equity"] for r in got) == 59.1e9  # 475 milyar "dolar" özkaynak kalmadı


def test_one_receipt_is_four_shares():
    got = fundamentals_pit._listed_class("PDD", data("PDD", pdd()))["records"]
    assert got[-1]["values"]["shares"] == 5693585848.0 / 4
    arm = [row("2025-12-31", "A", "sec_basvuru", revenue=4e9, shares=1.07e9)]
    assert fundamentals_pit._listed_class("ARM", data("ARM", arm))["records"] is arm  # 1 makbuz = 1 pay


def test_dollar_quarters_from_yahoo_stay_for_an_ordinary_company():
    rows = [row(f"{y}-12-31", "A", "sec_basvuru", revenue=10e9 + y, total_assets=20e9, equity=8e9, shares=1e9) for y in (2022, 2023, 2024)]
    rows.append(row("2025-03-31", "Q", "aciklama", revenue=2.9e9, total_assets=21e9, equity=8.3e9, shares=1e9))
    assert fundamentals_pit._listed_class("COST", data("COST", rows))["records"] is rows


def test_published_record_is_not_converted(tmp_path):
    (tmp_path / "PDD_pit.json").write_text(json.dumps(data("PDD", pdd())), encoding="utf-8")
    raw = fundamentals_pit.load("PDD", cache_dir=tmp_path, refresh=False, as_published=True)["records"]
    assert raw == pdd()  # gece işi pakete kaynağın sayısını yazar: okuyan bir kez çevirir, iki kez bölünmez


def test_yahoo_in_another_currency_is_not_merged_when_sec_cannot_be_reached(tmp_path):
    stored = data("TCOM", [r for r in pdd() if r["basis"] == "sec_basvuru"])
    path = tmp_path / "TCOM_pit.json"
    path.write_text(json.dumps(stored), encoding="utf-8")

    def yahoo(symbol, first):
        income = pd.DataFrame({pd.Timestamp("2026-06-30"): [27.2e9, 112.4e9]}, index=["Net Income", "Total Revenue"])
        return {"income_quarterly": income, "source": "Yahoo", "info": {"currency": "USD", "financialCurrency": "CNY"}}, []

    got = fundamentals_pit.load("TCOM", cache_dir=tmp_path, source=yahoo, max_age_days=0, as_published=True)
    assert [r["end"] for r in got["records"]] == ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]

    def dollars(symbol, first):
        raw, days = yahoo(symbol, first)
        return {**raw, "info": {"currency": "USD", "financialCurrency": "USD"}}, days

    got = fundamentals_pit.load("TCOM", cache_dir=tmp_path, source=dollars, max_age_days=0, as_published=True)
    assert got["records"][-1]["end"] == "2026-06-30"  # aynı para birimiyse eskisi gibi eklenir


def test_fast_growing_company_keeps_its_yahoo_quarters():
    """NBIS: varlık bir yılda 3,1 katına çıktı; bu para birimi farkı değil."""
    rows = [row("2025-12-31", "A", "sec_basvuru", revenue=0.53e9, total_assets=12.4e9, equity=4.6e9, shares=2e8),
            row("2026-09-30", "Q", "aciklama", revenue=0.98e9, total_assets=38.7e9, equity=12.3e9, shares=2e8)]
    assert fundamentals_pit._listed_class("NBIS", data("NBIS", rows))["records"] is rows


def test_periods_mixing_two_company_scopes_are_left_out():
    """OYAKC: 2018 ve 2019 yıl sonları birleşmiş şirket, aradaki çeyrekler eski şirket; karışık aralık okunmaz."""
    rows = [row("2018-09-30", "Q", "yasal_sure", revenue=58.7e6, total_assets=347.9e6, shares=109524000.0),
            row("2018-12-31", "A", "yasal_sure", revenue=199.4e6, total_assets=3921.9e6, shares=785527741.0),
            row("2019-03-31", "Q", "yasal_sure", revenue=26.1e6, total_assets=347.5e6, shares=109524000.0),
            row("2019-12-31", "A", "yasal_sure", revenue=2184.8e6, total_assets=3358.7e6, shares=785527741.0),
            row("2020-03-31", "Q", "yasal_sure", revenue=495.2e6, total_assets=309.4e6, shares=109524000.0),
            row("2020-06-30", "Q", "yasal_sure", revenue=598.9e6, total_assets=3508.7e6, shares=1159793441.0)]
    got = fundamentals_pit._listed_class("OYAKC.IS", data("OYAKC.IS", rows))["records"]
    assert [r["end"] for r in got] == [r["end"] for r in rows]  # dönem kalır, kalemleri boştur
    assert [r["values"]["total_assets"] for r in got] == [347.9e6, None, None, None, None, 3508.7e6]
    during = fundamentals_pit.state_at(got, date(2019, 6, 1))
    assert during["balance"]["total_assets"] is None and during["flows"]["revenue"] is None  # 2018-09 2019'da sürmez
    after = fundamentals_pit.state_at(got, date(2020, 10, 1))
    assert after["balance"]["total_assets"] == 3508.7e6 and after["flows"]["revenue"] is None  # eski yılın cirosu gelmez
    assert fundamentals_pit._listed_class("AKCNS.IS", data("AKCNS.IS", rows))["records"] is rows


def test_known_foreign_reporter_never_uses_yahoo_records(tmp_path):
    """Bilançosuz (yalnız gelir tablosu) yuan çeyreği büyüklükten tanınmaz; PDD'de Yahoo kaydı hiç okunmaz, yazılmaz."""
    rows = [r for r in pdd() if r["basis"] == "sec_basvuru"] + [row("2026-06-30", "Q", "aciklama", revenue=112.4e9)]
    got = fundamentals_pit._listed_class("PDD", data("PDD", rows))["records"]
    assert all(r["basis"] == "sec_basvuru" for r in got)

    (tmp_path / "PDD_pit.json").write_text(json.dumps(data("PDD", rows[:-1])), encoding="utf-8")

    def no_currency(symbol, first):
        income = pd.DataFrame({pd.Timestamp("2026-06-30"): [27.2e9, 112.4e9]}, index=["Net Income", "Total Revenue"])
        return {"income_quarterly": income, "source": "Yahoo", "info": {}}, []

    got = fundamentals_pit.load("PDD", cache_dir=tmp_path, source=no_currency, max_age_days=0, as_published=True)
    assert len(got["records"]) == 4 and got["currency"]["financial"] == "USD"


def test_sec_balance_in_the_wrong_unit_does_not_make_yahoo_look_foreign():
    """Bin kat küçük yazılmış SEC bilançosu (G-1090) önce onarılır; yanındaki doğru Yahoo çeyreği atılmaz."""
    rows = [row(f"{y}-12-31", "A", "sec_basvuru", revenue=10e9, total_assets=20e9, equity=8e9, total_liabilities=12e9, shares=1e9)
            for y in (2021, 2022, 2023)]
    rows.append(row("2024-12-31", "A", "sec_basvuru", revenue=10e9, total_assets=20e6, equity=8e6, total_liabilities=12e6, shares=1e9))
    rows.append(row("2025-03-31", "Q", "aciklama", revenue=2.6e9, total_assets=21e9, equity=8.4e9, total_liabilities=12.6e9, shares=1e9))
    got = fundamentals_pit._listed_class("COST", data("COST", rows))["records"]
    assert got[-1]["basis"] == "aciklama" and got[-1]["values"]["total_assets"] == 21e9


def test_revenue_only_disclosure_does_not_hide_the_last_full_quarter():
    """ROST 2026-10-31 (G-1094): Yahoo yalnız ciroyu verdi; son 4 çeyreğin kârı bu yüzden boş kalmamalı."""
    rows = [row(end, "Q", "sec_basvuru", revenue=6.0e9, net_income=0.7e9, total_assets=15e9, equity=6e9, shares=3.2e8)
            for end in ("2025-11-01", "2026-01-31", "2026-05-02", "2026-08-01")]
    rows.append({**row("2026-10-31", "Q", "aciklama", revenue=6.26e9, net_income=None, total_assets=None, equity=None), "available": "2026-11-20"})
    got = fundamentals_pit._listed_class("ROST", data("ROST", rows))["records"]
    assert [r["end"] for r in got][-1] == "2026-08-01"
    state = fundamentals_pit.state_at(got, date(2026, 12, 22))
    assert state["flows"]["net_income"] == 4 * 0.7e9 and state["flow_end"] == "2026-08-01"
    full = rows[:4] + [row("2026-10-31", "Q", "aciklama", revenue=6.26e9, net_income=0.8e9)]
    assert fundamentals_pit._listed_class("ROST", data("ROST", full))["records"] is full  # kârı olan kayıt kalır


def test_free_cash_flow_above_operating_cash_flow_is_left_empty():
    """G-1201: PDD'nin SEC yıllık kaydındaki boş serbest nakit akışı Yahoo'nun yuan rakamıyla dolmuştu (2023: işletme
    nakit akışı 13,26 mr, serbest 93,58 mr): F > 1,5 × işletme nakit akışı olamaz, kalem boş bırakılır. Eski paketteki
    ters işaretli yatırım harcaması da (WMB 2007: 2,237 + 2,868) böyle yakalanır."""
    def record(end, operating, free, capex=None, basis="sec_basvuru"):
        return {"end": end, "kind": "A", "available": end, "basis": basis,
                "values": {"revenue": 100.0, "operating_cash_flow": operating, "free_cash_flow": free, "capex": capex}}
    data = {"records": [record("2023-12-31", 13.26, 93.58), record("2007-12-31", 2.237, 5.105, 2.868),
                        record("2024-12-31", 16.7, 15.9, -0.8), record("2022-12-31", -5.0, -6.0, -1.0)]}
    out = {r["end"]: r["values"] for r in fundamentals_pit._listed_class("WMB", data)["records"]}
    assert out["2023-12-31"]["free_cash_flow"] is None and out["2023-12-31"]["operating_cash_flow"] == 13.26
    assert out["2007-12-31"]["capex"] == -2.868 and abs(out["2007-12-31"]["free_cash_flow"] - (2.237 - 2.868)) < 1e-9
    quarter = {**record("2019-12-31", 0.807, 4.402, 3.595), "kind": "Q"}  # karışık işaretli birikimlerin farkı: bilinmiyor
    values = fundamentals_pit._listed_class("CCI", {"records": [quarter]})["records"][0]["values"]
    assert values["capex"] is None and values["free_cash_flow"] is None and values["operating_cash_flow"] == 0.807
    assert out["2024-12-31"]["free_cash_flow"] == 15.9 and out["2022-12-31"]["free_cash_flow"] == -6.0
    pdd_values = {r["end"]: r["values"] for r in fundamentals_pit._listed_class("PDD", data)["records"]}
    assert pdd_values["2024-12-31"]["free_cash_flow"] is None and pdd_values["2022-12-31"]["capex"] is None  # hep Yahoo'dan
