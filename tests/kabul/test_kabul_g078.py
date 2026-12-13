"""G-078 kabul testi: göstergeler API'si (Claude yazdı, 30.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
İnternete çıkılmaz: sahte fiyat kaynağı, geçici depo.
"""

import math

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.indicators.builtin  # noqa: F401  (yerleşik göstergeleri kayıt sistemine ekler)
from vela.indicators import registry
from vela.web.app import create_app


def fake_source(ticker, start, end):
    """`load_prices` biçiminde: 2025'in ilk 120 iş günü, sabit tohumlu rastgele yürüyüş."""
    rng = np.random.default_rng(78)
    index = pd.bdate_range("2025-01-01", periods=120, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, len(index))))
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) * 1.01
    low = np.minimum(open_, close) * 0.99
    volume = rng.integers(1_000, 50_000, len(index)).astype(float)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=index)


@pytest.fixture
def client(tmp_path):
    app = create_app(source=fake_source, store_root=tmp_path)
    return TestClient(app)


def candles(client, timeframe="1d") -> pd.DataFrame:
    """Grafiğin gördüğü mumlar (`/api/candles`), zaman indeksli."""
    rows = client.get("/api/candles", params={"symbol": "AAPL", "timeframe": timeframe}).json()["candles"]
    return pd.DataFrame(rows).set_index("time")


def indicator(client, name, **params):
    query = {"symbol": "AAPL", "timeframe": params.pop("timeframe", "1d"), "name": name, **params}
    return client.get("/api/indicator", params=query)


def points(body, output):
    [serie] = [s for s in body["series"] if s["output"] == output]
    return [p["time"] for p in serie["points"]], [p["value"] for p in serie["points"]]


def test_list_contains_every_registered_indicator_with_its_metadata(client):
    response = client.get("/api/indicators")
    assert response.status_code == 200
    items = {item["name"]: item for item in response.json()}
    assert set(registry.names()) <= set(items)
    rsi = items["rsi"]
    assert rsi["title"] == "Göreceli Güç Endeksi"
    assert rsi["display"] == "panel"
    assert rsi["levels"] == [30, 70]
    assert rsi["outputs"] == ["rsi"]
    assert rsi["params"]["window"]["default"] == 14 and rsi["params"]["window"]["min"] == 2
    assert items["sma"]["display"] == "fiyat" and items["sma"]["levels"] == []
    assert items["bollinger"]["outputs"] == ["mid", "upper", "lower"]
    assert items["bollinger"]["params"]["k"]["type"] == "float"


def test_rsi_matches_registry_on_the_same_candles_and_skips_warm_up(client):
    df = candles(client)
    expected = registry.compute("rsi", df, window=14)["rsi"].dropna()
    response = indicator(client, "rsi")
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["title"], body["display"], body["levels"]) == (
        "rsi", "Göreceli Güç Endeksi", "panel", [30, 70])
    assert body["params"] == {"window": 14}  # kullanılan parametreler (varsayılanlar dahil)
    times, values = points(body, "rsi")
    assert times == [int(t) for t in expected.index]
    assert np.allclose(values, expected.to_numpy())
    assert len(times) < len(df)  # ısınma dönemindeki boş değerler gönderilmez
    assert set(times) <= set(df.index)  # her nokta bir mumun zamanında


def test_parameters_are_applied_with_their_types(client):
    df = candles(client)
    body = indicator(client, "sma", window="5").json()
    times, values = points(body, "sma")
    assert body["params"] == {"window": 5}
    assert times[0] == int(df.index[4])
    assert values[0] == pytest.approx(df["close"].iloc[:5].mean())

    body = indicator(client, "bollinger", window="10", k="1.5").json()
    assert body["params"] == {"window": 10, "k": 1.5}
    expected = registry.compute("bollinger", df, window=10, k=1.5)["upper"].dropna()
    times, values = points(body, "upper")
    assert times == [int(t) for t in expected.index] and np.allclose(values, expected.to_numpy())


def test_every_output_is_returned_and_all_values_are_finite(client):
    body = indicator(client, "macd").json()
    assert [s["output"] for s in body["series"]] == ["macd", "signal", "hist"]
    for serie in body["series"]:
        assert serie["points"]
        assert all(math.isfinite(p["value"]) for p in serie["points"])


def test_weekly_candles_are_used_for_weekly_timeframe(client):
    weekly = candles(client, "1w")
    expected = registry.compute("sma", weekly, window=4)["sma"].dropna()
    times, values = points(indicator(client, "sma", window="4", timeframe="1w").json(), "sma")
    assert times == [int(t) for t in expected.index] and np.allclose(values, expected.to_numpy())


@pytest.mark.parametrize(("params", "status", "text"), [
    ({"name": "boyle_bir_gosterge_yok"}, 400, "Bilinmeyen gösterge"),
    ({"name": "rsi", "window": "1"}, 400, "en az"),
    ({"name": "rsi", "pencere": "14"}, 400, "Bilinmeyen parametre"),
    ({"name": "rsi", "window": "on dört"}, 400, "window"),
])
def test_bad_requests_get_a_turkish_message(client, params, status, text):
    name = params.pop("name")
    response = indicator(client, name, **params)
    assert response.status_code == status
    assert text in response.json()["detail"]


def test_unknown_symbol_is_404(client):
    response = client.get("/api/indicator", params={"symbol": "YOKBOYLE", "timeframe": "1d", "name": "rsi"})
    assert response.status_code == 404
