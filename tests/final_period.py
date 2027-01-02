"""Final hesabının testleri için kapılar (G-2021: programda finali yalnız strateji testi açar).

`open_final` adayın finalini, strateji testinin son adımının kullandığı işlevle açar. `final_url` tek testin final hesabını
açan, yalnız testte var olan bir adres ekler (G-2292: `/api/strategy/test` final istemez)."""

import inspect
import json
from types import SimpleNamespace

from fastapi import HTTPException, Request

from vela.web.strategy_test_api import StrategyTest


def open_final(client, candidate_id):
    """`status_code`, `text` ve `json()` taşıyan cevap."""
    start = next(route.endpoint for route in client.app.routes
                 if getattr(route, "path", "") == "/api/strategy-exam" and "POST" in route.methods)
    try:
        status, body = 200, inspect.getclosurevars(start).nonlocals["engine"].open_final(int(candidate_id))
    except HTTPException as exc:
        status, body = exc.status_code, {"detail": exc.detail}
    return SimpleNamespace(status_code=status, text=json.dumps(body, ensure_ascii=False), json=lambda: body)


FINAL_URL = "/deneme/final"


def final_url(client):
    """Tek testin, dönem kapısı olmayan kendi işlevine giden adres."""
    routes = client.app.router.routes
    if not any(getattr(route, "path", "") == FINAL_URL for route in routes):
        single = next(route.endpoint for route in routes if getattr(route, "path", "") == "/api/strategy/test")
        measure = inspect.getclosurevars(single).nonlocals["run_test"]

        def final(request: Request, body: StrategyTest) -> dict:
            return measure(request, body)

        client.app.add_api_route(FINAL_URL, final, methods=["POST"])
        routes.insert(0, routes.pop())  # sayfa dosyalarını veren yoldan önce
    return FINAL_URL


def single_url(client, period):
    return final_url(client) if period == "final" else "/api/strategy/test"
