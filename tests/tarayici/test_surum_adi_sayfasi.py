"""G-2300: alt satır ve Ayarlar → Hakkında sürümü "0.1" adıyla yazar."""


def test_footer_and_about_show_the_version_name(app):
    app.open()
    app.page.wait_for_function("() => document.getElementById('surum').textContent.includes('sürüm 0.1')")
    app.page.click("#ayarlar")
    group = app.page.get_attribute(".ayar-icerik[data-bolum='hakkinda']", "data-grup")
    app.page.click(f"#ayarlar-liste .ayar-oge[data-bolum='{group}']")
    app.page.wait_for_function("() => document.getElementById('ayarlar-surum').textContent.includes('sürüm 0.1')")
    assert app.problems == []
