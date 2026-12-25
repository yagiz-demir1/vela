"""G-1550, G-1554: Ayarlar → Yapay zeka'daki bağlantı düğmeleri; bağlantıdan eklenen favori sayfadaki değişiklikle silinmez."""

import re

from test_ayarlar import open_section
from test_gecmis_listeleri import BODY, MENU, history, new_list, star  # noqa: F401  (history: fixture)
from vela.web.ui_settings_api import add_favorite, favorite_lists


def test_user_turns_the_link_on_copies_the_command_and_turns_it_off(app):
    app.open()
    app.page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    app.page.click("#ayarlar")
    open_section(app, "yapay")
    app.page.wait_for_selector("#ayarlar-baglanti-ac", state="visible")
    assert app.page.is_hidden("#ayarlar-baglanti-kurulum") and app.page.is_hidden("#ayarlar-baglanti-kapat")
    app.page.click("#ayarlar-baglanti-ac")
    app.page.wait_for_selector("#ayarlar-baglanti-kurulum", state="visible")
    app.page.click("#ayarlar-baglanti-kopyala")
    app.page.wait_for_function("() => document.getElementById('ayarlar-baglanti-durum').textContent === 'Metin panoya kopyalandı.'")
    copied = app.page.evaluate("() => navigator.clipboard.readText()")
    port = app.page.evaluate("() => location.port")
    assert copied.startswith("claude mcp add") and f":{port}/mcp" in copied and "Bearer " in copied
    for program, step in (("Cursor", "~/.cursor/mcp.json dosyasına ekle"), ("MCP", "MCP ayarlarına ekle"), ("Gemini CLI", "PowerShell")):
        app.page.select_option("#ayarlar-baglanti-program", program)
        assert step in app.page.text_content("#ayarlar-baglanti-adim") and "Bearer " in app.page.text_content("#ayarlar-baglanti-metin")
    key = re.search(r'Bearer ([^"]+)', copied).group(1)
    used = app.page.request.post(f"http://127.0.0.1:{port}/mcp", headers={"Authorization": f"Bearer {key}"},
                                 data={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_presets"}})
    assert used.json()["result"]["isError"] is False
    app.page.click("#ayarlar-geri")
    open_section(app, "yapay")
    app.page.wait_for_function("() => /Son kullanım: .*\\d.* \\(scan_presets\\)/.test(document.getElementById('ayarlar-baglanti-son').textContent)")
    app.page.click("#ayarlar-baglanti-kapat")
    app.page.wait_for_selector("#ayarlar-baglanti-kurulum", state="hidden")
    assert app.page.text_content("#ayarlar-baglanti-metin") == ""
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
