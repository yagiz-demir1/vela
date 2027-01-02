"""G-2280…G-2282 (Yağız 02.01.2027): "Uzun Vade" ve "Tarama ve Analiz" altında Teknik / Temel analiz; içleri boş."""

import pytest

SOON = ["uzun-vade", "teknik-analiz", "temel-analiz"]


def test_long_term_button_sits_next_to_the_workshop_and_says_soon(app):
    app.open()
    ids = app.page.eval_on_selector_all(".ust > button.dugme", "bs => bs.map(b => b.id)")
    assert ids[ids.index("sayfa-atolye") + 1] == "sayfa-uzun-vade"
    app.page.click("#sayfa-uzun-vade")
    assert app.page.inner_text("#uzun-vade").strip() == "Yakında"
    assert app.page.get_attribute("#sayfa-uzun-vade", "aria-pressed") == "true"
    assert app.page.is_hidden(".govde")
    app.page.click("#sayfa-anasayfa")
    assert app.page.is_hidden("#uzun-vade") and app.page.is_visible(".govde")


def test_scan_and_analysis_holds_two_empty_analysis_pages(app):
    app.open()
    assert app.page.inner_text("#sayfa-tarama-sistemleri") == "Tarama ve Analiz"
    app.page.click("#sayfa-tarama-sistemleri")
    labels = app.page.eval_on_selector_all("#tarama-sekmeleri button", "bs => bs.map(b => b.textContent)")
    assert labels == ["Tarayıcı", "Faktör testleri", "Teknik analiz", "Temel analiz"]
    for name in ("teknik-analiz", "temel-analiz"):
        app.page.click(f"#sayfa-{name}")
        assert app.page.inner_text(f"#{name}").strip() == "Yakında"
        assert app.page.is_hidden("#tarayici") and app.page.is_hidden(".govde")
        assert app.page.is_visible("#tarama-sekmeleri")


@pytest.mark.parametrize("width", [1280, 390])
def test_top_bar_buttons_stay_reachable(app, width):
    app.page.set_viewport_size({"width": width, "height": 800})
    app.open()
    for name in SOON[:1]:
        app.page.click(f"#sayfa-{name}")
        assert app.page.is_visible(f"#{name}")
    app.page.click("#ayarlar", trial=True)
    assert app.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("language", ["tr", "en", "de"])
def test_top_bar_stays_on_one_line_at_1280(app, language):
    app.page.set_viewport_size({"width": 1280, "height": 720})
    app.open()
    app.page.evaluate("(dil) => localStorage.setItem('vela.dil', dil)", language)
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("document.querySelector('.ust').getBoundingClientRect().height") < 60
