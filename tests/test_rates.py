"""Nakit getirisi ve faiz verisi yükleme testleri (G-051)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data.rates import currency_of, daily_cash_returns, load_rates


def test_currency_of():
    """Varlık kodundan para birimi eşlemesini test eder."""
    assert currency_of("THYAO.IS") == "TRY"
    assert currency_of("GARAN.IS") == "TRY"
    assert currency_of("SAP.DE") == "EUR"
    assert currency_of("^GDAXI") == "EUR"
    assert currency_of("AAPL") == "USD"
    assert currency_of("GC=F") == "USD"

def test_load_rates_missing_file(tmp_path, monkeypatch):
    """Dosya yoksa boş seri döndüğünü test eder."""
    # Olmayan bir klasör
    empty_dir = tmp_path / "empty"
    rates = load_rates("TRY", rates_dir=empty_dir)
    assert isinstance(rates, pd.Series)
    assert rates.empty

def test_load_rates_csv(tmp_path):
    """CSV dosyasından faiz verisi yüklemeyi test eder."""
    csv_content = "date,annual_pct\n2025-01-01,36.0\n2025-01-10,40.0"
    (tmp_path / "TRY.csv").write_text(csv_content)
    
    rates = load_rates("TRY", rates_dir=tmp_path)
    assert len(rates) == 2
    assert rates.index[0] == pd.Timestamp("2025-01-01")
    assert rates.iloc[0] == 36.0
    assert rates.iloc[1] == 40.0
    assert rates.index.is_monotonic_increasing

def test_daily_cash_returns_logic():
    """Nakit getiri hesaplama mantığını ve takvim günü farkını test eder."""
    # 2025-01-03 Cuma, 2025-01-06 Pazartesi
    idx = pd.to_datetime(["2025-01-03", "2025-01-06"])
    # 2025-01-01'den itibaren %36 faiz
    rates = pd.Series([36.0], index=pd.to_datetime(["2025-01-01"]))
    
    returns = daily_cash_returns(idx, rates)
    
    # İlk gün her zaman 0
    assert returns.iloc[0] == 0.0
    # İkinci gün (Pazartesi): Cuma'dan beri 3 takvim günü geçmiş
    # Formül: (1 + 36/100) ^ (3 / 365) - 1
    expected = (1.36 ** (3 / 365)) - 1.0
    assert pytest.approx(returns.iloc[1], rel=1e-7) == expected

def test_daily_cash_returns_cumulative():
    """Sabit faizle 365 gün sonunda bileşik getiriyi test eder."""
    # 366 gün (365 aralık)
    idx = pd.date_range("2025-01-01", periods=366, freq="D")
    rates = pd.Series([36.0], index=pd.to_datetime(["2025-01-01"]))
    
    returns = daily_cash_returns(idx, rates)
    total_equity = (1.0 + returns).prod()
    
    # 365 takvim günü sonunda 1.36 olmalı
    assert pytest.approx(total_equity, abs=1e-6) == 1.36

def test_daily_cash_returns_empty_rates():
    """Faiz verisi yoksa getirilerin 0 olduğunu test eder."""
    idx = pd.date_range("2025-01-01", periods=5, freq="D")
    returns = daily_cash_returns(idx, pd.Series(dtype=float))
    assert (returns == 0).all()


# --- İnceleme ekleri (G-051) ---

REPO_RATES = Path(__file__).resolve().parents[1] / "veri" / "faiz"


def test_load_rates_default_is_repo_root(tmp_path, monkeypatch):
    """Klasör verilmezse çalışma klasöründen bağımsız olarak depo kökündeki veri/faiz okunur."""
    monkeypatch.delenv("VELA_FAIZ_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    rates = load_rates("TRY")
    assert not rates.empty
    assert rates.index.is_monotonic_increasing


def test_load_rates_env_dir(tmp_path, monkeypatch):
    """VELA_FAIZ_DIR ortam değişkeni varsayılan klasörün yerine geçer."""
    (tmp_path / "USD.csv").write_text("date,annual_pct\n2020-01-01,1.5\n")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path))
    assert load_rates("USD").tolist() == [1.5]
    assert load_rates("TRY").empty


@pytest.mark.parametrize(
    "content",
    [
        "tarih,faiz\n2020-01-01,1.0\n",            # eksik sütunlar
        "date,annual_pct\n2020-01-01,bir\n",       # sayı olmayan faiz
        "date,annual_pct\n2020-01-01,\n",          # boş faiz
        "date,annual_pct\n2020-01-01,1\n2020-01-01,2\n",  # aynı tarih iki kez
        "date,annual_pct\n01.02.2020,1.0\n",       # yanlış tarih biçimi
    ],
)
def test_load_rates_broken_file_raises(tmp_path, content):
    """Bozuk dosya sessizce 'faiz yok' sayılmaz."""
    (tmp_path / "TRY.csv").write_text(content)
    with pytest.raises(ValueError):
        load_rates("TRY", rates_dir=tmp_path)


def test_daily_cash_returns_spec_example():
    """Görevdeki örnek girdi → çıktı."""
    idx = pd.DatetimeIndex(["2025-01-03", "2025-01-06"])
    rates = pd.Series([36.0], index=pd.to_datetime(["2025-01-01"]))
    assert daily_cash_returns(idx, rates).tolist() == [0.0, 1.36 ** (3 / 365) - 1]


def test_daily_cash_returns_weekend_larger_than_one_day():
    idx = pd.DatetimeIndex(["2025-01-02", "2025-01-03", "2025-01-06"])  # Per, Cum, Pzt
    rates = pd.Series([36.0], index=pd.to_datetime(["2025-01-01"]))
    r = daily_cash_returns(idx, rates)
    assert r.iloc[2] > r.iloc[1] > 0


def test_daily_cash_returns_uses_previous_day_rate():
    """Gün i'nin getirisi gün i-1'de geçerli orandan; ilk orandan önceki günler 0."""
    idx = pd.DatetimeIndex(["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04", "2025-01-05"])
    rates = pd.Series([10.0, 20.0], index=pd.to_datetime(["2025-01-02", "2025-01-04"]))
    r = daily_cash_returns(idx, rates).tolist()
    assert r[0] == 0.0
    assert r[1] == 0.0  # 01-01'de henüz oran yok
    assert r[2] == pytest.approx(1.10 ** (1 / 365) - 1)  # 01-02'deki oran
    assert r[3] == pytest.approx(1.10 ** (1 / 365) - 1)  # 01-03'te hâlâ %10
    assert r[4] == pytest.approx(1.20 ** (1 / 365) - 1)  # 01-04'te değişen oran


def test_daily_cash_returns_timezone_aware_index():
    idx = pd.DatetimeIndex(["2025-01-03", "2025-01-06"]).tz_localize("Europe/Istanbul")
    rates = pd.Series([36.0], index=pd.to_datetime(["2025-01-01"]))
    r = daily_cash_returns(idx, rates)
    assert r.index.equals(idx)
    assert r.iloc[1] == pytest.approx(1.36 ** (3 / 365) - 1)


def test_daily_cash_returns_negative_rate():
    idx = pd.date_range("2020-01-01", periods=3, freq="D")
    rates = pd.Series([-0.5], index=pd.to_datetime(["2019-01-01"]))
    assert (daily_cash_returns(idx, rates).iloc[1:] < 0).all()


@pytest.mark.parametrize(
    ("currency", "low", "high"),
    [("TRY", 0.0, 100.0), ("EUR", -1.0, 10.0), ("USD", 0.0, 10.0)],
)
def test_repo_rate_files_are_valid(currency, low, high):
    """Depodaki gerçek faiz dosyaları okunur, sıralı ve makul aralıkta."""
    rates = load_rates(currency, rates_dir=REPO_RATES)
    assert len(rates) >= 10
    assert rates.index.is_monotonic_increasing
    assert rates.index.min() <= pd.Timestamp("2015-01-01")  # backtest başlangıcını kapsar
    assert rates.index.max() >= pd.Timestamp("2026-01-01")
    assert np.all((rates.to_numpy() >= low) & (rates.to_numpy() <= high))


def test_history_file_extends_rates_only_when_asked(tmp_path):
    """G-743: `gecmis/<PARA>.csv` eski kararları taşır; `load_rates` bunları görmez."""
    from vela.data.rates import load_history
    (tmp_path / "TRY.csv").write_text("date,annual_pct\n2014-07-18,8.25\n2015-01-21,7.75\n", encoding="utf-8")
    assert load_history("TRY", tmp_path).equals(load_rates("TRY", tmp_path))  # geçmiş dosyası yok
    (tmp_path / "gecmis").mkdir()
    (tmp_path / "gecmis" / "TRY.csv").write_text(
        "date,annual_pct\n2010-05-20,7.00\n2014-06-25,8.75\n2014-07-18,99\n2020-01-01,99\n", encoding="utf-8")
    assert list(load_rates("TRY", tmp_path)) == [8.25, 7.75]
    long = load_history("TRY", tmp_path)
    assert list(long) == [7.0, 8.75, 8.25, 7.75]  # dosyanın ilk gününden sonraki geçmiş satırları yok sayılır
    assert [d.strftime("%Y-%m-%d") for d in long.index] == ["2010-05-20", "2014-06-25", "2014-07-18", "2015-01-21"]
    assert load_history("EUR", tmp_path).empty


def test_repository_history_files_end_before_the_main_files_start():
    """G-743: depodaki eski kararlar ana dosyanın ilk gününden önce biter ve tabloya 30'dan fazla olay katar."""
    from vela.data.rates import _REPO_RATES_DIR, load_history
    for currency in ("TRY", "USD", "EUR"):
        main, long = load_rates(currency, _REPO_RATES_DIR), load_history(currency, _REPO_RATES_DIR)
        old = long[long.index < main.index[0]]
        assert len(old) >= 30 and long.index.is_monotonic_increasing and long.index.is_unique
        assert old.index[0] >= pd.Timestamp({"TRY": "1999-01-01"}.get(currency, "1985-09-01"))  # G-1033: 2000 öncesi endeksler
        assert (old.index >= "1999-01-01").sum() >= 30
        assert long[main.index].equals(main)
