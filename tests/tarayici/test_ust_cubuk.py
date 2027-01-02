"""G-853 (Yağız 19.12): üst çubuk ve alt başlık düğmelerine açıkken yeniden basmak grafiğe döndürmez; sayfa açık kalır.
Grafiğe sadece üst çubuktaki "Anasayfa" düğmesi (ve tarayıcının geri tuşu) döndürür."""

import pytest

GROUPS = [
    ("#sayfa-atolye", "#atolye-sekmeleri", "#gecmis", "#sayfa-anasayfa"),
    ("#sayfa-haberler", "#haberler-sekmeleri", "#takvim", "#sayfa-anasayfa"),
    ("#sayfa-piyasa-bakisi", "#piyasa-sekmeleri", "#piyasa", "#sayfa-anasayfa"),
    ("#sayfa-tarama-sistemleri", "#tarama-sekmeleri", "#tarayici", "#sayfa-anasayfa"),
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
    app.page.click(back)  # grafiğe sadece "Anasayfa" döndürür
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
    app.page.click("#sayfa-anasayfa")
    app.page.wait_for_selector("#grafik", state="visible")
    assert open_page(app) == ""
    assert app.problems == []


def test_scan_systems_group_sits_right_of_market_view_with_scanner_and_factor_tests(app):
    """G-930 (Yağız 22.12): "piyasa bakışının yanına tarama sistemleri olsun, altında tarayıcı ve faktör testleri"."""
    app.open()
    top = app.page.eval_on_selector_all(".ust > .dugme[id^='sayfa-']", "bs => bs.map(b => b.id)")
    assert top.index("sayfa-tarama-sistemleri") == top.index("sayfa-piyasa-bakisi") + 1
    names = "bs => bs.map(b => b.textContent)"
    assert app.page.eval_on_selector_all("#tarama-sekmeleri button", names) == ["Tarayıcı", "Faktör testleri", "Teknik analiz",
                                                                              "Temel analiz"]  # G-2282
    assert app.page.eval_on_selector_all("#piyasa-sekmeleri button", names) == ["Genel bakış", "Isı haritası", "Sektör gezgini",
                                                                                "Veri sağlığı"]
    assert app.problems == []


def test_page_remembered_under_market_view_before_the_move_opens_the_overview(app):
    """Eski kayıtta Piyasa bakışının son sayfası Tarayıcı olabilir: artık o grupta değil, genel bakış açılır."""
    app.open()
    app.page.evaluate("() => localStorage.setItem('vela.piyasa.sayfa', 'tarayici')")
    app.page.click("#sayfa-piyasa-bakisi")
    app.page.wait_for_selector("#piyasa", state="visible")
    assert app.page.is_hidden("#tarayici")
    assert app.problems == []


def test_top_bar_stays_on_one_line_in_a_1280_window(app):
    """G-930: eklenen başlık düğmesi dar pencerede çubuğu iki satıra taşırmaz."""
    size = app.page.viewport_size
    app.page.set_viewport_size({"width": 1280, "height": 800})
    app.open()
    height = app.page.evaluate("() => document.querySelector('.ust').offsetHeight")
    app.page.set_viewport_size(size)
    assert height < 60
