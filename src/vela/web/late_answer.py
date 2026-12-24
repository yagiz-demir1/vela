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
KEEP = 600.0  # biten cevap bu kadar saklanır: yolda kaybolursa sayfa yeniden ister
PENDING, READY = "X-Vela-Bekleyen", "X-Vela-Hazir"
PATH = "/api/bekleyen/"
GONE = ("Bu işlemin sonucu artık sunucuda yok (program yeniden başlamış olabilir). Test bittiyse kaydı Sonuç geçmişi'ndedir; "
        "yoksa yeniden başlatın.")

log = logging.getLogger(__name__)


class _Job:
    """Bir isteğin işi: programın cevabını biriktirir, tarayıcının ayrılmasından etkilenmez."""

    def __init__(self, app, scope, receive):
        self.id = uuid.uuid4().hex
        self.messages: list[dict] = []
        self.answered = asyncio.Event()
        self.finished_at: float | None = None
        self._receive, self._body_read = receive, False
        self.task = asyncio.create_task(self._run(app, scope))

    async def _run(self, app, scope) -> None:
        try:
            await app(scope, self._read, self._collect)
        finally:
            self._finish()

    async def _read(self) -> dict:
        if self._body_read:  # gövde bitti: sıradaki haber tarayıcının ayrılması olurdu; iş ondan etkilenmez
            await self.answered.wait()
            return {"type": "http.disconnect"}
        message = await self._receive()
        self._body_read = not message.get("more_body", False)
        return message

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

    async def replay(self, send) -> None:
        for message in self.messages:
            await send(dict(message))


class LateAnswer:
    def __init__(self, app):
        self.app = app
        self.jobs: dict[str, _Job] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        if scope["path"].startswith(PATH):
            return await self._pick_up(scope, receive, send)
        job = _Job(self.app, scope, receive)
        if not await job.wait():
            self._drop_old()
            self.jobs[job.id] = job
            job.task.add_done_callback(_log_crash)
            return await _still_running(job)(scope, receive, send)
        await job.replay(send)
        await job.task  # cevaptan sonraki işler; beklenmeyen hata dıştaki katmana gider

    async def _pick_up(self, scope, receive, send) -> None:
        self._drop_old()
        job = self.jobs.get(scope["path"].removeprefix(PATH))
        if job is None:
            return await JSONResponse({"detail": GONE}, 404)(scope, receive, send)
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

    def _drop_old(self) -> None:
        now = time.monotonic()
        for key, job in list(self.jobs.items()):
            if job.finished_at is not None and now - job.finished_at >= KEEP:
                del self.jobs[key]


def _still_running(job: _Job) -> JSONResponse:
    return JSONResponse({"bekleyen": job.id}, 202, {PENDING: job.id})


def _log_crash(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("Arka plandaki istek düştü", exc_info=task.exception())
