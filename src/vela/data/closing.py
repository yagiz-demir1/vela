"""Program kapanırken toplu indirmeler yarıda bırakılır (G-1393).

Python çıkarken iş parçacığı havuzlarının kuyruğu boşalana kadar bekler: "Şimdi güncelle" sürerken pencere kapatılınca
program görünmeden 1.300 sembolü bitirene kadar çalışıyor, yeniden açılan ikinci program aynı dosyalara yazıyordu.
Pencere kapanınca `begin` çağrılır; toplu işler sıradaki sembole geçmeden `begun`a bakar, o an süren istek biter.
"""

from __future__ import annotations

import threading

_closing = threading.Event()


def begin() -> None:
    _closing.set()


def begun() -> bool:
    return _closing.is_set()


def sleep(seconds: float) -> None:
    """`time.sleep` gibi; program kapanıyorsa hemen döner."""
    _closing.wait(seconds)


def reset() -> None:
    """Testler için: aynı süreçte yeniden açılmış gibi."""
    _closing.clear()
