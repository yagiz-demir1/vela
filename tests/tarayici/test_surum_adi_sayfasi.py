"""G-2300: alt satır ve Ayarlar → Hakkında sürümü "0.1" adıyla yazar."""

import pytest


def test_footer_and_about_show_the_version_name(app):
    app.open()
    app.page.wait_for_function("() => document.getElementById('surum').textContent.includes('sürüm 0.1.1 ')")
    app.page.click("#ayarlar")
    group = app.page.get_attribute(".ayar-icerik[data-bolum='hakkinda']", "data-grup")
    app.page.click(f"#ayarlar-liste .ayar-oge[data-bolum='{group}']")
    app.page.wait_for_function("() => document.getElementById('ayarlar-surum').textContent.includes('sürüm 0.1.1 ')")
    assert app.problems == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_translated_footer_keeps_the_dot_in_the_name(app, language):
    app.open()
    # Dil değişince sayfa yeniden yüklenir: yükleme bitmeden alt satır henüz yoktur.
    with app.page.expect_navigation():
        app.page.evaluate("language => import('/static/js/i18n.js').then(m => m.setLanguage(language))", language)
    app.page.wait_for_function("() => /ersion 0\\.1\\.1 /.test(document.getElementById('surum').textContent)")
