"""Uzun süren isteğin cevabını sonradan verir (G-1345); yalnız site kipinde (`site_mode.install`).

Sitenin önündeki Cloudflare 125 saniyede cevap gelmeyen isteği keser; büyük listede ilk toplu test daha uzun sürebilir.
`WAIT` saniyede bitmeyen `/api` isteği arka planda sürer, sayfa 202 ve `PENDING` başlığında işin kimliğini alır. Sayfa
(`js/late-answer.js`) `GET /api/bekleyen/{kimlik}`i sorar: iş sürüyorsa yine 202, bittiyse işin kendi cevabı (hata da olsa)
`READY` başlığıyla döner. Uçların hiçbiri bunu bilmez. İşler bellektedir: kutu yeniden başlarsa 404 döner.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse, PlainTextResponse

WAIT = 25.0  # saniye; Cloudflare'in sınırından ve bazı ağların 60 saniyesinden kısa
KEEP = 600.0  # teslim edilen cevap bu kadar saklanır: yolda kaybolursa sayfa yeniden ister
KEEP_UNSEEN = 12 * 3600.0  # hiç alınmamış cevap: sayfanın bilgisayarı uykuda olabilir
PENDING, READY = "X-Site-Bekleyen", "X-Site-Hazir"
PATH = "/api/bekleyen/"
GONE = ("Bu işlemin sonucu artık sunucuda yok (program yeniden başlamış olabilir). Test bittiyse kaydı Sonuç geçmişi'ndedir; "
        "yoksa yeniden başlatın.")

# Sayfanın `api.js` dışından gönderdiği istekler 202'yi bilmez: ayar kaydı bitmeden kaydedildi sanılırdı. Hepsi kısadır.
DIRECT = ("/api/arayuz-ayarlari", "/api/rehber", "/api/hatalar")

log = logging.getLogger(__name__)


class _Job:
    """Bir isteğin işi: programın cevabını biriktirir, tarayıcının ayrılmasından etkilenmez."""

    def __init__(self, app, scope, body: list[dict]):
        self.id = uuid.uuid4().hex
        self.messages: list[dict] = []
        self.answered = asyncio.Event()
        self.finished_at: float | None = None
        self.delivered_at: float | None = None
        self._body = body
        self.task = asyncio.create_task(self._run(app, scope))

    async def _run(self, app, scope) -> None:
        try:
            await app(scope, self._read, self._collect)
        finally:
            self._finish()

    async def _read(self) -> dict:
        if self._body:
            return self._body.pop(0)
        await self.answered.wait()  # sıradaki haber tarayıcının ayrılması olurdu; iş ondan etkilenmez
        return {"type": "http.disconnect"}

    async def _collect(self, message) -> None:
        self.messages.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            self._finish()

    def _finish(self) -> None:
        if self.finished_at is None:
            self.finished_at = time.monotonic()
        self.answered.set()

    async def wait(self) -> bool:
        """En çok `WAIT` bekler; cevap hazırsa True."""
        try:
            await asyncio.wait_for(self.answered.wait(), WAIT)
        except TimeoutError:
            return False
        return True

    def old(self, now: float) -> bool:
        if self.delivered_at is not None:
            return now - self.delivered_at >= KEEP
        return self.finished_at is not None and now - self.finished_at >= KEEP_UNSEEN

    async def replay(self, send) -> None:
        for message in self.messages:
            await send(dict(message))


class LateAnswer:
    def __init__(self, app):
        self.app = app
        self.jobs: dict[str, _Job] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/") or answers_at_once(scope["path"]):
            return await self.app(scope, receive, send)
        if scope["path"].startswith(PATH):
            return await self._pick_up(scope, receive, send)
        job = _Job(self.app, scope, await _whole_body(receive))
        if not await job.wait():
            self._drop_old()
            self.jobs[job.id] = job
            job.task.add_done_callback(_log_crash)
            return await _still_running(job)(scope, receive, send)
        await job.replay(send)
        await job.task  # cevaptan sonraki işler; beklenmeyen hata dıştaki katmana gider

    async def _pick_up(self, scope, receive, send) -> None:
        job = self.jobs.get(scope["path"].removeprefix(PATH))
        self._drop_old()
        if job is None:
            return await JSONResponse({"detail": GONE}, 404, {READY: "yok"})(scope, receive, send)
        if not await job.wait():
            return await _still_running(job)(scope, receive, send)

        async def marked(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", []))
                MutableHeaders(scope=message)[READY] = job.id
            await send(message)

        if job.messages:
            await job.replay(marked)
        else:  # iş cevap yazamadan düştü
            await PlainTextResponse("Internal Server Error", 500)(scope, receive, marked)
        job.delivered_at = job.delivered_at or time.monotonic()

    def _drop_old(self) -> None:
        now = time.monotonic()
        for key, job in list(self.jobs.items()):
            if job.old(now):
                del self.jobs[key]


def answers_at_once(path: str) -> bool:
    return any(path == direct or path.startswith(direct + "/") for direct in DIRECT)


async def _whole_body(receive) -> list[dict]:
    """Gövde süre başlamadan okunur: cevap verildikten sonra sunucu kalanını vermez."""
    messages = [await receive()]
    while messages[-1].get("more_body", False):
        messages.append(await receive())
    return messages


def _still_running(job: _Job) -> JSONResponse:
    return JSONResponse({"bekleyen": job.id}, 202, {PENDING: job.id})


def _log_crash(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("Arka plandaki istek düştü", exc_info=task.exception())
