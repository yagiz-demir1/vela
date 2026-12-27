"""Tarama formülünün denetimi ve sektör süzgeci (G-650). Formülü G-1781'den beri bağlı yapay zekâ yazar; ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.scan.check import check_formula
from vela.web.app import create_app


@pytest.mark.parametrize("formula", [
    "rsi(close, 14) < 30 and volume > 1.5 * sma(volume, 20)", 'close < bollinger(20, 2, column="lower")',
    # Finansal oran, makro ve endeks verisi sahte tabloda yok: sadece yapı denetlenir, tarama hesaplar.
    "fk() < 10 and pddd_yuzdelik() < 25", "faiz_try() > 30", "goreli_guc() > 0"])
def test_valid_formulas_pass(formula):
    check_formula(formula)


@pytest.mark.parametrize("formula, error", [
    ("", "boş"), ("close + 1", "mantıksal"), ("fk() + 1", "mantıksal"), ("olmayan(close, 3) > 1", "Bilinmeyen fonksiyon"),
    ("shift(close, -1) > close", ""), ("close > ", ""), ("close > 1 or " * 500 + "close > 1", "uzun"),
    ("close > 9**9**9", "hesaplanamadı")])
def test_invalid_formulas_are_refused(formula, error):
    with pytest.raises(ValueError, match=error):
        check_formula(formula)


def source(ticker, start, end):
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=300, name="date")
    close = pd.Series(100 + 0.1 * np.arange(300), index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo"))


def test_api_lists_sectors_and_filters_scan_by_sector(client):
    sectors = client.get("/api/scan/sectors").json()["sectors"]
    assert "Banka" in sectors and sectors == sorted(sectors)
    everyone = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30"}).json()
    banks = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30", "sector": "Banka"}).json()
    assert 0 < banks["total"] < everyone["total"] and banks["sector"] == "Banka"
    assert {row["symbol"] for row in banks["results"]} <= {"AKBNK.IS", "GARAN.IS", "ISCTR.IS", "YKBNK.IS",
                                                           "VAKBN.IS", "HALKB.IS", "TSKB.IS", "SKBNK.IS"}
    empty = client.get("/api/scan", params={"condition": "close > 0", "universe": "Emtia", "sector": "Banka"})
    assert empty.status_code == 400 and "bu sektörde hisse yok" in empty.json()["detail"]
