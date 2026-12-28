"""G-1040 (Yağız 23.12): sayfalar ana ekran gibi gelme animasyonuyla açılır; butonlar üzerine gelince ve basınca
tepki verir, seçili buton üzerine gelince seçili görünümünü kaybetmez."""

import pytest

PAGES = [
    ("atolye", "arastirma"), ("atolye", "capraz"), ("market", "piyasa"), ("market", "gezgin"), ("market", "isi-haritasi"),
    ("tarama", "tarayici"), ("haberler", "takvim"),
]
ANIMATION = "el => getComputedStyle(el).animationName"
LOOK = "el => { const s = getComputedStyle(el); return [s.backgroundColor, s.color, s.boxShadow, s.transform]; }"


def open_group_page(app, group, name):
    button = {"atolye": "#sayfa-atolye", "market": "#sayfa-piyasa-bakisi", "tarama": "#sayfa-tarama-sistemleri",
              "haberler": "#sayfa-haberler"}[group]
    app.page.click(button)
    if not app.page.is_visible(f"#sayfa-{name}"):  # G-2025: testler atölyenin içinde ikinci başlıkta
        app.page.click("#sayfa-strateji-testi")
    app.page.click(f"#sayfa-{name}")
    app.page.wait_for_selector(f"#{name}", state="visible")


def look_after_transition(app, selector):
    app.page.wait_for_timeout(400)  # en uzun buton geçişi 180 ms
    return app.page.eval_on_selector(selector, LOOK)


@pytest.mark.parametrize("group,name", PAGES)
def test_page_slides_in_like_the_main_screen(app, group, name):
    app.open()
    open_group_page(app, group, name)
    animations = app.page.eval_on_selector_all(f"#{name} > *:not([hidden])",
                                               "els => els.map(e => getComputedStyle(e).animationName)")
    assert animations and set(animations) == {"adiPanelAc"}
    assert app.problems == []


def test_sub_heading_bar_and_bottom_tab_content_animate(app):
    app.open()
    app.page.click("#sayfa-atolye")
    assert app.page.eval_on_selector("#atolye-sekmeleri", ANIMATION) == "adiBarAc"
    app.page.click("#sayfa-strateji-testi")
    assert app.page.eval_on_selector("#test-sekmeleri", ANIMATION) == "adiBarAc"
    app.page.click("#sayfa-anasayfa")
    app.strategy_tab("sonuc")
    assert app.page.eval_on_selector("#alt-sonuc", ANIMATION) == "adiGorunurAc"
    assert app.problems == []


def test_reduced_motion_turns_page_animations_off(app):
    app.page.emulate_media(reduced_motion="reduce")
    app.open()
    open_group_page(app, "tarama", "tarayici")
    assert app.page.eval_on_selector("#tarayici > *", ANIMATION) == "none"
    assert app.page.eval_on_selector("#tarama-sekmeleri", ANIMATION) == "none"
    assert app.problems == []


def test_button_lifts_on_hover_and_sinks_when_pressed(app):
    app.open()
    button = "#strateji-test-et"
    app.page.mouse.move(0, 0)
    rest = look_after_transition(app, button)
    app.page.hover(button)
    hover = look_after_transition(app, button)
    assert hover[2] != rest[2] and hover[2] != "none"  # gölge
    assert hover[3] != rest[3]  # hafif kalkar
    app.page.mouse.down()
    pressed = look_after_transition(app, button)
    app.page.mouse.move(0, 0)  # tıklama olmasın: düğmenin dışında bırak
    app.page.mouse.up()
    assert pressed[3] not in (hover[3], rest[3])
    assert app.problems == []


def test_selected_button_stays_selected_under_the_pointer(app):
    app.open()
    open_group_page(app, "tarama", "tarayici")
    app.page.mouse.move(0, 0)
    rest = look_after_transition(app, "#sayfa-tarayici")
    app.page.hover("#sayfa-tarayici")
    hover = look_after_transition(app, "#sayfa-tarayici")
    assert hover[:2] == rest[:2]  # zemin ve yazı rengi aynı kalır
    assert app.problems == []


def test_top_bar_page_button_sinks_when_pressed_and_selected_one_does_not_dim(app):
    app.open()
    button = "#sayfa-piyasa-bakisi"
    app.page.hover(button)
    hover = look_after_transition(app, button)
    app.page.mouse.down()
    pressed = look_after_transition(app, button)
    app.page.mouse.up()
    assert pressed[3] != hover[3]
    app.page.hover(button)  # sayfa açık: düğme seçili
    app.page.wait_for_timeout(400)
    assert app.page.eval_on_selector(button, "el => getComputedStyle(el).filter") == "none"
    assert app.problems == []
