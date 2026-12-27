"""G-1810: yeni temalar Ayarlar'dan seçilir, yenilemede kalır, grafik yeni rengi alır; yazılar her ekranda okunur."""

import pytest
from test_ayarlar import open_section
from test_tema_uyumu import CONTRAST, set_theme

BACKGROUNDS = {"gece": "#0d1524", "grafit": "#26282c", "kahve": "#1a1512", "krem": "#fbf6ea", "buz": "#eaf0f7"}


def test_new_themes_can_be_chosen_in_settings_and_survive_reload(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "tema")
    labels = app.page.eval_on_selector_all("#ayarlar-tema option", "options => options.map((o) => o.textContent)")
    assert labels == ["Koyu", "Açık", "Gece mavisi", "Grafit", "Kahve", "Krem", "Buz mavisi", "Sistemle aynı"]
    app.page.select_option("#ayarlar-tema", "krem")
    assert app.page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(251, 246, 234)"
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "krem"
    assert app.problems == []


@pytest.mark.parametrize("theme", BACKGROUNDS)
def test_screens_are_readable_in_new_theme(app, theme):
    set_theme(app, theme)
    app.page.click("#grafik-ayarlari-dugmesi")
    assert app.page.input_value("#grafik-renk-zemin") == BACKGROUNDS[theme]
    assert app.page.evaluate(CONTRAST, ["body", 4.5]) == []
    app.page.keyboard.press("Escape")
    app.open_market("piyasa")
    app.page.wait_for_function("() => document.getElementById('piyasa-durum').dataset.durum === 'tamam'", timeout=60_000)
    assert app.page.evaluate(CONTRAST, ["body", 4.5]) == []
    assert app.problems == []
