"""G-712 (13.12): nedensellik yolları iki modüle bölündü; her yol bir kez kayıtlı, kayıt fonksiyonları kısa."""

import ast
from collections import Counter
from pathlib import Path

from vela.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "vela" / "web"
EVENT_ROUTES = {
    ("GET", "/api/causal/events"), ("POST", "/api/causal/effect"), ("POST", "/api/causal/stock-view"),
    ("POST", "/api/causal/ask"), ("GET", "/api/causal/sections"), ("POST", "/api/causal/sections"),
    ("POST", "/api/causal/analog"), ("GET", "/api/causal/news-log"), ("POST", "/api/causal/situation"),
    ("GET", "/api/causal/situation/budget"), ("POST", "/api/causal/situation/budget"),
}


def test_causal_routes_are_registered_once(tmp_path):
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")
    routes = Counter((method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ())
    causal = {key: count for key, count in routes.items() if key[1].startswith("/api/causal/")}
    assert EVENT_ROUTES <= set(causal)
    assert set(causal.values()) == {1}


def test_register_functions_stay_short():
    for name, limit in (("causal_api.py", 400), ("causal_event_api.py", 250)):
        tree = ast.parse((WEB / name).read_text(encoding="utf-8"))
        longest = max(node.end_lineno - node.lineno + 1 for node in tree.body if isinstance(node, ast.FunctionDef))
        assert longest < limit, name
