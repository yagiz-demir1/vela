"""08.12 optimizasyon: çok sembollü sayfalarda eskimiş semboller aynı anda (paralel) indirilir.

Önce semboller tek tek, sırayla indiriliyordu: Yahoo'da sembol başına ~0,5 sn ile günün ilk BIST30 taraması
~16 sn, Nikkei 225 taraması dakikalar sürüyordu. Sonuçlar değişmemeli; sadece bekleme kısalmalı.
Kaynak sahtedir (ağa çıkılmaz); aynı anda kaç indirmenin sürdüğü sayılır.
"""

import threading
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.web.app as web_app
from vela.web.app import create_app

FAILING = "SI=F"


class CountingSource:
    """Her çağrıda kısa bekleyen sahte kaynak: en çok kaç çağrının aynı anda sürdüğünü ve sembol başına çağrı
    sayısını tutar. FAILING hata verir."""

    def __init__(self, delay=0.05):
        self.delay = delay
        self.lock = threading.Lock()
        self.running = 0
        self.max_running = 0
        self.calls: dict[str, int] = {}

    def __call__(self, ticker, start, end):
        with self.lock:
            self.running += 1
            self.max_running = max(self.max_running, self.running)
            self.calls[ticker] = self.calls.get(ticker, 0) + 1
        try:
            time.sleep(self.delay)
            if ticker == FAILING:
                raise ConnectionError("sahte kaynak hatası")
            index = pd.bdate_range("2018-01-01", pd.Timestamp.today().normalize(), name="date")
            rng = np.random.default_rng(sum(map(ord, ticker)))
            close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, len(index)))), index=index)
            return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close,
                                 "volume": 1000.0})
        finally:
            with self.lock:
                self.running -= 1


def make_client(tmp_path, source):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")


def test_scan_downloads_stale_symbols_in_parallel_once_and_gives_the_same_result(tmp_path):
    # Tek tarama, bütün beklentiler aynı sonuç üzerinde ölçülür (G-1120).
    parallel = CountingSource()
    first = make_client(tmp_path / "a", parallel)
    data = first.get("/api/scan", params={"condition": "close > 0", "universe": "Emtia"}).json()
    assert parallel.max_running > 1  # aynı anda birden çok indirme
    assert parallel.max_running <= web_app.PREFETCH_WORKERS
    assert set(data["errors"]) == {FAILING} and "sahte kaynak hatası" in data["errors"][FAILING]
    assert parallel.calls[FAILING] == 1  # ön indirmede hata verdi; tarama döngüsü bir daha denemez
    assert all(count == 1 for count in parallel.calls.values())
    scanned = dict(parallel.calls)

    # Aynı tarama, sembol sembol (önceden indirilmiş depo) aynı sonucu verir.
    sequential = CountingSource(delay=0)
    client = make_client(tmp_path / "b", sequential)
    for symbol in scanned:
        client.get("/api/candles", params={"symbol": symbol})
    again = client.get("/api/scan", params={"condition": "close > 0", "universe": "Emtia"}).json()
    assert data == again

    first.get("/api/candles", params={"symbol": FAILING})
    assert parallel.calls[FAILING] == 2  # hata hatırlanmaz; kullanıcı tekrar denerse yeniden indirilir

    first.get("/api/market-summary", params={"group": "emtia"})
    ok = {symbol for symbol in scanned if symbol != FAILING}
    assert all(parallel.calls[symbol] == scanned[symbol] for symbol in ok)  # 6 saatlik tazelik kuralı aynı


def test_market_summary_and_quotes_download_in_parallel(tmp_path):
    source = CountingSource()
    client = make_client(tmp_path, source)
    summary = client.get("/api/market-summary", params={"group": "emtia"}).json()
    assert source.max_running > 1
    assert any(row.get("error") for row in summary["rows"] if row["symbol"] == FAILING)
    assert all("error" not in row for row in summary["rows"] if row["symbol"] != FAILING)

    source2 = CountingSource()
    client2 = make_client(tmp_path / "q", source2)  # fiyat önbelleği ortak: başka semboller
    rows = client2.get("/api/quotes", params={"symbols": "THYAO.IS,ASELS.IS,GARAN.IS,AKBNK.IS"}).json()
    assert source2.max_running > 1
    assert [row["symbol"] for row in rows] == ["THYAO.IS", "ASELS.IS", "GARAN.IS", "AKBNK.IS"]  # sıra korunur
    assert all(row["close"] is not None for row in rows)


@pytest.mark.parametrize("path", ["batch", "portfolio"])
def test_multi_symbol_tests_prefetch_in_parallel(tmp_path, path):
    source = CountingSource()
    client = make_client(tmp_path, source)
    code = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
    own = {"Origin": "http://127.0.0.1:8000"}
    if path == "batch":
        response = client.post("/api/strategy/batch", json={"code": code, "universe": "Emtia"}, headers=own)
    else:
        response = client.post("/api/strategy/portfolio", json={
            "sleeves": [{"code": code, "universe": "Emtia"}, {"code": code, "symbol": "GC=F"}]}, headers=own)
    assert response.status_code == 200, response.text
    assert source.max_running > 1
