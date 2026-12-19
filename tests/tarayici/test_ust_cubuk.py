"""G-853 (Yağız 19.12): üst çubuk ve alt başlık düğmelerine açıkken yeniden basmak grafiğe döndürmez; sayfa açık kalır.
Grafiğe sadece sayfadaki "← Grafik" düğmesi (ve tarayıcının geri tuşu) döndürür."""

import pytest

GROUPS = [
    ("#sayfa-atolye", "#atolye-sekmeleri", "#gecmis", "#gecmis-geri"),
    ("#sayfa-haberler", "#haberler-sekmeleri", "#takvim", "#takvim-geri"),
    ("#sayfa-piyasa-bakisi", "#piyasa-sekmeleri", "#piyasa", "#piyasa-geri"),
]


def open_page(app):
    return app.page.evaluate("() => document.body.dataset.sayfa || ''")


@pytest.mark.parametrize("button,nav,section,back", GROUPS)
def test_group_button_pressed_again_keeps_the_page(app, button, nav, section, back):
    app.open()
    app.page.click(button)
    app.page.wait_for_selector(section, state="visible")
    app.page.click(button)  # ikinci basış grafiğe döndürmez
    assert app.page.is_visible(section) and app.page.is_visible(nav)
    assert app.page.get_attribute(button, "aria-pressed") == "true"
    assert open_page(app) != ""
    app.page.click(back)  # grafiğe sadece "← Grafik" döndürür
    app.page.wait_for_selector("#grafik", state="visible")
    assert open_page(app) == "" and app.page.is_hidden(nav)
    assert app.problems == []


def test_sub_page_button_pressed_again_keeps_the_page(app):
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector("#arastirma", state="visible")
    app.page.click("#sayfa-arastirma")  # açık alt sayfanın düğmesi grafiğe döndürmez
    assert app.page.is_visible("#arastirma") and open_page(app) == "arastirma"
    assert app.page.get_attribute("#sayfa-arastirma", "aria-pressed") == "true"
    app.page.click("#sayfa-capraz")  # başka alt sayfaya geçiş eskisi gibi
    app.page.wait_for_selector("#capraz", state="visible")
    app.page.click("#capraz-geri")
    app.page.wait_for_selector("#grafik", state="visible")
    assert open_page(app) == ""
    assert app.problems == []
