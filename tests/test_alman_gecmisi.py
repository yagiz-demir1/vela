"""Alman şirketlerinin uzun mali geçmişi (G-997): sayfa okuma, iki kaynağın denetimi, pay sayısı, gece işi."""

import gzip
import json
import math
from datetime import date, datetime

import pandas as pd
import pytest

from vela.data import finansal_gece as gece
from vela.data import fundamentals_pit as pit
from vela.data import german_history as german

YEARS = range(2018, 2026)


def row(label, cells):
    # Sayfadaki gibi: etiket iki kez (dar ekran satırı tek hücreli), sınıf adlarında ">" var.
    head = f'<tr class="sm:hidden"><td class="[&:not(:last-child)]:x">{label}</td><td colspan="31"></td></tr>'
    body = "".join(f'<td class="[&>span]:px-2"> {cell}\xa0€ <br></td>' for cell in cells)
    return f'{head}<tr class="[&:not(:last-child)]:border-b"><td><span>{label}</span></td>{body}</tr>'


def page(rows, years=YEARS, end="Dezember"):
    heading = f"<tr><th>Fiskaljahr (Ende: {end})</th>" + "".join(f"<th>{y}</th>" for y in years) + "</tr>"
    return "<table><thead>" + heading + "</thead>" + "".join(row(*r) for r in rows) + "</table>"


def german_number(value):
    return f"{value:,.0f}".replace(",", ".")


REVENUE = [german_number(1000 + 100 * i) for i in range(8)]
KEY_FIGURES = page([("Umsatz in Mio.", REVENUE), ("1. Quartal", ["7"] * 8), ("Nettogewinn in Mio.", ["-1.250,5"] + ["50"] * 7),
                    ("Aktien im Umlauf in Mio.", ["20"] * 8),
                    ("Marktkapitalisierung in Mio.", ["800"] * 4 + ["400"] * 4)])
BALANCE = page([("Eigenkapital in Mio.", ["500"] * 8), ("EBITDA in Mio.", ["90"] * 8), ("Aktiva in Mio.", ["-", "0"] + ["900"] * 6)])


def fake_get(url):
    return KEY_FIGURES if "kennzahlen" in url else BALANCE


def yahoo(year, **values):
    known = {"revenue": (1000 + 100 * (year - 2018)) * 1e6, "net_income": 50e6, "equity": 500e6, "ebitda": 150e6,
             "shares": 20e6, **values}
    return {"end": f"{year}-12-31", "kind": "A", "available": f"{year + 1}-03-01", "basis": "yahoo",
            "values": {key: known.get(key) for key in pit.ROWS}}


def closes(split_year=2022):
    """Bölünmeden (1 → 2) önce 80, sonra 20: sayfanın piyasa değeri 800 ve 400 milyon, pay 10 ve 20 milyon."""
    days = pd.bdate_range("2018-01-01", "2025-12-31")
    return pd.Series([80.0 if day.year < split_year else 20.0 for day in days], index=days)


SPLITS = {date(2022, 6, 1): 2.0}
ITEM = {"symbol": "SAP.DE", "records": [yahoo(2023), yahoo(2024), yahoo(2025)], "source": "Yahoo"}


def extended(**kwargs):
    options = {"get": fake_get, "market": lambda symbol: (closes(), SPLITS), "wait": lambda seconds: None, **kwargs}
    return german.extend("SAP.DE", ITEM, **options)


def by_year(item):
    return {r["end"][:4]: r for r in item["records"]}


def test_page_gives_annual_values_and_ignores_quarters():
    parsed = german.parse(KEY_FIGURES)
    assert parsed["2018-12-31"] == {"revenue": 1e9, "net_income": -1250.5e6, "shares": 20e6, "market_cap": 800e6}
    balance = german.parse(BALANCE)
    assert "total_assets" not in balance["2018-12-31"] and "total_assets" not in balance["2019-12-31"]  # "-" ve 0: rakam yok
    assert balance["2020-12-31"]["total_assets"] == 900e6


def test_split_fiscal_year_ends_in_its_second_year():
    parsed = german.parse(page([("Umsatz in Mio.", ["10", "12"])], ["1997/1998", "1998/1999"], "September"))
    assert list(parsed) == ["1998-09-30", "1999-09-30"]


def test_percent_cells_are_not_amounts():
    assert german._millions("12,5 %") is None and german._millions("12,5%") is None
    assert german._millions("1.234,5 €") == 1234.5e6


def test_older_years_are_added_and_yahoo_stays_unchanged():
    years = by_year(extended())
    assert sorted(years) == [str(y) for y in YEARS]
    assert years["2023"] == yahoo(2023)
    old = years["2019"]
    assert old["values"]["revenue"] == 1100e6 and old["values"]["equity"] == 500e6
    assert old["available"] == "2020-04-29" and old["basis"] == "tahmini"  # dönem sonu + 120 gün


def test_item_with_another_definition_is_left_out():
    assert by_year(extended())["2019"]["values"]["ebitda"] is None  # sayfa 90, Yahoo 150


def test_item_needs_two_common_years():
    history = german.parse(KEY_FIGURES)
    assert "revenue" in german.agreeing_items(history, [yahoo(2024), yahoo(2025)])
    assert german.agreeing_items(history, [yahoo(2025)]) == set()


def test_shares_are_the_real_count_of_that_day():
    years = by_year(extended())
    assert years["2021"]["values"]["shares"] == pytest.approx(10e6)  # bölünmeden önce
    assert years["2022"]["values"]["shares"] == pytest.approx(20e6)


def test_shares_stop_where_two_ways_disagree():
    # Bölünme bilinmiyorsa sayfanın sayısı 20, fiyattan bulunan 10 milyon: 2021 ve öncesi boş, diğer kalemler durur.
    years = by_year(extended(market=lambda symbol: (closes(), {})))
    assert years["2022"]["values"]["shares"] == pytest.approx(20e6)
    assert years["2021"]["values"]["shares"] is None and years["2018"]["values"]["shares"] is None
    assert years["2018"]["values"]["revenue"] == 1000e6


def test_year_without_market_cap_needs_agreeing_years_on_both_sides():
    history = {f"{y}-12-31": {"shares": 20e6, "market_cap": 400e6} for y in (2018, 2020)}
    history |= {"2019-12-31": {"shares": 20e6}, "2017-12-31": {"shares": 20e6}}
    shares = german.checked_shares(history, pd.Series(20.0, index=pd.bdate_range("2016-01-01", "2021-01-01")), {})
    assert sorted(end[:4] for end in shares) == ["2018", "2019", "2020"]


def test_company_is_read_once_and_others_are_not_touched():
    def no_get(url):
        raise AssertionError("istek yapılmamalı")
    done = extended()
    assert german.extend("SAP.DE", done, get=no_get) is done
    other = {"records": []}
    assert german.extend("SHEL.L", other, get=no_get) is other


def test_new_version_rebuilds_added_years(monkeypatch):
    done = extended()
    monkeypatch.setattr(german, "VERSION", german.VERSION + 1)
    again = german.extend("SAP.DE", done, get=lambda url: fake_get(url).replace("1.100", "1.111"),
                          market=lambda symbol: (closes(), SPLITS), wait=lambda seconds: None)
    assert by_year(again)["2019"]["values"]["revenue"] == 1111e6


@pytest.mark.parametrize("empty", ["kennzahlen", "bilanz"])
def test_one_unreadable_page_is_an_error(empty):
    with pytest.raises(ValueError, match="tablo"):
        extended(get=lambda url: "<html></html>" if empty in url else fake_get(url))


def test_company_without_comparable_years_is_not_marked():
    with pytest.raises(ValueError, match="karşılaştıracak"):
        german.extend("SAP.DE", {"records": [yahoo(2025)]}, get=None)


def test_nearly_empty_first_yahoo_year_is_filled():
    sparse = {**yahoo(2022), "values": {**dict.fromkeys(pit.ROWS), "retained_earnings": 7e6}}
    item = {**ITEM, "records": [sparse, *ITEM["records"]]}
    done = german.extend("SAP.DE", item, get=fake_get, market=lambda s: (closes(), SPLITS), wait=lambda s: None)
    assert by_year(done)["2022"]["values"]["revenue"] == 1400e6
    assert by_year(done)["2022"]["values"]["retained_earnings"] == 7e6
    assert "2021" in by_year(done)


def test_unknown_debt_is_not_counted_as_no_debt():
    flows = {"net_income": 2.0, "operating_cash_flow": 3.0, "revenue": 10.0, "gross_profit": 5.0}
    balance = {"total_assets": 20.0, "current_assets": 6.0, "current_liabilities": 3.0, "shares": 1.0}
    before = {"flows": flows, "balance": balance}
    assert pit.piotroski(flows, balance, before) > 0 and math.isnan(pit.piotroski(flows, balance, before, True))
    records = extended()["records"]
    assert pit.state_at(records, date(2021, 6, 1))["debt_unknown"]
    assert not pit.state_at(ITEM["records"], date(2026, 6, 1))["debt_unknown"]


def test_linde_is_left_out():
    assert "LIN.DE" not in german.PAGES  # 2018 öncesi Praxair'in rakamları
    assert {"SAP.DE", "SIE.DE", "BMW.DE", "DBK.DE"} <= set(german.PAGES)


def nightly(path, calls, extend, now):
    def source(symbol, first):
        calls.append(symbol)
        columns = [pd.Timestamp(f"{y}-12-31") for y in (2025, 2024, 2023)]
        income = pd.DataFrame([[1700e6, 1600e6, 1500e6], [50e6] * 3], columns=columns, index=["Total Revenue", "Net Income"])
        return {"income_annual": income, "source": "Yahoo"}, []
    return gece.run(path, ["SAP.DE", "SHEL.L"], source=source, now=now, expected_source=None, extend=extend)


def test_nightly_job_adds_the_years_once_and_retries_failures(tmp_path):
    path, calls = tmp_path / "finansal-diger.json.gz", []

    def broken(symbol, item):
        if german.missing(symbol, item):
            raise OSError("kapalı")
        return item

    def works(symbol, item):
        return german.extend(symbol, item, get=fake_get, market=lambda s: (closes(), SPLITS), wait=lambda s: None)
    first = nightly(path, calls, broken, datetime(2026, 12, 23, 1))
    assert [s for s, _ in first["short"]] == ["SAP.DE"] and first["failed"] == []
    assert "eski yıllar eklenemedi SAP.DE" in gece.report(first, gece.read(path), "diger")
    second = nightly(path, calls, works, datetime(2026, 12, 24, 1))  # SHEL.L yeni, SAP.DE yeniden denenir
    assert second["done"] == ["SAP.DE"] and second["short"] == []
    nightly(path, calls, broken, datetime(2027, 1, 5, 1))  # haftalık yenileme eski yılları ve işareti korur
    item = gece.read(path)["symbols"]["SAP.DE"]
    assert item[german.KEY] == german.VERSION and by_year(item)["2018"]["values"]["revenue"] == 1000e6


def wrong_pack():
    """01.01.2027 paketindeki üç yanlış kayıt ve doğru bir şirket (milyon €); okunmuş (`KEY`) işaretiyle."""
    def item(symbol, revenues):
        records = [{**yahoo(year), "values": {**yahoo(year)["values"], "revenue": revenue * 1e6, "equity": 5e6},
                    german.KEY: german.VERSION} for year, revenue in revenues.items()]
        return {"symbol": symbol, "records": records, "source": "Yahoo", german.KEY: german.VERSION}
    return {"P911.DE": item("P911.DE", {2007: 7368, 2016: 1, 2017: 34, 2018: 25784, 2019: 28518}),
            "DHL.DE": item("DHL.DE", {1997: 15, 1998: 16, 1999: 22363, 2000: 32708}),
            "MLP.DE": item("MLP.DE", {2008: 598, 2009: 8, 2010: 6, 2011: 535}),
            "SAP.DE": item("SAP.DE", {1997: 15, 2009: 8, 2010: 6, 2018: 1000})}


def check_corrected(items):
    years = {symbol: by_year(item) for symbol, item in items.items()}
    assert sorted(years["P911.DE"]) == ["2018", "2019"] and sorted(years["DHL.DE"]) == ["1999", "2000"]
    assert sorted(years["MLP.DE"]) == ["2008", "2009", "2010", "2011"]
    for year, revenue in {"2008": 598e6, "2009": None, "2010": None, "2011": 535e6}.items():
        values, before = years["MLP.DE"][year]["values"], by_year(wrong_pack()["MLP.DE"])[year]["values"]
        assert values == {**before, "revenue": revenue}


def test_three_wrong_histories_are_corrected_without_reading_the_page_again():
    """G-2135: P911.DE'nin 2018 öncesi Porsche SE, DHL.DE 1997–98 bin kat küçük, MLP.DE 2009–10 cirosu alt kalem."""
    def no_get(url):
        raise AssertionError("istek yapılmamalı")
    wrong = wrong_pack()
    assert [s for s, item in wrong.items() if german.missing(s, item)] == ["P911.DE", "DHL.DE", "MLP.DE"]
    done = {symbol: german.extend(symbol, item, get=no_get) for symbol, item in wrong.items()}
    check_corrected(done)
    assert wrong == wrong_pack()  # verilen kayıt değişmez
    assert not any(german.missing(symbol, item) for symbol, item in done.items())


def test_other_german_companies_keep_their_records():
    records = wrong_pack()["SAP.DE"]["records"]
    others = set(german.PAGES) - {"P911.DE", "DHL.DE", "MLP.DE"}
    assert len(others) == len(german.PAGES) - 3
    assert all(pit.without_wrong_years(symbol, records) is records for symbol in others)


def test_wrong_years_do_not_come_back_when_the_page_is_read():
    years = ["2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025"]
    rows = [("Umsatz in Mio.", ["1", "34", "1.000", "1.100", "1.200", "1.300", "1.400", "1.500", "1.600", "1.700"]),
            ("Nettogewinn in Mio.", ["50"] * 10)]
    done = german.extend("P911.DE", {**ITEM, "symbol": "P911.DE"}, get=lambda url: page(rows, years),
                         market=lambda symbol: (closes(), SPLITS), wait=lambda seconds: None)
    assert sorted(by_year(done)) == [str(y) for y in range(2018, 2026)]


def test_old_copy_on_the_users_computer_is_read_corrected(tmp_path):
    """Bilgisayardaki eski kayıt yeni pakette silinen yılı saklar: okurken de düzelir."""
    for symbol, item in wrong_pack().items():
        (tmp_path / f"{symbol}_pit.json").write_text(json.dumps(item), encoding="utf-8")
    check_corrected({s: pit.load(s, cache_dir=tmp_path, refresh=False) for s in ("P911.DE", "DHL.DE", "MLP.DE")})


def test_empty_revenue_is_not_replaced_by_the_year_before():
    records = pit.without_wrong_years("MLP.DE", wrong_pack()["MLP.DE"]["records"])
    newest_first = sorted((r for r in records if r["end"] < "2010"), key=lambda r: r["end"], reverse=True)
    assert pit._newest_value(newest_first, "revenue") is None and pit._newest_value(newest_first, "equity") == 5e6


def test_nightly_job_corrects_the_pack_in_its_next_run(tmp_path):
    path, now = tmp_path / "finansal-diger.json.gz", datetime(2027, 1, 2, 1)
    stored = {s: {**item, "updated": "2026-12-31T00:31:27", "rows": pit.ROWS_VERSION, "full": True}
              for s, item in wrong_pack().items()}
    path.write_bytes(gzip.compress(json.dumps({"updated": None, "symbols": stored}).encode()))

    def source(symbol, first):
        income = pd.DataFrame([[1700e6], [50e6]], columns=[pd.Timestamp("2025-12-31")], index=["Total Revenue", "Net Income"])
        return {"income_annual": income, "source": "Yahoo"}, []
    summary = gece.run(path, list(stored), source=source, now=now, expected_source=None, extend=german.extend)
    assert sorted(summary["done"]) == ["DHL.DE", "MLP.DE", "P911.DE"] and summary["short"] == []
    after = gece.read(path)["symbols"]
    assert after["SAP.DE"] == stored["SAP.DE"]  # yeni güncellenmiş doğru şirket sıraya girmez
    check_corrected({s: {**after[s], "records": [r for r in after[s]["records"] if r["end"] < "2025"]} for s in summary["done"]})
