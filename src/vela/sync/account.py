"""Hesap: buluta (Supabase) giriş, çıkış, oturum yenileme ve hesap silme (G-942). Kurulum: `bulut/KURULUM.md`.

- Hesap isteğe bağlıdır; `PROJECT_URL` ve `PUBLISHABLE_KEY` boşken bölüm hiç görünmez ve hiçbir istek gitmez.
- Şifre saklanmaz, kaydedilmez. Kalan tek şey yenileme jetonudur: `veri/oturum.json` (`VELA_OTURUM_DOSYASI`), Windows'un
  kullanıcı hesabına bağlı şifrelemesiyle (DPAPI); başka kullanıcı ya da bilgisayar açamaz. Windows dışında dosyaya
  yazılmaz: oturum program kapanınca biter.
- Jeton her yenilemede değişir (eskisi geçersiz olur): yenisi kullanılmadan önce dosyaya yazılır.
- Sunucuya ulaşılamaması çıkış sayılmaz; oturum sadece sunucu jetonu açıkça reddederse biter.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from vela.data.atomic import atomic_write_text

# İkisi de gizli değildir: kişileri veritabanındaki erişim kuralları ayırır (bulut/001_kayitlar.sql).
PROJECT_URL = ""
PUBLISHABLE_KEY = ""
DEFAULT_PATH = Path("veri") / "oturum.json"
TIMEOUT = 15
EARLY = 60  # erişim jetonu bitmeden bu kadar saniye önce yenilenir
ENDED = {"refresh_token_not_found", "refresh_token_already_used", "session_not_found", "session_expired",
         "user_not_found", "user_banned"}
LOGIN_ERRORS = {
    "invalid_credentials": "E-posta ya da şifre yanlış.",
    "email_not_confirmed": "Bu hesap henüz onaylanmamış.",
    "user_banned": "Bu hesap kapatılmış.",
}


class AccountError(ValueError):
    """Mesaj kullanıcıya gösterilir."""


class CloudUnreachable(AccountError):
    """Geçici: internet yok ya da sunucu cevap vermiyor. Oturum durur."""


class _Refused(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(f"{status} {code}")
        self.code = code


@dataclass
class _Session:
    user: str
    email: str
    refresh: str
    access: str = ""
    expires: float = 0.0  # time.monotonic


def base_url() -> str:
    return (os.environ.get("VELA_BULUT_ADRESI") or PROJECT_URL).rstrip("/")


def _key() -> str:
    return os.environ.get("VELA_BULUT_ANAHTARI") or PUBLISHABLE_KEY


def configured() -> bool:
    parts = urlsplit(base_url())
    return bool(_key()) and (parts.scheme == "https" or parts.hostname == "127.0.0.1")


def session_path() -> Path:
    return Path(os.environ.get("VELA_OTURUM_DOSYASI") or DEFAULT_PATH)


def _dpapi(name: str, data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(data, len(data))
    source, result = Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p)), Blob()
    call = getattr(ctypes.WinDLL("crypt32", use_last_error=True), name)
    call.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                     wintypes.DWORD, ctypes.POINTER(Blob)]
    call.restype = wintypes.BOOL
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):  # 1: pencere açma
        raise OSError(ctypes.get_last_error(), name)
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(result.data)


def can_store() -> bool:
    return sys.platform == "win32"


def protect(data: bytes) -> bytes:
    return _dpapi("CryptProtectData", data)


def unprotect(data: bytes) -> bytes:
    return _dpapi("CryptUnprotectData", data)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # jeton başka bir adrese gitmesin


_opener = urllib.request.build_opener(_NoRedirect)


def _request(path: str, body: dict, token: str = "") -> dict:
    headers = {"apikey": _key(), "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(base_url() + path, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with _opener.open(request, timeout=TIMEOUT) as response:
            raw = response.read()
        answer = json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        with error:
            if error.code == 429:
                raise AccountError("Çok fazla deneme yapıldı. Birkaç dakika sonra yeniden dene.") from None
            if not 400 <= error.code < 500:
                raise CloudUnreachable("Hesap sunucusu şu an cevap vermiyor. Biraz sonra yeniden dene.") from None
            try:
                details = json.loads(error.read())
                code = str(details.get("error_code") or details.get("code") or "")
            except (OSError, ValueError, AttributeError):
                code = ""
            raise _Refused(error.code, code) from None
    except (OSError, ValueError):  # URLError, zaman aşımı, yarım kalan cevap
        raise CloudUnreachable("Hesap sunucusuna ulaşılamadı. İnternet bağlantısını kontrol et.") from None
    return answer if isinstance(answer, dict) else {}


class Account:
    def __init__(self):
        self._lock = threading.RLock()
        self._source: tuple[str, Path] | None = None  # oturumun okunduğu yer
        self._session: _Session | None = None
        self._ended = False  # sunucu oturumu bitirdi: kullanıcıya bir kez nedeni yazılır

    def status(self) -> dict:
        with self._lock:
            session = self._load() if configured() else None
            return {"acik": configured(), "eposta": session.email if session else None, "kalici": can_store(),
                    "sona_erdi": self._ended and session is None}

    def login(self, email: str, password: str) -> None:
        self._need_cloud()
        with self._lock:
            self._load()
            self._keep(self._password_login(email, password))
            self._ended = False

    def logout(self) -> None:
        """Bu bilgisayardaki oturumu kapatır; sunucuya ulaşılamasa da yerelde biter."""
        self._need_cloud()
        with self._lock:
            if self._load() is None:
                return
            try:
                _request("/auth/v1/logout?scope=local", {}, self.access_token())
            except (AccountError, _Refused):
                pass
            self._forget()
            self._ended = False

    def delete(self, password: str) -> None:
        """Hesabı ve buluttaki bütün kayıtlarını siler. Şifre yeniden istenir: açık kalan bilgisayardan silinemesin."""
        self._need_cloud()
        with self._lock:
            session = self._load()
            if session is None:
                raise AccountError("Önce giriş yap.")
            fresh = self._password_login(session.email, password)
            if fresh.user != session.user:
                raise AccountError("Bu e-posta artık başka bir hesaba ait. Çıkış yapıp yeniden gir.")
            try:
                _request("/rest/v1/rpc/hesabimi_sil", {}, fresh.access)
            except _Refused as error:
                raise AccountError(f"Hesap silinemedi ({error}).") from None
            self._forget()

    def access_token(self) -> str:
        """Geçerli erişim jetonu; gerekirse yeniler. Oturum yoksa ya da bittiyse `AccountError`."""
        self._need_cloud()
        with self._lock:
            session = self._load()
            if session is None:
                raise AccountError("Önce giriş yap.")
            if time.monotonic() < session.expires - EARLY:
                return session.access
            try:
                answer = _request("/auth/v1/token?grant_type=refresh_token", {"refresh_token": session.refresh})
            except _Refused as error:
                if error.code not in ENDED:
                    raise CloudUnreachable(f"Oturum yenilenemedi ({error}).") from None
                self._forget()
                self._ended = True
                raise AccountError("Oturum sona erdi. Yeniden giriş yap.") from None
            self._keep(self._read(answer))
            return self._session.access

    @staticmethod
    def _need_cloud() -> None:
        if not configured():
            raise AccountError("Hesap özelliği bu sürümde kapalı.")

    def _password_login(self, email: str, password: str) -> _Session:
        if not email.strip() or not password:
            raise AccountError("E-posta ve şifreyi yaz.")
        try:
            return self._read(_request("/auth/v1/token?grant_type=password", {"email": email.strip(), "password": password}))
        except _Refused as error:
            raise AccountError(LOGIN_ERRORS.get(error.code) or f"Giriş yapılamadı ({error}).") from None

    @staticmethod
    def _read(answer: dict) -> _Session:
        try:
            return _Session(answer["user"]["id"], answer["user"].get("email") or "", answer["refresh_token"],
                            answer["access_token"], time.monotonic() + float(answer["expires_in"]))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise CloudUnreachable("Hesap sunucusundan beklenmeyen bir cevap geldi.") from None

    def _load(self) -> _Session | None:
        source = (base_url(), session_path())
        if source != self._source:
            self._source, self._session, self._ended = source, None, False
            if can_store():
                try:
                    saved = json.loads(unprotect(base64.b64decode(json.loads(source[1].read_text("utf-8"))["oturum"])))
                    if saved["adres"] == source[0]:
                        self._session = _Session(saved["kullanici"], saved["eposta"], saved["jeton"])
                except (OSError, ValueError, KeyError, TypeError):
                    pass  # dosya yok, bozuk ya da başka bilgisayarın: giriş istenir
        return self._session

    def _keep(self, session: _Session) -> None:
        self._session = session
        if can_store():
            text = json.dumps({"adres": base_url(), "kullanici": session.user, "eposta": session.email,
                               "jeton": session.refresh})
            atomic_write_text(session_path(), json.dumps({"oturum": base64.b64encode(protect(text.encode())).decode()}))

    def _forget(self) -> None:
        self._session = None
        session_path().unlink(missing_ok=True)
