"""G-882: veri karnesi (hizalanmış tablonun her sütunu için kapsam, bayatlık, şüpheli gün ve zamanlama kuralı)."""

import json

import numpy as np
import pandas as pd
import pytest

from vela.data import readiness


def table(**columns) -> pd.DataFrame:
    days = pd.bdate_range("2026-01-05", periods=60)
    data = {name: np.asarray(values, dtype="float64") for name, values in columns.items()}
    frame = pd.DataFrame(data, index=days)
    frame.index.name = "date"
    return frame


def steady(n=60, start=100.0):
    return start * np.cumprod(np.full(n, 1.001))


def row_of(card, column):
    return next(row for row in card if row["column"] == column)


def test_card_has_one_row_per_column_with_coverage_fields():
    close = steady()
    close[[10, 11]] = np.nan  # iki tatil günü
    close[:5] = np.nan  # seri 6. günde başlar
    card = readiness.card(table(**{"close:AAA": close, "faiz:USD": np.full(60, 4.5)}))
    assert [row["column"] for row in card] == ["close:AAA", "faiz:USD"]
    row = row_of(card, "close:AAA")
    days = pd.bdate_range("2026-01-05", periods=60)
    assert row["first"] == days[5].date().isoformat() and row["last"] == days[-1].date().isoformat()
    assert row["days"] == 55 and row["missing"] == 2
    assert row["missing_share"] == pytest.approx(2 / 55, abs=1e-4)
    assert row["longest_gap"] == 2 and row["stale"] == 0 and row["suspicious"] == 0
    assert row["level"] == "tamam" and row["kind"] == "close"
    assert row["timing"]  # her sütunun zamanlama kuralı yazılı


def test_timing_rule_depends_on_the_column_kind():
    card = readiness.card(table(**{"close:AAA": steady(), "enflasyon:cpi_us": np.full(60, 3.0),
                                   "jeopolitik:gpr": np.full(60, 100.0), "olay:us_tufe": np.zeros(60),
                                   "haber:siyaset:secim": np.zeros(60)}))
    timings = {row["column"]: row["timing"] for row in card}
    assert len(set(timings.values())) == 5
    assert "yayın" in timings["enflasyon:cpi_us"].lower()
    assert "olay gün" in timings["jeopolitik:gpr"].lower()


def test_big_one_day_moves_count_as_suspicious():
    close = steady()
    close[20] = close[19] * 3.5  # ×3'ten büyük
    close[21:] = close[21:] * 3.5  # kalıcı birim değişimi değil, gerçek sıçrama gibi
    close[40] = close[39] / 4  # 1/3'ten küçük
    close[41:] = close[41:] / 4
    close[50] = close[49] * 2.9  # eşiğin altında
    close[51:] = close[51:] * 2.9
    row = row_of(readiness.card(table(**{"close:AAA": close})), "close:AAA")
    assert row["suspicious"] == 2
    assert row["level"] == "uyari" and any("şüpheli" in note for note in row["notes"])


def test_suspicious_move_is_measured_across_a_holiday():
    close = steady()
    close[30] = np.nan
    close[31:] = close[31:] * 5  # tatilin ertesi günü ×5: önceki işlem gününe göre ölçülür
    assert row_of(readiness.card(table(**{"close:AAA": close})), "close:AAA")["suspicious"] == 1


def test_long_gap_in_a_close_column_is_a_warning():
    close = steady()
    close[20:20 + readiness.MAX_GAP_DAYS + 1] = np.nan
    row = row_of(readiness.card(table(**{"close:AAA": close})), "close:AAA")
    assert row["longest_gap"] == readiness.MAX_GAP_DAYS + 1 and row["level"] == "uyari"


def test_holiday_length_gap_is_not_a_warning():
    """Bayram ya da Japonya'nın uzun tatili gibi 6 iş günlük boşluk veri kesintisi değildir."""
    close = steady()
    close[20:26] = np.nan
    row = row_of(readiness.card(table(**{"close:AAA": close})), "close:AAA")
    assert row["longest_gap"] == 6 and row["level"] == "tamam"


def test_yield_series_are_not_checked_for_suspicious_ratios():
    """^IRX gibi tahvil getirisi sıfıra yakınken ×3 olabilir; bu fiyat hatası değildir."""
    rate = np.full(60, 0.05)
    rate[30:] = 0.2
    assert row_of(readiness.card(table(**{"close:^IRX": rate})), "close:^IRX")["suspicious"] == 0


def test_many_missing_days_in_a_close_column_is_a_warning():
    close = steady()
    close[::5] = np.nan  # %20 eksik, en uzun boşluk 1 gün
    row = row_of(readiness.card(table(**{"close:AAA": close})), "close:AAA")
    assert row["longest_gap"] == 1 and row["missing_share"] > readiness.MAX_MISSING_SHARE
    assert row["level"] == "uyari"


def test_stale_series_is_a_warning_but_known_ended_sources_are_info():
    close = steady()
    close[-(readiness.MAX_STALE_DAYS + 1):] = np.nan
    ended = np.full(60, 1.0)
    ended[-30:] = np.nan
    card = readiness.card(table(**{"close:AAA": close, "close:BBB": steady(),
                                   "jeopolitik:polecat_catisma_dunya": ended,
                                   "jeopolitik:ucdp_can_kaybi_dunya": ended}))
    assert row_of(card, "close:AAA")["stale"] == readiness.MAX_STALE_DAYS + 1
    assert row_of(card, "close:AAA")["level"] == "uyari"
    assert row_of(card, "jeopolitik:polecat_catisma_dunya")["level"] == "bilgi"
    assert row_of(card, "jeopolitik:ucdp_can_kaybi_dunya")["level"] == "bilgi"


def test_empty_column_keeps_its_row_as_a_warning():
    row = row_of(readiness.card(table(**{"close:AAA": steady(), "makro:yok": np.full(60, np.nan)})), "makro:yok")
    assert row["first"] is None and row["days"] == 0 and row["level"] == "uyari"


def test_summary_counts_levels_and_lists_the_worst_columns_first():
    close = steady()
    close[20:32] = np.nan
    card = readiness.card(table(**{"close:AAA": steady(), "close:BBB": close, "makro:yok": np.full(60, np.nan)}))
    summary = readiness.summary(card)
    assert summary["columns"] == 3
    assert summary["levels"] == {"tamam": 1, "uyari": 2, "bilgi": 0}
    assert [row["column"] for row in summary["worst"]][:2] == ["makro:yok", "close:BBB"]
    assert len(summary["worst"]) <= readiness.WORST


def test_card_is_json_serializable():
    json.dumps(readiness.card(table(**{"close:AAA": steady()})))


def test_cli_prints_the_warning_columns(tmp_path, capsys):
    from vela.data import panel

    close = steady()
    close[20:32] = np.nan
    path = tmp_path / panel.PANEL_FILE
    panel.write(table(**{"close:AAA": steady(), "close:BBB": close}), path)
    assert readiness.main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "close:BBB" in out and "close:AAA" not in out
