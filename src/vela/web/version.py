"""Kurulu sürüm (06.12): ekranın altında "Vela · sürüm …" olarak görünür (`GET /api/surum`).

Kaynak koddan çalışırken son commit okunur (Git).
Kurulum klasörü `VELA_KURULUM_DIR` ile değişir (testler). Paketlenmiş programda (Vela.exe) sürüm programın
içindeki `surum.json`'dadır (`araclar/exe_olustur.py` yazar).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from vela import site_mode

# Kurulamayan yeni sürüm ve nedeni (G-1270), veri klasöründe. Dosyadadır: pencere, açık olan başka kopyanın sunucusunu
# kullanıyor olabilir.
UPDATE_PROBLEM_FILE = Path("guncelleme_sorunu.json")


def save_update_problem(tag: str, reason: str) -> None:
    try:
        UPDATE_PROBLEM_FILE.write_text(json.dumps({"surum": tag, "neden": reason}), encoding="utf-8")
    except OSError:
        pass


def update_problem(tag: str) -> str | None:
    """Bu sürüm bu bilgisayarda kurulamadıysa nedeni."""
    try:
        saved = json.loads(UPDATE_PROBLEM_FILE.read_text(encoding="utf-8"))
        return str(saved["neden"]) if saved["surum"] == tag else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def bundle_root() -> Path | None:
    """Paketlenmiş programın dosyaları (PyInstaller açar); kaynak koddan çalışırken None."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if getattr(sys, "frozen", False) and base else None


def install_root() -> Path:
    return Path(os.environ.get("VELA_KURULUM_DIR") or Path(__file__).resolve().parents[3])


def installed_version(root: Path | None = None) -> dict:
    """{"sha": kısa sha|None, "date": "YYYY-AA-GG"|None, "source": "exe"|"git"|None}; programda "built_at" de var.
    Site kipinde `site_mode.version` (G-1300)."""
    if site_mode.address() is not None:
        return site_mode.version()
    bundle = bundle_root()
    if bundle is not None:
        try:
            data = json.loads((bundle / "surum.json").read_text(encoding="utf-8"))
            built = {"built_at": data["built_at"]} if data.get("built_at") else {}
            return {"sha": str(data["sha"])[:7], "date": data.get("date") or None, "source": "exe", **built}
        except (OSError, ValueError, KeyError):
            return {"sha": None, "date": None, "source": "exe"}
    root = root or install_root()
    if (root / ".git").exists():
        try:
            out = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H %cs"], capture_output=True,
                                 text=True, timeout=5, check=True).stdout.split()
            return {"sha": out[0][:7], "date": out[1], "source": "git"}
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    return {"sha": None, "date": None, "source": None}


def made_with() -> dict[str, str]:
    """G-2123: sonuç kaydına yazılan iki alan: veri paketi (`pack_sync.data_version`) ve program sürümü ("<sha> <gün>")."""
    from vela.data import pack_sync

    now = installed_version()
    return {"data_version": pack_sync.data_version(), "app_version": " ".join(filter(None, (now["sha"], now["date"]))) or "yok"}


def finished_with(made: dict[str, str]) -> dict[str, str]:
    """`made_with()` test başlarken alınır. Test sürerken fiyat paketi değiştiyse ikisi de yazılır ("<ilk> → <son>"):
    hangisinden okunduğu bilinemez."""
    from vela.data import pack_sync

    now = pack_sync.data_version()
    return made if now == made["data_version"] else {**made, "data_version": f"{made['data_version']} → {now}"}


def _fetch_json(url: str) -> dict:
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "Vela", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def update_status(fetch_json=_fetch_json) -> dict:
    """Ayarlar → "Güncellemeleri denetle" (10.12). {"durum": "yeni", "surum": etiket, varsa "neden" ve "indir"} | "guncel" | "ulasilamadi" |
    "yok" (site kipi: sunucuda güncellenir) | "kaynak" (Vela.exe değil: kaynak koddan çalışıyor, Git ile güncellenir; GitHub'a sorulmaz).
    Yeni sürüm burada indirilmez: Vela.exe açılışta kendini günceller (`masaustu.run_app`)."""
    if site_mode.address() is not None:
        return {"durum": "yok"}
    bundle = bundle_root()
    if bundle is None:
        return {"durum": "kaynak"}
    from vela.web import masaustu_guncelle as mg

    try:
        release = mg.latest_release(fetch_json)
    except Exception:
        return {"durum": "ulasilamadi"}
    found = mg.check_for_update(mg.bundle_version(bundle), lambda url: release, mg.bundle_built_at(bundle))
    if not found:
        return {"durum": "guncel"}
    reason = update_problem(found["tag"])
    return {"durum": "yeni", "surum": found["tag"], **({"neden": reason, "indir": mg.LATEST_EXE_URL} if reason else {})}
