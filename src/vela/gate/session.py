"""Oturum çerezi: kim olduğu ve ne zaman girdiği, sunucunun anahtarıyla imzalı (HMAC-SHA256).

Çerezde şifre ya da hesap jetonu yoktur. Çerezin adı `__Host-` ile başlar: tarayıcı onu yalnız https ile ve yalnız bu adresten
kabul eder, komşu alt adres (ör. robot.velmast.com) üstüne yazamaz. Çıkış yapılan oturumun numarası diske yazılır; çerezin
kopyası, kapı yeniden başlasa da işe yaramaz.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("vela.kapi")

COOKIE = "__Host-vela-oturum"
LANGUAGE_COOKIE = "__Host-vela-dil"  # giriş sayfasında seçilen dil; imzasızdır, yalnız sayfanın dilini belirler
DAYS = 30
SECONDS = DAYS * 24 * 3600
CLOCK_SKEW = 60
MIN_KEY_BYTES = 32
USER = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # Supabase kimliği; kutu ve dosya adı bundan kurulur
SESSION_ID = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class Session:
    user: str
    id: str
    started: int  # saniye


class Sessions:
    def __init__(self, key: bytes, folder: Path):
        if len(key) < MIN_KEY_BYTES:
            raise ValueError(f"Kapının çerez anahtarı en az {MIN_KEY_BYTES} bayt olmalı.")
        self._key, self._ended = key, folder
        self._ended_now: set[str] = set()  # dosya yazılamasa da kapı kapanana kadar biter
        folder.mkdir(parents=True, exist_ok=True)

    def _sign(self, purpose: str, text: str) -> str:
        return hmac.new(self._key, f"{purpose}:{text}".encode(), hashlib.sha256).hexdigest()

    def box_mark(self, user: str) -> str:
        """Kişinin kutusunun sayfaya verilen işareti: açık kalmış eski sekme başka kişinin kutusuna istek atamasın."""
        return self._sign("kutu", user)[:24]

    def start(self, user: str, now: float) -> str:
        """Yeni oturumun çerez değeri."""
        if not USER.fullmatch(user):
            raise ValueError("Beklenmeyen hesap kimliği.")
        content = json.dumps([user, secrets.token_hex(16), int(now)])
        body = base64.urlsafe_b64encode(content.encode()).decode()
        return f"{body}.{self._sign('oturum', body)}"

    def read(self, value: str, now: float) -> Session | None:
        """Çerezin oturumu; imza tutmuyorsa, süresi dolmuşsa ya da oturum bitirilmişse None."""
        body, _, signature = value.partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign("oturum", body).encode()):
            return None
        try:
            user, session_id, started = json.loads(base64.urlsafe_b64decode(body))
        except (ValueError, TypeError, binascii.Error):
            return None
        if not USER.fullmatch(user) or not SESSION_ID.fullmatch(session_id):
            return None
        if not -CLOCK_SKEW <= now - started < SECONDS or self._has_ended(session_id):
            return None
        return Session(user, session_id, started)

    def _has_ended(self, session_id: str) -> bool:
        return session_id in self._ended_now or (self._ended / session_id).exists()

    def end(self, session: Session, now: float) -> None:
        self._ended_now.add(session.id)
        try:
            (self._ended / session.id).write_text(str(int(now)), encoding="utf-8")
        except OSError as error:  # disk dolu: çıkış yine tamamlanır
            log.error("Biten oturum yazılamadı: %s", type(error).__name__)
        for path in self._ended.iterdir():  # süresi zaten dolmuş çerezlerin kaydı gerekmez
            try:
                if now - int(path.read_text(encoding="utf-8")) > SECONDS + CLOCK_SKEW:
                    path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass


def cookie_value(headers: list[tuple[bytes, bytes]], wanted: str = COOKIE) -> str:
    """İstekteki çerezin değeri; ad verilmezse oturum çerezi. Aynı adla birden çok değer gelirse hiçbiri kabul edilmez."""
    found = []
    for name, value in headers:
        if name == b"cookie":
            for part in value.decode("latin-1").split(";"):
                key, _, text = part.strip().partition("=")
                if key == wanted:
                    found.append(text)
    return found[0] if len(found) == 1 else ""


def set_cookie(value: str) -> str:
    return f"{COOKIE}={value}; Path=/; Max-Age={SECONDS}; HttpOnly; Secure; SameSite=Lax"


def language_cookie(language: str) -> str:
    return f"{LANGUAGE_COOKIE}={language}; Path=/; Max-Age={365 * 24 * 3600}; HttpOnly; Secure; SameSite=Lax"


def delete_cookie() -> str:
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"
