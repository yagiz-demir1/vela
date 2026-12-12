"""G-640: Grafiği büyütme (Yağız, 12.12: "grafik ekranını büyütme seçeneği").

Sol araç çubuğundaki düğme üst çubuğu, alt menü çubuklarını, strateji panelini ve sembol listesini gizler;
grafik pencereyi doldurur. Aynı düğme ya da Esc eski görünüme döner. Açık menü/çizim varken Esc önce onları kapatır.
"""


def _chart_box(app):
    return app.page.locator("#grafik").bounding_box()


def test_maximize_button_fills_window_and_restores(app):
    app.open()
    page = app.page
    button = page.locator("#grafik-buyut")
    assert button.get_attribute("aria-pressed") == "false"
    before = _chart_box(app)

    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    for selector in (".ust", "#alt-panel", ".izleme"):
        assert not page.locator(selector).is_visible(), selector
    assert page.locator("#cizim-araclari").is_visible()  # çizim araçları büyük grafikte de kullanılır
    page.wait_for_function(f"document.querySelector('#grafik canvas').getBoundingClientRect().width > {before['width'] + 150}")
    after = _chart_box(app)
    viewport = page.viewport_size
    assert after["width"] > before["width"] + 150 and after["height"] > before["height"] + 150
    assert after["width"] >= viewport["width"] - 60  # sadece araç çubuğu kadar boşluk
    footer = page.locator("footer.atif")  # TradingView atfı lisans gereği görünür kalır
    assert footer.is_visible()
    assert after["height"] >= viewport["height"] - footer.bounding_box()["height"] - 4

    button.click()
    assert button.get_attribute("aria-pressed") == "false"
    for selector in (".ust", "#alt-panel", ".izleme"):
        assert page.locator(selector).is_visible(), selector
    page.wait_for_function(f"Math.abs(document.querySelector('#grafik').getBoundingClientRect().width - {before['width']}) < 2")
    assert app.problems == []


def test_escape_restores_but_first_cancels_drawing_tool(app):
    app.open()
    page = app.page
    page.locator("#grafik-buyut").click()
    assert not page.locator(".ust").is_visible()

    page.locator("[data-arac='dikdortgen']").click()  # çizim aracı seçili: Esc önce aracı bırakır
    page.keyboard.press("Escape")
    assert page.locator("[data-arac='dikdortgen']").get_attribute("aria-pressed") == "false"
    assert not page.locator(".ust").is_visible()

    page.locator("#grafik-ayarlari-dugmesi").click()  # açık panel: Esc önce paneli kapatır
    assert page.locator("#grafik-ayarlari").is_visible()
    page.keyboard.press("Escape")
    assert not page.locator("#grafik-ayarlari").is_visible()
    assert not page.locator(".ust").is_visible()

    page.keyboard.press("Escape")
    assert page.locator(".ust").is_visible()
    assert page.locator("#grafik-buyut").get_attribute("aria-pressed") == "false"
    assert app.problems == []
