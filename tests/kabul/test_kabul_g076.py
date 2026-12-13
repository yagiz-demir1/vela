"""G-076 kabul testi: saatlik veri ve 2/4 saatlik mumlar (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import pandas as pd
import pytest

import vela.data.intraday as intraday

IST = "Europe/Istanbul"
NY = "America/New_York"


def hourly(times, tz, start_price=100.0):
    """Verilen yerel saatlerde (ör. "2026-11-02 10:00") saatlik mumlar; değerler sırayla artar."""
    index = pd.DatetimeIndex([pd.Timestamp(t, tz=tz) for t in times])
    n = len(index)
    base = pd.Series([start_price + i for i in range(n)], index=index, dtype=float)
    return pd.DataFrame({
        "open": base,
        "high": base + 0.5,
        "low": base - 0.5,
        "close": base + 0.25,
        "volume": pd.Series([10.0 * (i + 1) for i in range(n)], index=index),
    })


def bist_two_days():
    times = [f"2026-11-0{day} {hour}:00" for day in (2, 3) for hour in range(10, 18)]
    return hourly(times, IST)


def test_four_hour_bist_bars_by_hand():
    df = bist_two_days()
    out = intraday.resample_hours(df, 4, IST)
    assert len(out) == 4
    first = out.iloc[0]
    # İlk dilim 10:00–13:00 mumları (değerler 100, 101, 102, 103).
    assert first["open"] == 100.0
    assert first["high"] == 103.5
    assert first["low"] == 99.5
    assert first["close"] == 103.25
    assert first["volume"] == 10 + 20 + 30 + 40
    assert out.index[0] == pd.Timestamp("2026-11-02 10:00", tz=IST)
    assert out.index[1] == pd.Timestamp("2026-11-02 14:00", tz=IST)
    assert out.index[2] == pd.Timestamp("2026-11-03 10:00", tz=IST)
    # Zaman UTC olarak da aynı an: 10:00 İstanbul = 07:00 UTC.
    assert out.index[0] == pd.Timestamp("2026-11-02 07:00", tz="UTC")


def test_two_hour_bars_and_one_hour_copy():
    df = bist_two_days()
    assert len(intraday.resample_hours(df, 2, IST)) == 8
    same = intraday.resample_hours(df, 1, IST)
    pd.testing.assert_frame_equal(same, df, check_freq=False)
    assert same is not df


def test_us_session_last_bar_is_shorter():
    times = ["2026-11-02 09:30", "2026-11-02 10:30", "2026-11-02 11:30", "2026-11-02 12:30",
             "2026-11-02 13:30", "2026-11-02 14:30", "2026-11-02 15:30"]
    out = intraday.resample_hours(hourly(times, NY), 4, NY)
    assert len(out) == 2
    assert out.index[1] == pd.Timestamp("2026-11-02 13:30", tz=NY)
    assert out.iloc[1]["open"] == 104.0  # 13:30 mumunun açılışı
    assert out.iloc[1]["close"] == 106.25  # 15:30 mumunun kapanışı
    assert out.iloc[1]["volume"] == 50 + 60 + 70


def test_missing_bar_does_not_shift_slices():
    times = [f"2026-11-02 {hour}:00" for hour in range(10, 18) if hour != 11]
    out = intraday.resample_hours(hourly(times, IST), 4, IST)
    assert list(out.index) == [pd.Timestamp("2026-11-02 10:00", tz=IST), pd.Timestamp("2026-11-02 14:00", tz=IST)]
    assert out.iloc[0]["volume"] == 10 + 20 + 30  # 10:00, 12:00, 13:00
    assert out.iloc[1]["open"] == 103.0  # 14:00 mumu (sıradaki 4. mum)


def test_invalid_hours_raise():
    with pytest.raises(ValueError):
        intraday.resample_hours(bist_two_days(), 3, IST)


def test_load_hourly_normalizes_and_rejects_naive_times():
    raw = bist_two_days().iloc[::-1].rename(columns=str.title)  # yeniden eskiye, büyük harfli sütunlar
    raw.iloc[0, raw.columns.get_loc("Close")] = float("nan")  # en son mum boş
    out = intraday.load_hourly("THYAO.IS", source=lambda symbol: raw)
    assert list(out.columns) == ["open", "high", "low", "close", "volume"]
    assert str(out.index.tz) == "UTC"
    assert out.index.is_monotonic_increasing
    assert len(out) == 15

    naive = bist_two_days()
    naive.index = naive.index.tz_localize(None)
    with pytest.raises(ValueError):
        intraday.load_hourly("THYAO.IS", source=lambda symbol: naive)


def test_update_keeps_old_rows_updates_overlap_and_writes_all_timeframes(tmp_path):
    day1 = hourly([f"2026-11-02 {hour}:00" for hour in range(10, 18)], IST)
    day2 = hourly([f"2026-11-03 {hour}:00" for hour in range(10, 18)], IST, start_price=200.0)
    first = intraday.update_hourly_store(["THYAO.IS"], source=lambda symbol: day1, root=tmp_path)
    assert first["yazilan"] == ["THYAO.IS"] and first["hatalar"] == {}

    # Yeni indirme ilk günün son mumunu (17:00) farklı değerle ve ikinci günü getiriyor; ilk günün geri kalanı yok.
    changed = day1.iloc[[-1]].copy()
    changed["close"] = 999.0
    newer = pd.concat([changed, day2])
    intraday.update_hourly_store(["THYAO.IS"], source=lambda symbol: newer, root=tmp_path)

    stored = intraday.read_hourly("THYAO.IS", "1h", root=tmp_path)
    assert len(stored) == 16
    assert stored.index.tz is not None
    assert stored.loc[pd.Timestamp("2026-11-02 10:00", tz=IST), "close"] == 100.25  # eski satır kaldı
    assert stored.loc[pd.Timestamp("2026-11-02 17:00", tz=IST), "close"] == 999.0  # çakışan saat güncellendi
    assert len(intraday.read_hourly("THYAO.IS", "2h", root=tmp_path)) == 8
    four = intraday.read_hourly("THYAO.IS", "4h", root=tmp_path)
    assert len(four) == 4
    assert four.iloc[1]["close"] == 999.0


def test_unknown_symbol_goes_to_errors_and_others_are_written(tmp_path):
    data = bist_two_days()
    result = intraday.update_hourly_store(["BOYLE_BIR_SEMBOL_YOK", "THYAO.IS"], source=lambda symbol: data, root=tmp_path)
    assert result["yazilan"] == ["THYAO.IS"]
    assert list(result["hatalar"]) == ["BOYLE_BIR_SEMBOL_YOK"]
    assert len(intraday.read_hourly("THYAO.IS", "4h", root=tmp_path)) == 4
