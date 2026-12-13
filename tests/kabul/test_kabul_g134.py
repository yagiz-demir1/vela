"""G-134 kabul testi: piyasa özeti hesapları (Claude yazdı, 06.12).


"""

import numpy as np
import pandas as pd
import pytest

import vela.data.market_summary as ms

INDEX = pd.bdate_range("2024-12-02", "2026-12-04")  # son gün Cuma 4 Aralık 2026
CLOSE = pd.Series(np.arange(len(INDEX)) + 100.0, index=INDEX)


def base(day):
    return CLOSE.asof(pd.Timestamp(day))


def test_period_changes():
    out = ms.period_changes(CLOSE)
    last = CLOSE.iloc[-1]
    assert out["last"] == last and out["last_date"] == "2026-12-04"
    assert out["1g"] == pytest.approx(last / CLOSE.iloc[-2] - 1)
    assert out["1h"] == pytest.approx(last / base("2026-11-27") - 1)
    assert out["1a"] == pytest.approx(last / base("2026-11-04") - 1)
    assert out["3a"] == pytest.approx(last / base("2026-09-04") - 1)
    assert out["ybb"] == pytest.approx(last / base("2025-12-31") - 1)  # önceki yılın son kapanışı
    assert out["1y"] == pytest.approx(last / base("2025-12-04") - 1)
    assert all(type(value) is float for key, value in out.items() if key != "last_date")


def test_short_or_gappy_series():
    short = CLOSE.iloc[-3:].copy()
    out = ms.period_changes(short)
    assert out["1y"] is None and out["ybb"] is None and out["1a"] is None
    assert out["1g"] == pytest.approx(short.iloc[-1] / short.iloc[-2] - 1)
    gappy = CLOSE.copy()
    gappy.iloc[-2] = np.nan  # NaN atılır: bir önceki geçerli kapanış kullanılır
    assert ms.period_changes(gappy)["1g"] == pytest.approx(CLOSE.iloc[-1] / CLOSE.iloc[-3] - 1)
    single = ms.period_changes(CLOSE.iloc[-1:])
    assert single["1g"] is None and single["last"] == CLOSE.iloc[-1]
    with pytest.raises(ValueError, match="boş"):
        ms.period_changes(pd.Series([], dtype=float))


def test_sparkline():
    points = ms.sparkline(CLOSE, days=30, points=10)
    assert 2 <= len(points) <= 10
    assert points[-1] == ["2026-12-04", float(CLOSE.iloc[-1])]
    dates = [p[0] for p in points]
    assert dates == sorted(dates) and dates[0] >= "2026-11-04"
    assert all(type(p[1]) is float for p in points)
    few = ms.sparkline(CLOSE.iloc[-3:], days=30, points=10)
    assert len(few) == 3
    assert ms.sparkline(pd.Series([], dtype=float)) == []


def test_rate_summary():
    rates = pd.Series([45.0, 50.0, 47.5], index=pd.to_datetime(["2024-01-26", "2024-03-22", "2024-12-27"]))
    assert ms.rate_summary(rates) == {"rate": 47.5, "since": "2024-12-27", "previous": 50.0, "change": -2.5}
    assert ms.rate_summary(rates, as_of="2024-06-01") == {"rate": 50.0, "since": "2024-03-22", "previous": 45.0,
                                                          "change": 5.0}
    assert ms.rate_summary(rates, as_of="2024-02-01") == {"rate": 45.0, "since": "2024-01-26", "previous": None,
                                                          "change": None}
    assert ms.rate_summary(rates, as_of="2023-01-01") is None
    assert ms.rate_summary(pd.Series([], dtype=float)) is None
