"""Velmast.exe'nin uygulama davranışları (06.12, Yağız): her açılışta güncelleme, kendini kurma, eski kurulumdan veri.

- Güncelleme: GitHub'daki son sürüm (Releases, `Velmast.exe`) programın içindeki sürümden farklıysa indirilir.
  Çalışan exe silinemez ama adı değişebilir: eski dosya `Velmast.eski.exe` olur, yenisi asıl adı alır,
  program yeniden başlar; eski dosya bir sonraki açılışta silinir. İndirme eksikse ya da içeriğinin özeti (SHA-256)
  GitHub'ın yazdığıyla aynı değilse hiçbir şey değişmez (G-917). Özet bozuk indirmeyi yakalar, imza değildir.
- Denetim (G-1270): GitHub'ın API'si cevap vermezse (aynı ağdan saatte 60 istek sınırı) sürümün yanındaki `surum.json`
  okunur; onda sınır yoktur. Kurulamayan sürümün nedeni programda görünür (`version.update_status`).
- Kurulum: exe ilk kez başka bir yerden (ör. İndirilenler) açılırsa kendini
  `%LOCALAPPDATA%\\Programs\\Velmast`'a kopyalar, masaüstüne ve Başlat menüsüne "Velmast" kısayolu ekler.
  Kurulu program daha yeniyse üzerine yazılmaz, o açılır (G-1271; `kurulu_surum.json`).
- Birikme (G-1272): eski ve yarım inen exe'ler ile zorla kapatılmış kopyaların geçici klasörleri açılışta silinir.
- Eski adlardan geçiş (Vela: G-414, Adiutorius: G-1335): sürümler yalnız `Velmast.exe` taşır (G-1540); eski program
  kendi adındaki dosyayı bulamaz ve güncellenmez. Kullanıcının indirip açtığı `Velmast.exe` yukarıdaki kurulumla yeni
  yere geçer, eski addaki kısayolları siler, kullanıcının sabitlediklerini yeni programa bağlar; eski program klasörü
  yeni yerden ilk açılışta kaldırılır (`remove_old_installs`).
- Veri taşıma: kaynak koddan kurulan eski Vela'nın izleme listeleri, çizimleri, stratejileri ve anahtar dosyası
  bir kez exe'nin veri klasörüne kopyalanır; exe'de zaten olan dosyaya dokunulmaz.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, MutableMapping

from vela.web import launcher_language
from vela.web.launcher_language import say as msg
from vela.web.masaustu_kopyalar import SHORTCUT_FOLDERS, targets

RELEASES_URL = "https://api.github.com/repos/yagiz-demir1/vela/releases/latest"
DOWNLOADS_URL = "https://github.com/yagiz-demir1/vela/releases"
VERSION_URL = DOWNLOADS_URL + "/latest/download/surum.json"  # windows-exe.yml her sürüme koyar: {tag, built_at, size, sha256}
APP_NAME = "Velmast"
EXE_NAME = APP_NAME + ".exe"
LATEST_EXE_URL = f"{DOWNLOADS_URL}/latest/download/{EXE_NAME}"  # kendini güncelleyemeyen kullanıcının elle indirdiği
OLD_APP_NAMES = ("Adiutorius", "Vela")  # 24.12'ye (G-1335) ve 12.12'ye (G-414) kadarki adlar, yeniden eskiye
OLD_SUFFIX = ".eski.exe"
NEW_SUFFIX = ".yeni.exe"
INSTALLED_NOTE = "kurulu_surum.json"  # kurulu programın derlenme anı ve boyutu (kurulu program her açılışta yazar)
LEFT_PREFIX = "velmast-silinecek-"  # silinmeye başlanan geçici klasör; yarıda kalırsa sonraki açılış bununla tanır
LEFT_AFTER_SECONDS = 24 * 3600  # bundan yeni geçici klasör, o an açılan ya da kapanan bir kopyanın olabilir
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


def latest_release(fetch_json: Callable[[str], dict]) -> dict:
    """GitHub'daki son sürüm (API biçiminde). API cevap vermezse `surum.json`'dan kurulur; o da okunamazsa hata."""
    try:
        release = fetch_json(RELEASES_URL)
        release["tag_name"]
        return release
    except Exception:
        note = fetch_json(VERSION_URL)
        tag = str(note["tag"])
        if not re.fullmatch(r"v[\w.-]+", tag):
            raise ValueError("sürüm notu bozuk") from None
        return {"tag_name": tag, "published_at": note["built_at"], "assets": [
            {"name": EXE_NAME, "browser_download_url": f"{DOWNLOADS_URL}/download/{tag}/{EXE_NAME}",
             "size": int(note["size"]), "digest": f"sha256:{note['sha256']}"}]}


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
        release = latest_release(fetch_json)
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


def with_percent(download: Callable[[str, Path, Callable[[int], None]], None], size: int, tag: str,
                 say: Callable[[str], None]) -> Callable[[str, Path], None]:
    """İndirmeyi yüzdesiyle anlatır: 65 MB yavaş bağlantıda dakikalar sürer, pencere takıldı sanılıp kapatılmasın."""
    last = [-1]

    def progress(done: int) -> None:
        percent = min(100, done * 100 // max(size, 1))
        if percent != last[0]:
            last[0] = percent
            say(msg("Yeni sürüm indiriliyor: %{} ({}). Pencereyi kapatmayın…", percent, tag))

    return lambda url, dest: download(url, dest, progress)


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
    try:
        old.unlink(missing_ok=True)
    except OSError:  # önceki sürüm hâlâ açık: onun dosyası kalır, bu kopya başka ad alır (`cleanup_old` ikisini de siler)
        old = exe.with_name(f"{exe.stem}.{time.time_ns()}{OLD_SUFFIX}")
    exe.rename(old)  # Windows'ta çalışan dosyanın adı değişebilir
    try:
        new.rename(exe)
    except OSError:
        old.rename(exe)
        raise
    return exe


def cleanup_old(exe: Path) -> None:
    """Önceki güncellemelerden kalan eski ve yarım inmiş exe'leri siler (hâlâ açık olanı sonra)."""
    for path in [*exe.parent.glob(f"{exe.stem}*{OLD_SUFFIX}"), exe.with_name(exe.stem + NEW_SUFFIX)]:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def remove_left_folders(bundle: Path | None) -> int:
    """Zorla kapatılan kopyaların geçici klasörlerini (`%TEMP%\\_MEI…`, her biri ~140 MB) siler; döner: kaç klasör.

    Program normal kapanınca klasörünü kendi siler. Başka programların klasörüne ve son bir günde açılana dokunulmaz.
    Açık bir kopyanın Python kitaplığı silinemez: önce o denenir, silinmezse klasör olduğu gibi kalır."""
    if bundle is None:
        return 0
    removed = 0
    for prefix in (LEFT_PREFIX, "adiutorius-silinecek-"):  # ikincisi 24.12'ye kadarki ad
        for folder in bundle.parent.glob(prefix + "*"):
            shutil.rmtree(folder, ignore_errors=True)
    for folder in bundle.parent.glob("_MEI*"):
        try:
            if (folder == bundle or time.time() - folder.stat().st_mtime < LEFT_AFTER_SECONDS
                    or not (folder / "surum.json").is_file() or not (folder / "vela" / "web" / "static").is_dir()):
                continue
            for library in folder.glob("python3[0-9]*.dll"):
                library.unlink()
            left = folder.rename(folder.with_name(LEFT_PREFIX + folder.name))
        except OSError:
            continue
        shutil.rmtree(left, ignore_errors=True)
        removed += 1
    return removed


def install_target(env: MutableMapping[str, str]) -> Path:
    return _programs(env) / APP_NAME / EXE_NAME


def _programs(env: MutableMapping[str, str]) -> Path:
    base = env.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "Programs"


def old_installs(env: MutableMapping[str, str]) -> list[Path]:
    """Eski adlarla kurulmuş programların klasörleri (var olanlar)."""
    return [folder for name in OLD_APP_NAMES if (folder := _programs(env) / name).is_dir()]


def remove_old_installs(env: MutableMapping[str, str], current: Path) -> list[Path]:
    """Eski adlı program klasörlerini kaldırır (G-414, G-1335). Sadece bu program yeni kurulu yerinden çalışıyorsa
    (kurulum bitmiş demektir) ve klasörde programın kendi dosyalarından başka bir şey yoksa. Döner: kaldırılanlar."""
    try:
        if current.resolve() != install_target(env).resolve():
            return []
    except OSError:
        return []
    return [folder for folder in old_installs(env) if _remove_install(folder)]


def _remove_install(folder: Path) -> bool:
    name = folder.name
    known = (name + ".exe", f"{name}*{OLD_SUFFIX}", name + NEW_SUFFIX, INSTALLED_NOTE)
    try:
        items = list(folder.iterdir())
        if any(not item.is_file() or not any(fnmatch.fnmatch(item.name, form) for form in known) for item in items):
            return False
        for item in items:
            item.unlink()
        folder.rmdir()
    except OSError:  # eski kopya hâlâ açık: birazdan ya da sonraki açılışta
        return False
    return True


def remember_installed(exe: Path, target: Path, built_at: str | None) -> None:
    """Kurulu yerden çalışan program derlenme anını yanına yazar (`newer_installed` okur)."""
    try:
        if built_at and exe.resolve() == target.resolve():
            note = {"built_at": built_at, "size": exe.stat().st_size}
            (target.parent / INSTALLED_NOTE).write_text(json.dumps(note), encoding="utf-8")
    except OSError:
        pass


def newer_installed(target: Path, built_at: str | None) -> bool:
    """Kurulu program bu kopyadan yeni mi? İndirilenler'de kalmış eski dosya açılınca kurulu yeni sürüm ezilmesin."""
    try:
        note = json.loads((target.parent / INSTALLED_NOTE).read_text(encoding="utf-8"))
        installed, own = _moment(note["built_at"]), _moment(built_at)
        return bool(installed and own and installed > own and target.stat().st_size == note["size"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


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
    """Masaüstüne ve Başlat menüsüne "Velmast" kısayolu ekleyen PowerShell komutu. Eski adlardaki kısayollar silinir;
    eski programı gösteren ötekiler (görev çubuğuna sabitlenen, adını kullanıcının verdiği) yeni programa bağlanır."""
    exe = str(target).replace("'", "''")
    old_links = ", ".join(f"'{name}.lnk'" for name in OLD_APP_NAMES)
    old_programs = targets(target.parent.parent / name / f"{name}.exe" for name in OLD_APP_NAMES)
    script = (
        "$s = New-Object -ComObject WScript.Shell; "
        "foreach ($d in @([Environment]::GetFolderPath('Desktop'), "
        "(Join-Path $env:APPDATA 'Microsoft\\Windows\\Start Menu\\Programs'))) { "
        f"foreach ($n in @({old_links})) {{ "
        "Remove-Item -LiteralPath (Join-Path $d $n) -ErrorAction SilentlyContinue }; "
        f"$l = $s.CreateShortcut((Join-Path $d '{APP_NAME}.lnk')); "
        f"$l.TargetPath = '{exe}'; $l.WorkingDirectory = (Split-Path '{exe}'); $l.IconLocation = '{exe},0'; "
        f"$l.Description = '{APP_NAME}'; $l.Save() }}; "
        f"$old = {old_programs}; foreach ($d in {SHORTCUT_FOLDERS}) {{ "
        "Get-ChildItem -LiteralPath $d -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object { "
        "$l = $s.CreateShortcut($_.FullName); if ($old -contains $l.TargetPath) { "
        f"$l.TargetPath = '{exe}'; $l.WorkingDirectory = (Split-Path '{exe}'); $l.IconLocation = '{exe},0'; "
        "$l.Save() } } }"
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


def loading_html(status: str | None = None) -> str:
    """Açılış ekranı: logo, ad ve durum satırı (`#durum`; başlatıcı `window.evaluate_js` ile günceller)."""
    status = msg("Açılıyor…") if status is None else status
    return (
        f"<!DOCTYPE html><html lang='{launcher_language.current()}'><head><meta charset='utf-8'><title>Velmast</title><style>"
        "html,body{height:100%;margin:0;background:#0b0b0b;color:#d6d6d6;font-family:'Segoe UI',sans-serif}"
        "body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}"
        "h1{font-weight:600;letter-spacing:.12em;margin:0;font-size:28px}"
        "#durum{color:#8a8a8a;font-size:14px;min-height:1.2em}"
        ".cubuk{width:160px;height:3px;background:#222;overflow:hidden;border-radius:2px}"
        ".cubuk i{display:block;width:40%;height:100%;background:#26a69a;animation:k 1.2s ease-in-out infinite}"
        "@keyframes k{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}"
        f"</style></head><body>{LOGO_SVG}<h1>VELMAST</h1><div class='cubuk'><i></i></div>"
        f'<div id="durum">{status}</div></body></html>'
    )
