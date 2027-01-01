"""Programın görünen adı Velmast (24.12, G-1336; önce Vela, 12.12'den sonra Adiutorius).

1. parça (G-413): uygulamanın içinde kullanıcının gördüğü her yer. Windows programı (exe), kısayol, veri ve kurulum
klasörü 2. parçada (G-414) taşınır. Depo, Python paketi (`vela`), ayar anahtarları (`vela.`) ve `X-Vela-Dil`
başlığı kullanıcıya görünmez; kayıtlı ayarlar kaybolmasın diye aynı kalır.
"""

import json
import re
from pathlib import Path

from vela.web import backup, masaustu_guncelle

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "vela" / "web" / "static"
OLD = re.compile(r"\bVela\b(?!-Dil)|[Aa]diutorius|ADIUTORIUS")


def _code_lines(text: str):
    for number, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith(("//", "*", "/*")):
            yield number, line


def test_page_title_and_brand_say_velmast():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "<title>Velmast</title>" in html
    brand = html.split('class="marka"', 1)[1].split("</strong>", 1)[0]
    assert "/static/logo.svg" in brand and brand.endswith(">Velmast")


def test_no_visible_vela_left_in_the_page_scripts_and_translations():
    found = []
    for path in [STATIC / "index.html", *sorted((STATIC / "js").glob("*.js"))]:
        for number, line in _code_lines(path.read_text(encoding="utf-8")):
            if OLD.search(line):
                found.append(f"{path.name}:{number}")
    english = json.loads((STATIC / "i18n" / "en.json").read_text(encoding="utf-8"))
    for section in english.values():
        for key, value in section.items() if isinstance(section, dict) else ():
            if isinstance(value, str) and (OLD.search(key) or OLD.search(value)):
                found.append(f"en.json:{key[:40]}")
    assert found == []


def test_english_translation_keeps_the_new_name():
    english = (STATIC / "i18n" / "en.json").read_text(encoding="utf-8")
    assert '"Velmast\'a hoş geldin": "Welcome to Velmast"' in english
    assert '"Velmast · sürüm {}": "Velmast · version {1}"' in english


def test_window_splash_and_backup_messages_say_velmast():
    source = (ROOT / "src" / "vela" / "web" / "masaustu.py").read_text(encoding="utf-8")
    assert 'webview.create_window("Velmast"' in source
    assert "<title>Velmast</title>" in masaustu_guncelle.loading_html()
    assert "Velmast" in masaustu_guncelle.loading_html()
    messages = (ROOT / "src" / "vela" / "web" / "backup.py").read_text(encoding="utf-8")
    assert "bir Vela yedeği" not in messages and "bir Velmast yedeği" in messages


def test_old_backups_named_vela_still_open():
    """Yedeğin içindeki uygulama kimliği "Vela" kalır: eski yedekler geri yüklenebilmeli."""
    assert backup.APP == "Vela"


def test_readme_starts_with_the_new_name():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Velmast") and "called Adiutorius" in readme and "Vela until" in readme


def test_page_files_carry_no_personal_name():
    """G-1338: bu dosyalar site ziyaretçisinin tarayıcısına gider; geliştiricinin adı ve hesabı yorumda da geçmez."""
    name = re.compile("ya[gğ][ıi]z", re.IGNORECASE)
    found = [path.name for path in STATIC.rglob("*") if path.suffix in (".html", ".js", ".css", ".json", ".svg")
             and name.search(path.read_text(encoding="utf-8"))]
    assert found == []
