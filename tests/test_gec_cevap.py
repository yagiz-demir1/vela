"""Sitede uzun süren istek (G-1345): Cloudflare 125 saniyede kestiği için cevap sonradan verilir.

Kısa istek aynen cevaplanır. Uzun süren iş arka planda sürer; sayfa cevabı `GET /api/bekleyen/{kimlik}` ile alır.
"""

import asyncio
import re
import threading
import time
from pathlib import Path

import pytest
from fastapi import Body, FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.responses import PlainTextResponse

from vela.web import late_answer
from vela.web.answer_language import AnswerLanguage
from vela.web.app import create_app

PENDING, READY = late_answer.PENDING, late_answer.READY


@pytest.fixture
def slow(monkeypatch):
    """Kapısı test açana kadar bekleyen küçük program; ara katmanlar gerçek programdaki gibi iç içe."""
    monkeypatch.setattr(late_answer, "WAIT", 0.05)
    app, gate, done = FastAPI(), threading.Event(), []
    app.add_middleware(AnswerLanguage)

    @app.middleware("http")  # gerçek programdaki hata kaydı katmanı gibi (BaseHTTPMiddleware)
    async def around(request, call_next):
        return await call_next(request)

    @app.post("/api/is")
    def job(body: dict = Body()):
        gate.wait(10)
        done.append(body)
        if body.get("hata"):
            raise HTTPException(422, "Kod hatalı")
        if body.get("cok"):
            raise RuntimeError("beklenmeyen")
        return {"sonuc": body}

    @app.get("/api/hizli")
    def quick():
        return {"hizli": True}

    @app.get("/sayfa")
    def page():
        time.sleep(0.2)
        return "sayfa"

    app.add_middleware(late_answer.LateAnswer)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.gate, client.done = gate, done
        yield client
        gate.set()


def start(client, **body) -> str:
    answer = client.post("/api/is", json=body)
    assert answer.status_code == 202 and READY not in answer.headers
    return f"/api/bekleyen/{answer.headers[PENDING]}"


def finish(client, address):
    client.gate.set()
    for _ in range(100):
        answer = client.get(address)
        if PENDING not in answer.headers:
            return answer
    raise AssertionError("iş bitmedi")


def test_quick_answer_is_unchanged(slow):
    answer = slow.get("/api/hizli")
    assert (answer.status_code, answer.json()) == (200, {"hizli": True})
    assert PENDING not in answer.headers and READY not in answer.headers


def test_long_job_continues_and_its_answer_is_picked_up_later(slow):
    address = start(slow, a=1)
    waiting = slow.get(address)
    assert waiting.status_code == 202 and f"/api/bekleyen/{waiting.headers[PENDING]}" == address and slow.done == []
    answer = finish(slow, address)
    assert (answer.status_code, answer.json()) == (200, {"sonuc": {"a": 1}}) and answer.headers[READY]
    assert answer.headers["content-type"] == "application/json" and slow.done == [{"a": 1}]
    assert slow.get(address).json() == answer.json()  # cevap yolda kaybolduysa yeniden istenir; iş ikinci kez yapılmaz
    assert len(slow.done) == 1


def test_error_of_a_long_job_reaches_the_page(slow):
    answer = finish(slow, start(slow, hata=1))
    assert (answer.status_code, answer.json()) == (422, {"detail": "Kod hatalı"}) and answer.headers[READY]


def test_crash_of_a_long_job_is_a_server_error(slow):
    answer = finish(slow, start(slow, cok=1))
    assert answer.status_code == 500 and answer.headers[READY]


def test_jobs_do_not_mix(slow):
    first, second = start(slow, a=1), start(slow, a=2)
    assert first != second
    assert finish(slow, second).json() == {"sonuc": {"a": 2}} and finish(slow, first).json() == {"sonuc": {"a": 1}}


def test_unknown_answer_is_not_found(slow):
    unknown = slow.get("/api/bekleyen/yok")
    assert unknown.status_code == 404 and "Sonuç geçmişi" in unknown.json()["detail"]
    assert unknown.headers[READY]  # sayfa bunu tünelin ya da kapının geçici 404'ünden ayırır


def test_answer_waits_for_a_page_that_was_away_and_is_dropped_after_delivery(slow, monkeypatch):
    """Dizüstü uykudayken biten işin cevabı kaybolmaz; teslim edilen cevap ise bellekte uzun kalmaz."""
    address = start(slow, a=1)
    slow.gate.set()
    clock = late_answer.time.monotonic
    monkeypatch.setattr(late_answer.time, "monotonic", lambda: clock() + 3600)
    slow.get("/api/bekleyen/yok")
    assert finish(slow, address).status_code == 200
    monkeypatch.setattr(late_answer.time, "monotonic", lambda: clock() + 3600 + late_answer.KEEP + 60)
    assert slow.get(address).status_code == 200  # süresi dolmuş olsa da soran sayfa cevabı alır
    slow.get("/api/bekleyen/yok")
    assert slow.get(address).status_code == 404


def test_slow_upload_is_read_completely_before_the_time_starts(monkeypatch):
    """Süre gövde bittikten sonra başlar: 202 verilince gövdenin kalanı okunamazdı."""
    monkeypatch.setattr(late_answer, "WAIT", 0.05)
    parts, sent, seen = [b"bir", b"iki"], [], []

    async def app(scope, receive, send):
        message = {"more_body": True}
        while message.get("more_body"):
            message = await receive()
            seen.append(message["body"])
        await PlainTextResponse("tamam")(scope, receive, send)

    async def receive():
        await asyncio.sleep(0.1)
        return {"type": "http.request", "body": parts.pop(0), "more_body": bool(parts)}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/api/is", "headers": []}
    asyncio.run(late_answer.LateAnswer(app)(scope, receive, send))
    assert sent[0]["status"] == 200 and b"".join(seen) == b"biriki"


def test_requests_sent_without_the_waiting_code_are_never_postponed():
    """202'yi yalnız `api.js` bilir. Sayfanın doğrudan gönderdiği istek (ayar kaydı gibi) kaydedildi sanılmasın."""
    direct = set()
    for path in Path("src/vela/web/static/js").glob("*.js"):
        if path.name not in ("api.js", "late-answer.js"):
            text = path.read_text(encoding="utf-8")
            direct |= set(re.findall(r"""fetch\(['"`](/api/[^'"`?$]+)""", text))
            direct |= set(re.findall(r"const URL = '(/api/[^']+)'", text))
    assert "/api/arayuz-ayarlari" in direct and "/api/rehber" in direct
    assert {path for path in direct if not late_answer.answers_at_once(path)} == set()
    assert not late_answer.answers_at_once("/api/strategy/batch")


def test_only_api_requests_are_answered_later(slow):
    answer = slow.get("/sayfa")
    assert answer.status_code == 200 and PENDING not in answer.headers


def test_wait_is_far_below_the_limit_of_the_tunnel():
    assert late_answer.WAIT <= 60  # Cloudflare 125 sn; bazı ağlar 60 saniyede de keser


def test_only_the_site_answers_later(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def layers():
        return [layer.cls for layer in create_app(store_root=tmp_path / "depo").user_middleware]

    monkeypatch.delenv("VELA_WEB_ADRESI", raising=False)
    assert late_answer.LateAnswer not in layers()
    monkeypatch.setenv("VELA_WEB_ADRESI", "https://app.velmast.com")
    assert layers().index(late_answer.LateAnswer) == 1  # yalnız site katmanı daha dıştadır: başlıkları her cevaba koyar
