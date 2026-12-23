"""Saatlik veri ve mum üretme testleri (G-076)."""

import pytest
import pandas as pd
from vela.data import intraday

def create_hourly(times, tz, start_price=100.0):
    """Yardımcı: Saatlik mumlar üretir."""
    idx = pd.DatetimeIndex([pd.Timestamp(t, tz=tz) for t in times])
    n = len(idx)
    vals = [start_price + i for i in range(n)]
    df = pd.DataFrame({
        "open": vals,
        "high": [v + 0.5 for v in vals],
        "low": [v - 0.5 for v in vals],
        "close": [v + 0.25 for v in vals],
        "volume": [10.0 * (i + 1) for i in range(n)]
    }, index=idx)
    return df

@pytest.fixture
def mock_symbols_file(tmp_path):
    csv_path = tmp_path / "symbols.csv"
    content = (
        "symbol,name,group,exchange,currency,asset_class,sector,indices,timezone\n"
        "THYAO.IS,THY,bist,BIST,TRY,hisse,Ulasim,BIST30,Europe/Istanbul\n"
        "AAPL,Apple,nasdaq,NASDAQ,USD,hisse,Teknoloji,NDX,America/New_York\n"
    )
    csv_path.write_text(content, encoding="utf-8")
    return csv_path

def test_load_hourly_naive_raises():
    # Saat dilimsiz indeks hata vermeli
    naive_df = pd.DataFrame({"open": [100], "high": [101], "low": [99], "close": [100], "volume": [10]}, 
                            index=pd.to_datetime(["2023-01-01 10:00"]))
    with pytest.raises(ValueError, match="naive index"):
        intraday.load_hourly("TEST", source=lambda s: naive_df)

def test_resample_hours_bist_4h():
    # BIST: 10:00 - 17:00 (8 mum)
    times = [f"2026-11-02 {h}:00" for h in range(10, 18)]
    df = create_hourly(times, "Europe/Istanbul")
    
    # 4 saatlik resample: [10, 11, 12, 13] -> 10:00, [14, 15, 16, 17] -> 14:00
    res4 = intraday.resample_hours(df, 4, "Europe/Istanbul")
    assert len(res4) == 2
    # Zaman UTC olmalı: 10:00 IST = 07:00 UTC (BIST kis saati +3 varsayilirsa)
    # Europe/Istanbul 2026'da +3 sabit olabilir.
    assert res4.index[0].tzinfo is not None
    # 10:00 yerel saatin UTC karsiligini kontrol et
    expected_utc0 = pd.Timestamp("2026-11-02 10:00", tz="Europe/Istanbul").tz_convert("UTC")
    assert res4.index[0] == expected_utc0
    
    # Değer kontrolü
    assert res4.iloc[0]["open"] == 100.0
    assert res4.iloc[0]["high"] == 103.5 # 103 + 0.5
    assert res4.iloc[0]["volume"] == 10 + 20 + 30 + 40

def test_resample_invalid_hours():
    df = create_hourly(["2026-11-02 10:00"], "UTC")
    with pytest.raises(ValueError, match="1, 2 veya 4"):
        intraday.resample_hours(df, 3, "UTC")

def test_update_hourly_store_workflow(tmp_path, mock_symbols_file, monkeypatch):
    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(mock_symbols_file))
    
    # 1. Gün verisi
    times1 = [f"2026-11-02 {h}:00" for h in range(10, 18)]
    df1 = create_hourly(times1, "Europe/Istanbul", start_price=100)
    
    # 2. Gün verisi ve 1. günün son mumunun güncellenmesi
    times2 = [f"2026-11-03 {h}:00" for h in range(10, 18)]
    df2 = create_hourly(times2, "Europe/Istanbul", start_price=200)
    update_bar = df1.iloc[[-1]].copy()
    update_bar["close"] = 999.0
    new_data = pd.concat([update_bar, df2])
    
    # İlk kayıt
    intraday.update_hourly_store(["THYAO.IS"], source=lambda s: df1, root=tmp_path)
    
    # Güncelleme
    intraday.update_hourly_store(["THYAO.IS"], source=lambda s: new_data, root=tmp_path)
    
    # 1h verisini oku ve doğrula
    stored = intraday.read_hourly("THYAO.IS", "1h", root=tmp_path)
    assert len(stored) == 16
    # Güncellenen mum
    ts = pd.Timestamp("2026-11-02 17:00", tz="Europe/Istanbul").tz_convert("UTC")
    assert stored.loc[ts, "close"] == 999.0
    # Eski mum yerinde duruyor
    ts_old = pd.Timestamp("2026-11-02 10:00", tz="Europe/Istanbul").tz_convert("UTC")
    assert stored.loc[ts_old, "close"] == 100.25

    # 2h ve 4h mumların üretildiğini doğrula
    assert len(intraday.read_hourly("THYAO.IS", "2h", root=tmp_path)) == 8
    assert len(intraday.read_hourly("THYAO.IS", "4h", root=tmp_path)) == 4

def test_update_hourly_store_errors(tmp_path, mock_symbols_file, monkeypatch):
    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(mock_symbols_file))
    
    res = intraday.update_hourly_store(["OLMAYAN_SEMBOL", "THYAO.IS"], 
                                       source=lambda s: create_hourly(["2026-11-02 10:00"], "Europe/Istanbul"), 
                                       root=tmp_path)
    assert "THYAO.IS" in res["yazilan"]
    assert "OLMAYAN_SEMBOL" in res["hatalar"]


def test_missing_columns_raise_value_error():
    """Kaynakta sütun eksikse eksik veri sessizce yazılmaz (inceleme, 30.11)."""
    idx = pd.DatetimeIndex([pd.Timestamp("2026-11-02 10:00", tz="Europe/Istanbul")])
    with pytest.raises(ValueError, match="volume"):
        intraday.load_hourly("THYAO.IS", source=lambda s: pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0],
                                                                       "close": [1.0]}, index=idx))


def test_empty_download_keeps_stored_data(tmp_path):
    """Kaynak boş dönerse depodaki eski saatlik veri korunur (inceleme, 30.11)."""
    idx = pd.DatetimeIndex([pd.Timestamp(f"2026-11-02 {h}:00", tz="Europe/Istanbul") for h in range(10, 14)])
    first = pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10.0}, index=idx)
    intraday.update_hourly_store(["THYAO.IS"], source=lambda s: first, root=tmp_path)
    result = intraday.update_hourly_store(["THYAO.IS"], source=lambda s: first.iloc[:0], root=tmp_path)
    assert result["yazilan"] == ["THYAO.IS"] and result["hatalar"] == {}
    assert len(intraday.read_hourly("THYAO.IS", "1h", root=tmp_path)) == 4
