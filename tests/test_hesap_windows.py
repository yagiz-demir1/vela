"""Oturum dosyasının gerçek Windows şifrelemesi (G-942): `Windows programı` iş akışı öneride çalıştırır."""

import sys

import pytest

from vela.sync.account import can_store, protect, unprotect

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="sadece Windows'ta")


def test_windows_encrypts_and_reads_back():
    secret = "yenileme-jetonu ş".encode() * 50
    hidden = protect(secret)
    assert can_store() and b"yenileme" not in hidden
    assert unprotect(hidden) == secret
    broken = bytearray(hidden)
    broken[-1] ^= 1
    with pytest.raises(OSError):
        unprotect(bytes(broken))
