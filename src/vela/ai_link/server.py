"""Yapay zekâ bağlantısının kapısı (G-1550): `/mcp` ve Ayarlar → Entegrasyon'un yolları.

`POST /mcp`: Model Context Protocol, "Streamable HTTP" taşıması, oturumsuz; her istek tek JSON cevap alır (akış yok).
Kütüphanesiz yazıldı: kullanılan kısım beş yöntem; resmi paket programı ve açılışını büyütürdü.

Kim girebilir:
- Bağlantı varsayılan kapalıdır; açılınca rastgele bir anahtar üretilir ve her istekte istenir.
- İstek 127.0.0.1 ya da localhost'a yazılmış olmalı (DNS yeniden bağlama) ve `Origin` taşımamalı: tarayıcıdaki hiçbir sayfa,
  kendi sayfamız da, buraya gelemez.
- Site kipinde (G-1300) bu yollar hiç yoktur.
Sınır: aynı bilgisayarda, aynı kullanıcıyla çalışan bir program anahtar dosyasını okuyabilir. Ona karşı koruma işletim
sistemindedir; programın öteki yolları da ona zaten açıktır.
"""

from __future__ import annotations

import contextlib
import json
from datetime import UTC, datetime
from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ValidationError

from vela import site_mode
from vela.ai_link import access, guide, programs, tools
from vela.ai_link.calls import Api, Jobs, ToolError, record_crash
from vela.ai_link.shape import compact
from vela.validation.holdout import holdout_start

PATH = "/mcp"
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")  # el sıkışmalı sürümler; yeni istemciler bunlara geri döner
MAX_BYTES = 2_000_000
INVALID, UNKNOWN_METHOD, BAD_PARAMS = -32600, -32601, -32602


class LinkSwitch(BaseModel):
    acik: bool
    elle: bool = True  # kullanıcı metni tanınmayan bir programa mı ekleyecek; tanınan programın kaydı zaten dosyasında görülür


class ProgramSwitch(BaseModel):
    ad: str
    bagla: bool


def _error(status: int, code: int, message: str, message_id=None) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}, status)


def _refusal(request: Request, own_hosts: tuple[str, ...]) -> JSONResponse | None:
    """İstek kabul edilmiyorsa cevabı; hiçbir aracın çalışmasından ve gövdenin okunmasından önce."""
    if request.url.hostname not in own_hosts or request.headers.get("origin") is not None:
        return _error(403, INVALID, "Only programs on this computer may connect, not web pages.")
    if access.link_key() is None:
        return _error(403, INVALID, "The AI connection is switched off. Turn it on in Velmast: Settings > Integrations.")
    if not access.accepts(request.headers.get("authorization")):
        return _error(401, INVALID, "Wrong or missing key. Copy the command again from Velmast: Settings > Integrations.")
    version = request.headers.get("mcp-protocol-version")
    if version is not None and version not in VERSIONS:
        return _error(400, INVALID, f"Unsupported protocol version; supported: {', '.join(VERSIONS)}")
    return None


def _url(port: int | None) -> str:
    return f"http://127.0.0.1:{port}{PATH}"


def setups(port: int | None, key: str) -> list[dict]:
    """Ayarlar'da gösterilen kurulum metinleri: `dosya` yoksa terminal komutu, varsa o dosyaya eklenecek metin. Bağlantı açık
    standarttır (MCP); listede olmayan yardımcı son satırdaki adres ve başlıkla bağlanır."""
    url, header = _url(port), f"Bearer {key}"
    cursor = json.dumps({"mcpServers": {"velmast": {"url": url, "headers": {"Authorization": header}}}}, indent=2)
    return [
        {"ad": "Claude Code", "metin": f'claude mcp add --scope user --transport http velmast {url} --header "Authorization: {header}"',
         "kaldir": "claude mcp remove velmast --scope user"},
        {"ad": "Gemini CLI", "metin": f'gemini mcp add --scope user --transport http --header "Authorization: {header}" velmast {url}',
         "kaldir": "gemini mcp remove velmast --scope user"},
        {"ad": "Codex", "dosya": "~/.codex/config.toml",
         "metin": f'[mcp_servers.velmast]\nurl = "{url}"\nhttp_headers = {{ "Authorization" = "{header}" }}'},
        {"ad": "Cursor", "dosya": "~/.cursor/mcp.json", "metin": cursor},
        {"ad": "MCP", "metin": f"URL: {url}\nTransport: Streamable HTTP\nAuthorization: {header}"},
    ]


def _initialize(params: dict) -> dict:
    asked = params.get("protocolVersion")
    return {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
            "serverInfo": {"name": "velmast", "title": "Velmast", "version": "1"},
            "instructions": guide.RULES.format(cutoff=holdout_start() or "two years before the last price")}


def _content(text: str, failed: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": failed}


async def _call_tool(context: tools.Context, params: dict) -> dict:
    """Aracın hatası da cevaptır (`isError`): yardımcı nedenini okuyup isteğini düzeltebilir."""
    try:
        answer = await tools.call(context, params["name"], params.get("arguments") or {})
    except ToolError as error:
        return _content(str(error), failed=True)
    except ValidationError as error:
        return _content("; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()), failed=True)
    except Exception as error:
        record_crash(f"yapay zeka bağlantısı: {params['name']}", error)
        return _content("The tool failed unexpectedly; the reason is in Velmast: Settings > Error log.", failed=True)
    return _content(answer if isinstance(answer, str) else json.dumps(compact(answer), ensure_ascii=False, separators=(",", ":")))


def install(app: FastAPI, *, check_own_page: Callable[[Request], None], own_hosts: tuple[str, ...]) -> None:
    """Yolları ekler; site kipinde hiçbir şey yapmaz."""
    if site_mode.address() is not None:
        return
    context = tools.Context(Api(app), Jobs(), set())
    last: dict[str, str | None] = {"arac": None, "an": None}  # son çağrı: Ayarlar'da görünür

    @app.post(PATH)
    async def mcp(request: Request) -> Response:
        if (refused := _refusal(request, own_hosts)) is not None:
            return refused
        raw = bytearray()
        async for part in request.stream():
            raw += part
            if len(raw) > MAX_BYTES:
                return _error(413, INVALID, "The request is too large.")
        try:
            message = json.loads(raw)
        except ValueError:
            return _error(400, -32700, "The request is not JSON.")
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return _error(400, INVALID, "One JSON-RPC request per call.")
        if "id" not in message:  # bildirim: cevap beklenmez
            return Response(status_code=202)
        method, params, message_id = message["method"], message.get("params") or {}, message["id"]
        if not isinstance(params, dict):
            return _error(200, BAD_PARAMS, "params must be an object.", message_id)
        if method == "initialize":
            result = _initialize(params)
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tools.listing()}
        elif method == "tools/call":
            if params.get("name") not in tools.TOOLS or not isinstance(params.get("arguments") or {}, dict):
                return _error(200, BAD_PARAMS, f"Unknown tool: {params.get('name')}", message_id)
            last.update(arac=params["name"], an=datetime.now(UTC).isoformat())
            result = await _call_tool(context, params)
        else:
            return _error(200, UNKNOWN_METHOD, f"Unknown method: {method}", message_id)
        return JSONResponse({"jsonrpc": "2.0", "id": message_id, "result": result})

    def state(request: Request) -> dict:
        key = access.link_key()
        return {"acik": key is not None, "kurulum": setups(request.url.port, key) if key else [], "son": last if last["an"] else None}

    @app.get("/api/yapay-zeka-baglantisi")
    def link_state(request: Request) -> dict:
        check_own_page(request)  # cevapta anahtar var: başka addan (DNS yeniden bağlama) okunamasın
        return state(request)

    async def close() -> None:
        """Sıradaki testler de düşer, bağlantının süren araması durur; başlamış test biter."""
        access.turn_off()
        last.update(arac=None, an=None)
        context.jobs.cancel_waiting()
        active = await context.api.get("/api/research/active")
        if active and active["session_id"] in context.searches:
            await context.api.post(f"/api/research/{active['session_id']}/stop", {})

    @app.post("/api/yapay-zeka-baglantisi")
    async def link_switch(request: Request, body: LinkSwitch) -> dict:
        """Açmak kurulum metnini gösterir (elle ekleme); kapatmak programlara yazılan kayıtları da siler."""
        check_own_page(request)
        if body.acik:
            access.turn_on(by_hand=body.elle or None)
        else:
            await close()
            for name in programs.PROGRAMS:
                with contextlib.suppress(programs.FileProblem):  # anahtar silindi: kalan kayıt zaten geçmez
                    programs.disconnect(name)
        return state(request)

    def program_state(request: Request) -> dict:
        key = access.link_key()
        found = programs.states(_url(request.url.port), key)
        # Bağlantı açık ama tanınan program yok: kullanıcı metni başka yere eklemiştir ya da kaydı kendisi silmiştir.
        by_hand = access.added_by_hand() or not any(item["durum"] in ("bagli", "eski") for item in found)
        return {"programlar": found, "elle": key is not None and by_hand}

    @app.get("/api/yapay-zeka-baglantisi/programlar")
    def link_programs(request: Request) -> dict:
        check_own_page(request)
        return program_state(request)

    @app.post("/api/yapay-zeka-baglantisi/programlar")
    async def change_program(request: Request, body: ProgramSwitch) -> dict:
        """G-1780: kaydı programın kendi ayar dosyasına yazar ya da siler; son program çıkınca bağlantı kapanır."""
        check_own_page(request)
        if body.ad not in programs.PROGRAMS:
            raise HTTPException(404, "Bu program tanınmıyor.")
        was_open = access.link_key() is not None
        try:
            if body.bagla:
                programs.connect(body.ad, _url(request.url.port), access.turn_on())
            else:
                programs.disconnect(body.ad)
                last.update(arac=None, an=None)  # kullanan belki bu programdı; kalanın kullanımı sanılmasın
        except programs.FileProblem as error:
            if not was_open:
                access.turn_off()
            raise HTTPException(409, str(error)) from error
        answer = program_state(request)
        # Yalnız `elle` açıkça "hayır"sa: eski sürümün anahtarını (None) tanımadığımız bir program da kullanıyor olabilir.
        if not body.bagla and access.added_by_hand() is False and all(item["durum"] in ("var", "yok") for item in answer["programlar"]):
            await close()
            answer = program_state(request)
        return answer
