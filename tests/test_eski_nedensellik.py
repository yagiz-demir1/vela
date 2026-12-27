"""G-1604: eski nedensellik motoru ve "İlişki istatistiği" sayfası kalktı; yerini Haberler → Olaylar aldı.

Kullanıcının bilgisayarındaki eski kayıtlar (`veri/nedensellik`) silinmez ve yedeğe girmeye devam eder.
"""

import json
import re
from pathlib import Path

from vela.web import backup
from vela.web.app import create_app

STATIC = Path(__file__).resolve().parents[1] / "src" / "vela" / "web" / "static"


def test_the_old_page_and_its_routes_are_gone(tmp_path):
    app = create_app(store_root=tmp_path / "depo", results_db=tmp_path / "sonuclar.sqlite")
    paths = {route.path for route in app.routes}
    assert not [path for path in paths if path == "/api/causal" or path.startswith("/api/causal/")]  # yeni ekranın yolu: /api/causality (G-1615)
    assert "/api/karne/zincirler" not in paths
    assert {"/api/karne", "/api/world-events/effects", "/api/news/archive"} <= paths  # bunlar kalır


def test_no_screen_text_points_to_the_old_page():
    files = [STATIC / "index.html", STATIC / "css" / "app.css", *sorted((STATIC / "js").glob("*.js")),
             *sorted((STATIC / "i18n").glob("*.json"))]
    # G-1791: yeni Nedensellik ekranı eski sayfanın adını ve düğme kimliğini kullanır; eski sayfanın kendi parçaları yine aranır
    words = ("İlişki istatistiği", "Haber araması", "api/causal/", "#nd-", '"nd-', ".nd-")
    left = {f"{path.name}: {word}" for path in files for word in words if word in path.read_text(encoding="utf-8")}
    assert left == set()


def test_old_records_of_the_user_stay_in_the_backup(tmp_path, monkeypatch):
    kind, variable, default = backup.ITEMS["nedensellik"]
    assert (kind, variable, default) == ("klasor", "VELA_NEDENSELLIK_DIR", Path("veri") / "nedensellik")


def test_both_dictionaries_have_the_same_sections():
    english, german = (json.loads((STATIC / "i18n" / f"{code}.json").read_text(encoding="utf-8")) for code in ("en", "de"))
    assert english.keys() == german.keys()
