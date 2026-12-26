"""G-1725…G-1727: endeks sayfasının oynaklık ve zirveden uzaklık grafikleri: hesap ve API."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data.index_stats import WINDOW, index_stats
from vela.metrics.basic import annual_volatility
from vela.web.app import create_app


def closes(values, end="2026-12-23"):
    return pd.Series(np.asarray(values, dtype=float), index=pd.bdate_range(end=end, periods=len(values), name="date"))


def walk(count, seed=1):
    return closes(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.01, count))))


def test_volatility_is_the_yearly_movement_of_the_last_30_days():
    close = walk(400)
    stats = index_stats(close)
    assert WINDOW == 30
    assert stats["volatility"][-1] == pytest.approx(annual_volatility(close.iloc[-31:]), abs=1e-5)  # 31 kapanış = 30 hareket
    assert stats["volatility_average"] == pytest.approx(np.mean([v for v in stats["volatility"] if v is not None]), abs=1e-5)
    assert stats["days"][-1] == "2026-12-23"
    assert len(stats["days"]) == len(stats["volatility"]) == len(stats["drawdown"])


def test_drawdown_uses_the_highest_close_of_five_years():
    stats = index_stats(closes([100, 120, 90, 108, 126, 113.4] + [113.4] * 40))
    assert stats["drawdown"][:6] == pytest.approx([0, 0, -0.25, -0.1, 0, -0.1])
    assert stats["worst"] == pytest.approx(-0.25)


def test_window_is_five_years_but_the_peak_before_it_counts():
    """Aralığın ilk günü zirve sayılmaz: bir önceki yılın zirvesi de 5 yıllık pencerededir. 5 yıldan eski zirve sayılmaz."""
    close = closes(np.full(8 * 261, 100.0))
    close[close.index < "2020-06-01"] = 400.0  # 5 yıldan eski: bugüne göre sayılmaz
    close[(close.index >= "2021-10-01") & (close.index < "2021-10-15")] = 125.0
    stats = index_stats(close)
    assert stats["days"][0] == "2021-12-23" and stats["complete"] is True
    assert stats["drawdown"][0] == pytest.approx(-0.75)  # o günün 5 yılında 400 var
    assert stats["drawdown"][-1] == pytest.approx(0)
    assert stats["change_5y"] == pytest.approx(0)


def test_short_history_is_marked():
    stats = index_stats(walk(500))
    assert stats["complete"] is False and stats["change_5y"] is None
    assert stats["volatility"][:30] == [None] * 30 and stats["volatility"][30] is not None


def test_too_short_or_broken_history_gives_no_chart():
    with pytest.raises(ValueError):
        index_stats(walk(30))
    with pytest.raises(ValueError):
        index_stats(pd.Series(dtype=float))
    gap = walk(200)
    gap.iloc[50] = np.nan
    assert None not in index_stats(gap)["volatility"][30:]


def source(ticker, start, end):
    close = walk(1600)
    if ticker == "^FCHI":
        raise ConnectionError("kaynak kapalı")
    if ticker == "^GDAXI":
        close.iloc[-60] = close.iloc[-61] * 3  # kapanış günün aralığının dışında: kaynak hatası
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1.0}, index=close.index)
    if ticker == "^GDAXI":
        frame.loc[frame.index[-60], ["open", "high", "low"]] = close.iloc[-61]
    return frame[frame.index >= pd.Timestamp(start)]


def test_api(tmp_path):
    client = TestClient(create_app(source=source, store_root=tmp_path))
    stats = client.get("/api/index/stats", params={"symbol": "^GDAXI"}).json()
    assert stats["symbol"] == "^GDAXI" and stats["days"][-1] == "2026-12-23"
    assert max(value for value in stats["volatility"] if value is not None) < 0.4  # hatalı kapanış atıldı
    assert client.get("/api/index/stats", params={"symbol": "NQ=F"}).json()["symbol"] == "^NDX"  # vadelide dayanak endeks
    assert client.get("/api/index/stats", params={"symbol": "AAPL"}).status_code == 422
    assert client.get("/api/index/stats", params={"symbol": "^VIX"}).status_code == 422  # oynaklığın oynaklığı gösterilmez
    failed = client.get("/api/index/stats", params={"symbol": "^FCHI"})
    assert failed.status_code >= 400 and failed.json()["detail"]
