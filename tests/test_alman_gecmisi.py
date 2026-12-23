"""Alman şirketlerinin uzun mali geçmişi (G-997): sayfa okuma, iki kaynağın denetimi, pay sayısı, gece işi."""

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
