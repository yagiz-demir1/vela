"""G-427: jeopolitik risk endeksi (GPR, Caldara ve Iacoviello) günlük verisi. Ağa çıkılmaz: kaynak sahte."""

import io
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import gpr

TODAY = date(2026, 12, 12)
PAGE = """<html><body>
<a href="gpr_files/data_gpr_export.xls">Monthly, Excel format</a>
<a href="gpr_files/data_gpr_daily_recent_20261207.xls">Excel format</a>
<a href='gpr_files/data_gpr_daily_recent_20261207.dta'>Stata format</a>
</body></html>"""


def stata(frame: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    frame.to_stata(buffer, write_index=False)
    return buffer.getvalue()


def source_frame(start="1998-12-25", end="2026-12-06") -> pd.DataFrame:
    days = pd.date_range(start, end, freq="D")
    base = 80 + 20 * np.sin(np.arange(len(days)) / 50)
    return pd.DataFrame({"DAY": days.strftime("%Y%m%d").astype(int), "N10D": 100, "GPRD": base,
                         "GPRD_ACT": base / 2, "GPRD_THREAT": base * 1.5, "date": days, "GPRD_MA7": base})


def fake(page=PAGE, frame=None, seen=None):
    data = stata(source_frame() if frame is None else frame)

    def fetch_text(url):
        if seen is not None:
            seen.append(url)
        return page

    def fetch_bytes(url):
        if seen is not None:
            seen.append(url)
        return data
    return fetch_text, fetch_bytes


# --- kaynak -------------------------------------------------------------------------------------------------------------


def test_daily_stata_link_is_found_on_the_page():
    assert gpr.find_link(PAGE) == "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent_20261207.dta"
    with pytest.raises(ValueError, match="bağlantısı"):
        gpr.find_link("<html><a href='gpr_files/data_gpr_export.xls'>x</a></html>")


def test_stata_file_becomes_dated_rows_with_three_indexes():
    frame = gpr.parse_stata(stata(source_frame("2026-11-30", "2026-12-06")))
    assert list(frame.columns) == ["gprd", "gprd_act", "gprd_threat"]
    assert frame.index[0] == pd.Timestamp("2026-11-30") and len(frame) == 7
    assert frame["gprd_threat"].iloc[0] == pytest.approx(frame["gprd"].iloc[0] * 1.5)
    without_date = source_frame("2026-11-30", "2026-12-06").drop(columns="date")  # sadece DAY (YYYYAAGG) varsa
    assert gpr.parse_stata(stata(without_date)).index[-1] == pd.Timestamp("2026-12-06")
    with pytest.raises(ValueError, match="GPRD_ACT"):
        gpr.parse_stata(stata(source_frame("2026-11-30", "2026-12-06").drop(columns="GPRD_ACT")))


def test_update_writes_rows_from_1999_and_second_run_changes_nothing(tmp_path):
    seen = []
    report = gpr.update(*fake(seen=seen), folder=tmp_path, today=TODAY)
    assert report["status"] == "guncellendi" and report["last_date"] == "2026-12-06"
    lines = (tmp_path / "gpr.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "date,gprd,gprd_act,gprd_threat" and lines[1].startswith("1999-01-01,")
    assert lines[-1].startswith("2026-12-06,") and len(lines[1].split(",")[1].split(".")[1]) == 2  # iki ondalık
    assert seen == [gpr.PAGE_URL, "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent_20261207.dta"]
    assert gpr.update(*fake(), folder=tmp_path, today=TODAY)["status"] == "ayni"
    loaded = gpr.load(tmp_path)
    assert loaded.index[0] == pd.Timestamp("1999-01-01") and list(loaded.columns) == ["gprd", "gprd_act", "gprd_threat"]


@pytest.mark.parametrize("frame, message", [
    (source_frame(end="2026-10-01"), "güncel değil"),
    (source_frame().assign(GPRD=-1.0), "negatif"),
    (source_frame(start="2020-01-01"), "kısa"),
    (pd.concat([source_frame(), source_frame("2026-12-06", "2026-12-06")]), "aynı gün"),
])
def test_bad_source_leaves_the_file_unchanged(tmp_path, frame, message):
    gpr.update(*fake(), folder=tmp_path, today=TODAY)
    before = (tmp_path / "gpr.csv").read_text(encoding="utf-8")
    report = gpr.update(*fake(frame=frame), folder=tmp_path, today=TODAY)
    assert report["status"] == "hata" and message in report["message"]
    assert (tmp_path / "gpr.csv").read_text(encoding="utf-8") == before


def test_main_prints_one_line_and_fails_on_error(tmp_path, monkeypatch, capsys):
    real = gpr.update
    monkeypatch.setattr(gpr, "update", lambda: real(*fake(), folder=tmp_path, today=TODAY))
    assert gpr.main() == 0
    assert "jeopolitik risk endeksi (GPR): guncellendi" in capsys.readouterr().out
    monkeypatch.setattr(gpr, "update", lambda: real(*fake(page="<html></html>"), folder=tmp_path, today=TODAY))
    assert gpr.main() == 1
    assert "hata" in capsys.readouterr().out


# --- olay gününe hizalama --------------------------------------------------------------------------------------------------


def write_history(folder, special: dict[str, float] | None = None, end="2026-12-08"):
    """60 haftalık dosya: hafta içi gazeteleri 100, cumartesi 50, pazar 40; `special` günleri verilen değerde."""
    folder.mkdir(parents=True, exist_ok=True)
    days = pd.date_range(pd.Timestamp(end) - pd.Timedelta(weeks=60), end, freq="D")
    values = pd.Series(np.where(days.dayofweek == 5, 50.0, np.where(days.dayofweek == 6, 40.0, 100.0)), index=days)
    for day, value in (special or {}).items():
        values[pd.Timestamp(day)] = value
    text = "date,gprd,gprd_act,gprd_threat\n" + "".join(f"{d:%Y-%m-%d},{v},{v / 2},{v * 2}\n" for d, v in values.items())
    (folder / "gpr.csv").write_text(text, encoding="utf-8")


def test_values_are_relative_to_the_usual_level_of_the_same_weekday(tmp_path):
    """Hafta sonu baskıları hep daha düşüktür; oran her günü kendi hafta gününün geçmiş medyanına böler."""
    write_history(tmp_path, {"2026-12-05": 150.0, "2026-12-08": 300.0})  # cumartesi 3 katı, salı 3 katı
    adjusted = gpr.weekday_adjusted(gpr.load(tmp_path))
    assert adjusted.iloc[:52 * 7].isna().all().all()  # aynı hafta gününden 52 geçmiş değer gerekir
    assert adjusted.loc["2026-11-28", "gprd"] == pytest.approx(100.0)  # olağan cumartesi (50) da 100'dür
    assert adjusted.loc["2026-12-05", "gprd"] == pytest.approx(300.0) and adjusted.loc["2026-12-08", "gprd"] == pytest.approx(300.0)
    assert adjusted.loc["2026-12-05", "gprd_act"] == pytest.approx(300.0)
    # Sadece geçmişten: sonraki günler değişince önceki oranlar değişmez.
    write_history(tmp_path, {"2026-12-05": 150.0, "2026-12-08": 9000.0})
    again = gpr.weekday_adjusted(gpr.load(tmp_path))
    pd.testing.assert_frame_equal(again.loc[:"2026-12-07"], adjusted.loc[:"2026-12-07"])


def test_paper_of_the_next_day_is_written_on_the_event_day(tmp_path):
    """Gazete günü D, bir önceki günün olaylarını yazar: D'nin değeri D−1 iş gününe yazılır. Pazar ve pazartesi
    gazeteleri (hafta sonu olayları) kullanılmaz; ertesi günün gazetesi henüz yoksa değer boştur."""
    write_history(tmp_path, {"2026-12-01": 110.0, "2026-12-02": 120.0, "2026-12-03": 130.0, "2026-12-04": 140.0,
                             "2026-12-05": 75.0, "2026-12-06": 900.0, "2026-12-07": 800.0, "2026-12-08": 160.0})
    days = pd.bdate_range("2026-11-30", "2026-12-08")  # pzt 30.11 … sal 08.12
    out = gpr.on_event_days(days, tmp_path)
    assert list(out.columns) == ["jeopolitik:gpr", "jeopolitik:gpr_eylem", "jeopolitik:gpr_tehdit"]
    # pzt ← salı gazetesi (110), …, cuma ← cumartesi gazetesi (75; olağanı 50 → 150), pzt 07.12 ← salı 08.12 (160)
    assert out["jeopolitik:gpr"].tolist()[:6] == pytest.approx([110.0, 120.0, 130.0, 140.0, 150.0, 160.0])
    assert np.isnan(out["jeopolitik:gpr"].iloc[6])  # salı 08.12: çarşamba gazetesi henüz yok
    assert out["jeopolitik:gpr_eylem"].iloc[0] == pytest.approx(110.0) and out["jeopolitik:gpr_tehdit"].iloc[0] == pytest.approx(110.0)


def test_missing_file_gives_empty_columns(tmp_path):
    out = gpr.on_event_days(pd.bdate_range("2026-12-01", periods=3), tmp_path)
    assert out.isna().all().all() and len(out) == 3
    assert gpr.load(tmp_path).empty


def test_real_repository_file_catches_known_shocks_without_a_monday_artifact():
    """Depodaki gerçek dosya: bilinen büyük olaylar kendi gününde sıçrama verir; sıçramalar tek bir hafta gününe
    yığılmaz (hafta günü düzeltmesi olmadan %70'i pazartesiydi)."""
    days = pd.bdate_range("2000-01-03", "2025-12-31")
    index = gpr.on_event_days(days, Path(__file__).resolve().parents[1] / "veri" / "jeopolitik")["jeopolitik:gpr"]
    jump = index.diff()
    threshold = jump.rolling(252, min_periods=252).quantile(0.98).shift(1)
    spikes = jump[jump >= threshold].index
    for day in ("2001-09-11", "2005-07-07", "2020-01-03", "2022-02-24", "2025-06-13"):
        assert pd.Timestamp(day) in spikes, day
    shares = pd.Series(spikes.dayofweek).value_counts(normalize=True)
    assert shares.max() < 0.40 and len(shares) == 5
