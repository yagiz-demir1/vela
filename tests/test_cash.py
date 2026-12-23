"""Nakit getirisi serileri testleri (G-119)."""

import pandas as pd
import pytest
from vela.data.cash import cash_series

INDEX = pd.bdate_range("2024-01-01", "2024-01-05")

@pytest.fixture
def rates_dir(tmp_path):
    folder = tmp_path / "faiz"
    folder.mkdir()
    (folder / "TRY.csv").write_text("date,annual_pct\n2024-01-02,50.0\n", encoding="utf-8")
    (folder / "USD.csv").write_text("date,annual_pct\n2024-01-01,5.0\n", encoding="utf-8")
    return folder

def test_same_currency(rates_dir):
    # 1 Ocak'ta faiz yok (not), 2 Ocak'tan itibaren %50
    res = cash_series(INDEX, "TRY", rates_dir=rates_dir)
    assert res["notes"] == ["TRY faiz verisi 2024-01-02 tarihinde başlıyor; daha eski günlerde nakit getirisi 0 sayıldı."]
    pd.testing.assert_series_equal(res["idle"], res["risk_free"], check_names=False)
    assert res["idle"].iloc[0] == 0
    assert res["idle"].iloc[1] == 0 # 2 Ocak getirisi 1 Ocak oranına (yok) göre
    assert res["idle"].iloc[2] > 0 # 3 Ocak getirisi 2 Ocak oranına (%50) göre

def test_usd_measurement_fixed_fx(rates_dir):
    # Kur sabitse idle yerel getiriye eşit olmalı
    fx = pd.Series(1.0, index=INDEX)
    res = cash_series(INDEX, "TRY", "USD", usd_per_unit=fx, rates_dir=rates_dir)
    assert len(res["notes"]) == 1 # TRY için not
    # Idle, kur değişimi olmadığı için yerel TRY getirisine eşit (not: USD risksiz faizi farklıdır)
    try_res = cash_series(INDEX, "TRY", rates_dir=rates_dir)
    pd.testing.assert_series_equal(res["idle"], try_res["idle"], check_names=False)
    assert res["risk_free"].iloc[1] == pytest.approx(1.05 ** (1/365) - 1)

def test_invalid_measure_currency():
    # G-341: TRY ve EUR ölçümü de var; kur verilmeden çevrilmez.
    with pytest.raises(ValueError, match="EUR"):
        cash_series(INDEX, "TRY", "EUR")

def test_invalid_usd_per_unit():
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash_series(INDEX, "TRY", "USD") # verilmedi
    
    fx = pd.Series(1.0, index=INDEX[:-1])
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash_series(INDEX, "TRY", "USD", usd_per_unit=fx) # eksik index

    fx = pd.Series([1.0, 1.0, float("nan"), 1.0, 1.0], index=INDEX)
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash_series(INDEX, "TRY", "USD", usd_per_unit=fx) # NaN

    fx = pd.Series([1.0, 1.0, 0.0, 1.0, 1.0], index=INDEX)
    with pytest.raises(ValueError, match="usd_per_unit"):
        cash_series(INDEX, "TRY", "USD", usd_per_unit=fx) # pozitif değil

def test_missing_interest_data_notes(tmp_path):
    # Klasör boş: her iki para birimi için de veri yok notu gelmeli
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    fx = pd.Series(1.0, index=INDEX)
    res = cash_series(INDEX, "GBP", "USD", usd_per_unit=fx, rates_dir=empty_dir)
    assert "GBP için faiz verisi yok; nakit getirisi 0 sayıldı." in res["notes"]
    assert "USD için faiz verisi yok; nakit getirisi 0 sayıldı." in res["notes"]
    assert (res["idle"] == 0).all()
    assert (res["risk_free"] == 0).all()

def test_empty_index():
    res = cash_series(pd.DatetimeIndex([]), "TRY")
    assert len(res["idle"]) == 0
    assert res["notes"] == []


def with_history(rates_dir):
    (rates_dir / "gecmis").mkdir()
    (rates_dir / "gecmis" / "TRY.csv").write_text("date,annual_pct\n2023-06-01,40.0\n", encoding="utf-8")
    return rates_dir


def test_older_decisions_earn_interest_too(rates_dir):
    """G-1031: `gecmis/` dosyasındaki eski kararlar boştaki paraya faiz kazandırır; ana dosyanın günleri değişmez."""
    before = cash_series(INDEX, "TRY", rates_dir=rates_dir)
    res = cash_series(INDEX, "TRY", rates_dir=with_history(rates_dir))
    assert res["notes"] == []
    assert res["idle"].iloc[1] == pytest.approx(1.40 ** (1 / 365) - 1)
    pd.testing.assert_series_equal(res["idle"].iloc[2:], before["idle"].iloc[2:])


def test_old_calculation_can_be_repeated(rates_dir):
    """Eski adayın şans testi o günkü nakit hesabıyla yapılır (`history=False`)."""
    before = cash_series(INDEX, "TRY", rates_dir=rates_dir)
    again = cash_series(INDEX, "TRY", rates_dir=with_history(rates_dir), history=False)
    pd.testing.assert_series_equal(again["idle"], before["idle"])
    assert again["notes"] == before["notes"]


def test_repository_rates_cover_dax_and_nasdaq_tests_from_2000():
    """2014 (euro) ve 2008 (dolar) öncesinde faiz 0 sayılıyordu: 2001'de euro %3 ve dolar %1,5'in üstünde kazandırır."""
    from vela.data.rates import _REPO_RATES_DIR
    days = pd.bdate_range("2000-01-03", "2002-01-02")
    for currency, low in (("EUR", .03), ("USD", .015)):
        res = cash_series(days, currency, rates_dir=_REPO_RATES_DIR)
        assert res["notes"] == []
        assert (1 + res["idle"]["2001"]).prod() - 1 > low
