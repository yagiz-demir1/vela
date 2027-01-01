"""Site izni ve deneme sınırı.

İzin günde bir yeniden sorulur; kaldırılınca oturum en geç bir gün içinde biter. Hesap sunucusuna ulaşılamazsa son olumlu cevap
en çok 3 gün geçerli kalır: kısa bir kesinti içerideki herkesi dışarı atmasın. Kapı yeni başladıysa eski cevap yoktur, izin
sorulmadan kimse geçmez.
"""

from __future__ import annotations

import asyncio
import ipaddress
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Callable

from vela.sync.account import AccountError

CHECK_EVERY = 24 * 3600
RETRY_AFTER = 600  # hesap sunucusuna ulaşılamadıysa
REMEMBER_FAILURE = 5  # bekleyen istekler aynı cevapsız soruyu sırayla yeniden sormasın
TRUST_WITHOUT_ANSWER = 3 * 24 * 3600


@dataclass
class _Allowed:
    confirmed: float  # son olumlu cevap
    next_check: float


class Permissions:
    def __init__(self, ask: Callable[[str], bool], clock: Callable[[], float]):
        self._ask, self._clock = ask, clock  # `ask` bekletir (ağ isteği): ayrı iş parçacığında çalışır
        self._known: dict[str, _Allowed] = {}
        self._failed: dict[str, tuple[float, str]] = {}  # kişi → yeniden sorma zamanı, hata
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def ask_now(self, user: str) -> bool:
        """Sunucuya sorar; cevap gelmezse `AccountError`."""
        allowed = await asyncio.to_thread(self._ask, user)
        if allowed:
            self._known[user] = _Allowed(self._clock(), self._clock() + CHECK_EVERY)
        else:
            self._known.pop(user, None)
        return allowed

    async def allowed(self, user: str) -> bool:
        if self._fresh(user):
            return True
        async with self._locks[user]:  # sayfa açılırken gelen onlarca istek tek soru sorar
            if self._fresh(user):
                return True
            until, reason = self._failed.get(user, (0.0, ""))
            if self._clock() < until:
                raise AccountError(reason)
            try:
                return await self.ask_now(user)
            except AccountError as error:
                known = self._known.get(user)
                if known is None or self._clock() - known.confirmed >= TRUST_WITHOUT_ANSWER:
                    self._failed[user] = (self._clock() + REMEMBER_FAILURE, str(error))
                    raise
                known.next_check = self._clock() + RETRY_AFTER
                return True

    def _fresh(self, user: str) -> bool:
        known = self._known.get(user)
        return known is not None and self._clock() < known.next_check


class AttemptLimit:
    """`seconds` saniyede bir anahtardan en çok `count` deneme."""

    MANY = 10_000  # bu kadar anahtar birikince süresi geçenler atılır

    def __init__(self, count: int, seconds: float, clock: Callable[[], float]):
        self._count, self._seconds, self._clock = count, seconds, clock
        self._times: dict[str, deque[float]] = {}

    def full(self, key: str) -> bool:
        times = self._times.get(key)
        while times and self._clock() - times[0] >= self._seconds:
            times.popleft()
        return times is not None and len(times) >= self._count

    def add(self, key: str) -> None:
        if len(self._times) >= self.MANY:
            now = self._clock()
            self._times = {name: times for name, times in self._times.items() if times and now - times[-1] < self._seconds}
        self._times.setdefault(key, deque()).append(self._clock())


def network_of(address: str) -> str:
    """Deneme sınırının anahtarı. IPv6'da bir ev bağlantısı milyarlarca adres kullanabilir: ağı (/64) sayılır."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return "bilinmiyor"
    return str(ipaddress.ip_network((parsed, 64), strict=False)) if parsed.version == 6 else str(parsed)
