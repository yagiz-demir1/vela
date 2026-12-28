"""G-783: haber olay arşivi. Aylık parquet dosyaları, içerik listesi, bütünlük özeti; sadece değişen ay yazılır."""

import hashlib
import json

import pandas as pd
import pytest
from test_causal_headline_log import FEEDS, NOW, Model, _fetch

from vela.causal import headline_archive, headline_log
from vela.data import pack, pack_sync


def _rows(*items):
    """(seen_utc, title[, type]) → kayıt satırları."""
    out = []
    for seen, title, *rest in items:
        out.append({"seen_utc": seen, "published_utc": seen, "date": seen[:10], "source": "Ajans", "topic": "ekonomi",
                    "region": "tr", "type": rest[0] if rest else "faiz_artis:TRY", "summary": f"Özet: {title}",
                    "title": title, "url": f"https://a.example/{abs(hash(title))}", "model": "m", "prompt_version": "1"})
    return pd.DataFrame(out, columns=list(headline_log.COLUMNS))


NOV = ("2026-11-20T10:00:00Z", "Kasım haberi")
DEC1 = ("2026-12-01T08:00:00Z", "Aralık haberi bir")
DEC2 = ("2026-12-12T09:00:00Z", "Aralık haberi iki")


def test_rows_go_to_monthly_files_with_a_manifest_and_read_back_in_order(tmp_path):
    written = headline_archive.add(tmp_path, _rows(DEC2, NOV, DEC1), now="2026-12-12 10:00")
    assert written == ["haber-olaylari-2026-11.parquet", "haber-olaylari-2026-12.parquet", headline_archive.MANIFEST]
    manifest = headline_archive.read_manifest(tmp_path)
    assert manifest["rows"] == 3 and manifest["date"] == "2026-12-12"
    entry = manifest["files"]["haber-olaylari-2026-12.parquet"]
    assert entry["rows"] == 2 and entry["first"] == DEC1[0] and entry["last"] == DEC2[0]
    raw = (tmp_path / "haber-olaylari-2026-12.parquet").read_bytes()
    assert entry["sha256"] == hashlib.sha256(raw).hexdigest() and entry["bytes"] == len(raw)
    frame = headline_archive.read(tmp_path)
    assert list(frame.columns) == [*headline_log.ALL_COLUMNS, "orgs"]  # G-819: kayıt sütunları + kuruluş sayısı
    assert set(frame["important"]) == {"1"}  # `important` sütunu olmayan (G-786 öncesi) satırlar önemlidir
    assert list(frame["title"]) == ["Kasım haberi", "Aralık haberi bir", "Aralık haberi iki"]


def test_only_the_changed_month_is_rewritten_and_repeating_the_same_rows_writes_nothing(tmp_path):
    headline_archive.add(tmp_path, _rows(NOV, DEC1))
    before = (tmp_path / "haber-olaylari-2026-11.parquet").stat().st_mtime_ns
    assert headline_archive.add(tmp_path, _rows(NOV, DEC1)) == []  # aynı kayıt: hiçbir dosya yazılmaz
    assert headline_archive.add(tmp_path, _rows(NOV, DEC1, DEC2)) == ["haber-olaylari-2026-12.parquet", headline_archive.MANIFEST]
    assert (tmp_path / "haber-olaylari-2026-11.parquet").stat().st_mtime_ns == before  # eski ay yeniden yazılmadı
    assert len(headline_archive.read(tmp_path)) == 3


def test_same_headline_is_stored_once_per_month_and_the_first_seen_row_stays(tmp_path):
    headline_archive.add(tmp_path, _rows(DEC1, ("2026-12-05T08:00:00Z", "ARALIK  HABERİ BİR")))
    frame = headline_archive.read(tmp_path)
    assert len(frame) == 1 and frame.iloc[0]["seen_utc"] == DEC1[0]
    headline_archive.add(tmp_path, _rows(("2026-12-09T08:00:00Z", "Aralık haberi bir"), DEC2))  # sadece yeni satırlar verilse de
    assert list(headline_archive.read(tmp_path)["title"]) == ["Aralık haberi bir", "Aralık haberi iki"]


def test_archive_can_be_extended_with_only_the_manifest_present(tmp_path):
    """GitHub makinesi eski ay dosyalarını indirmez: içerik listesi yeter, eski ayın kaydı listede kalır."""
    headline_archive.add(tmp_path, _rows(NOV, DEC1))
    old = headline_archive.read_manifest(tmp_path)["files"]["haber-olaylari-2026-11.parquet"]
    for path in tmp_path.glob("*.parquet"):
        path.unlink()
    written = headline_archive.add(tmp_path, _rows(NOV, DEC1, DEC2))
    assert written == ["haber-olaylari-2026-12.parquet", headline_archive.MANIFEST]
    manifest = headline_archive.read_manifest(tmp_path)
    assert manifest["files"]["haber-olaylari-2026-11.parquet"] == old and manifest["rows"] == 3
    assert manifest["files"]["haber-olaylari-2026-12.parquet"]["rows"] == 2


def test_a_damaged_file_is_reported_and_not_read(tmp_path):
    headline_archive.add(tmp_path, _rows(NOV, DEC1))
    assert headline_archive.verify(tmp_path) == []
    path = tmp_path / "haber-olaylari-2026-11.parquet"
    path.write_bytes(path.read_bytes()[:-20] + b"x" * 20)
    assert headline_archive.verify(tmp_path) == ["haber-olaylari-2026-11.parquet"]
    with pytest.raises(headline_archive.Corrupt, match="2026-11"):
        headline_archive.read(tmp_path)
    assert len(headline_archive.read(tmp_path, since="2026-12-01")) == 1  # bozuk ay istenmiyorsa açılmaz


def test_date_range_opens_only_the_months_it_needs(tmp_path):
    headline_archive.add(tmp_path, _rows(NOV, DEC1, DEC2))
    assert list(headline_archive.read(tmp_path, since="2026-12-02")["title"]) == ["Aralık haberi iki"]
    assert list(headline_archive.read(tmp_path, until="2026-11-30")["title"]) == ["Kasım haberi"]
    assert headline_archive.read(tmp_path / "yok").empty
    # ay sonunda görülen, ertesi günün tarihini taşıyan başlık önceki ayın dosyasındadır: aralık yine bulur
    ahead = _rows(("2026-10-31T23:30:00Z", "İleri tarihli başlık"))
    ahead["date"] = "2026-11-01"
    headline_archive.add(tmp_path, ahead)
    assert "İleri tarihli başlık" in set(headline_archive.read(tmp_path, since="2026-11-01", until="2026-11-01")["title"])


def test_a_year_of_rows_is_small_and_reads_fast(tmp_path):
    """Bir yıl (test hızı için 15 bin satır; 55 bin satırlık ölçüm arsiv/ILERLEME.md'de): arşiv CSV'nin yarısından küçük; tamamı 2 saniyeden kısa sürede okunur."""
    import time

    import numpy as np

    rng = np.random.default_rng(7)
    words = np.array(["".join(rng.choice(list("abcdefghijklmnoprstuvyz"), rng.integers(3, 10))) for _ in range(5000)])
    count = 15_000
    at = pd.Timestamp("2027-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 365 * 86400, count)), unit="s")
    stamp = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    picks = rng.choice(words, (count, 20))
    frame = pd.DataFrame({
        "seen_utc": stamp, "published_utc": stamp, "date": at.strftime("%Y-%m-%d"),
        "source": rng.choice([f"Kaynak {k}" for k in range(51)], count), "topic": rng.choice(["ekonomi", "siyaset"], count),
        "region": rng.choice(list(headline_log.REGIONS), count), "type": rng.choice([f"tur_{k}:X" for k in range(200)], count),
        "summary": [" ".join(row[:12]) for row in picks], "title": [f"{k} " + " ".join(row[12:]) for k, row in enumerate(picks)],
        "url": [f"https://site.example/2027/{k}/" + "-".join(row[:6]) for k, row in enumerate(picks)],
        "model": "gemini-test", "prompt_version": "1"})
    written = headline_archive.add(tmp_path, frame)
    assert len(written) == 13  # 12 ay + içerik listesi
    manifest = headline_archive.read_manifest(tmp_path)
    size = sum(entry["bytes"] for entry in manifest["files"].values())
    assert size < 0.5 * len(frame.to_csv(index=False).encode("utf-8"))
    assert max(entry["bytes"] for entry in manifest["files"].values()) < 1_500_000  # güncel indirme: tek ay
    started = time.perf_counter()
    back = headline_archive.read(tmp_path)
    assert len(back) == count and time.perf_counter() - started < 2.0


def test_the_app_downloads_the_archive_with_the_data_pack_and_checks_hashes(tmp_path):
    """Programda ayrı indirme kodu yok: `pack_sync.sync` sürümdeki her `*-icerik.json` listesini eşitler."""
    remote, local = tmp_path / "uzak", tmp_path / "yerel"
    headline_archive.add(remote, _rows(NOV, DEC1))
    (remote / pack.MANIFEST).write_text(json.dumps({"version": 1, "files": {}}), encoding="utf-8")
    assert headline_archive.MANIFEST.endswith("-" + pack.MANIFEST)
    calls = []

    def get(url, secret, accept):
        calls.append(url)
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": path.name, "url": f"asset:{path.name}"} for path in remote.iterdir()]}).encode()
        return (remote / url.removeprefix("asset:")).read_bytes()

    state = pack_sync.sync(local, get=get, secret="anahtar", force=True)
    assert not state.get("error") and headline_archive.verify(local) == [] and len(headline_archive.read(local)) == 2
    headline_archive.add(remote, _rows(NOV, DEC1, DEC2))
    calls.clear()
    pack_sync.sync(local, get=get, secret="anahtar", force=True)
    assert "asset:haber-olaylari-2026-12.parquet" in calls and "asset:haber-olaylari-2026-11.parquet" not in calls
    assert len(headline_archive.read(local)) == 3


def test_scheduled_run_writes_the_recent_file_and_the_archive(tmp_path, monkeypatch):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    recent = headline_log.load(tmp_path / headline_log.RECENT_FILE)
    assert len(recent) == 2
    later = NOW + pd.Timedelta(days=headline_log.RECENT_DAYS + 1)
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=later, feeds=FEEDS[:1])
    assert len(headline_log.load(tmp_path / headline_log.FILE)) == 2  # kayıt tam kalır
    assert headline_log.load(tmp_path / headline_log.RECENT_FILE).empty  # son günlerin dosyası küçük kalır
    assert headline_archive.add(tmp_path / "arsiv", headline_log.load(tmp_path / headline_log.FILE))
    assert len(headline_archive.read(tmp_path / "arsiv")) == 2


# ---------- G-786: arşiv bütün başlıkları tutar; `important` önemlileri ayırır ----------


def test_archive_keeps_every_headline_and_can_return_only_the_important_ones(tmp_path):
    rows = _rows(DEC1, DEC2).assign(important=["1", "0"])
    headline_archive.add(tmp_path, rows)
    assert list(headline_archive.read(tmp_path)["important"]) == ["1", "0"]
    assert list(headline_archive.read(tmp_path, important=True)["title"]) == ["Aralık haberi bir"]


def test_month_file_written_before_the_event_column_is_read_with_an_empty_event(tmp_path):
    old = _rows(DEC1).assign(important="1").drop(columns="event")
    path = tmp_path / "haber-olaylari-2026-12.parquet"
    old.to_parquet(path, index=False)  # G-791 biçimi: `event` sütunu yok
    manifest = {"version": 1, "files": {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                                    "content": "eski", "bytes": path.stat().st_size, "rows": 1,
                                                    "first": DEC1[0], "last": DEC1[0]}}}
    (tmp_path / headline_archive.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert list(headline_archive.read(tmp_path)["event"]) == [""]
    headline_archive.add(tmp_path, _rows(DEC2).assign(important="1", event="20261212-olay"))
    assert list(headline_archive.read(tmp_path)["event"]) == ["", "20261212-olay"]


def test_month_file_written_before_the_important_column_is_read_as_important_and_extended(tmp_path):
    old = _rows(DEC1)
    path = tmp_path / "haber-olaylari-2026-12.parquet"
    old.to_parquet(path, index=False)  # G-783 biçimi: `important` sütunu yok
    manifest = {"version": 1, "files": {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                                    "content": "eski", "bytes": path.stat().st_size, "rows": 1,
                                                    "first": DEC1[0], "last": DEC1[0]}}}
    (tmp_path / headline_archive.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert list(headline_archive.read(tmp_path)["important"]) == ["1"]
    headline_archive.add(tmp_path, _rows(DEC2).assign(important="0"))
    frame = headline_archive.read(tmp_path)
    assert list(frame["title"]) == ["Aralık haberi bir", "Aralık haberi iki"] and list(frame["important"]) == ["1", "0"]


def test_scheduled_run_archives_every_headline(tmp_path):
    headline_log.update(tmp_path, Model(), fetch=_fetch, today=NOW, feeds=FEEDS, model="gemini-test")
    headline_archive.add(tmp_path / "arsiv", headline_log.archive_rows(tmp_path))
    frame = headline_archive.read(tmp_path / "arsiv")
    assert len(frame) == 4 and sorted(frame["important"]) == ["0", "0", "1", "1"]
    assert len(headline_archive.read(tmp_path / "arsiv", important=True)) == 2


# ---------- G-791: kayıt yeniden sınıflanınca ve satır çıkarılınca arşiv kaydı izler ----------


def test_complete_rows_replace_the_month_so_reclassified_and_removed_rows_follow_the_log(tmp_path):
    headline_archive.add(tmp_path, _rows(NOV, DEC1, DEC2))
    changed = _rows((DEC1[0], DEC1[1], "siyaset:secim"))  # DEC1 yeniden sınıflandı, DEC2 kayıttan çıkarıldı
    assert headline_archive.add(tmp_path, changed) == []  # varsayılan: üstüne eklenir, ilk görülen satır kalır
    written = headline_archive.add(tmp_path, changed, complete=True)
    assert written == ["haber-olaylari-2026-12.parquet", headline_archive.MANIFEST]  # verilmeyen aya dokunulmaz
    frame = headline_archive.read(tmp_path)
    assert list(frame["title"]) == ["Kasım haberi", "Aralık haberi bir"]
    assert list(frame["type"]) == ["faiz_artis:TRY", "siyaset:secim"]
    assert headline_archive.add(tmp_path, changed, complete=True) == [] and headline_archive.verify(tmp_path) == []


# ---------- G-802: küçülme koruması ve içerik listesindeki tarama durumu ----------


def test_month_is_not_overwritten_with_fewer_rows_unless_allowed(tmp_path):
    headline_archive.add(tmp_path, _rows(NOV, DEC1, DEC2), complete=True)
    before = headline_archive.read_manifest(tmp_path)
    with pytest.raises(headline_archive.Shrunk, match=r"haber-olaylari-2026-12\.parquet: 2 satır yerine 1"):
        headline_archive.add(tmp_path, _rows(("2026-11-21T10:00:00Z", "Yeni Kasım haberi"), NOV, DEC1), complete=True,
                             allow_shrink=0)
    assert headline_archive.read_manifest(tmp_path) == before and headline_archive.verify(tmp_path) == []  # hiçbir ay yazılmadı
    assert len(headline_archive.read(tmp_path)) == 3
    assert headline_archive.add(tmp_path, _rows(NOV, DEC1), complete=True, allow_shrink=1)  # bu çalışmada çıkarılan satır kadar
    assert headline_archive.add(tmp_path, _rows(NOV), complete=True, allow_shrink=0) == []  # verilmeyen ay küçülme değildir
    assert len(headline_archive.read(tmp_path)) == 2


def test_manifest_carries_the_scan_status_to_the_app_and_is_rewritten_only_when_it_changes(tmp_path):
    remote, local = tmp_path / "uzak", tmp_path / "yerel"
    status = {"feeds": [{"code": "bozuk", "title": "Bozuk Kaynak", "status": "hata", "since": "2026-12-12T16:00:00Z",
                         "days": 1, "error": "OSError: HTTP 403", "detail": ""}], "gaps": []}
    assert headline_archive.add(remote, _rows(DEC1), status=status) == ["haber-olaylari-2026-12.parquet", headline_archive.MANIFEST]
    assert headline_archive.read_manifest(remote)["status"] == status
    assert headline_archive.add(remote, _rows(DEC1), status=status) == []
    assert headline_archive.add(remote, _rows(DEC1)) == []  # durum verilmezse listedeki korunur
    assert headline_archive.read_manifest(remote)["status"] == status
    (remote / pack.MANIFEST).write_text(json.dumps({"version": 1, "files": {}}), encoding="utf-8")

    def get(url, secret, accept):
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": path.name, "url": f"asset:{path.name}"} for path in remote.iterdir()]}).encode()
        return (remote / url.removeprefix("asset:")).read_bytes()

    pack_sync.sync(local, get=get, secret="anahtar", force=True)
    assert headline_archive.read_manifest(local)["status"] == status  # program ayrı istek atmadan okur
    healthy = {"feeds": [], "gaps": []}
    assert headline_archive.add(remote, _rows(DEC1), status=healthy, now="2026-12-13 10:00") == [headline_archive.MANIFEST]
    manifest = headline_archive.read_manifest(remote)
    assert manifest["status"] == healthy and manifest["updated"] == "2026-12-13T10:00:00Z" and manifest["rows"] == 1


def test_scheduled_archive_writes_the_scan_status_of_the_log_folder(tmp_path):
    kayit, arsiv = tmp_path / "kayit", tmp_path / "arsiv"
    for hours in range(0, 28, 4):
        headline_log.update(kayit, Model(), fetch=_fetch, today=NOW + pd.Timedelta(hours=hours), feeds=FEEDS)
    assert headline_log.archive(kayit, arsiv)
    status = headline_archive.read_manifest(arsiv)["status"]
    assert [row["code"] for row in status["feeds"]] == ["bozuk"] and status["gaps"][0]["kind"] == "eksik"
    assert len(status["sources"]) == len(FEEDS) and status["runs"][-1]["time"].startswith("2026-12-")  # G-1990
    assert status["runs"][-1]["scanned"] > 0


# --- G-819: önem kuralının alanı. Arşiv, modelin işaretinin (`important`) yanında olayı yazan kuruluş sayısını tutar. ---


def _event_rows():
    rows = _rows(("2026-12-14T08:00:00Z", "Fed faizi artırdı"), ("2026-12-14T09:00:00Z", "Fed raises rates"),
                 ("2026-12-14T10:00:00Z", "Fed kararı açıklandı"), ("2026-12-14T11:00:00Z", "Fed decision day"),
                 ("2026-12-14T12:00:00Z", "Sıradan haber"))
    return rows.assign(source=["Anadolu Ajansı Ekonomi", "BBC World", "Anadolu Ajansı Güncel", "DW News", "BBC World"],
                       event=[*["20261214-fed-karari"] * 4, ""], important=["1", "0", "1", "0", "1"])


def _old_month(tmp_path, rows):
    """Sütun eklenmeden önce yazılmış ay dosyası ve içerik listesi."""
    path = tmp_path / "haber-olaylari-2026-12.parquet"
    rows.to_parquet(path, index=False)
    manifest = {"version": 1, "files": {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                                    "content": "eski", "bytes": path.stat().st_size, "rows": len(rows),
                                                    "first": rows["seen_utc"].min(), "last": rows["seen_utc"].max()}}}
    (tmp_path / headline_archive.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_archive_stores_the_organisation_count_of_the_event_next_to_the_model_mark(tmp_path):
    headline_archive.add(tmp_path, _event_rows(), complete=True)
    frame = headline_archive.read(tmp_path)
    assert list(frame["orgs"]) == ["3", "3", "3", "3", "0"]  # AA'nın iki akışı tek kuruluş; olayı olmayan satırda 0
    assert list(frame["important"]) == ["1", "0", "1", "0", "1"]  # modelin işareti ayrı sütunda, olduğu gibi


def test_event_seen_in_two_months_gets_the_same_count_in_both_month_files(tmp_path):
    rows = _rows(("2026-11-30T22:00:00Z", "Darbe girişimi"), ("2026-12-01T06:00:00Z", "Coup attempt reported"))
    headline_archive.add(tmp_path, rows.assign(source=["Anadolu Ajansı Dünya", "BBC World"], event="20261130-darbe",
                                               important="1"), complete=True)
    assert list(headline_archive.read(tmp_path)["orgs"]) == ["2", "2"]  # sayı ay dosyasına göre değil olaya göre


def test_archive_format_grows_only_by_one_last_column_and_old_columns_keep_their_content(tmp_path):
    headline_archive.add(tmp_path, _event_rows(), complete=True)
    assert headline_archive.COLUMNS == (*headline_log.ALL_COLUMNS, "orgs")
    raw = pd.read_parquet(tmp_path / "haber-olaylari-2026-12.parquet")
    assert list(raw.columns) == list(headline_archive.COLUMNS)
    # eski sürüm program dosyadan sadece bildiği sütunları seçer: hepsi yerinde ve içerikleri aynı
    old = raw[list(headline_log.ALL_COLUMNS)].astype(str).to_dict("records")
    assert old == _event_rows()[list(headline_log.ALL_COLUMNS)].astype(str).to_dict("records")


def test_month_file_written_before_the_organisation_column_is_read_and_the_next_run_fills_it(tmp_path):
    path = _old_month(tmp_path, _event_rows())
    assert set(headline_archive.read(tmp_path)["orgs"]) == {"0"}  # sütundan önce yazılmış dosya: sayı yok
    # sonraki tarama ayı kayıttan yeniden kurar: satırlar aynı olsa da dosya sütunla yeniden yazılır
    assert headline_archive.add(tmp_path, _event_rows(), complete=True) == [path.name, headline_archive.MANIFEST]
    assert list(headline_archive.read(tmp_path)["orgs"]) == ["3", "3", "3", "3", "0"]
