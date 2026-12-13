"""G-125 kabul testi: stratejinin bugünkü durumu (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.results.status as status

INDEX = pd.bdate_range("2026-11-02", periods=6)  # 2–6 Kasım (Pzt–Cum), 9 Kasım Pzt


def _series(values):
    return pd.Series(values, index=INDEX)


CLOSE = _series([100.0, 102.0, 101.0, 105.0, 110.0, 99.0])

KEYS = {"state", "previous_state", "since", "bars", "changed_today", "last_date", "entry_price", "change"}


def test_long_position_since_the_third_day():
    out = status.position_status(_series([0, 0, 1, 1, 1, 1]), CLOSE)
    assert set(out) == KEYS
    assert out["state"] == "uzun"
    assert out["previous_state"] == "nakit"
    assert out["since"] == "2026-11-04"
    assert out["bars"] == 4
    assert out["changed_today"] is False
    assert out["last_date"] == "2026-11-09"
    assert out["entry_price"] == pytest.approx(101.0)
    assert out["change"] == pytest.approx(99.0 / 101.0 - 1)


def test_short_position_gains_when_price_falls():
    out = status.position_status(_series([0, 0, 0, 0, -1, -1]), CLOSE)
    assert out["state"] == "kisa"
    assert out["since"] == "2026-11-06"
    assert out["bars"] == 2
    assert out["entry_price"] == pytest.approx(110.0)
    assert out["change"] == pytest.approx(-(99.0 / 110.0 - 1))


def test_flat_position_has_no_entry_and_change():
    out = status.position_status(_series([1, 1, 1, 0, 0, 0]), CLOSE)
    assert out["state"] == "nakit"
    assert out["previous_state"] == "uzun"
    assert out["since"] == "2026-11-05"
    assert out["bars"] == 3
    assert out["entry_price"] is None
    assert out["change"] is None


def test_change_on_the_last_bar_is_flagged():
    out = status.position_status(_series([0, 0, 0, 0, 0, 1]), CLOSE)
    assert out["changed_today"] is True
    assert out["bars"] == 1
    assert out["since"] == "2026-11-09"
    assert out["change"] == pytest.approx(0.0)


def test_state_never_changed():
    out = status.position_status(_series([0] * 6), CLOSE)
    assert out["state"] == "nakit"
    assert out["previous_state"] is None
    assert out["since"] == "2026-11-02"
    assert out["bars"] == 6
    assert out["changed_today"] is False
    one = status.position_status(pd.Series([1], index=INDEX[:1]), CLOSE.iloc[:1])
    assert one["changed_today"] is False and one["previous_state"] is None and one["bars"] == 1


def test_missing_entry_close_gives_none_not_nan():
    close = CLOSE.copy()
    close.iloc[2] = np.nan
    out = status.position_status(_series([0, 0, 1, 1, 1, 1]), close)
    assert out["entry_price"] is None
    assert out["change"] is None


def test_numpy_and_float_positions_are_accepted_and_values_are_plain_python():
    out = status.position_status(_series(np.array([0.0, 1.0, 1.0, 1.0, 1.0, 1.0])), CLOSE)
    assert out["state"] == "uzun"
    assert type(out["bars"]) is int
    assert type(out["entry_price"]) is float
    assert type(out["change"]) is float
    assert type(out["changed_today"]) is bool


def test_errors():
    with pytest.raises(ValueError, match="boş"):
        status.position_status(pd.Series([], dtype=int), pd.Series([], dtype=float))
    with pytest.raises(ValueError, match="tarih"):
        status.position_status(_series([0] * 6), pd.Series(CLOSE.values, index=INDEX + pd.Timedelta(days=1)))
    with pytest.raises(ValueError, match="pozisyon"):
        status.position_status(_series([0, 0, 2, 0, 0, 0]), CLOSE)


def test_summary_counts_states_and_today_changes():
    rows = [
        {"symbol": "A", "status": {"state": "uzun", "changed_today": True}},
        {"symbol": "B", "status": {"state": "uzun", "changed_today": False}},
        {"symbol": "C", "status": {"state": "nakit", "changed_today": True}},
        {"symbol": "D", "status": {"state": "kisa", "changed_today": False}},
        {"symbol": "E", "status": None, "error": "veri yok"},
    ]
    assert status.summarize(rows) == {"uzun": 2, "kisa": 1, "nakit": 1, "changed_today": 2, "errors": 1}
    assert status.summarize([]) == {"uzun": 0, "kisa": 0, "nakit": 0, "changed_today": 0, "errors": 0}
