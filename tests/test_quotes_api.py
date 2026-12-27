"""G-114: izleme listesi için son fiyat ve günlük değişim API'si (ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.web.app import create_app
from vela.web.quotes_api import MAX_SYMBOLS, common_reason, quote


def source(ticker, start, end):
    if ticker == "AKBNK.IS":
        raise RuntimeError("kaynak cevap vermedi")
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2024-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"))


def test_quote_from_prices():
    index = pd.bdate_range("2025-01-01", periods=3)
    prices = pd.DataFrame({"close": [100.0, 110.0, 99.0]}, index=index)
    assert quote("X", prices) == {"symbol": "X", "close": 99.0, "prev_close": 110.0,
                                  "change": pytest.approx(-0.1), "date": "2025-01-03"}
    one = quote("X", prices.iloc[:1])
    assert one["close"] == 100.0 and one["prev_close"] is None and one["change"] is None
    assert quote("X", prices.iloc[:0]) == {"symbol": "X", "close": None, "prev_close": None, "change": None,
                                           "date": None, "error": "Veri yok."}


def test_quotes_for_several_symbols(client):
    body = client.get("/api/quotes", params={"symbols": "GARAN.IS,AKBNK.IS,AAPL,YOKBOYLE"}).json()
    assert [row["symbol"] for row in body] == ["GARAN.IS", "AKBNK.IS", "AAPL", "YOKBOYLE"]  # istenen sırada
    garan = source("GARAN.IS", None, None)["close"]
    assert body[0]["close"] == pytest.approx(garan.iloc[-1]) and body[0]["date"] == "2025-12-31"
    assert body[0]["change"] == pytest.approx(garan.iloc[-1] / garan.iloc[-2] - 1)
    assert body[1]["close"] is None and "alınamadı" in body[1]["error"]  # bir sembolün hatası diğerlerini bozmaz
    assert body[2]["close"] is not None and "error" not in body[2]
    assert body[3]["close"] is None and "Bilinmeyen sembol" in body[3]["error"]


def test_limits(client):
    assert client.get("/api/quotes").status_code == 422
    assert client.get("/api/quotes", params={"symbols": " , "}).status_code == 422
    too_many = ",".join(f"S{i}" for i in range(MAX_SYMBOLS + 1))
    assert client.get("/api/quotes", params={"symbols": too_many}).status_code == 422
    repeated = client.get("/api/quotes", params={"symbols": "AAPL,AAPL"}).json()
    assert [row["symbol"] for row in repeated] == ["AAPL"]  # tekrar eden sembol bir kez


def test_successful_quotes_are_cached_but_errors_are_retried(monkeypatch):
    from fastapi import FastAPI

    import vela.web.quotes_api as quotes_api

    calls = []

    def read_daily(symbol):
        calls.append(symbol)
        if symbol == "AKBNK.IS" and calls.count(symbol) == 1:
            raise RuntimeError("geçici hata")
        return pd.DataFrame({"close": [10.0, 11.0]}, index=pd.bdate_range("2025-01-01", periods=2))

    app = FastAPI()
    quotes_api.register_quote_routes(app, read_daily=read_daily)
    client = TestClient(app)
    first = client.get("/api/quotes", params={"symbols": "GARAN.IS,AKBNK.IS"}).json()
    second = client.get("/api/quotes", params={"symbols": "GARAN.IS,AKBNK.IS"}).json()
    assert calls == ["GARAN.IS", "AKBNK.IS", "AKBNK.IS"]  # başarılı satır bellekten; hatalı yeniden denendi
    assert first[1]["close"] is None and second[1]["close"] == 11.0 and second[0] == first[0]
    monkeypatch.setattr(quotes_api, "CACHE_SECONDS", 0)
    client.get("/api/quotes", params={"symbols": "GARAN.IS"})
    assert calls.count("GARAN.IS") == 2  # süre dolunca yeniden okunur



def test_failed_row_names_the_symbol_once_and_gives_the_reason(client):
    """G-910: listede "–" görünen satırın nedeni; sembolsüz neden listenin altındaki ortak notta kullanılır."""
    row = client.get("/api/quotes", params={"symbols": "AKBNK.IS"}).json()[0]
    assert row["error"] == "AKBNK.IS için veri alınamadı: kaynak cevap vermedi"
    assert row["reason"] == "kaynak cevap vermedi"


@pytest.mark.parametrize("detail", ["{} için veri alınamadı: kaynak cevap vermedi", "{} için veri boş döndü veya bulunamadı.",
                                    "{} verisi şu an başka bir istekte indiriliyor; biraz sonra tekrar deneyin."])
def test_same_cause_gives_the_same_reason_for_every_symbol(detail):
    reasons = {common_reason(symbol, detail.format(symbol)) for symbol in ("AAPL", "MSFT")}
    assert len(reasons) == 1 and "AAPL" not in reasons.pop()


def test_month_line_is_sent_only_when_asked(client):
    """G-1971: Pano'daki küçük çizgiler; son 22 kapanış, eskiden yeniye."""
    plain = client.get("/api/quotes", params={"symbols": "GARAN.IS"}).json()[0]
    assert "spark" not in plain
    rows = client.get("/api/quotes", params={"symbols": "GARAN.IS,AKBNK.IS", "spark": "1"}).json()
    assert rows[0]["spark"] == pytest.approx(source("GARAN.IS", None, None)["close"].tail(22).tolist())
    assert rows[0]["spark"][-1] == rows[0]["close"] == plain["close"]
    assert rows[1]["close"] is None and "spark" not in rows[1]
