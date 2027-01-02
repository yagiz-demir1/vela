"""G-2280…G-2282 (Yağız 02.01.2027): "Tarama ve Analiz" altında Teknik / Temel analiz; içleri boş. Uzun Vade G-2311 ile doldu."""

import pytest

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
    app.page.click("#sayfa-uzun-vade")
    assert app.page.is_visible("#sepet")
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
