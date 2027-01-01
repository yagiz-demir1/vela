"""Strateji atölyesi (Yağız, 06.12): sayfalar tek başlık altında, alt başlık olarak. G-540: ileri test yerine çapraz test."""


def test_workshop_groups_three_pages_under_one_heading(app):
    app.open()
    assert app.page.is_hidden("#atolye-sekmeleri") and app.page.is_hidden("#sayfa-gecmis")
    app.page.click("#sayfa-atolye")  # ilk açılış: sonuç geçmişi
    app.page.wait_for_selector("#gecmis", state="visible")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "true"
    names = app.page.locator("#atolye-sekmeleri button").all_text_contents()
    assert names == ["Sonuç geçmişi", "Strateji testi", "Strateji karması", "Nedensellik"]  # G-2025: üç test tek başlıkta
    assert app.page.is_hidden("#test-sekmeleri")

    app.page.click("#sayfa-strateji-testi")
    app.page.wait_for_selector("#arastirma", state="visible")
    app.page.click("#sayfa-capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    assert app.page.is_hidden("#gecmis") and app.page.is_visible("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-capraz", "aria-pressed") == "true"
    assert app.page.get_attribute("#sayfa-gecmis", "aria-pressed") == "false"

    app.page.click("#sayfa-atolye")  # G-853: atölye açıkken başlığa basmak grafiğe döndürmez
    assert app.page.is_visible("#capraz")
    app.page.click("#sayfa-anasayfa")  # grafiğe "Anasayfa" döndürür
    app.page.wait_for_selector("#capraz", state="hidden")
    assert app.page.is_visible("#grafik") and app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "false"
    app.page.click("#sayfa-atolye")  # son açılan alt sayfa hatırlanır
    app.page.wait_for_selector("#capraz", state="visible")

    app.open_market("piyasa")  # atölye dışı sayfada alt başlıklar gizlenir
    app.page.wait_for_selector("#piyasa", state="visible")
    assert app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "false"
    app.page.go_back()  # tarayıcının geri tuşu atölyeye döner
    app.page.wait_for_selector("#capraz", state="visible")
    assert app.page.is_visible("#atolye-sekmeleri")
    assert app.problems == []


def test_strategy_ideas_page_says_what_it_does(app):
    """G-412 (Yağız, 12.12): sayfanın adı ve notu al-sat stratejisi ürettiğini söyler, "araştırma" demez."""
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector("#arastirma", state="visible")
    assert app.page.get_attribute("#arastirma", "aria-label") == "Geriye dönük test"
    assert "araştırma" not in app.page.inner_text("#arastirma .arastirma-ust").lower()


def test_three_tests_stand_under_one_heading(app):
    """G-2025: tek test, parametre ve çapraz test ayrı menü sayfası değil; "Strateji testi" altında."""
    app.open()
    app.page.click("#sayfa-atolye")
    app.page.click("#sayfa-strateji-testi")  # ilk açılış: geriye dönük test
    app.page.wait_for_selector("#arastirma", state="visible")
    names = app.page.locator("#test-sekmeleri button").all_text_contents()
    assert names == ["Geriye dönük test", "Parametre arama", "Çapraz test"]
    app.page.click("#sayfa-parametre")
    app.page.wait_for_selector("#parametre", state="visible")
    assert app.page.is_hidden("#arastirma") and app.page.get_attribute("#sayfa-strateji-testi", "aria-pressed") == "true"
    app.page.click("#sayfa-strateji-testi")  # açıkken basmak sayfayı değiştirmez
    assert app.page.is_visible("#parametre")

    app.page.click("#sayfa-karma")
    app.page.wait_for_selector("#karma", state="visible")
    assert app.page.is_hidden("#test-sekmeleri") and app.page.get_attribute("#sayfa-strateji-testi", "aria-pressed") == "false"
    app.page.click("#sayfa-strateji-testi")  # son açılan test hatırlanır
    app.page.wait_for_selector("#parametre", state="visible")
    app.page.go_back()
    app.page.wait_for_selector("#karma", state="visible")
    app.page.go_forward()
    app.page.wait_for_selector("#parametre", state="visible")
    assert app.page.is_visible("#test-sekmeleri") and app.problems == []


def test_page_remembered_before_the_move_opens_under_the_heading(app):
    app.open()
    app.page.evaluate("() => localStorage.setItem('vela.atolye.sayfa', 'capraz')")
    app.page.click("#sayfa-atolye")
    app.page.wait_for_selector("#capraz", state="visible")
    assert app.page.is_visible("#test-sekmeleri") and app.page.get_attribute("#sayfa-strateji-testi", "aria-pressed") == "true"


def test_headings_fit_on_a_phone(app):
    app.open()
    app.open_workshop("capraz")
    app.page.set_viewport_size({"width": 390, "height": 844})
    assert app.page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
