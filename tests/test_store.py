"""Parquet veri deposu testleri (G-063)."""

from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

# Modül henüz yazılmadığı için importlar test fonksiyonları içinde yapılacak.

@pytest.fixture
def temp_store(tmp_path):
    """Geçici bir depo klasörü sağlar."""
    return tmp_path / "depo"

@pytest.fixture
def sample_df():
    """10 günlük örnek yükselen veri."""
    dates = pd.date_range("2023-01-01", periods=10, freq="D")
    df = pd.DataFrame({
        "open": np.linspace(100, 110, 10),
        "high": np.linspace(105, 115, 10),
        "low": np.linspace(95, 105, 10),
        "close": np.linspace(102, 112, 10),
        "volume": np.array([1000] * 10, dtype=float)
    }, index=dates)
    df.index.name = "date"
    return df

def test_write_read_parity(temp_store, sample_df):
    """Yazılan verinin bit bit aynı okunduğunu doğrular (özel karakterli semboller dahil)."""
    from vela.data.store import write_prices, read_prices
    
    # urllib.parse.quote test edilecek semboller
    tickers = ["AAPL", "^GDAXI", "GC=F"]
    for ticker in tickers:
        write_prices(ticker, sample_df, root=temp_store)
        read_df = read_prices(ticker, root=temp_store)
        
        # Sembol sütunu otomatik eklenmiş olmalı, karşılaştırma için onu siliyoruz ya da sample_df'e ekliyoruz
        expected = sample_df.copy()
        expected["symbol"] = ticker
        pd.testing.assert_frame_equal(expected, read_df)

def test_read_filtering(temp_store, sample_df):
    """[start, end) süzgecinin doğruluğunu kontrol eder."""
    from vela.data.store import write_prices, read_prices
    
    write_prices("AAPL", sample_df, root=temp_store)
    
    # 2023-01-03 dahil, 2023-01-06 hariç -> 3, 4, 5. günler (3 satır)
    filtered = read_prices("AAPL", start="2023-01-03", end="2023-01-06", root=temp_store)
    assert len(filtered) == 3
    assert filtered.index[0] == pd.Timestamp("2023-01-03")
    assert filtered.index[-1] == pd.Timestamp("2023-01-05")

def test_resample_prices_weekly():
    """Haftalık mum hesaplamasını ve tarih kuralını doğrular."""
    from vela.data.store import resample_prices
    
    # 2023-01-02 Pazartesi ... 2023-01-06 Cuma
    # 2023-01-09 Pazartesi ... 2023-01-10 Salı (ayrık hafta)
    dates = pd.to_datetime([
        "2023-01-02", "2023-01-03", "2023-01-04", "2023-01-05", "2023-01-06",
        "2023-01-09", "2023-01-10"
    ])
    df = pd.DataFrame({
        "open": [10, 11, 12, 13, 14, 20, 21],
        "high": [15, 16, 17, 18, 19, 25, 26],
        "low": [5, 6, 7, 8, 9, 15, 16],
        "close": [12, 13, 14, 15, 16, 22, 23],
        "volume": [100.0] * 7
    }, index=dates)
    df.index.name = "date"
    
    weekly = resample_prices(df, "1w")
    
    assert len(weekly) == 2
    # Tarih o dönemin verisi olan son günüdür (takvim sonu değil)
    assert weekly.index[0] == pd.Timestamp("2023-01-06")
    assert weekly.iloc[0]["open"] == 10
    assert weekly.iloc[0]["high"] == 19
    assert weekly.iloc[0]["low"] == 5
    assert weekly.iloc[0]["close"] == 16
    assert weekly.iloc[0]["volume"] == 500.0
    
    # İkinci hafta Salı günü bitiyor (verideki son gün)
    assert weekly.index[1] == pd.Timestamp("2023-01-10")

def test_resample_prices_monthly():
    """Aylık mum hesaplamasını doğrular."""
    from vela.data.store import resample_prices
    
    dates = pd.to_datetime(["2023-01-30", "2023-01-31", "2023-02-01"])
    df = pd.DataFrame({
        "open": [10, 11, 20],
        "high": [15, 16, 25],
        "low": [5, 6, 15],
        "close": [12, 13, 22],
        "volume": [100.0, 100.0, 100.0]
    }, index=dates)
    df.index.name = "date"
    
    monthly = resample_prices(df, "1mo")
    assert len(monthly) == 2
    assert monthly.index[0] == pd.Timestamp("2023-01-31")
    assert monthly.index[1] == pd.Timestamp("2023-02-01")

def test_update_store(temp_store, sample_df):
    """update_store fonksiyonunun 3 zaman diliminde dosya oluşturduğunu doğrular."""
    from vela.data.store import update_store
    
    with patch("vela.data.store.load_prices") as mock_load:
        def side_effect(ticker, *args, **kwargs):
            if ticker == "AAPL":
                return sample_df
            raise ValueError(f"İndirme hatası: {ticker}")
        
        mock_load.side_effect = side_effect
        
        result = update_store(["AAPL", "FAIL"], "2023-01-01", "2023-01-10", root=temp_store)
        
        assert "AAPL" in result["yazilan"]
        assert "FAIL" in result["hatalar"]
        
        # 1d, 1w, 1mo klasörlerinde dosyalar oluşmalı
        for tf in ["1d", "1w", "1mo"]:
            assert (temp_store / tf / "AAPL.parquet").exists()


def test_atomic_write(temp_store, sample_df):
    """Yazma sırasında hata olursa eski dosyanın korunduğunu doğrular."""
    from vela.data.store import write_prices
    
    # Önce dosyayı oluştur
    write_prices("AAPL", sample_df, root=temp_store)
    path = temp_store / "1d" / "AAPL.parquet"
    mtime_before = path.stat().st_mtime_ns
    
    # to_parquet hata verirse
    with patch("pandas.DataFrame.to_parquet", side_effect=RuntimeError("Yazma hatası")):
        with pytest.raises(RuntimeError):
            write_prices("AAPL", sample_df.iloc[:2], root=temp_store)
            
    # Dosya değişmemeli
    assert path.stat().st_mtime_ns == mtime_before


# --- İnceleme eki (Claude, G-063) ---


def test_unnamed_index_is_written_as_date(tmp_path):
    """Gerçek veride indeksin adı boş ya da 'Date' olabilir; depo her zaman 'date' yazar."""
    from vela.data.store import read_prices, write_prices

    idx = pd.bdate_range("2024-01-01", periods=5)
    for name, symbol in ((None, "AAA"), ("Date", "^BBB")):
        df = pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10.0}, index=idx.copy())
        df.index.name = name
        write_prices(symbol, df, root=tmp_path)
        back = read_prices(symbol, root=tmp_path)
        assert back.index.name == "date"
        assert len(back) == 5


def test_old_uncompressed_curves_move_to_the_packed_column_without_loss(tmp_path):
    """G-1200: eski adayın eğrileri sıkıştırılır; okunan sonuç birebir aynı kalır, önce yedek alınır, yarıda kalan sürer."""
    import json as _json
    import sqlite3

    from vela.research import store

    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "x", ["A"], "", 1, 10.0)
    curves = {"equity": [{"time": 1_600_000_000 + 604800 * i, "value": 1 + i / 7} for i in range(400)],
              "benchmark_equity": [{"time": 1_600_000_000 + 604800 * i, "value": 1 + i / 9} for i in range(400)],
              "cash_equity": [{"time": 1_600_000_000, "value": 1.0}]}
    old = {"metrics": {"sharpe": 0.1 + 0.2, "total_return": 1e-17, "trades": 4}, "benchmark": {"sharpe": None},
           "notes": ["ğüşiöç"], "curves": curves}
    ids = []
    with sqlite3.connect(db) as conn:  # G-906'dan önceki biçim: eğriler sonucun içinde, `curves` sütunu boş
        for name in ("bir", "iki"):
            ids.append(conn.execute("INSERT INTO research_candidates (session_id, created_at, name, code, result)"
                                    " VALUES (?, '2026-12-01T00:00:00+00:00', ?, 'kod', ?)",
                                    (session, name, _json.dumps(old))).lastrowid)
    new = store.add_candidate(db, session, "yeni", "kod", result={**old, "curves": dict(curves)})
    before = {i: store.get_candidate(db, i) for i in (*ids, new)}
    size = (tmp_path / "sonuc.sqlite").stat().st_size

    assert store.compress_old(db) == {"moved": 2, "kept": 0, "left": 0}
    assert {i: store.get_candidate(db, i) for i in (*ids, new)} == before
    assert (tmp_path / "sonuc.sqlite").stat().st_size < size
    backup = tmp_path / ("sonuc.sqlite" + store.BACKUP_SUFFIX)
    with sqlite3.connect(backup) as conn:  # yedek ilk hâli tutar
        assert _json.loads(conn.execute("SELECT result FROM research_candidates WHERE id = ?", (ids[0],)).fetchone()[0]) == old
    stamp = backup.stat().st_mtime_ns
    assert store.compress_old(db) == {"moved": 0, "kept": 0, "left": 0}  # ikinci çağrı iş yapmaz, yedeği ezmez
    assert backup.stat().st_mtime_ns == stamp
    with sqlite3.connect(db) as conn:  # geri yüklenmiş eski veritabanı: eski biçimde yeni bir aday, eldeki kopya onu tutmuyor
        late = conn.execute("INSERT INTO research_candidates (session_id, created_at, name, code, result)"
                            " VALUES (?, '2026-12-02T00:00:00+00:00', 'geç', 'kod', ?)", (session, _json.dumps(old))).lastrowid
    assert store.compress_old(db)["moved"] == 1 and store.get_candidate(db, late)["result"] == old
    assert [copy.name for copy in store.backup_files(db)] == ["sonuc.sqlite.yedek-g1200", "sonuc.sqlite.yedek-g1200-2"]
