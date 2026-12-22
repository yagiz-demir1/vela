"""Adiutorius.exe uygulaması (06.12, Yağız): her açılışta güncelleme, kendini kurma ve eski kurulumdan veri taşıma.

Ağa çıkılmaz: GitHub'ın cevabı ve indirme sahte fonksiyonlarla verilir.
"""

import hashlib
import json
from pathlib import Path

import pytest

from vela.web import masaustu_guncelle as mg

RELEASE = {"tag_name": "v2026.12.07-abc1234", "assets": [
    {"name": "BENIOKU.txt", "browser_download_url": "https://x/BENIOKU.txt", "size": 10},
    {"name": "Adiutorius.exe", "browser_download_url": "https://x/Adiutorius.exe", "size": 5}]}


def test_bundle_version_is_read_from_the_packaged_file(tmp_path):
    assert mg.bundle_version(None) is None and mg.bundle_version(tmp_path) is None
    (tmp_path / "surum.json").write_text(json.dumps({"tag": "v2026.12.06-1111111", "sha": "1111111"}), encoding="utf-8")
    assert mg.bundle_version(tmp_path) == "v2026.12.06-1111111"


def test_update_is_offered_only_for_a_different_published_exe():
    fetch = lambda url: RELEASE  # noqa: E731
    found = mg.check_for_update("v2026.12.06-1111111", fetch)
    assert found == {"tag": "v2026.12.07-abc1234", "url": "https://x/Adiutorius.exe", "size": 5}
    assert mg.check_for_update("v2026.12.07-abc1234", fetch) is None  # zaten güncel
    assert mg.check_for_update(None, fetch) is None  # kaynak koddan çalışıyor: sürüm yok
    assert mg.check_for_update("v1", lambda url: {"tag_name": "v2", "assets": []}) is None  # exe yok

    def offline(url):
        raise OSError("internet yok")
    assert mg.check_for_update("v1", offline) is None  # internetsiz: mevcut sürümle devam
    assert mg.RELEASES_URL == "https://api.github.com/repos/yagiz-demir1/vela/releases/latest"


def test_apply_update_swaps_the_running_exe_and_keeps_the_old_one_until_next_start(tmp_path):
    exe = tmp_path / "Adiutorius.exe"
    exe.write_bytes(b"eski")

    def download(url, dest):
        dest.write_bytes(b"yeni!")
    assert mg.apply_update(exe, {"url": "u", "size": 5, "tag": "v2"}, download) == exe
    assert exe.read_bytes() == b"yeni!"
    assert (tmp_path / "Adiutorius.eski.exe").read_bytes() == b"eski"  # çalışan dosya silinemez, adı değişir
    mg.cleanup_old(exe)
    assert not (tmp_path / "Adiutorius.eski.exe").exists()
    mg.cleanup_old(exe)  # yoksa sessiz


def test_broken_download_leaves_the_current_exe_untouched(tmp_path):
    folder = tmp_path / "program"
    folder.mkdir()
    exe = folder / "Adiutorius.exe"
    exe.write_bytes(b"eski")
    with pytest.raises(ValueError, match="eksik"):
        mg.apply_update(exe, {"url": "u", "size": 99, "tag": "v2"}, lambda url, dest: dest.write_bytes(b"yarim"))
    assert exe.read_bytes() == b"eski" and sorted(p.name for p in folder.iterdir()) == ["Adiutorius.exe"]


def test_exe_installs_itself_under_local_programs(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path / "LA")}
    target = mg.install_target(env)
    assert target == tmp_path / "LA" / "Programs" / "Adiutorius" / "Adiutorius.exe"
    downloaded = tmp_path / "Downloads" / "Adiutorius.exe"
    downloaded.parent.mkdir()
    downloaded.write_bytes(b"program")
    assert mg.install_self(downloaded, target) is True
    assert target.read_bytes() == b"program"
    assert mg.install_self(target, target) is False  # zaten yerinde


def test_shortcut_command_creates_desktop_and_start_menu_shortcuts():
    command = mg.shortcut_command(Path(r"C:\LA\Programs\Adiutorius\Adiutorius.exe"))
    assert command[:3] == ["powershell", "-NoProfile", "-Command"]
    script = command[3]
    assert "Desktop" in script and "Programs" in script and "Adiutorius.lnk" in script
    assert r"C:\LA\Programs\Adiutorius\Adiutorius.exe" in script


def make_source(root: Path) -> Path:
    (root / "veri" / "stratejiler").mkdir(parents=True)
    (root / "kur.bat").write_text("x", encoding="ascii")
    (root / "veri" / "izleme_listeleri.json").write_text('{"Benim": ["AAPL"]}', encoding="utf-8")
    (root / "veri" / "cizimler.json").write_text("{}", encoding="utf-8")
    (root / "veri" / "stratejiler" / "a.json").write_text("{}", encoding="utf-8")
    (root / "anahtarlar.env").write_text("GEMINI_API_KEY=x", encoding="utf-8")
    return root


def test_user_data_is_copied_once_from_the_old_source_install(tmp_path):
    source = make_source(tmp_path / "Projeler" / "strateji-lab")
    data = tmp_path / "Adiutorius"
    data.mkdir()
    (data / "kaynak_klasoru.txt").write_text(str(source), encoding="utf-8")
    copied = mg.migrate_data(data, mg.source_candidates(data, home=tmp_path / "bos"))
    assert sorted(copied) == ["anahtarlar.env", "veri/cizimler.json", "veri/izleme_listeleri.json",
                              "veri/stratejiler/a.json"]
    assert (data / "veri" / "izleme_listeleri.json").read_text(encoding="utf-8") == '{"Benim": ["AAPL"]}'
    (source / "veri" / "izleme_listeleri.json").write_text("{}", encoding="utf-8")
    assert mg.migrate_data(data, [source]) == []  # bir kez: sonra exe'deki veri esas
    assert (data / "veri" / "izleme_listeleri.json").read_text(encoding="utf-8") == '{"Benim": ["AAPL"]}'


def test_existing_exe_data_is_never_overwritten_and_known_folders_are_searched(tmp_path):
    home = tmp_path / "ev"
    source = make_source(home / "Projeler" / "strateji-lab")
    data = tmp_path / "Adiutorius"
    (data / "veri").mkdir(parents=True)
    (data / "veri" / "izleme_listeleri.json").write_text("exe", encoding="utf-8")
    assert source in mg.source_candidates(data, home=home)
    copied = mg.migrate_data(data, mg.source_candidates(data, home=home))
    assert "veri/izleme_listeleri.json" not in copied
    assert (data / "veri" / "izleme_listeleri.json").read_text(encoding="utf-8") == "exe"
    assert mg.migrate_data(tmp_path / "yeni", [tmp_path / "olmayan"]) == []


def test_loading_screen_shows_the_logo_and_a_status_line():
    html = mg.loading_html()
    assert "<svg" in html and 'id="durum"' in html and "Adiutorius" in html


def test_packaged_program_reports_its_own_version(tmp_path, monkeypatch):
    from vela.web import version

    (tmp_path / "surum.json").write_text(json.dumps({"tag": "v2026.12.07-abc1234", "sha": "abc1234def",
                                                     "date": "2026-12-07"}), encoding="utf-8")
    monkeypatch.setattr(version, "bundle_root", lambda: tmp_path)
    assert version.installed_version(tmp_path / "yok") == {"sha": "abc1234", "date": "2026-12-07", "source": "exe"}


def test_an_older_published_release_is_not_an_update(tmp_path):
    """06.12 hatası: yeni derlenen program GitHub'daki bir önceki sürümü "yeni" sanıp kendini ona indirdi."""
    release = {**RELEASE, "published_at": "2026-12-06T22:05:42Z"}
    fetch = lambda url: release  # noqa: E731
    newer_build = "2026-12-06T22:31:00+00:00"   # bu program yayımlanan sürümden SONRA derlendi
    older_build = "2026-12-06T21:00:00+00:00"
    assert mg.check_for_update("v2026.12.06-bbc455a", fetch, newer_build) is None
    assert mg.check_for_update("v2026.12.06-1111111", fetch, older_build)["tag"] == "v2026.12.07-abc1234"
    # Derleme anı bilinmiyorsa (eski program) ya da okunamıyorsa etiket farkı yeter: güncelleme yapılır.
    assert mg.check_for_update("v2026.12.06-1111111", fetch, None) is not None
    assert mg.check_for_update("v2026.12.06-1111111", fetch, "bozuk") is not None

    assert mg.bundle_built_at(None) is None and mg.bundle_built_at(tmp_path) is None
    (tmp_path / "surum.json").write_text(json.dumps({"tag": "v1", "built_at": newer_build}), encoding="utf-8")
    assert mg.bundle_built_at(tmp_path) == newer_build


def test_the_build_records_when_it_was_built_and_the_window_test_skips_updates(tmp_path, monkeypatch):
    import importlib.util
    from datetime import datetime
    from pathlib import Path as P

    root = P(mg.__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location("exe_olustur_surum", root / "araclar" / "exe_olustur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "VERSION_FILE", tmp_path / "surum.json")
    info = module.write_version({"VELA_SURUM": "v1", "GITHUB_SHA": "abc"})
    assert datetime.fromisoformat(info["built_at"]).tzinfo is not None
    assert mg.bundle_built_at(tmp_path) == info["built_at"]
    source = (root / "src" / "vela" / "web" / "masaustu.py").read_text(encoding="utf-8")
    assert "if bundle is not None and not window_test:" in source
    assert "mg.bundle_built_at(bundle)" in source


def test_old_source_install_is_found_after_it_updated_itself(tmp_path):
    """G-672: kurulum betiği (kur.bat) depodan silindi. Kendini güncelleyen eski klasörde artık o dosya yok;
    klasör yine tanınır (veri klasörü + pyproject.toml) ve verisi taşınır."""
    source = make_source(tmp_path / "Projeler" / "strateji-lab")
    (source / "kur.bat").unlink()
    (source / "pyproject.toml").write_text('[project]\nname = "vela"\n', encoding="utf-8")
    data = tmp_path / "Adiutorius"
    copied = mg.migrate_data(data, [source])
    assert "veri/izleme_listeleri.json" in copied and "anahtarlar.env" in copied


def test_folder_with_only_a_data_folder_is_not_an_old_install(tmp_path):
    other = tmp_path / "Downloads" / "vela-main"
    (other / "veri").mkdir(parents=True)
    (other / "veri" / "izleme_listeleri.json").write_text("{}", encoding="utf-8")
    data = tmp_path / "Adiutorius"
    assert mg.migrate_data(data, [other]) == []
    assert not (data / mg.MIGRATED_MARK).exists()  # sonra gerçek eski kurulum bulunursa yine taşınabilsin


def test_update_carries_the_published_fingerprint():
    """G-917: GitHub'ın dosya özeti (sha256) güncelleme bilgisine geçer; tanınmayan biçim geçmez."""
    def release(digest):
        return lambda url: {"tag_name": "v2", "assets": [
            {"name": "Adiutorius.exe", "browser_download_url": "https://x/a.exe", "size": 5, "digest": digest}]}
    assert mg.check_for_update("v1", release("sha256:" + "AB" * 32))["sha256"] == "ab" * 32
    for digest in (None, "", "sha256:kisa", "md5:" + "a" * 32):
        assert "sha256" not in mg.check_for_update("v1", release(digest))


def test_same_size_but_different_content_is_not_installed(tmp_path):
    folder = tmp_path / "program"
    folder.mkdir()
    exe = folder / "Adiutorius.exe"
    exe.write_bytes(b"eski")
    release = {"url": "u", "size": 5, "tag": "v2", "sha256": hashlib.sha256(b"yeni!").hexdigest()}
    with pytest.raises(ValueError, match="özeti"):
        mg.apply_update(exe, release, lambda url, dest: dest.write_bytes(b"bozuk"))
    assert exe.read_bytes() == b"eski" and [p.name for p in folder.iterdir()] == ["Adiutorius.exe"]
    mg.apply_update(exe, release, lambda url, dest: dest.write_bytes(b"yeni!"))
    assert exe.read_bytes() == b"yeni!"


def test_release_page_and_readme_tell_how_to_check_the_file():
    """İmza yok: indiren kişi dosyanın GitHub'dakiyle aynı olduğunu özetle denetleyebilir."""
    root = Path(__file__).parents[1]
    workflow = (root / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    step = workflow.split("Sürümü yayımla", 1)[1]
    assert "Get-FileHash dist\\Adiutorius.exe -Algorithm SHA256" in step and "SHA-256: $ozet" in step
    guide = (root / "araclar" / "windows_benioku.txt").read_text(encoding="utf-8")
    assert "Get-FileHash" in guide and "antivirüs" in guide
