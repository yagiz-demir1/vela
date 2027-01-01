"""G-1270…G-1273: program sessizce eski sürümde kalmaz, inen dosyalar birikmez, hazır veri beklenir.

23.12: Yağız'ın arkadaşının programı eski kaldı ve nedenini hiçbir ekran söylemedi. Ağa çıkılmaz.
"""

import json
import os
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from vela.data import pack, pack_sync
from vela.web import masaustu, version
from vela.web import masaustu_guncelle as mg
from vela.web.app import create_app

NOTE = {"tag": "v2026.12.24-abc1234", "built_at": "2026-12-24T09:00:00+00:00", "size": 5, "sha256": "AB" * 32}


def only_note(url):
    """GitHub'ın API'si kapalı (saatlik istek sınırı); sürümün yanındaki `surum.json` okunur."""
    if url == mg.RELEASES_URL:
        raise OSError("HTTP Error 403: rate limit exceeded")
    assert url == mg.VERSION_URL
    return NOTE


# --- G-1270: sürüm denetimi ve nedeni


def test_version_note_is_used_when_the_github_api_refuses():
    found = mg.check_for_update("v2026.12.20-1111111", only_note, "2026-12-20T09:00:00+00:00")
    assert found == {"tag": NOTE["tag"], "size": 5, "sha256": "ab" * 32,
                     "url": "https://github.com/yagiz-demir1/vela/releases/download/v2026.12.24-abc1234/Velmast.exe"}
    assert mg.check_for_update(NOTE["tag"], only_note) is None  # zaten güncel
    assert mg.check_for_update("v2026.12.25-2222222", only_note, "2026-12-25T09:00:00+00:00") is None  # eskiye dönülmez


@pytest.mark.parametrize("note", [{}, {**NOTE, "tag": "../../baska/depo"}, {**NOTE, "size": "x"}, []])
def test_broken_version_note_is_not_an_update(note):
    def fetch(url):
        if url == mg.RELEASES_URL:
            raise OSError("403")
        return note
    assert mg.check_for_update("v1", fetch) is None


def test_release_publishes_the_version_note():
    root = Path(__file__).parents[1]
    workflow = (root / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert "dist\\surum.json" in workflow.split("gh release create", 1)[1]
    note = workflow.split("Sürüm notu", 1)[1].split("Sürümü yayımla", 1)[0]
    assert all(f'"{word}":' in note for word in NOTE)
    assert mg.VERSION_URL.endswith("/releases/latest/download/surum.json")


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    bundle = tmp_path / "_MEI1"
    bundle.mkdir()
    (bundle / "surum.json").write_text(json.dumps({"sha": "1111111", "tag": "v1", "date": "2026-12-20",
                                                   "built_at": "2026-12-20T09:00:00+00:00"}), encoding="utf-8")
    monkeypatch.setattr(version, "bundle_root", lambda: bundle)
    monkeypatch.chdir(tmp_path)  # program veri klasöründe çalışır (`prepare_environment`)
    return bundle


def test_failed_update_is_explained_in_the_program(tmp_path, monkeypatch, packaged):
    exe = tmp_path / "Velmast.exe"
    exe.write_bytes(b"eski")

    def blocked(url, dest, progress):
        raise PermissionError("Erişim engellendi")
    monkeypatch.setattr(masaustu, "fetch_json", only_note)
    monkeypatch.setattr(masaustu, "download", blocked)
    said = []
    result = masaustu.get_ready(tmp_path, packaged, exe, "", 0, True, {}, said.append, True)
    assert result == "hazir" and exe.read_bytes() == b"eski"
    answer = version.update_status(only_note)
    assert answer["durum"] == "yeni" and "Erişim engellendi" in answer["neden"]
    assert answer["indir"].endswith("/releases/latest/download/Velmast.exe")
    # Daha yeni bir sürüm çıktıysa eski neden gösterilmez: o henüz denenmedi.
    newer = version.update_status(lambda url: {**NOTE, "tag": "v2026.12.25-3333333", "tag_name": None} if url == mg.VERSION_URL
                                  else only_note(url))
    assert newer == {"durum": "yeni", "surum": "v2026.12.25-3333333"}


def test_download_shows_how_far_it_is(tmp_path):
    said = []
    fake = lambda url, dest, progress: [progress(part) for part in (1_000_000, 34_000_000, 34_100_000, 68_000_000)]  # noqa: E731
    mg.with_percent(fake, 68_000_000, "v2", said.append)("u", tmp_path / "x")
    assert [re.search(r"%(\d+)", text)[1] for text in said] == ["1", "50", "100"]  # aynı yüzde bir kez yazılır


# --- G-1271: eski kopya yeniyi ezmez, eski sunucuya bağlanılmaz


def test_older_download_does_not_replace_the_newer_installed_program(tmp_path):
    target = tmp_path / "Programs" / "Velmast.exe"
    target.parent.mkdir()
    target.write_bytes(b"yeni kurulu")
    mg.remember_installed(target, target, "2026-12-23T09:00:00+00:00")
    downloaded = tmp_path / "Velmast (1).exe"
    downloaded.write_bytes(b"eski")
    assert mg.newer_installed(target, "2026-12-20T09:00:00+00:00") is True
    assert mg.newer_installed(target, "2026-12-23T09:00:00+00:00") is False  # aynı sürüm: onarım için yine kopyalanır
    assert mg.newer_installed(target, "2026-12-24T09:00:00+00:00") is False
    assert mg.newer_installed(target, None) is False  # bilinmiyorsa eski davranış
    target.write_bytes(b"baska bir program")  # nottan sonra değişmiş: not geçersiz
    assert mg.newer_installed(target, "2026-12-20T09:00:00+00:00") is False


def test_only_the_installed_program_writes_the_note(tmp_path):
    target = tmp_path / "Programs" / "Velmast.exe"
    target.parent.mkdir()
    target.write_bytes(b"x")
    other = tmp_path / "Velmast.exe"
    other.write_bytes(b"x")
    mg.remember_installed(other, target, "2026-12-23T09:00:00+00:00")
    assert [p.name for p in target.parent.iterdir()] == ["Velmast.exe"]


def test_new_program_does_not_show_the_page_of_an_older_running_copy():
    own = {"sha": "2222222", "built_at": "2026-12-23T09:00:00+00:00", "source": "exe"}
    older = {"sha": "1111111", "built_at": "2026-12-20T09:00:00+00:00", "source": "exe"}
    assert masaustu.serves_older(older, own) is True
    assert masaustu.serves_older({"sha": "1111111", "date": "2026-12-20", "source": "exe"}, own) is True  # eski sürüm anı bilmez
    assert masaustu.serves_older(own, own) is False
    assert masaustu.serves_older(own, older) is False  # yeni kopya açık: ona bağlanılır
    assert masaustu.serves_older(older, {"sha": "2222222", "built_at": None, "source": "git"}) is False
    assert masaustu.serves_older({}, own) is False  # cevap okunamadı: eski davranış


def test_older_running_copy_is_not_joined(tmp_path, monkeypatch):
    app = create_app(store_root=tmp_path / "depo")
    port = next(p for p in range(8500, 8600) if masaustu.is_free(p))
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host=masaustu.HOST, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    monkeypatch.setattr("vela.web.app.installed_version", lambda: {"sha": "1111111", "date": None, "source": "exe"})
    # Programın port araması bir saniyede cevap bekler; yüklü test makinesinde sunucu daha geç cevap verebiliyor
    local = masaustu._LOCAL
    monkeypatch.setattr(masaustu, "_LOCAL", SimpleNamespace(open=lambda url, timeout: local.open(url, timeout=30)))
    thread.start()
    assert masaustu.wait_until_up(f"http://{masaustu.HOST}:{port}/api/symbols", timeout=30)
    older: list[int] = []
    own = {"sha": "2222222", "built_at": "2026-12-23T09:00:00+00:00", "source": "exe"}
    assert masaustu.can_join(port, own, older) is False and older == [port]
    assert masaustu.can_join(port, None, older) is True  # kaynak koddan çalışan eskisi gibi bağlanır
    server.should_exit = True
    thread.join(15)
    assert masaustu.can_join(port, own, []) is False


def test_new_program_waits_until_the_older_copy_is_closed():
    said, answers = [], iter([False, False, True])
    masaustu.wait_for_older([8000], said.append, gone=lambda port: next(answers), wait=lambda seconds: None)
    assert len(said) == 2 and "eski sürümü hâlâ açık" in said[0]
    said.clear()
    masaustu.wait_for_older([8000], said.append, gone=lambda port: False, wait=lambda seconds: None, seconds=5)
    assert len(said) == 5  # kapanmayan kopya programı sonsuza dek durdurmaz
    masaustu.wait_for_older([], pytest.fail)


def test_version_answer_tells_when_it_was_built(tmp_path, packaged):
    answer = TestClient(create_app(store_root=tmp_path / "depo")).get("/api/surum").json()
    assert answer["built_at"] == "2026-12-20T09:00:00+00:00"


# --- G-1272: birikme


def test_update_works_while_the_previous_old_file_is_still_open(tmp_path, monkeypatch):
    exe = tmp_path / "Velmast.exe"
    exe.write_bytes(b"ikinci")
    locked = tmp_path / "Velmast.eski.exe"
    locked.write_bytes(b"birinci")
    real = Path.unlink
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(PermissionError("açık"))
                        if self == locked else real(self, missing_ok))
    mg.apply_update(exe, {"url": "u", "size": 5, "tag": "v3"}, lambda url, dest: dest.write_bytes(b"yeni!"))
    assert exe.read_bytes() == b"yeni!"
    monkeypatch.setattr(Path, "unlink", real)
    (tmp_path / "Velmast.yeni.exe").write_bytes(b"yarim")  # indirirken kapatılmış
    mg.cleanup_old(exe)
    assert [p.name for p in tmp_path.glob("*.exe")] == ["Velmast.exe"]


def unpacked(folder: Path, name: str, days: float, ours: bool = True) -> Path:
    root = folder / name
    (root / "vela" / "web" / "static").mkdir(parents=True)
    (root / "python312.dll").write_bytes(b"dll")
    if ours:
        (root / "surum.json").write_text("{}", encoding="utf-8")
    stamp = time.time() - days * 86400
    os.utime(root, (stamp, stamp))
    return root


def test_folders_left_by_killed_copies_are_removed(tmp_path, monkeypatch):
    left = unpacked(tmp_path, "_MEI1", 3)
    current = unpacked(tmp_path, "_MEI2", 3)
    fresh = unpacked(tmp_path, "_MEI3", 0)  # şu an kapanan ya da açılan kopya olabilir
    foreign = unpacked(tmp_path, "_MEI4", 3, ours=False)  # başka bir programın klasörü
    running = unpacked(tmp_path, "_MEI5", 3)
    half = tmp_path / (mg.LEFT_PREFIX + "_MEI6")  # silme yarıda kalmış: işaret dosyaları gitmiş
    half.mkdir()
    (half / "kalan.bin").write_bytes(b"x")
    real = Path.unlink
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(PermissionError("açık"))
                        if self.parent == running else real(self, missing_ok))
    assert mg.remove_left_folders(current) == 1
    assert not left.exists() and not half.exists() and not list(tmp_path.glob(mg.LEFT_PREFIX + '*'))
    assert all(root.is_dir() and (root / "python312.dll").is_file() for root in (current, fresh, foreign, running))
    assert mg.remove_left_folders(None) == 0


# --- sayfa dosyaları: yeni sürüm açılınca eski sürümün sayfası gösterilmesin


def test_page_files_are_always_checked_for_a_newer_version(tmp_path):
    client = TestClient(create_app(store_root=tmp_path / "depo"))
    for path in ("/", "/static/js/app.js", "/static/css/app.css"):
        assert client.get(path).headers["cache-control"] == "no-cache", path
    tag = client.get("/static/js/app.js").headers["etag"]
    same = client.get("/static/js/app.js", headers={"If-None-Match": tag})
    assert same.status_code == 304 and same.headers["cache-control"] == "no-cache"


# --- G-1273: ilk paket inerken yüzlerce hisse Yahoo'dan istenmez


def test_first_download_is_reported_until_everything_is_in(tmp_path, monkeypatch):
    """Fiyat listesi mali tablolardan önce yazılır: liste var diye iniş bitmiş sayılmaz (piyasa değeri boş kalırdı)."""
    folder = tmp_path / "paket"
    folder.mkdir()
    (folder / pack.MANIFEST).write_bytes(b"x" * 10)
    assert pack_sync.first_sync_bytes(folder) is None  # inen bir şey yok
    with pack_sync._SYNC_LOCK:
        assert pack_sync.first_sync_bytes(folder) == 10
        assert pack_sync.first_sync_bytes(tmp_path / "yok") == 0
        (folder / pack_sync.STATE_FILE).write_text('{"checked": "2026-12-23T10:00:00"}', encoding="utf-8")
        assert pack_sync.first_sync_bytes(folder) is None  # sonraki günlük eşitlemeler ekranı bekletmez
