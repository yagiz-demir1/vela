"""G-801: POLECAT olay kayıtlarından günlük siyasi olay sayıları (geçmiş olay arşivi). Ağa çıkılmaz: kaynak sahte."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import polecat

HEADER = ["Event ID", "Event Date", "Event Type", "Event Mode", "Event Intensity", "Quad Code", "Contexts", "Actor Name",
          "Actor Country", "Actor COW", "Primary Actor Sector", "Actor Sectors", "Actor Title", "Actor Name Raw",
          "Wikipedia Actor ID", "Recipient Name", "Recipient Country", "Recipient COW", "Primary Recipient Sector",
          "Recipient Sectors", "Recipient Title", "Recipient Name Raw", "Wikipedia Recipient ID", "Placename", "City",
          "District", "Province", "Country", "Latitude", "Longitude", "GeoNames ID", "Raw Placename", "Feature Type",
          "Source", "Publication Date", "Story People", "Story Organizations", "Story Locations", "Language", "Version"]


def row(number, day, kind, country="None", *, mode="None", language="English"):
    values = dict.fromkeys(HEADER, "None")
    values.update({"Event ID": f"{day.replace('-', '')}-{number:04d}-abc_{kind}", "Event Date": day, "Event Type": kind,
                   "Event Mode": mode, "Country": country, "Publication Date": day, "Language": language,
                   "Story People": 'Ali "Veli" | Ayşe ', "Source": "Ajans"})
    return "\t".join(values[name] for name in HEADER)


def table(rows, header=HEADER) -> bytes:
    return ("\n".join(["\t".join(header), *rows]) + "\n").encode("utf-8")


def many(day, count, kind="ACCUSE", start=5000, **options):
    return [row(start + k, day, kind, **options) for k in range(count)]


def test_events_are_read_with_day_type_mode_place_and_language():
    events = polecat.read_events(table([row(1, "2023-10-07", "ASSAULT", "ISR"),
                                        row(2, "2023-10-07", "PROTEST", mode="demo", language="Russian"),
                                        row(3, "bozuk", "ASSAULT")]))  # günü okunamayan satır alınmaz
    assert list(events.columns) == ["id", "day", "type", "mode", "country", "language"] and len(events) == 2
    first = events.iloc[0]
    assert first["day"] == pd.Timestamp("2023-10-07") and first["type"] == "ASSAULT" and first["country"] == "ISR"
    assert events.iloc[1]["mode"] == "demo" and events.iloc[1]["language"] == "Russian"
    with pytest.raises(ValueError, match="Event Type"):
        polecat.read_events(table([], header=[name for name in HEADER if name != "Event Type"]))


def test_event_in_two_year_files_is_counted_once():
    """Yıl dosyaları örtüşür (gerçek "2023" dosyası 2022-10-13 … 2024-01-02): aynı kimlik bir kez sayılır."""
    first = polecat.read_events(table([row(1, "2022-12-30", "ASSAULT", "UKR"), row(2, "2022-12-31", "ASSAULT", "UKR")]))
    second = polecat.read_events(table([row(2, "2022-12-31", "ASSAULT", "UKR"), row(3, "2023-01-01", "THREATEN", "RUS")]))
    events = polecat.combine([first, second])
    assert len(events) == 3 and events["id"].is_unique and list(events["day"]) == sorted(events["day"])


def test_daily_counts_by_scope_and_class_use_english_rows_and_leave_convictions_out():
    events = polecat.read_events(table([
        row(1, "2023-10-07", "ASSAULT", "ISR"), row(2, "2023-10-07", "ASSAULT", "PSE"),
        row(3, "2023-10-07", "ASSAULT", "UKR"), row(4, "2023-10-07", "ASSAULT"),  # yeri bilinmeyen: sadece dünya
        row(5, "2023-10-07", "PROTEST", "TUR", mode="demo"), row(6, "2023-10-07", "THREATEN", "RUS"),
        row(7, "2023-10-07", "SANCTION", "IRN"), row(8, "2023-10-07", "SANCTION", "IRN", mode="convict"),
        row(9, "2023-10-07", "COERCE", "TUR", mode="arrest"), row(10, "2023-10-07", "MOBILIZE", "RUS", mode="troops"),
        row(11, "2023-10-07", "ACCUSE", "USA"), row(12, "2023-10-07", "ASSAULT", "ISR", language="Arabic"),
        row(13, "2023-10-09", "ASSAULT", "ISR")]))
    frame = polecat.daily(events)
    assert list(frame.columns) == polecat.COLUMNS and list(frame.index.strftime("%Y-%m-%d")) == [
        "2023-10-07", "2023-10-08", "2023-10-09"]  # arada olaysız gün sıfır satırdır
    day = frame.loc["2023-10-07"]
    assert day["toplam"] == 11 and day["diger_dil"] == 1  # İngilizce olmayan satır sınıflara ve toplama girmez
    assert day["dunya_catisma"] == 4 and day["ortadogu_catisma"] == 2 and day["rusya_ukrayna_catisma"] == 1
    assert day["tr_protesto"] == 1 and day["tr_baski"] == 1 and day["rusya_ukrayna_tehdit"] == 1
    assert day["ortadogu_yaptirim"] == 1 and day["dunya_yaptirim"] == 1  # mahkûmiyet (convict) yaptırım sayılmaz
    assert day["rusya_ukrayna_seferberlik"] == 1 and day["dunya_baski"] == 1
    assert frame.loc["2023-10-08"].sum() == 0 and frame.loc["2023-10-09", "ortadogu_catisma"] == 1


def fake(files, seen=None):
    def fetch(url):
        if seen is not None:
            seen.append(url)
        return files[int(url.rsplit("/", 1)[-1])]
    return fetch


def test_build_reads_every_year_file_and_writes_the_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(polecat, "FILES", {2022: 11, 2023: 12})
    files = {11: table(many("2022-12-31", 3) + [row(1, "2022-12-31", "ASSAULT", "UKR")]),
             12: table([row(1, "2022-12-31", "ASSAULT", "UKR"), row(2, "2023-01-01", "PROTEST", "TUR")])}
    seen = []
    entry = polecat.update(fetch=fake(files, seen), folder=tmp_path)
    assert entry["status"] == "guncellendi" and entry["rows"] == 2 and entry["last_date"] == "2023-01-01"
    assert seen == [polecat.URL.format(id=11), polecat.URL.format(id=12)] and entry["events"] == 5
    frame = polecat.load(tmp_path)
    assert frame.loc["2022-12-31", "toplam"] == 4 and frame.loc["2022-12-31", "rusya_ukrayna_catisma"] == 1
    assert (tmp_path / polecat.FILE).read_text(encoding="utf-8").splitlines()[0] == "date," + ",".join(polecat.COLUMNS)
    assert polecat.update(fetch=fake(files), folder=tmp_path)["status"] == "ayni"
    text = "\n".join(entry["measure"])  # iş akışı özetine yazılan ölçüm: kapsam, eksik günler, seyrek seriler
    assert "olay 5 (İngilizce 5, öteki diller 0)" in text and "2022-12-31 … 2023-01-01" in text
    assert "öteki dillerin ilk günü: yok" in text and f"{polecat.MIN_EVENTS}'den az gün 2" in text


def test_broken_source_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(polecat, "FILES", {2022: 11, 2023: 12})
    good = table([row(1, "2022-12-31", "ASSAULT", "UKR")])
    for files in ({11: good, 12: table([])}, {11: good, 12: b"<html>Not found</html>"}):
        entry = polecat.update(fetch=fake(files), folder=tmp_path)
        assert entry["status"] == "hata" and entry["message"] and not (tmp_path / polecat.FILE).exists()

    def down(url):
        raise OSError("bağlantı yok")

    assert "OSError" in polecat.update(fetch=down, folder=tmp_path)["message"]
    assert polecat.load(tmp_path).empty and list(polecat.load(tmp_path).columns) == polecat.COLUMNS


def write_file(folder, counts: dict[str, dict[str, int]]):
    """Test dosyası: gün → {sütun: sayı} (verilmeyen sütun 0)."""
    frame = pd.DataFrame(0, index=pd.DatetimeIndex(sorted(counts), name="date"), columns=polecat.COLUMNS, dtype="int64")
    for day, values in counts.items():
        for name, value in values.items():
            frame.loc[day, name] = value
    folder.mkdir(parents=True, exist_ok=True)
    (folder / polecat.FILE).write_text(polecat._text(frame), encoding="utf-8")


def test_table_columns_are_shares_of_the_pooled_days_and_thin_rows_are_left_empty(tmp_path, monkeypatch):
    """Pay, iş gününe düşen takvim günlerinin (hafta sonu pazartesiye) toplamından hesaplanır. Toplamı `MIN_EVENTS`'ten
    az olan satır boştur (küçük payda sahte sıçrama üretir); az olaylı bir hafta sonu günü ise toplamın parçasıdır."""
    monkeypatch.setattr(polecat, "MIN_EVENTS", 100)
    write_file(tmp_path, {
        "2023-10-06": {"toplam": 1000, "dunya_catisma": 150, "ortadogu_catisma": 20},  # cuma
        "2023-10-07": {"toplam": 40, "dunya_catisma": 30, "ortadogu_catisma": 10},     # cumartesi (az olaylı)
        "2023-10-08": {"toplam": 600, "dunya_catisma": 270, "ortadogu_catisma": 120},  # pazar
        "2023-10-09": {"toplam": 1000, "dunya_catisma": 390, "ortadogu_catisma": 220},  # pazartesi
        "2023-10-10": {"toplam": 40, "dunya_catisma": 30, "ortadogu_catisma": 30},      # eksik gün: satır boş
        "2023-10-11": {"toplam": 1000, "dunya_catisma": 200, "ortadogu_catisma": 50, "dunya_protesto": 80}})
    days = pd.bdate_range("2023-10-05", "2023-10-12")
    table_ = polecat.on_event_days(days, tmp_path)
    assert list(table_.columns) == polecat.PANEL_COLUMNS and table_.index.equals(days)
    world, east = polecat.panel_column("catisma", "dunya"), polecat.panel_column("catisma", "ortadogu")
    assert table_.loc["2023-10-06", world] == pytest.approx(150.0) and table_.loc["2023-10-06", east] == pytest.approx(20.0)
    assert table_.loc["2023-10-09", world] == pytest.approx(1000 * 690 / 1640)  # cumartesi + pazar + pazartesi birlikte
    assert table_.loc["2023-10-09", east] == pytest.approx(1000 * 350 / 1640)
    assert np.isnan(table_.loc["2023-10-10", world]) and table_.loc["2023-10-11", east] == pytest.approx(50.0)
    assert table_.loc["2023-10-11", polecat.panel_column("protesto", "dunya")] == pytest.approx(80.0)
    assert np.isnan(table_.loc["2023-10-05", world]) and np.isnan(table_.loc["2023-10-12", world])  # dosyanın dışı
    assert polecat.on_event_days(days, tmp_path / "yok").isna().all().all()


def test_only_series_with_clear_spikes_enter_the_table():
    """Gerçek dosyanın ölçümü (modül açıklaması): 24 serinin 6'sında sıçrama günlerinin en az 30'u örnekleme
    gürültüsünün belirgin üstündedir. Kalanlar (yaptırım, tehdit, seferberlik, Türkiye, …) dosyada durur, tabloya ve
    olay kütüphanesine girmez."""
    assert polecat.PANEL_COLUMNS == [
        "jeopolitik:polecat_catisma_dunya", "jeopolitik:polecat_catisma_ortadogu",
        "jeopolitik:polecat_catisma_rusya_ukrayna", "jeopolitik:polecat_protesto_dunya",
        "jeopolitik:polecat_protesto_ortadogu", "jeopolitik:polecat_baski_rusya_ukrayna"]
    assert all(column.startswith(polecat.PANEL_PREFIX) for column in polecat.PANEL_COLUMNS)
    assert {"dunya_yaptirim", "dunya_tehdit", "dunya_seferberlik", "tr_catisma"} <= set(polecat.COLUMNS)


def test_repo_file_is_consistent():
    """Depodaki dosya (testler VELA_JEOPOLITIK_DIR'i geçici klasöre çevirir; bu yüzden yol açıkça verilir). Kaynak
    donmuştur (sürüm 62); bilinen günler yine de aralıkla sınanır."""
    folder = Path(__file__).resolve().parents[1] / "veri" / "jeopolitik"
    frame = polecat.load(folder)
    polecat.check(frame, sorted(polecat.FILES))
    assert frame.index.min() == pd.Timestamp("2018-01-01") and frame.index.max() == pd.Timestamp("2024-06-29")
    assert list(frame.index) == list(pd.date_range(frame.index.min(), frame.index.max()))  # gün atlanmamış
    assert 1_600_000 <= frame["toplam"].sum() <= 1_800_000 and frame.loc[:"2020-04-12", "diger_dil"].sum() == 0
    assert 600 <= frame["toplam"].median() <= 900 and (frame["toplam"] < polecat.MIN_EVENTS).mean() < 0.15
    assert 100 <= frame.loc["2022-02-24", "rusya_ukrayna_catisma"] <= 200  # Ukrayna'nın işgali (önceki 7 hafta: günde 1,7)
    assert 180 <= frame.loc["2020-01-08", "ortadogu_catisma"] <= 320  # İran'ın füze saldırısı
    assert 200 <= frame.loc["2023-10-07":"2023-10-09", "ortadogu_catisma"].sum() <= 300  # 7 Ekim ve sonrası
    table_ = polecat.on_event_days(pd.bdate_range("2018-01-01", "2024-07-05"), folder)
    filled = table_[polecat.panel_column("catisma", "dunya")].notna()
    assert 1640 <= filled.sum() <= 1670 and not filled.loc["2024-07-01":].any()  # 1.695 iş gününün 38'i az olaylı
