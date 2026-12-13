"""G-670: ölçülen yavaş noktalar hızlandı; sonuçlar eskisiyle aynı.

Hız bir süreyle değil yapılan işle ölçülür: `python_calls` bir çağrı sırasında çalışan Python fonksiyonlarını
sayar. Süre makineye ve o anki yüke göre değişir; sayı değişmez. Eski kod her dönem (hafta), her finansal
dönem ya da her koşul için pandas'ı tek tek çağırdığı için sayı on binleri buluyordu.
"""

import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

from vela.data import fundamentals_pit as pit
from vela.data.store import resample_prices
from vela.indicators import timeframe


def python_calls(func, *args, **kwargs) -> int:
    """`func` çalışırken başlayan Python fonksiyonu sayısı (C fonksiyonları sayılmaz)."""
    count = 0

    def tracer(frame, event, arg):
        nonlocal count
        if event == "call":
            count += 1

    previous = sys.getprofile()
    sys.setprofile(tracer)
    try:
        func(*args, **kwargs)
    finally:
        sys.setprofile(previous)
    return count


def daily_frame(days: int = 6500, seed: int = 0, tz: str | None = None) -> pd.DataFrame:
    """Yaklaşık 25 yıllık iş günü mumu; birkaç hafta bilerek eksik (tatil, işlem durması)."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2001-01-01", periods=days, name="date")
    keep = np.ones(days, dtype=bool)
    keep[400:412] = keep[2000:2031] = False  # iki tam hafta ve bir tam ay boş
    index = index[keep]
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, len(index))))
    frame = pd.DataFrame({"open": close * 0.99, "high": close * 1.01, "low": close * 0.98, "close": close,
                          "volume": rng.integers(1_000, 9_000, len(index)).astype(float),
                          "raw_close": close * 1.7}, index=index)
    if tz:
        frame.index = frame.index.tz_localize(tz)
    return frame


def with_financials(frame: pd.DataFrame, seed: int = 1) -> pd.DataFrame:
    """Dokuz `fin_*` sütunu; günlerin üçte biri boş (oranın bilinmediği günler, dönemin son günü dahil)."""
    rng = np.random.default_rng(seed)
    frame = frame.copy()
    for name in ("fk", "pddd", "fd_favok", "net_marj", "favok_marj", "roe", "borc_ozk", "satis_buyume",
                 "kar_buyume"):
        values = rng.normal(10, 3, len(frame))
        values[rng.random(len(frame)) < 0.33] = np.nan
        frame[f"fin_{name}"] = values
    return frame


def reference_last_rows(frame: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Eski hesap: her dönemin son satırı, boş olsa da (Python'da dönem dönem)."""
    columns = [c for c in frame.columns if c.startswith("fin_")]
    return frame[columns].resample(rule).agg(lambda values: values.iloc[-1] if len(values) else float("nan"))


# ---------- Haftalık/aylık mumlar: finansal oran sütunları ----------

def test_weekly_and_monthly_bars_keep_the_last_row_of_each_period_even_when_empty():
    for tz in (None, "Europe/Istanbul"):
        frame = with_financials(daily_frame(tz=tz))
        for code, rule in (("1w", "W-SUN"), ("1mo", "ME")):
            bars = timeframe.higher_bars(frame, code)
            expected = reference_last_rows(frame, rule).loc[bars.index]
            pd.testing.assert_frame_equal(bars[expected.columns], expected)
            assert bars["close"].notna().all()  # verisi olmayan dönem yok


def test_resampled_chart_bars_keep_the_last_row_of_each_period_even_when_empty():
    frame = with_financials(daily_frame())
    for code, rule in (("1w", "W"), ("1mo", "ME")):
        bars = resample_prices(frame, code)
        reference = reference_last_rows(frame, rule)
        reference = reference[frame["close"].resample(rule).count().to_numpy() > 0]  # verisi olmayan dönem yok
        got = bars[reference.columns]
        assert np.array_equal(got.to_numpy(), reference.to_numpy(), equal_nan=True)
        # Mumun tarihi dönemin verisi olan son günüdür ve değer o günün değeridir.
        assert np.array_equal(got.to_numpy(), frame.loc[bars.index, got.columns].to_numpy(), equal_nan=True)


def test_last_row_of_a_period_is_not_replaced_by_an_older_value():
    frame = with_financials(daily_frame(days=30))
    frame.iloc[4, frame.columns.get_loc("fin_fk")] = np.nan  # 5 Ocak 2001 cuma: haftanın son günü boş
    weekly = timeframe.higher_bars(frame, "1w")
    assert np.isnan(weekly["fin_fk"].iloc[0])
    assert np.isnan(resample_prices(frame, "1w")["fin_fk"].iloc[0])


def test_unsorted_days_still_use_the_last_row_as_written():
    frame = with_financials(daily_frame(days=60))
    shuffled = frame.iloc[np.random.default_rng(3).permutation(len(frame))]
    bars = timeframe.higher_bars(shuffled, "1w")
    pd.testing.assert_frame_equal(bars[[c for c in bars if c.startswith("fin_")]],
                                  reference_last_rows(shuffled, "W-SUN").loc[bars.index])


def test_financial_columns_add_no_python_work_per_period():
    plain = daily_frame()
    rich = with_financials(plain)
    for func, code in ((timeframe.higher_bars, "1w"), (resample_prices, "1w"), (timeframe.higher_bars, "1mo")):
        base = python_calls(func, plain, code)
        assert python_calls(func, rich, code) < base + 6000, (func.__name__, code)  # eski: +1.000.000 (haftalık)


# ---------- Mumlara finansal oran yazma (on_bars) ----------

def pit_records(seed: int = 0, years=range(2004, 2027)) -> list[dict]:
    """Her yıl dört çeyrek ve bir yıllık dönem; bazı kalemler boş."""
    rng = np.random.default_rng(seed)
    records = []
    for year in years:
        for quarter, (month, day) in enumerate([(3, 31), (6, 30), (9, 30), (12, 31)]):
            end = date(year, month, day)
            values = {key: float(rng.normal(100, 30)) * 1e6 for key in [*pit.FLOWS, *pit.BALANCES]}
            if rng.random() < 0.2:
                values[list(values)[int(rng.integers(len(values)))]] = None
            records.append({"end": end.isoformat(), "kind": "Q", "values": values, "basis": "tahmin",
                            "available": (end + timedelta(days=int(rng.integers(30, 70)))).isoformat()})
            if quarter == 3:
                yearly = {key: (value * 4 if value is not None and key in pit.FLOWS else value)
                          for key, value in values.items()}
                records.append({"end": end.isoformat(), "kind": "A", "values": yearly, "basis": "tahmin",
                                "available": (end + timedelta(days=int(rng.integers(60, 80)))).isoformat()})
    return records


def test_ratios_on_bars_change_only_on_announcement_days_and_follow_the_price():
    frame = daily_frame()
    records = pit_records()
    ratios = pit.on_bars(records, frame, 1.0)
    assert list(ratios.columns) == pit.COLUMNS and ratios.index.equals(frame.index)
    assert all(str(dtype) == "float64" for dtype in ratios.dtypes)
    days = np.array([day.date() for day in frame.index])
    announced = sorted({date.fromisoformat(r["available"]) for r in records})
    assert ratios[days < announced[0]].isna().all().all()  # ilk açıklamadan önce hiçbir oran bilinmez
    # Fiyata bağlı olmayan oran iki açıklama arasında sabittir; her parçada `state_at` ile aynı değer.
    for start, stop in zip(announced[5:40:7], announced[6:41:7]):
        part = ratios[(days >= start) & (days < stop)]
        state = pit.state_at(records, start)
        income, revenue = state["flows"]["net_income"], state["flows"]["revenue"]
        expected = income / revenue * 100 if income is not None and revenue and revenue > 0 else np.nan
        assert np.allclose(part["fin_net_marj"], expected, equal_nan=True)
        # F/K fiyatla oynar: aynı parçada F/K oranı kapanış oranına eşittir.
        fk = part["fin_fk"].dropna()
        if len(fk) > 1:
            closes = frame.loc[fk.index, "close"]
            assert np.allclose(fk / fk.iloc[0], closes / closes.iloc[0])


def test_ratios_on_bars_are_the_same_with_a_timezone_and_without_raw_close():
    frame = daily_frame()
    records = pit_records(seed=4)
    plain = pit.on_bars(records, frame, 1.0)
    local = pit.on_bars(records, daily_frame(tz="UTC"), 1.0)
    assert np.array_equal(plain.to_numpy(), local.to_numpy(), equal_nan=True)
    no_raw = pit.on_bars(records, frame.drop(columns="raw_close"), 1.0)
    assert no_raw["fin_fk"].isna().all() and no_raw["fin_pddd"].isna().all()  # piyasa değeri bilinmez
    assert np.array_equal(no_raw["fin_roe"].to_numpy(), plain["fin_roe"].to_numpy(), equal_nan=True)
    assert pit.on_bars(records, frame, None)["fin_fk"].isna().all()  # para birimi farklı


def test_writing_ratios_on_bars_does_not_touch_the_table_cell_by_cell():
    frame = daily_frame()
    records = pit_records()
    periods = len({r["available"] for r in records})
    assert periods > 100
    # Eski kod her açıklama günü × 16 oran için tabloya ayrı yazıyordu (dönem başına ~2.000 Python çağrısı; şimdi ~370).
    assert python_calls(pit.on_bars, records, frame, 1.0) < periods * 600


# ---------- Puan sistemi (70 koşul) ve Aroon ----------

def test_score_makes_a_third_of_the_python_calls_it_used_to():
    from vela.indicators import puan

    frame = daily_frame().iloc[-1000:]  # Tarayıcı'nın Puan sütunu son 1000 mumla hesaplanır
    table = puan.conditions(frame)
    assert table.shape == (1000, 70) and all(str(dtype) == "bool" for dtype in table.dtypes)
    assert table.iloc[-200:].to_numpy().sum() > 1000  # koşullar gerçekten çalışıyor (hepsi yanlış değil)
    assert python_calls(puan.score, frame) < 55_000  # eski: 107.815 (koşullar pandas serisiyle)


def reference_aroon(high: pd.Series, low: pd.Series, window: int) -> pd.DataFrame:
    """Eski hesap: her pencere için ayrı Python çağrısı."""
    span = window + 1
    since_high = high.rolling(span).apply(lambda values: span - 1 - int(np.argmax(values)), raw=True)
    since_low = low.rolling(span).apply(lambda values: span - 1 - int(np.argmin(values)), raw=True)
    return pd.DataFrame({"aroon_up": 100 * (window - since_high) / window,
                         "aroon_down": 100 * (window - since_low) / window}, index=high.index)


def test_aroon_matches_the_per_window_calculation_with_gaps_ties_and_short_data():
    from vela.indicators.extra import aroon

    for seed, size in enumerate((0, 1, 14, 15, 16, 60, 900)):
        rng = np.random.default_rng(seed)
        index = pd.bdate_range("2020-01-01", periods=size)
        high = pd.Series(np.round(100 + np.cumsum(rng.normal(0, 1, size))), index=index)  # yuvarlak: eşit tepeler olur
        low = high - np.round(rng.uniform(0, 3, size))
        if size > 20:
            high.iloc[[5, 40 % size]] = np.nan
            low.iloc[7] = np.nan
        for window in (1, 14, 25):
            pd.testing.assert_frame_equal(aroon(high, low, window), reference_aroon(high, low, window))


def test_aroon_does_no_python_work_per_window():
    from vela.indicators.extra import aroon

    frame = daily_frame()
    assert python_calls(aroon, frame["high"], frame["low"], 14) < 2_000  # eski: mum başına 2 çağrı (~13.000)


# ---------- Tarama: kullanılmayan tablo kurulmaz ----------

def scan_client(tmp_path, monkeypatch):
    """Sahte fiyat ve finansal kaynakla uygulama + `on_bars` çağrı sayacı."""
    from fastapi.testclient import TestClient

    from vela.web.app import create_app

    def prices(ticker, start, end):
        return daily_frame(days=700, seed=len(ticker))

    def financials(ticker, first):
        return {"records": pit_records(seed=1, years=range(2001, 2004)), "source": "test"}, []

    calls = []
    real = pit.on_bars
    monkeypatch.setattr(pit, "on_bars", lambda records, frame, scale=1.0: calls.append(len(frame)) or real(
        records, frame, scale))
    app = create_app(source=prices, store_root=tmp_path / "depo", fundamentals_pit_source=financials)
    return TestClient(app, base_url="http://127.0.0.1:8000"), calls


OWN = {"Origin": "http://127.0.0.1:8000"}


def test_valuation_computes_each_companys_ratios_once(tmp_path, monkeypatch):
    client, calls = scan_client(tmp_path, monkeypatch)
    response = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS"]}, headers=OWN)
    assert response.status_code == 200, response.text
    ratio = response.json()["rows"][0]["ratios"]["pddd"]
    assert ratio["value"] is not None and ratio["sector_n"] >= 3
    # Kendisi + sektör benzerleri, her biri bir kez. Eski: iki kez (biri depoyu tazelerken, sonucu kullanılmadan).
    assert len(calls) == 1 + ratio["sector_n"]


def test_scan_without_a_financial_condition_does_not_compute_ratios(tmp_path, monkeypatch):
    client, calls = scan_client(tmp_path, monkeypatch)
    assert client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS"]}, headers=OWN).status_code == 200
    calls.clear()  # finansal kayıtlar artık önbellekte: sonraki her okuma oranları hesaplayabilir
    response = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30"}, headers=OWN)
    assert response.status_code == 200, response.text
    assert response.json()["count"] == response.json()["total"] > 3 and response.json()["errors"] == {}
    assert calls == []  # eski: önbelleği olan her hisse için bir kez, sonucu kullanılmadan


def test_scan_with_a_financial_condition_still_reads_the_ratios(tmp_path, monkeypatch):
    client, calls = scan_client(tmp_path, monkeypatch)
    response = client.get("/api/scan", params={"condition": "roe() > -1000000", "universe": "BIST30"}, headers=OWN)
    assert response.status_code == 200, response.text
    assert response.json()["count"] == response.json()["total"] > 3
    assert len(calls) == response.json()["total"]


def test_data_health_refresh_does_not_build_tables(tmp_path, monkeypatch):
    client, calls = scan_client(tmp_path, monkeypatch)
    assert client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS"]}, headers=OWN).status_code == 200
    calls.clear()
    response = client.get("/api/data-health", params={"universe": "BIST30", "refresh": "true"}, headers=OWN)
    assert response.status_code == 200, response.text
    assert calls == []


# --- Kod incelemesi bulguları (G-670) ---

def test_aroon_rejects_a_non_integer_window_as_before():
    """Eski kod (pandas'ın kayan penceresi) tam sayı olmayan pencereyi ValueError ile reddederdi; veri kısa olsa da."""
    import pytest

    from vela.indicators import extra

    for length in (100, 5):
        series = pd.Series(np.arange(float(length)))
        for window in (14.5, 14.0):
            with pytest.raises(ValueError, match="window must be an integer"):
                extra.aroon(series, series, window)
    assert extra.aroon(pd.Series(np.arange(100.0)), pd.Series(np.arange(100.0)), np.int64(14)).iloc[-1, 0] == 100.0


def test_score_cross_helper_gives_the_same_answer_for_a_table_column():
    """`_cross` bir pandas sütunu alırsa da dizideki sonucu verir (eskiden sessizce hep "hayır" derdi)."""
    from vela.indicators import puan

    a, b = np.array([1.0, 3.0, 2.0, 5.0, np.nan, 7.0]), np.array([2.0, 2.0, 4.0, 4.0, 4.0, 4.0])
    expected = [False, True, False, True, False, False]
    assert puan._cross(a, b).tolist() == expected
    assert np.asarray(puan._cross(pd.Series(a), pd.Series(b))).tolist() == expected
    assert puan._cross(a, 2.5).tolist() == [False, True, False, True, False, False]
    assert puan._cross(4.5, b).tolist() == [False, False, False, False, False, False]


def test_python_calls_restores_the_previous_profiler():
    seen = []
    previous = lambda frame, event, arg: seen.append(event)  # noqa: E731
    sys.setprofile(previous)
    try:
        python_calls(len, [])
        assert sys.getprofile() is previous
    finally:
        sys.setprofile(None)
