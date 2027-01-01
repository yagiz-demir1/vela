"""Girişte kişinin kutusunu aynı hesaba bağlar (G-1326): Ayarlar → Hesap'ta ayrıca giriş istenmez, eşitleme başlar.

Kutuya şifre değil, girişte açılan hesap oturumunun jetonu gider: kutuda kişinin yazdığı kod çalışır. Kutu henüz açılmadıysa
jeton yalnız bellekte, en çok `KEEP` saniye bekler; kutuya ulaşan ilk istekten önce teslim edilir. Teslim bir kez denenir.
Kutunun geri çevirdiği ya da hiç almadığı oturum hesap sunucusunda kapatılır; o zaman kişi Ayarlar'dan kendisi girer.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass

import httpx

from vela.sync.account import Account, AccountError

LINK = "/api/hesap/oturum"  # kutunun adresi (`web/account_api.py`); tarayıcıya kapalıdır
KEEP = 900


@dataclass(eq=False)
class _Waiting:
    account: Account
    timer: asyncio.TimerHandle | None = None
    delivery: asyncio.Task | None = None


async def close(account: Account) -> None:
    try:
        await asyncio.to_thread(account.logout)
    except AccountError:
        pass  # yerelde bitti; sunucuya ulaşılamadı


class Links:
    def __init__(self, send: Callable[[str, str], Awaitable[int]]):
        self._send = send  # (kişi, jeton) → kutunun cevap kodu; kutu kapalıysa httpx.ConnectError
        self._waiting: dict[str, _Waiting] = {}
        self._tasks: set[asyncio.Task] = set()

    def add(self, user: str, account: Account) -> None:
        waiting = _Waiting(account)
        waiting.timer = asyncio.get_running_loop().call_later(KEEP, self._drop, user, waiting)
        old = self._waiting.get(user)
        if old is not None:
            self._drop(user, old)
        self._waiting[user] = waiting

    async def deliver(self, user: str) -> None:
        """Bekleyen oturum varsa kutuya verir; aynı anda gelen istekler aynı teslimi bekler."""
        waiting = self._waiting.get(user)
        if waiting is None:
            return
        if waiting.delivery is None:
            waiting.delivery = self._start(self._deliver(user, waiting))
        await asyncio.shield(waiting.delivery)  # tarayıcı vazgeçse de teslim yarıda kalmaz

    async def close_all(self) -> None:
        """Kapı kapanırken: bekleyen oturumlar sunucuda açık kalmasın."""
        for user, waiting in list(self._waiting.items()):
            self._drop(user, waiting)
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _deliver(self, user: str, waiting: _Waiting) -> None:
        try:
            status = await self._send(user, waiting.account.refresh_token())
        except (httpx.ConnectError, httpx.ConnectTimeout):  # kutu daha açılmadı
            waiting.delivery = None
            if self._waiting.get(user) is not waiting:  # bu arada süresi doldu
                await close(waiting.account)
            return
        except httpx.HTTPError:
            status = None  # cevap kayboldu: kutu oturumu almış olabilir, kapatmak onu da bitirirdi
        self._forget(user, waiting)
        if status not in (200, None):
            await close(waiting.account)

    def _drop(self, user: str, waiting: _Waiting) -> None:
        self._forget(user, waiting)
        if waiting.delivery is None:  # sürmekte olan teslim oturumu kendi kapatır ya da verir
            self._start(close(waiting.account))

    def _forget(self, user: str, waiting: _Waiting) -> None:
        waiting.timer.cancel()
        if self._waiting.get(user) is waiting:
            del self._waiting[user]

    def _start(self, work: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(work)
        self._tasks.add(task)  # döngü göreve zayıf bağlıdır: bitmeden silinmesin
        task.add_done_callback(self._tasks.discard)
        return task
