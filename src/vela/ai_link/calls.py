"""Araçların programa istekleri (G-1551): kendi API'mize süreç içinden çağrı ve uzun süren işler.

İstek ağa çıkmaz ama sayfanınkiyle aynı yoldan geçer (istek denetimi, `check_own_page`, deneme sayımı, geçmiş).
`WAIT` saniyede bitmeyen iş arka planda sürer; yardımcı numarasıyla sonradan sorar. İşler bellektedir: program kapanırsa
numara geçersizleşir, biten testin kaydı yine Sonuç geçmişi'ndedir.
"""

from __future__ import annotations

import asyncio
import traceback
import uuid
from typing import Awaitable, Callable

from pydantic import BaseModel, ConfigDict

from vela.web import error_log

WAIT = 40.0  # saniye: istemcilerin çoğu tek cevabı 60 saniye bekler
MAX_RUNNING = 2  # birlikte çalışan uzun iş: ekrandaki kullanıcı beklemesin
MAX_KEPT = 100  # bellekte tutulan iş

MAX_WAITING = 6  # sırada bekleyen iş


class Args(BaseModel):
    """Araç alanları; tanınmayan alan hatadır (ör. dönem ya da final sınırı istenirse sessizce yutulmaz)."""
    model_config = ConfigDict(extra="forbid")


class ToolError(Exception):
    """Yardımcıya yazılacak hata (geçersiz istek, veri yok, kapalı dönem…)."""


def record_crash(where: str, error: BaseException) -> None:
    """Beklenmeyen hatayı Ayarlar → Hata kaydı'na yazar."""
    error_log.record("sunucu", f"{type(error).__name__}: {error}", "".join(traceback.format_exception(error)), where=where)


def _reason(answer) -> str:
    try:
        detail = answer.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"The program answered with an error ({answer.status_code})."
    if isinstance(detail, list):  # pydantic'in alan hataları
        return "; ".join(f"{'.'.join(str(part) for part in item.get('loc', ())[1:])}: {item.get('msg')}" for item in detail)
    return str(detail)


class Api:
    """Programın kendi API'si."""

    def __init__(self, app):
        self._app = app

    async def _send(self, method: str, path: str, **options):
        import httpx  # program açılışını uzatmasın: sadece bağlantı kullanılınca yüklenir

        transport = httpx.ASGITransport(app=self._app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", timeout=None) as client:
            answer = await client.request(method, path, **options)
        if answer.status_code >= 400:
            raise ToolError(_reason(answer))
        return answer.json()

    async def get(self, path: str, **query):
        return await self._send("GET", path, params={key: value for key, value in query.items() if value is not None})

    async def post(self, path: str, body: dict):
        return await self._send("POST", path, json=body)


class Jobs:
    """Uzun süren araç çağrıları: en çok `MAX_RUNNING` tanesi birlikte, fazlası sırada."""

    def __init__(self):
        self._tasks: dict[str, asyncio.Task] = {}
        self._waiting: set[str] = set()
        self._turn = asyncio.Semaphore(MAX_RUNNING)

    async def run(self, work: Callable[[], Awaitable[dict]]) -> dict:
        async def in_turn() -> dict:
            async with self._turn:
                self._waiting.discard(job_id)
                return await work()

        self._drop_old()
        if len(self._waiting) >= MAX_WAITING:
            raise ToolError("Too many tests are waiting. Read the running ones with job_result first.")
        job_id = uuid.uuid4().hex[:12]
        self._waiting.add(job_id)
        self._tasks[job_id] = asyncio.create_task(in_turn())
        return await self.result(job_id)

    async def result(self, job_id: str) -> dict:
        """İşin sonucu (hata da olsa); `WAIT` içinde bitmezse sürdüğünü ve numarasını söyler."""
        task = self._tasks.get(job_id)
        if task is None:
            raise ToolError("No such job (the program may have been restarted). A finished test is in list_results.")
        done, _ = await asyncio.wait({task}, timeout=WAIT)
        if not done:
            return {"status": "running", "job_id": job_id, "next": "Call job_result with this job_id. Do not start the same test again: "
                                                                   "it would count as another trial."}
        if task.cancelled():
            raise ToolError("The user switched the connection off before this test started; it did not run.")
        return task.result()

    def cancel_waiting(self) -> None:
        """Başlamamış işleri düşürür (kullanıcı bağlantıyı kapattı); başlamış olan biter."""
        for job_id in self._waiting:
            self._tasks[job_id].cancel()
        self._waiting.clear()

    def _drop_old(self) -> None:
        for job_id in [key for key, task in self._tasks.items() if task.done()][: max(0, len(self._tasks) - MAX_KEPT)]:
            task = self._tasks.pop(job_id)
            if not task.cancelled() and (error := task.exception()) and not isinstance(error, ToolError):
                record_crash("yapay zeka bağlantısı", error)
