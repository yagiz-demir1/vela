"""Kapının kendisi: her isteğin kime ait olduğuna karar verir ve yalnız o kişinin kutusuna iletir.

Kurallar (her birinin testi `tests/test_kapi.py`de):
- Yalnız tünelden gelen istek kabul edilir. Kutular da kapıyla aynı ağdadır; kutudaki kod uydurma `CF-Connecting-IP` ile
  deneme sınırını aşamaz, başkasının girişini kilitleyemez.
- Oturumsuz istek kutuya gitmez: sayfa giriş sayfasına yönlenir, öteki istekler 401 alır.
- Kutunun adresi yalnız imzalı çerezdeki kimlikten kurulur; istekteki hiçbir ad, başlık ya da yol onu değiştiremez.
- Kutuya yalnız `FORWARDED` listesindeki başlıklar gider: çerez ve kimlik başlıkları gitmez.
- Adres sadeleşmemişse (`/./`, `/../`, `//`) istek reddedilir: kapının baktığı yol ile kutuya giden yol aynı kalır.
- Kutunun yalnız `RETURNED` listesindeki başlıkları tarayıcıya gider (çerez koyamaz): kutuda kişinin yazdığı kod çalışır,
  bütün kutular aynı adrestedir.
- Sayfa, açıldığı kutunun işaretini her istekte yollar (`js/kalici.js`). İşaret oturumun kutusuna ait değilse 409.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from collections import defaultdict
from functools import partial
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qsl

import httpx
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from vela import site_mode
from vela.gate import pages, session
from vela.gate.access import AttemptLimit, Permissions, network_of
from vela.gate.link import LINK, Links, close
from vela.sync.account import Account, AccountError, WrongPassword, site_allowed
from vela.web.late_answer import PENDING, READY

log = logging.getLogger("vela.kapi")

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
BOX_URL = "http://kutu-{kisi}:8000"  # `bulut/site/docker-compose.ornek.yml`deki kutu adı; KISI hesabın kimliğidir
MARK, ORDER = "X-Site-Kutu", "X-Site-Kapi"  # sayfanın kutu işareti; kapının sayfaya emri: "giris" ya da "yenile"
FORWARDED = {b"accept", b"accept-encoding", b"accept-language", b"content-encoding", b"content-length", b"content-type",
             b"if-modified-since", b"if-none-match", b"origin", b"range", b"referer", b"transfer-encoding", b"user-agent",
             b"x-vela-dil"}
RETURNED = {b"accept-ranges", b"content-disposition", b"content-encoding", b"content-length", b"content-range", b"content-type",
            b"etag", b"last-modified", b"location", b"vary", b"x-content-type-options",
            PENDING.lower().encode(), READY.lower().encode()}
NO_WORKERS = b"worker-src 'none'"  # program servis işçisi kullanmaz; biri kaydedilirse sonraki kişinin sayfasını da yönetirdi
READ_ONLY = ("GET", "HEAD")
FORM_LIMIT = 8 * 1024
PER_PERSON = 24  # bir kişinin aynı anda kutusuna giden isteği; fazlası sırada bekler, başkasını bekletmez
LOGINS_AT_ONCE = 4
WAIT = httpx.Timeout(150, connect=5, pool=None)  # Cloudflare cevabı en çok 125 sn bekler; ondan sonrası boşuna
LINK_WAIT = httpx.Timeout(20, connect=5)
IDLE = 2  # kutu boş bağlantıyı 5 sn sonra kapatır: kapanmakta olan bağlantı yeniden kullanılmasın
TOO_MANY = "Çok fazla deneme yapıldı. Birkaç dakika sonra yeniden dene."


class _ClientLeft(Exception):
    """Tarayıcı isteği yarıda bıraktı."""


class _Body:
    """İsteğin gövdesi; okunması bitince tarayıcının ayrılmasını bekler."""

    def __init__(self, receive):
        self._receive, self.read = receive, asyncio.Event()

    async def parts(self):
        more = True
        while more:
            message = await self._receive()
            if message["type"] == "http.disconnect":
                raise _ClientLeft
            more = message.get("more_body", False)
            yield message.get("body", b"")
        self.read.set()

    async def wait_until_left(self) -> None:
        await self.read.wait()
        while (await self._receive())["type"] != "http.disconnect":
            pass


class Gate:
    def __init__(self, site: site_mode.Address, key: bytes, folder: Path, *, full: Path, tunnel: Network,
                 box_url: str = BOX_URL,
                 transport: httpx.AsyncBaseTransport | None = None, clock: Callable[[], float] = time.time):
        self.site, self.tunnel, self.box_url, self.clock = site, tunnel, box_url, clock
        self.sessions = session.Sessions(key, folder / "cikis")
        self.requests = folder / "istek"
        self.requests.mkdir(parents=True, exist_ok=True)
        self.full = full  # yer kalmadığı için kutusu açılamayanlar; kutuyu açan görev yazar, kapı yalnız okur
        self.links = Links(self._link_box)
        self.permissions = Permissions(site_allowed, clock)
        self.by_address = AttemptLimit(5, 60, clock)
        # Yalnız yanlış şifre sayılır. E-postayı bilen biri kişiyi dışarıda bırakamasın diye dar sınır e-posta ve adres
        # içindir; bütün adreslerin ortak sınırı geniştir (adres değiştirerek denemeye karşı).
        self.wrong_here = AttemptLimit(10, 900, clock)
        self.wrong_anywhere = AttemptLimit(100, 900, clock)
        self._logins = asyncio.Semaphore(LOGINS_AT_ONCE)
        self._slots: defaultdict[str, asyncio.Semaphore] = defaultdict(lambda: asyncio.Semaphore(PER_PERSON))
        # trust_env: sunucunun vekil ayarı kutu isteklerini dışarı yollamasın.
        self.boxes = httpx.AsyncClient(transport=transport, timeout=WAIT, follow_redirects=False, trust_env=False,
                                       limits=httpx.Limits(max_connections=None, max_keepalive_connections=100,
                                                           keepalive_expiry=IDLE))

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self._lifespan(receive, send)
        if scope["type"] != "http":  # WebSocket: programda yok
            return await send({"type": "websocket.close", "code": 1008})
        if self._from_tunnel(scope):
            answer = await self._decide(scope, receive, send)
        else:
            answer = PlainTextResponse(pages.Texts()("Bu adrese yalnız siteden ulaşılır."), status_code=403)
        if answer is not None:
            answer.headers["X-Robots-Tag"] = site_mode.NO_INDEX
            answer.headers["Cache-Control"] = "no-store"
            await answer(scope, receive, send)

    def _from_tunnel(self, scope) -> bool:
        """Bağlantının kendi adresine bakılır, başlıklara değil. Kapının kendi içinden gelen sağlık denetimi de geçer."""
        try:
            peer = ipaddress.ip_address((scope.get("client") or ("",))[0])
        except ValueError:
            return False
        return peer.is_loopback or peer in self.tunnel

    async def _lifespan(self, receive, send) -> None:
        while (await receive())["type"] != "lifespan.shutdown":
            await send({"type": "lifespan.startup.complete"})
        await self.links.close_all()
        await self.boxes.aclose()
        await send({"type": "lifespan.shutdown.complete"})

    async def _decide(self, scope, receive, send) -> Response | None:
        """Kapının kendi cevabı; istek kutuya iletildiyse None."""
        method, path = scope["method"], scope["path"]
        if path == "/robots.txt":
            return PlainTextResponse(site_mode.ROBOTS)
        headers = dict(scope["headers"])
        if not _is_plain(scope["raw_path"], scope["query_string"]) or [name for name, _ in scope["headers"]].count(b"origin") > 1:
            return PlainTextResponse(pages.Texts()("Geçersiz adres."), status_code=400)
        host, origin = (headers[name].decode("latin-1") if name in headers else None for name in (b"host", b"origin"))
        texts = pages.Texts(session.cookie_value(scope["headers"], session.LANGUAGE_COOKIE))
        if not site_mode.is_own_page(self.site, host, None if method in READ_ONLY else origin):
            return PlainTextResponse(texts("Bu istek sadece sitenin kendi sayfasından kabul edilir."), status_code=403)
        current = self.sessions.read(session.cookie_value(scope["headers"]), self.clock())
        if path == "/kapi" or path.startswith("/kapi/"):
            return await self._own_page(scope, receive, headers, texts, current)
        if current is None:
            return self._to_login(scope)
        try:
            if not await self.permissions.allowed(current.user):
                self.sessions.end(current, self.clock())
                return self._to_login(scope)
        except AccountError as error:
            return self._not_now(scope, texts, str(error))
        if path.rstrip("/") == LINK:  # yalnız kapının kendisi çağırır
            return JSONResponse({"detail": "Sayfa bulunamadı."}, 404)
        mark = headers.get(MARK.lower().encode(), b"").decode("latin-1")
        if mark != self.sessions.box_mark(current.user) and (mark or method not in READ_ONLY):
            return JSONResponse({"detail": "Bu sekme başka bir hesapla açılmış; sayfa yenileniyor."}, 409, {ORDER: "yenile"})
        answer = await self._while_connected(receive, lambda body: self._forward(scope, body, send, texts, current.user))
        if answer is not None:
            answer.headers[MARK] = self.sessions.box_mark(current.user)
        return answer

    # --- Kapının kendi sayfaları -----------------------------------------------------------------------------------

    async def _own_page(self, scope, receive, headers, texts, current) -> Response:
        method, path = scope["method"], scope["path"]
        if path == pages.LOGOUT and method == "POST":
            if current is not None:
                self.sessions.end(current, self.clock())
            # Ortak bilgisayarda kalmasın: tarayıcının sakladığı ayarlar ve sayfalar da silinir.
            return RedirectResponse(pages.LOGIN, 303, {"Set-Cookie": session.delete_cookie(),
                                                      "Clear-Site-Data": '"cache", "storage"'})
        page = {pages.LOGIN: pages.login, pages.SIGN_UP: pages.sign_up}.get(path)
        if page is None or method not in (*READ_ONLY, "POST"):
            return _html(pages.problem(texts, "Sayfa bulunamadı."), 404)
        if method != "POST":
            if current:
                return RedirectResponse("/", 303)
            chosen = dict(parse_qsl(scope["query_string"].decode("latin-1"))).get("dil")
            if chosen not in pages.LANGUAGES:
                return _html(page(texts))
            answer = _html(page(pages.Texts(chosen)))
            answer.headers["Set-Cookie"] = session.language_cookie(chosen)
            return answer
        form = await _read_form(receive)
        if form is None:
            return _html(page(texts, "E-posta ve şifreyi yaz."), 400)
        email, password = form.get("eposta", "").strip(), form.get("sifre", "")
        new, birthday = page is pages.sign_up, form.get("dogum", "")
        if new:
            page = partial(pages.sign_up, birthday=birthday)  # yanlıştan sonra yazılı kalsın
        if new and password != form.get("sifre2"):
            return _html(page(texts, "İki şifre aynı değil.", email), 400)
        address = network_of(headers.get(b"cf-connecting-ip", b"").decode("latin-1") or (scope.get("client") or ("",))[0])
        who = email.lower()
        if self.by_address.full(address) or self.wrong_here.full(f"{who} {address}") or self.wrong_anywhere.full(who):
            return _html(page(texts, TOO_MANY, email), 429)
        self.by_address.add(address)
        account = Account(on_disk=False)
        allowed = False
        try:
            async with self._logins:
                user = await asyncio.to_thread(_ask_account, account, new, email, password, birthday)
            allowed = await self.permissions.ask_now(user)
        except WrongPassword as error:
            self.wrong_here.add(f"{who} {address}")
            self.wrong_anywhere.add(who)
            return _html(page(texts, str(error), email), 400)
        except AccountError as error:
            return _html(page(texts, str(error), email), 400)
        finally:
            if not allowed:
                await close(account)
        if not allowed:
            return _html(pages.waiting(texts, user[:8].upper()))
        self.links.add(user, account)
        return RedirectResponse("/", 303, {"Set-Cookie": session.set_cookie(self.sessions.start(user, self.clock()))})

    def _to_login(self, scope) -> Response:
        gone = {"Set-Cookie": session.delete_cookie()} if session.cookie_value(scope["headers"]) else {}
        if scope["method"] in READ_ONLY and not _is_api(scope["path"]):
            return RedirectResponse(pages.LOGIN, 303, gone)
        return JSONResponse({"detail": "Önce giriş yap."}, 401, {**gone, ORDER: "giris"})

    @staticmethod
    def _not_now(scope, texts, reason: str) -> Response:
        return JSONResponse({"detail": reason}, 503) if _is_api(scope["path"]) else _html(pages.problem(texts, reason), 503)

    # --- Kutuya iletme ---------------------------------------------------------------------------------------------

    @staticmethod
    async def _while_connected(receive, work) -> Response | None:
        """`work(gövde)`yi tarayıcı bağlı kaldıkça sürdürür. Vazgeçilen istek kişinin sırasında yer tutmasın."""
        body = _Body(receive)
        working, watching = asyncio.create_task(work(body)), asyncio.create_task(body.wait_until_left())
        try:
            await asyncio.wait({working, watching}, return_when=asyncio.FIRST_COMPLETED)
            return await working if working.done() else None
        finally:
            for task in (working, watching):
                task.cancel()
            await asyncio.gather(working, watching, return_exceptions=True)

    async def _forward(self, scope, body: _Body, send, texts, user: str) -> Response | None:
        async with self._slots[user]:
            await self.links.deliver(user)
            return await self._ask_box(scope, body, send, texts, user)

    async def _ask_box(self, scope, body: _Body, send, texts, user: str) -> Response | None:
        target = scope["raw_path"] + (b"?" + scope["query_string"] if scope["query_string"] else b"")
        try:
            address = httpx.URL(self.box_url.format(kisi=user)).copy_with(raw_path=target)
        except httpx.InvalidURL:
            return PlainTextResponse(texts("Geçersiz adres."), status_code=400)
        headers = [(name, value) for name, value in scope["headers"] if name in FORWARDED]
        has_body = any(name in (b"content-length", b"transfer-encoding") for name, _ in headers)
        # `Request` elle kurulur: `client.build_request` önceki cevapların çerezlerini de eklerdi.
        request = httpx.Request(scope["method"], address,
                                headers=[(b"host", self.site.hosts[0].encode()), *headers],
                                content=body.parts() if has_body else None)
        if not has_body:
            body.read.set()
        try:
            answer = await self.boxes.send(request, stream=True)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            self._ask_for_box(user)
            full = (self.full / user).exists()
            if _is_api(scope["path"]):
                return JSONResponse({"detail": pages.FULL if full else pages.PREPARING}, 503)
            return _html((pages.full if full else pages.preparing)(texts), 503)
        except _ClientLeft:
            return Response(status_code=400)
        except httpx.HTTPError as error:
            log.warning("Kutu cevap vermedi: %s", type(error).__name__)
            return self._not_now(scope, texts, "Programdan cevap gelmedi. Biraz sonra yeniden dene.")
        try:
            static = scope["path"].startswith("/static/")
            returned = [(name, value) for name, value in ((name.lower(), value) for name, value in answer.headers.raw)
                        if name in RETURNED]
            returned += [(b"cache-control", b"private, no-cache" if static else b"no-store"),
                         (b"content-security-policy", NO_WORKERS), (b"x-robots-tag", site_mode.NO_INDEX.encode()),
                         (MARK.lower().encode(), self.sessions.box_mark(user).encode())]
            await send({"type": "http.response.start", "status": answer.status_code, "headers": returned})
            async for part in answer.aiter_raw():
                await send({"type": "http.response.body", "body": part, "more_body": True})
            await send({"type": "http.response.body", "body": b""})
        finally:
            await answer.aclose()
        return None

    async def _link_box(self, user: str, token: str) -> int:
        request = httpx.Request("POST", self.box_url.format(kisi=user) + LINK, json={"jeton": token},
                                headers={"host": self.site.hosts[0], "origin": self.site.origin},
                                extensions={"timeout": LINK_WAIT.as_dict()})
        return (await self.boxes.send(request)).status_code

    def _ask_for_box(self, user: str) -> None:
        """Kutuyu açan görevin okuduğu istek dosyası; adı kişinin kimliğidir. Görev işleyince siler."""
        try:
            (self.requests / user).touch(exist_ok=True)
        except OSError as error:
            log.error("İstek dosyası yazılamadı: %s", error)


def _is_plain(path: bytes, query: bytes) -> bool:
    """Tarayıcının yollayacağı biçimde mi; `httpx` öteki biçimleri kutuya yollarken değiştirirdi."""
    parts = path.split(b"/")
    return (parts[0] == b"" and b"" not in parts[1:-1] and not {b".", b".."} & set(parts)
            and b"\\" not in path and b"#" not in path + query)


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def _html(text: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(text, status, pages.HEADERS)


def _ask_account(account: Account, new: bool, email: str, password: str, birthday: str) -> str:
    """Şifreyi hesap sunucusuna sorar; döner: kişinin kimliği."""
    if new:
        account.register(email, password, birthday)
    else:
        account.login(email, password)
    user = account.user() or ""
    if not session.USER.fullmatch(user):
        raise AccountError("Hesap sunucusundan beklenmeyen bir cevap geldi.")
    return user


async def _read_form(receive) -> dict[str, str] | None:
    data = b""
    try:
        async for part in _Body(receive).parts():
            data += part
            if len(data) > FORM_LIMIT:
                return None
        return dict(parse_qsl(data.decode("ascii"), keep_blank_values=True, max_num_fields=8, errors="strict"))
    except (_ClientLeft, ValueError):
        return None
