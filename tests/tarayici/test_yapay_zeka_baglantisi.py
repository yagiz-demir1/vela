"""G-1550, G-1554: Ayarlar → Yapay zeka'daki bağlantı düğmeleri; bağlantıdan eklenen favori sayfadaki değişiklikle silinmez."""

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from test_ayarlar import open_section
from test_gecmis_listeleri import BODY, MENU, history, new_list, star  # noqa: F401  (history: fixture)
from vela.web.ui_settings_api import add_favorite, favorite_lists


@pytest.fixture
def ai_home():
    """Yapay zeka programlarının ayar klasörlerinin yerine geçen geçici klasör; test bitince boşalır."""
    home = Path(os.environ["VELA_YAPAY_ZEKA_EV"])
    yield home
    shutil.rmtree(home, ignore_errors=True)


ROWS = "#ayarlar-baglanti-programlar .yz-satir"


def program(app, name):
    return app.page.locator(ROWS).filter(has=app.page.locator(".yz-ad", has_text=re.compile(f"^{name}$")))


def big(app):
    """Büyük gösterilen satırların adları, sırayla."""
    return app.page.locator(f"{ROWS}.buyuk .yz-ad").all_inner_texts()


def open_ai(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "yapay")


def test_user_copies_the_text_for_another_program_and_turns_the_link_off(app):
    app.page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_ai(app)
    program(app, "Başka bir program").wait_for()
    assert app.page.is_hidden("#ayarlar-baglanti-kurulum")
    program(app, "Başka bir program").get_by_text("Metni göster").click()
    app.page.wait_for_selector("#ayarlar-baglanti-kurulum", state="visible")
    port = app.page.evaluate("() => location.port")
    for name, step in (("Cursor", "~/.cursor/mcp.json dosyasına ekle"), ("MCP", "MCP ayarlarına ekle"), ("Gemini CLI", "PowerShell"), ("Claude Code", "PowerShell")):
        app.page.select_option("#ayarlar-baglanti-program", name)
        assert step in app.page.text_content("#ayarlar-baglanti-adim") and "Bearer " in app.page.text_content("#ayarlar-baglanti-metin")
    app.page.click("#ayarlar-baglanti-kopyala")
    app.page.wait_for_function("() => document.getElementById('ayarlar-baglanti-durum').textContent === 'Metin panoya kopyalandı.'")
    copied = app.page.evaluate("() => navigator.clipboard.readText()")
    assert copied.startswith("claude mcp add") and f":{port}/mcp" in copied
    key = re.search(r'Bearer ([^"]+)', copied).group(1)
    used = app.page.request.post(f"http://127.0.0.1:{port}/mcp", headers={"Authorization": f"Bearer {key}"},
                                 data={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_presets"}})
    assert used.json()["result"]["isError"] is False
    open_section(app, "yapay")
    app.page.wait_for_function(f"() => /Son kullanım: .*\\d.* \\(scan_presets\\)/.test(document.querySelector('{ROWS}')?.textContent)")
    assert big(app) == ["Başka bir program"]  # elle eklenen program bağlantıyı kullandı: o da bağlı sayılır
    program(app, "Başka bir program").get_by_text("Bağlantıyı kes").click()
    app.page.wait_for_function("() => document.getElementById('ayarlar-baglanti-durum').textContent === 'Bağlantı kapalı.'")
    assert app.page.is_hidden("#ayarlar-baglanti-kurulum") and app.page.text_content("#ayarlar-baglanti-metin") == ""
    assert app.page.locator(ROWS).count() == 5 and big(app) == []
    assert app.problems == []


def test_user_connects_and_disconnects_a_program_with_one_button(app, ai_home):
    """G-1780: metin kopyalanmaz; kaydı Velmast yazar."""
    (ai_home / ".cursor").mkdir(parents=True)
    open_ai(app)
    program(app, "Cursor").wait_for()
    assert "Bu bilgisayarda bulundu" in program(app, "Cursor").inner_text()
    assert "Bu bilgisayarda yok" in program(app, "Codex").inner_text()
    program(app, "Cursor").get_by_role("button", name="Bağla", exact=True).click()
    app.page.wait_for_selector(".yz-ad.acik")
    assert app.page.locator(ROWS).count() == 5 and big(app) == ["Cursor"]
    assert "yeni bir oturum aç" in app.page.text_content("#ayarlar-baglanti-durum")
    entry = json.loads((ai_home / ".cursor" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["velmast"]
    assert entry["url"] == f"http://127.0.0.1:{app.page.evaluate('() => location.port')}/mcp"
    program(app, "Cursor").get_by_text("Bağlantıyı kes").click()
    app.page.wait_for_function("() => document.getElementById('ayarlar-baglanti-durum').textContent === 'Cursor bağlantısı kesildi.'")
    assert "velmast" not in (ai_home / ".cursor" / "mcp.json").read_text(encoding="utf-8")
    assert app.problems == []


def test_connected_programs_are_big_and_on_top_and_the_rest_stay_equal(app, ai_home):
    """G-1783 (Yağız 27.12): bağlı olan büyük; hiçbiri bağlı değilse hepsi aynı büyüklükte."""
    (ai_home / ".cursor").mkdir(parents=True)
    (ai_home / ".codex").mkdir()
    heights = f"() => [...document.querySelectorAll('{ROWS}')].map((row) => Math.round(row.getBoundingClientRect().height))"
    open_ai(app)
    program(app, "Cursor").wait_for()
    assert app.page.locator(ROWS).count() == 5 and big(app) == [] and len(set(app.page.evaluate(heights))) == 1
    for name, expected in (("Cursor", ["Cursor"]), ("Codex", ["Codex", "Cursor"])):
        program(app, name).get_by_role("button", name="Bağla", exact=True).click()
        app.page.wait_for_function(f"() => document.getElementById('ayarlar-baglanti-durum').textContent.startsWith('{name} bağlandı')")
        assert big(app) == expected
        assert app.page.locator(f"{ROWS} .yz-ad").all_inner_texts()[:len(expected)] == expected
    sizes = app.page.evaluate(heights)
    assert len(sizes) == 5 and min(sizes[:2]) > max(sizes[2:]) and len(set(sizes[2:])) == 1
    for name in ("Cursor", "Codex"):
        program(app, name).get_by_text("Bağlantıyı kes").click()
        app.page.wait_for_function(f"() => document.getElementById('ayarlar-baglanti-durum').textContent === '{name} bağlantısı kesildi.'")
    assert big(app) == [] and len(set(app.page.evaluate(heights))) == 1
    assert app.problems == []


def test_missing_program_offers_its_official_download_page(app, ai_home):
    open_ai(app)
    program(app, "Claude Code").wait_for()
    hosts = {"Claude Code": "code.claude.com", "Codex": "developers.openai.com", "Gemini CLI": "geminicli.com", "Cursor": "cursor.com"}
    for name, host in hosts.items():
        link = program(app, name).get_by_role("link", name="İndir", exact=True)
        assert link.get_attribute("href").startswith(f"https://{host}/")
        assert link.get_attribute("target") == "_blank" and "noopener" in link.get_attribute("rel")
        assert program(app, name).locator("button").count() == 0
    assert app.problems == []


def test_unwritable_program_file_offers_its_text_instead(app, ai_home):
    path = ai_home / ".cursor" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text("{ // yorum\n}", encoding="utf-8")
    open_ai(app)
    program(app, "Cursor").get_by_role("button", name="Bağla", exact=True).click()
    app.page.wait_for_selector("#ayarlar-baglanti-kurulum", state="visible")
    assert "elle ekle" in app.page.text_content("#ayarlar-baglanti-durum")
    assert app.page.input_value("#ayarlar-baglanti-program") == "Cursor"
    assert path.read_text(encoding="utf-8") == "{ // yorum\n}"


def test_settings_have_no_api_key_field(app):
    """G-1781 (Yağız 27.12): yapay zekâ yalnız MCP bağlantısıyla çalışır."""
    open_ai(app)
    section = app.page.locator(".ayar-icerik[data-bolum='yapay']")
    assert "gemini anahtar" not in section.text_content().lower() and section.locator("input").count() == 0
    assert app.problems == []


def test_favorite_added_by_the_assistant_survives_an_edit_on_the_open_page(history):  # noqa: F811
    app = history
    app.page.wait_for_timeout(400)  # sayfanın ayarları dosyaya yazılsın
    add_favorite("15", "Yapay zeka")  # sayfa açıkken; ekrandaki listeler bunu henüz bilmez
    add_favorite("atolye-14")  # aynı kaydı yardımcı da eklemiş: kullanıcının işareti onu çıkarmaz
    star(app, "Çift tepe").click()
    app.page.locator(f"{MENU} label", has_text="Favoriler").click()
    app.page.wait_for_selector('#gecmis-listeleri button[data-liste="Yapay zeka"]')
    app.page.wait_for_timeout(400)
    assert favorite_lists() == [{"name": "", "items": ["atolye-14"]}, {"name": "Yapay zeka", "items": ["15"]}]
    app.page.keyboard.press("Escape")
    app.page.click('#gecmis-listeleri button[data-liste="Yapay zeka"]')
    assert app.page.locator(f"{BODY} tr[data-kayit]").count() == 1
    assert app.problems == []


def test_unreadable_settings_file_does_not_empty_the_favorites(history):  # noqa: F811
    app = history
    star(app, "Çift tepe").click()
    new_list(app, "DAX")
    app.page.wait_for_timeout(400)
    app.page.route("**/api/arayuz-ayarlari", lambda route: route.fulfill(json={"ayarlar": {}}) if route.request.method == "GET" else route.continue_())
    app.page.keyboard.press("Escape")
    star(app, "Tek test").click()
    app.page.locator(f"{MENU} label", has_text="Favoriler").click()
    app.page.wait_for_timeout(400)
    assert favorite_lists() == [{"name": "", "items": ["15"]}, {"name": "DAX", "items": ["atolye-14"]}]
