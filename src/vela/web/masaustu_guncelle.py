"""Adiutorius.exe'nin uygulama davranışları (06.12, Yağız): her açılışta güncelleme, kendini kurma, eski kurulumdan veri.

- Güncelleme: GitHub'daki son sürüm (Releases, `Adiutorius.exe`) programın içindeki sürümden farklıysa indirilir.
  Çalışan exe silinemez ama adı değişebilir: eski dosya `Adiutorius.eski.exe` olur, yenisi asıl adı alır,
  program yeniden başlar; eski dosya bir sonraki açılışta silinir. İndirme eksikse ya da içeriğinin özeti (SHA-256)
  GitHub'ın yazdığıyla aynı değilse hiçbir şey değişmez (G-917). Özet bozuk indirmeyi yakalar, imza değildir.
- Kurulum: exe ilk kez başka bir yerden (ör. İndirilenler) açılırsa kendini
  `%LOCALAPPDATA%\\Programs\\Adiutorius`'a kopyalar, masaüstüne ve Başlat menüsüne "Adiutorius" kısayolu ekler.
- Vela'dan geçiş (12.12, G-414): kurulu eski `Programs\\Vela\\Vela.exe` sürümdeki `Vela.exe` kopyasını indirir.
  O kopya eski yerden açılınca yukarıdaki kurulumla yeni yere geçer, `Vela` kısayolunu siler; eski program klasörü
  yeni yerden ilk açılışta kaldırılır (`remove_old_install`).
- Veri taşıma: kaynak koddan kurulan eski Vela'nın izleme listeleri, çizimleri, stratejileri ve anahtar dosyası
  bir kez exe'nin veri klasörüne kopyalanır; exe'de zaten olan dosyaya dokunulmaz.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, MutableMapping

RELEASES_URL = "https://api.github.com/repos/yagiz-demir1/vela/releases/latest"
APP_NAME = "Adiutorius"
EXE_NAME = APP_NAME + ".exe"
OLD_APP_NAME = "Vela"  # 12.12'ye kadarki ad (G-414)
OLD_SUFFIX = ".eski.exe"
NEW_SUFFIX = ".yeni.exe"
MIGRATED_MARK = ".eski_kurulumdan_tasindi"
SOURCE_POINTER = "kaynak_klasoru.txt"  # eski kaynak kurulumun başlatıcısı kendi klasörünü buraya yazardı (G-672'de silindi)
# Kaynak kurulumdan taşınan kullanıcı verisi (dosya ya da klasör, kurulum köküne göre).
USER_DATA = ("veri/izleme_listeleri.json", "veri/cizimler.json", "veri/alarmlar.json", "veri/stratejiler",
             "veri/gostergeler", "anahtarlar.env")
# Eski kurulumun bilinen yerleri (ev klasörüne göre); asıl kaynak SOURCE_POINTER.
KNOWN_FOLDERS = ("Projeler/strateji-lab", "Projeler/vela", "Desktop/strateji-lab", "Desktop/strateji-lab-main",
                 "Desktop/vela-main", "Downloads/strateji-lab", "Downloads/strateji-lab-main", "Downloads/vela-main")


def bundle_version(bundle: Path | None) -> str | None:
    """Programın içindeki sürüm etiketi (exe_olustur.py `surum.json` yazar); kaynak koddan çalışırken None."""
    if bundle is None:
        return None
    try:
        return str(json.loads((bundle / "surum.json").read_text(encoding="utf-8"))["tag"]) or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def bundle_built_at(bundle: Path | None) -> str | None:
    """Programın derlendiği an (ISO, UTC; `surum.json`'daki `built_at`). Eski derlemelerde yok: None."""
    if bundle is None:
        return None
    try:
        return str(json.loads((bundle / "surum.json").read_text(encoding="utf-8"))["built_at"]) or None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _moment(text: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")) if text else None
    except ValueError:
        return None


def check_for_update(current: str | None, fetch_json: Callable[[str], dict],
                     built_at: str | None = None) -> dict | None:
    """Yeni sürüm varsa {"tag", "url", "size", varsa "sha256"}; güncelse, sürüm bilinmiyorsa ya da GitHub'a ulaşılamazsa None.

    Yayımlanan sürüm bu programdan ESKİYSE güncelleme değildir (06.12 hatası: yeni derlenen program, GitHub'daki
    bir önceki sürümü "yeni" sanıp kendini ona indiriyordu). Karşılaştırma: sürümün yayımlanma anı
    (`published_at`) ile programın derlenme anı (`built_at`). İkisinden biri bilinmiyorsa etiket farkı yeter.
    """
    if not current:
        return None
    try:
        release = fetch_json(RELEASES_URL)
        tag = str(release["tag_name"])
        asset = next((a for a in release.get("assets", []) if a.get("name") == EXE_NAME), None)
        published = _moment(release.get("published_at"))
    except Exception:
        return None
    if asset is None or tag == current:
        return None
    built = _moment(built_at)
    if built and published and (built.tzinfo is None) == (published.tzinfo is None) and published <= built:
        return None
    found = {"tag": tag, "url": str(asset["browser_download_url"]), "size": int(asset["size"])}
    digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest") or "").lower())
    return {**found, "sha256": digest[1]} if digest else found


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def apply_update(exe: Path, release: dict, download: Callable[[str, Path], None]) -> Path:
    """Yeni exe'yi indirir ve çalışan exe'nin yerine koyar. İndirme eksik ya da bozuksa ValueError ve hiçbir şey değişmez."""
    new = exe.with_name(exe.stem + NEW_SUFFIX)
    old = exe.with_name(exe.stem + OLD_SUFFIX)
    try:
        download(release["url"], new)
        if not new.is_file() or new.stat().st_size != release["size"]:
            raise ValueError("İndirilen sürüm eksik; mevcut sürümle devam ediliyor.")
        if release.get("sha256") and _sha256(new) != release["sha256"]:
            raise ValueError("İndirilen sürümün özeti GitHub'dakiyle aynı değil; mevcut sürümle devam ediliyor.")
    except BaseException:
        new.unlink(missing_ok=True)
        raise
    old.unlink(missing_ok=True)
    exe.rename(old)  # Windows'ta çalışan dosyanın adı değişebilir
    try:
        new.rename(exe)
    except OSError:
        old.rename(exe)
        raise
    return exe


def cleanup_old(exe: Path) -> None:
    """Önceki güncellemeden kalan eski exe'yi siler (hâlâ açıksa sonra)."""
    try:
        exe.with_name(exe.stem + OLD_SUFFIX).unlink(missing_ok=True)
    except OSError:
        pass


def install_target(env: MutableMapping[str, str]) -> Path:
    return _programs(env) / APP_NAME / EXE_NAME


def _programs(env: MutableMapping[str, str]) -> Path:
    base = env.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "Programs"


def remove_old_install(env: MutableMapping[str, str], current: Path) -> bool:
    """Vela adlı eski program klasörünü kaldırır (G-414). Sadece bu program yeni kurulu yerinden çalışıyorsa
    (kurulum bitmiş demektir) ve klasörde eski exe'lerden başka bir şey yoksa. Döner: klasör kaldırıldı mı."""
    old = _programs(env) / OLD_APP_NAME
    if not old.is_dir():
        return False
    try:
        if current.resolve() != install_target(env).resolve():
            return False
        known = {OLD_APP_NAME + ".exe", OLD_APP_NAME + OLD_SUFFIX, OLD_APP_NAME + NEW_SUFFIX}
        items = list(old.iterdir())
        if any(item.name not in known or not item.is_file() for item in items):
            return False
        for item in items:
            item.unlink()
        old.rmdir()
    except OSError:  # eski kopya hâlâ açık: sonraki açılışta
        return False
    return True


def install_self(exe: Path, target: Path) -> bool:
    """Exe kurulu yerde değilse oraya kopyalanır (varsa üzerine). Döner: kopyalandı mı."""
    try:
        if exe.resolve() == target.resolve():
            return False
    except OSError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exe, target)
    return True


def shortcut_command(target: Path) -> list[str]:
    """Masaüstüne ve Başlat menüsüne "Adiutorius" kısayolu ekleyen PowerShell komutu. Eski "Vela" kısayolu silinir."""
    exe = str(target).replace("'", "''")
    script = (
        "$s = New-Object -ComObject WScript.Shell; "
        "foreach ($d in @([Environment]::GetFolderPath('Desktop'), "
        "(Join-Path $env:APPDATA 'Microsoft\\Windows\\Start Menu\\Programs'))) { "
        f"Remove-Item -LiteralPath (Join-Path $d '{OLD_APP_NAME}.lnk') -ErrorAction SilentlyContinue; "
        f"$l = $s.CreateShortcut((Join-Path $d '{APP_NAME}.lnk')); "
        f"$l.TargetPath = '{exe}'; $l.WorkingDirectory = (Split-Path '{exe}'); $l.IconLocation = '{exe},0'; "
        f"$l.Description = '{APP_NAME}'; $l.Save() }}"
    )
    return ["powershell", "-NoProfile", "-Command", script]


def source_candidates(data: Path, home: Path | None = None) -> list[Path]:
    """Eski kaynak kurulumun olası klasörleri: önce başlatıcının bıraktığı not, sonra bilinen yerler."""
    found: list[Path] = []
    try:
        pointer = (data / SOURCE_POINTER).read_text(encoding="utf-8-sig").strip()
        if pointer:
            found.append(Path(pointer))
    except OSError:
        pass
    home = home or Path.home()
    found += [home / folder for folder in KNOWN_FOLDERS]
    return found


def _is_source_install(root: Path) -> bool:
    # kur.bat G-672'de depodan silindi: kendini güncellemiş eski klasörde yoktur, pyproject.toml durur.
    return (root / "veri").is_dir() and any((root / name).is_file() for name in ("kur.bat", "pyproject.toml"))


def migrate_data(data: Path, candidates: Iterable[Path]) -> list[str]:
    """İlk bulunan eski kurulumdan kullanıcı verisini bir kez kopyalar. Döner: kopyalanan dosyalar (göreli)."""
    mark = data / MIGRATED_MARK
    if mark.exists():
        return []
    source = next((root for root in candidates if _is_source_install(root)), None)
    if source is None:
        return []
    copied: list[str] = []
    for item in USER_DATA:
        origin = source / item
        files = sorted(p for p in origin.rglob("*") if p.is_file()) if origin.is_dir() else [origin]
        for path in files:
            if not path.is_file():
                continue
            relative = path.relative_to(source).as_posix()
            target = data / relative
            if target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            copied.append(relative)
    data.mkdir(parents=True, exist_ok=True)
    mark.write_text(str(source), encoding="utf-8")
    return copied


LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="96" height="96">'
            '<rect width="64" height="64" rx="14" fill="#121212"/>'
            '<path d="M30 6V50" stroke="#e6e6e6" stroke-width="3.5" stroke-linecap="round"/>'
            '<path d="M34 8L54 46H34z" fill="#26a69a"/><path d="M34 32L54 46H34z" fill="#ef5350"/>'
            '<path d="M34 32L54 46" stroke="#121212" stroke-width="1.5"/>'
            '<path d="M26 16L12 46h14z" fill="#7fd1c6"/><path d="M7 50h50l-7 7H14z" fill="#e6e6e6"/></svg>')


def loading_html(status: str = "Açılıyor…") -> str:
    """Açılış ekranı: logo, ad ve durum satırı (`#durum`; başlatıcı `window.evaluate_js` ile günceller)."""
    return (
        "<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'><title>Adiutorius</title><style>"
        "html,body{height:100%;margin:0;background:#0b0b0b;color:#d6d6d6;font-family:'Segoe UI',sans-serif}"
        "body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}"
        "h1{font-weight:600;letter-spacing:.12em;margin:0;font-size:28px}"
        "#durum{color:#8a8a8a;font-size:14px;min-height:1.2em}"
        ".cubuk{width:160px;height:3px;background:#222;overflow:hidden;border-radius:2px}"
        ".cubuk i{display:block;width:40%;height:100%;background:#26a69a;animation:k 1.2s ease-in-out infinite}"
        "@keyframes k{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}"
        f"</style></head><body>{LOGO_SVG}<h1>ADIUTORIUS</h1><div class='cubuk'><i></i></div>"
        f'<div id="durum">{status}</div></body></html>'
    )
