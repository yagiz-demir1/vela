"""G-1650 (26.12): üst menüde "Piyasa bakışı"nın solunda "Anasayfa" düğmesi; her sayfadan grafiğe döndürür ve
sayfalardaki eski "← Grafik" düğmelerinin yerini alır. G-1651: "Strateji fikri isteği" başlığı kalktı, giriş kutusu durur."""


def open_page(app):
    return app.page.evaluate("() => document.body.dataset.sayfa || ''")


def test_home_button_sits_left_of_market_view(app):
    app.open()
    top = app.page.eval_on_selector_all(".ust > .dugme[id^='sayfa-']", "bs => bs.map(b => b.id)")
    assert top.index("sayfa-anasayfa") == top.index("sayfa-piyasa-bakisi") - 1
    assert app.page.text_content("#sayfa-anasayfa") == "Anasayfa"
    assert app.problems == []


def test_home_button_returns_to_chart_from_a_page(app):
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector("#arastirma", state="visible")
    app.page.click("#sayfa-anasayfa")
    app.page.wait_for_selector("#grafik", state="visible")
    assert open_page(app) == "" and app.page.is_hidden("#atolye-sekmeleri")
    assert app.problems == []


def test_home_button_leaves_the_financials_tab_too(app):
    app.open()
    app.page.click("#sekme-finansallar")
    app.page.click("#sayfa-anasayfa")
    app.page.wait_for_selector("#grafik", state="visible")
    assert app.page.get_attribute("#sekme-grafik", "aria-current") == "page"
    assert app.problems == []


def test_pages_no_longer_have_their_own_chart_button(app):
    app.open()
    assert app.page.eval_on_selector_all("button", "bs => bs.filter(b => b.textContent.trim() === '← Grafik').length") == 0


def test_idea_request_heading_is_gone_but_the_input_stays(app):
    app.open()
    app.open_workshop("arastirma")
    app.page.click('#arastirma-kaynak [data-kaynak="yapay"]')
    app.page.wait_for_selector("#arastirma-istegi", state="visible")
    assert "Strateji fikri isteği" not in app.page.text_content("#arastirma")
    assert app.page.get_attribute("#arastirma-istegi", "aria-label") == "Strateji fikri isteği"
    assert app.problems == []
