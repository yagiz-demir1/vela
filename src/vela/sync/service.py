"""Eşitlemenin sayfaya açılan hâli (G-981): `Engine` + son durum. Arka planda iş parçacığı yoktur.

Turu açık sayfa ister (`account.js`: açılışta, 30 saniyede bir, pencere öne gelince ve arkaya geçince). Program kapanmadan
gönderilemeyen değişiklik kaybolmaz: dosyada durur, sonraki açılışta gider.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Callable

from vela.sync import records
from vela.sync.account import Account, AccountError
from vela.sync.engine import Engine, Result


class SyncService:
    def __init__(self, account: Account, backup: Callable[[], object]):
        self.account, self.engine, self._backup = account, Engine(account), backup
        self._lock = threading.Lock()  # iki pencere aynı anda isterse sıraya girer
        self._arrived: list[tuple[str, str]] = []  # program açıldığından beri buluttan gelenler; her pencere kaldığı yeri bilir
        self._reset(None)

    def _reset(self, user: str | None) -> None:
        self._user, self._last, self._error, self._question = user, None, None, None
        self._conflicts: dict[tuple[str, str], None] = {}
        self._rejected: list[tuple[str, str, str]] = []

    def state(self) -> dict:
        """`durum`: kapali (giriş yok), bekliyor (henüz tur yok), soru (ilk bağlamada seçim gerekiyor), hata, tamam."""
        if self.account.user() is None:
            return {"durum": "kapali"}
        kind = "soru" if self._question else "hata" if self._error else "tamam" if self._last else "bekliyor"
        return {"durum": kind, "son": self._last, "hata": self._error, "soru": self._question,
                "cakisan": [[kind, records.label(kind, key)] for kind, key in self._conflicts],
                "reddedilen": [[kind, records.label(kind, key), why] for kind, key, why in self._rejected],
                "onay": [{"tur": item.kind, "anahtar": item.key, "surum": item.version, "ad": item.name,
                          "degisti": item.current is not None} for item in self._incoming()]}

    def _incoming(self) -> list[records.Incoming]:
        """Onay bekleyen kodlar; başka hesabın bıraktıkları gösterilmez."""
        return records.incoming() if self.engine.linked() else []

    def code(self, kind: str, key: str) -> dict | None:
        """Onay bekleyen kod: gelen ve buradaki metin; artık beklemiyorsa None."""
        for item in self._incoming():
            if (item.kind, item.key) == (kind, key):
                return {"surum": item.version, "kod": item.code, "simdiki": item.current}
        return None

    def decide(self, kind: str, key: str, version: int, accept: bool, seen: int | None = None) -> dict:
        return self._run(seen, lambda _, result: self.engine.decide(kind, key, version, accept, result))

    def sync(self, seen: int | None = None) -> dict:
        """Bir tur. `seen`: pencerenin gördüğü son `sira`; dönen `gelen` ondan sonra buluttan gelenlerdir."""
        return self._run(seen, self._round)

    def link(self, mode: str, user: str, seen: int | None = None) -> dict:
        """İlk bağlamadaki sorunun cevabı. `user`: sorunun sorulduğu hesap (`soru.kimlik`)."""
        return self._run(seen, lambda _, result: self.engine.link(mode, self._backup, user, result))

    def _round(self, user: str, result: Result) -> object:
        if self.engine.linked():
            return self.engine.sync(result)
        question = self.engine.choice_needed()
        self._question = question and {**question, "kimlik": user}
        return None if question else self.engine.link("birlestir", self._backup, user, result)

    def _run(self, seen: int | None, action: Callable[[str, Result], object]) -> dict:
        with self._lock:
            start = seen if seen is not None and 0 <= seen <= len(self._arrived) else len(self._arrived)
            user = self.account.user()
            if user != self._user:
                self._reset(user)
            if user is not None:
                result = Result()
                try:
                    done = action(user, result)
                    self._error = None
                    if done:
                        self._question = None
                        self._last = datetime.now(UTC).isoformat(timespec="seconds")
                        self._rejected = result.reddedilen
                except AccountError as error:  # sunucuya ulaşılamaması da bunlardan biridir
                    self._error = str(error)
                except (ValueError, OSError) as error:
                    self._error = f"Eşitleme yapılamadı: {error}"
                self._arrived += result.alinan  # tur yarıda kaldıysa da bunlar dosyaya yazıldı
                self._conflicts.update(dict.fromkeys(result.cakisan))
            return {**self.state(), "gelen": [list(item) for item in self._arrived[start:]], "sira": len(self._arrived)}
