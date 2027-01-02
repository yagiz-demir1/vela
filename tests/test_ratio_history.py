"""Finansallar sekmesindeki oran geçmişi (G-923): F/K, PEG… ve son 12 ay toplamları, gün gün. Ağa çıkılmaz."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fundamentals_pit as pit
from vela.data import ratio_history
from vela.data.store import write_prices
from vela.web.app import create_app

INDEX = pd.bdate_range("2022-01-03", "2025-12-31", name="date")


def prices_frame():
    close = pd.Series([10.0 + i * 0.01 for i in range(len(INDEX))], index=INDEX)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0,
                         "raw_close": close})


def quarter_tables(currency=None):
    ends = pd.date_range("2022-03-31", "2024-12-31", freq="QE")
    income = pd.DataFrame([[100.0] * 4 + [120.0] * 4 + [150.0] * 4, [10.0] * 4 + [15.0] * 4 + [-5.0] * 4,
                           [40.0] * 4 + [60.0] * 4 + [75.0] * 4],
                          index=["Total Revenue", "Net Income", "Gross Profit"], columns=ends)
    balance = pd.DataFrame([[1000.0] * 12, [100.0] * 12], index=["Stockholders Equity", "Ordinary Shares Number"],
                           columns=ends)
    info = {"currency": "TRY", "financialCurrency": currency or "TRY"}
    return {"income_quarterly": income, "balance_quarterly": balance, "source": "Sahte", "info": info}


def built(currency=None):
    records = pit.records_from_tables("GARAN.IS", quarter_tables(currency))
    data = {"records": records, "rows": pit.ROWS_VERSION, "source": "Sahte",
            "currency": {"price": "TRY", "financial": currency or "TRY"}}
    return records, ratio_history.build("GARAN.IS", prices_frame(), data, "TRY")


def test_ratios_match_the_engine_day_by_day():
    records, result = built()
    expected = pit.on_bars(records, prices_frame())
    expected.index = expected.index.strftime("%Y-%m-%d")
    for name in ("fk", "pddd", "peg", "net_marj", "brut_marj"):
        values = result["series"][name]
        assert len(values) == len(result["dates"])
        for day, value in list(zip(result["dates"], values, strict=True))[::40]:
            real = expected.loc[day, f"fin_{name}"]
            assert (value is None) == pd.isna(real), (name, day)
            assert value is None or value == pytest.approx(real, rel=1e-4)


def test_trailing_totals_change_only_when_a_quarter_becomes_known():
    records, result = built()
    revenue = dict(zip(result["dates"], result["series"]["revenue"], strict=True))
    known = next(r["available"] for r in records if r["end"] == "2023-03-31" and r["kind"] == "Q")
    before = max(day for day in revenue if day < known)
    after = min(day for day in revenue if day >= known)
    assert revenue[before] == 400.0  # 4 × 100
    assert revenue[after] == 420.0  # 3 × 100 + 120: dönem sonunda değil, açıklanınca


def test_leading_days_without_any_value_are_cut_and_losses_have_no_pe():
    _, result = built()
    assert result["dates"][0] > "2022-03-31"
    assert any(values[0] is not None for values in result["series"].values())
    assert result["series"]["fk"][-1] is None and result["series"]["peg"][-1] is None  # son 12 ay zarar
    assert result["series"]["net_income"][-1] == -20.0
    json.dumps(result, allow_nan=False)  # NaN sayfaya gitmez


def test_different_statement_currency_leaves_price_ratios_empty_with_a_note():
    _, result = built("USD")
    assert all(v is None for v in result["series"]["fk"])
    assert any(v is not None for v in result["series"]["net_marj"])
    assert "para birimi" in result["note"]
    assert result["currency"] == "USD"


def test_no_records_or_prices_is_unavailable():
    assert ratio_history.build("GARAN.IS", prices_frame(), {"records": []}, "TRY")["available"] is False
    records, _ = built()
    assert ratio_history.build("GARAN.IS", prices_frame().iloc[:0], {"records": records}, "TRY")["available"] is False


def client(tmp_path, source):
    write_prices("GARAN.IS", prices_frame(), root=tmp_path)
    app = create_app(source=lambda *a, **k: prices_frame(), store_root=tmp_path, results_db=tmp_path / "s.sqlite",
                     fundamentals_pit_source=source)
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_endpoint_returns_history_and_rejects_non_stocks(tmp_path):
    web = client(tmp_path, lambda symbol, first: (quarter_tables(), []))
    body = web.get("/api/financials/history", params={"symbol": "GARAN.IS"}).json()
    assert body["available"] is True and body["source"] == "Sahte" and body["symbol"] == "GARAN.IS"
    assert set(body["series"]) == {"fk", "peg", "pddd", "fd_favok", "revenue", "net_income", "free_cash_flow",
                                   "brut_marj", "favok_marj", "net_marj"}
    index = web.get("/api/financials/history", params={"symbol": "XU100.IS"}).json()
    assert index["available"] is False
    assert web.get("/api/financials/history", params={"symbol": "YOKBU"}).status_code == 404


def test_endpoint_reports_a_source_error(tmp_path):
    def broken(symbol, first):
        raise ConnectionError("kaynak yok")
    answer = client(tmp_path, broken).get("/api/financials/history", params={"symbol": "GARAN.IS"})
    assert answer.status_code == 502 and "kaynak yok" in answer.json()["detail"]


def test_two_requests_at_once_download_the_statements_once(tmp_path):
    calls = []

    def slow(symbol, first):
        calls.append(symbol)
        time.sleep(0.2)
        return quarter_tables(), []
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: pit.load("GARAN.IS", cache_dir=tmp_path, source=slow), range(2)))
    assert len(calls) == 1
    assert len(results[0]["records"]) == len(results[1]["records"]) > 0


# ---------- G-2329: F/K her sayfada grafikteki hesap ----------

def profitable(symbol, first):
    tables = quarter_tables()
    tables["income_quarterly"].loc["Net Income"] = 15.0
    return tables, []


def page_client(tmp_path, pit_source):
    from test_fundamentals import full_source

    def statements(symbol):
        found = full_source()(symbol)
        return {**found, "info": {**found["info"], "trailingPE": 99.0}}
    return TestClient(create_app(source=lambda *args, **options: prices_frame(), store_root=tmp_path,
                                 financials_source=statements, fundamentals_pit_source=pit_source))


def test_company_table_and_peers_use_the_pe_of_the_chart(tmp_path):
    api = page_client(tmp_path, profitable)
    chart = api.get("/api/financials/history", params={"symbol": "GARAN.IS"}).json()["series"]["fk"][-1]
    shown = api.get("/api/financials", params={"symbol": "GARAN.IS", "grafik_fk": True}).json()["stats"]["pe"]
    assert chart is not None and shown == pytest.approx(chart, rel=1e-4) and shown != 99.0
    rows = api.get("/api/financials/peers", params={"symbol": "GARAN.IS"}).json()["rows"]
    assert len(rows) > 1 and all(row["stats"]["pe"] == pytest.approx(chart, rel=1e-4) for row in rows)


def test_a_loss_has_no_pe_and_an_unknown_record_keeps_the_source(tmp_path):
    def missing(symbol, first):
        raise OSError("kaynak yok")

    loss = page_client(tmp_path / "zarar", lambda symbol, first: (quarter_tables(), []))  # son 4 çeyrek eksi
    unknown = page_client(tmp_path / "yok", missing)
    ask = {"symbol": "GARAN.IS", "grafik_fk": True}
    assert loss.get("/api/financials", params=ask).json()["stats"]["pe"] is None
    assert unknown.get("/api/financials", params=ask).json()["stats"]["pe"] == 99.0
