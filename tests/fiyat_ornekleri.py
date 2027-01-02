"""Hypothesis testlerinin rastgele fiyat örnekleri (G-2126): tatil, sıçrama, donuk fiyat, hacimsiz gün, eksik açılış."""

import numpy as np
import pandas as pd
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st

# Tohum sabit: aynı kod her makinede aynı örneklerle denenir, test bir gün geçip ertesi gün düşmez.
FIXED = settings(derandomize=True, deadline=None, database=None, suppress_health_check=[HealthCheck.too_slow])
SEEDS = st.integers(0, 2**32 - 1)


@st.composite
def prices(draw, least: int, most: int) -> pd.DataFrame:
    """Günlük mumlar. Gürültü tohumdan gelir; düşen örneği okunur kılan olayları kütüphane ekler ve eksiltir."""
    days = draw(st.integers(least, most))
    rng = np.random.default_rng(draw(SEEDS))
    moves = rng.normal(0.0003, 0.02, days)
    spot = st.integers(0, days - 1)
    for day in draw(st.lists(spot, max_size=2)):  # boşluk: tek günde sert hareket
        moves[day] = draw(st.sampled_from((-0.7, -0.2, 0.2, 0.7)))
    halt = draw(st.integers(0, 12))
    start = draw(spot)
    moves[start:start + halt] = 0.0  # fiyatı donmuş günler
    close = 100 * np.exp(np.cumsum(moves))
    open_ = close * (1 + rng.normal(0, 0.005, days))
    spread = np.abs(rng.normal(0, 0.01, days)) * close
    spread[start:start + halt] = 0.0
    open_[start:start + halt] = close[start:start + halt]
    frame = pd.DataFrame({"open": open_, "high": np.maximum(close, open_) + spread, "low": np.minimum(close, open_) - spread,
                          "close": close, "volume": rng.integers(1_000, 100_000, days).astype(float)},
                         index=_days(draw, days))
    frame.iloc[start:start + halt, 4] = 0.0  # donmuş günde hacim de yok
    frame.iloc[:draw(st.one_of(st.just(0), spot)), 0] = np.nan  # eski kayıtta açılış yok
    frame.iloc[days - draw(st.sampled_from((0, 0, 1))) * draw(st.integers(0, days)):, 0] = np.nan  # son günlerinki gelmemiş
    return frame


def _days(draw, count: int) -> pd.DatetimeIndex:
    """İş günleri; bir kısmı ya da bir hafta boyu tatil."""
    first = pd.Timestamp("2019-01-01") + pd.Timedelta(days=draw(st.integers(0, 2000)))
    pool = pd.bdate_range(first, periods=count + 20)
    week = draw(st.integers(0, count))
    off = set(range(week, week + draw(st.integers(0, 7)))) | set(draw(st.lists(st.integers(0, count), max_size=5)))
    return pool.delete(sorted(off))[:count]


@st.composite
def two_futures(draw, least: int = 60) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Aynı geçmişin iki devamı ve ortak gün sayısı. İkinci devam boş da olabilir (veri o gün bitiyor)."""
    past = draw(prices(least, max(260, least + 100)))
    return _continued(draw, past), past.copy() if draw(st.booleans()) else _continued(draw, past), len(past)


def _continued(draw, past: pd.DataFrame) -> pd.DataFrame:
    later = draw(prices(1, 40))
    scale = draw(st.sampled_from((0.1, 1.0, 10.0))) * past["close"].iloc[-1] / 100
    later = later.assign(**{column: later[column] * scale for column in ("open", "high", "low", "close")})
    later.index = pd.bdate_range(past.index[-1] + pd.Timedelta(days=draw(st.integers(1, 10))), periods=len(later))
    return pd.concat([past, later])
