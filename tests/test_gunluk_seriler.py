"""G-1473: devlet tahvili getirileri (ABD, Euro bölgesi) ve petrol spot fiyatı; günlük dış seriler. Ağa çıkılmaz."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import daily_series, external
from vela.indicators import formula, registry
from vela.indicators.external_series import DAILY_INDICATORS, external_names_in

ROOT = Path(__file__).resolve().parents[1]
ECB = ("KEY,TIME_PERIOD,OBS_VALUE\n"
       "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,2020-03-09,-0.8\n"
       "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,2020-03-06,-0.65\n"
       "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,2020-03-10,\n")
# Kurul dosyasının gerçek biçimi (24.12.2026): 5 açıklama satırı, sonra başlık; tatil "ND" ya da boş.
FED = ('"Series Description","a","b"\n"Unit:","Percent:_Per_Year","Percent:_Per_Year"\n"Multiplier:","1","1"\n'
       '"Currency:","NA","NA"\n"Unique Identifier:","H15/H15/RIFLGFCY02_N.B","H15/H15/RIFLGFCY10_N.B"\n'
       '"Time Period","RIFLGFCY02_N.B","RIFLGFCY10_N.B"\n1976-05-31,,\n1976-06-01,7.26,7.94\n1976-06-02,ND,7.95\n')
EIA = ("<table><tr> <td class='B6'>&nbsp;&nbsp;1985 Dec-30 to Jan- 3</td> <td class='B3'></td> <td class='B3'></td> "
       "<td class='B3'></td> <td class='B3'>25.56</td> <td class='B3'>26.00</td> </tr> <tr> <td height='3'></td> <td></td> "
       "<td></td> <td></td> <td></td> <td></td> </tr> <tr> <td class='B6'>&nbsp;&nbsp;2020 Apr-20 to Apr-24</td> "
       "<td class='B3'>-36.98</td> <td class='B3'>8.91</td> <td class='B3'>13.64</td> <td class='B3'>15.06</td> "
       "<td class='B3'>1,015.99</td> </tr></table>")


def series(rows):
    return pd.Series([v for _, v in rows], index=pd.DatetimeIndex([d for d, _ in rows]), dtype=float)


def test_parsers_read_the_real_formats():
    ecb = daily_series.parse_ecb(ECB, "SR_10Y")
    assert list(ecb.items()) == [(pd.Timestamp("2020-03-06"), -0.65), (pd.Timestamp("2020-03-09"), -0.8)]  # eksi getiri kalır
    assert daily_series.parse_fed(FED, "RIFLGFCY02_N.B").to_dict() == {pd.Timestamp("1976-06-01"): 7.26}
    assert len(daily_series.parse_fed(FED, "RIFLGFCY10_N.B")) == 2
    oil = daily_series.parse_eia(EIA, "RWTC")
    assert oil.to_dict() == {pd.Timestamp("1986-01-02"): 25.56, pd.Timestamp("1986-01-03"): 26.0,  # hafta yıl sonunu aşar
                             pd.Timestamp("2020-04-20"): -36.98, pd.Timestamp("2020-04-21"): 8.91,
                             pd.Timestamp("2020-04-22"): 13.64, pd.Timestamp("2020-04-23"): 15.06,
                             pd.Timestamp("2020-04-24"): 1015.99}


@pytest.mark.parametrize("parse, text, key", [
    (daily_series.parse_ecb, "<html>hata</html>", "SR_10Y"),
    (daily_series.parse_ecb, ECB, "SR_2Y"),              # başka vadenin verisi
    (daily_series.parse_fed, FED, "RIFLGFCY30_N.B"),     # sütun yok
    (daily_series.parse_fed, "<html>", "RIFLGFCY10_N.B"),
    (daily_series.parse_eia, "<html>bakım</html>", "RWTC"),
])
def test_unexpected_output_is_an_error(parse, text, key):
    with pytest.raises(ValueError):
        parse(text, key)


def test_update_writes_only_healthy_series(tmp_path, monkeypatch):
    monkeypatch.setattr(daily_series, "SERIES", {k: daily_series.SERIES[k] for k in ("getiri_eur_10", "petrol_wti")})
    texts = {"getiri_eur_10": ECB, "petrol_wti": EIA.replace("1,015.99", "15.99")}

    def fetch(url):
        return texts["petrol_wti" if "eia.gov" in url else "getiri_eur_10"]

    assert [r["status"] for r in daily_series.update_all(fetch, tmp_path)] == ["guncellendi", "guncellendi"]
    path = tmp_path / "gunluk" / "getiri_eur_10.csv"
    assert path.read_text(encoding="utf-8") == "date,value\n2020-03-06,-0.65\n2020-03-09,-0.8\n"
    assert [r["status"] for r in daily_series.update_all(fetch, tmp_path)] == ["ayni", "ayni"]
    before = path.read_bytes()
    for bad in (ECB.rsplit("YC", 2)[0], ECB.replace("-0.8", "80"), "bozuk"):  # kısalmış, sınır dışı, biçimsiz
        texts["getiri_eur_10"] = bad
        report = daily_series.update_all(fetch, tmp_path)
        assert [r["status"] for r in report] == ["hata", "ayni"], bad
        assert path.read_bytes() == before


@pytest.fixture
def macro_dir(tmp_path, monkeypatch):
    daily_series.save("getiri_usd_30", series([("2002-02-15", 5.4), ("2002-02-18", 5.5), ("2006-02-09", 4.5)]), tmp_path)
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path))
    return tmp_path


def test_saved_values_are_read_back_exactly(tmp_path):
    """Son hanesi kayan okuma, değişmeyen dosyayı her hafta "guncellendi" gösterir (öneri 679'da görüldü)."""
    rows = [(f"{day:%Y-%m-%d}", f"{float(value)!r}") for day, value in
            zip(pd.bdate_range("2004-09-06", periods=3000), np.random.default_rng(1).uniform(-1, 5, 3000))]
    values = daily_series.parse_ecb("KEY,TIME_PERIOD,OBS_VALUE\n" + "".join(f"YC.SR_2Y,{d},{v}\n" for d, v in rows), "SR_2Y")
    daily_series.save("getiri_eur_2", values, tmp_path)
    assert [repr(v) for v in values.tolist()] == [v for _, v in rows]
    assert daily_series.load("getiri_eur_2", tmp_path).tolist() == values.tolist()


def test_value_is_known_the_next_day_and_never_stale(macro_dir):
    days = pd.DatetimeIndex(["2002-02-15", "2002-02-18", "2002-02-19", "2002-03-20", "2002-03-21", "2006-02-09", "2006-02-10"])
    values = external.on_bars("getiri:usd_30", days)
    # 15 Şubat cuma: değer ancak sonraki mumda (18'i). 30 günden eski değer taşınmaz.
    np.testing.assert_array_equal(values, [np.nan, 5.4, 5.5, 5.5, np.nan, np.nan, 4.5])
    assert external.on_bars("petrol:wti", days).isna().all()  # dosya yok: boş


def test_indicators_work_in_formula_and_do_not_look_ahead(macro_dir):
    index = pd.bdate_range("2002-02-13", periods=40)
    close = pd.Series(np.linspace(1, 2, 40), index=index)
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
    full = registry.compute("getiri_usd_30", prices).iloc[:, 0]
    for cut in (2, 4, 5, 30):
        pd.testing.assert_series_equal(registry.compute("getiri_usd_30", prices.iloc[:cut]).iloc[:, 0], full.iloc[:cut])
    assert formula.evaluate("getiri_usd_30() > 5.45", prices).loc["2002-02-19"]
    assert external_names_in("g.getiri_usd_30()") == ["getiri_usd_30"]  # saatlik testte günlük değer reddedilir


def test_nightly_table_keeps_its_columns():
    """Nedensellik tablosu değişmez: yeni seriler `available()` listesinde değil, sadece gösterge olarak sunulur."""
    assert not {i["name"] for i in external.available()} & {i["name"] for i in external.daily_available()}
    assert set(DAILY_INDICATORS) == set(daily_series.SERIES)


def test_repository_files_are_plausible():
    known = {"getiri_eur_10": ("2020-03-09", -0.8, 0.1), "getiri_usd_10": ("1981-09-30", 15.84, 0.01),
             "petrol_wti": ("2020-04-20", -36.98, 0.001)}
    for name, item in daily_series.SERIES.items():
        values = daily_series.load(name, ROOT / "veri" / "makro")
        assert len(values) > 5000 and values.index[-1] >= pd.Timestamp("2026-12-01"), name
        assert values.between(*item.bounds).all(), name
        if name in known:
            day, expected, tolerance = known[name]
            assert values[day] == pytest.approx(expected, abs=tolerance)


def test_menu_and_translations():
    static = ROOT / "src" / "vela" / "web" / "static"
    panel = (static / "js" / "indicator-panel.js").read_text(encoding="utf-8")
    for language in ("en", "de"):
        text = json.loads((static / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        words = {k for section in text.values() if isinstance(section, dict) for k in section}
        assert {registry.get(name).title for name in DAILY_INDICATORS} | {"Tahvil getirisi ve petrol"} <= words
    assert all(f"'{name}'" in panel for name in DAILY_INDICATORS)
