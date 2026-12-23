"""Toplu işte hesap sırası (G-1081): iş parçacıkları hesabı sırayla yapar, beklemeleri birlikte geçirir.

Ölçüm (23.12.2026): dört iş parçacığı aynı anda pandas işi yapınca birbirini bekletiyor (yorumlayıcı kilidi); sembol
başına 88 ms'lik iş 231 ms sürüyordu. `in_turn` hesabı sıraya sokar; bir şeyin beklendiği yerler (Yahoo'nun cevabı,
istek sınırı, başka programın tuttuğu dosya) sırayı o süre için `out_of_turn` ile bırakır: öbür iş parçacıkları o
arada kendi hesabını yapar.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager

_turn = threading.local()


@contextmanager
def in_turn(lock: threading.Lock):
    """Bu iş parçacığının hesabını sıraya sokar: `lock` blok boyunca tutulur, `out_of_turn` içinde bırakılır."""
    lock.acquire()
    _turn.lock = lock
    try:
        yield
    finally:
        _turn.lock = None
        lock.release()


@contextmanager
def out_of_turn():
    """Bekleme süresince sırayı bırakır, sonra geri alır. Sırada olmayan iş parçacığında hiçbir şey yapmaz."""
    lock = getattr(_turn, "lock", None)
    if lock is not None:
        lock.release()
    try:
        yield
    finally:
        if lock is not None:
            lock.acquire()
