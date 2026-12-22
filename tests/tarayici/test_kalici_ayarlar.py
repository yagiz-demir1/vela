"""G-276: arayüz ayarları exe'nin gizli penceresinde de kalır: localStorage silinse de dosyadan geri gelir."""

import json
import os
from pathlib import Path


def wipe_and_reload(app):
    # Vela.exe'nin gizli penceresi kapanınca olan: tarayıcı saklaması boş açılır.
    app.page.wait_for_timeout(400)
    app.page.evaluate("() => localStorage.clear()")
    app.page.reload()
    app.wait_until_ready()


def test_theme_and_language_survive_a_wiped_browser_storage(app):
    app.open()
    app.page.evaluate("() => { localStorage.setItem('vela.tema', 'acik'); localStorage.setItem('vela.dil', 'en'); }")
    wipe_and_reload(app)
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "acik"
    app.page.wait_for_function("() => document.getElementById('sayfa-atolye').textContent === 'Strategy workshop'")
    saved = json.loads(Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"]).read_text(encoding="utf-8"))
    assert saved["vela.tema"] == "acik" and saved["vela.dil"] == "en"
    assert app.problems == []


def test_removed_setting_is_removed_from_the_file_too(app):
    app.open()
    app.page.evaluate("() => localStorage.setItem('vela.saat', JSON.stringify({ zone: 'Asia/Tokyo' }))")
    app.page.wait_for_timeout(400)
    app.page.evaluate("() => localStorage.removeItem('vela.saat')")
    wipe_and_reload(app)
    assert app.page.evaluate("() => localStorage.getItem('vela.saat')") is None
    assert app.problems == []


def test_settings_from_an_older_browser_session_are_uploaded(app):
    # Tarayıcıda (eski sürümde) kalmış ayarlar ilk açılışta dosyaya da yazılır.
    app.page.add_init_script("localStorage.setItem('vela.secili_liste', 'BIST 100')")
    app.open()
    app.page.wait_for_function("""async () => (await (await fetch('/api/arayuz-ayarlari')).json())
        .ayarlar['vela.secili_liste'] === 'BIST 100'""")
    assert app.problems == []


def test_setting_from_another_computer_replaces_the_browser_value(app):
    # G-940: eşitlemeyle gelen ayar tarayıcıdaki eski değeri yener; sonra kullanıcının değişikliği yine geçerlidir.
    from vela.sync.records import RemoteRecord, apply_remote, mark_synced, pending_changes

    app.open()
    app.page.evaluate("() => { localStorage.setItem('vela.tema', 'koyu'); localStorage.setItem('vela.saat', '{}'); }")
    app.page.wait_for_timeout(400)
    mark_synced([(change, 1) for change in pending_changes().changes])
    apply_remote([RemoteRecord("ayar", "vela.tema", "acik", False, 2), RemoteRecord("ayar", "vela.saat", None, True, 3)])
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "acik"
    assert app.page.evaluate("() => localStorage.getItem('vela.saat')") is None
    app.page.evaluate("() => localStorage.setItem('vela.tema', 'koyu')")
    app.page.wait_for_timeout(400)
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => localStorage.getItem('vela.tema')") == "koyu"
    assert app.problems == []


def test_second_window_with_old_values_does_not_undo_a_newer_setting(app):
    # G-940: ayrı tarayıcı saklaması olan ikinci pencere (ör. Vela.exe ve Chrome birlikte açık).
    def settings():
        return json.loads(Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"]).read_text(encoding="utf-8"))

    app.open()
    app.page.evaluate("() => localStorage.setItem('vela.tema', 'koyu')")
    app.page.wait_for_timeout(400)
    file = Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"])
    file.write_text(json.dumps({**settings(), "vela.tema": "acik"}), encoding="utf-8")  # öbür pencere değiştirdi
    app.page.evaluate("() => localStorage.setItem('vela.saat', '{}')")
    app.page.wait_for_timeout(400)
    assert settings()["vela.tema"] == "acik" and settings()["vela.saat"] == "{}"
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => localStorage.getItem('vela.tema')") == "acik"


def test_change_made_while_the_server_is_unreachable_is_sent_later(app):
    app.open()
    app.page.route("**/api/arayuz-ayarlari", lambda route: route.abort() if route.request.method != "GET" else route.continue_())
    app.page.evaluate("() => localStorage.setItem('vela.tema', 'acik')")
    app.page.wait_for_timeout(300)
    app.page.unroute("**/api/arayuz-ayarlari")
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => localStorage.getItem('vela.tema')") == "acik"
    app.page.wait_for_function("""async () => (await (await fetch('/api/arayuz-ayarlari')).json())
        .ayarlar['vela.tema'] === 'acik'""")


def test_broken_settings_file_is_repaired_from_the_browser(app):
    app.open()
    app.page.evaluate("() => { localStorage.setItem('vela.tema', 'acik'); localStorage.setItem('vela.risk', '3'); }")
    app.page.wait_for_timeout(400)
    file = Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"])
    file.write_text("{bozuk", encoding="utf-8")
    app.page.evaluate("() => localStorage.setItem('vela.saat', '{}')")
    app.page.wait_for_timeout(400)
    saved = json.loads(file.read_text(encoding="utf-8"))
    assert (saved["vela.tema"], saved["vela.risk"], saved["vela.saat"]) == ("acik", "3", "{}")
