"""G-118: makro serileri güncelleyen betik (sahte kaynak; ağa çıkılmaz)."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from vela.data import macro
from vela.data.macro_update import (fetch_source, parse_bls_json, parse_oecd_csv, published_days, release_days,
                                     source_url, update_all)

TR_CODE = "DSD_PRICES_COICOP2018@DF_PRICES_C2018_ALL/TUR.M.N.CPI.IX._T.N._Z"
CATALOG = ("name,title,unit,frequency,source,provider,code,lag_days,currency\n"
           "cpi_us,ABD TÜFE,endeks,aylik,BLS,bls,CUSR0000SA0,45,USD\n"
           f"tufe_tr,Türkiye TÜFE,endeks,aylik,OECD,oecd,{TR_CODE},45,TRY\n"
           "elle,Elle girilen,endeks,aylik,yok,,,0,USD\n")
US_KEY = ("bls", "CUSR0000SA0")


def bls(*rows, status="REQUEST_SUCCEEDED", code="CUSR0000SA0"):
    data = [{"year": y, "period": p, "periodName": "", "value": v, "footnotes": [{}]} for y, p, v in rows]
    return json.dumps({"status": status, "responseTime": 1, "message": [] if status == "REQUEST_SUCCEEDED" else ["sınır"],
                       "Results": {"series": [{"seriesID": code, "data": data}]}})


# Gerçek çıktılardan: BLS yeniden eskiye sıralar, yayımlanmayan ayı "-" yazar (24.12.2026); OECD satırları sırasız verir.
US = bls(("2025", "M13", "322.1"), ("2025", "M11", "325.063"), ("2025", "M10", "-"), ("2025", "M09", "324.245"))
US_HISTORY = "period,value,published\n2025-08-01,323.364,2025-09-15\n2025-09-01,324.0,2025-10-16\n"
OECD_HEADER = ("DATAFLOW,REF_AREA,FREQ,METHODOLOGY,MEASURE,UNIT_MEASURE,EXPENDITURE,ADJUSTMENT,TRANSFORMATION,"
               "TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MULT,BASE_PER,DURABILITY,DECIMALS\n")


def oecd_row(period, value, area="TUR", base="2015"):
    return f"OECD.SDD.TPS:DSD_PRICES_COICOP2018@DF_PRICES_C2018_ALL(1.0),{area},M,N,CPI,IX,_T,N,_Z,{period},{value},A,,{base},,2\n"


TR = OECD_HEADER + oecd_row("2026-10", "1719.605") + oecd_row("2026-08", "1646.066") + oecd_row("2026-09", "1676.361")
TEXTS = {US_KEY: US, ("oecd", TR_CODE): TR}


def fake(texts):
    return lambda provider, code: texts[(provider, code)]


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "seriler.csv").write_text(CATALOG, encoding="utf-8")
    (tmp_path / "cpi_us.csv").write_text(US_HISTORY, encoding="utf-8")
    return tmp_path


def test_update_writes_series_with_publication_lag(folder):
    report = update_all(fetch=fake(TEXTS), folder=folder, today="2025-12-01")
    assert [(e["name"], e["status"], e["rows"], e["first_period"], e["last_period"]) for e in report] == [
        ("cpi_us", "guncellendi", 3, "2025-08-01", "2025-11-01"),      # yayımlanmayan ay atlanır
        ("tufe_tr", "guncellendi", 3, "2026-08-01", "2026-10-01")]     # kaynağı olmayan satır listede yok
    us = macro.load_series("cpi_us", macro_dir=folder)
    assert us["value"].tolist() == [323.364, 324.245, 325.063]  # eski satır kalır, kaynağın düzelttiği değişir
    assert us["published"].tolist() == list(pd.to_datetime(["2025-09-15", "2025-10-16", "2025-12-16"]))  # dönem + 45 gün
    tr = macro.load_series("tufe_tr", macro_dir=folder)
    assert tr["period"].tolist() == list(pd.to_datetime(["2026-08-01", "2026-09-01", "2026-10-01"]))  # sıralandı
    assert tr["value"].tolist() == [1646.066, 1676.361, 1719.605]
    assert [e["status"] for e in update_all(fetch=fake(TEXTS), folder=folder, today="2025-12-01")] == ["ayni", "ayni"]


def test_bad_source_keeps_the_old_file_and_other_series_continue(folder):
    update_all(fetch=fake(TEXTS), folder=folder)
    before = (folder / "cpi_us.csv").read_text(encoding="utf-8")
    texts = {US_KEY: "<html>Too many requests</html>",
             ("oecd", TR_CODE): TR + oecd_row("2026-11", "1750.5")}
    report = update_all(fetch=fake(texts), folder=folder)
    assert report[0]["status"] == "hata" and "BLS" in report[0]["message"]
    assert (folder / "cpi_us.csv").read_text(encoding="utf-8") == before
    assert report[1]["status"] == "guncellendi" and report[1]["rows"] == 4


@pytest.mark.parametrize("text, message", [
    (bls(("2025", "M09", "324.245")), "kısa"),                              # eskisinden az satır
    (bls(("2025", "M09", "-")), "boş"),                                     # hiç değer yok
    (bls(("2025", "M10", "0"), ("2025", "M09", "324.2")), "pozitif"),
    (bls(("2026", "M01", "326.0"), ("2026", "M02", "327.0")), "eksik kalırdı"),  # dosyayla arada boşluk
    (bls(status="REQUEST_NOT_PROCESSED"), "sınır"),                         # günlük istek sınırı doldu
    (bls(("2025", "M11", "325.063"), code="CUUR0000SA0"), "boş"),           # başka seri
])
def test_suspicious_data_is_not_written(folder, text, message):
    update_all(fetch=fake(TEXTS), folder=folder)
    before = (folder / "cpi_us.csv").read_text(encoding="utf-8")
    report = update_all(fetch=fake({**TEXTS, US_KEY: text}), folder=folder)
    assert report[0]["status"] == "hata" and message in report[0]["message"]
    assert (folder / "cpi_us.csv").read_text(encoding="utf-8") == before


def test_network_error_is_reported_not_raised(folder):
    def offline(provider, code):
        raise OSError("ağ yok")

    report = update_all(fetch=offline, folder=folder)
    assert [e["status"] for e in report] == ["hata", "hata"] and "ağ yok" in report[0]["message"]
    assert (folder / "cpi_us.csv").read_text(encoding="utf-8") == US_HISTORY


def test_unknown_provider_is_an_error_for_that_series_only(folder):
    (folder / "seriler.csv").write_text(CATALOG.replace(",bls,", ",bilinmeyen,"), encoding="utf-8")
    report = update_all(fetch=fake(TEXTS), folder=folder)
    assert report[0]["status"] == "hata" and "bilinmeyen" in report[0]["message"]
    assert report[1]["status"] == "guncellendi"


def test_parse_oecd_csv_rejects_mixed_or_foreign_output():
    frame = parse_oecd_csv(TR + oecd_row("2026-07", ""), lag_days=45)  # boş değer atlanır
    assert len(frame) == 3 and frame["published"].iloc[0] == pd.Timestamp("2026-09-15")
    with pytest.raises(ValueError, match="birden fazla seri.*REF_AREA"):
        parse_oecd_csv(TR + oecd_row("2026-10", "133.4", area="DEU"), lag_days=45)
    with pytest.raises(ValueError, match="birden fazla seri.*BASE_PER"):
        parse_oecd_csv(TR + oecd_row("2026-11", "100.0", base="2025"), lag_days=45)
    with pytest.raises(ValueError, match="OECD çıktısı beklenen biçimde değil"):
        parse_oecd_csv("NoRecordsFound", lag_days=45)
    with pytest.raises(ValueError, match="lag_days"):
        parse_oecd_csv(TR, lag_days=-1)
    assert parse_oecd_csv(OECD_HEADER, lag_days=45).empty


def test_source_urls():
    assert source_url(*US_KEY) == "https://api.bls.gov/publicAPI/v1/timeseries/data/"
    assert source_url("oecd", TR_CODE) == ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,"
                                           "DSD_PRICES_COICOP2018@DF_PRICES_C2018_ALL,1.0/TUR.M.N.CPI.IX._T.N._Z?format=csvfile")
    with pytest.raises(ValueError, match="veri akışı"):
        source_url("oecd", "TUR.M.N.CPI")
    with pytest.raises(ValueError, match="Bilinmeyen kaynak"):
        source_url("baska", "X")


def test_bls_is_asked_for_the_last_ten_years_and_a_missing_file_is_not_half_filled(folder, monkeypatch):
    """Anahtarsız BLS bir istekte 10 yıl verir; daha eski yıllar dosyada yoksa kısa seri yazılmaz."""
    asked = []
    monkeypatch.setattr("vela.data.download.fetch_text", lambda url, headers, label=None, data=None: asked.append((url, data)) or US)
    fetch_source(*US_KEY)
    body, year = json.loads(asked[0][1]), date.today().year
    assert body == {"seriesid": ["CUSR0000SA0"], "startyear": str(year - 9), "endyear": str(year)}
    (folder / "cpi_us.csv").unlink()
    assert "eksik kalırdı" in update_all(fetch=fake(TEXTS), folder=folder)[0]["message"]
    assert not (folder / "cpi_us.csv").exists()
    assert parse_bls_json(US, "CUSR0000SA0", 45)["value"].tolist() == [324.245, 325.063]


def test_repository_catalog_is_valid():
    """Depodaki katalog okunur; her serinin kaynağı, gecikmesi ve para birimi var; reel getiri bu serileri bulur."""
    from vela.web.real_returns import SERIES_BY_CURRENCY

    root = Path(__file__).resolve().parents[1] / "veri" / "makro"
    catalog = pd.read_csv(root / "seriler.csv", dtype=str).fillna("")
    assert {"name", "title", "unit", "frequency", "source", "provider", "code", "lag_days", "currency"} <= set(catalog.columns)
    assert catalog["name"].str.fullmatch(r"[a-z0-9_]{1,40}").all() and catalog["name"].is_unique
    assert set(catalog["provider"]) <= {"bls", "oecd"}
    for row in catalog.to_dict("records"):
        assert source_url(row["provider"], row["code"]).startswith("https://")
    assert (catalog["lag_days"].astype(int) >= 30).all()  # aylık veri: yayın gecikmesi en az bir ay
    priced = catalog[catalog["currency"] != ""]  # G-352: makro seriler (işsizlik, GSYH, güven) para birimine bağlı değil
    assert dict(zip(priced["currency"], priced["name"])) == SERIES_BY_CURRENCY
    assert [item["name"] for item in macro.list_series(macro_dir=root)] == catalog["name"].tolist()


# G-352: başka OECD kurumundaki akışlar (`<kurum>,<akış>,<sürüm>/<anahtar>`) ve çeyreklik dönem.
GDP_CODE = "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1/Q.Y.USA.S1.S1.B1GQ._Z._Z._Z.XDC.LR.LA.T0102"
QNA_HEADER = ("DATAFLOW,FREQ,ADJUSTMENT,REF_AREA,SECTOR,COUNTERPART_SECTOR,TRANSACTION,INSTR_ASSET,ACTIVITY,"
              "EXPENDITURE,UNIT_MEASURE,PRICE_BASE,TRANSFORMATION,TABLE_IDENTIFIER,TIME_PERIOD,OBS_VALUE,"
              "REF_YEAR_PRICE,BASE_PER,CONF_STATUS,DECIMALS,OBS_STATUS,UNIT_MULT,CURRENCY\n")


def qna_row(period, value, price_base="LR"):
    return (f"OECD.SDD.NAD:DSD_NAMAIN1@DF_QNA(1.1),Q,Y,USA,S1,S1,B1GQ,_Z,_Z,_Z,XDC,{price_base},LA,T0102,"
            f"{period},{value},2020,,F,1,A,6,USD\n")


def test_source_url_with_agency_and_version():
    assert source_url("oecd", GDP_CODE) == (
        "https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1/"
        "Q.Y.USA.S1.S1.B1GQ._Z._Z._Z.XDC.LR.LA.T0102?format=csvfile")
    with pytest.raises(ValueError, match="kurum"):
        source_url("oecd", "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA/Q.Y.USA")


def test_parse_oecd_quarterly_periods():
    text = QNA_HEADER + qna_row("2026-Q3", "25991550.9") + qna_row("2026-Q1", "25579717") + qna_row("2026-Q2", "25720530.7")
    frame = parse_oecd_csv(text, lag_days=125)
    assert frame["period"].tolist() == list(pd.to_datetime(["2026-01-01", "2026-04-01", "2026-07-01"]))
    assert frame["published"].iloc[-1] == pd.Timestamp("2026-11-03")  # 1 Temmuz + 125 gün
    with pytest.raises(ValueError, match="birden fazla seri.*PRICE_BASE"):
        parse_oecd_csv(text + qna_row("2026-Q4", "1", price_base="V"), lag_days=125)


def test_repository_macro_files_cover_the_catalog():
    """Katalogdaki her serinin dosyası depoda var ve okunuyor (iş akışını beklemeden grafikte değer olsun)."""
    root = Path(__file__).resolve().parents[1] / "veri" / "makro"
    catalog = pd.read_csv(root / "seriler.csv", dtype=str).fillna("")
    for name in catalog["name"]:
        frame = macro.load_series(name, macro_dir=root)
        assert len(frame) > 40, name


# G-2121: değer, resmî açıklama gününden önce görünmez.
MACRO = Path(__file__).resolve().parents[1] / "veri" / "makro"
# Gecikmeyle hesaplanan serilerden resmî açıklama günleri (kaynaklar: veri/makro/README.md). Her biri kuralı zorlayan gün.
OFFICIAL = [
    ("cpi_uk", "2020-02-01", "2020-03-25"), ("cpi_uk", "2024-02-01", "2024-03-20"), ("cpi_uk", "2024-03-01", "2024-04-17"),
    ("cpi_de", "2023-01-01", "2023-02-22"),
    ("issizlik_tr", "2018-12-01", "2019-03-15"), ("issizlik_tr", "2019-01-01", "2019-04-15"), ("issizlik_tr", "2021-12-01", "2022-02-10"),
    ("issizlik_uk", "2017-10-01", "2018-01-24"), ("issizlik_uk", "2024-01-01", "2024-04-16"),
    ("issizlik_de", "2024-01-01", "2024-02-29"),
    ("gsyh_tr", "2014-10-01", "2015-03-31"), ("gsyh_tr", "2015-10-01", "2016-03-31"), ("gsyh_tr", "2018-10-01", "2019-03-11"),
    ("gsyh_tr", "2019-01-01", "2019-05-31"),
    ("gsyh_de", "2016-01-01", "2016-05-13"), ("gsyh_de", "2017-01-01", "2017-05-12"), ("gsyh_de", "2020-04-01", "2020-07-30"),
    ("gsyh_uk", "2023-10-01", "2024-02-15"),
    ("cpi_us", "2013-09-01", "2013-10-30"), ("cpi_us", "2015-01-01", "2015-02-26"), ("issizlik_us", "2013-09-01", "2013-10-22"),
    ("gsyh_us", "2018-10-01", "2019-02-28")]


@pytest.mark.parametrize("name, period, official", OFFICIAL)
def test_value_is_not_known_before_the_official_release(name, period, official):
    frame, day = macro.load_series(name, macro_dir=MACRO).set_index("period"), pd.Timestamp(official)
    assert frame["published"][period] >= day
    before = macro.as_of(name, [day - pd.Timedelta(days=1)], macro_dir=MACRO).iloc[0]
    assert before == frame["value"][frame["published"] < day].iloc[-1]
    assert frame.index[frame["published"] < day][-1] < pd.Timestamp(period)  # önceki gün eski dönem görünür
    known = macro.as_of(name, [frame["published"][period]], macro_dir=MACRO).iloc[0]
    assert known == frame["value"][period]


def test_repository_files_follow_the_release_rules():
    """Dosyadaki hiçbir yayın günü kuralın verdiği günden önce değil; resmî günü bilinen dönemler o günü kullanır."""
    catalog = pd.read_csv(MACRO / "seriler.csv", dtype=str).fillna("").set_index("name")
    exact = release_days(MACRO)
    assert set(exact) <= set(catalog.index) and len(exact["cpi_us"]) > 600 and len(exact["issizlik_us"]) > 600
    for name, row in catalog.iterrows():
        frame = macro.load_series(name, macro_dir=MACRO)
        rule = published_days(frame["period"], int(row["lag_days"]), row["older_lag"], exact.get(name))
        assert (frame["published"] >= rule).all(), name
        listed = frame["period"].isin(exact.get(name, pd.Series(dtype="datetime64[ns]")).index)
        assert (frame["published"][listed] == rule[listed]).all(), name


def test_older_lag_and_exact_days():
    periods = pd.Series(pd.to_datetime(["2002-12-01", "2003-04-01", "2020-12-01", "2021-01-01", "2021-02-01"]))
    exact = pd.Series([pd.Timestamp("2021-04-20")], index=[pd.Timestamp("2021-02-01")])
    got = published_days(periods, 75, "2003-04-01:160 2021-01-01:110", exact)
    assert [(a - b).days for a, b in zip(got, periods)] == [160, 110, 110, 75, 78]
    assert [(a - b).days for a, b in zip(published_days(periods, 75), periods)] == [75] * 5
    for wrong in ("2021-01-01", "2021-01-01:-5", "2021-01-01:110 2003-04-01:160", "x:5"):
        with pytest.raises(ValueError, match="older_lag"):
            published_days(periods, 75, wrong)


def test_update_uses_the_release_rules_for_new_and_kept_rows(folder):
    """Resmî gün ve eski dönem gecikmesi, hem kaynaktan inen hem dosyada kalan satıra uygulanır."""
    catalog = CATALOG.replace("lag_days,currency", "lag_days,currency,older_lag").replace(",45,USD\n", ",45,USD,2025-09-01:60\n")
    (folder / "seriler.csv").write_text(catalog.replace(",45,TRY\n", ",45,TRY,\n").replace(",0,USD\n", ",0,USD,\n"), encoding="utf-8")
    (folder / "yayin_gunleri.csv").write_text("name,period,published\ncpi_us,2025-09-01,2025-10-24\n", encoding="utf-8")
    assert [e["status"] for e in update_all(fetch=fake(TEXTS), folder=folder, today="2025-12-01")] == ["guncellendi", "guncellendi"]
    us = macro.load_series("cpi_us", macro_dir=folder)
    assert us["published"].tolist() == list(pd.to_datetime(["2025-09-30", "2025-10-24", "2025-12-16"]))


# G-2122: dosyaya sonradan eklenen dönem, ilk indirildiği günden önce bilinmiş sayılmaz.
def test_new_period_is_known_from_the_day_it_was_first_downloaded(folder):
    """Kaynak geç yayımladıysa (ör. Ekim 2025) tahmini gün yetmez; sonraki indirmeler yazılan günü değiştirmez."""
    update_all(fetch=fake(TEXTS), folder=folder, today="2025-12-18")
    days = lambda: macro.load_series("cpi_us", macro_dir=folder)["published"].tolist()  # noqa: E731
    expected = list(pd.to_datetime(["2025-09-15", "2025-10-16", "2025-12-18"]))  # Kasım: 16.12 tahmindi, 18.12'de indi
    assert days() == expected
    revised = {**TEXTS, US_KEY: US.replace("325.063", "325.1")}
    assert update_all(fetch=fake(revised), folder=folder, today="2026-03-02")[0]["status"] == "guncellendi"  # değer düzeldi
    assert days() == expected
    assert update_all(fetch=fake(revised), folder=folder, today="2026-04-06")[0]["status"] == "ayni"


def test_first_download_of_a_series_and_official_days_ignore_the_download_day(folder):
    """Hiç dosyası olmayan serinin geçmişi bugüne yazılmaz; resmî günü bilinen dönem o günü kullanır."""
    (folder / "yayin_gunleri.csv").write_text("name,period,published\ncpi_us,2025-11-01,2025-12-18\n", encoding="utf-8")
    update_all(fetch=fake(TEXTS), folder=folder, today="2027-01-04")
    assert macro.load_series("cpi_us", macro_dir=folder)["published"].iloc[-1] == pd.Timestamp("2025-12-18")
    assert macro.load_series("tufe_tr", macro_dir=folder)["published"].iloc[-1] == pd.Timestamp("2026-11-15")


def test_empty_series_file_is_filled_like_a_first_download(folder):
    (folder / "tufe_tr.csv").write_text("period,value,published\n", encoding="utf-8")
    update_all(fetch=fake(TEXTS), folder=folder, today="2027-01-04")
    assert macro.load_series("tufe_tr", macro_dir=folder)["published"].iloc[-1] == pd.Timestamp("2026-11-15")


def test_a_later_rule_moves_a_written_day_only_forward(folder):
    """Kural sonradan uzarsa eski dönem de uzar; kısalırsa yazılmış gün öne çekilmez."""
    path = folder / "cpi_us.csv"
    path.write_text("period,value,published\n2025-08-01,323.364,2025-09-10\n2025-09-01,324.0,2025-11-03\n", encoding="utf-8")
    update_all(fetch=fake(TEXTS), folder=folder, today="2025-12-01")
    assert macro.load_series("cpi_us", macro_dir=folder)["published"].tolist() == list(
        pd.to_datetime(["2025-09-15", "2025-11-03", "2025-12-16"]))


def test_a_gap_filled_later_is_new_but_older_history_is_not(folder):
    """Kaynağın sonradan doldurduğu ara dönem o gün öğrenilmiştir; dosyadan eski yılların eklenmesi öyle değildir."""
    head = "period,value,published\n2026-08-01,1646.066,2026-09-15\n2026-10-01,1719.605,2026-11-15\n"
    (folder / "tufe_tr.csv").write_text(head, encoding="utf-8")
    texts = {**TEXTS, ("oecd", TR_CODE): TR + oecd_row("2026-07", "1600.5")}
    update_all(fetch=fake(texts), folder=folder, today="2027-01-04")
    assert macro.load_series("tufe_tr", macro_dir=folder)["published"].tolist() == list(
        pd.to_datetime(["2026-08-15", "2026-09-15", "2027-01-04", "2026-11-15"]))
