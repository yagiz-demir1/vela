"""G-135 kabul testi: dış serileri (faiz, enflasyon, reel faiz) mum tarihlerine oturtmak (Claude yazdı, 06.12).


"""

import numpy as np
import pandas as pd
import pytest

import vela.data.external as ext

YOY = (1.03 ** 12 - 1) * 100  # aylık %3 → yıllık yüzde


@pytest.fixture
def dirs(tmp_path):
    rates = tmp_path / "faiz"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\n2024-01-01,40.0\n2024-03-15,50.0\n", encoding="utf-8")
    (rates / "USD.csv").write_text("date,annual_pct\n2023-07-27,5.375\n", encoding="utf-8")
    macro = tmp_path / "makro"
    macro.mkdir()
    periods = pd.date_range("2023-01-01", "2024-06-01", freq="MS")
    rows = [f"{p.date()},{100 * 1.03 ** i!r},{(p + pd.Timedelta(days=45)).date()}" for i, p in enumerate(periods)]
    (macro / "tufe_tr.csv").write_text("period,value,published\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return {"rates_dir": rates, "macro_dir": macro}


def test_catalog():
    names = {item["name"]: item for item in ext.available()}
    for name in ("faiz:TRY", "faiz:EUR", "faiz:USD", "enflasyon:tufe_tr", "enflasyon:cpi_us", "enflasyon:cpi_de",
                 "enflasyon:cpi_uk", "reel:TRY", "reel:EUR", "reel:USD"):
        assert name in names and names[name]["title"] and names[name]["unit"] == "%"


def test_policy_rate_on_each_bar(dirs):
    index = pd.bdate_range("2023-12-28", "2024-03-19")
    out = ext.on_bars("faiz:TRY", index, **dirs)
    assert out.index.equals(index) and out.dtype == np.float64
    assert np.isnan(out.loc["2023-12-29"])          # ilk karardan önce bilinmiyor
    assert out.loc["2024-01-02"] == 40.0
    assert out.loc["2024-03-14"] == 40.0 and out.loc["2024-03-15"] == 50.0
    assert ext.on_bars("faiz:EUR", index, **dirs).isna().all()  # dosya yok: hata değil, boş seri


def test_inflation_is_the_yearly_rate_known_on_that_day(dirs):
    index = pd.DatetimeIndex(["2023-06-01", "2024-03-01", "2024-03-18", "2024-08-01"])
    out = ext.on_bars("enflasyon:tufe_tr", index, **dirs)
    assert np.isnan(out.iloc[0])                      # 12 ay öncesi yok (bilinen son dönem 2023-04)
    assert out.iloc[1] == pytest.approx(YOY)          # bilinen son dönem 2024-01 (yayın 15 Şubat)
    assert out.iloc[2] == pytest.approx(YOY)          # 2024-02 dönemi 17 Mart'ta yayımlandı
    assert out.iloc[3] == pytest.approx(YOY)          # son yayın (2024-06) ileri taşınır
    early = ext.on_bars("enflasyon:tufe_tr", pd.DatetimeIndex(["2023-01-10"]), **dirs)
    assert np.isnan(early.iloc[0])                    # hiçbir yayın yok


def test_real_rate_combines_rate_and_inflation(dirs):
    index = pd.DatetimeIndex(["2023-12-29", "2024-03-01", "2024-03-18"])
    out = ext.on_bars("reel:TRY", index, **dirs)
    assert np.isnan(out.iloc[0])                      # faiz bilinmiyor
    assert out.iloc[1] == pytest.approx(((1 + 0.40) / (1 + YOY / 100) - 1) * 100)
    assert out.iloc[2] == pytest.approx(((1 + 0.50) / (1 + YOY / 100) - 1) * 100)
    assert ext.on_bars("reel:USD", index, **dirs).isna().all()  # ABD enflasyon dosyası yok


def test_errors_and_edge_cases(dirs):
    with pytest.raises(ValueError, match="faiz:GBP"):
        ext.on_bars("faiz:GBP", pd.DatetimeIndex(["2024-01-02"]), **dirs)
    empty = ext.on_bars("faiz:TRY", pd.DatetimeIndex([]), **dirs)
    assert len(empty) == 0
    shuffled = pd.DatetimeIndex(["2024-03-18", "2024-01-02"])
    assert ext.on_bars("faiz:TRY", shuffled, **dirs).tolist() == [50.0, 40.0]  # verilen sırayla
