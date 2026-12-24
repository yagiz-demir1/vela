"""Tek indirme yardımcısı (G-242): faiz, makro ve takvim güncellemeleri aynı yeniden deneme kodunu kullanır.

Eskiden aynı 10 satır üç modülde kopyaydı (`rates_fetch`, `macro_update`, `calendar_fetch`). Ağa çıkılmaz.
"""

import io
import re
from pathlib import Path

import pytest

from vela.data import calendar_fetch, download, macro_update, rates_fetch

DATA = Path(download.__file__).parent


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def net(monkeypatch):
    state = {"calls": [], "sleeps": [], "answers": []}

    def urlopen(request, timeout=None):
        state["calls"].append((request.full_url, dict(request.header_items()), timeout))
        answer = state["answers"].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Response(answer)

    monkeypatch.setattr(download.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(download.time, "sleep", state["sleeps"].append)
    return state


def test_retries_then_returns_text(net):
    net["answers"] = [OSError("kesildi"), "﻿a,b\n1,2\n".encode("utf-8")]
    assert download.fetch_text("https://ornek.test/x.csv", {"User-Agent": "vela"}) == "a,b\n1,2\n"
    assert len(net["calls"]) == 2 and net["sleeps"] == [5]
    url, headers, timeout = net["calls"][0]
    assert url == "https://ornek.test/x.csv" and headers["User-agent"] == "vela" and timeout == 60


def test_gives_up_after_three_attempts_with_the_address_in_the_message(net):
    net["answers"] = [OSError("1"), OSError("2"), OSError("son hata")]
    with pytest.raises(OSError, match=r"okunamadı \(3 deneme\): https://ornek\.test/y: son hata"):
        download.fetch_text("https://ornek.test/y", {})
    assert net["sleeps"] == [5, 10]


def test_label_replaces_the_address_in_the_message(net):
    net["answers"] = [OSError("x")] * 3
    with pytest.raises(OSError, match=r"^bls kaynağı okunamadı \(3 deneme\): x$"):
        macro_update.fetch_source("bls", "CUSR0000SA0")
    assert "api.bls.gov" in net["calls"][0][0]


def test_bad_bytes_fail_unless_the_caller_tolerates_them(net):
    net["answers"] = [b"\xff\xfe bozuk", b"\xff\xfe bozuk"]
    with pytest.raises(UnicodeDecodeError):
        rates_fetch.fetch_text("https://ornek.test/z")
    assert "bozuk" in calendar_fetch.fetch_text("https://ornek.test/z")  # takvim sayfaları: bozuk harf yer tutucu olur


def test_modules_use_their_own_headers(net):
    net["answers"] = [b"a", b"b"]
    rates_fetch.fetch_text("https://ornek.test/1")
    calendar_fetch.fetch_text("https://ornek.test/2")
    assert net["calls"][0][1]["User-agent"] == macro_update.HEADERS["User-Agent"]
    assert net["calls"][1][1]["User-agent"] == calendar_fetch.HEADERS["User-Agent"]


def test_the_three_updaters_have_no_copy_of_the_retry_loop():
    for name in ("rates_fetch.py", "macro_update.py", "calendar_fetch.py"):
        text = (DATA / name).read_text(encoding="utf-8")
        assert not re.search(r"\burlopen\b|time\.sleep", text), name
