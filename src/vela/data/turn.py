"""Toplu işte hesap sırası (G-1081): iş parçacıkları hesabı sırayla yapar, beklemeleri birlikte geçirir.

Ölçüm (23.12.2026): dört iş parçacığı aynı anda pandas işi yapınca birbirini bekletiyor (yorumlayıcı kilidi); sembol
başına 88 ms'lik iş 231 ms sürüyordu. `in_turn` hesabı sıraya sokar; bir şeyin beklendiği yerler (Yahoo'nun cevabı,
istek sınırı, finansal kaynak, başka programın tuttuğu dosya, dolu bir kilit) sırayı o süre için `out_of_turn` ile
bırakır: öbür iş parçacıkları o arada kendi hesabını yapar.

Sıra sadece hızlandırır, hiçbir şeyi korumaz: bekleme bitince `RETURN_SECONDS` içinde geri alınamazsa iş parçacığı
sırasız sürer (sonuç aynı, o iş parçacığı için hız eski hâline döner). Böylece sırayı tutan, bekleyenin tuttuğu başka
bir kilidi beklese de iş kilitlenmez.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from contextlib import contextmanager

# Bekleme bitince sıranın geri gelmesi en çok bu kadar beklenir. Olağan kuyruktan uzun olmalı: sekiz işçide sıra
# yedi hesabın ardından gelir (yüklü makinede saniyeler; 1 sn iken GitHub'daki testte işçi sırasız kalıp aynı anda
# hesap yaptı). Kısa olması yalnız ters kilit sırasında işe yarar: o zaman kayıp bu kadardır.
RETURN_SECONDS = 10.0

_turn = threading.local()


@contextmanager
def in_turn(lock: threading.Lock):
    """Bu iş parçacığının hesabını sıraya sokar: `lock` blok boyunca tutulur, `out_of_turn` içinde bırakılır."""
    previous = getattr(_turn, "lock", None)
    if previous is lock:  # aynı sıra içinden yeniden: zaten bizde
        yield
        return
    lock.acquire()
    _turn.lock = lock
    try:
        yield
    finally:
        if getattr(_turn, "lock", None) is lock:  # bekleme dönüşünde geri alınamadıysa bırakılacak sıra yoktur
            lock.release()
        _turn.lock = previous


@contextmanager
def out_of_turn():
    """Bekleme süresince sırayı bırakır, sonra geri alır. Sırada olmayan iş parçacığında hiçbir şey yapmaz."""
    lock = getattr(_turn, "lock", None)
    if lock is None:
        yield
        return
    lock.release()
    _turn.lock = None  # iç içe beklemede ikinci kez bırakılmasın
    try:
        yield
    finally:
        if lock.acquire(timeout=RETURN_SECONDS):
            _turn.lock = lock


def taking_turns(function: Callable) -> Callable:
    """`function`'ı iş parçacığı havuzuna verilecek hâle getirir (G-1082): işçiler hesabı sırayla yapar, beklemeleri
    birlikte geçirir. Her sarmalama kendi sırasını kurar: ayrı istekler birbirinin sırasını beklemez."""
    lock = threading.Lock()

    def one(*args, **kwargs):
        with in_turn(lock):
            return function(*args, **kwargs)

    return one


def acquire_patiently(lock: threading.Lock, timeout: float = -1) -> bool:
    """`lock.acquire(timeout=timeout)`; kilit doluysa beklerken hesap sırası bırakılır. Kilidi tutan (ör. aynı sembolü
    indiren başka bir istek) ağda bekliyor olabilir: sırayı tutarak beklemek öbür işçileri de durdururdu."""
    if lock.acquire(blocking=False):
        return True
    with out_of_turn():
        return lock.acquire(timeout=timeout)
