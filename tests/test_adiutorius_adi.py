"""Programın görünen adı Adiutorius (12.12, Yağız): "Vela" adı ABD'de finans yazılımında tescilli (Exegy).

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
OLD = re.compile(r"\bVela\b(?!-Dil)")


def _code_lines(text: str):
    for number, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith(("//", "*", "/*")):
            yield number, line


def test_page_title_and_brand_say_aditorius():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "<title>Adiutorius</title>" in html
    brand = html.split('class="marka"', 1)[1].split("</strong>", 1)[0]
    assert "/static/logo.svg" in brand and brand.endswith(">Adiutorius")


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
    assert '"Adiutorius\'a hoş geldin": "Welcome to Adiutorius"' in english
    assert '"Adiutorius · sürüm {}": "Adiutorius · version {1}"' in english


def test_window_splash_and_backup_messages_say_aditorius():
    source = (ROOT / "src" / "vela" / "web" / "masaustu.py").read_text(encoding="utf-8")
    assert 'webview.create_window("Adiutorius"' in source
    assert "<title>Adiutorius</title>" in masaustu_guncelle.loading_html()
    assert "Adiutorius" in masaustu_guncelle.loading_html()
    messages = (ROOT / "src" / "vela" / "web" / "backup.py").read_text(encoding="utf-8")
    assert "bir Vela yedeği" not in messages and "bir Adiutorius yedeği" in messages


def test_old_backups_named_vela_still_open():
    """Yedeğin içindeki uygulama kimliği "Vela" kalır: eski yedekler geri yüklenebilmeli."""
    assert backup.APP == "Vela"


def test_readme_starts_with_the_new_name():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Adiutorius") and "called Vela" in readme
