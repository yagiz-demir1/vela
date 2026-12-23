"""Site kipi (G-1300): program bir alan adının arkasında, kişiye ayrılmış kutuda çalışır (kurulum: `bulut/site/`).

`VELA_WEB_ADRESI` (ör. `https://u1.velmast.com`) yoksa program masaüstündeki gibidir ve bu modül hiçbir şey değiştirmez.
Ayar varken:

- Değiştiren istekler sadece bu adresteki sayfadan kabul edilir (`web/app.py` `check_own_page`). İstek kutuya tünelden http
  ile gelir; bu yüzden isteğin şemasına değil, Host adına ve sayfanın kaynağına (Origin) bakılır.
- Masaüstü işleri kapalıdır (404): yedek, klasör açma, sorun raporu, bütün veriyi elle yenileme.
- Veri paketi sadece okunur; onu sunucu indirir (`data/pack_sync.py`).
- Her cevap arama motorlarına kapalıdır.

Ayar her soruda yeniden okunur; yanlış yazılmışsa program açılmaz (masaüstü kipine düşmez).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse, PlainTextResponse

SETTING = "VELA_WEB_ADRESI"
LOCAL_HOSTS = ("127.0.0.1", "localhost")  # sunucuya koymadan denemek için http ile de olur
DEFAULT_PORTS = {"https": 443, "http": 80}
NO_INDEX = "noindex, nofollow"
ROBOTS = "User-agent: *\nDisallow: /\n"
# Kapalı adresler: (yöntem ya da None: hepsi, adres). Adresin altındakiler de kapalıdır.
CLOSED = ((None, "/api/yedek"), (None, "/api/hatalar/klasor"), (None, "/api/hatalar/rapor"),
          ("POST", "/api/veri-guncelleme"))


@dataclass(frozen=True)
class Address:
    origin: str  # tarayıcının Origin başlığı: şema, ad ve olağan dışıysa port
    hosts: tuple[str, ...]  # kabul edilen Host başlıkları


def address() -> Address | None:
    """Sitenin adresi; site kipi kapalıysa None. Yanlış ayarda ValueError."""
    text = os.environ.get(SETTING, "").strip()
    if not text:
        return None
    parts = urlsplit(text.lower())
    try:
        host, port = parts.hostname, parts.port
    except ValueError:
        host = port = None
    usual = DEFAULT_PORTS.get(parts.scheme)
    named = host and all(char.isascii() and (char.isalnum() or char in ".-") for char in host)
    secure = parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
    if not named or not secure or parts.path not in ("", "/") or parts.query or parts.fragment or "@" in parts.netloc:
        raise ValueError(f"{SETTING} yanlış: {text!r}. Örnek: https://u1.velmast.com (yolsuz, https ile)")
    if port in (None, usual):
        return Address(f"{parts.scheme}://{host}", (host, f"{host}:{usual}"))
    return Address(f"{parts.scheme}://{host}:{port}", (f"{host}:{port}",))


def is_own_page(site: Address, host: str | None, origin: str | None) -> bool:
    """İstek sitenin kendi sayfasından mı? Origin yoksa (komut satırı) sadece ada bakılır: tarayıcı onu hep gönderir."""
    return (host or "").lower() in site.hosts and origin in (None, site.origin)


def version() -> dict:
    """Kutudaki sürüm: kutu kurulurken `VELA_SURUM="<sha> <YYYY-AA-GG>"` yazılır (`bulut/site/Dockerfile`)."""
    sha, _, day = os.environ.get("VELA_SURUM", "").partition(" ")
    return {"sha": sha[:7] or None, "date": day or None, "source": "site", "kip": "web"}


def _closed(method: str, path: str) -> bool:
    return any(only in (None, method) and (path == closed or path.startswith(closed + "/")) for only, closed in CLOSED)


class SiteMiddleware:
    """Masaüstü işlerini kapatır, robots.txt'yi verir ve her cevaba (hatalar dahil) arama motoru başlığını ekler."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def send_closed_to_search(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                MutableHeaders(scope=message)["X-Robots-Tag"] = NO_INDEX
            await send(message)

        app = self.app
        if scope["path"] == "/robots.txt":
            app = PlainTextResponse(ROBOTS)
        elif _closed(scope["method"], scope["path"]):
            app = JSONResponse({"detail": "Bu işlem sitede kapalı."}, status_code=404)
        try:
            await app(scope, receive, send_closed_to_search)
        except Exception:
            # Beklenmeyen hatanın cevabını en dıştaki katman başlıksız yazardı; hata yine ona gider (günlük için).
            if not started:
                await PlainTextResponse("Internal Server Error", status_code=500)(scope, receive, send_closed_to_search)
            raise
