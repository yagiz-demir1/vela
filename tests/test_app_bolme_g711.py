"""G-711 (13.12): `create_app` bölündü; taşınan yollar yerinde, tekrar yok, fonksiyon kısa kalır."""

import ast
from collections import Counter
from pathlib import Path

from vela.web.app import create_app

APP_FILE = Path(__file__).resolve().parents[1] / "src" / "vela" / "web" / "app.py"
MOVED = {
    ("GET", "/api/indicators"), ("GET", "/api/indicator"),  # indicator_api
    ("GET", "/api/financials"), ("GET", "/api/financials/peers"), ("GET", "/api/events"),  # company_api
    ("GET", "/api/watchlists"), ("PUT", "/api/watchlists/{name}"), ("DELETE", "/api/watchlists/{name}"),
    ("GET", "/api/drawings"), ("PUT", "/api/drawings"),  # chart_data_api
    ("GET", "/api/strategy/periods"), ("POST", "/api/strategy/test"),  # strategy_test_api
}


def test_moved_routes_are_registered_once(tmp_path):
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")
    routes = Counter((method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ())
    assert {key: routes[key] for key in MOVED} == dict.fromkeys(MOVED, 1)
    assert max(routes.values()) == 1  # aynı yol iki modülde tanımlanmadı


def test_create_app_stays_short():
    """Yeni yollar `register_*_routes` modüllerine eklenir; `create_app` veri erişimini ve kaydı tutar."""
    tree = ast.parse(APP_FILE.read_text(encoding="utf-8"))
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    assert function.end_lineno - function.lineno < 400
