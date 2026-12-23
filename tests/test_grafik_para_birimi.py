"""G-340: Grafikte para birimi (TL / USD / EUR): her mum kendi gününün kuruyla, bütün geçmiş boyunca.

Testler internete çıkmaz: sahte fiyat ve kur kaynakları.
"""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import chart_currency
from vela.web.app import create_app

DAYS = pd.bdate_range("2024-01-01", periods=10, name="date")  # 01.01 (pzt) … 12.01 (cuma)


def prices(values, index=DAYS):
    close = pd.Series([float(v) for v in values], index=index)
    return pd.DataFrame({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


def usdtry():
    """USD/TRY 03.01'de başlar (ilk iki gün kur yok); 08–10.01 eksik (son bilinen: 05.01)."""
    days = [d for d in DAYS[2:] if d.strftime("%m-%d") not in ("01-08", "01-09", "01-10")]
    return prices([30 + DAYS.get_loc(d) for d in days], pd.DatetimeIndex(days, name="date"))


FX = {"USDTRY=X": usdtry(), "EURUSD=X": prices([1.25] * 10), "GBPUSD=X": prices([1.5] * 10)}


class Source:
    """load_prices'ın beklediği sahte kaynak: kur sembolleri kendi verisiyle, diğerleri 100, 101, …"""

    def __call__(self, ticker, start, end):
        return FX.get(ticker, prices(range(100, 110)))


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=Source(), store_root=tmp_path / "depo"))


def closes(body):
    return {pd.Timestamp(c["time"], unit="s").strftime("%m-%d"): c["close"] for c in body["candles"]}


def rate_on(day):
    """Sahte USD/TRY'nin o güne kadarki son değeri."""
    fx = FX["USDTRY=X"]["close"]
    return float(fx[fx.index <= pd.Timestamp(f"2024-{day}")].iloc[-1])


def test_default_is_unchanged_local_currency(client):
    body = client.get("/api/candles", params={"symbol": "THYAO.IS"}).json()
    assert body["display_currency"] == "TRY"
    assert closes(body)["01-01"] == 100.0
    same = client.get("/api/candles", params={"symbol": "THYAO.IS", "currency": "TRY"}).json()
    assert same["candles"] == body["candles"] and same["warning"] is None


def test_usd_each_candle_uses_its_own_day_rate_and_history_before_fx_is_dropped(client):
    body = client.get("/api/candles", params={"symbol": "THYAO.IS", "currency": "USD"}).json()
    got = closes(body)
    assert body["display_currency"] == "USD"
    assert "01-01" not in got and "01-02" not in got  # kur verisi yok: gösterilmez
    assert got["01-03"] == pytest.approx(102 / 32)
    assert got["01-05"] == pytest.approx(104 / 34)
    # Eksik günlerde son bilinen (geçmiş) kur: 05.01'in kuru
    assert got["01-09"] == pytest.approx(106 / 34)
    assert got["01-11"] == pytest.approx(108 / 38)
    candle = body["candles"][0]
    assert candle["high"] == pytest.approx(103 / 32) and candle["low"] == pytest.approx(101 / 32)
    assert candle["volume"] == 1000.0  # hacim (adet) değişmez
    assert "2024-01-03" in body["warning"] and "2 mum" in body["warning"]
    assert "1 mumda güncel kur yoktu" in body["warning"]  # 10.01: son kur 5 gün önce


def test_eur_goes_through_usd(client):
    got = closes(client.get("/api/candles", params={"symbol": "THYAO.IS", "currency": "EUR"}).json())
    assert got["01-04"] == pytest.approx(103 / 33 / 1.25)


def test_usd_stock_to_try_and_london_pence(client):
    got = closes(client.get("/api/candles", params={"symbol": "AAPL", "currency": "TRY"}).json())
    assert got["01-04"] == pytest.approx(103 * 33)
    pence = closes(client.get("/api/candles", params={"symbol": "III.L", "currency": "USD"}).json())
    assert pence["01-01"] == pytest.approx(100 * 0.01 * 1.5)  # peni → sterlin → dolar


def test_weekly_candle_is_built_from_converted_days(client):
    body = client.get("/api/candles", params={"symbol": "THYAO.IS", "timeframe": "1w", "currency": "USD"}).json()
    first = body["candles"][0]  # 03–05.01
    assert first["close"] == pytest.approx(104 / 34)
    assert first["high"] == pytest.approx(max((102 + 1) / 32, (103 + 1) / 33, (104 + 1) / 34))
    assert first["open"] == pytest.approx((102 - 0.5) / 32)


def test_no_lookahead_future_rates_do_not_change_past_candles():
    info = {"symbol": "THYAO.IS", "currency": "TRY", "exchange": "BIST", "asset_class": "hisse"}
    stock = prices(range(100, 110))
    fx = usdtry()
    base, _ = chart_currency.convert(stock, info, "USD", lambda s: fx)
    changed = fx.copy()
    changed.loc[changed.index > "2024-01-05", "close"] *= 3
    after, _ = chart_currency.convert(stock, info, "USD", lambda s: changed)
    pd.testing.assert_series_equal(base["close"][:"2024-01-05"], after["close"][:"2024-01-05"])


def test_intraday_uses_previous_day_rate():
    info = {"symbol": "THYAO.IS", "currency": "TRY", "exchange": "BIST", "asset_class": "hisse"}
    hours = pd.DatetimeIndex([pd.Timestamp("2024-01-04 10:00", tz="Europe/Istanbul"),
                              pd.Timestamp("2024-01-04 17:00", tz="Europe/Istanbul")])
    out, note = chart_currency.convert(prices([100, 100], hours), info, "USD", lambda s: usdtry(), intraday=True)
    assert list(out["close"]) == pytest.approx([100 / 32, 100 / 32])  # 04.01'in değil 03.01'in kuru
    assert note is None  # kur eksik değil: uyarı yok


def test_fx_pair_and_unknown_currency_are_400(client):
    assert client.get("/api/candles", params={"symbol": "USDTRY=X", "currency": "USD"}).status_code == 400
    assert client.get("/api/candles", params={"symbol": "THYAO.IS", "currency": "XYZ"}).status_code == 400


def test_indicator_is_computed_on_converted_candles(client):
    body = client.get("/api/indicator", params={"symbol": "THYAO.IS", "name": "sma", "window": 2,
                                                "currency": "USD"}).json()
    points = {pd.Timestamp(p["time"], unit="s").strftime("%m-%d"): p["value"] for p in body["series"][0]["points"]}
    assert points["01-04"] == pytest.approx((102 / 32 + 103 / 33) / 2)


def test_drawings_are_kept_per_currency(tmp_path):
    from test_drawings import BASE, OWN_PAGE, TREND
    client = TestClient(create_app(source=Source(), store_root=tmp_path / "depo"), base_url=BASE)
    put = client.put("/api/drawings?symbol=THYAO.IS&currency=USD", json={"drawings": [TREND]}, headers=OWN_PAGE)
    assert put.status_code == 200
    assert client.get("/api/drawings?symbol=THYAO.IS&currency=USD").json()["drawings"] == [TREND]
    assert client.get("/api/drawings?symbol=THYAO.IS").json()["drawings"] == []  # TL çizimleri ayrı
    assert client.get("/api/drawings?symbol=THYAO.IS&currency=XYZ").status_code == 400
    assert client.get("/api/drawings?symbol=THYAO.IS&currency=TRY").json()["drawings"] == []  # kendi parası = TL


def test_bond_yield_is_not_converted():
    """G-1096: ^TNX yüzde cinsinden getiridir; kurla çarpılmaz."""
    with pytest.raises(ValueError, match="Tahvil"):
        chart_currency.check_target({"symbol": "^TNX", "currency": "USD", "asset_class": "tahvil"}, "TRY")
    chart_currency.check_target({"symbol": "AAPL", "currency": "USD", "asset_class": "hisse"}, "TRY")
