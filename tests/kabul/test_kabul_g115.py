"""G-115 kabul testi: dış veri katmanı (yayın tarihli makro seriler) (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
Ağa çıkılmaz.
"""

import numpy as np
import pandas as pd
import pytest

import vela.data.macro as macro

CATALOG = ("name,title,unit,frequency,source\n"
           "tufe_tr,Türkiye TÜFE,endeks,aylik,TÜİK\n"
           "cpi_us,ABD TÜFE,endeks,aylik,BLS\n")
TUFE = ("period,value,published\n"
        "2024-01-01,100.0,2024-02-05\n"
        "2024-02-01,104.5,2024-03-04\n"
        "2024-03-01,107.8,2024-04-03\n")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    root = tmp_path / "makro"
    root.mkdir()
    (root / "seriler.csv").write_text(CATALOG, encoding="utf-8")
    (root / "tufe_tr.csv").write_text(TUFE, encoding="utf-8")
    monkeypatch.setenv("VELA_MAKRO_DIR", str(root))
    return root


def test_load_series_returns_typed_sorted_frame(folder):
    frame = macro.load_series("tufe_tr")
    assert list(frame.columns) == ["period", "value", "published"]
    assert frame["period"].tolist() == list(pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]))
    assert frame["published"].iloc[1] == pd.Timestamp("2024-03-04")
    assert frame["value"].tolist() == [100.0, 104.5, 107.8] and frame["value"].dtype == float
    with pytest.raises(KeyError, match="yok_boyle"):
        macro.load_series("yok_boyle")
    with pytest.raises(KeyError):
        macro.load_series("../tufe_tr")  # klasör dışına çıkılamaz


@pytest.mark.parametrize("text, message", [
    ("period,value,published\n2024-02-01,1,2024-03-01\n2024-01-01,1,2024-02-01\n", "sıralı"),
    ("period,value,published\n2024-01-01,1,2024-02-01\n2024-01-01,2,2024-02-02\n", "iki kez"),
    ("period,value,published\n2024-01-01,1,2023-12-31\n", "yayın tarihi"),
    ("period,value,published\n2024-01-01,abc,2024-02-01\n", "sayı"),
    ("period,value\n2024-01-01,1\n", "published"),
])
def test_load_series_rejects_broken_files(folder, text, message):
    (folder / "bozuk.csv").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        macro.load_series("bozuk")


def test_as_of_only_uses_values_already_published(folder):
    """Ocak değeri 5 Şubat'ta yayımlandı: 4 Şubat'ta henüz bilinmiyor (geleceğe bakma yok)."""
    index = pd.to_datetime(["2024-01-15", "2024-02-04", "2024-02-05", "2024-03-03", "2024-03-04", "2024-12-31"])
    known = macro.as_of("tufe_tr", index)
    assert known.index.equals(pd.DatetimeIndex(index)) and known.name == "tufe_tr"
    assert np.isnan(known.iloc[0]) and np.isnan(known.iloc[1])
    assert known.iloc[2:].tolist() == [100.0, 100.0, 104.5, 107.8]
    frame = macro.load_series("tufe_tr")
    pd.testing.assert_series_equal(macro.as_of(frame, index), known, check_names=False)  # tablo da verilebilir


def test_as_of_handles_late_and_out_of_order_publication(folder):
    """Şubat verisi Mart verisinden sonra yayımlanırsa (gecikme), o güne kadar yayımlananların en yeni dönemi geçerlidir."""
    (folder / "gec.csv").write_text("period,value,published\n2024-01-01,1,2024-02-01\n2024-02-01,2,2024-04-20\n"
                                    "2024-03-01,3,2024-04-10\n", encoding="utf-8")
    known = macro.as_of("gec", pd.to_datetime(["2024-04-09", "2024-04-10", "2024-04-20", "2024-04-21"]))
    assert known.tolist() == [1.0, 3.0, 3.0, 3.0]


def test_list_series_describes_the_catalog(folder):
    series = macro.list_series()
    assert [item["name"] for item in series] == ["tufe_tr", "cpi_us"]
    assert series[0] == {"name": "tufe_tr", "title": "Türkiye TÜFE", "unit": "endeks", "frequency": "aylik",
                         "source": "TÜİK", "rows": 3, "last_period": "2024-03-01", "last_published": "2024-04-03"}
    assert series[1]["rows"] == 0 and series[1]["last_period"] is None  # katalogda var, dosyası henüz yok


def test_save_series_roundtrip_and_validation(folder):
    frame = pd.DataFrame({"period": pd.to_datetime(["2024-01-01", "2024-02-01"]), "value": [310.0, 311.5],
                          "published": pd.to_datetime(["2024-02-15", "2024-03-12"])})
    macro.save_series("cpi_us", frame)
    assert (folder / "cpi_us.csv").read_text(encoding="utf-8") == (
        "period,value,published\n2024-01-01,310.0,2024-02-15\n2024-02-01,311.5,2024-03-12\n")
    pd.testing.assert_frame_equal(macro.load_series("cpi_us"), frame)
    assert not list(folder.glob("*.tmp"))  # yarım dosya kalmaz
    broken = frame.assign(published=pd.to_datetime(["2023-01-01", "2024-03-12"]))
    with pytest.raises(ValueError, match="yayın tarihi"):
        macro.save_series("cpi_us", broken)
    pd.testing.assert_frame_equal(macro.load_series("cpi_us"), frame)  # hatalı kayıt eski dosyayı bozmaz
    with pytest.raises(ValueError, match="ad"):
        macro.save_series("Kötü Ad!", frame)


def test_parse_fred_csv_skips_missing_values_and_adds_publication_lag():
    text = "observation_date,CPIAUCSL\n2024-01-01,308.417\n2024-02-01,.\n2024-03-01,312.332\n"
    frame = macro.parse_fred_csv(text, lag_days=45)
    assert frame["period"].tolist() == list(pd.to_datetime(["2024-01-01", "2024-03-01"]))
    assert frame["value"].tolist() == [308.417, 312.332]
    assert frame["published"].tolist() == list(pd.to_datetime(["2024-02-15", "2024-04-15"]))  # dönem + 45 gün
    assert list(frame.columns) == ["period", "value", "published"]
    with pytest.raises(ValueError, match="FRED"):
        macro.parse_fred_csv("<html>hata</html>", lag_days=45)
    with pytest.raises(ValueError, match="lag_days"):
        macro.parse_fred_csv(text, lag_days=-1)


