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


def _saved() -> dict:
    """Dosyanın içi; dosya yoksa ya da bozuksa boş (bozuk dosya kapıyı açmaz)."""
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def link_key() -> str | None:
    """Açık bağlantının anahtarı; kapalıysa ya da dosya bozuksa None."""
    key = _saved().get("anahtar")
    return key if isinstance(key, str) and len(key) >= 32 else None


def added_by_hand() -> bool | None:
    """Kurulum metni kullanıcıya gösterildi mi (G-1780)? None: anahtar bu bilgiyi yazmayan eski sürümden."""
    return _saved().get("elle")


def turn_on(*, by_hand: bool | None = None) -> str:
    """Bağlantıyı açar; zaten açıksa anahtar değişmez (kurulmuş bağlantı bozulmasın). `by_hand`: `added_by_hand` değeri."""
    key = link_key()
    if key is None:
        key, by_hand = secrets.token_urlsafe(32), bool(by_hand)
    elif by_hand is None or by_hand == added_by_hand():
        return key
    atomic_write_text(_path(), json.dumps({"anahtar": key, "elle": by_hand}))
    return key


def turn_off() -> None:
    _path().unlink(missing_ok=True)


def accepts(authorization: str | None) -> bool:
    """`Authorization: Bearer <anahtar>` başlığı doğru mu?"""
    key = link_key()
    return key is not None and hmac.compare_digest((authorization or "").encode(), f"Bearer {key}".encode())
