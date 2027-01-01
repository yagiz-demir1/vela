"""Hesap: buluta (Supabase) üye olma (G-1130), giriş, çıkış, oturum yenileme ve hesap silme (G-942). Kurulum: `bulut/KURULUM.md`.

- Hesap isteğe bağlıdır; `PROJECT_URL` ve `PUBLISHABLE_KEY` boşken bölüm hiç görünmez ve hiçbir istek gitmez.
- Şifre saklanmaz, kaydedilmez. Kalan tek şey yenileme jetonudur: `veri/oturum.json` (`VELA_OTURUM_DOSYASI`), Windows'un
  kullanıcı hesabına bağlı şifrelemesiyle (DPAPI); başka kullanıcı ya da bilgisayar açamaz. Windows dışında dosyaya
  yazılmaz: oturum program kapanınca biter. Site kipinde (G-1326) kişinin klasörüne yazılır, yalnız kutunun kullanıcısı
  okur (0600); şifrelenmez, çünkü anahtarı da aynı kutuda dururdu.
- Jeton her yenilemede değişir (eskisi geçersiz olur): yenisi kullanılmadan önce dosyaya yazılır.
- Dosya her kullanımda yeniden okunur: programın ikinci bir kopyası jetonu yenilemiş ya da çıkış yapmış olabilir.
- Sunucuya ulaşılamaması çıkış sayılmaz; oturum sadece sunucu jetonu açıkça reddederse biter.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from vela import site_mode
from vela.data.atomic import atomic_write_text
from vela.data.private_repo import NOT_APPROVED

# İkisi de gizli değildir: kişileri veritabanındaki erişim kuralları ayırır (bulut/001_kayitlar.sql).
PROJECT_URL = "https://catramipwpalaucyyfjl.supabase.co"
PUBLISHABLE_KEY = "sb_publishable_WwkAbFjcAFbhCfzGDg8NNA_4hXNdGMs"
DEFAULT_PATH = Path("veri") / "oturum.json"
TIMEOUT = 15
EARLY = 60  # erişim jetonu bitmeden bu kadar saniye önce yenilenir
ENDED = {"refresh_token_not_found", "refresh_token_already_used", "session_not_found", "session_expired",
         "user_not_found", "user_banned"}
DATA_ERRORS = {  # bulut/veri.ts'nin cevapları (G-983)
    "anahtar_yok": "Veri paketi hesapla henüz açılmamış (kurulum: bulut/KURULUM.md).",
    "anahtar_gecersiz": "Sunucudaki veri anahtarının süresi dolmuş ya da izni yok; programı yöneten kişi yenilemeli.",
    "NOT_FOUND": "Veri paketi hesapla henüz açılmamış (kurulum: bulut/KURULUM.md).",
    "onay_yok": NOT_APPROVED,
}
MIN_PASSWORD, MAX_PASSWORD_BYTES = 8, 72  # üst sınır sunucunun
SIGNUP_ERRORS = {
    "user_already_exists": "Bu e-postayla bir hesap var. Giriş yap.",
    "email_exists": "Bu e-postayla bir hesap var. Giriş yap.",
    "weak_password": "Bu şifre çok zayıf. Daha uzun bir şifre seç.",
    "email_address_invalid": "Bu e-posta adresi geçerli değil.",
    "validation_failed": "Bu e-posta adresi geçerli değil.",
    "signup_disabled": "Yeni üyelik şu an kapalı.",
    "email_provider_disabled": "Yeni üyelik şu an kapalı.",
    "email_address_not_authorized": "Yeni üyelik şu an kapalı.",  # posta onayı açık kalmış: ücretsiz sunucu yollamaz
}
LOGIN_ERRORS = {
    "invalid_credentials": "E-posta ya da şifre yanlış.",
    "email_not_confirmed": "Bu hesap henüz onaylanmamış.",
    "user_banned": "Bu hesap kapatılmış.",
}


class AccountError(ValueError):
    """Mesaj kullanıcıya gösterilir."""


class WrongPassword(AccountError):
    """Sunucu e-posta ve şifreyi kabul etmedi (bağlantı hatası değil)."""


class CloudUnreachable(AccountError):
    """Geçici: internet yok ya da sunucu cevap vermiyor. Oturum durur."""

    status = 0  # sunucu cevap verdiyse HTTP kodu


class _Refused(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code


@dataclass
class _Session:
    user: str
    email: str
    refresh: str
    access: str = ""
    expires: float = 0.0  # time.monotonic


def _birthday(text: str) -> str:
    """Doğum tarihi, YYYY-AA-GG. Aynı sınırlar `bulut/004_dogum.sql`de de var."""
    if not text.strip():
        raise AccountError("Doğum tarihini yaz.")
    try:
        day = date.fromisoformat(text.strip())
    except ValueError:
        day = None
    if day is None or not date(1900, 1, 1) <= day <= date.today() + timedelta(days=1):
        raise AccountError("Doğum tarihi geçerli değil.")
    return day.isoformat()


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
    return sys.platform == "win32" or site_mode.address() is not None


def protect(data: bytes) -> bytes:
    return _dpapi("CryptProtectData", data) if sys.platform == "win32" else data


def unprotect(data: bytes) -> bytes:
    return _dpapi("CryptUnprotectData", data) if sys.platform == "win32" else data


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # jeton başka bir adrese gitmesin


_opener = urllib.request.build_opener(_NoRedirect)


def _request(path: str, body: dict | None, token: str = "") -> Any:
    """`body` None ise GET, değilse POST. Dönen: çözülmüş JSON (boş cevapta {})."""
    headers = {"apikey": _key(), "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        # Boşluksuz: sunucu boyutu gelen metinden ölçer. Yarım kalmış emoji gibi geçersiz karakter \udXXX olarak gider.
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "backslashreplace")
    request = urllib.request.Request(base_url() + path, headers=headers, data=data)
    try:
        with _opener.open(request, timeout=TIMEOUT) as response:
            raw = response.read()
        answer = json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        with error:
            if error.code == 429:
                raise AccountError("Çok fazla deneme yapıldı. Birkaç dakika sonra yeniden dene.") from None
            if not 400 <= error.code < 500:
                failure = CloudUnreachable("Hesap sunucusu şu an cevap vermiyor. Biraz sonra yeniden dene.")
                failure.status = error.code
                raise failure from None
            try:
                details = json.loads(error.read())
                code = str(details.get("error_code") or details.get("code") or "")
            except (OSError, ValueError, AttributeError, http.client.HTTPException):
                code = ""
            raise _Refused(error.code, code) from None
    except (OSError, ValueError, http.client.HTTPException):  # URLError, zaman aşımı, yarım kalan cevap
        raise CloudUnreachable("Hesap sunucusuna ulaşılamadı. İnternet bağlantısını kontrol et.") from None
    return answer


def site_allowed(user: str) -> bool:
    """Bu hesap siteye girebilir mi (G-1315)? Kapı sorar (`vela.gate`): jeton gerekmez, cevap yalnız evet ya da hayırdır."""
    try:
        return _request("/rest/v1/rpc/site_izni", {"kisi": user}) is True
    except _Refused as error:
        raise CloudUnreachable(f"Hesap sunucusu isteği kabul etmedi ({error}).") from None


class Account:
    def __init__(self, on_disk: bool = True):
        """`on_disk=False`: oturum hiçbir sistemde dosyaya yazılmaz ve dosyadan okunmaz (sitenin kapısı, G-1315)."""
        self._on_disk = on_disk
        self._lock = threading.RLock()
        self._source: tuple[str, Path] | None = None  # oturumun okunduğu yer
        self._session: _Session | None = None
        self._text: str | None = None  # oturum dosyasının son bilinen içeriği
        self._unsaved = False  # dosyaya yazılamadı: oturum sadece bellekte
        self._ended = False  # sunucu oturumu bitirdi: kullanıcıya bir kez nedeni yazılır

    def status(self) -> dict:
        with self._lock:
            session = self._load() if configured() else None
            return {"acik": configured(), "eposta": session.email if session else None, "kalici": self._stores() and not self._unsaved,
                    "sona_erdi": self._ended and session is None}

    def _stores(self) -> bool:
        return self._on_disk and can_store()

    def login(self, email: str, password: str) -> None:
        self._need_cloud()
        with self._lock:
            self._load()
            self._keep(self._password_login(email, password))
            self._ended = False

    def register(self, email: str, password: str, birthday: str) -> None:
        """Yeni hesap açar ve giriş yapar. Hesap onaysız başlar: eşitleme çalışır, veri paketi onaydan sonra iner.
        Doğum tarihi (G-1536) hesap açılınca yazılır; yazılamazsa hesap yine açılmıştır, program tarihi sonra sorar."""
        self._need_cloud()
        if not email.strip() or not password:
            raise AccountError("E-posta ve şifreyi yaz.")
        if len(password) < MIN_PASSWORD:
            raise AccountError(f"Şifre en az {MIN_PASSWORD} karakter olsun.")
        if len(password.encode("utf-8", "replace")) > MAX_PASSWORD_BYTES:
            raise AccountError("Bu şifre çok uzun. Daha kısa bir şifre seç.")
        birthday = _birthday(birthday)
        with self._lock:
            self._load()
            try:
                answer = _request("/auth/v1/signup", {"email": email.strip(), "password": password})
            except _Refused as error:
                raise AccountError(SIGNUP_ERRORS.get(error.code) or f"Hesap açılamadı ({error}).") from None
            except CloudUnreachable as error:
                if error.status != 500:
                    raise
                raise CloudUnreachable("Hesap açılamadı. Onay bekleyen hesap sınırı dolmuş olabilir: programı sana veren "
                                       "kişiye haber ver.") from None  # bulut/002_uyeler.sql
            if isinstance(answer, dict) and answer.get("id") and "access_token" not in answer:
                raise AccountError("E-postana bir onay bağlantısı gönderildi. Onayladıktan sonra giriş yap.")
            self._keep(self._read(answer))
            self._ended = False
            try:
                self.set_birthday(birthday)
            except AccountError:
                pass

    def set_birthday(self, birthday: str) -> None:
        """Giriş yapan üyenin doğum tarihini yazar; önceden yazılmışsa değişmez (G-1536). Bu bilgisayara kaydedilmez."""
        birthday = _birthday(birthday)
        user = self.user()
        if user is None:
            raise AccountError("Önce giriş yap.")
        self.call(user, "/rest/v1/rpc/dogum_yaz", {"tarih": birthday})

    def refresh_token(self) -> str:
        """Kapının kutuya verdiği jeton (G-1326); oturum yoksa boş."""
        with self._lock:
            session = self._load()
            return session.refresh if session else ""

    def adopt(self, refresh: str) -> None:
        """Kapının açtığı oturumu bu kutuya alır (G-1326). Jeton önce yenilenir: kimin olduğunu sunucu söyler, kapıdaki
        kopya geçersiz kalır. Alınamazsa buradaki oturum değişmez."""
        self._need_cloud()
        with self._lock:
            self._load()
            try:
                answer = _request("/auth/v1/token?grant_type=refresh_token", {"refresh_token": refresh})
            except _Refused:
                raise AccountError("Oturum sona erdi. Yeniden giriş yap.") from None
            self._keep(self._read(answer))
            self._ended = False

    def membership(self) -> dict:
        """`onayli`: veri paketi bu hesaba açık mı; `kod`: onay verenin panelde göreceği kod; `dogum`: doğum tarihi, yazılmadıysa None."""
        user = self.user()
        if user is None:
            raise AccountError("Önce giriş yap.")
        rows = self.call(user, "/rest/v1/uyeler?select=onayli,dogum")
        row = rows[0] if isinstance(rows, list) and rows else {}
        return {"onayli": row.get("onayli") is True, "kod": user[:8].upper(), "dogum": row.get("dogum")}

    def logout(self) -> None:
        """Bu bilgisayardaki oturumu kapatır; sunucuya ulaşılamasa da yerelde biter."""
        self._need_cloud()
        with self._lock:
            if self._load() is None:
                return
            try:
                token = self.access_token()
            except AccountError:
                token = ""
            if not self._forget():
                raise AccountError("Çıkış yapılamadı: oturum dosyası başka bir programda açık. Biraz sonra yeniden dene.")
            self._ended = False
            if token:
                try:
                    _request("/auth/v1/logout?scope=local", {}, token)
                except (AccountError, _Refused):
                    pass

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
            except CloudUnreachable:
                raise CloudUnreachable("Sunucudan cevap gelmedi; hesap silinmiş olabilir. Yeniden dene: şifren kabul "
                                       "edilmezse hesap silinmiştir.") from None
            self._forget(required=False)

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
                if self._load() is not session:
                    return self.access_token()  # öbür kopya bu arada yenilemiş
                self._forget(required=False)
                self._ended = True
                raise AccountError("Oturum sona erdi. Yeniden giriş yap.") from None
            self._keep(self._read(answer))
            return self._session.access

    def user(self) -> str | None:
        """Giriş yapılmış hesabın kimliği."""
        with self._lock:
            session = self._load() if configured() else None
            return session.user if session else None

    def call(self, user: str, path: str, body: dict | None = None) -> Any:
        """`user` adına veritabanı isteği. Bu arada başka hesaba geçildiyse `AccountError`: veri karışmasın."""
        try:
            return self._authorized(user, path, body)
        except _Refused as error:
            raise CloudUnreachable(f"Hesap sunucusu isteği kabul etmedi ({error}).") from None

    def data_link(self, path: str) -> dict | None:
        """Gizli veri deposundaki dosyanın süreli bağlantısı ya da dosya listesi (G-983); dosya yoksa None."""
        user = self.user()
        if user is None:
            raise AccountError("Önce giriş yap.")
        try:
            return self._authorized(user, "/functions/v1/veri", {"yol": path})
        except _Refused as error:
            if error.code == "dosya_yok":
                return None
            raise CloudUnreachable(DATA_ERRORS.get(error.code) or f"Veri paketi alınamadı ({error}).") from None

    def _authorized(self, user: str, path: str, body: dict | None) -> Any:
        for attempt in (1, 2):
            with self._lock:
                token = self.access_token()
                if self._session is None or self._session.user != user:
                    raise AccountError("Hesap değişti.")
            try:
                return _request(path, body, token)
            except _Refused as error:
                if error.status == 401 and attempt == 1:  # jeton erken bitmiş (bilgisayarın saati, uyku)
                    with self._lock:
                        if self._session and self._session.access == token:
                            self._session.expires = 0.0
                    continue
                raise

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
            kind = WrongPassword if error.code == "invalid_credentials" else AccountError
            raise kind(LOGIN_ERRORS.get(error.code) or f"Giriş yapılamadı ({error}).") from None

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
            self._source, self._session, self._text, self._ended = source, None, None, False
        if self._stores():
            try:
                text = source[1].read_text("utf-8")
            except FileNotFoundError:
                text = None
            except (OSError, ValueError):  # dosya kilitli: bildiğimizle devam, sonra yeniden okunur
                return self._session
            if text != self._text:
                self._text, self._session = text, self._decode(text)
        return self._session

    @staticmethod
    def _decode(text: str | None) -> _Session | None:
        if text is None:
            return None
        try:
            saved = json.loads(unprotect(base64.b64decode(json.loads(text)["oturum"])))
            return _Session(saved["kullanici"], saved["eposta"], saved["jeton"]) if saved["adres"] == base_url() else None
        except (OSError, ValueError, KeyError, TypeError):
            return None  # bozuk ya da başka bilgisayarın dosyası: giriş istenir

    def _keep(self, session: _Session) -> None:
        self._session, self._unsaved = session, False
        if self._stores():
            content = json.dumps({"adres": base_url(), "kullanici": session.user, "eposta": session.email,
                                  "jeton": session.refresh})
            try:
                text = json.dumps({"oturum": base64.b64encode(protect(content.encode())).decode()})
                atomic_write_text(session_path(), text)
                self._text = text
            except OSError:
                self._unsaved = True

    def _forget(self, required: bool = True) -> bool:
        """Oturumu siler. Dosya silinemezse ve `required` ise oturum durur: yeniden açılışta geri gelirdi."""
        removed = not self._on_disk
        for wait in (0, 0.2, 0.5) if self._on_disk else ():  # Windows'ta virüs tarayıcısı dosyayı kısa süre açık tutabilir
            time.sleep(wait)
            try:
                session_path().unlink(missing_ok=True)
                self._text, removed = None, True
                break
            except OSError:
                pass
        if removed or not required:
            self._session, self._unsaved = None, False
        return removed
