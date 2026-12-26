"""G-1620, G-1621: endeks sayfası: üyeler, genel bilgiler, ağırlıkların kaynakları ve API."""

import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from vela.data import index_weights
from vela.data.index_info import DOLLAR_BASKET, GAUGE, INFO, UNDERLYING, index_page, members
from vela.data.symbols import get_symbol, load_symbols
from vela.web.app import create_app

HEAD = 'iShares Core DAX UCITS ETF\nFund Holdings as of,"{day}"\nShares Outstanding,"1,000.00"\n \n'
COLUMNS = "Ticker,Name,Sector,Asset Class,Market Value,Weight (%),Price\n"


def dax():
    return [row["symbol"] for row in members("^GDAXI")]


def fund_file(weights, day="Dec 24, 2026", extra=""):
    rows = "".join(f'"{code}","{code} AG","Sanayi","Equity","1,234.00","{weight}","10"\n' for code, weight in weights.items())
    return HEAD.format(day=day) + COLUMNS + rows + extra + '"The content is owned by BlackRock"\n'


def dax_file(**changes):
    return fund_file({**{symbol.removesuffix(".DE"): 2.0 for symbol in dax()}, **changes})


# --- Üyeler ve genel bilgiler -------------------------------------------------------------------------------------

def test_every_index_in_the_catalog_has_facts():
    table = load_symbols()
    indexes = set(table[table["asset_class"] == "endeks"]["symbol"])
    assert indexes == set(INFO) | set(UNDERLYING)
    assert set(UNDERLYING.values()) <= set(INFO)


def test_members_come_from_the_symbol_list():
    counts = {symbol: len(members(symbol)) for symbol in ("XU030.IS", "XU100.IS", "^GDAXI", "^MDAXI", "^FTSE", "^N225")}
    assert counts == {"XU030.IS": 30, "XU100.IS": 100, "^GDAXI": 40, "^MDAXI": 50, "^FTSE": 100, "^N225": 225}
    google = [row for row in members("^NDX") if row["symbol"] in ("GOOG", "GOOGL")]
    assert [row["classes"] for row in google] == [2, 2]


def test_index_without_a_member_list_shows_none():
    """Üyesi bilinmeyen endekste benzer hisseler gösterilmez."""
    for symbol in ("^FCHI", "^STOXX50E", "XBANK.IS", "^DJI", "^VIX"):
        assert members(symbol) == [], symbol
    assert index_page("^VIX")["kind"] == GAUGE


def test_page_facts_changes_and_future():
    page = index_page("^GDAXI", {"^GDAXI"})
    assert (page["name"], page["currency"], page["future"]) == ("DAX endeksi", "EUR", False)
    assert page["facts"]["size"] == 40 and page["facts"]["total_return"] is True
    assert (page["facts"]["base_date"], page["facts"]["base_value"]) == ("1987-12-30", 1000)
    days = [row["date"] for row in page["changes"]]
    assert 0 < len(days) <= 10 and days == sorted(days, reverse=True)
    assert {row["change"] for row in page["changes"]} <= {"giris", "cikis"}

    # BIST 100'ün bir gözden geçirmesinde 27 giren, 27 çıkan var: gün ortadan bölünmez, girenler de görünür
    big = index_page("XU100.IS")["changes"]
    latest = [row["change"] for row in big if row["date"] == big[0]["date"]]
    assert latest.count("giris") == latest.count("cikis") > 0 and latest == sorted(latest, reverse=True)

    future = index_page("NQ=F")
    assert future["future"] and future["index"] == "^NDX" and len(future["members"]) == len(members("^NDX"))
    with pytest.raises(ValueError):
        index_page("AAPL")


# --- Ağırlık dosyaları --------------------------------------------------------------------------------------------

def test_fund_weights_leave_out_cash_and_match_tickers():
    cash = '"EUR","EUR CASH","Cash","Cash","5","1.50","100"\n'
    symbols = ["SAP.DE", "BRK-B", "BT-A.L", "7203.T"]
    text = fund_file({"SAP": 60, "BRKB": 20, "BT.A": 10, "7203": 10}, extra=cash)
    result = index_weights.parse_fund(text, symbols)
    assert result.day == "2026-12-24"
    assert result.values == pytest.approx({"SAP.DE": 0.6, "BRK-B": 0.2, "BT-A.L": 0.1, "7203.T": 0.1})
    assert index_weights.parse_fund(fund_file({"SAP": 1}, day="24/Dec/2026"), ["SAP.DE"]).day == "2026-12-24"


def test_file_of_another_index_is_refused():
    with pytest.raises(ValueError, match="uyuşmuyor"):
        index_weights.parse_fund(fund_file({"AAPL": 50, "MSFT": 50}), dax())
    # Üyelerin hepsi var ama ağırlığın çoğu listede olmayan hisselerde: geniş bir fonun dosyası.
    with pytest.raises(ValueError, match="uyuşmuyor"):
        index_weights.parse_fund(dax_file(AAPL=500), dax())
    with pytest.raises(ValueError, match="sütunları"):
        index_weights.parse_fund("<html>bakım</html>", dax())


def test_new_member_missing_from_our_list_keeps_its_share():
    """Fonda olup listede henüz olmayan üyenin payı ötekilere dağıtılmaz."""
    values = index_weights.parse_fund(dax_file(NEW=4), dax()).values
    assert sum(values.values()) == pytest.approx(80 / 84)


def test_us_fund_file_names_the_weight_column_differently():
    text = ('iShares Core S&P 500 ETF\nFund Holdings as of,"Dec 24, 2026"\n\n'
            "Ticker,Name,Asset Class,Notional Weight,Market Weight\n"
            "AAPL,APPLE,Equity,7.0,60\nBRKB,BERKSHIRE,Equity,1.0,40\nUSD,USD CASH,Cash,0.1,0.1\n")
    weights = index_weights.parse_fund(text, ["AAPL", "BRK-B"])
    assert weights == ("2026-12-24", {"AAPL": 0.6, "BRK-B": 0.4})


def test_fund_address_carries_the_fund_number():
    for tag, (_, region, number) in index_weights.FUNDS.items():
        url = index_weights.fund_url(tag)
        assert url.startswith("https://www.ishares.com/") and region in ("us", "uk") and f"portfolioId={number}&" in url


def test_nikkei_file():
    text = ("Date of Data,Code,Company Name,Nikkei Industrial Classification,Sector,Weight\n"
            "2026/11/30,7203,TOYOTA,Automotive,Technology,60.00%\n2026/11/30,9983,FAST,Retail,Consumer Goods,40.00%\n\"note\"\n")
    result = index_weights.parse_nikkei(text, ["7203.T", "9983.T"])
    assert result.day == "2026-11-30" and result.values == pytest.approx({"7203.T": 0.6, "9983.T": 0.4})


def isyatirim_page(rows):
    cells = "".join(f'<tr><td><a href="x?hisse={code}">{code}</a></td><td>Ad</td><td>Sektör</td><td class="text-right">10,00</td>'
                    f'<td class="text-right">{value}</td><td>1,0</td><td class="text-right">{share}</td><td>5,0</td></tr>'
                    for code, value, share in rows)
    return f'<tbody id="temelTBody_Ozet">{cells}</tbody><tbody><tr><td>YOK</td></tr></tbody>'


def test_bist_weight_uses_the_free_float():
    from datetime import date

    text = isyatirim_page([("GARAN", "1.000,0", "14,0"), ("TUPRS", "500,0", "49,0"), ("BASKA", "9.000,0", "90,0")])
    result = index_weights.parse_isyatirim(text, ["GARAN.IS", "TUPRS.IS"], date(2026, 12, 26))
    # 1000 × %14 = 140; 500 × %49 = 245; üye olmayan şirket paya girmez
    assert result.values == pytest.approx({"GARAN.IS": 140 / 385, "TUPRS.IS": 245 / 385})
    assert result.day == "2026-12-26"


# --- Saklama ve yedek ---------------------------------------------------------------------------------------------

def test_file_is_kept_a_day_and_old_file_survives_a_failure(tmp_path):
    asked = []

    def fetch(url):
        asked.append(url)
        if len(asked) > 1:
            raise ConnectionError("ağ yok")
        return dax_file()

    def ask():
        return index_weights.current("^GDAXI", dax(), store_root=tmp_path, fetch=fetch)

    first = ask()
    assert (first["kind"], first["day"], len(first["values"])) == ("fon", "2026-12-24", 40)
    assert ask() == first and len(asked) == 1

    file = tmp_path / "endeks-agirlik" / "DAX40.json"
    old = time.time() - 2 * index_weights.MAX_AGE
    os.utime(file, (old, old))
    assert ask() == first and len(asked) == 2  # indirilemedi: eski dosya kendi tarihiyle
    assert ask() == first and len(asked) == 2  # hemen yeniden denenmez
    assert json.loads(file.read_text(encoding="utf-8"))["day"] == "2026-12-24"


def test_unwritable_folder_does_not_hide_the_weights(tmp_path, monkeypatch):
    asked = []

    def full(*args):
        raise OSError("disk dolu")

    monkeypatch.setattr(index_weights, "atomic_write_text", full)
    ask = lambda: index_weights.current("^GDAXI", dax(), store_root=tmp_path, fetch=lambda url: asked.append(url) or dax_file())  # noqa: E731
    first = ask()
    assert first["kind"] == "fon" and ask() == first and len(asked) == 1


def test_estimate_only_where_market_value_decides(tmp_path):
    def broken(url):
        raise ConnectionError("ağ yok")

    ask = lambda index: index_weights.current(index, [r["symbol"] for r in members(index)], store_root=tmp_path, fetch=broken)  # noqa: E731
    assert ask("^GDAXI") == {"kind": "tahmin", "source": None, "day": None, "values": {}}
    assert ask("^N225")["kind"] is None  # fiyat ağırlıklı: piyasa değeri tahmini yanlış olurdu
    assert ask("^FCHI")["kind"] is None  # üye listesi yok


def test_dollar_index_weights_are_fixed(tmp_path):
    result = index_weights.current("DX-Y.NYB", [pair for pair, _ in DOLLAR_BASKET], store_root=tmp_path)
    assert result["kind"] == "sabit" and sum(result["values"].values()) == pytest.approx(1.0)
    assert result["values"]["EURUSD=X"] == pytest.approx(0.576)
    assert all(get_symbol(pair) for pair, _ in DOLLAR_BASKET)


def test_every_member_list_has_a_weight_source():
    tags = {info.tag for info in INFO.values() if info.tag}
    assert tags == {"BIST30", "BIST100", "N225"} | set(index_weights.FUNDS)


# --- API ----------------------------------------------------------------------------------------------------------

def test_api(tmp_path):
    client = TestClient(create_app(source=lambda *a: None, store_root=tmp_path, index_weights_fetch=lambda url: dax_file(SAP=20)))
    page = client.get("/api/index", params={"symbol": "^GDAXI"}).json()
    assert len(page["members"]) == 40 and page["facts"]["total_return"] is True
    weights = client.get("/api/index/weights", params={"symbol": "^GDAXI"}).json()
    assert weights["source"] == "iShares Core DAX UCITS ETF"
    assert weights["values"]["SAP.DE"] == pytest.approx(20 / 98)
    assert client.get("/api/index", params={"symbol": "AAPL"}).status_code == 422
    assert client.get("/api/index", params={"symbol": "YOK"}).status_code in (400, 404, 422)
