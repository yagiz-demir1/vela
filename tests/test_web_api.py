"""G-074, G-078, G-082, G-087, G-083: Web arka ucu (FastAPI): sembol listesi, mum, gösterge, saatlik veri, finansallar ve izleme listeleri API'si.

Testler internete çıkmaz: sahte fiyat kaynakları ve geçici veri deposu kullanılır.
"""

import mimetypes
import os
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.data.intraday as intraday
from final_period import single_url
from vela.data.symbols import load_symbols
from vela.web.app import create_app

IST = "Europe/Istanbul"


def fake_prices():
    """2024-01-01 (pazartesi) ile 2024-01-12 arası 10 iş günü; kapanış 100, 101, ..., 109."""
    index = pd.bdate_range("2024-01-01", periods=10, name="date")
    close = pd.Series([100.0 + i for i in range(10)], index=index)
    return pd.DataFrame({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close,
                         "volume": 1000.0})


def two_bist_days_hourly():
    """İki işlem günlük sahte saatlik veri üretir."""
    idx = pd.DatetimeIndex([
        pd.Timestamp(f"2026-11-0{day} {hour}:00", tz=IST)
        for day in (2, 3) for hour in range(10, 18)
    ], name="date")
    return pd.DataFrame({
        "open": [100.0 + i for i in range(16)],
        "high": [100.5 + i for i in range(16)],
        "low": [99.5 + i for i in range(16)],
        "close": [100.25 + i for i in range(16)],
        "volume": [10.0 * (i + 1) for i in range(16)],
    }, index=idx, dtype=float)


class CountingSource:
    """load_prices'ın beklediği biçimde sahte kaynak; kaç kez çağrıldığını sayar."""

    def __init__(self, data=None, error=None):
        self.calls = 0
        self.data = fake_prices() if data is None else data
        self.error = error

    def __call__(self, ticker, start, end):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.data


class HourlySource:
    """load_hourly'nin beklediği biçimde sahte saatlik kaynak; çağrı sayısını tutar."""

    def __init__(self, data=None, error=None):
        self.calls = 0
        self.data = two_bist_days_hourly() if data is None else data
        self.error = error

    def __call__(self, symbol):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.data


@pytest.fixture
def source():
    return CountingSource()


@pytest.fixture
def hourly_source():
    return HourlySource()


@pytest.fixture
def client(source, hourly_source, tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", hourly_source=hourly_source))


def test_symbols_list_in_file_order_with_fields(client):
    response = client.get("/api/symbols")
    assert response.status_code == 200
    data = response.json()
    expected = load_symbols()
    assert [row["symbol"] for row in data] == expected["symbol"].tolist()
    thy = next(row for row in data if row["symbol"] == "THYAO.IS")
    assert thy == {"symbol": "THYAO.IS", "name": "Türk Hava Yolları", "group": "bist", "exchange": "BIST",
                   "currency": "TRY", "asset_class": "hisse", "sector": "Ulaştırma",
                   "indices": ["BIST30", "BIST100"]}


def test_daily_candles_values_order_and_unix_time(client):
    response = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    assert response.status_code == 200
    data = response.json()
    assert (data["symbol"], data["timeframe"], data["currency"], data["name"]) == ("AAPL", "1d", "USD", "Apple")
    candles = data["candles"]
    assert len(candles) == 10
    assert candles[0] == {"time": 1704067200, "open": 99.5, "high": 101.0, "low": 99.0, "close": 100.0,
                          "volume": 1000.0}  # 2024-01-01 00:00 UTC
    times = [c["time"] for c in candles]
    assert times == sorted(times)
    assert candles[-1]["close"] == 109.0


def test_weekly_candles(client):
    data = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1w"}).json()
    candles = data["candles"]
    assert len(candles) == 2
    # Haftanın mumu o haftanın son işlem günüyle (5 Ocak cuma) tarihlenir.
    assert candles[0]["time"] == 1704412800
    assert (candles[0]["open"], candles[0]["high"], candles[0]["low"], candles[0]["close"]) == (99.5, 105.0, 99.0, 104.0)
    assert candles[0]["volume"] == 5000.0


def test_missing_symbol_is_downloaded_once_then_read_from_store(client, source, tmp_path):
    assert client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).status_code == 200
    assert source.calls == 1
    assert (tmp_path / "depo" / "1d").is_dir()
    assert client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1w"}).status_code == 200
    assert client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).status_code == 200
    assert source.calls == 1


def test_source_error_is_502(tmp_path):
    source = CountingSource(error=ConnectionError("kaynak kapalı"))
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"))
    response = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    assert response.status_code == 502
    assert "AAPL" in response.json()["detail"]


def test_unknown_symbol_is_404(client):
    response = client.get("/api/candles", params={"symbol": "BOYLE_BIR_SEMBOL_YOK", "timeframe": "1d"})
    assert response.status_code == 404
    assert "BOYLE_BIR_SEMBOL_YOK" in response.json()["detail"]


@pytest.mark.parametrize("timeframe", ["5m", "", "1y"])
def test_unknown_timeframe_is_400(client, timeframe):
    response = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": timeframe})
    assert response.status_code == 400


def test_hourly_candles_and_timeframe_counts(tmp_path):
    h_source = HourlySource()
    client = TestClient(create_app(source=CountingSource(), store_root=tmp_path / "depo", hourly_source=h_source))
    res_4h = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "4h"})
    assert res_4h.status_code == 200
    data_4h = res_4h.json()
    assert len(data_4h["candles"]) == 4
    assert data_4h["timeframe"] == "4h"
    assert h_source.calls == 1

    res_1h = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "1h"})
    assert len(res_1h.json()["candles"]) == 16
    # 1 saat geçmediği için tekrar kaynak çağrılmaz.
    assert h_source.calls == 1


def test_daily_candles_do_not_call_hourly_source(tmp_path):
    h_source = HourlySource()
    c_source = CountingSource()
    client = TestClient(create_app(source=c_source, store_root=tmp_path / "depo", hourly_source=h_source))
    client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "1d"})
    assert c_source.calls == 1
    assert h_source.calls == 0


def test_hourly_source_error_behavior(tmp_path):
    store_root = tmp_path / "depo"
    err_source = HourlySource(error=ConnectionError("saatlik bağlantı hatası"))
    client = TestClient(create_app(source=CountingSource(), store_root=store_root, hourly_source=err_source))
    # Depoda saatlik veri yoksa 502
    res = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "1h"})
    assert res.status_code == 502
    assert "THYAO.IS" in res.json()["detail"]

    # Depoya eski veri koyalım ve dosyaları eskitelim
    intraday.update_hourly_store(["THYAO.IS"], source=lambda s: two_bist_days_hourly(), root=store_root)
    for path in store_root.rglob("*"):
        if path.is_file():
            os.utime(path, (0, 0))

    res_old = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "4h"})
    assert res_old.status_code == 200
    assert len(res_old.json()["candles"]) == 4
    assert "güncellenemedi" in res_old.json()["warning"]


def test_javascript_is_served_as_javascript():
    # Windows kayıt defteri .js'yi text/plain yapabiliyor; o zaman tarayıcı modülleri yüklemez.
    create_app()
    assert mimetypes.guess_type("app.js")[0] == "text/javascript"
    assert mimetypes.guess_type("lib.mjs")[0] == "text/javascript"


# --- G-078: Gösterge API Testleri ------------------------------------------------------------------

def test_indicator_calculation_rsi_with_defaults(client):
    # 10 günlük veri ile RSI(14) hepsi NaN olmalı.
    response = client.get("/api/indicator", params={"symbol": "AAPL", "name": "rsi"})
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "rsi"
    assert data["params"] == {"window": 14}
    assert len(data["series"]) == 1
    assert data["series"][0]["output"] == "rsi"
    assert data["series"][0]["points"] == []


def test_indicator_calculation_sma_with_params(client):
    # SMA(5) için ilk 4 gün NaN, 5. günden itibaren değer gelmeli.
    response = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "window": 5})
    assert response.status_code == 200
    data = response.json()
    assert data["params"] == {"window": 5}
    pts = data["series"][0]["points"]
    assert len(pts) == 6  # 10 gün - 4 gün ısınma
    assert pts[0]["value"] == pytest.approx(102.0)  # (100+101+102+103+104)/5


def test_indicator_price_source(client):
    """G-1437: fiyat kaynağı sadece kapanışa bakan göstergelerde seçilir; bilinmeyen kaynak 400."""
    query = {"symbol": "AAPL", "name": "sma", "window": 1}
    candles = client.get("/api/candles", params={"symbol": "AAPL"}).json()["candles"]
    data = client.get("/api/indicator", params={**query, "price_source": "high"}).json()
    assert data["price_source"] == "high"
    assert [p["value"] for p in data["series"][0]["points"]] == pytest.approx([c["high"] for c in candles])
    assert client.get("/api/indicator", params={**query, "price_source": "x"}).status_code == 400
    assert client.get("/api/indicator", params={"symbol": "AAPL", "name": "atr", "price_source": "high"}).status_code == 400
    listed = {d["name"]: d.get("price_source") for d in client.get("/api/indicators").json()}
    assert listed["sma"] is True and listed["atr"] is False

def test_indicator_calculation_macd_multi_outputs(client):
    response = client.get("/api/indicator", params={"symbol": "AAPL", "name": "macd"})
    assert response.status_code == 200
    data = response.json()
    assert [s["output"] for s in data["series"]] == ["macd", "signal", "hist"]


def test_indicator_weekly_timeframe(client):
    response = client.get("/api/indicator", params={"symbol": "AAPL", "name": "sma", "timeframe": "1w", "window": 2})
    assert response.status_code == 200
    data = response.json()
    assert data["timeframe"] == "1w"
    # 2 haftalık veri, SMA(2) sadece son haftada değer verir.
    assert len(data["series"][0]["points"]) == 1


@pytest.mark.parametrize(("params", "status", "msg"), [
    ({"name": "yok_boyle_gosterge"}, 400, "Bilinmeyen gösterge"),
    ({"name": "rsi", "window": "1"}, 400, "en az"),
    ({"name": "rsi", "pencere": "14"}, 400, "Bilinmeyen parametre"),
    ({"name": "rsi", "window": "abc"}, 400, "window"),
])
def test_indicator_error_cases(client, params, status, msg):
    query = {"symbol": "AAPL", **params}
    response = client.get("/api/indicator", params=query)
    assert response.status_code == status
    assert msg.lower() in response.json()["detail"].lower()


def test_indicator_unknown_symbol_404(client):
    response = client.get("/api/indicator", params={"symbol": "HATA", "name": "rsi"})
    assert response.status_code == 404


# --- Kontrol (29.11 akşamı): gerçek veride bozulabilecek yerler -------------------------------------


def test_rows_with_missing_prices_are_skipped_and_json_is_valid(tmp_path):
    data = fake_prices()
    data.iloc[3, data.columns.get_loc("open")] = float("nan")  # Yahoo bazen tek hücreyi boş verir
    data.iloc[5] = float("nan")  # bütün satır boş (ör. tatil)
    client = TestClient(create_app(source=CountingSource(data), store_root=tmp_path / "depo"))
    response = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    assert response.status_code == 200
    closes = [c["close"] for c in response.json()["candles"]]
    # Sadece açılışı boş gün kalır: açılış önceki kapanıştan doldurulur (veri temizliği, 06.12); boş satır atlanır.
    assert closes == [100.0, 101.0, 102.0, 103.0, 104.0, 106.0, 107.0, 108.0, 109.0]
    assert response.json()["candles"][3]["open"] == 102.0


def test_candles_are_sorted_and_unique():
    from vela.web.app import candles_to_json

    data = fake_prices().iloc[[2, 0, 1, 1]]  # karışık sıra ve tekrar eden gün
    data.iloc[3, data.columns.get_loc("close")] = 999.0  # tekrarın sonuncusu geçerli
    times = [c["time"] for c in candles_to_json(data)]
    assert times == sorted(set(times)) and len(times) == 3
    assert candles_to_json(data)[1]["close"] == 999.0


def make_store_old(store_root, symbol="AAPL", hours=7):
    import time
    import urllib.parse

    path = store_root / "1d" / f"{urllib.parse.quote(symbol, safe='')}.parquet"
    old = time.time() - hours * 3600
    os.utime(path, (old, old))


def test_old_store_data_is_refreshed(tmp_path, monkeypatch):
    import vela.web.app as web_app

    longer = pd.concat([fake_prices(), fake_prices().iloc[[-1]].set_axis([pd.Timestamp("2024-01-15")])])
    longer.iloc[-1, longer.columns.get_loc("close")] = 120.0
    longer.iloc[-1, longer.columns.get_loc("high")] = 121.0  # geçerli mum: aralık dışı kapanış düzeltilir (G-1067)
    source = CountingSource(fake_prices())
    store = tmp_path / "depo"
    client = TestClient(create_app(source=source, store_root=store))
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-12").date())
    assert len(client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).json()["candles"]) == 10

    # Depo yeni (6 saatten genç): ertesi gün de olsa tekrar indirilmez.
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-15").date())
    client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    assert source.calls == 1

    # Depo eski: yeni günler indirilir ve grafiğe gelir.
    make_store_old(store)
    source.data = longer
    candles = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).json()["candles"]
    assert source.calls == 2
    assert len(candles) == 11 and candles[-1]["close"] == 120.0


def test_failed_refresh_serves_stored_data_with_warning(tmp_path, monkeypatch):
    import vela.web.app as web_app

    source = CountingSource()
    store = tmp_path / "depo"
    client = TestClient(create_app(source=source, store_root=store))
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-12").date())
    client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    make_store_old(store)
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-20").date())
    source.error = ConnectionError("bağlantı yok")
    response = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"})
    assert response.status_code == 200
    data = response.json()
    assert len(data["candles"]) == 10
    assert "güncellenemedi" in data["warning"]


def test_fresh_response_has_no_warning(client):
    assert client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).json()["warning"] is None


def test_simultaneous_first_requests_download_once(tmp_path):
    import threading
    import time

    class SlowSource(CountingSource):
        def __call__(self, ticker, start, end):
            time.sleep(0.3)
            return super().__call__(ticker, start, end)

    source = SlowSource()
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"))
    statuses = []

    def request():
        statuses.append(client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).status_code)

    threads = [threading.Thread(target=request) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert statuses == [200, 200, 200]
    assert source.calls == 1


def test_indicator_uses_the_same_cleaned_candles_as_the_chart(tmp_path):
    """Ham veride tekrar eden gün ve boş kapanış varken de göstergenin her noktası bir mumun zamanında (inceleme)."""
    def dirty(ticker, start, end):
        index = pd.DatetimeIndex(list(pd.bdate_range("2025-01-01", periods=40)) + [pd.Timestamp("2025-01-10")],
                                 name="date")
        close = pd.Series([100.0 + i for i in range(41)], index=index)
        close.iloc[5] = float("nan")
        return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1.0})

    client = TestClient(create_app(source=dirty, store_root=tmp_path))
    candles = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": "1d"}).json()["candles"]
    body = client.get("/api/indicator", params={"symbol": "AAPL", "timeframe": "1d", "name": "sma",
                                                "window": "3"}).json()
    times = [p["time"] for p in body["series"][0]["points"]]
    candle_times = [c["time"] for c in candles]
    assert set(times) <= set(candle_times) and times == sorted(times)
    assert len(times) == len(candle_times) - 2  # 3 günlük ortalama: ilk 2 mum boş


# --- G-087: Finansallar API Testleri --------------------------------------------------------------

class FakeFinancialsSource:
    """get_financials için sahte veri kaynağı."""

    def __init__(self, error=None):
        self.calls = 0
        self.error = error

    def __call__(self, symbol):
        self.calls += 1
        if self.error is not None:
            raise self.error
        years = [pd.Timestamp("2024-12-31"), pd.Timestamp("2023-12-31")]
        q_dates = [pd.Timestamp("2024-09-30"), pd.Timestamp("2024-06-30")]
        return {
            "income_annual": pd.DataFrame({"Total Revenue": [500.0, 400.0], "Net Income": [50.0, 40.0]}, index=years).T,
            "income_quarterly": pd.DataFrame({"Total Revenue": [150.0, 120.0]}, index=q_dates).T,
            "balance_annual": pd.DataFrame({"Stockholders Equity": [300.0, 250.0]}, index=years).T,
            "balance_quarterly": None,
            "cashflow_annual": pd.DataFrame({"Free Cash Flow": [20.0, 15.0]}, index=years).T,
            "cashflow_quarterly": pd.DataFrame(),
            "info": {"marketCap": 1_000_000.0, "trailingPE": 10.0, "financialCurrency": "USD"}
        }


def test_financials_annual_and_quarterly(tmp_path):
    source = FakeFinancialsSource()
    client = TestClient(create_app(store_root=tmp_path / "depo", financials_source=source))

    # Yıllık tablo testi
    res_annual = client.get("/api/financials", params={"symbol": "AAPL", "period": "annual"})
    assert res_annual.status_code == 200
    data_annual = res_annual.json()
    assert data_annual["available"] is True
    assert data_annual["symbol"] == "AAPL"
    assert data_annual["period"] == "annual"
    assert data_annual["columns"] == ["2023", "2024"]
    rev = next(r for r in data_annual["income"] if r["key"] == "revenue")
    assert rev["values"] == [400.0, 500.0]
    assert data_annual["stats"]["market_cap"] == 1_000_000.0

    # Çeyreklik tablo testi
    res_q = client.get("/api/financials", params={"symbol": "AAPL", "period": "quarterly"})
    assert res_q.status_code == 200
    data_q = res_q.json()
    assert data_q["period"] == "quarterly"
    assert data_q["columns"] == ["2024 Ç2", "2024 Ç3"]


def test_financials_caching_under_store_root(tmp_path):
    source = FakeFinancialsSource()
    store_root = tmp_path / "depo"
    client = TestClient(create_app(store_root=store_root, financials_source=source))

    # İlk çağrı
    res1 = client.get("/api/financials", params={"symbol": "AAPL"})
    assert res1.status_code == 200
    assert source.calls == 1
    cache_files = list((store_root / "finansallar").glob("*.json"))
    assert len(cache_files) == 2  # G-360: bir indirme yıllık ve çeyreklik kaydı birlikte yazar

    # İkinci çağrı önbellekten gelmeli
    res2 = client.get("/api/financials", params={"symbol": "AAPL"})
    assert res2.status_code == 200
    assert source.calls == 1


def test_financials_old_cache_is_returned_without_waiting(tmp_path):
    """G-360: sekme süresi geçmiş kaydı hemen gösterir (`stale`), yenisini arka planda indirir."""
    import os
    import time
    source = FakeFinancialsSource()
    store_root = tmp_path / "depo"
    client = TestClient(create_app(store_root=store_root, financials_source=source))
    assert client.get("/api/financials", params={"symbol": "AAPL"}).json().get("stale") is None
    path = store_root / "finansallar" / "AAPL_annual.json"
    old = time.time() - 30 * 86400
    os.utime(path, (old, old))
    data = client.get("/api/financials", params={"symbol": "AAPL"}).json()
    assert data["stale"] is True and data["columns"] == ["2023", "2024"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and source.calls < 2:
        time.sleep(0.05)
    assert source.calls == 2


def test_financials_non_stock_asset_returns_200_without_source(tmp_path):
    source = FakeFinancialsSource()
    client = TestClient(create_app(store_root=tmp_path / "depo", financials_source=source))

    res = client.get("/api/financials", params={"symbol": "XU100.IS"})
    assert res.status_code == 200
    data = res.json()
    assert data["available"] is False
    assert "finansal tablo yok" in data["message"].lower()
    assert source.calls == 0


def test_financials_error_cases(tmp_path):
    source = FakeFinancialsSource()
    client = TestClient(create_app(store_root=tmp_path / "depo", financials_source=source))

    # Bilinmeyen sembol -> 404
    res_404 = client.get("/api/financials", params={"symbol": "GEÇERSİZ_SEMBOL"})
    assert res_404.status_code == 404

    # Geçersiz dönem -> 400
    res_400 = client.get("/api/financials", params={"symbol": "AAPL", "period": "aylik"})
    assert res_400.status_code == 400
    assert "aylik" in res_400.json()["detail"]

    # Kaynak hatası -> 502
    err_source = FakeFinancialsSource(error=ConnectionError("veri sağlayıcı çöktü"))
    err_client = TestClient(create_app(store_root=tmp_path / "depo_err", financials_source=err_source))
    res_502 = err_client.get("/api/financials", params={"symbol": "AAPL"})
    assert res_502.status_code == 502
    assert "AAPL" in res_502.json()["detail"]
    assert "veri sağlayıcı çöktü" in res_502.json()["detail"]


# --- G-083: İzleme Listeleri API Testleri ---------------------------------------------------------

@pytest.fixture
def watchlist_env(tmp_path, monkeypatch):
    """VELA_IZLEME_DOSYASI ortam değişkenini test için ayarlar."""
    path = tmp_path / "izleme" / "izleme_listeleri.json"
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(path))
    return path


def test_get_watchlists_order_and_builtin_flag(client, watchlist_env):
    response = client.get("/api/watchlists")
    assert response.status_code == 200
    data = response.json()
    # Hazır listeler önce gelir (07.12: endeks üyeleriyle 9 liste; 11.12: S&P 500 ile 10)
    names = [item["name"] for item in data]
    assert names[:10] == ["BIST30", "DAX40", "NASDAQ100", "Emtia", "BIST100", "MDAX", "SP100", "SP500", "FTSE100",
                          "N225"]
    assert all(item["builtin"] for item in data[:10])


def test_put_watchlist_validation_errors(client, watchlist_env):
    # Bilinmeyen sembol -> 400
    res1 = client.put("/api/watchlists/Hata", json={"symbols": ["YOKBOYLE"]})
    assert res1.status_code == 400
    assert "YOKBOYLE" in res1.json()["detail"]

    # Hazır liste adı -> 400
    res2 = client.put("/api/watchlists/BIST30", json={"symbols": ["AAPL"]})
    assert res2.status_code == 400

    # Boş ad -> 400 (FastAPI bazen 422 dönebilir, ancak ui/watchlists 400 bekler)
    res3 = client.put("/api/watchlists/ ", json={"symbols": ["AAPL"]})
    assert res3.status_code == 400


def test_delete_watchlist_success_and_errors(client, watchlist_env):
    # Olmayan liste -> 404
    assert client.delete("/api/watchlists/Yokum").status_code == 404

    # Hazır liste -> 400
    assert client.delete("/api/watchlists/Emtia").status_code == 400

    # Başarılı silme
    client.put("/api/watchlists/SilBeni", json={"symbols": ["AAPL"]})
    assert client.delete("/api/watchlists/SilBeni").status_code == 200
    assert "SilBeni" not in [item["name"] for item in client.get("/api/watchlists").json()]


def test_watchlists_security_only_put_delete(client):
    # POST ile değişiklik yapılamaz (404 veya 405)
    res = client.post("/api/watchlists/Form", json={"symbols": ["AAPL"]})
    assert res.status_code in (404, 405)


# --- G-094: strateji testi API'si (Claude yazdı, 02.12) ---

import vela.web.app as web_app
import vela.web.strategy_test_api as strategy_test_api
from vela.results.db import count_trials
from vela.strategies.python_strategy import compile_strategy, lookahead_dates

BASE = "http://127.0.0.1:8000"
OWN_PAGE = {"Origin": BASE}
ABOVE_START = '''
@strateji(ad="Ilk gunden sonra", parametreler={"esik": 100.5})
def ustunde(f, g, p):
    return f.close > p.esik, f.close < p.esik
'''
NEVER = '''
@strateji(ad="Hic girmez")
def hic(f, g, p):
    return f.close < 0, f.close < 0
'''


@pytest.fixture(autouse=True)
def all_data_in_development_period(monkeypatch):
    """G-095: strateji testi sabit final sınırına uyar. Bu dosyadaki kısa veriler bütünüyle geliştirme dönemi
    sayılsın diye sınır verinin sonrasına alınır; dönem testleri (aşağıda) kendi sınırını koyar."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")


def in_process(code, prices, params=None, timeout=10.0, memory_mb=1024, timings=None, layers=False, orders=False):
    """Testlerde hızlı olsun diye stratejiyi aynı süreçte çalıştırır (ayrı süreç G-093'ün testlerinde)."""
    strategy = compile_strategy(code)
    params = params or {}
    return {"name": strategy.name, "params": {**strategy.params, **params}, "direction": strategy.direction,
            "timing": strategy.timing, "positions": strategy.positions(prices, **params), "lookahead": lookahead_dates(strategy, prices, **params)}


@pytest.fixture
def strategy_app(source, tmp_path, monkeypatch):
    monkeypatch.setattr(strategy_test_api, "run_strategy_code", in_process)
    return create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")


def post_test(client, headers=OWN_PAGE, **body):
    return client.post(single_url(client, body.get("period")), json={"code": ABOVE_START, "symbol": "THYAO.IS", **body}, headers=headers)


def test_strategy_test_returns_metrics_curves_and_trades(strategy_app):
    data = post_test(TestClient(strategy_app, base_url=BASE), cost_bps=0).json()
    assert data["name"] == "Ilk gunden sonra" and data["params"] == {"esik": 100.5} and data["warning"] is None
    assert set(data["metrics"]) == {"total_return", "annual_return", "annual_volatility", "sharpe", "max_drawdown",
                                    "trades", "hit_rate", "real_total_return", "sortino", "profit_factor", "avg_worst", "avg_best"}
    assert set(data["benchmark"]) == {"total_return", "sharpe", "sortino", "max_drawdown", "real_total_return"}
    times = [c["time"] for c in TestClient(strategy_app).get("/api/candles?symbol=THYAO.IS").json()["candles"]]
    assert [p["time"] for p in data["equity"]] == times == [p["time"] for p in data["benchmark_equity"]]
    assert data["metrics"]["trades"] == 1
    # Kapanış 100…109; ilk gün 100 < 100,5: işlem 2. gün (101) açılır, açık kalır (çıkış null; getiri son kapanışa).
    candles = TestClient(strategy_app).get("/api/candles?symbol=THYAO.IS").json()["candles"]
    lows, highs = ([101.0, *(c[key] for c in candles[2:])] for key in ("low", "high"))
    assert data["trades"] == [{"giris_tarihi": "2024-01-02", "giris_fiyati": 101.0, "cikis_tarihi": None,
                               "cikis_fiyati": None, "yon": "uzun", "getiri": pytest.approx(109 / 101 - 1), "gun": 8,
                               "en_kotu": pytest.approx(min(lows) / 101 - 1), "en_iyi": pytest.approx(max(highs) / 101 - 1),
                               "net_getiri": pytest.approx(109 / 101 - 1)}]  # G-1420; maliyet 0
    assert isinstance(data["trades"][0]["gun"], int)
    assert data["metrics"]["total_return"] == pytest.approx(109 / 101 - 1)  # maliyet 0
    assert data["benchmark"]["total_return"] == pytest.approx(109 / 100 - 1)
    assert data["lookahead"] == [] and data["trials"] == 1


def test_values_that_cannot_be_computed_are_null(strategy_app):
    data = post_test(TestClient(strategy_app, base_url=BASE), code=NEVER).json()
    assert data["trades"] == [] and data["metrics"]["trades"] == 0
    assert data["metrics"]["hit_rate"] is None  # işlem yok: isabet oranı hesaplanamaz (NaN → null)


def test_trials_are_counted_per_test_with_screen_source(strategy_app, tmp_path):
    client = TestClient(strategy_app, base_url=BASE)
    assert [post_test(client).json()["trials"] for _ in range(3)] == [1, 2, 3]
    assert count_trials(str(tmp_path / "sonuclar.sqlite"), "gelistirme", source="ekran") == 3


def test_results_db_defaults_to_environment_variable(source, tmp_path, monkeypatch):
    monkeypatch.setattr(strategy_test_api, "run_strategy_code", in_process)
    monkeypatch.setenv("VELA_SONUC_DB", str(tmp_path / "ortam.sqlite"))
    app = create_app(source=source, store_root=tmp_path / "depo")
    assert post_test(TestClient(app, base_url=BASE)).status_code == 200
    assert count_trials(str(tmp_path / "ortam.sqlite"), "gelistirme", source="ekran") == 1


def test_strategy_errors_become_400_and_are_not_counted(strategy_app, tmp_path, monkeypatch):
    def fails(*args, **kwargs):
        raise ValueError("Strateji 10.0 saniyede bitmedi (zaman sınırı).")

    monkeypatch.setattr(strategy_test_api, "run_strategy_code", fails)
    response = post_test(TestClient(strategy_app, base_url=BASE))
    assert response.status_code == 400 and "zaman sınırı" in response.json()["detail"]
    assert count_trials(str(tmp_path / "sonuclar.sqlite"), "gelistirme", source="ekran") == 0


def test_unknown_symbol_and_non_daily_timeframe(strategy_app):
    client = TestClient(strategy_app, base_url=BASE)
    assert post_test(client, symbol="YOKBOYLE").status_code == 404
    for timeframe, reason in (("1h", "günlük"), ("4h", "günlük"), ("5m", "Bilinmeyen mum")):  # haftalık G-1771'den beri çalışır
        response = post_test(client, timeframe=timeframe)
        assert response.status_code == 400 and reason in response.json()["detail"]


@pytest.mark.parametrize("base_url, origin, status", [
    (BASE, None, 200),                                    # Origin yok (ör. komut satırı): kabul
    (BASE, BASE, 200),
    ("http://localhost:8000", "http://localhost:8000", 200),
    (BASE, "http://localhost:8000", 200),                 # aynı bilgisayar, aynı port
    (BASE, "https://kotu.example", 403),
    (BASE, "null", 403),
    (BASE, "http://127.0.0.1:9999", 403),                 # başka port
    (BASE, "https://127.0.0.1:8000", 403),                # başka şema
    ("http://kotu.example:8000", "http://kotu.example:8000", 403),  # DNS yeniden bağlama
    ("http://kotu.example:8000", None, 403),
])
def test_code_runs_only_for_requests_from_our_own_page(strategy_app, monkeypatch, base_url, origin, status):
    calls = []
    monkeypatch.setattr(strategy_test_api, "run_strategy_code", lambda *a, **k: calls.append(1) or in_process(*a, **k))
    headers = {"Origin": origin} if origin else {}
    response = post_test(TestClient(strategy_app, base_url=base_url), headers=headers)
    assert response.status_code == status, response.text
    assert len(calls) == (1 if status == 200 else 0)  # reddedilen istekte kod hiç çalışmaz


def test_form_body_is_refused(strategy_app, monkeypatch):
    calls = []
    monkeypatch.setattr(strategy_test_api, "run_strategy_code", lambda *a, **k: calls.append(1))
    response = TestClient(strategy_app, base_url=BASE).post(
        "/api/strategy/test", content="code=x&symbol=THYAO.IS",
        headers={**OWN_PAGE, "Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code in (400, 415, 422) and calls == []


def test_stale_data_warning_is_passed_through(tmp_path, monkeypatch):
    """Veri yenilenemezse test eski veriyle yapılır ve uyarı mum API'sindeki gibi döner."""
    monkeypatch.setattr(strategy_test_api, "run_strategy_code", in_process)
    source = CountingSource()
    store = tmp_path / "depo"
    client = TestClient(create_app(source=source, store_root=store, results_db=tmp_path / "s.sqlite"), base_url=BASE)
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-12").date())
    assert post_test(client, symbol="AAPL").json()["warning"] is None
    make_store_old(store)  # AAPL'nin deposu eskidi
    monkeypatch.setattr(web_app, "today", lambda: pd.Timestamp("2024-01-20").date())
    source.error = ConnectionError("bağlantı yok")
    data = post_test(client, symbol="AAPL").json()
    assert "güncellenemedi" in data["warning"] and len(data["equity"]) == 10


def test_unix_seconds_is_shared_by_candles_and_strategy_curves():
    index = pd.DatetimeIndex(["2024-01-01", "2024-01-02"])
    assert web_app.unix_seconds(index) == [1704067200, 1704153600]
    assert web_app.unix_seconds(index.tz_localize("Europe/Istanbul")) == [1704056400, 1704142800]


# --- G-095: dönem (sabit final sınırı, G-045) ve Sharpe farkı testi (G-061) ------------------------------------

from vela.engine.backtest import run_backtest  # noqa: E402
from vela.results.db import count_trials  # noqa: E402

CUTOFF = "2024-04-01"
MA_CODE = '''
@strateji(ad="Ortalama üstü", parametreler={"pencere": 10})
def ortalama(f, g, p):
    ort = g.sma(p.pencere)
    return f.close > ort, f.close < ort
'''


def wave_prices():
    """2024-01-01'den 120 iş günü, dalgalı kapanış; final sınırı (2024-04-01) verinin ortasında."""
    import numpy as np

    index = pd.bdate_range("2024-01-01", periods=120, name="date")
    close = pd.Series(100 + 5 * np.sin(np.arange(120) / 6) + np.arange(120) * 0.05, index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


@pytest.fixture
def period_app(tmp_path, monkeypatch):
    """Final sınırı 2024-04-01; stratejiye verilen fiyat tabloları `seen`'e yazılır."""
    seen = []

    def recording(code, prices, params=None, timeout=10.0, memory_mb=1024, timings=None, layers=False, orders=False):
        seen.append(prices)
        return in_process(code, prices, params)

    monkeypatch.setattr(strategy_test_api, "run_strategy_code", recording)
    monkeypatch.setenv("VELA_HOLDOUT_START", CUTOFF)
    app = create_app(source=lambda ticker, start, end: wave_prices(), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuclar.sqlite")
    app.seen = seen
    return app


def candle_times(app):
    return [c["time"] for c in TestClient(app).get("/api/candles?symbol=THYAO.IS").json()["candles"]]


def cutoff_time():
    return int(pd.Timestamp(CUTOFF, tz="UTC").timestamp())


def test_development_period_is_default_and_code_never_sees_final_data(period_app, tmp_path):
    data = post_test(TestClient(period_app, base_url=BASE), code=MA_CODE).json()
    assert data["period"] == "gelistirme" and data["cutoff"] == CUTOFF
    assert [p["time"] for p in data["equity"]] == [t for t in candle_times(period_app) if t < cutoff_time()]
    assert all(p["time"] < cutoff_time() for p in data["benchmark_equity"])
    assert period_app.seen[-1].index.max() < pd.Timestamp(CUTOFF)  # kod final verisini hiç görmedi
    db = str(tmp_path / "sonuclar.sqlite")
    assert count_trials(db, "gelistirme", source="ekran") == 1 and count_trials(db, "final") == 0
    assert data["trials"] == 1


def test_final_period_uses_history_for_warmup_and_is_counted_as_final(period_app, tmp_path):
    data = post_test(TestClient(period_app, base_url=BASE), code=MA_CODE, period="final", cost_bps=10).json()
    assert data["period"] == "final"
    final_times = [t for t in candle_times(period_app) if t >= cutoff_time()]
    assert [p["time"] for p in data["equity"]] == final_times

    # Pozisyonlar bütün veriden (ortalamanın ısınması için), sonra final günlerine kesilir.
    full = wave_prices()
    final = full[full.index >= pd.Timestamp(CUTOFF)]
    positions = compile_strategy(MA_CODE).positions(full).loc[final.index]
    expected = run_backtest(final["close"], positions, cost_bps=10)["equity"]
    assert data["equity"][-1]["value"] == pytest.approx(float(expected.iloc[-1]), rel=1e-9)

    db = str(tmp_path / "sonuclar.sqlite")
    assert count_trials(db, "final", source="ekran") == 1 and count_trials(db, "gelistirme") == 0
    assert data["trials"] == 1


def test_unknown_period_is_400_and_not_counted(period_app, tmp_path):
    response = post_test(TestClient(period_app, base_url=BASE), code=MA_CODE, period="test")
    assert response.status_code == 400 and "dönem" in response.json()["detail"].lower()
    assert period_app.seen == [] and count_trials(str(tmp_path / "sonuclar.sqlite"), "gelistirme") == 0


def test_empty_period_is_400(period_app, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2023-01-01")  # bütün veri final: geliştirme dönemi boş
    response = post_test(TestClient(period_app, base_url=BASE), code=MA_CODE)
    assert response.status_code == 400 and "veri yok" in response.json()["detail"]
    assert period_app.seen == []


def test_sharpe_difference_test_is_in_the_response(period_app):
    data = post_test(TestClient(period_app, base_url=BASE), code=MA_CODE).json()
    assert set(data["sharpe_test"]) == {"diff", "p_value"}
    assert 0.0 <= data["sharpe_test"]["p_value"] <= 1.0 and isinstance(data["sharpe_test"]["diff"], float)


def test_no_sharpe_difference_test_on_short_data(strategy_app):
    """10 günlük veri: 30 günden kısa, test yapılmaz."""
    assert post_test(TestClient(strategy_app, base_url=BASE)).json()["sharpe_test"] is None


def test_a_stuck_download_does_not_block_the_symbol_forever(tmp_path, monkeypatch):
    """Gerçek veri denemesi (06.12): takılan bir indirme sembol kilidini bırakmıyor, aynı sembolü isteyen her
    istek (toplu test, tarama, liste fiyatları) sonsuza kadar bekliyordu. Bekleme süresi sınırlı."""
    import threading

    import vela.web.app as app_module

    monkeypatch.setattr(app_module, "LOCK_WAIT_SECONDS", 0.3)
    started, release = threading.Event(), threading.Event()

    def stuck(ticker, start, end):
        started.set()
        release.wait(10)
        return fake_prices()

    client = TestClient(create_app(source=stuck, store_root=tmp_path / "depo", hourly_source=HourlySource()))
    first = threading.Thread(target=lambda: client.get("/api/candles", params={"symbol": "AAPL"}))
    first.start()
    try:
        assert started.wait(5)
        response = client.get("/api/candles", params={"symbol": "AAPL"})
        assert response.status_code == 503
        assert "AAPL" in response.json()["detail"] and "indiriliyor" in response.json()["detail"]
    finally:
        release.set()
        first.join(10)
    assert client.get("/api/candles", params={"symbol": "AAPL"}).status_code == 200


def broken_unit_prices():
    """THYAO.IS benzeri: 2005-01-03'te fiyat birimi değişmiş (×1000), eski günlerde açılış 0."""
    index = pd.bdate_range("2004-12-01", "2005-02-28", name="date")
    close = pd.Series(5.0 + 0.01 * np.arange(len(index)), index=index)
    close[index < "2005-01-03"] /= 1000
    open_ = close.shift(1).fillna(close)
    open_[index < "2004-12-10"] = 0.0
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.01, "low": np.minimum(open_, close) * 0.99,
                         "close": close, "volume": 1000.0})


@pytest.mark.parametrize("timeframe", ["1d", "1w", "1mo"])
def test_candles_are_cleaned_and_the_chart_says_so(tmp_path, timeframe):
    client = TestClient(create_app(source=CountingSource(broken_unit_prices()), store_root=tmp_path / "depo",
                                   hourly_source=HourlySource()))
    data = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": timeframe}).json()
    closes = [candle["close"] for candle in data["candles"]]
    assert max(closes) / min(closes) < 1.5  # birim kırılması düzeltildi (yoksa ×1000)
    assert all(candle["open"] > 0 for candle in data["candles"])
    assert "Veri uyarısı" in data["warning"] and "fiyat birimi" in data["warning"]


# --- Olay işaretleri (07.12): temettü, bölünme, bilanço -----------------------

class FakeEventsSource:
    def __init__(self):
        self.calls = 0

    def __call__(self, symbol):
        self.calls += 1
        index = pd.DatetimeIndex(["2024-05-09", "2024-05-10"]).tz_localize("America/New_York")
        hist = pd.DataFrame({"Close": [100.0, 98.0], "Dividends": [0.0, 1.0], "Stock Splits": [0.0, 0.0]}, index=index)
        return {"history": hist, "earnings": None, "earnings_error": "yok"}


def test_events_endpoint(tmp_path):
    source = FakeEventsSource()
    store_root = tmp_path / "depo"
    client = TestClient(create_app(store_root=store_root, events_source=source))
    res = client.get("/api/events", params={"symbol": "AAPL"})
    assert res.status_code == 200
    data = res.json()
    assert data["available"] is True
    assert data["events"] == [{"date": "2024-05-10", "type": "temettu", "amount": 1.0, "yield_pct": 1.0}]
    assert list((store_root / "olaylar").glob("*.json"))
    client.get("/api/events", params={"symbol": "AAPL"})
    assert source.calls == 1


def test_events_endpoint_non_stock_and_unknown(tmp_path):
    source = FakeEventsSource()
    client = TestClient(create_app(store_root=tmp_path / "depo", events_source=source))
    assert client.get("/api/events", params={"symbol": "XU100.IS"}).json()["available"] is False
    assert source.calls == 0
    assert client.get("/api/events", params={"symbol": "YOKBOYLE"}).status_code == 404


def test_events_endpoint_source_error_is_502(tmp_path):
    def broken(_):
        raise ConnectionError("ağ yok")
    client = TestClient(create_app(store_root=tmp_path / "depo", events_source=broken))
    res = client.get("/api/events", params={"symbol": "AAPL"})
    assert res.status_code == 502
    assert "ağ yok" in res.json()["detail"]


def test_financials_full_history_param(tmp_path):
    """G-287: `tum=true` "Tüm geçmiş" görünümünü ister (ayrı önbellek kaydı)."""
    source = FakeFinancialsSource()
    store_root = tmp_path / "depo"
    client = TestClient(create_app(store_root=store_root, financials_source=source))
    res = client.get("/api/financials", params={"symbol": "AAPL", "tum": "true"})
    assert res.status_code == 200
    assert (store_root / "finansallar" / "AAPL_annual_tum.json").is_file()
