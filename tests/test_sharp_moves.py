"""G-2000: sert hareketler; tek gün ve birkaç güne yayılan, örtüşmeyen dönemler."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import sharp_moves
from vela.causal.influence import CAUSES

DAYS = pd.bdate_range("2024-01-01", periods=400)


def table(**shares: dict[int, float]) -> pd.DataFrame:
    """Her pay küçük, düzenli salınır; `shares`: pay → {gün sırası: hareket}."""
    wave = np.where(np.arange(len(DAYS)) % 2, 0.5, -0.5)
    days = pd.DataFrame({name: wave * (1.0 if name in ("own", "market") else 0.0) for name in (*CAUSES, "rest", "own")}, index=DAYS)
    for name, moves in shares.items():
        for place, move in moves.items():
            days.iloc[place, days.columns.get_loc(name)] = move
    days["move"] = days[[*CAUSES, "rest", "own"]].sum(axis=1)
    return days.assign(by_sector=True)


def spans(days: pd.DataFrame, since: str = "2024-01-01") -> list[tuple]:
    return [(DAYS.get_loc(move.first), DAYS.get_loc(move.last), move.layer) for move in sharp_moves.find(days, pd.Timestamp(since))]


def test_one_sharp_day_is_one_move():
    assert spans(table(own={300: -6.0})) == [(300, 300, "company")]


def test_a_fall_spread_over_days_is_one_move():
    """Commerzbank 20–30 Kasım 2026: hiçbir günü tek başına sert değildi, yedi günde %14 düştü."""
    assert spans(table(own=dict.fromkeys(range(300, 307), -1.4))) == [(300, 306, "company")]


def test_quiet_days_have_no_move():
    assert spans(table()) == []


def test_the_layer_is_the_largest_share():
    assert spans(table(market={300: 6.0})) == [(300, 300, "market")]
    assert spans(table(rest={300: 6.0})) == [(300, 300, "sector")]


def test_moves_do_not_overlap_and_start_at_since():
    days = table(own={250: 6.0, 300: -6.0, 301: -6.0}, market={301: -6.0})
    assert spans(days, str(DAYS[280].date())) == [(300, 301, "company")]


def test_a_day_is_measured_against_the_days_before_it():
    """Kendi büyüklüğü olağan ölçüsünü büyütüp hareketi saklayamaz."""
    [move] = sharp_moves.find(table(own={300: -50.0}), DAYS[0])
    assert move.score == pytest.approx(100, rel=0.05)


def test_the_company_share_against_the_visible_move_is_not_a_move():
    """Borsa çökerken az düşen hisse kendi payıyla "yükselmiştir": grafikte öyle bir yükseliş yoktur, dönem borsanındır."""
    assert spans(table(own={300: 4.0}, market={300: -9.0})) == [(300, 300, "market")]


def test_the_period_grows_over_the_days_that_belong_to_it():
    """Commerzbank 23–27 Kasım 2026: son iki gün en sertiydi, ama düşüş üç gün önce başlamıştı."""
    assert spans(table(own=dict(zip(range(300, 305), (-0.9, -0.4, -0.5, -2.0, -1.5), strict=True)))) == [(300, 304, "company")]


def test_a_sharp_day_does_not_swallow_the_small_day_after_it():
    assert spans(table(own={300: -8.0, 301: -0.6})) == [(300, 300, "company")]


def test_one_visible_fall_is_split_between_the_market_and_the_company():
    """Commerzbank 17–30 Kasım 2026: önce DAX'la, sonra o yükselirken tek başına düştü."""
    days = table(market=dict.fromkeys(range(296, 300), -2.0) | {300: 1.0, 301: 0.5}, own=dict.fromkeys(range(296, 300), 0.0) | dict.fromkeys(range(300, 305), -2.0))
    assert spans(days) == [(296, 299, "market"), (300, 304, "company")]
