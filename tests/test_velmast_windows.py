"""Windows programı, kısayol, kurulum, veri ve yedek klasörü Velmast adını taşır (G-1335; önce Vela → Adiutorius, G-414).

Geçiş: sürümler yalnız `Velmast.exe` taşır (G-1540). Eski adla kurulu program orada kendi adındaki dosyayı bulamaz ve
güncellenmez; kullanıcı `Velmast.exe`'yi bir kez indirip açar. O da kendini `Programs\\Velmast\\Velmast.exe`'ye kurar,
`Velmast` kısayolunu ekler, eskileri siler; veri klasörü `%LOCALAPPDATA%\\Adiutorius` (ya da `Vela`) → `Velmast`
taşınır. Hiçbir aşamada kullanıcı verisi silinmez. Gerçek programla deneme: `.github/kontrol/ad_gecisi.py`.
"""

import importlib.util
import re
import struct
import sys
from pathlib import Path

from vela.web import backup, masaustu
from vela.web import masaustu_guncelle as mg

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-exe.yml"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def test_windows_program_is_velmast_exe():
    builder = _load("exe_olustur", ROOT / "araclar" / "exe_olustur.py")
    args = builder.pyinstaller_args()
    assert args[args.index("--name") + 1] == "Velmast"
    assert args[args.index("--icon") + 1].endswith("vela.ico")


def test_splash_image_shows_the_new_name():
    data = (ROOT / "araclar" / "vela_acilis.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", data[16:24]) == (420, 280)
    # G-1336'da "VELMAST" yazısıyla yeniden çizilen görüntü (eski "VELA" görüntüsü geri gelirse düşer).
    import hashlib

    assert hashlib.sha256(data).hexdigest() == "52ba83dda03bf2c77be56cea0e64ac1e06f9b95f6a76e4e3e4a1a0701268734d"


def test_installs_to_programs_velmast(tmp_path):
    assert mg.EXE_NAME == "Velmast.exe"
    target = mg.install_target({"LOCALAPPDATA": str(tmp_path)})
    assert target == tmp_path / "Programs" / "Velmast" / "Velmast.exe"


def test_update_downloads_the_velmast_file_not_an_old_named_copy():
    """24–25.12 sürümleri aynı programı eski adlarla da taşır; onlar silinmedi."""
    release = {"tag_name": "v2", "published_at": "2026-12-12T10:00:00Z", "assets": [
        {"name": "Vela.exe", "browser_download_url": "https://x/Vela.exe", "size": 5},
        {"name": "Velmast.exe", "browser_download_url": "https://x/Velmast.exe", "size": 7}]}
    found = mg.check_for_update("v1", lambda url: release, "2026-12-11T10:00:00Z")
    assert found == {"tag": "v2", "url": "https://x/Velmast.exe", "size": 7}


def test_release_carries_only_velmast_exe():
    """G-1540: sürümde ve Artifacts'ta programın eski adlı kopyası yok."""
    workflow = WORKFLOW.read_text(encoding="utf-8")
    release = workflow.split("gh release create", 1)[1].split("\n      - ", 1)[0]
    assert re.findall(r"dist\\(\S+)", release) == ["Velmast.exe", "BENIOKU.txt", "surum.json", "paketler.txt"]
    assert not re.search(r"dist\\(Adiutorius|Vela)\.exe", workflow)
    assert "Velmast.exe -ArgumentList '--test'" in workflow
    assert "Programs\\Velmast\\Velmast.exe" in workflow


def test_people_with_an_old_name_are_told_to_download_once():
    """G-1541: eski adlı program artık kendiliğinden geçmez; metinler geçeceğini söylemesin, ne yapılacağını söylesin."""
    release = WORKFLOW.read_text(encoding="utf-8").split("gh release create", 1)[1]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    guide = (ROOT / "araclar" / "windows_benioku.txt").read_text(encoding="utf-8")
    for text in (release, readme, guide):
        assert "download Velmast.exe once" in " ".join(text.replace("`", "").split())
    assert "Velmast.exe'yi bir kez indirip" in " ".join(guide.split())
    assert "Adiutorius.exe" not in readme.split("## Installation", 1)[1]


def test_real_windows_trial_offers_what_the_release_carries():
    """G-1542: denemedeki sahte sürüm gerçek sürümle aynı dosyaları sunar; eski program yalnız onu görür."""
    trial = (ROOT / ".github" / "kontrol" / "ad_gecisi.py").read_text(encoding="utf-8")
    server = trial.split("def serve_release", 1)[1].split("\ndef ", 1)[0]
    assert set(re.findall(r"\w+\.exe", server)) == {"Velmast.exe"}
    assert "python .github/kontrol/ad_gecisi.py" in WORKFLOW.read_text(encoding="utf-8")


def test_shortcut_is_velmast_and_old_vela_shortcut_is_removed():
    script = mg.shortcut_command(Path(r"C:\LA\Programs\Velmast\Velmast.exe"))[-1]
    assert "Velmast.lnk" in script and "$l.Description = 'Velmast'" in script
    assert "Remove-Item" in script and "'Vela.lnk'" in script
    assert script.index("'Vela.lnk'") < script.index("Velmast.lnk")


def test_old_install_folder_is_removed_once_running_from_the_new_place(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Programs" / "Vela"
    old.mkdir(parents=True)
    (old / "Vela.exe").write_bytes(b"eski")
    (old / "Vela.eski.exe").write_bytes(b"daha eski")
    current = mg.install_target(env)
    assert mg.remove_old_installs(env, current) == [old]
    assert not old.exists()


def test_old_install_folder_is_kept_while_running_from_it(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Programs" / "Vela"
    old.mkdir(parents=True)
    (old / "Vela.exe").write_bytes(b"eski")
    assert mg.remove_old_installs(env, old / "Vela.exe") == []
    assert (old / "Vela.exe").exists()


def test_old_install_folder_is_kept_when_running_from_elsewhere(tmp_path):
    """İndirilenler'den açılan yeni exe henüz kurulmadan eski programı silmez; kurulum başarısız olursa eski kalır."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Programs" / "Vela"
    old.mkdir(parents=True)
    (old / "Vela.exe").write_bytes(b"eski")
    downloads = tmp_path / "Indirilenler" / "Velmast.exe"
    assert mg.remove_old_installs(env, downloads) == []
    assert (old / "Vela.exe").exists()


def test_old_install_folder_with_unknown_files_is_left_untouched(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Programs" / "Vela"
    old.mkdir(parents=True)
    (old / "Vela.exe").write_bytes(b"eski")
    (old / "notlarim.txt").write_text("kullanıcının dosyası", encoding="utf-8")
    assert mg.remove_old_installs(env, mg.install_target(env)) == []
    assert (old / "notlarim.txt").exists() and (old / "Vela.exe").exists()


def test_data_folder_is_velmast(tmp_path):
    assert masaustu.data_dir({"LOCALAPPDATA": str(tmp_path)}) == tmp_path / "Velmast"


def test_vela_data_moves_to_velmast_as_a_whole(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Vela"
    (old / "depo").mkdir(parents=True)
    (old / "depo" / "sonuclar.sqlite").write_bytes(b"db")
    (old / "anahtarlar.env").write_text("GEMINI=x\n", encoding="utf-8")
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    new = tmp_path / "Velmast"
    assert (new / "depo" / "sonuclar.sqlite").read_bytes() == b"db"
    assert (new / "anahtarlar.env").read_text(encoding="utf-8") == "GEMINI=x\n"
    assert not old.exists()


def test_log_and_location_note_in_the_new_folder_do_not_block_the_move(tmp_path):
    """Günlük dosyası ya da kaynak kurulumun yer notu yeni klasörü önce açmış olabilir: klasör yine bütün taşınır."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old, new = tmp_path / "Vela", tmp_path / "Velmast"
    (old / "veri").mkdir(parents=True)
    (old / "veri" / "izleme_listeleri.json").write_text("[1]", encoding="utf-8")
    (old / "vela_gunluk.txt").write_text("eski günlük\n", encoding="utf-8")
    new.mkdir()
    (new / "vela_gunluk.txt").write_text("yeni günlük\n", encoding="utf-8")
    (new / "kaynak_klasoru.txt").write_text("C:/kaynak", encoding="utf-8")
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    assert (new / "veri" / "izleme_listeleri.json").read_text(encoding="utf-8") == "[1]"
    assert (new / "vela_gunluk.txt").read_text(encoding="utf-8") == "eski günlük\nyeni günlük\n"
    assert (new / "kaynak_klasoru.txt").read_text(encoding="utf-8") == "C:/kaynak"
    assert not old.exists()


def test_new_folder_with_real_data_is_never_mixed_with_the_old_one(tmp_path):
    """Veritabanı ve pencere profili karışmasın: iki klasörde de veri varsa hiçbir şeye dokunulmaz."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old, new = tmp_path / "Vela", tmp_path / "Velmast"
    (old / "depo").mkdir(parents=True)
    (old / "depo" / "sonuclar.sqlite-wal").write_bytes(b"eski")
    (new / "depo").mkdir(parents=True)
    (new / "depo" / "sonuclar.sqlite").write_bytes(b"yeni")
    assert masaustu.move_old_data(env, wait=lambda s: None) is False
    assert sorted(p.name for p in (new / "depo").iterdir()) == ["sonuclar.sqlite"]
    assert (old / "depo" / "sonuclar.sqlite-wal").read_bytes() == b"eski"
    assert masaustu.data_dir(env) == new


def test_locked_old_folder_is_used_this_time_and_moved_later(tmp_path, monkeypatch):
    """Eski program hâlâ açıksa (Windows klasörü kilitler) bu açılış eski klasörle çalışır; yeni boş klasör açılmaz."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Vela"
    (old / "pencere").mkdir(parents=True)
    real_rename = Path.rename

    def locked(self, target):
        raise PermissionError("kilitli")

    monkeypatch.setattr(Path, "rename", locked)
    waits = []
    assert masaustu.move_old_data(env, wait=waits.append) is False
    assert len(waits) == 4  # birkaç kez beklenir
    assert masaustu.data_dir(env) == old and not (tmp_path / "Velmast").exists()
    monkeypatch.setattr(Path, "rename", real_rename)
    assert masaustu.move_old_data(env, wait=lambda s: None) is True  # sonraki açılış
    assert (tmp_path / "Velmast" / "pencere").is_dir()


def test_locked_stratejilab_folder_is_used_this_time_and_moved_later(tmp_path, monkeypatch):
    """Sadece StratejiLab varsa ve kilitliyse de bu açılış onunla çalışır; yeni boş klasöre geçip eskiyi unutmaz."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "StratejiLab"
    (old / "depo").mkdir(parents=True)
    real_rename = Path.rename
    monkeypatch.setattr(Path, "rename", lambda self, target: (_ for _ in ()).throw(PermissionError("kilitli")))
    assert masaustu.move_old_data(env, wait=lambda s: None) is False
    assert masaustu.data_dir(env) == old and not (tmp_path / "Velmast").exists()
    monkeypatch.setattr(Path, "rename", real_rename)
    assert masaustu.move_old_data(env, wait=lambda s: None) is True  # sonraki açılış
    assert (tmp_path / "Velmast" / "depo").is_dir()


def test_oldest_stratejilab_data_also_moves(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "StratejiLab" / "depo").mkdir(parents=True)
    (tmp_path / "StratejiLab" / "depo" / "x.txt").write_text("veri", encoding="utf-8")
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    assert (tmp_path / "Velmast" / "depo" / "x.txt").read_text(encoding="utf-8") == "veri"


def test_stratejilab_is_left_alone_when_vela_data_exists(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "StratejiLab" / "veri").mkdir(parents=True)
    (tmp_path / "Vela" / "depo").mkdir(parents=True)
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    assert (tmp_path / "Velmast" / "depo").is_dir() and not (tmp_path / "Velmast" / "veri").exists()
    assert (tmp_path / "StratejiLab" / "veri").is_dir()


def test_nothing_to_move_returns_false(tmp_path):
    assert masaustu.move_old_data({"LOCALAPPDATA": str(tmp_path)}) is False


def test_data_moves_before_the_log_file_is_opened(monkeypatch):
    calls = []
    monkeypatch.setattr(masaustu, "move_old_data", lambda *a, **k: calls.append("tasi") or False)
    monkeypatch.setattr(masaustu, "_log_to_file_when_windowed", lambda: calls.append("gunluk"))
    monkeypatch.setattr(masaustu, "main", lambda *a, **k: calls.append("main") or 0)
    assert masaustu.run() == 0
    assert calls[:2] == ["tasi", "gunluk"]


def test_backup_folder_is_renamed_once(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_YEDEK_DIR", raising=False)
    monkeypatch.setattr(backup, "_documents", lambda: tmp_path)
    (tmp_path / "Vela yedekleri").mkdir()
    (tmp_path / "Vela yedekleri" / "yedek.zip").write_bytes(b"zip")
    assert backup.backup_dir() == tmp_path / "Velmast yedekleri"
    assert (tmp_path / "Velmast yedekleri" / "yedek.zip").read_bytes() == b"zip"


def test_windows_readme_uses_the_new_name():
    """Kaynak kurulum betikleri (kısayol, başlatıcı, kaldırıcı) G-672'de silindi; programla gelen metin kalır."""
    for name in ("araclar/windows_benioku.txt",):
        text = (ROOT / name).read_text(encoding="utf-8-sig")
        assert "Velmast" in text and "Vela.exe" not in text.replace("eski Vela.exe", ""), name


def test_adiutorius_install_folder_with_all_its_own_files_is_removed(tmp_path):
    """Program klasöründe exe'den başka kurulum notu ve açıkken güncellenmiş kopyanın yedeği de olur (G-1271, G-1272)."""
    env = {"LOCALAPPDATA": str(tmp_path)}
    old = tmp_path / "Programs" / "Adiutorius"
    old.mkdir(parents=True)
    for name in ("Adiutorius.exe", "Adiutorius.eski.exe", "Adiutorius.123.eski.exe", "Adiutorius.yeni.exe", "kurulu_surum.json"):
        (old / name).write_bytes(b"x")
    assert mg.remove_old_installs(env, mg.install_target(env)) == [old]
    assert not old.exists() and mg.old_installs(env) == []


def test_removal_waits_until_the_old_copy_has_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    old = tmp_path / "Programs" / "Adiutorius"
    old.mkdir(parents=True)
    (old / "Adiutorius.exe").write_bytes(b"x")
    real_unlink, waits = Path.unlink, []

    def unlink(self, *args, **kwargs):
        if len(waits) < 3:
            raise PermissionError("açık")
        real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    masaustu._remove_old_installs(mg.install_target({"LOCALAPPDATA": str(tmp_path)}), wait=waits.append)
    assert not old.exists() and len(waits) == 3


def test_adiutorius_data_moves_first_and_older_folders_stay(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "Adiutorius" / "depo").mkdir(parents=True)
    (tmp_path / "Adiutorius" / "depo" / "sonuclar.sqlite").write_bytes(b"db")
    (tmp_path / "Vela" / "veri").mkdir(parents=True)
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    assert (tmp_path / "Velmast" / "depo" / "sonuclar.sqlite").read_bytes() == b"db"
    assert not (tmp_path / "Adiutorius").exists() and (tmp_path / "Vela" / "veri").is_dir()


def test_paths_inherited_from_the_old_program_are_forgotten(tmp_path, monkeypatch):
    """Güncellemeyi yapan Adiutorius bu kopyayı kendi ortamıyla açar: sonuçlar eski klasöre yazılmamalı (G-1335)."""
    monkeypatch.chdir(tmp_path)
    old, new = tmp_path / "Adiutorius", tmp_path / "Velmast"
    env = {"VELA_DEPO_DIR": str(old / "depo"), "VELA_CACHE_DIR": str(old / "fiyatlar"), "VELA_STRATEJI_DIR": str(old / "benim")}
    masaustu.prepare_environment(new, None, env)
    assert env == {"VELA_DEPO_DIR": str(new / "depo"), "VELA_CACHE_DIR": str(new / "fiyatlar"), "VELA_STRATEJI_DIR": str(old / "benim")}


def test_paths_stay_while_the_locked_old_folder_is_still_used(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    old = tmp_path / "Adiutorius"
    env = {"VELA_DEPO_DIR": str(old / "depo")}
    masaustu.prepare_environment(old, None, env)
    assert env["VELA_DEPO_DIR"] == str(old / "depo")


def test_new_copies_do_not_start_inside_the_data_folder():
    """Windows, bir sürecin çalışma klasörünün adını değiştirtmez: kurulu kopya veri klasörünü taşıyabilmeli."""
    source = Path(masaustu.__file__).read_text(encoding="utf-8")
    assert "_hidden([str(target)], env=child_env, cwd=target.parent)" in source
    assert "_hidden([str(exe)], env=independent_env(os.environ, bundle), cwd=exe.parent)" in source


def test_other_shortcuts_to_the_old_programs_point_to_the_new_one():
    """Görev çubuğuna sabitlenen kısayol silinmez, yeni programa bağlanır."""
    script = mg.shortcut_command(Path(r"/LA/Programs/Velmast/Velmast.exe"))[-1]
    assert "'Adiutorius.lnk', 'Vela.lnk'" in script and "User Pinned\\TaskBar" in script
    old = script.split("$old = @(", 1)[1].split(")", 1)[0]
    assert str(Path("/LA/Programs/Adiutorius/Adiutorius.exe")) in old and str(Path("/LA/Programs/Vela/Vela.exe")) in old


def test_adiutorius_backups_are_kept_under_the_new_name(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_YEDEK_DIR", raising=False)
    monkeypatch.setattr(backup, "_documents", lambda: tmp_path)
    (tmp_path / "Adiutorius yedekleri").mkdir()
    (tmp_path / "Adiutorius yedekleri" / "yedek.zip").write_bytes(b"zip")
    assert backup.backup_dir() == tmp_path / "Velmast yedekleri"
    assert (tmp_path / "Velmast yedekleri" / "yedek.zip").read_bytes() == b"zip"


def test_old_entry_in_the_windows_program_list_is_deleted(tmp_path, monkeypatch):
    """"Yüklü uygulamalar"da Adiutorius ve Velmast yan yana görünmesin."""
    import types

    from vela.web import masaustu_kaldirma

    deleted = []

    class Key:
        __enter__ = __exit__ = lambda self, *args: None

    def delete(root, name):
        deleted.append(name.rsplit("\\", 1)[1])
        raise FileNotFoundError(name)

    monkeypatch.setitem(sys.modules, "winreg", types.SimpleNamespace(
        HKEY_CURRENT_USER=1, REG_SZ=1, REG_DWORD=4, CreateKey=lambda root, name: Key(), SetValueEx=lambda *args: None,
        DeleteKey=delete))
    exe = tmp_path / "Velmast.exe"
    exe.write_bytes(b"x")
    masaustu_kaldirma.register(exe, "v1")
    assert deleted == ["Adiutorius"]  # "Vela" kaydı bizim değil


def test_log_only_adiutorius_folder_does_not_hide_the_vela_data(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "Adiutorius").mkdir()
    (tmp_path / "Adiutorius" / "vela_gunluk.txt").write_text("x", encoding="utf-8")
    (tmp_path / "Vela" / "depo").mkdir(parents=True)
    assert masaustu.move_old_data(env, wait=lambda s: None) is True
    assert (tmp_path / "Velmast" / "depo").is_dir() and not (tmp_path / "Vela").exists()


def test_backups_under_both_names_are_joined_without_overwriting(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_YEDEK_DIR", raising=False)
    monkeypatch.setattr(backup, "_documents", lambda: tmp_path)
    old, new = tmp_path / "Adiutorius yedekleri", tmp_path / "Velmast yedekleri"
    old.mkdir(), new.mkdir()
    (old / "a.zip").write_bytes(b"a"), (old / "ayni.zip").write_bytes(b"eski"), (new / "ayni.zip").write_bytes(b"yeni")
    assert backup.backup_dir() == new
    assert (new / "a.zip").read_bytes() == b"a" and (new / "ayni.zip").read_bytes() == b"yeni"
    assert (old / "ayni.zip").read_bytes() == b"eski"


def test_half_deleted_folders_of_the_old_name_are_cleaned(tmp_path):
    left = tmp_path / "adiutorius-silinecek-_MEI1"
    left.mkdir()
    mg.remove_left_folders(tmp_path / "_MEI2")
    assert not left.exists()


def test_data_is_not_moved_under_an_open_copy_on_mac_and_linux(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(masaustu.sys, "platform", "darwin")
    monkeypatch.setattr(masaustu, "is_ours", lambda port: port == 8003)
    assert masaustu._open_copy_uses_old_data() is False  # taşınacak bir şey yok
    (tmp_path / "Adiutorius").mkdir()
    assert masaustu._open_copy_uses_old_data() is True
    monkeypatch.setattr(masaustu, "is_ours", lambda port: False)
    assert masaustu._open_copy_uses_old_data() is False


def test_only_the_copy_opened_by_the_installer_waits_long(monkeypatch):
    waits = []
    monkeypatch.setattr(masaustu, "move_old_data", lambda tries: waits.append(tries) or False)
    monkeypatch.setattr(masaustu, "_log_to_file_when_windowed", lambda: None)
    monkeypatch.setattr(masaustu, "main", lambda: 0)
    monkeypatch.setenv(masaustu.JUST_INSTALLED, "1")
    masaustu.run()
    masaustu.run()  # ayar alt süreçlere kalmaz
    assert waits == [masaustu.MOVE_TRIES, 5]
