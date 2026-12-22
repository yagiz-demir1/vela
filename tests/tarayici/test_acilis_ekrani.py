"""G-922: program son kalınan ekranla ya da Ayarlar'da seçilen sabit ekranla açılır (adres boşken).

Yeniden açılış, adressiz yeni bir sayfa yüklemesidir: Vela.exe'nin penceresi de adresi `#…` olmadan açar.
"""

import json

LAST = "vela.acilis.son"
FIXED = "vela.acilis.sabit"


def reopen(app):
    app.page.goto("about:blank")  # aynı adrese goto yenileme sayılır ve history.state'i saklar
    app.open()


def screen(app):
    return app.page.evaluate("() => [location.hash, document.body.dataset.sayfa || null]")


def set_stored(app, key, value):
    app.page.evaluate("([key, value]) => localStorage.setItem(key, value)", [key, value])


def open_section(app):
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='acilis']")
    app.page.wait_for_selector(".ayar-icerik[data-bolum='acilis']", state="visible")


def test_symbol_and_timeframe_come_back_after_reopening(app):
    app.open("#AAPL/1w")
    reopen(app)
    assert screen(app) == ["#AAPL/1w", None]
    assert "AAPL" in app.legend()
    assert app.problems == []


def test_open_page_comes_back_after_reopening(app):
    app.open("#AAPL/1d")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-takvim")
    reopen(app)
    assert screen(app) == ["#AAPL/1d", "takvim"]
    assert app.page.is_visible("#takvim")
    assert app.problems == []


def test_financials_tab_comes_back_and_keeps_the_timeframe(app):
    app.open("#AAPL/1w")
    app.page.click("#sekme-finansallar")
    reopen(app)
    assert screen(app) == ["#AAPL/finansallar", None]
    app.page.click("#sekme-grafik")
    assert screen(app) == ["#AAPL/1w", None]


def test_address_wins_over_the_saved_screen(app):
    app.open("#AAPL/1w")
    app.page.goto("about:blank")
    app.open("#THYAO.IS/1d")
    assert screen(app) == ["#THYAO.IS/1d", None]


def test_broken_or_unknown_saved_screen_opens_the_default(app):
    app.open()
    for value in ("{bozuk", "null", "[1]",
                  json.dumps({"sembol": "YOK.XX", "zaman": "7d", "sekme": "yok", "sayfa": "yok"})):
        set_stored(app, LAST, value)
        reopen(app)
        assert screen(app) == ["#THYAO.IS/1d", None], value
    assert app.problems == []


def test_fixed_screen_opens_even_after_moving_elsewhere(app):
    app.open("#AAPL/1w")
    open_section(app)
    assert app.page.input_value("#ayarlar-acilis") == "son"
    app.page.select_option("#ayarlar-acilis", "sabit")  # ilk seçimde ekrandaki sabitlenir
    assert app.page.inner_text("#ayarlar-acilis-ekran") == "AAPL · Haftalık"
    app.page.click("#ayarlar-kapat")
    app.page.evaluate("() => { location.hash = '#THYAO.IS/1d'; }")
    app.wait_for_legend("THYAO.IS")
    reopen(app)
    assert screen(app) == ["#AAPL/1w", None]
    assert app.problems == []


def test_fixed_screen_can_be_replaced_with_the_current_one(app):
    app.open("#AAPL/1w")
    set_stored(app, FIXED, json.dumps({"sembol": "THYAO.IS", "zaman": "1d", "sekme": "grafik", "sayfa": None}))
    set_stored(app, "vela.acilis.tur", "sabit")
    app.page.goto("about:blank")
    app.open("#AAPL/1w")  # kayıtlı seçim açılışta okunur; adres dolu olduğu için ekran AAPL kalır
    open_section(app)
    assert app.page.inner_text("#ayarlar-acilis-ekran") == "THYAO.IS · Günlük"
    app.page.click("#ayarlar-acilis-kaydet")
    assert app.page.inner_text("#ayarlar-acilis-ekran") == "AAPL · Haftalık"
    reopen(app)
    assert screen(app) == ["#AAPL/1w", None]


def test_going_back_to_last_screen_mode(app):
    app.open("#AAPL/1w")
    open_section(app)
    app.page.select_option("#ayarlar-acilis", "sabit")
    app.page.select_option("#ayarlar-acilis", "son")
    assert not app.page.is_visible("#ayarlar-acilis-kaydet")
    app.page.click("#ayarlar-geri")
    assert app.page.inner_text("#ayarlar-deger-acilis") == "Son kaldığım yer"
    app.page.click("#ayarlar-kapat")
    app.page.evaluate("() => { location.hash = '#THYAO.IS/1d'; }")
    app.wait_for_legend("THYAO.IS")
    reopen(app)
    assert screen(app) == ["#THYAO.IS/1d", None]


def test_timeframe_button_matches_the_opened_screen(app):
    app.open("#AAPL/1w")
    reopen(app)
    pressed = app.page.eval_on_selector_all("#zaman-dilimleri button[aria-pressed='true']", "es => es.map(e => e.innerText)")
    assert pressed == ["1H"]


def test_failed_symbol_list_does_not_erase_the_saved_screen(app):
    app.open("#AAPL/1w")
    app.page.route("**/api/symbols", lambda route: route.abort())
    reopen(app)
    app.page.unroute("**/api/symbols")
    reopen(app)
    assert screen(app) == ["#AAPL/1w", None]


def test_page_clicked_during_startup_stays_open_with_the_saved_symbol(app):
    app.open("#AAPL/1w")
    app.page.goto("about:blank")
    waiting = []
    app.page.route("**/api/symbols", lambda route: waiting.append(route))
    app.page.goto(app.base_url)
    app.page.wait_for_function("() => document.getElementById('durum').textContent === 'Yükleniyor…'")
    app.page.click("#sayfa-haberler")
    waiting[0].continue_()
    app.wait_until_ready()
    app.page.wait_for_function("() => location.hash === '#AAPL/1w'")
    assert screen(app) == ["#AAPL/1w", "takvim"]


def test_reloading_the_financials_tab_keeps_the_timeframe(app):
    app.open("#AAPL/1w")
    app.page.click("#sekme-finansallar")
    app.page.reload()
    app.wait_until_ready()
    app.page.click("#sekme-grafik")
    assert screen(app) == ["#AAPL/1w", None]
