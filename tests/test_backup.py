"""G-186: kullanıcı verisinin tek dosyaya yedeği ve geri yüklenmesi (Ayarlar → Yedekleme).

Yedeğe girenler: kayıtlı stratejiler, kendi göstergeleri, kağıt işlem kaydı, nedensellik deneme kaydı, alarmlar,
çizimler, izleme listeleri, ileri test günlüğü, deneme veritabanı ve arayüz ayarları. Girmeyenler: API anahtarları
(gizli) ve fiyat verisi (yeniden indirilir).
"""

import io
import json
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.web import backup
from vela.web.app import check_own_page

OWN = {"Origin": "http://127.0.0.1:8000"}
EVIL = {"Origin": "http://evil.example"}
BASE = "http://127.0.0.1:8000"
SETTINGS = {"vela.tema": "acik", "vela.saat": '{"zone":"Asia/Tokyo","hour12":false}'}


def env_path(name: str) -> Path:
    return Path(os.environ[name])


def make_database(path: Path, rows: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS deneme (n INTEGER)")
        connection.execute("DELETE FROM deneme")
        connection.executemany("INSERT INTO deneme VALUES (?)", [(n,) for n in range(rows)])
    connection.close()


def database_rows(path: Path) -> int:
    connection = sqlite3.connect(path)
    try:
        return connection.execute("SELECT COUNT(*) FROM deneme").fetchone()[0]
    finally:
        connection.close()


@pytest.fixture
def user_data(tmp_path):
    """Her türden biraz kullanıcı verisi yazar; deneme veritabanının yolunu döndürür."""
    strategies = env_path("VELA_STRATEJI_DIR")
    strategies.mkdir(parents=True, exist_ok=True)
    (strategies / "ortalama.py").write_text("# strateji A\n", encoding="utf-8")
    (strategies / "kart.json").write_text('{"ad": "kart"}', encoding="utf-8")
    indicators = env_path("VELA_GOSTERGE_DIR")
    indicators.mkdir(parents=True, exist_ok=True)
    (indicators / "benim.py").write_text("# gösterge\n", encoding="utf-8")
    paper = env_path("VELA_KAGIT_DIR")
    paper.mkdir(parents=True, exist_ok=True)
    (paper / "takipler.json").write_text('{"takipler": [1]}', encoding="utf-8")
    (paper / "takipler.json.kilit").write_text("", encoding="utf-8")  # kilit dosyası yedeğe girmez
    causal = env_path("VELA_NEDENSELLIK_DIR")
    causal.mkdir(parents=True, exist_ok=True)
    (causal / "denemeler.jsonl").write_text('{"n": 1}\n', encoding="utf-8")
    env_path("VELA_ALARM_DOSYASI").write_text('{"alarmlar": [1]}', encoding="utf-8")
    env_path("VELA_CIZIM_DOSYASI").write_text('{"THYAO.IS": []}', encoding="utf-8")
    env_path("VELA_IZLEME_DOSYASI").write_text('{"Benim": ["THYAO.IS"]}', encoding="utf-8")
    env_path("VELA_BLOK_NOT_DOSYASI").write_text('{"PLD": [{"day": "2024-04-17"}]}', encoding="utf-8")
    env_path("VELA_TAHMIN_DOSYASI").write_text("{}\n", encoding="utf-8")
    journal = env_path("VELA_ILERI_DOSYASI")
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("tarih,deger\n2026-12-01,1\n", encoding="utf-8")
    keys = env_path("VELA_ANAHTAR_DOSYASI")
    keys.write_text("GEMINI_API_KEY=gizli\n", encoding="utf-8")
    database = tmp_path / "sonuclar.sqlite"
    make_database(database, 3)
    return database


def test_backup_folder_follows_the_setting():
    assert backup.backup_dir() == env_path("VELA_YEDEK_DIR")


def test_backup_contains_user_data_settings_and_manifest_but_no_keys_or_lock_files(user_data):
    path = backup.create_backup(SETTINGS, results_db=user_data)
    assert path.parent == backup.backup_dir() and path.name.startswith("vela-yedek-") and path.suffix == ".zip"
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json"))
        settings = json.loads(archive.read("ayarlar.json"))
    assert {"veri/stratejiler/ortalama.py", "veri/stratejiler/kart.json", "veri/gostergeler/benim.py",
            "veri/kagit/takipler.json", "veri/nedensellik/denemeler.jsonl", "veri/alarmlar.json",
            "veri/cizimler.json", "veri/izleme_listeleri.json", "veri/blok_notlari.json", "veri/ileri/gunluk.csv",
            "veri/sonuclar.sqlite"} <= names
    assert "veri/nedensellik-tahminleri.jsonl" in names  # G-2149
    assert not any(name.endswith(".kilit") for name in names)
    assert not any("anahtar" in name for name in names)  # API anahtarı yedeğe girmez
    assert settings == SETTINGS
    assert manifest["uygulama"] == "Vela" and manifest["bicim"] == backup.FORMAT
    assert manifest["icerik"]["stratejiler"] == 2 and manifest["icerik"]["sonuclar.sqlite"] == 1


def test_only_vela_text_settings_are_kept(user_data):
    path = backup.create_backup({"vela.tema": "acik", "baska.site": "x", "vela.sayi": 5}, results_db=user_data)
    with zipfile.ZipFile(path) as archive:
        assert json.loads(archive.read("ayarlar.json")) == {"vela.tema": "acik"}


def test_backup_works_with_no_user_data(tmp_path):
    path = backup.create_backup({}, results_db=tmp_path / "yok.sqlite")
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert manifest["icerik"]["stratejiler"] == 0 and "sonuclar.sqlite" not in manifest["icerik"]


def test_restore_brings_back_everything_and_removes_later_additions(user_data):
    path = backup.create_backup(SETTINGS, results_db=user_data)
    strategies = env_path("VELA_STRATEJI_DIR")
    # Yedekten sonra değişiklikler: biri silindi, biri eklendi, alarm değişti, veritabanı büyüdü
    (strategies / "ortalama.py").unlink()
    (strategies / "sonradan.py").write_text("# yeni\n", encoding="utf-8")
    env_path("VELA_ALARM_DOSYASI").write_text('{"alarmlar": []}', encoding="utf-8")
    make_database(user_data, 10)
    answer = backup.restore_backup(path.name, results_db=user_data, current_settings={"vela.tema": "koyu"})
    assert sorted(p.name for p in strategies.iterdir()) == ["kart.json", "ortalama.py"]
    assert env_path("VELA_ALARM_DOSYASI").read_text(encoding="utf-8") == '{"alarmlar": [1]}'
    assert database_rows(user_data) == 3
    assert answer["ayarlar"] == SETTINGS
    assert answer["icerik"]["stratejiler"] == 2


def test_restore_first_saves_the_current_state(user_data):
    path = backup.create_backup(SETTINGS, results_db=user_data)
    (env_path("VELA_STRATEJI_DIR") / "sonradan.py").write_text("# yeni\n", encoding="utf-8")
    answer = backup.restore_backup(path.name, results_db=user_data, current_settings={"vela.tema": "koyu"})
    before = backup.backup_dir() / answer["onceki"]
    assert before.is_file() and "geri-yukleme-oncesi" in before.name
    with zipfile.ZipFile(before) as archive:
        assert "veri/stratejiler/sonradan.py" in archive.namelist()
        assert json.loads(archive.read("ayarlar.json")) == {"vela.tema": "koyu"}


def test_restore_keeps_items_that_are_not_in_the_backup(user_data, tmp_path):
    # Eski sürümün yedeğinde olmayan bir parça (ör. çizimler) olduğu gibi kalır
    path = backup.backup_dir() / "eski.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"uygulama": "Vela", "bicim": 1, "icerik": {"alarmlar.json": 1}}))
        archive.writestr("veri/alarmlar.json", '{"alarmlar": [9]}')
    backup.restore_backup("eski.zip", results_db=user_data, current_settings={})
    assert env_path("VELA_ALARM_DOSYASI").read_text(encoding="utf-8") == '{"alarmlar": [9]}'
    assert env_path("VELA_CIZIM_DOSYASI").read_text(encoding="utf-8") == '{"THYAO.IS": []}'
    assert (env_path("VELA_STRATEJI_DIR") / "ortalama.py").is_file()


def bad_zip(name: str, entries: dict[str, str], manifest: dict | None) -> str:
    path = backup.backup_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        if manifest is not None:
            archive.writestr("manifest.json", json.dumps(manifest))
        for entry, text in entries.items():
            archive.writestr(entry, text)
    return name


GOOD = {"uygulama": "Vela", "bicim": 1, "icerik": {}}


@pytest.mark.parametrize("name, entries, manifest", [
    ("manifestsiz.zip", {"veri/alarmlar.json": "{}"}, None),
    ("baska.zip", {}, {"uygulama": "Baska", "bicim": 1, "icerik": {}}),
    ("yeni-bicim.zip", {}, {"uygulama": "Vela", "bicim": 99, "icerik": {}}),
    ("kacis.zip", {"veri/stratejiler/../../kotu.py": "x"}, GOOD),
    ("mutlak.zip", {"/etc/kotu": "x"}, GOOD),
    ("bilinmeyen.zip", {"veri/anahtarlar.env": "x"}, GOOD),
])
def test_invalid_backups_are_refused_and_nothing_changes(user_data, name, entries, manifest):
    bad_zip(name, entries, manifest)
    with pytest.raises(backup.BackupError):
        backup.restore_backup(name, results_db=user_data, current_settings={})
    assert (env_path("VELA_STRATEJI_DIR") / "ortalama.py").is_file()
    assert not (env_path("VELA_STRATEJI_DIR").parent / "kotu.py").exists()


def test_not_a_zip_and_unknown_name_are_refused(user_data):
    (backup.backup_dir()).mkdir(parents=True, exist_ok=True)
    (backup.backup_dir() / "bozuk.zip").write_bytes(b"zip degil")
    with pytest.raises(backup.BackupError):
        backup.restore_backup("bozuk.zip", results_db=user_data, current_settings={})
    for name in ("yok.zip", "../disari.zip", "alt/klasor.zip"):
        with pytest.raises(backup.BackupError):
            backup.restore_backup(name, results_db=user_data, current_settings={})


def test_list_backups_newest_first(user_data):
    first = backup.create_backup({}, results_db=user_data)
    os.utime(first, (1_000_000_000, 1_000_000_000))
    second = backup.create_backup({}, results_db=user_data, suffix="-ikinci")
    listing = backup.list_backups()
    assert [item["ad"] for item in listing] == [second.name, first.name]
    assert listing[0]["boyut"] > 0 and listing[0]["zaman"] > listing[1]["zaman"]


def small_app(results_db, **options) -> FastAPI:
    app = FastAPI()
    backup.register_backup_routes(app, check_own_page=check_own_page, results_db=str(results_db), **options)
    return app


def test_api_create_list_restore_upload_and_open_folder(user_data):
    opened = []
    client = TestClient(small_app(user_data, opener=opened.append), base_url=BASE)
    assert client.post("/api/yedek", json={"ayarlar": SETTINGS}, headers=EVIL).status_code == 403
    created = client.post("/api/yedek", json={"ayarlar": SETTINGS}, headers=OWN)
    assert created.status_code == 200
    name = created.json()["ad"]
    listing = client.get("/api/yedek").json()
    assert listing["klasor"] == str(backup.backup_dir().resolve()) and listing["yedekler"][0]["ad"] == name

    (env_path("VELA_STRATEJI_DIR") / "ortalama.py").unlink()
    body = {"ad": name, "ayarlar": {"vela.tema": "koyu"}}
    assert client.post("/api/yedek/geri-yukle", json=body, headers=EVIL).status_code == 403
    restored = client.post("/api/yedek/geri-yukle", json=body, headers=OWN)
    assert restored.status_code == 200 and restored.json()["ayarlar"] == SETTINGS
    assert (env_path("VELA_STRATEJI_DIR") / "ortalama.py").is_file()
    assert client.post("/api/yedek/geri-yukle", json={"ad": "yok.zip"}, headers=OWN).status_code == 400

    data = (backup.backup_dir() / name).read_bytes()
    assert client.post("/api/yedek/yukle?ad=baska-pc.zip", content=data, headers=EVIL).status_code == 403
    uploaded = client.post("/api/yedek/yukle?ad=baska-pc.zip", content=data, headers=OWN)
    assert uploaded.status_code == 200 and uploaded.json()["ad"].endswith(".zip")
    assert (backup.backup_dir() / uploaded.json()["ad"]).read_bytes() == data
    refused = client.post("/api/yedek/yukle?ad=x.zip", content=b"zip degil", headers=OWN)
    assert refused.status_code == 400
    assert len(client.get("/api/yedek").json()["yedekler"]) == 3  # al, öncesi, yüklenen; bozuk kaydedilmez

    assert client.post("/api/yedek/klasor", headers=OWN).status_code == 200
    assert opened == [backup.backup_dir().resolve()]


def test_app_registers_backup_routes():
    from vela.web.app import create_app

    client = TestClient(create_app(source=lambda *a: None), base_url=BASE)
    assert client.get("/api/yedek").status_code == 200


def test_corrupt_current_database_does_not_block_backup_or_restore(user_data):
    good = backup.create_backup(SETTINGS, results_db=user_data)
    user_data.write_bytes(b"bozuk veritabani" * 100)  # disk hatası: dosya artık SQLite değil
    broken = backup.create_backup({}, results_db=user_data)
    with zipfile.ZipFile(broken) as archive:
        assert archive.read("veri/sonuclar.sqlite") == user_data.read_bytes()  # olduğu gibi saklandı
        assert json.loads(archive.read("manifest.json"))["uyarilar"]
    backup.restore_backup(good.name, results_db=user_data, current_settings={})
    assert database_rows(user_data) == 3


def test_backup_with_broken_database_is_refused_before_anything_changes(user_data):
    name = bad_zip("bozuk-db.zip", {"veri/stratejiler/x.py": "# x", "veri/sonuclar.sqlite": "sqlite degil"},
                   {"uygulama": "Vela", "bicim": 1, "icerik": {"stratejiler": 1, "sonuclar.sqlite": 1}})
    with pytest.raises(backup.BackupError, match="bozuk"):
        backup.restore_backup(name, results_db=user_data, current_settings={})
    assert sorted(p.name for p in env_path("VELA_STRATEJI_DIR").iterdir()) == ["kart.json", "ortalama.py"]


def test_half_finished_restore_names_the_saved_previous_state(user_data, monkeypatch):
    path = backup.create_backup(SETTINGS, results_db=user_data)

    def locked(*args):
        raise PermissionError("dosya başka programda açık")
    monkeypatch.setattr(backup, "_replace_folder", locked)
    with pytest.raises(backup.BackupError, match="geri-yukleme-oncesi") as error:
        backup.restore_backup(path.name, results_db=user_data, current_settings={})
    assert "yarım kaldı" in str(error.value)


def test_too_big_upload_is_refused_by_its_declared_size(user_data, monkeypatch):
    monkeypatch.setattr(backup, "MAX_UPLOAD_BYTES", 10)
    client = TestClient(small_app(user_data), base_url=BASE)
    assert client.post("/api/yedek/yukle?ad=b.zip", content=b"x" * 100, headers=OWN).status_code == 400


def test_backup_bigger_than_the_upload_limit_can_be_restored(user_data, monkeypatch):
    """G-1397: programın kendi yedeği ne kadar büyük olursa olsun geri yüklenir; veritabanı belleğe alınmaz."""
    path = backup.create_backup(SETTINGS, results_db=user_data)
    monkeypatch.setattr(backup, "MAX_TOTAL_BYTES", 100)
    monkeypatch.setattr(backup, "MAX_ENTRIES", 1)
    read = zipfile.ZipFile.read

    def small_only(archive, name, pwd=None):
        assert "sonuclar.sqlite" not in str(name)
        return read(archive, name, pwd)

    monkeypatch.setattr(zipfile.ZipFile, "read", small_only)
    make_database(user_data, 7)
    backup.restore_backup(path.name, results_db=user_data, current_settings={})
    assert database_rows(user_data) == 3


def test_big_uploaded_backup_is_accepted_but_a_zip_bomb_is_not(user_data, monkeypatch):
    data = backup.create_backup(SETTINGS, results_db=user_data).read_bytes()
    monkeypatch.setattr(backup, "MAX_TOTAL_BYTES", 100)
    assert backup.save_upload(data, "baska-pc.zip").is_file()
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("veri/stratejiler/x.py", "0" * 5_000_000)
        archive.writestr("manifest.json", json.dumps({"uygulama": "Vela", "bicim": 1, "icerik": {"stratejiler": 1}}))
    with pytest.raises(backup.BackupError, match="çok büyük"):
        backup.save_upload(bomb.getvalue(), "bomba.zip")


def test_restore_that_does_not_fit_on_the_disk_changes_nothing(user_data, monkeypatch):
    path = backup.create_backup(SETTINGS, results_db=user_data)
    make_database(user_data, 7)
    full = backup.shutil.disk_usage(path.parent)._replace(free=1000)
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda folder: full)
    with pytest.raises(backup.BackupError, match="boş yer yok"):
        backup.restore_backup(path.name, results_db=user_data, current_settings={})
    assert database_rows(user_data) == 7
