"""Programı kaldırma (G-1275, Yağız 23.12: "bunun bi kısayolunu veya bi yolunu yapalım").

İki yol aynı işi yapar: Windows Ayarlar → Uygulamalar → Yüklü uygulamalar → Velmast → Kaldır (kurulu program her
açılışta kaydını yazar) ve programda Ayarlar → Hakkında → "Programı kaldır". İkisi de `Velmast.exe --kaldir` açar:

1. Sorar: kayıtlar (test sonuçları, ayarlar, listeler, inen veri, anahtarlar) kalsın mı? Varsayılan: kalsın.
   Silinsin denirse bir kez daha sorar; silinen kayıt geri gelmez.
2. Açık Velmast penceresini kapatır (zorla değil), kapanmazsa kullanıcıdan ister.
3. Kısayolları ve istendiyse kayıt klasörlerini siler. Çalışan exe kendini silemez: program kapanınca gizli bir
   PowerShell önce onu, silinince Windows'taki kaydı kaldırır (yarıda kalırsa listeden yeniden kaldırılabilir).

Yedekler ve hesaptaki (sunucudaki) kayıtlar silinmez. `--sessiz` soru sormaz, kayıtları bırakır.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Iterable

from vela.web import masaustu_guncelle as mg
from vela.web.launcher_language import say as msg
from vela.web.masaustu_kopyalar import SHORTCUT_FOLDERS, is_our_program, quoted, targets

ARGUMENT = "--kaldir"
SILENT = "--sessiz"
BACKUPS = Path("veri") / "yedekler"
_UNINSTALL_LIST = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\"
UNINSTALL_KEY = _UNINSTALL_LIST + mg.APP_NAME
# MessageBoxW: düğmeler, simge, öne getirme ve cevaplar
_YES_NO_CANCEL, _YES_NO, _RETRY_CANCEL, _SECOND_BUTTON, _THIRD_BUTTON = 0x3, 0x4, 0x5, 0x100, 0x200
_INFO, _WARNING, _FRONT = 0x40, 0x30, 0x10000 | 0x40000
_CANCEL, _RETRY, _YES, _NO = 2, 4, 6, 7

Box = Callable[[str, int], int]


def register(target: Path, version: str | None) -> None:
    """Programı Windows'un "Yüklü uygulamalar" listesine yazar (bu kullanıcı için; yönetici izni gerekmez). Eski addaki
    kayıt silinir: listede iki program görünmesin (G-1335)."""
    import winreg

    values = {"DisplayName": mg.APP_NAME, "DisplayVersion": version or "", "Publisher": mg.APP_NAME,
              "DisplayIcon": f"{target},0", "InstallLocation": str(target.parent),
              "UninstallString": f'"{target}" {ARGUMENT}', "QuietUninstallString": f'"{target}" {ARGUMENT} {SILENT}'}
    numbers = {"NoModify": 1, "NoRepair": 1, "EstimatedSize": target.stat().st_size // 1024}
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in numbers.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
    try:  # Vela adıyla hiç kayıt yazılmadı: o adda bir kayıt varsa başka bir programındır
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _UNINSTALL_LIST + "Adiutorius")
    except FileNotFoundError:
        pass


def message_box(text: str, flags: int) -> int:
    import ctypes

    return ctypes.windll.user32.MessageBoxW(None, text, msg("{} kaldırma", mg.APP_NAME), flags | _FRONT)


def _lines(folders: Iterable[Path]) -> str:
    return "\n".join(str(folder) for folder in folders)


def ask(box: Box, folders: list[Path]) -> str | None:
    """"kalsin" | "silinsin" | None (vazgeçti)."""
    answer = box(msg("Velmast bu bilgisayardan kaldırılacak. Açıksa penceresi kapanır, süren test yarıda kalır.\n\n"
                   "Kayıtların da silinsin mi? (test sonuçları, ayarlar, listeler, inen veri, anahtarlar)\n\n"
                   "Hayır: yalnız program kaldırılır; yeniden kurarsan kayıtların yerinde olur.\n"
                   "Evet: kayıtlar da silinir ve geri gelmez.\n"
                   "İptal: hiçbir şey değişmez."), _YES_NO_CANCEL | _THIRD_BUTTON | _WARNING)  # Enter: vazgeç (G-1371)
    if answer == _NO:
        return "kalsin"
    if answer != _YES:
        return None
    sure = box(msg("Kalıcı olarak silinecek (yedeklerin dışında):\n{}\n\nEmin misin?", _lines(folders)),
               _YES_NO | _SECOND_BUTTON | _WARNING)
    return "silinsin" if sure == _YES else None


def _processes() -> list[tuple[int, Path]]:
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
              "Get-Process | Where-Object { $_.Path } | ForEach-Object { \"$($_.Id)|$($_.Path)\" }")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, check=True,
                          encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    pairs = [line.split("|", 1) for line in done.stdout.splitlines() if "|" in line]
    return [(int(pid), Path(path)) for pid, path in pairs]


def other_copies(processes: Callable[[], list[tuple[int, Path]]] = _processes) -> list[int]:
    """Çalışan öteki kopyalar, dosyanın adı ne olursa olsun (ör. "Velmast (1).exe"). Bu süreç ve onu açan tek
    dosyalı exe süreci sayılmaz."""
    own = {os.getpid(), os.getppid()}
    return [pid for pid, path in processes() if pid not in own and is_our_program(path)]


def ask_to_close(pids: list[int]) -> None:
    """Pencerenin X'ine basmak gibi: program kendi kapanış adımlarını yapar."""
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def close_others(box: Box | None, running: Callable[[], list[int]] = other_copies,
                 close: Callable[[list[int]], None] = ask_to_close, wait: Callable[[float], None] = time.sleep) -> bool:
    """Açık kopyaları kapatır; döner: hepsi kapandı mı. `box` None ise (sessiz) sorulmaz."""
    while True:
        close(running())
        for _ in range(20):
            if not running():
                return True
            wait(1.0)
        if box is None or box(msg("Velmast hâlâ açık. Penceresini kapatıp \"Yeniden Dene\"ye bas."),
                              _RETRY_CANCEL | _WARNING) != _RETRY:
            return False


def _delete_all_but_backups(data: Path) -> None:
    """Belgeler klasörüne ulaşılamayan bilgisayarda yedekler kayıtların içindedir (`backup.backup_dir`): onlar kalır."""
    backups = data / BACKUPS
    if not (backups.is_dir() and any(backups.iterdir())):
        shutil.rmtree(data, ignore_errors=True)
        return
    for folder, kept in ((data, backups.parent), (backups.parent, backups)):
        for path in folder.iterdir():
            if path == kept:
                continue
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    path.unlink()
                except OSError:  # başka program tutuyor: `remove_data` yeniden dener
                    pass


def _left(data: Path) -> list[Path]:
    """Silinmeden kalan dosyalar (yedekler sayılmaz)."""
    return [path for path in data.rglob("*") if path.is_file() and data / BACKUPS not in path.parents]


def remove_data(data: Path, wait: Callable[[float], None] = time.sleep, tries: int = 10) -> bool:
    """Kayıt klasörünü siler. Pencere bileşeni (WebView2) kapanırken dosyaları birkaç saniye tutabilir."""
    if data.name not in (mg.APP_NAME, *mg.OLD_APP_NAMES, "StratejiLab"):  # beklenmedik klasör asla silinmez
        return False
    for attempt in range(tries):
        if attempt:
            wait(1.0)
        _delete_all_but_backups(data)
        if not _left(data):
            return True
    return False


def shortcuts_command(target: Path) -> list[str]:
    """Kurulu programı gösteren kısayolları silen komut (adına değil gösterdiği dosyaya bakar)."""
    script = (f"$old = {targets([target])}; $s = New-Object -ComObject WScript.Shell; "
              f"foreach ($d in {SHORTCUT_FOLDERS}) {{ "
              "Get-ChildItem -LiteralPath $d -Filter *.lnk -ErrorAction SilentlyContinue | "
              "Where-Object { $old -contains $s.CreateShortcut($_.FullName).TargetPath } | Remove-Item -Force }")
    return ["powershell", "-NoProfile", "-Command", script]


def program_command(target: Path) -> list[str]:
    """Bu süreç kapanınca programı, silinebildiyse Windows'taki kaydını da kaldıran komut. Sadece bizim dosyalar
    silinir; klasör boşaldıysa kaldırılır."""
    folder, stem = target.parent, target.stem
    ours = ", ".join(quoted(folder / name) for name in (
        target.name, mg.INSTALLED_NOTE, stem + "*" + mg.OLD_SUFFIX, stem + mg.NEW_SUFFIX))
    script = (f"Wait-Process -Id {os.getpid()}, {os.getppid()} -ErrorAction SilentlyContinue; "
              f"foreach ($i in 1..120) {{ Remove-Item -Path {ours} -Force -ErrorAction SilentlyContinue; "
              f"if (-not (Test-Path -LiteralPath {quoted(target)})) {{ break }}; Start-Sleep -Seconds 1 }}; "
              f"if (-not (Test-Path -LiteralPath {quoted(target)})) {{ "
              f"Remove-Item -LiteralPath 'HKCU:\\{UNINSTALL_KEY}' -ErrorAction SilentlyContinue; "
              f"if (-not (Get-ChildItem -LiteralPath {quoted(folder)} -Force)) {{ Remove-Item -LiteralPath {quoted(folder)} }} }}")
    return ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script]


def uninstall(target: Path, folders: list[Path], start: Callable[[list[str]], subprocess.Popen], silent: bool = False,
              box: Box = message_box, close: Callable[[Box | None], bool] = close_others,
              remove: Callable[[Path], bool] = remove_data) -> int:
    """`Velmast.exe --kaldir`. `folders`: kayıt klasörleri; `start`: gizli süreç açar.
    Döner: 0 kaldırıldı, 1 vazgeçildi ya da kapatılamadı."""
    os.chdir(tempfile.gettempdir())  # çalışma klasörü silinecek klasörlerden biriyse Windows onu sildirmez
    choice = "kalsin" if silent else ask(box, folders)
    if choice is None or not close(None if silent else box):
        return 1
    try:
        start(shortcuts_command(target)).wait(60)
    except (OSError, subprocess.SubprocessError):
        pass  # kısayol kalsa da kaldırma sürer
    kept = msg("Kayıtların duruyor:\n{}", _lines(folders))
    if choice == "silinsin":
        failed = [folder for folder in folders if not remove(folder)]
        backups = [folder / BACKUPS for folder in folders if (folder / BACKUPS).is_dir()]
        kept = (msg("Bazı kayıtlar silinemedi; klasörü elle sil:\n{}", _lines(failed)) if failed
                else msg("Kayıtlar da silindi."))
        if backups:
            kept += "\n\n" + msg("Yedeklerin duruyor:\n{}", _lines(backups))
    start(program_command(target))  # kutu açık kalırsa bekler: bu süreç kapanınca siler
    if not silent:
        box(msg("Velmast kaldırılıyor; Tamam'a basınca program dosyası da silinir.\n\n{}", kept), _INFO)
    return 0
