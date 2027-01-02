"""Yedekleme (G-186, 11.12 Yağız): kullanıcı verisi tek .zip dosyasına yedeklenir ve geri yüklenir.

Yedeğe girenler (`ITEMS`): kayıtlı stratejiler, kendi göstergeleri, kağıt işlem kaydı, nedensellik klasörü ve tahmin kaydı,
alarmlar, çizimler, izleme listeleri, ileri test günlüğü, deneme veritabanı (`sonuclar.sqlite`) ve arayüz ayarları
(tarayıcıda saklanan `vela.*` değerleri: tema, saat, risk, varsayımlar…). Girmeyenler: API anahtarları
(`anahtarlar.env`, gizli kalır) ve fiyat verisi (yeniden indirilir).

Yedekler `VELA_YEDEK_DIR` klasörüne yazılır; yoksa Belgeler\\Velmast yedekleri (eski adları Adiutorius ve Vela yedekleri: bir kez taşınır) (Belgeler klasörü yoksa
`veri/yedekler`). Vela.exe'nin penceresi (WebView2) dosya indirmeyi engellediği için yedek tarayıcıdan inmez:
sunucu dosyayı bu klasöre yazar, kullanıcı "Klasörü aç" ile bulur.

Geri yükleme:
- Önce dosya denetlenir: `manifest.json` Vela'nın ve bilinen biçimde olmalı; her girdi bilinen bir parçanın altında,
  mutlak yol ve `..` yok; açılınca diske sığmalı (yüklenen dosyada boyut da sınırlı). Denetimden geçmeyen yedekte hiçbir şey değişmez.
- Sonra şimdiki durum kendiliğinden yedeklenir (`…-geri-yukleme-oncesi.zip`): yanlış yedek seçilse de geri dönülür.
- Yedekte olan her parça olduğu gibi yerine konur (yedekten sonra eklenen strateji silinir); yedekte olmayan parça
  (eski sürümün yedeği) dokunulmadan kalır. Veritabanı SQLite'ın kendi yedekleme yoluyla yazılır (açık bağlantı
  olsa da bozulmaz).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Callable

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from vela.causal.common import DEFAULT_DIR as CAUSAL_DIR
from vela.causal.forecasts import DEFAULT_PATH as FORECASTS_PATH
from vela.data.atomic import atomic_write_with
from vela.forward.paper import DEFAULT_DIR as PAPER_DIR
from vela.sync import records
from vela.ui.alarms import DEFAULT_PATH as ALARMS_PATH
from vela.ui.baskets import DEFAULT_PATH as BASKETS_PATH
from vela.ui.trades import DEFAULT_PATH as TRADES_PATH
from vela.ui.block_notes import DEFAULT_PATH as BLOCK_NOTES_PATH
from vela.ui.drawings import DEFAULT_PATH as DRAWINGS_PATH
from vela.ui.saved_indicators import DEFAULT_DIR as INDICATORS_DIR
from vela.ui.saved_strategies import DEFAULT_DIR as STRATEGIES_DIR
from vela.ui.watchlists import DEFAULT_PATH as WATCHLISTS_PATH
from vela.web.error_log import open_folder
from vela.web.forward_api import DEFAULT_PATH as JOURNAL_PATH

FORMAT = 1
APP = "Vela"
DATABASE = "sonuclar.sqlite"
SETTINGS_FILE = "ayarlar.json"
# Zip bombasına karşı: başka yerden yüklenen dosya bundan fazlaysa en çok kendi boyutunun MAX_RATIO katına açılabilir.
# Yedek klasöründeki dosyada böyle bir sınır yoktur (G-1397: 1 GB'ı geçen kayıt yedekleniyor ama geri yüklenemiyordu).
MAX_TOTAL_BYTES = 1_000_000_000
MAX_RATIO = 30
MAX_ENTRIES = 50_000
MAX_UPLOAD_BYTES = 500_000_000
SKIPPED_SUFFIXES = (".tmp", ".kilit", ".lock")

# Parça adı → (tür, ortam değişkeni, varsayılan yol). Tür: "klasor" ya da "dosya".
ITEMS: dict[str, tuple[str, str, Path]] = {
    "stratejiler": ("klasor", "VELA_STRATEJI_DIR", Path(STRATEGIES_DIR)),
    "gostergeler": ("klasor", "VELA_GOSTERGE_DIR", Path(INDICATORS_DIR)),
    "kagit": ("klasor", "VELA_KAGIT_DIR", Path(PAPER_DIR)),
    "nedensellik": ("klasor", "VELA_NEDENSELLIK_DIR", Path(CAUSAL_DIR)),
    "alarmlar.json": ("dosya", "VELA_ALARM_DOSYASI", Path(ALARMS_PATH)),
    "cizimler.json": ("dosya", "VELA_CIZIM_DOSYASI", Path(DRAWINGS_PATH)),
    "izleme_listeleri.json": ("dosya", "VELA_IZLEME_DOSYASI", Path(WATCHLISTS_PATH)),
    "sepetler.json": ("dosya", "VELA_SEPET_DOSYASI", Path(BASKETS_PATH)),
    "alimlar.json": ("dosya", "VELA_ALIM_DOSYASI", Path(TRADES_PATH)),
    "blok_notlari.json": ("dosya", "VELA_BLOK_NOT_DOSYASI", Path(BLOCK_NOTES_PATH)),
    "nedensellik-tahminleri.jsonl": ("dosya", "VELA_TAHMIN_DOSYASI", Path(FORECASTS_PATH)),
    "ileri/gunluk.csv": ("dosya", "VELA_ILERI_DOSYASI", Path(JOURNAL_PATH)),
}

_lock = threading.Lock()  # aynı anda iki yedek/geri yükleme olmasın


def exclusive() -> threading.Lock:
    """Yedekle/geri yükle ile aynı anda çalışmaması gereken bakım işleri bu kilidi alır (G-1200: eğri sıkıştırma)."""
    return _lock


class BackupError(ValueError):
    """Yedek dosyası kullanılamıyor (mesaj kullanıcıya gösterilir)."""


def _documents() -> Path:
    """Belgeler klasörü. Windows'ta kabuğa sorulur: OneDrive klasör yedeklemesi Belgeler'i başka yere taşır."""
    if sys.platform == "win32":
        try:
            import ctypes

            buffer = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0 and buffer.value:  # CSIDL_PERSONAL
                return Path(buffer.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def backup_dir() -> Path:
    configured = os.environ.get("VELA_YEDEK_DIR")
    if configured:
        return Path(configured)
    documents = _documents()
    if not documents.is_dir():
        return Path("veri") / "yedekler"
    folder = documents / "Velmast yedekleri"
    for name in ("Adiutorius", "Vela"):  # eski adlar (G-1335, G-414): eski yedekler listede kalsın
        old = documents / f"{name} yedekleri"
        if not old.is_dir():
            continue
        try:
            if not folder.exists():
                old.rename(folder)
                continue
            for path in old.iterdir():  # ör. OneDrive'la eşitlenen öteki bilgisayar eski adla yedek almış
                if not (folder / path.name).exists():
                    path.rename(folder / path.name)
            old.rmdir()
        except OSError:  # kilitli ya da aynı adlı dosya var: eskisi olduğu yerde kalır
            if not folder.exists():
                return old
    return folder


def item_path(name: str) -> Path:
    _, variable, default = ITEMS[name]
    return Path(os.environ.get(variable) or default)


def _settings(values) -> dict[str, str]:
    """Sadece Vela'nın metin ayarları (`vela.` ile başlayan)."""
    if not isinstance(values, dict):
        return {}
    return {key: value for key, value in values.items()
            if isinstance(key, str) and key.startswith("vela.") and isinstance(value, str)}


def _files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.rglob("*")
                  if path.is_file() and not path.name.endswith(SKIPPED_SUFFIXES))


def _copy_database(source: Path, target: Path) -> None:
    """SQLite'ın yedekleme yolu: açık bağlantı ve yarım işlem olsa da tutarlı kopya."""
    origin = sqlite3.connect(source)
    try:
        destination = sqlite3.connect(target)
        try:
            origin.backup(destination)
        finally:
            destination.close()
    finally:
        origin.close()


def create_backup(settings, *, results_db, suffix: str = "", now: datetime | None = None) -> Path:
    """Yedeği yazar ve yolunu döndürür."""
    with _lock:
        return _create(settings, results_db=Path(results_db), suffix=suffix, now=now)


def _create(settings, *, results_db: Path, suffix: str, now: datetime | None) -> Path:
    moment = now or datetime.now()
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"vela-yedek-{moment:%Y-%m-%d-%H%M%S}{suffix}.zip"
    number = 2
    while path.exists():
        path = folder / f"vela-yedek-{moment:%Y-%m-%d-%H%M%S}{suffix}-{number}.zip"
        number += 1
    counts: dict[str, int] = {}
    warnings: list[str] = []

    def write(temporary: str) -> None:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, (kind, _, _) in ITEMS.items():
                source = item_path(name)
                if kind == "klasor":
                    files = _files(source)
                    for file in files:
                        archive.write(file, f"veri/{name}/{file.relative_to(source).as_posix()}")
                    counts[name] = len(files)
                else:
                    if source.is_file():
                        archive.write(source, f"veri/{name}")
                    counts[name] = int(source.is_file())
            if results_db.is_file():
                with tempfile.TemporaryDirectory() as scratch:
                    copy = Path(scratch) / DATABASE
                    try:
                        _copy_database(results_db, copy)
                    except sqlite3.Error as exc:  # bozuk veritabanı: dosya olduğu gibi saklanır, yedek yine alınır
                        warnings.append(f"Deneme veritabanı okunamadı ({exc}); dosya olduğu gibi yedeklendi.")
                        copy = results_db
                    archive.write(copy, f"veri/{DATABASE}")
                counts[DATABASE] = 1
            archive.writestr(SETTINGS_FILE, json.dumps(_settings(settings), ensure_ascii=False, indent=1))
            manifest = {"uygulama": APP, "bicim": FORMAT, "olusturma": moment.isoformat(timespec="seconds"),
                        "icerik": counts, "ayar_sayisi": len(_settings(settings)), "uyarilar": warnings}
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))

    atomic_write_with(path, write)
    return path


def list_backups() -> list[dict]:
    folder = backup_dir()
    if not folder.is_dir():
        return []
    found = []
    for path in folder.glob("*.zip"):
        stat = path.stat()
        found.append({"ad": path.name, "boyut": stat.st_size, "zaman": round(stat.st_mtime * 1000)})
    return sorted(found, key=lambda item: (item["zaman"], item["ad"]), reverse=True)


def _named(name: str) -> Path:
    """Yedek klasöründeki dosya; başka klasöre çıkan ad kabul edilmez."""
    if not name or name != Path(name).name or name in {".", ".."} or not name.endswith(".zip"):
        raise BackupError("Yedek adı geçersiz.")
    path = backup_dir() / name
    if not path.is_file():
        raise BackupError(f"Yedek bulunamadı: {name}")
    return path


def _target(entry: str) -> tuple[str, str] | None:
    """Girdi → (parça, parça içindeki göreli yol). manifest/ayarlar için None; bilinmeyen girdi hata."""
    if entry in {"manifest.json", SETTINGS_FILE}:
        return None
    pure = PurePosixPath(entry)
    if entry.startswith("/") or "\\" in entry or ":" in entry or any(part in {"", ".", ".."} for part in pure.parts):
        raise BackupError(f"Yedekte güvenli olmayan yol var: {entry}")
    if pure.parts[0] != "veri" or len(pure.parts) < 2:
        raise BackupError(f"Yedekte bilinmeyen dosya var: {entry}")
    rest = "/".join(pure.parts[1:])
    if rest == DATABASE or (rest in ITEMS and ITEMS[rest][0] == "dosya"):
        return rest, ""
    head = pure.parts[1]
    if head in ITEMS and ITEMS[head][0] == "klasor" and len(pure.parts) > 2:
        return head, "/".join(pure.parts[2:])
    raise BackupError(f"Yedekte bilinmeyen dosya var: {entry}")


def _check_room(total: int, *folders: Path) -> None:
    """Açılacak yedek diske sığmalı: geri yükleme yarıda kalırsa kayıtlar eksik kalırdı. Bir kopya denetim ve geçici
    dosya, bir kopya yerine konan kayıt içindir."""
    for folder in folders:
        while not folder.exists():
            folder = folder.parent
        if shutil.disk_usage(folder).free < 2 * total:
            raise BackupError("Yedeği açmak için diskte yeterli boş yer yok.")


def inspect(path: Path, *, uploaded: bool = False, target: Path | None = None,
            ) -> tuple[dict, dict[str, list[tuple[str, str]]]]:
    """Denetler; döner: (manifest, parça → [(girdi, göreli yol)]). `uploaded`: dosya başka yerden yüklendi, boyut
    sınırları da uygulanır. `target`: geri yüklenecek veritabanının klasörü (boş yer denetimi)."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError("Dosya bir Velmast yedeği değil (zip açılamadı).") from exc
    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        total = sum(info.file_size for info in infos)
        if uploaded and (len(infos) > MAX_ENTRIES or total > max(MAX_TOTAL_BYTES, MAX_RATIO * path.stat().st_size)):
            raise BackupError("Yedek çok büyük.")
        _check_room(total, Path(tempfile.gettempdir()), *([target] if target else []))
        try:
            manifest = json.loads(archive.read("manifest.json"))
        except (KeyError, ValueError) as exc:
            raise BackupError("Dosya bir Velmast yedeği değil (manifest.json yok).") from exc
    if not isinstance(manifest, dict) or manifest.get("uygulama") != APP:
        raise BackupError("Dosya bir Velmast yedeği değil.")
    if not isinstance(manifest.get("bicim"), int) or manifest["bicim"] > FORMAT:
        raise BackupError("Bu yedek Velmast'ın daha yeni bir sürümüyle alınmış; önce Velmast'ı güncelle.")
    content = manifest.get("icerik")
    if not isinstance(content, dict):
        raise BackupError("Yedeğin içerik listesi bozuk.")
    for name in content:
        if name not in ITEMS and name != DATABASE:
            raise BackupError(f"Yedekte bilinmeyen parça var: {name}")
    parts: dict[str, list[tuple[str, str]]] = {name: [] for name in content}
    for info in infos:
        target = _target(info.filename)
        if target is None:
            continue
        name, relative = target
        if name not in parts:
            raise BackupError(f"Yedekteki dosya içerik listesinde yok: {info.filename}")
        parts[name].append((info.filename, relative))
    if parts.get(DATABASE):
        _check_database(path, parts[DATABASE][0][0])
    return manifest, parts


def _extract(archive: zipfile.ZipFile, entry: str, target: Path) -> None:
    """Girdiyi parça parça yazar: büyük veritabanı belleğe alınmaz."""
    with archive.open(entry) as source, open(target, "wb") as out:
        shutil.copyfileobj(source, out, 1 << 20)


def _check_database(path: Path, entry: str) -> None:
    """Yedekteki deneme veritabanı sağlam bir SQLite dosyası olmalı (yoksa yarıda kalan geri yükleme olurdu)."""
    with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(path) as archive:
        copy = Path(scratch) / DATABASE
        _extract(archive, entry, copy)
        try:
            connection = sqlite3.connect(copy)
            try:
                ok = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            finally:
                connection.close()
        except sqlite3.Error:
            ok = False
    if not ok:
        raise BackupError("Yedekteki deneme veritabanı bozuk; bu yedek geri yüklenemez.")


def _replace_folder(archive: zipfile.ZipFile, entries: list[tuple[str, str]], folder: Path) -> None:
    """Klasörü yedekteki hâliyle değiştirir: önce yanına açılır, sonra yer değiştirilir."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(dir=folder.parent, prefix=f".{folder.name}-yeni-"))
    try:
        for entry, relative in entries:
            target = fresh / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(entry))
        old = None
        if folder.exists():
            old = folder.parent / f".{folder.name}-eski-{os.getpid()}-{threading.get_ident()}"
            shutil.rmtree(old, ignore_errors=True)
            folder.rename(old)
        fresh.rename(folder)
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
    finally:
        if fresh.exists():
            shutil.rmtree(fresh, ignore_errors=True)


def _restore_item(archive: zipfile.ZipFile, item: str, entries: list[tuple[str, str]], results_db: Path) -> None:
    if item == DATABASE:
        if not entries:
            return
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / DATABASE
            _extract(archive, entries[0][0], copy)
            results_db.parent.mkdir(parents=True, exist_ok=True)
            try:
                _copy_database(copy, results_db)
            except sqlite3.DatabaseError:  # şimdiki dosya bozuk: SQLite yazamaz, dosya yerine konur
                atomic_write_with(results_db, lambda temporary: shutil.copyfile(copy, temporary))
    elif ITEMS[item][0] == "klasor":
        _replace_folder(archive, entries, item_path(item))
    else:
        target = item_path(item)
        if entries:
            data = archive.read(entries[0][0])
            atomic_write_with(target, lambda temporary: Path(temporary).write_bytes(data))
        else:
            target.unlink(missing_ok=True)  # yedek alınırken bu dosya yoktu


def restore_backup(name: str, *, results_db, current_settings) -> dict:
    """Yedeği geri yükler. Döner: yedekteki ayarlar, parça sayıları ve önceki durumun yedeğinin adı."""
    with _lock:
        path = _named(name)
        manifest, parts = inspect(path, target=Path(results_db).parent)
        before = _create(current_settings, results_db=Path(results_db), suffix="-geri-yukleme-oncesi", now=None)
        with zipfile.ZipFile(path) as archive:
            try:
                settings = _settings(json.loads(archive.read(SETTINGS_FILE)))
            except (KeyError, ValueError):
                settings = {}
            # Veritabanı önce (en çok onda hata çıkar); yarıda kalırsa kullanıcıya önceki durumun yedeği söylenir.
            order = sorted(parts.items(), key=lambda pair: pair[0] != DATABASE)
            try:
                for item, entries in order:
                    _restore_item(archive, item, entries, Path(results_db))
            except Exception as exc:
                raise BackupError(f"Geri yükleme yarım kaldı ({exc}). Önceki durum {before.name} olarak saklandı; "
                                  "onu seçip geri yükleyebilirsin.") from exc
            finally:
                if records.linked_user():
                    records.link(None)  # hesapla eşitleme durur ve hangisinin kalacağı yeniden sorulur (G-981)
    counts = {item: len(entries) for item, entries in parts.items()}
    return {"ayarlar": settings, "icerik": counts, "onceki": before.name, "olusturma": manifest.get("olusturma")}


def save_upload(data: bytes, original: str = "") -> Path:
    """Başka yerden seçilen yedeği yedek klasörüne koyar (önce denetlenir; geçersizse yazılmaz)."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise BackupError("Dosya çok büyük.")
    stem = re.sub(r"[^0-9A-Za-z._-]+", "-", Path(original or "yedek").stem).strip("-.")[:60] or "yedek"
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        candidate = Path(scratch) / "yuklenen.zip"
        candidate.write_bytes(data)
        inspect(candidate, uploaded=True)
        path = folder / f"yuklenen-{datetime.now():%Y-%m-%d-%H%M%S}-{stem}.zip"
        number = 2
        while path.exists():
            path = folder / f"yuklenen-{datetime.now():%Y-%m-%d-%H%M%S}-{stem}-{number}.zip"
            number += 1
        os.replace(candidate, path)
    return path


class CreateRequest(BaseModel):
    ayarlar: dict = {}


class RestoreRequest(BaseModel):
    ad: str
    ayarlar: dict = {}


def register_backup_routes(app: FastAPI, *, check_own_page: Callable[[Request], None], results_db: str,
                           opener: Callable[[Path], None] | None = None) -> None:
    """`GET /api/yedek` (klasör ve liste), `POST /api/yedek` (yedek al), `POST /api/yedek/geri-yukle`,
    `POST /api/yedek/yukle?ad=` (ham zip gövdesi), `POST /api/yedek/klasor`. Yazanlar sadece kendi sayfamızdan."""
    opener = opener or open_folder

    @app.get("/api/yedek")
    def listing():
        return {"klasor": str(backup_dir().resolve()), "yedekler": list_backups()}

    @app.post("/api/yedek")
    def create(body: CreateRequest, request: Request):
        check_own_page(request)
        path = create_backup(body.ayarlar, results_db=results_db)
        return {"ad": path.name, "yol": str(path.resolve()), "boyut": path.stat().st_size}

    @app.post("/api/yedek/geri-yukle")
    def restore(body: RestoreRequest, request: Request):
        check_own_page(request)
        try:
            return restore_backup(body.ad, results_db=results_db, current_settings=body.ayarlar)
        except BackupError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/yedek/yukle")
    async def upload(request: Request, ad: str = Query("")):
        check_own_page(request)
        try:
            declared = int(request.headers.get("content-length") or 0)
        except ValueError:
            declared = 0
        if declared > MAX_UPLOAD_BYTES:
            raise HTTPException(400, "Dosya çok büyük.")
        data = await request.body()
        try:
            path = save_upload(data, ad)
        except BackupError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ad": path.name}

    @app.post("/api/yedek/klasor")
    def open_backup_folder(request: Request):
        check_own_page(request)
        folder = backup_dir().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            opener(folder)
        except Exception as exc:
            raise HTTPException(500, f"Klasör açılamadı: {exc}") from exc
        return {"klasor": str(folder)}
