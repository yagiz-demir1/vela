"""Makro serileri modülü birim testleri (G-115)."""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from vela.data import macro


@pytest.fixture
def macro_dir(tmp_path, monkeypatch):
    path = tmp_path / "veri_makro"
    path.mkdir()
    monkeypatch.setenv("VELA_MAKRO_DIR", str(path))
    return path


def test_default_macro_dir_resolution(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_MAKRO_DIR", raising=False)
    resolved = macro.default_macro_dir()
    assert isinstance(resolved, Path)


def test_load_and_save_series_roundtrip(macro_dir):
    df = pd.DataFrame({
        "period": pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]),
        "value": [10.5, 11.2, 12.0],
        "published": pd.to_datetime(["2024-02-03", "2024-03-05", "2024-04-03"]),
    })
    macro.save_series("tufe_test", df)
    loaded = macro.load_series("tufe_test")
    pd.testing.assert_frame_equal(loaded, df)


def test_save_series_invalid_name(macro_dir):
    df = pd.DataFrame({
        "period": pd.to_datetime(["2024-01-01"]),
        "value": [100.0],
        "published": pd.to_datetime(["2024-02-01"]),
    })
    with pytest.raises(ValueError, match="ad"):
        macro.save_series("GECERSIZ-AD!", df)


def test_load_series_invalid_name(macro_dir):
    with pytest.raises(KeyError):
        macro.load_series("gecersiz-ad!")


def test_load_series_file_not_found(macro_dir):
    with pytest.raises(KeyError, match="mevcut_degil"):
        macro.load_series("mevcut_degil")


def test_load_series_broken_validations(macro_dir):
    # Eksik sütun
    (macro_dir / "eksik.csv").write_text("period,value\n2024-01-01,10.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="published"):
        macro.load_series("eksik")

    # Sıralı değil
    (macro_dir / "sirali_degil.csv").write_text(
        "period,value,published\n2024-02-01,10.0,2024-03-01\n2024-01-01,9.0,2024-02-01\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sıralı"):
        macro.load_series("sirali_degil")

    # İki kez aynı period
    (macro_dir / "cift.csv").write_text(
        "period,value,published\n2024-01-01,10.0,2024-02-01\n2024-01-01,10.5,2024-02-02\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="iki kez"):
        macro.load_series("cift")

    # Yayın tarihi dönemden önce
    (macro_dir / "erken.csv").write_text(
        "period,value,published\n2024-02-01,10.0,2024-01-15\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="yayın tarihi"):
        macro.load_series("erken")

    # Sayı olmayan value
    (macro_dir / "sayi_degil.csv").write_text(
        "period,value,published\n2024-01-01,gecersiz,2024-02-01\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sayı"):
        macro.load_series("sayi_degil")


def test_as_of_empty_index_and_data(macro_dir):
    # Boş indeks ile çağrıldığında boş seri döner
    empty_idx = pd.DatetimeIndex([])
    res = macro.as_of(pd.DataFrame(columns=["period", "value", "published"]), empty_idx)
    assert len(res) == 0
    assert res.empty


def test_as_of_same_day_published_chooses_latest_period(macro_dir):
    # Aynı gün yayınlanan iki dönem varsa en yeni dönemi seçmeli
    df = pd.DataFrame({
        "period": pd.to_datetime(["2024-01-01", "2024-02-01"]),
        "value": [100.0, 105.0],
        "published": pd.to_datetime(["2024-03-01", "2024-03-01"]),
    })
    dates = pd.to_datetime(["2024-02-28", "2024-03-01", "2024-03-05"])
    series = macro.as_of(df, dates)
    assert np.isnan(series.iloc[0])
    # 1 Mart'ta hem Ocak hem Şubat verisi açıklandı; en yeni dönem olan Şubat (105.0) seçilmeli
    assert series.iloc[1] == 105.0
    assert series.iloc[2] == 105.0


def test_list_series_empty_and_populated(macro_dir):
    # Katalog dosyası yoksa boş liste
    assert macro.list_series() == []

    # Katalog dosyası yaz
    (macro_dir / "seriler.csv").write_text(
        "name,title,unit,frequency,source\n"
        "enf_tr,Türkiye Enflasyon,yillik_yuzde,aylik,TCMB\n"
        "fed_funds,Fed Faiz Oranı,yuzde,gunluk,FRED\n",
        encoding="utf-8",
    )

    # enf_tr için dosya oluştur
    df = pd.DataFrame({
        "period": pd.to_datetime(["2024-01-01", "2024-02-01"]),
        "value": [64.8, 67.1],
        "published": pd.to_datetime(["2024-02-05", "2024-03-04"]),
    })
    macro.save_series("enf_tr", df)

    items = macro.list_series()
    assert len(items) == 2
    assert items[0]["name"] == "enf_tr"
    assert items[0]["rows"] == 2
    assert items[0]["last_period"] == "2024-02-01"
    assert items[0]["last_published"] == "2024-03-04"

    assert items[1]["name"] == "fed_funds"
    assert items[1]["rows"] == 0
    assert items[1]["last_period"] is None


def test_parse_fred_csv_success_and_errors():
    text = "observation_date,UNRATE\n2024-01-01,3.7\n2024-02-01,.\n2024-03-01,3.9\n"
    df = macro.parse_fred_csv(text, lag_days=30)
    assert len(df) == 2
    assert df["period"].tolist() == list(pd.to_datetime(["2024-01-01", "2024-03-01"]))
    assert df["value"].tolist() == [3.7, 3.9]
    assert df["published"].tolist() == list(pd.to_datetime(["2024-01-31", "2024-03-31"]))

    with pytest.raises(ValueError, match="lag_days"):
        macro.parse_fred_csv(text, lag_days=-5)

    with pytest.raises(ValueError, match="FRED"):
        macro.parse_fred_csv("invalid,header\n1,2\n", lag_days=0)




# --- G-1000: seri dosyaları değişmedikçe bellekten okunur ---

def _count_file_reads(monkeypatch) -> list[str]:
    reads = []
    original = pd.read_csv

    def counting(path, *args, **kwargs):
        reads.append(Path(path).name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(macro.pd, "read_csv", counting)
    return reads


def _one_row(value: float) -> pd.DataFrame:
    return pd.DataFrame({"period": pd.to_datetime(["2024-01-01"]), "value": [value],
                         "published": pd.to_datetime(["2024-02-03"])})


def test_unchanged_series_file_is_read_once(macro_dir, monkeypatch):
    for name in ("seri_bir", "seri_iki"):
        macro.save_series(name, _one_row(10.0))
    (macro_dir / "seriler.csv").write_text(
        "name,title,unit,frequency,source\nseri_bir,Bir,endeks,aylık,x\nseri_iki,İki,endeks,aylık,x\n", encoding="utf-8")
    first = macro.list_series()
    reads = _count_file_reads(monkeypatch)
    assert macro.list_series() == first
    assert reads == ["seriler.csv"]


def test_rewritten_series_file_is_read_again(macro_dir):
    macro.save_series("seri_bir", _one_row(10.0))
    assert macro.load_series("seri_bir")["value"].tolist() == [10.0]
    macro.save_series("seri_bir", _one_row(20.0))  # aynı boyutta yeni dosya
    assert macro.load_series("seri_bir")["value"].tolist() == [20.0]


def test_changing_the_loaded_table_does_not_change_the_next_read(macro_dir):
    macro.save_series("seri_bir", _one_row(10.0))
    loaded = macro.load_series("seri_bir")
    loaded.loc[0, "value"] = -1.0
    assert macro.load_series("seri_bir")["value"].tolist() == [10.0]


def test_removed_series_file_is_not_served_from_memory(macro_dir):
    macro.save_series("seri_bir", _one_row(10.0))
    macro.load_series("seri_bir")
    (macro_dir / "seri_bir.csv").unlink()
    with pytest.raises(KeyError):
        macro.load_series("seri_bir")
