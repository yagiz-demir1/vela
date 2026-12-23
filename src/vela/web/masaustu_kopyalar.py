"""Bilgisayarda tek Adiutorius kalsın (G-1274, Yağız 23.12: "güncelleyince kopyaları silinsin ve tek bu kalsın").

Kurulu program açıldıktan sonra İndirilenler ve masaüstündeki (ve oradaki klasörlerin içindeki) eski kopyalar Geri
Dönüşüm Kutusu'na taşınır; onları gösteren kısayollar kurulu programa bağlanır. Kurallar:

- Dosya adından değil içeriğinden tanınır: PyInstaller içerik listesinde bizim sayfamız ve `surum.json` olmalı.
  Bu, 06.12'deki ilk sürümden beri böyledir. Dosya çalıştırılmaz.
- Kurulu programdan yeni bir kopyaya dokunulmaz (kullanıcı onu elle güncellemek için indirmiş olabilir).
- Sadece program dosyası taşınır; kayıtlar (`%LOCALAPPDATA%\\Adiutorius`) ve başka dosyalar olduğu gibi kalır.
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Callable, Iterable

_COOKIE = struct.Struct("!8sIIII64s")  # PyInstaller arşivinin sonu: imza, arşiv boyu, listenin yeri ve boyu, Python, kitaplık
_ENTRY = struct.Struct("!IIIIBc")  # listedeki bir dosya: kayıt boyu, yeri, sıkışık boyu, boyu, sıkışık mı, türü; sonra adı
_MAGIC = b"MEI\014\013\012\013\016"
_TAIL = 64 * 1024  # imza dosyanın sonunda aranır
_PAGE = "vela/web/static/index.html"
_SIZES = range(30_000_000, 300_000_000)  # bugüne kadarki sürümler 65–95 MB; ötekiler okunmaz
_DOWNLOADS = "{374DE290-123F-4565-9164-39C4925E467B}"


def embedded_version(path: Path) -> dict | None:
    """Exe bizim programımızsa içindeki `surum.json`; değilse ya da okunamazsa None."""
    try:
        with path.open("rb") as file:
            size = file.seek(0, os.SEEK_END)
            tail_start = file.seek(max(0, size - _TAIL))
            tail = file.read()
            at = tail.rfind(_MAGIC)
            if at < 0:
                return None
            _, length, toc_at, toc_size, _, _ = _COOKIE.unpack_from(tail, at)
            start = tail_start + at + _COOKIE.size - length
            if start < 0 or toc_at + toc_size > length:
                return None
            file.seek(start + toc_at)
            toc, files, position = file.read(toc_size), {}, 0
            while position < len(toc):
                entry, offset, packed, _, compressed, _ = _ENTRY.unpack_from(toc, position)
                if entry <= _ENTRY.size:
                    return None
                name = toc[position + _ENTRY.size:position + entry].rstrip(b"\0").decode("utf-8")
                files[name.replace("\\", "/")] = (offset, packed, compressed)
                position += entry
            if _PAGE not in files or "surum.json" not in files:
                return None
            offset, packed, compressed = files["surum.json"]
            file.seek(start + offset)
            data = file.read(packed)
        version = json.loads(zlib.decompress(data) if compressed else data)
        return version if isinstance(version, dict) else None
    except (OSError, ValueError, struct.error, zlib.error):
        return None


def is_our_program(path: Path) -> bool:
    try:
        return path.stat().st_size in _SIZES and embedded_version(path) is not None
    except OSError:
        return False


def user_folders() -> list[Path]:
    """İndirilenler ve masaüstü (OneDrive'a ya da başka diske taşınmışsa oradaki yeri)."""
    folders = [Path.home() / "Downloads", Path.home() / "Desktop"]
    if sys.platform == "win32":
        import winreg

        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as shell:
            for name in (_DOWNLOADS, "Desktop"):
                try:
                    folders.append(Path(os.path.expandvars(winreg.QueryValueEx(shell, name)[0])))
                except OSError:
                    continue
    return list(dict.fromkeys(folders))


def old_copies(folders: Iterable[Path], installed: Path, built_at: str) -> list[Path]:
    """Klasörlerde (ve bir alt klasörde) kurulu programla aynı ya da ondan eski kopyalar."""
    found = []
    for folder in folders:
        for pattern in ("*.exe", "*/*.exe"):
            try:
                candidates = sorted(folder.glob(pattern))
            except OSError:
                continue
            for path in candidates:
                try:
                    if path.stat().st_size not in _SIZES or path.resolve() == installed.resolve():
                        continue
                except OSError:
                    continue
                version = embedded_version(path)
                # `built_at` 06.12'den beri yazılır; ilk birkaç sürümde yok.
                if version is not None and str(version.get("built_at") or "") <= built_at:
                    found.append(path)
    return found


# PowerShell listesi: masaüstü, Başlat menüsü, görev çubuğuna sabitlenenler
SHORTCUT_FOLDERS = ("@([Environment]::GetFolderPath('Desktop'), "
                    "(Join-Path $env:APPDATA 'Microsoft\\Windows\\Start Menu\\Programs'), "
                    "(Join-Path $env:APPDATA 'Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar'))")


def quoted(path: Path) -> str:
    """PowerShell metni: klasör adındaki kesme işareti komutu bozamaz."""
    return "'" + str(path).replace("'", "''") + "'"


def targets(paths: Iterable[Path]) -> str:
    """PowerShell dizisi. Kısayol aynı dosyayı başka yazımla gösterebilir (RUNNER~1 kısa adı, taşınmış klasör): ikisi de."""
    return "@(" + ", ".join(quoted(name) for name in dict.fromkeys(
        form for path in paths for form in (path, path.resolve()))) + ")"


def shortcuts_command(copies: Iterable[Path], installed: Path) -> list[str]:
    """Taşınacak kopyaları gösteren kısayolları (masaüstü, Başlat, görev çubuğu) kurulu programa bağlayan komut."""
    script = (
        f"$old = {targets(copies)}; $new = {quoted(installed)}; "
        "$s = New-Object -ComObject WScript.Shell; "
        f"foreach ($d in {SHORTCUT_FOLDERS}) {{ "
        "Get-ChildItem -LiteralPath $d -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object { "
        "$l = $s.CreateShortcut($_.FullName); if ($old -contains $l.TargetPath) { "
        "$l.TargetPath = $new; $l.WorkingDirectory = (Split-Path $new); $l.IconLocation = \"$new,0\"; $l.Save() } } }"
    )
    return ["powershell", "-NoProfile", "-Command", script]


def recycle(path: Path) -> bool:
    """Dosyayı Geri Dönüşüm Kutusu'na taşır (Windows). Döner: yerinden gitti mi.

    Kutusu olmayan yerde (ağ klasörü, USB bellek) Windows kalıcı silerdi: oradaki kopyaya dokunulmaz."""
    import ctypes
    from ctypes import wintypes

    fixed_disk = 3
    if ctypes.windll.kernel32.GetDriveTypeW(path.resolve().anchor) != fixed_disk:
        return False

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    # Geri alınabilir, sessiz, sorusuz; 0x4000: kutu kapalı ya da küçükse kalıcı silmeden önce Windows sorar.
    delete, flags = 3, 0x40 | 0x4 | 0x10 | 0x400 | 0x4000
    operation = Operation(None, delete, str(path) + "\0", None, flags, False, None, None)
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    return not path.exists()


def keep_only_installed(installed: Path, built_at: str | None, run: Callable[[list[str]], object],
                        folders: Iterable[Path] | None = None, remove: Callable[[Path], bool] = recycle) -> list[Path]:
    """Eski kopyaları taşır; döner: taşınanlar. Açık olan ya da taşınamayan kopya sonraki açılışta yeniden denenir."""
    if not built_at:
        return []
    copies = old_copies(user_folders() if folders is None else folders, installed, built_at)
    if not copies:
        return []
    try:
        run(shortcuts_command(copies, installed))
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Kısayollar güncellenemedi: {error}")
    moved = [path for path in copies if remove(path)]
    for path in moved:
        print(f"Eski kopya Geri Dönüşüm Kutusu'na taşındı: {path}")
    return moved
