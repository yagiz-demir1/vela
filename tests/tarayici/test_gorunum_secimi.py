"""G-1180 (Yağız 23.12): üst menü çizgisi ortadan açılıp ortaya kapanır; satır şeridi ve yüklenme simgesi; çizgi
rengi Ayarlar → Tema'da seçilir (varsayılan beyaz); üye olma penceresi programın diğer alanları gibi görünür."""

import pytest
from test_ayarlar import open_section
from test_hesap_bolumu import cloud, open_account  # noqa: F401  (cloud: fixture)

SCALE = "el => new DOMMatrix(getComputedStyle(el, '::after').transform).a"
LINE = "el => getComputedStyle(el, '::after').backgroundColor"
WHITE, BLACK, BLUE = "rgb(255, 255, 255)", "rgb(0, 0, 0)", "rgb(41, 98, 255)"
MENU = ["#sayfa-piyasa-bakisi", "#sekme-finansallar"]


def settle(app):
    app.page.wait_for_timeout(500)


@pytest.mark.parametrize("button", MENU)
def test_menu_line_grows_from_the_middle_and_closes_back(app, button):
    app.open()
    app.page.mouse.move(0, 0)
    settle(app)
    assert app.page.eval_on_selector(button, SCALE) == 0
    app.page.hover(button)
    settle(app)
    assert app.page.eval_on_selector(button, SCALE) == 1
    origin, width = app.page.eval_on_selector(
        button, "el => { const s = getComputedStyle(el, '::after'); return [s.transformOrigin, parseFloat(s.width)]; }")
    assert abs(float(origin.split()[0].removesuffix("px")) - width / 2) < 1
    app.page.mouse.move(0, 0)
    settle(app)
    assert app.page.eval_on_selector(button, SCALE) == 0
    assert app.problems == []


def test_open_page_keeps_its_line(app):
    app.open()
    app.page.click("#sayfa-piyasa-bakisi")
    app.page.mouse.move(0, 0)
    settle(app)
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", SCALE) == 1
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", LINE) == WHITE
    assert app.problems == []


def test_line_colour_is_white_by_default_chosen_in_settings_and_kept(app):
    app.open()
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", LINE) == WHITE
    app.page.click("#ayarlar")
    open_section(app, "tema")
    assert app.page.input_value("#ayarlar-cizgi-rengi") == "beyaz"
    options = app.page.eval_on_selector_all("#ayarlar-cizgi-rengi option", "o => o.map(x => x.value)")
    assert options == ["beyaz", "mavi", "yesil", "turuncu", "mor", "sari"]
    app.page.select_option("#ayarlar-cizgi-rengi", "mavi")
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", LINE) == BLUE
    app.page.reload()
    app.wait_until_ready()
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", LINE) == BLUE
    assert app.problems == []


def test_default_line_is_dark_on_the_light_theme(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "tema")
    app.page.select_option("#ayarlar-tema", "acik")
    assert app.page.eval_on_selector("#sayfa-piyasa-bakisi", LINE) == BLACK
    assert app.problems == []


def test_watchlist_row_under_the_pointer_gets_a_stripe(app):
    app.open()
    row = "#sembol-listesi li:nth-child(2) > button:first-child"
    app.page.hover(row)
    settle(app)
    assert WHITE in app.page.eval_on_selector(row, "el => getComputedStyle(el).boxShadow")
    app.page.mouse.move(0, 0)
    settle(app)
    assert app.page.eval_on_selector(row, "el => getComputedStyle(el).boxShadow") == "none"
    assert app.problems == []


def test_table_row_under_the_pointer_gets_a_stripe(app):
    app.open()
    app.page.click("#sayfa-piyasa-bakisi")
    cell = "#piyasa tbody tr:first-child > :first-child"
    app.page.wait_for_selector(cell)
    app.page.wait_for_function("() => document.getElementById('piyasa-durum').dataset.durum !== 'calisiyor'")
    settle(app)  # tablo dolup sayfa kayarak yerine otursun
    app.page.hover(cell)
    settle(app)
    assert "inset" in app.page.eval_on_selector(cell, "el => getComputedStyle(el).boxShadow")
    assert app.problems == []


def test_busy_status_line_shows_a_spinner(app):
    app.open()
    app.page.click("#sayfa-piyasa-bakisi")
    before = "el => { el.dataset.durum = 'calisiyor'; const s = getComputedStyle(el, '::before'); return [s.content, s.animationName]; }"
    assert app.page.eval_on_selector("#piyasa-durum", before) == ['""', "adiDon"]
    assert app.problems == []


def test_chart_loading_message_shows_a_spinner(app):
    app.open()
    waiting = []
    app.page.route("**/api/candles**", lambda route: waiting.append(route))
    app.page.click("#sembol-listesi li:nth-child(2) > button:first-child")
    app.page.wait_for_selector("#durum.yukleniyor")
    assert app.page.eval_on_selector("#durum", "el => getComputedStyle(el, '::before').animationName") == "adiDon"
    app.page.wait_for_timeout(100)
    for route in waiting:
        route.continue_()
    app.page.wait_for_selector("#durum.yukleniyor", state="detached")
    assert app.problems == []


def test_sign_up_form_looks_like_the_rest_of_the_program(app, cloud):  # noqa: F811
    open_account(app)
    app.page.click("#hesap-uye-ol")
    font = "el => getComputedStyle(el).fontFamily"
    assert app.page.eval_on_selector("#hesap-eposta", font) == app.page.eval_on_selector("body", font)
    widths = {app.page.locator(f"#{name}").bounding_box()["width"]
              for name in ("hesap-eposta", "hesap-sifre", "hesap-sifre-tekrar", "hesap-dogum", "hesap-kaydol", "hesap-uye-ol")}
    assert len(widths) == 1
    assert "birincil" in app.page.get_attribute("#hesap-kaydol", "class")
    assert app.page.locator("#hesap-uyelik-notu li").count() >= 3
    assert app.problems == []


def test_chart_spinner_stays_while_the_data_is_still_loading(app):
    app.open()
    waiting = []
    app.page.route("**/api/candles**", lambda route: waiting.append(route))
    app.page.click("#sembol-listesi li:nth-child(2) > button:first-child")
    app.page.wait_for_selector("#durum.yukleniyor")
    app.page.wait_for_timeout(4500)  # bilgi iletisi 4 sn sonra silinir; yükleniyor silinmemeli
    assert app.page.is_visible("#durum.yukleniyor")
    for route in waiting:
        route.continue_()
    app.page.wait_for_selector("#durum.yukleniyor", state="detached")
    assert app.problems == []
