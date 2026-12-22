"""G-900: Finansallar "Ayrıntılı" tablosu: kaynakta dolu olan her kalem listelenir, boş kalem satır olmaz.

Kalem adları canlı kaynaklardan (`fixtures/finansal/kalemler.json`), değerler uydurmadır; ağa çıkılmaz.
"""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from test_fundamentals import full_source, isyatirim_fake
from test_sec_financials import company, fact

from vela.data import financial_items, fundamentals
from vela.data import sec_financials as sec
from vela.web.app import STATIC_DIR

NAMES = json.loads((Path(__file__).parent / "fixtures" / "finansal" / "kalemler.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 22)
TABLES = ("income", "balance", "cashflow")


def detail(tmp_path, raw, period="annual", symbol="THYAO.IS"):
    data = fundamentals.get_financials(symbol, period, source=lambda _: raw, cache_dir=tmp_path)
    return {table: {row["title"]: row for row in data["detail"][table]} for table in TABLES}, data


@pytest.mark.parametrize("group, source", [("XI_29", "i"), ("UFRS_K", "k")])
def test_every_filled_isyatirim_item_is_listed(tmp_path, group, source):
    codes = {code: 1000.0 + i for i, code in enumerate(NAMES["isyatirim"][group])}
    empty = {item.keys[0] for item in financial_items.ITEMS[source]} - set(codes)
    assert empty  # boş kalem de sınanıyor
    raw = fundamentals.isyatirim_tables("X", fetch=isyatirim_fake({group: {(2025, 12): {**codes, **dict.fromkeys(empty, 0)}}}),
                                        today=TODAY)
    tables, data = detail(tmp_path, raw)
    listed = {(table, title): row["values"][-1] for table in TABLES for title, row in tables[table].items()}
    expected = {(item.table, item.title): codes[item.keys[0]] for item in financial_items.ITEMS[source] if item.keys[0] in codes}
    assert set(codes) == {item.keys[0] for item in financial_items.ITEMS[source] if item.keys[0] in codes}  # katalogda eksik yok
    assert listed == expected
    assert data["columns"] == ["2025"]


def test_isyatirim_quarters_are_discrete_and_balances_are_not(tmp_path):
    first = {"3C": 100, "3CA": -60, "3ZD": 1.0, "1BL": 500, "4BE": -40, "4CBK": 10, "4CBL": 12, "3Z": 5}
    half = {"3C": 250, "3CA": -150, "3ZD": 3.0, "1BL": 520, "4BE": -50, "4CBK": 10, "4CBL": 20, "3Z": 11}
    periods = {(2025, 12): {"1BL": 480, "3C": 390}, (2026, 3): first, (2026, 6): half}
    raw = fundamentals.isyatirim_tables("X", fetch=isyatirim_fake({"XI_29": periods}), today=TODAY)
    tables, data = detail(tmp_path, raw, "quarterly")
    assert data["columns"] == ["2025 Ç4", "2026 Ç1", "2026 Ç2"]
    assert tables["income"]["Satışların maliyeti"]["values"] == [None, -60, -90]
    assert tables["balance"]["Net yabancı para pozisyonu"]["values"] == [None, -40, -50]
    assert tables["cashflow"]["Dönem başı nakit"]["values"] == [None, 10, 12]  # Ç2'nin başı = Ç1'in sonu
    assert tables["cashflow"]["Dönem sonu nakit"]["values"] == [None, 12, 20]
    # Hisse başı tutarın birikimden farkı çeyrek değeri değildir (pay sayısı değişebilir): yazılmaz.
    assert tables["income"]["Hisse başı kâr (temel)"]["values"] == [None, 1.0, None]


def test_insurance_lists_its_main_lines(tmp_path):
    codes = {"3K": 5.0, "3A": 80.0, "3AAA": 70.0, "3Z": 4.0, "2O": 30.0, "1Z": 200.0, "2E": 90.0}
    raw = fundamentals.isyatirim_tables("X", fetch=isyatirim_fake({"UFRS": {(2025, 12): codes}}), today=TODAY)
    tables, _ = detail(tmp_path, raw)
    assert tables["income"]["Hayat dışı teknik gelir"]["values"] == [80.0]
    assert tables["balance"]["Sigortacılık teknik karşılıkları"]["values"] == [90.0]


def test_every_yahoo_row_is_listed_and_empty_rows_are_not(tmp_path):
    years = pd.to_datetime(["2024-12-31", "2025-12-31"])
    raw = {"info": {}}
    for table in TABLES:
        frame = pd.DataFrame({name: [float(i), float(i + 1)] for i, name in enumerate(NAMES["yahoo"][table], start=1)}, index=years).T
        frame.loc["Excise Taxes"] = [float("nan")] * 2
        raw[f"{table}_annual"] = frame
    tables, _ = detail(tmp_path, raw)
    for table in TABLES:
        assert len(tables[table]) == len(NAMES["yahoo"][table]), table
        assert "Excise Taxes" not in tables[table]
        assert set(tables[table]) <= financial_items.TITLES  # hepsinin sözlükte adı var
    assert tables["income"]["Hisse başı kâr (temel)"]["kind"] == "per_share"
    assert tables["balance"]["Dolaşımdaki pay sayısı"]["kind"] == "shares"


def test_unknown_yahoo_row_keeps_its_own_name(tmp_path):
    raw = {"info": {}, "income_annual": pd.DataFrame({pd.Timestamp("2025-12-31"): {"Total Revenue": 9.0, "Excise Taxes": 2.0}})}
    tables, _ = detail(tmp_path, raw)
    assert tables["income"]["Excise Taxes"]["values"] == [2.0]


def sec_company():
    """Apple benzeri: ürün geliri dışında gider kırılımı, bilanço ve nakit kalemleri; bir etiket boş."""
    data = company()
    gaap = data["facts"]["us-gaap"]

    def flow(*values, unit="USD"):
        q1, year = values
        return {"units": {unit: [fact("2023-01-01", "2023-03-31", q1, "2023-05-01"),
                                 fact("2023-01-01", "2023-12-31", year, "2024-02-01", "10-K")]}}
    gaap["ResearchAndDevelopmentExpense"] = flow(8, 30)
    gaap["SellingGeneralAndAdministrativeExpense"] = flow(6, 25)
    gaap["ShareBasedCompensation"] = flow(3, 11)
    gaap["EarningsPerShareDiluted"] = flow(0.5, 2.1, unit="USD/shares")
    gaap["WeightedAverageNumberOfDilutedSharesOutstanding"] = flow(1010, 1000, unit="shares")
    gaap["InventoryNet"] = {"units": {"USD": [fact(None, "2023-12-31", 44, "2024-02-01", "10-K")]}}
    gaap["RestructuringCharges"] = {"units": {"USD": []}}
    return data


def test_every_filled_sec_item_is_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(sec, "cik_of", lambda ticker, get=None: 1)
    raw = {**sec.tables("AAPL", get=lambda url: json.dumps(sec_company())), "info": {}}
    tables, _ = detail(tmp_path, raw, symbol="AAPL")
    known = {tag for item in financial_items.ITEMS["s"] for tag in item.keys}
    filled = {tag for tag, body in sec_company()["facts"]["us-gaap"].items()
              if tag in known and any(row["end"] == "2023-12-31" for rows in body["units"].values() for row in rows)}
    titles = {item.title for item in financial_items.ITEMS["s"] if filled & set(item.keys)}
    assert titles == {title for table in TABLES for title in tables[table]}
    assert tables["income"]["Araştırma ve geliştirme giderleri"]["values"] == [30]
    assert tables["income"]["Hisse başı kâr (sulandırılmış)"]["values"] == [2.1]
    assert tables["cashflow"]["Hisse bazlı ödemeler"]["values"] == [11]
    assert tables["balance"]["Stoklar"]["values"] == [44]
    assert "Yeniden yapılanma ve birleşme giderleri" not in tables["income"]


def test_default_tables_do_not_change(tmp_path):
    raw = full_source()("X")
    data = fundamentals.get_financials("THYAO.IS", source=lambda _: raw, cache_dir=tmp_path)
    for table, items in fundamentals.ITEMS.items():
        assert [row["key"] for row in data[table]] == [key for key, _, _ in items]


def test_record_without_detail_is_refreshed(tmp_path):
    raw = full_source()("X")
    fundamentals.get_financials("THYAO.IS", source=lambda _: raw, cache_dir=tmp_path)
    path = next(tmp_path.glob("*_annual.json"))
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["detail"]
    path.write_text(json.dumps(old), encoding="utf-8")
    assert fundamentals.get_financials("THYAO.IS", source=lambda _: raw, cache_dir=tmp_path)["detail"]["income"]


def test_record_without_detail_is_still_shown_when_the_source_fails(tmp_path):
    """G-900 öncesi kayıt geçerli özet taşır: kaynağa ulaşılamazsa hata yerine o gösterilir."""
    raw = full_source()("X")
    data = fundamentals.get_financials("THYAO.IS", source=lambda _: raw, cache_dir=tmp_path)
    path = next(tmp_path.glob("*_annual.json"))
    path.write_text(json.dumps({k: v for k, v in data.items() if k != "detail"}), encoding="utf-8")

    def broken(_):
        raise OSError("kaynak yok")

    shown = fundamentals.get_financials("THYAO.IS", source=broken, cache_dir=tmp_path, stale_ok=True)
    assert shown["stale"] is True and shown["income"] == data["income"]
    with pytest.raises(OSError):  # eskisini istemeyen çağrı hatayı görür
        fundamentals.get_financials("THYAO.IS", source=broken, cache_dir=tmp_path)


def test_every_sec_revenue_tag_of_the_summary_is_in_the_detail():
    from vela.data.sec_financials import DETAIL_ITEMS, FLOW_TAGS
    revenue = next(item for item in DETAIL_ITEMS["s"] if item.title == "Hasılat")
    assert set(FLOW_TAGS["revenue"]) <= set(revenue.keys)


@pytest.mark.parametrize("language", ["en", "de"])
def test_item_names_are_in_the_dictionaries(language):
    exact = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["exact"]
    assert sorted(financial_items.TITLES - set(exact)) == []
    # Aynı tabloda iki ayrı kalem aynı çeviriyle görünmesin.
    for source, items in financial_items.ITEMS.items():
        for table in TABLES:
            names = [exact[item.title] for item in items if item.table == table]
            assert sorted({n for n in names if names.count(n) > 1}) == [], (source, table)
