"""Adayın finalini, strateji testinin son adımının kullandığı işlevle açar (G-2021: adresi yok, başka kapıdan açılmaz)."""

import inspect
import json
from types import SimpleNamespace

from fastapi import HTTPException


def open_final(client, candidate_id):
    """`status_code`, `text` ve `json()` taşıyan cevap."""
    start = next(route.endpoint for route in client.app.routes
                 if getattr(route, "path", "") == "/api/strategy-exam" and "POST" in route.methods)
    try:
        status, body = 200, inspect.getclosurevars(start).nonlocals["engine"].open_final(int(candidate_id))
    except HTTPException as exc:
        status, body = exc.status_code, {"detail": exc.detail}
    return SimpleNamespace(status_code=status, text=json.dumps(body, ensure_ascii=False), json=lambda: body)
