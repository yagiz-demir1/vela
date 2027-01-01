"""Gizli veri deposuna hesapla erişim (G-983, Yağız 22.12: "veri anahtarı girmeye gerek kalmasın").

Giriş yapan kişide depo anahtarı yoktur. Program bulut işlevinden (`bulut/veri.ts`) istediği dosyanın süreli indirme
bağlantısını alır, dosyayı oradan indirir. Bu bilgisayarda kayıtlı anahtar varsa o kullanılır (`news_sync.token`).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol
from urllib.parse import urlsplit

REPO = "https://api.github.com/repos/yagiz-demir1/vela-veri/"
NOT_APPROVED = "Hesabın onay bekliyor: Ayarlar → Hesap'taki kodu programı sana veren kişiye gönder."
ACCOUNT = "hesap"  # `news_sync.token` anahtar yerine bunu dönerse indirme hesapla yapılır


class Unavailable(OSError):
    """Mesaj kullanıcıya olduğu gibi gösterilir."""


class Account(Protocol):
    def user(self) -> str | None: ...

    def data_link(self, path: str) -> dict | None: ...


_account: Account | None = None
_refused: str | None = None


def use_account(account: Account | None) -> None:
    """Program açılışında bir kez: hangi hesap nesnesine sorulacağı (`vela.web.account_api`)."""
    global _account, _refused
    _account, _refused = account, None


def signed_in() -> bool:
    return _account is not None and _account.user() is not None


def refused(key: str) -> bool:
    """GitHub bu anahtarı bu çalışmada geri çevirdi mi? Çevirdiyse yok sayılır: ekranlar girişe yönlendirir."""
    return key == _refused


def after_key_error(error: urllib.error.HTTPError, url: str, key: str, *, timeout: float, limit: int | None = None,
                    missing_means_refused: bool = False) -> bytes:
    """Kayıtlı anahtarla okunamayan dosya: giriş yapılmışsa hesapla okunur; yoksa nedeni söyler.

    GitHub izinsiz depoya da 404 der; ama dosya gerçekten olmayabilir. `missing_means_refused`: hep var olan adres.
    """
    global _refused
    headers = error.headers or {}
    limited = "retry-after" in headers or headers.get("x-ratelimit-remaining") == "0"  # istek sınırı da 403
    if error.code == 401 or (error.code == 403 and not limited) or (error.code == 404 and missing_means_refused):
        _refused = key
    if signed_in() and (refused(key) or error.code == 404):
        return get(url, timeout=timeout, limit=limit)
    if refused(key):
        raise Unavailable("Bu bilgisayarda kayıtlı veri anahtarı artık geçmiyor: giriş yap (Ayarlar → Hesap).") from None
    raise error


def get(url: str, *, timeout: float, limit: int | None = None) -> bytes:
    """`url`: GitHub API adresi. Dosya yoksa anahtarlı yoldaki gibi 404 `HTTPError`."""
    if _account is None:
        raise OSError("giriş yapılmadı")
    try:
        answer = _account.data_link(url.removeprefix(REPO))
    except ValueError as error:  # `sync.account.AccountError`
        raise Unavailable(str(error)) from None
    if answer is None:
        raise urllib.error.HTTPError(url, 404, "dosya yok", None, None)
    if "adres" not in answer:
        return json.dumps(answer).encode()
    link = str(answer["adres"])
    if urlsplit(link).scheme != "https" and urlsplit(link).hostname != "127.0.0.1":
        raise ValueError("indirme bağlantısı beklenmedik")
    # Bağlantının kendisi süreli izindir: hesap jetonu bu sunucuya gönderilmez.
    with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "vela"}), timeout=timeout) as response:
        return response.read() if limit is None else response.read(limit)
