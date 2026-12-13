"""G-797: UCDP silahlı çatışma olaylarından günlük can kaybı (geçmiş olay arşivi). Ağa çıkılmaz: kaynak sahte."""

import io
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import ucdp

TODAY = date(2026, 12, 13)
PAGE = """<html><body>
<a href="ged/ged251-csv.zip">CSV</a> <a href="ged/ged261-xlsx.zip">Excel</a>
<a href="ged/ged261-csv.zip">CSV</a> <a href="ged/ged261.pdf">Codebook</a>
<a href='candidateged/GEDEvent_v26_0_10.csv'>CSV</a> <a href="candidateged/GEDevent_v26_0_10.xlsx">Excel</a>
<a href="candidateged/GEDEvent_v26_01_26_09.csv">CSV</a>
</body></html>"""
HEADER = "id,relid,year,type_of_violence,source_article,country,country_id,region,date_prec,date_start,date_end,best"


def row(event_id, day, deaths, country_id=666, *, prec=1, start=None, country="Israel", note="haber, metni"):
    return (f'{event_id},R{event_id},{day[:4]},1,"{note}",{country},{country_id},Middle East,{prec},'
            f"{start or day} 00:00:00.000,{day} 00:00:00.000,{deaths}")


def table(rows, header=HEADER) -> bytes:
    return ("\n".join([header, *rows]) + "\n").encode("utf-8")


def zipped(data: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("GEDEvent_v26_1.csv", data)
    return buffer.getvalue()


FINAL = [row(1, "1989-01-02", 5), row(2, "2025-12-30", 7, 640, country="Turkey"),
         row(3, "2025-12-31", 11, 369, country="Ukraine"), row(4, "2025-12-31", 2, 365, country="Russia (Soviet Union)"),
         row(5, "2025-12-31", 40, 490, country="DR Congo (Zaire)")]
OCTOBER = [row(20, "2026-10-03", 9), row(21, "2026-10-31", 3, 369, country="Ukraine")]
EARLIER = [row(10, "2026-01-05", 4), row(11, "2026-09-30", 6, 645, country="Iraq"),
           row(3, "2025-12-31", 99, 369, country="Ukraine")]  # kesin dosyanın kapsadığı gün: alınmaz


def fake(page=PAGE, final=None, october=None, earlier=None, seen=None):
    files = {"ged261-csv.zip": zipped(table(FINAL if final is None else final)),
             "GEDEvent_v26_0_10.csv": table(OCTOBER if october is None else october),
             "GEDEvent_v26_01_26_09.csv": table(EARLIER if earlier is None else earlier)}

    def fetch_text(url):
        if seen is not None:
            seen.append(url)
        return page

    def fetch_bytes(url):
        if seen is not None:
            seen.append(url)
        return files[url.rsplit("/", 1)[1]]
    return fetch_text, fetch_bytes


# --- kaynak -------------------------------------------------------------------------------------------------------------


def test_newest_final_file_and_candidate_files_are_found_on_the_page():
    links = ucdp.find_links(PAGE)
    assert links["final"] == "https://ucdp.uu.se/downloads/ged/ged261-csv.zip"
    assert links["candidates"] == ["https://ucdp.uu.se/downloads/candidateged/GEDEvent_v26_01_26_09.csv",
                                   "https://ucdp.uu.se/downloads/candidateged/GEDEvent_v26_0_10.csv"]
    with pytest.raises(ValueError, match="bağlantısı"):
        ucdp.find_links("<html><a href='ged/ged261.pdf'>x</a></html>")


def test_candidate_files_are_ordered_by_the_month_they_end_in():
    """Aynı olay birkaç aday dosyadaysa sonuncusu geçerlidir: sıra adın yazı sırası olmamalı ("0_10" < "0_9")."""
    names = ["GEDEvent_v26_0_10.csv", "GEDEvent_v26_0_9.csv", "GEDEvent_v26_0_11.csv", "GEDEvent_v26_01_26_08.csv"]
    page = '<a href="ged/ged261-csv.zip">x</a>' + "".join(f'<a href="candidateged/{name}">CSV</a>' for name in names)
    found = [link.rsplit("/", 1)[1] for link in ucdp.find_links(page)["candidates"]]
    assert found == ["GEDEvent_v26_01_26_08.csv", "GEDEvent_v26_0_9.csv", "GEDEvent_v26_0_10.csv", "GEDEvent_v26_0_11.csv"]


def test_events_are_dated_on_their_last_possible_day_and_vague_dates_are_left_out():
    """Tarihi kesin (1) ya da 2–6 günlük aralık (2) olan olay, olabileceği son güne yazılır: olmadan önce görünmez.
    Hafta, ay ya da daha uzun aralığa yayılan özet kayıtlar (3–5) günlük seriye girmez."""
    rows = [row(1, "2024-03-05", 10), row(2, "2024-03-09", 20, prec=2, start="2024-03-06"),
            row(3, "2024-03-31", 500, prec=4, start="2024-03-01"), row(4, "2024-12-31", 900, prec=5, start="2024-02-01")]
    events, stats = ucdp.read_events(table(rows))
    assert list(events["id"]) == [1, 2]
    assert list(events["day"]) == [pd.Timestamp("2024-03-05"), pd.Timestamp("2024-03-09")]
    assert list(events["start"]) == [pd.Timestamp("2024-03-05"), pd.Timestamp("2024-03-06")]
    assert list(events["deaths"]) == [10, 20] and list(events["country_id"]) == [666, 666]
    assert stats == {"events": 4, "kept": 2, "deaths": 1430, "kept_deaths": 30}
    again, _ = ucdp.read_events(zipped(table(rows)))  # kesin dosya zip içinde gelir
    assert again.equals(events)


def test_source_with_semicolons_or_a_missing_column_is_handled():
    rows = [row(1, "2026-10-03", 9, note="metin")]
    semicolon = table(rows).replace(b",", b";")
    events, _ = ucdp.read_events(semicolon)
    assert list(events["deaths"]) == [9]
    with pytest.raises(ValueError, match="date_prec"):
        ucdp.read_events(table(["1,R1,2026,1,x,Israel,666,Middle East,2026-10-03,2026-10-03,9"],
                               HEADER.replace("date_prec,", "")))


def test_candidate_events_only_extend_the_final_file():
    final, _ = ucdp.read_events(table([*FINAL, row(6, "2026-01-02", 3, prec=2, start="2025-12-30")]))
    first, _ = ucdp.read_events(table([*EARLIER, row(6, "2026-01-02", 77, prec=2, start="2025-12-30")]))
    second, _ = ucdp.read_events(table([*OCTOBER, row(11, "2026-09-30", 8, 645)]))  # 11 iki dosyada: sonraki geçerli
    events = ucdp.combine(final, [first, second])
    assert list(events["id"]) == [1, 2, 3, 4, 5, 6, 10, 11, 20, 21]  # 6: kesin dosyanın yılında başlayan olay ondan
    assert int(events.loc[events["id"] == 6, "deaths"].iloc[0]) == 3
    assert int(events.loc[events["id"] == 3, "deaths"].iloc[0]) == 11  # kesin dosyadaki değer
    assert int(events.loc[events["id"] == 11, "deaths"].iloc[0]) == 8


def test_daily_counts_by_scope_cover_every_calendar_day():
    events, _ = ucdp.read_events(table([row(1, "2025-12-28", 5), row(2, "2025-12-30", 7, 640),
                                        row(3, "2025-12-31", 11, 369), row(4, "2025-12-31", 2, 365),
                                        row(5, "2025-12-31", 40, 490)]))
    frame = ucdp.daily(events, start=pd.Timestamp("2025-12-27"))
    assert list(frame.index) == list(pd.date_range("2025-12-27", "2025-12-31"))
    assert list(frame.columns) == [f"{scope}_{part}" for scope in ucdp.SCOPES for part in ("olay", "olu")]
    assert list(frame["dunya_olu"]) == [0, 5, 0, 7, 53] and list(frame["dunya_olay"]) == [0, 1, 0, 1, 3]
    assert list(frame["ortadogu_olu"]) == [0, 5, 0, 0, 0] and list(frame["tr_olu"]) == [0, 0, 0, 7, 0]
    assert list(frame["rusya_ukrayna_olu"]) == [0, 0, 0, 0, 13] and list(frame["rusya_ukrayna_olay"]) == [0, 0, 0, 0, 2]


def test_series_ends_on_the_last_day_an_event_starts():
    """Aylık aday dosya ayın sonunda biter; ay sonunda başlayıp sonraki aya uzanan birkaç aralıklı olay seriyi
    eksik günlerle uzatmasın (gerçek dosyada Ekim 2026'dan sonra 5 günde 6 olay vardı): seri son başlangıç gününde
    biter, ondan sonraya yazılacak olay alınmaz."""
    events, _ = ucdp.read_events(table([row(1, "2026-10-30", 5), row(2, "2026-10-31", 7),
                                        row(3, "2026-11-03", 200, prec=2, start="2026-10-31")]))
    frame = ucdp.daily(events, start=pd.Timestamp("2026-10-29"))
    assert frame.index.max() == pd.Timestamp("2026-10-31") and list(frame["dunya_olu"]) == [0, 5, 7]


# --- dosya ----------------------------------------------------------------------------------------------------------------


def test_update_writes_daily_rows_and_second_run_changes_nothing(tmp_path):
    seen = []
    text, binary = fake(seen=seen)
    entry = ucdp.update(text, binary, tmp_path, TODAY)
    assert entry["status"] == "guncellendi" and entry["message"] == ""
    assert entry["last_date"] == "2026-10-31" and entry["rows"] == len(pd.date_range("1989-01-01", "2026-10-31"))
    assert seen[0] == ucdp.PAGE_URL and len(seen) == 4
    lines = (tmp_path / ucdp.FILE).read_text(encoding="utf-8").splitlines()
    assert lines[0] == "date,dunya_olay,dunya_olu,tr_olay,tr_olu,ortadogu_olay,ortadogu_olu,rusya_ukrayna_olay,rusya_ukrayna_olu"
    assert lines[1] == "1989-01-01,0,0,0,0,0,0,0,0" and lines[2] == "1989-01-02,1,5,0,0,1,5,0,0"
    assert lines[-1] == "2026-10-31,1,3,0,0,0,0,1,3"
    frame = ucdp.load(tmp_path)
    assert frame.loc["2025-12-31", "dunya_olu"] == 53 and frame.loc["2026-09-30", "ortadogu_olu"] == 6
    assert "olay 9" in entry["detail"] and "tarihi belirsiz" in entry["detail"]
    assert ucdp.update(text, binary, tmp_path, TODAY)["status"] == "ayni"


@pytest.mark.parametrize("kwargs, message", [
    ({"final": []}, "boş"),
    ({"october": [row(20, "2026-10-03", -4)]}, "negatif"),
    ({"page": "<html></html>"}, "bağlantısı"),
])
def test_bad_source_leaves_the_file_unchanged(tmp_path, kwargs, message):
    ucdp.update(*fake(), tmp_path, TODAY)
    before = (tmp_path / ucdp.FILE).read_text(encoding="utf-8")
    entry = ucdp.update(*fake(**kwargs), tmp_path, TODAY)
    assert entry["status"] == "hata" and message in entry["message"]
    assert (tmp_path / ucdp.FILE).read_text(encoding="utf-8") == before


def test_source_that_ends_earlier_than_the_file_or_long_ago_is_rejected(tmp_path):
    stale = ucdp.update(*fake(october=[], earlier=[]), tmp_path, TODAY)  # aday dosyalar boş: son gün 2025-12-31
    assert stale["status"] == "hata" and "güncel değil" in stale["message"] and not (tmp_path / ucdp.FILE).exists()
    ucdp.update(*fake(), tmp_path, TODAY)
    entry = ucdp.update(*fake(october=[row(20, "2026-10-03", 9)]), tmp_path, TODAY)
    assert entry["status"] == "hata" and "kısa" in entry["message"]


def test_main_prints_the_result_and_fails_on_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ucdp, "default_dir", lambda: tmp_path)
    text, binary = fake()
    monkeypatch.setattr(ucdp, "fetch_text", text)
    monkeypatch.setattr(ucdp, "fetch_bytes", binary)
    monkeypatch.setattr(ucdp, "_today", lambda: TODAY)
    assert ucdp.main() == 0
    assert "UCDP" in capsys.readouterr().out and (tmp_path / ucdp.FILE).is_file()
    monkeypatch.setattr(ucdp, "fetch_text", lambda url: "<html></html>")
    assert ucdp.main() == 1
    assert "hata" in capsys.readouterr().out


def test_repo_file_is_consistent():
    """Depodaki dosya (testler VELA_JEOPOLITIK_DIR'i geçici klasöre çevirir; bu yüzden yol açıkça verilir). Bilinen
    günler aralıkla sınanır: kaynak geçmiş sayıları sonradan düzeltebilir."""
    frame = ucdp.load(Path(__file__).resolve().parents[1] / "veri" / "jeopolitik")
    ucdp.check(frame, frame.index.max().date(), frame)
    assert frame.index.min() == ucdp.START and frame.index.max() >= pd.Timestamp("2026-10-31")
    assert list(frame.index) == list(pd.date_range(frame.index.min(), frame.index.max()))  # gün atlanmamış
    for scope in ("tr", "ortadogu", "rusya_ukrayna"):  # her kapsam dünyanın parçası
        assert (frame[f"{scope}_olay"] <= frame["dunya_olay"]).all() and (frame[f"{scope}_olu"] <= frame["dunya_olu"]).all()
    assert (frame["dunya_olay"] > 0).mean() > 0.999 and (frame.loc[frame["dunya_olay"] == 0, "dunya_olu"] == 0).all()
    assert frame["dunya_olay"].iloc[-30:].min() >= 20  # son ay eksik günlerle bitmiyor (taşan aralıklı olaylar)
    assert 2500 <= frame.loc["2001-09-11", "dunya_olu"] <= 3500  # 11 Eylül
    assert 200 <= frame.loc["2022-02-24", "rusya_ukrayna_olu"] <= 600  # Ukrayna'nın işgali
    assert 1000 <= frame.loc["2023-10-07", "ortadogu_olu"] <= 2000  # 7 Ekim
    assert 80 <= frame.loc["2015-10-10", "tr_olu"] <= 160  # Ankara gar saldırısı


# --- hizalı tablo ----------------------------------------------------------------------------------------------------------


def write_file(folder, deaths: pd.Series):
    frame = pd.DataFrame(0, index=deaths.index, columns=[f"{s}_{p}" for s in ucdp.SCOPES for p in ("olay", "olu")])
    frame["dunya_olu"] = deaths.to_numpy()
    frame["ortadogu_olu"] = (deaths // 2).to_numpy()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ucdp.FILE).write_text(ucdp._text(frame), encoding="utf-8")


def test_table_rows_get_the_mean_daily_deaths_since_the_previous_business_day(tmp_path):
    """Hafta sonu günleri pazartesi satırına girer; toplam değil günlük ortalama yazılır (toplam yazılsaydı her
    pazartesi üç günlük sayı taşır, "sıçrama" günleri pazartesiye yığılırdı). Dosyanın bittiği günden sonrası boştur
    (bilinmiyor; sıfır değil)."""
    days = pd.date_range("2026-10-01", "2026-10-13")  # 1 Ekim perşembe; 3–4 ve 10–11 hafta sonu
    write_file(tmp_path, pd.Series([10, 20, 300, 0, 60, 8, 8, 8, 8, 0, 0, 0, 40], index=days))
    index = pd.bdate_range("2026-10-01", "2026-10-16")
    out = ucdp.on_event_days(index, tmp_path)
    world = out[ucdp.panel_column("dunya")]
    assert list(out.columns) == [ucdp.panel_column(scope) for scope in ("dunya", "ortadogu", "rusya_ukrayna")]
    assert world.loc["2026-10-01"] == 10 and world.loc["2026-10-02"] == 20
    assert world.loc["2026-10-05"] == pytest.approx((300 + 0 + 60) / 3)  # cumartesi + pazar + pazartesi
    assert world.loc["2026-10-12"] == 0 and world.loc["2026-10-13"] == 40
    assert world.loc["2026-10-14":].isna().all()
    assert out[ucdp.panel_column("ortadogu")].loc["2026-10-05"] == pytest.approx((150 + 0 + 30) / 3)


def test_days_before_the_table_starts_are_not_piled_on_its_first_row(tmp_path):
    days = pd.date_range("2026-09-01", "2026-10-13")
    write_file(tmp_path, pd.Series(np.arange(len(days)) * 10, index=days))
    out = ucdp.on_event_days(pd.bdate_range("2026-10-05", "2026-10-09"), tmp_path)
    first = out[ucdp.panel_column("dunya")].iloc[0]
    assert first == pytest.approx(np.mean([320, 330, 340]))  # 3, 4, 5 Ekim; eylül günleri değil


def test_a_weekend_the_file_only_half_covers_is_not_written(tmp_path):
    days = pd.date_range("2026-10-26", "2026-10-31")  # dosya cumartesi bitiyor
    write_file(tmp_path, pd.Series([10, 10, 10, 10, 10, 900], index=days))
    out = ucdp.on_event_days(pd.bdate_range("2026-10-26", "2026-11-03"), tmp_path)
    world = out[ucdp.panel_column("dunya")]
    assert world.loc["2026-10-30"] == 10 and world.loc["2026-11-02":].isna().all()


def test_missing_file_gives_empty_columns(tmp_path):
    out = ucdp.on_event_days(pd.bdate_range("2026-10-01", "2026-10-09"), tmp_path)
    assert list(out.columns) == ucdp.PANEL_COLUMNS and len(ucdp.PANEL_COLUMNS) == 3 and out.isna().all().all()


def test_sparse_turkey_series_stays_in_the_file_but_not_in_the_table():
    """Türkiye'de 2000'den beri günde ortalama 0,25 olay var (günlerin %81'i sıfır): uç dilim kuralı 3 can kayıplı
    günü de "sıçrama" sayıyordu (gerçek veride 189 olayın 118'i 10'dan az can kayıplı). GDELT'teki seyrek seri
    kuralıyla (günde 2 olaydan az) tabloya girmez; dosyada durur."""
    assert "tr" in ucdp.SCOPES and "tr_olu" in ucdp.FILE_COLUMNS
    assert ucdp.panel_column("tr") not in ucdp.PANEL_COLUMNS
