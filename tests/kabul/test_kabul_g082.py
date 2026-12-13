"""G-082 kabul testi: web'de saatlik zaman dilimleri (Claude yazdı, 30.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.

İnternete çıkılmaz: sahte günlük ve saatlik kaynak, geçici depo.
"""

import os

import pandas as pd
from fastapi.testclient import TestClient

import vela.data.intraday as intraday

from vela.web.app import create_app  # noqa: E402

IST = "Europe/Istanbul"


def daily_source(ticker, start, end):
    index = pd.bdate_range("2026-10-01", periods=30, name="date")
    close = pd.Series([100.0 + i for i in range(30)], index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


def two_bist_days(start_price=100.0):
    """2–3 Kasım 2026, 10:00–17:00 arası 8'er saatlik mum (İstanbul saati); değerler sırayla artar."""
    index = pd.DatetimeIndex([pd.Timestamp(f"2026-11-0{day} {hour}:00", tz=IST)
                              for day in (2, 3) for hour in range(10, 18)])
    base = pd.Series([start_price + i for i in range(len(index))], index=index, dtype=float)
    return pd.DataFrame({"open": base, "high": base + 0.5, "low": base - 0.5, "close": base + 0.25,
                         "volume": pd.Series([10.0 * (i + 1) for i in range(len(index))], index=index)})


class HourlySource:
    """`load_hourly(symbol, source=...)` biçiminde sahte saatlik kaynak; çağrı sayısını tutar."""

    def __init__(self, data=None, error=None):
        self.data = two_bist_days() if data is None else data
        self.error = error
        self.calls = 0

    def __call__(self, symbol):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data


def make_client(tmp_path, hourly):
    return TestClient(create_app(source=daily_source, store_root=tmp_path, hourly_source=hourly))


def get(client, timeframe, symbol="THYAO.IS"):
    return client.get("/api/candles", params={"symbol": symbol, "timeframe": timeframe})


def seconds(ts) -> int:
    return int(pd.Timestamp(ts).tz_convert("UTC").timestamp())


def test_four_hour_candles_match_resample_hours(tmp_path):
    client = make_client(tmp_path, HourlySource())
    response = get(client, "4h")
    assert response.status_code == 200
    bars = response.json()["candles"]
    expected = intraday.resample_hours(intraday.load_hourly("THYAO.IS", source=lambda s: two_bist_days()), 4, IST)
    assert len(bars) == 4
    assert [b["time"] for b in bars] == [seconds(t) for t in expected.index]
    assert bars[0]["time"] == seconds(pd.Timestamp("2026-11-02 10:00", tz=IST))
    assert bars[1]["time"] == seconds(pd.Timestamp("2026-11-02 14:00", tz=IST))
    first = bars[0]
    assert (first["open"], first["high"], first["low"], first["close"], first["volume"]) == (
        100.0, 103.5, 99.5, 103.25, 100.0)  # 10:00–13:00 mumları: 100…103; hacim 10+20+30+40


def test_one_and_two_hour_counts(tmp_path):
    client = make_client(tmp_path, HourlySource())
    assert len(get(client, "1h").json()["candles"]) == 16
    assert len(get(client, "2h").json()["candles"]) == 8


def test_hourly_data_is_downloaded_once_and_daily_does_not_use_it(tmp_path):
    source = HourlySource()
    client = make_client(tmp_path, source)
    assert get(client, "1d").status_code == 200
    assert source.calls == 0  # günlük mumlar saatlik kaynağa dokunmaz
    get(client, "1h")
    get(client, "4h")
    get(client, "2h")
    assert source.calls == 1  # 1 saatten yeni veri tekrar indirilmez


def test_download_error_without_stored_data_is_502(tmp_path):
    client = make_client(tmp_path, HourlySource(error=ConnectionError("kaynak kapalı")))
    response = get(client, "1h")
    assert response.status_code == 502
    assert "THYAO.IS" in response.json()["detail"]


def test_download_error_with_stored_data_returns_old_data_with_warning(tmp_path):
    intraday.update_hourly_store(["THYAO.IS"], source=lambda s: two_bist_days(), root=tmp_path)
    for path in tmp_path.rglob("*"):  # depodaki dosyaları eskit: yenileme denensin
        if path.is_file():
            os.utime(path, (0, 0))
    client = make_client(tmp_path, HourlySource(error=ConnectionError("kaynak kapalı")))
    response = get(client, "4h")
    assert response.status_code == 200
    body = response.json()
    assert len(body["candles"]) == 4
    assert body["warning"] and "kaynak kapalı" in body["warning"]


def test_unknown_timeframe_still_400(tmp_path):
    client = make_client(tmp_path, HourlySource())
    assert get(client, "3h").status_code == 400
