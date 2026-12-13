"""G-124 kabul testi: faiz kararları dosyası için değişim noktaları ve birleştirme (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

import vela.data.rates_update as ru


def _daily(values, start="2026-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="D"), dtype=float)


def _frame(rows):
    return pd.DataFrame(rows, columns=["date", "annual_pct"])


def test_change_points_keeps_first_value_and_every_change():
    daily = _daily([4.0, 4.0, np.nan, 4.0, 3.75, 3.75, 3.5, 3.5])
    out = ru.change_points(daily)
    assert list(out.columns) == ["date", "annual_pct"]
    assert out["date"].tolist() == ["2026-01-01", "2026-01-05", "2026-01-07"]
    assert out["annual_pct"].tolist() == [4.0, 3.75, 3.5]
    assert out.index.tolist() == [0, 1, 2]


def test_change_points_ignores_noise_below_four_decimals_and_sorts():
    daily = _daily([2.0, 2.00000001, 2.25])
    shuffled = daily.iloc[[2, 0, 1]]
    out = ru.change_points(shuffled)
    assert out["date"].tolist() == ["2026-01-01", "2026-01-03"]
    assert out["annual_pct"].tolist() == [2.0, 2.25]


def test_change_points_empty_and_all_nan_give_empty_frame():
    for daily in (pd.Series([], dtype=float, index=pd.DatetimeIndex([])), _daily([np.nan, np.nan])):
        out = ru.change_points(daily)
        assert list(out.columns) == ["date", "annual_pct"]
        assert len(out) == 0


def test_change_points_rejects_duplicate_dates():
    daily = pd.Series([1.0, 2.0], index=pd.DatetimeIndex(["2026-01-01", "2026-01-01"]))
    with pytest.raises(ValueError, match="tarih"):
        ru.change_points(daily)


def test_midpoint_of_a_target_range():
    upper = _daily([4.5, 4.5, 4.25])
    lower = _daily([4.25, 4.25, 4.0])
    mid = ru.midpoint(upper, lower)
    assert mid.tolist() == [4.375, 4.375, 4.125]
    assert mid.index.equals(upper.index)
    # Ortak olmayan günler ve NaN düşer
    lower_short = _daily([4.25, np.nan], start="2026-01-02")
    mid2 = ru.midpoint(upper, lower_short)
    assert mid2.index.tolist() == [pd.Timestamp("2026-01-02")]
    assert mid2.tolist() == [4.375]


def test_merge_appends_only_changes_after_the_last_file_date():
    existing = _frame([("2025-06-11", 2.0), ("2026-06-17", 2.25)])
    update = _frame([("2024-01-01", 4.0), ("2026-06-17", 2.25), ("2026-09-16", 2.5), ("2026-12-10", 2.5)])
    merged, notes = ru.merge_rates(existing, update)
    assert merged["date"].tolist() == ["2025-06-11", "2026-06-17", "2026-09-16"]
    assert merged["annual_pct"].tolist() == [2.0, 2.25, 2.5]
    assert notes == []
    # Girdiler değişmez
    assert existing["date"].tolist() == ["2025-06-11", "2026-06-17"]


def test_merge_notes_a_source_that_disagrees_on_the_last_file_date():
    existing = _frame([("2026-01-23", 37.0), ("2026-10-23", 36.0)])
    update = _frame([("2026-01-01", 38.0), ("2026-10-01", 35.0), ("2026-12-11", 34.0)])
    merged, notes = ru.merge_rates(existing, update)
    assert merged["date"].tolist() == ["2026-01-23", "2026-10-23", "2026-12-11"]
    assert merged["annual_pct"].tolist() == [37.0, 36.0, 34.0]
    assert len(notes) == 1
    assert "2026-10-23" in notes[0] and "35" in notes[0] and "36" in notes[0]


def test_merge_without_source_value_on_the_last_date_has_no_note():
    existing = _frame([("2026-10-23", 36.0)])
    update = _frame([("2026-11-01", 34.0)])  # kaynak son dosya tarihinden sonra başlıyor
    merged, notes = ru.merge_rates(existing, update)
    assert merged["annual_pct"].tolist() == [36.0, 34.0]
    assert notes == []


def test_merge_with_empty_update_returns_the_file_unchanged():
    existing = _frame([("2026-10-23", 36.0)])
    merged, notes = ru.merge_rates(existing, _frame([]))
    assert merged["date"].tolist() == ["2026-10-23"]
    assert notes == []


def test_merge_into_an_empty_file_takes_the_update():
    update = _frame([("2026-01-01", 1.0), ("2026-02-01", 1.0), ("2026-03-01", 1.5)])
    merged, notes = ru.merge_rates(_frame([]), update)
    assert merged["date"].tolist() == ["2026-01-01", "2026-03-01"]
    assert merged["annual_pct"].tolist() == [1.0, 1.5]
    assert notes == []
