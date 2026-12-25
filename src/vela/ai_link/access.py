"""Yapay zekâ bağlantısının anahtarı (G-1550).

Dosya varsa bağlantı açıktır; kapatınca dosya silinir ve eski anahtar bir daha geçmez. Anahtar yedeğe ve hesap
eşitlemesine girmez (`web/backup.py` ve `sync/records.py` bu dosyayı bilmez).
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
from pathlib import Path

from vela.data.atomic import atomic_write_text

DEFAULT_PATH = Path("veri") / "yapay_zeka_baglantisi.json"


def _path() -> Path:
    return Path(os.environ.get("VELA_YAPAY_ZEKA_DOSYASI") or DEFAULT_PATH)


def link_key() -> str | None:
    """Açık bağlantının anahtarı; kapalıysa ya da dosya bozuksa None (bozuk dosya kapıyı açmaz)."""
    try:
        key = json.loads(_path().read_text(encoding="utf-8"))["anahtar"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return key if isinstance(key, str) and len(key) >= 32 else None


def turn_on() -> str:
    """Bağlantıyı açar; zaten açıksa anahtar değişmez (kurulmuş bağlantı bozulmasın)."""
    key = link_key()
    if key is None:
        key = secrets.token_urlsafe(32)
        atomic_write_text(_path(), json.dumps({"anahtar": key}))
    return key


def turn_off() -> None:
    _path().unlink(missing_ok=True)


def accepts(authorization: str | None) -> bool:
    """`Authorization: Bearer <anahtar>` başlığı doğru mu?"""
    key = link_key()
    return key is not None and hmac.compare_digest((authorization or "").encode(), f"Bearer {key}".encode())
