"""Hata kaydı (G-185, 11.12 Yağız: beta için çökme ve hataların kaydı).

Sunucudaki yakalanmamış hatalar (istek sırasında, arka plan iş parçacığında) ve arayüzdeki JavaScript hataları bu
bilgisayarda tek dosyaya yazılır: `veri/hatalar.jsonl` (`VELA_HATA_DOSYASI` ile değişir; Vela.exe'de veri klasörü
`%LOCALAPPDATA%\\Vela` altında). Her satır bir JSON kaydı: zaman (UTC), kaynak (sunucu/arayuz), mesaj, ayrıntı
(yığın izi), yer, sürüm. Dışarı hiçbir şey gönderilmez; kullanıcı Ayarlar → Hata kaydı'nda görür, kopyalar ya da
klasörü açar.

- Dosya `MAX_BYTES`'ı geçince en yeni kayıtların yarı boyutu kalır (sınırsız büyümez).
- Anahtar, token ve şifreye benzeyen değerler yazılmadan önce `***` olur (kayıt paylaşılabilsin).
- Bilinen hatalar (HTTPException: "sembol yok" gibi) yazılmaz; sadece beklenmeyenler.
- Sorun raporu (G-919): `POST /api/hatalar/rapor` kaydı, açılış günlüğünün sonunu ve bilgisayar bilgisini tek metin
  dosyasına yazar ve klasörünü açar; paylaşan kullanıcıdır. Kopyalanan metinde ve raporda kullanıcı adı gizlenir.
- Arayüzden gelen kayıtlar sadece kendi sayfamızdan (`check_own_page`) ve dakikada `report_limit` taneyle kabul edilir.
"""

from __future__ import annotations

import functools
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import traceback
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from vela.data.atomic import atomic_write_text

DEFAULT_PATH = Path("veri") / "hatalar.jsonl"
MAX_BYTES = 512_000
MAX_FIELD = 8000
REPORT_LIMIT = 30  # arayüzden dakikada en çok bu kadar kayıt (hata döngüsü dosyayı doldurmasın)
REPORT_NAME = "sorun-raporu.txt"
REPORT_ENTRIES = 200
REPORT_LOG_LINES = 200  # açılış günlüğünün son satırları
STARTUP_LOG = Path("vela_gunluk.txt")  # `masaustu` yazar; program veri klasöründe çalışır
SOURCE_NAMES = {"sunucu": "sunucu", "arayuz": "arayüz"}

_lock = threading.Lock()
_SECRET_NAME = r"[A-Za-z0-9_\-]*(?:api[_\-]?key|apikey|secret|password|passwd|token|anahtar|sifre|şifre)[A-Za-z0-9_\-]*"
_SECRETS = (  # (desen, yerine); hata sınıfı adları (KeyError) eşleşmez, sadece bilinen gizli değer adları
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "***"),  # Google/Gemini anahtarı
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[0-9A-Za-z_]{20,}"), "***"),  # GitHub token
    (re.compile(r"(?i)\b(bearer|basic)\s+[0-9A-Za-z._\-+/=]{8,}"), r"\1 ***"),
    # GEMINI_API_KEY=x, password='x', {'api_key': 'x'}, {"token": "x"}, token=x
    (re.compile(r"(?i)([\"']?\b" + _SECRET_NAME + r"[\"']?\s*[=:]\s*[\"']?)[^\"'\s&,;}]+"), r"\1***"),
    (re.compile(r"(?i)([?&](?:key|token|api_key|apikey|access_token)=)[^&\s\"']+"), r"\1***"),
)


def log_path() -> Path:
    return Path(os.environ.get("VELA_HATA_DOSYASI") or DEFAULT_PATH)


def redact(text: str) -> str:
    """Anahtar, token ve şifreye benzeyen değerleri `***` yapar; adı (ör. GEMINI_API_KEY=) kalır."""
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


_USER_FOLDER = re.compile(r"((?:\b[A-Za-z]:[\\/]+Users[\\/]+)|(?:(?<![\w/])/(?:home|Users)/))[^\\/\"'\n:*?<>|]+(?=[\\/])")


def hide_user(text: str) -> str:
    """Yollardaki kullanıcı adı `***` olur (Windows kullanıcı adı çoğu zaman kişinin adıdır)."""
    return _USER_FOLDER.sub(r"\1***", text)


def _clean(value, limit: int = MAX_FIELD) -> str:
    # Yarım kalmış emoji (tek vekil karakter) UTF-8'e yazılamaz: "?" olur.
    text = redact(str(value or "").encode("utf-8", "replace").decode("utf-8"))
    return text if len(text) <= limit else text[:limit] + "…"


@functools.lru_cache(maxsize=1)  # git kurulumunda sürüm `git log` çalıştırır: her hatada değil, bir kez
def _version() -> str | None:
    try:
        from vela.web.version import installed_version

        info = installed_version()
        return " ".join(str(part) for part in (info.get("date"), info.get("sha")) if part) or None
    except Exception:
        return None


def record(source: str, message, detail="", *, where="", now: datetime | None = None) -> dict:
    """Bir kayıt ekler ve döndürür. Yazılamazsa (disk dolu) sessizce geçer: hata kaydı programı düşürmez."""
    entry = {
        "zaman": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kaynak": source if source in SOURCE_NAMES else "sunucu",
        "mesaj": _clean(message, 2000),
        "ayrinti": _clean(detail),
        "yer": _clean(where, 300),
        "surum": _version(),
    }
    path = log_path()
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line)
            if path.stat().st_size > MAX_BYTES:
                _trim(path)
        except Exception:  # hata kaydı yeni hata doğurmasın (disk dolu, izin yok…)
            pass
    return entry


def _trim(path: Path) -> None:
    """En yeni satırlardan `MAX_BYTES`'ın yarısına sığanları bırakır."""
    kept: list[str] = []
    size = 0
    for line in reversed(path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)):
        size += len(line.encode("utf-8"))
        if size > MAX_BYTES // 2:
            break
        kept.append(line)
    atomic_write_text(path, "".join(reversed(kept)), newline="")


def read_entries(limit: int = 200) -> list[dict]:
    """En yeni önce; bozuk satır atlanır."""
    path = log_path()
    with _lock:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
    entries: list[dict] = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
        if len(entries) >= limit:
            break
    return entries


def count_entries() -> int:
    """Kayıttaki okunabilir satır sayısı."""
    return len(read_entries(limit=10**9))


def clear() -> None:
    with _lock:
        log_path().unlink(missing_ok=True)


def as_text(entries: list[dict]) -> str:
    """Kopyalanıp paylaşılacak düz metin (en yeni önce)."""
    blocks = []
    for entry in entries:
        head = f"{entry.get('zaman', '')} [{SOURCE_NAMES.get(entry.get('kaynak'), entry.get('kaynak'))}]"
        if entry.get("surum"):
            head += f" sürüm {entry['surum']}"
        if entry.get("yer"):
            head += f" · {entry['yer']}"
        body = [head, entry.get("mesaj", "")]
        if entry.get("ayrinti"):
            body.append(entry["ayrinti"].rstrip())
        blocks.append("\n".join(body))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _system_lines() -> list[str]:
    from vela.data import pack_sync
    from vela.research.keys import load_keys

    pack = pack_sync.status()
    return [f"Sürüm: {_version() or 'bilinmiyor'}",
            f"Sistem: {platform.platform()} ({platform.machine()})",
            f"Python: {platform.python_version()}, {'Windows programı' if getattr(sys, 'frozen', False) else 'kaynak kod'}",
            f"Veri anahtarı kayıtlı mı: {'evet' if pack['anahtar'] else 'hayır'}, veri paketi: {pack['tarih'] or 'yok'}"
            + (f", son hata: {pack['hata']}" if pack["hata"] else ""),
            f"Gemini anahtarı kayıtlı mı: {'evet' if any(load_keys().values()) else 'hayır'}"]


def report_text(now: datetime | None = None) -> str:
    """Sorun raporu: bilgisayar bilgisi, kayıtlı hatalar ve açılış günlüğünün sonu. Anahtarların kendisi yazılmaz."""
    try:
        system = _system_lines()
    except Exception as exc:  # rapor tam da bozuk bir kurulumda gerekir
        system = [f"Bilgisayar bilgisi okunamadı: {type(exc).__name__}: {exc}"]
    try:
        startup = STARTUP_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-REPORT_LOG_LINES:]
    except OSError:
        startup = []
    parts = [f"Adiutorius sorun raporu · {(now or datetime.now(UTC)).strftime('%Y-%m-%d %H:%M')} UTC", *system,
             "", "=== Kayıtlı hatalar (en yeni önce) ===", as_text(read_entries(REPORT_ENTRIES)) or "Kayıtlı hata yok.",
             "", "=== Açılış günlüğünün sonu ===", "\n".join(startup) or "Günlük yok."]
    return hide_user(redact("\n".join(parts))) + "\n"


def _exception_text(exc_type, exc, tb) -> tuple[str, str]:
    message = f"{exc_type.__name__}: {exc}" if str(exc) else exc_type.__name__
    return message, "".join(traceback.format_exception(exc_type, exc, tb))


def install_hooks() -> None:
    """Ana akışta ve iş parçacıklarında yakalanmayan hataları da yazar; önceki kanca da çalışmaya devam eder
    (pencereli programda vela_gunluk.txt'ye yazan varsayılan davranış). İkinci çağrı bir şey değiştirmez."""
    if not getattr(sys.excepthook, "_vela_hata", False):
        previous_main = sys.excepthook

        def main_hook(exc_type, exc, tb):
            if not issubclass(exc_type, KeyboardInterrupt):
                record("sunucu", *_exception_text(exc_type, exc, tb), where="ana akış")
            previous_main(exc_type, exc, tb)

        main_hook._vela_hata = True
        sys.excepthook = main_hook

    if not getattr(threading.excepthook, "_vela_hata", False):
        previous_thread = threading.excepthook

        def thread_hook(args):
            if args.exc_type is not SystemExit:
                name = getattr(args.thread, "name", "") or ""
                record("sunucu", *_exception_text(args.exc_type, args.exc_value, args.exc_traceback),
                       where=f"iş parçacığı {name}".strip())
            previous_thread(args)

        thread_hook._vela_hata = True
        threading.excepthook = thread_hook


def open_folder(path: Path) -> None:
    """Klasörü dosya gezgininde açar (Windows: Gezgin; macOS: Finder; Linux: xdg-open)."""
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606  (sadece bu bilgisayardaki kendi klasörümüz)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class FrontendReport(BaseModel):
    mesaj: str
    ayrinti: str = ""
    yer: str = ""


def register_error_log_routes(app: FastAPI, *, check_own_page: Callable[[Request], None],
                              opener: Callable[[Path], None] | None = None, report_limit: int = REPORT_LIMIT) -> None:
    """`GET /api/hatalar`, `GET /api/hatalar/metin`, `POST /api/hatalar` (arayüz), `DELETE /api/hatalar`,
    `POST /api/hatalar/klasor`. Ayrıca beklenmeyen istek hatalarını yazan ara katman."""
    opener = opener or open_folder
    recent: deque[float] = deque()
    recent_guard = threading.Lock()

    @app.middleware("http")
    async def log_unhandled(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:  # HTTPException buraya gelmez (FastAPI kendisi cevaplar)
            record("sunucu", *_exception_text(type(exc), exc, exc.__traceback__),
                   where=f"{request.method} {request.url.path}")
            raise

    @app.get("/api/hatalar")
    def list_errors(limit: int = 200):
        entries = read_entries(limit=max(1, min(limit, 1000)))
        return {"kayitlar": entries, "sayi": len(entries), "toplam": count_entries(), "dosya": str(log_path())}

    @app.get("/api/hatalar/metin", response_class=PlainTextResponse)
    def errors_text():
        return PlainTextResponse(hide_user(as_text(read_entries(limit=1000))))

    @app.post("/api/hatalar")
    def report(body: FrontendReport, request: Request):
        check_own_page(request)
        now = time.monotonic()
        with recent_guard:
            while recent and now - recent[0] > 60:
                recent.popleft()
            if len(recent) >= report_limit:
                raise HTTPException(429, "Çok fazla hata kaydı; bir dakika sonra yeniden yazılır.")
            recent.append(now)
        record("arayuz", body.mesaj, body.ayrinti, where=body.yer)
        return {"tamam": True}

    @app.delete("/api/hatalar")
    def clear_errors(request: Request):
        check_own_page(request)
        clear()
        return {"tamam": True}

    @app.post("/api/hatalar/rapor")
    def save_report(request: Request):
        check_own_page(request)
        path = log_path().parent.resolve() / REPORT_NAME
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(path, "\ufeff" + report_text())  # BOM: Not Defteri Türkçe harfleri doğru açar
        except OSError as exc:
            raise HTTPException(500, f"Rapor yazılamadı: {exc}") from exc
        try:
            opener(path.parent)
        except Exception:  # klasör açılamasa da rapor yazıldı; yeri ekranda
            return {"dosya": str(path), "acildi": False}
        return {"dosya": str(path), "acildi": True}

    @app.post("/api/hatalar/klasor")
    def open_errors_folder(request: Request):
        check_own_page(request)
        folder = log_path().parent.resolve()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            opener(folder)
        except Exception as exc:
            raise HTTPException(500, f"Klasör açılamadı: {exc}") from exc
        return {"klasor": str(folder)}
