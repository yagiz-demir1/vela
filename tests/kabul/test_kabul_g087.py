"""G-087 kabul testi: finansal tablolar API'si (Claude yazdı, 30.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
İnternete çıkılmaz: sahte kaynak, geçici klasör.
"""

import pandas as pd
from fastapi.testclient import TestClient

from vela.web.app import create_app

YEARS = ["2024-12-31", "2023-12-31", "2022-12-31"]


def table(rows, columns):
    return pd.DataFrame(rows, index=[pd.Timestamp(c) for c in columns]).T


class FakeSource:
    """`get_financials(source=...)` biçiminde (Yahoo tabloları); çağrı sayısını tutar."""

    def __init__(self, error=None):
        self.calls = 0
        self.error = error

    def __call__(self, symbol):
        self.calls += 1
        if self.error:
            raise self.error
        return {
            "income_annual": table({"Total Revenue": [690.0, 474.0, 260.0], "Net Income": [98.0, 205.0, 89.0],
                                    "Operating Income": [92.0, 88.0, float("nan")]}, YEARS),
            "income_quarterly": table({"Total Revenue": [180.0, 170.0]}, ["2025-09-30", "2025-06-30"]),
            "balance_annual": table({"Stockholders Equity": [700.0, 600.0, 400.0]}, YEARS),
            "balance_quarterly": None,
            "cashflow_annual": table({"Free Cash Flow": [-14.0, 22.0, 31.0]}, YEARS),
            "cashflow_quarterly": pd.DataFrame(),
            "info": {"marketCap": 404e9, "trailingPE": 4.1, "financialCurrency": "TRY"},
        }


def make_client(tmp_path, source):
    return TestClient(create_app(store_root=tmp_path, financials_source=source))


def get(client, symbol="THYAO.IS", period="annual"):
    return client.get("/api/financials", params={"symbol": symbol, "period": period})


def test_annual_tables_come_from_get_financials(tmp_path):
    response = get(make_client(tmp_path, FakeSource()))
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert (body["symbol"], body["period"], body["currency"]) == ("THYAO.IS", "annual", "TRY")
    assert body["columns"] == ["2022", "2023", "2024"]
    income = {row["key"]: row for row in body["income"]}
    assert income["revenue"]["title"] == "Hasılat"
    assert income["revenue"]["values"] == [260.0, 474.0, 690.0]
    assert income["operating_income"]["values"][0] is None  # eksik değer JSON'da null (ekranda "–")
    assert body["stats"]["market_cap"] == 404e9


def test_quarterly_period(tmp_path):
    body = get(make_client(tmp_path, FakeSource()), period="quarterly").json()
    assert body["period"] == "quarterly" and body["columns"] == ["2025 Ç2", "2025 Ç3"]


def test_cache_is_kept_under_the_store_folder_and_reused(tmp_path):
    source = FakeSource()
    client = make_client(tmp_path, source)
    get(client)
    get(client)
    assert source.calls == 1
    assert list((tmp_path / "finansallar").glob("*.json"))  # önbellek depo klasörünün altında


def test_non_stock_asset_says_so_without_calling_the_source(tmp_path):
    source = FakeSource()
    body = get(make_client(tmp_path, source), symbol="XU100.IS").json()
    assert body["available"] is False and "finansal tablo yok" in body["message"]
    assert source.calls == 0


def test_errors(tmp_path):
    client = make_client(tmp_path, FakeSource())
    assert get(client, symbol="YOKBOYLE").status_code == 404
    response = get(client, period="aylik")
    assert response.status_code == 400 and "aylik" in response.json()["detail"]

    failing = make_client(tmp_path / "ikinci", FakeSource(error=ConnectionError("kaynak kapalı")))
    response = get(failing)
    assert response.status_code == 502
    assert "THYAO.IS" in response.json()["detail"] and "kaynak kapalı" in response.json()["detail"]
