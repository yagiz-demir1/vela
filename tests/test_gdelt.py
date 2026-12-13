"""GDELT günlük olay sayıları (G-428): ağ kullanılmaz; olay dosyaları testte kurulur (GDELT 2.0 biçimi, 61 sütun)."""

import hashlib
import io
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import gdelt, panel


def _line(root="1", base="190", code_root="19", country="TU", actors=("", ""), code=None):
    fields = [""] * gdelt.FIELDS
    fields[gdelt.ACTOR1], fields[gdelt.ACTOR2] = actors
    fields[gdelt.EVENT_CODE] = code or base
    fields[gdelt.IS_ROOT] = root
    fields[gdelt.BASE_CODE] = base
    fields[gdelt.ROOT_CODE] = code_root
    fields[gdelt.COUNTRY] = country
    return "\t".join(fields)


def _zip(text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("x.export.CSV", text)
    return buffer.getvalue()


SAMPLE = "\n".join([
    _line(country="TU"),  # Türkiye silahlı çatışma (kök 19)
    _line(base="141", code_root="14", country="TU"),  # Türkiye protesto
    _line(base="163", code_root="16", country="RS"),  # Rusya yaptırım
    _line(base="087", code_root="08", country="IS"),  # İsrail ateşkes
    _line(base="138", code_root="13", country="UP"),  # Ukrayna tehdit
    _line(base="042", code_root="04", country="US"),  # ABD ziyaret: sadece dünya toplamı
    _line(root="0", country="TU"),  # kök olmayan olay sayılmaz
    "kırık\tsatır",  # hatalı satır
])


def test_count_text_classes_and_scopes():
    counts, bad = gdelt.count_text(SAMPLE)
    assert bad == 1
    assert counts["dunya_toplam"] == 6
    assert counts["dunya_catisma"] == 1 and counts["dunya_protesto"] == 1 and counts["dunya_yaptirim"] == 1
    assert counts["dunya_yumusama"] == 1 and counts["dunya_tehdit"] == 1
    assert counts["tr_toplam"] == 2 and counts["tr_catisma"] == 1 and counts["tr_protesto"] == 1
    assert counts["ortadogu_toplam"] == 1 and counts["ortadogu_yumusama"] == 1
    assert counts["rusya_ukrayna_toplam"] == 2 and counts["rusya_ukrayna_yaptirim"] == 1
    assert counts["rusya_ukrayna_tehdit"] == 1


def test_export_files_keeps_only_event_files_in_range():
    master = "\n".join([
        "150 aa http://data.gdeltproject.org/gdeltv2/20240107234500.export.CSV.zip",
        "150 bb http://data.gdeltproject.org/gdeltv2/20240107234500.mentions.CSV.zip",
        "150 cc http://data.gdeltproject.org/gdeltv2/20240107234500.gkg.csv.zip",
        "120 DD http://data.gdeltproject.org/gdeltv2/20240108000000.translation.export.CSV.zip",
        "150 ee http://data.gdeltproject.org/gdeltv2/20240109000000.export.CSV.zip",
        "bozuk satır",
    ])
    files = gdelt.export_files(master, date(2024, 1, 7), date(2024, 1, 8))
    assert [f["day"] for f in files] == [date(2024, 1, 7), date(2024, 1, 8)]
    assert files[1]["md5"] == "dd" and files[1]["size"] == 120


def _files(days, per_day=2):
    data = _zip(SAMPLE)
    md5 = hashlib.md5(data).hexdigest()  # noqa: S324
    items = []
    for day in days:
        for n in range(per_day):
            items.append({"day": day, "url": f"http://x/{day:%Y%m%d}{n:02d}.export.CSV.zip", "md5": md5})
    return items, data


def test_collect_sums_days_and_skips_bad_files():
    items, data = _files([date(2024, 1, 8), date(2024, 1, 9)])
    items.append({"day": date(2024, 1, 9), "url": "http://x/eksik.zip", "md5": ""})
    items.append({"day": date(2024, 1, 9), "url": "http://x/bozuk.zip", "md5": "0" * 32})

    def fetch(url):
        if "eksik" in url:
            raise OSError("404")
        return data

    frame, summary = gdelt.collect(items, fetch, workers=3)
    assert list(frame.index) == [pd.Timestamp("2024-01-08"), pd.Timestamp("2024-01-09")]
    assert frame["dosya"].tolist() == [2, 2]
    assert frame["tr_catisma"].tolist() == [2, 2] and frame["dunya_toplam"].tolist() == [12, 12]
    assert summary["files"] == 6 and summary["ok"] == 4 and summary["bad"] == 4
    assert any("404" in e for e in summary["errors"]) and any("md5" in e for e in summary["errors"])


def test_check_refuses_impossible_counts():
    frame, _ = gdelt.collect(*_files([date(2024, 1, 8)]))
    gdelt.check(frame)
    broken = frame.copy()
    broken["tr_catisma"] = 99
    with pytest.raises(ValueError, match="aşıyor"):
        gdelt.check(broken)
    with pytest.raises(ValueError, match="okunamadı"):
        gdelt.check(frame.iloc[0:0])


def _master_and_fetch(days, per_day=gdelt.MIN_FILES):
    items, data = _files(days, per_day)
    master = "\n".join(f"100 {item['md5']} http://data.gdeltproject.org/gdeltv2/{item['day']:%Y%m%d}{n:06d}.export.CSV.zip"
                       for n, item in enumerate(items))
    return master, data


def test_update_appends_from_last_day(tmp_path):
    calls = []

    def text(url):
        calls.append(url)
        return master if url == gdelt.MASTER_URLS["ingilizce"] else ""

    master, data = _master_and_fetch([date(2024, 1, 8), date(2024, 1, 9), date(2024, 1, 10)], per_day=3)
    first = gdelt.update(tmp_path, text=text, binary=lambda url: data, until=date(2024, 1, 9))
    assert first["status"] == "guncellendi", first["message"]
    saved = gdelt.load(tmp_path)
    assert saved.index[-1] == pd.Timestamp("2024-01-09") and len(saved) == 2
    second = gdelt.update(tmp_path, text=text, binary=lambda url: data, until=date(2024, 1, 10))
    assert second["status"] == "guncellendi" and second["added"] == 1
    assert gdelt.load(tmp_path)["dosya"].tolist() == [3, 3, 3]
    assert (tmp_path / gdelt.FILE).read_text(encoding="utf-8").splitlines()[0] == "date," + ",".join(gdelt.COLUMNS)


def test_update_keeps_file_when_source_fails(tmp_path):
    def text(url):
        raise OSError("ağ yok")

    entry = gdelt.update(tmp_path, text=text, until=date(2024, 1, 9))
    assert entry["status"] == "hata" and "ağ yok" in entry["message"]
    assert not (tmp_path / gdelt.FILE).exists()


def _daily(rows):
    frame = pd.DataFrame(0, index=pd.DatetimeIndex([pd.Timestamp(d) for d, _ in rows], name="date"),
                         columns=gdelt.COLUMNS, dtype="int64")
    for (day, values) in rows:
        for column, value in values.items():
            frame.loc[pd.Timestamp(day), column] = value
    for scope in gdelt.SCOPES:  # kapsam toplamı en az sınıflarının toplamı kadar (akıl kontrolü)
        classes = frame[[f"{scope}_{name}" for name in gdelt.CLASSES]].sum(axis=1)
        frame[f"{scope}_toplam"] = np.maximum(frame[f"{scope}_toplam"], classes)
    return frame


def test_shares_pool_weekend_into_monday_and_skip_short_days():
    full = gdelt.MIN_FILES
    frame = _daily([
        ("2024-01-04", {"dunya_toplam": 1000, "tr_catisma": 5, "dosya": full}),  # perşembe, tablodan önce
        ("2024-01-05", {"dunya_toplam": 1000, "tr_catisma": 1, "dosya": full}),  # cuma
        ("2024-01-06", {"dunya_toplam": 500, "tr_catisma": 20, "dosya": full}),  # cumartesi saldırı
        ("2024-01-07", {"dunya_toplam": 500, "tr_catisma": 10, "dosya": full}),  # pazar
        ("2024-01-08", {"dunya_toplam": 1000, "tr_catisma": 0, "dosya": full}),  # pazartesi
        ("2024-01-09", {"dunya_toplam": 10, "tr_catisma": 10, "dosya": full - 1}),  # eksik gün: kullanılmaz
        ("2024-01-10", {"dunya_toplam": 2000, "tr_catisma": 2, "dosya": full}),
    ])
    days = pd.bdate_range("2024-01-05", "2024-01-10")
    out = gdelt.shares(frame, days)
    tr = out[gdelt.panel_column("catisma", "tr")]
    assert tr.loc["2024-01-05"] == pytest.approx(1.0)  # perşembe (tablodan önce) ilk satıra yığılmaz
    assert tr.loc["2024-01-08"] == pytest.approx(1000 * 30 / 2000)  # cmt + paz + pzt birlikte
    assert np.isnan(tr.loc["2024-01-09"])
    assert tr.loc["2024-01-10"] == pytest.approx(1.0)
    assert list(out.columns) == gdelt.PANEL_COLUMNS
    assert all(c.startswith("jeopolitik:gdelt_") for c in out.columns)


def test_shares_first_row_takes_only_its_own_weekend():
    full = gdelt.MIN_FILES
    frame = _daily([("2024-01-01", {"dunya_toplam": 100, "tr_protesto": 50, "dosya": full}),
                    ("2024-01-06", {"dunya_toplam": 100, "tr_protesto": 10, "dosya": full}),
                    ("2024-01-08", {"dunya_toplam": 100, "tr_protesto": 0, "dosya": full})])
    out = gdelt.shares(frame, pd.bdate_range("2024-01-08", "2024-01-09"))
    tr = out[gdelt.panel_column("protesto", "tr")]
    assert tr.loc["2024-01-08"] == pytest.approx(1000 * 10 / 200)  # 1 Ocak (bir hafta önce) yığılmaz
    assert np.isnan(tr.loc["2024-01-09"])


def test_shares_no_lookahead():
    full = gdelt.MIN_FILES
    rows = [(f"2024-02-{d:02d}", {"dunya_toplam": 100 + d, "tr_tehdit": d, "dosya": full}) for d in range(1, 29)]
    frame = _daily(rows)
    days = pd.bdate_range("2024-02-01", "2024-02-28")
    whole = gdelt.shares(frame, days)
    cut = gdelt.shares(frame[frame.index <= "2024-02-14"], days[days <= "2024-02-14"])
    pd.testing.assert_frame_equal(whole.loc[:"2024-02-14"], cut)


def test_panel_build_has_gdelt_columns(tmp_path):
    full = gdelt.MIN_FILES
    gdelt.write(_daily([("2024-01-08", {"dunya_toplam": 400, "ortadogu_catisma": 8, "dosya": full})]),
                tmp_path / gdelt.FILE)
    prices = {"AAA": pd.DataFrame({"close": [1.0, 2.0]}, index=pd.DatetimeIndex(["2024-01-08", "2024-01-09"]))}
    table = panel.build(prices, start="2024-01-08", geo_dir=tmp_path, rates_dir=tmp_path, macro_dir=tmp_path)
    column = gdelt.panel_column("catisma", "ortadogu")
    assert table.loc["2024-01-08", column] == pytest.approx(20.0)
    assert np.isnan(table.loc["2024-01-09", column])


def test_merge_and_cli_birlestir(tmp_path, monkeypatch):
    full = gdelt.MIN_FILES
    a = _daily([("2015-02-19", {"dunya_toplam": 10, "dosya": full}), ("2016-01-01", {"dunya_toplam": 5, "dosya": 3})])
    b = _daily([("2016-01-01", {"dunya_toplam": 9, "dosya": full}), ("2016-01-02", {"dunya_toplam": 7, "dosya": full})])
    gdelt.write(a, tmp_path / "p1.csv")
    gdelt.write(b, tmp_path / "p2.csv")
    out = tmp_path / "veri"
    monkeypatch.setenv("VELA_JEOPOLITIK_DIR", str(out))
    assert gdelt.main(["birlestir", str(tmp_path / "p1.csv"), str(tmp_path / "p2.csv")]) == 0
    merged = gdelt.load(out)
    assert merged["dunya_toplam"].tolist() == [10, 9, 7]  # aynı gün: dosyası çok olan kalır


def test_repo_file_is_consistent():
    """Depodaki dosya (testler VELA_JEOPOLITIK_DIR'i geçici klasöre çevirir; bu yüzden yol açıkça verilir)."""
    frame = gdelt.load(path=Path(__file__).resolve().parents[1] / "veri" / "jeopolitik" / gdelt.FILE)
    gdelt.check(frame)
    assert frame.index.min() == pd.Timestamp(gdelt.START) and len(frame) > 4000
    assert (frame["dosya"] >= gdelt.MIN_FILES).mean() > 0.98
    assert (frame["tr_toplam"] > 0).all()
    assert gdelt.complete(frame)  # G-747: ticaret sütunları dolduruldu
    assert (frame[gdelt.TRADE_COLUMNS].sum() > 0).all()  # her çift ve sınıfta kayıt var (sütun sırası kaymamış)
    assert frame["cift_abd_baski"].sum() > 10 * frame["cift_abd_cin_baski"].sum() / 3  # ABD–herkes ⊇ ABD–Çin
    assert (frame["cift_abd_cin_baski"] <= frame["cift_abd_baski"]).all()


# --- ticaret ve ekonomik baskı (G-747) ------------------------------------------------------------------------------------

TRADE = "\n".join([
    _line(base="163", code_root="16", country="US", actors=("USA", "CHN")),  # ABD Çin'e yaptırım / vergi
    _line(base="131", code_root="13", country="CH", actors=("CHN", "USA"), code="1312"),  # Çin ABD'yi yaptırımla tehdit
    _line(base="131", code_root="13", country="CH", actors=("CHN", "USA"), code="1313"),  # ilişkiyi kesme tehdidi: değil
    _line(base="085", code_root="08", country="US", actors=("USA", "DEU")),  # ABD Almanya'ya yaptırımı gevşetir
    _line(base="061", code_root="06", country="TU", actors=("TUR", "USA")),  # Türkiye–ABD ekonomik işbirliği
    _line(base="163", code_root="16", country="US", actors=("USA", "USA")),  # iki taraf aynı ülke: sayılmaz
    _line(base="163", code_root="16", country="US", actors=("USA", "")),  # öbür taraf yazılmamış: sayılmaz
    _line(base="163", code_root="16", country="RS", actors=("RUS", "EUR")),  # ABD ve Türkiye yok: hiçbir çifte girmez
    _line(root="0", base="163", code_root="16", country="US", actors=("USA", "CHN")),  # kök değil
])


def test_trade_events_are_counted_by_the_two_sides_of_the_event_not_by_place():
    """G-747 (Yağız 13.12: "GDELT ticaret ve gümrük olayları: ticaret savaşlarını ölçmek için")."""
    counts, bad = gdelt.count_text(TRADE)
    assert bad == 0 and counts["dunya_toplam"] == 8
    assert counts["cift_abd_cin_baski"] == 2  # uygulama + tehdit, iki yönde
    assert counts["cift_abd_baski"] == 2 and counts["cift_abd_gevseme"] == 1 and counts["cift_abd_isbirligi"] == 1
    assert counts["cift_abd_ab_gevseme"] == 1 and counts["cift_abd_ab_baski"] == 0
    assert counts["cift_tr_isbirligi"] == 1 and counts["cift_tr_baski"] == 0
    assert counts["dunya_yaptirim"] == 4  # eski sayım değişmedi (yer ve temel koda göre)
    assert sum(counts[c] for c in gdelt.TRADE_COLUMNS) == 8


def test_trade_series_are_shares_of_world_events_in_the_panel(tmp_path):
    full = gdelt.MIN_FILES
    gdelt.write(_daily([("2024-01-08", {"dunya_toplam": 500, "cift_abd_cin_baski": 10, "dosya": full})]),
                tmp_path / gdelt.FILE)
    out = gdelt.on_event_days(pd.DatetimeIndex(["2024-01-08", "2024-01-09"]), tmp_path)
    column = gdelt.trade_column("baski", "abd_cin")
    assert column == "jeopolitik:gdelt_ticaret_baski_abd_cin" and column in gdelt.PANEL_COLUMNS
    assert out.loc["2024-01-08", column] == pytest.approx(20.0) and np.isnan(out.loc["2024-01-09", column])
    assert out.loc["2024-01-08", gdelt.trade_column("gevseme", "abd")] == 0.0
    assert gdelt.trade_column("gevseme", "abd_cin") not in out.columns  # çok seyrek seri tabloya girmez (SPARSE)
    assert len(gdelt.TRADE_PANEL_COLUMNS) == 8


def test_file_written_before_trade_columns_still_loads_but_is_not_extended(tmp_path, capsys, monkeypatch):
    """Eski biçimli dosya: eski seriler okunur, ticaret serileri boş kalır; üstüne ekleme yapılmaz (yeniden doldurulur)."""
    full = gdelt.MIN_FILES
    frame = _daily([("2024-01-08", {"dunya_toplam": 400, "ortadogu_catisma": 8, "dosya": full})])
    old = frame.drop(columns=gdelt.TRADE_COLUMNS)
    old.reset_index().to_csv(tmp_path / gdelt.FILE, index=False, date_format="%Y-%m-%d")
    loaded = gdelt.load(tmp_path)
    assert not gdelt.complete(loaded) and gdelt.complete(frame)
    out = gdelt.on_event_days(pd.DatetimeIndex(["2024-01-08"]), tmp_path)
    assert out.loc["2024-01-08", gdelt.panel_column("catisma", "ortadogu")] == pytest.approx(20.0)
    assert out[gdelt.TRADE_PANEL_COLUMNS].isna().all().all() and list(out.columns) == gdelt.PANEL_COLUMNS
    before = (tmp_path / gdelt.FILE).read_text(encoding="utf-8")
    entry = gdelt.update(tmp_path, text=lambda url: "", binary=lambda url: b"", until=date(2024, 1, 9))
    assert entry["status"] == "hata" and "eski biçimde" in entry["message"]
    with pytest.raises(ValueError, match="eski biçimde parça"):  # eski ve yeni parça karışık birleştirilmez
        gdelt.merge([loaded, frame])
    frame.drop(columns=["tr_toplam"]).reset_index().to_csv(tmp_path / "eksik.csv", index=False, date_format="%Y-%m-%d")
    assert not gdelt.complete(gdelt.load(path=tmp_path / "eksik.csv"))  # eski sütunu eksik dosya da okunur, "eksik" sayılır
    assert (tmp_path / gdelt.FILE).read_text(encoding="utf-8") == before
    monkeypatch.setenv("VELA_JEOPOLITIK_DIR", str(tmp_path))
    assert gdelt.main(["bicim"]) == 0 and capsys.readouterr().out.strip() == "eksik"
    gdelt.write(frame, tmp_path / gdelt.FILE)
    assert gdelt.main(["bicim"]) == 0 and capsys.readouterr().out.strip() == "tam"
