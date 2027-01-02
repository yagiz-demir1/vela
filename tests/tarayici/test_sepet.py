"""G-2311, G-2312: "Strateji | Uzun Vade" alanları ve Uzun Vade → Sepet sayfası."""

import pytest

from vela.ui import baskets


def add(page, text: str, symbol: str) -> None:
    page.fill("#sepet-ekle", text)
    page.click(f'#sepet-oneriler [data-sembol="{symbol}"]')
    page.wait_for_selector(f'#sepet-tablosu tr[data-sembol="{symbol}"]')


def open_page(app) -> None:
    app.open()
    with app.page.expect_response("**/api/baskets"):
        app.page.click("#sayfa-uzun-vade")
    app.page.wait_for_selector("#sepet-yeni")


def test_workspace_switch_changes_the_whole_menu_and_goes_back(app):
    app.open()
    app.page.click("#sayfa-piyasa-bakisi")
    app.page.wait_for_selector("#piyasa", state="visible")
    app.page.click("#sayfa-uzun-vade")
    assert app.page.is_visible("#sepet") and app.page.is_visible("#sayfa-sepet")
    assert app.page.is_hidden("#sayfa-atolye") and app.page.is_hidden("#sayfa-anasayfa") and app.page.is_hidden("#piyasa-sekmeleri")
    assert app.page.get_attribute("#sayfa-uzun-vade", "aria-pressed") == "true"
    assert app.page.get_attribute("#alan-strateji", "aria-pressed") == "false"
    app.page.click("#alan-strateji")
    assert app.page.is_visible("#piyasa") and app.page.is_visible("#sayfa-atolye") and app.page.is_hidden("#sayfa-sepet")
    app.page.click("#sayfa-uzun-vade")
    app.page.go_back()
    app.page.wait_for_selector("#piyasa", state="visible")
    assert app.page.get_attribute("#alan-strateji", "aria-pressed") == "true"


def test_basket_is_built_saved_and_still_there_after_reload(app):
    open_page(app)
    page = app.page
    assert page.is_disabled("#sepet-kaydet") and page.is_hidden("#sepet-sil")
    page.fill("#sepet-adi", "Dengeli")
    add(page, "apple", "AAPL")
    add(page, "thyao", "THYAO.IS")
    page.fill('tr[data-sembol="AAPL"] input', "60")
    assert page.inner_text("#sepet-toplam") == "60" and page.is_disabled("#sepet-kaydet")  # toplam 100 değil
    page.fill('tr[data-sembol="THYAO.IS"] input', "40")
    page.click("#sepet-kaydet")
    page.wait_for_selector('#sepet-durum[data-durum="tamam"]')
    page.reload()
    app.wait_until_ready()
    page.wait_for_selector('tr[data-sembol="AAPL"]')
    assert page.input_value("#sepet-adi") == "Dengeli"
    assert page.input_value('tr[data-sembol="THYAO.IS"] input') == "40"


def test_equal_share_divides_and_hides_the_boxes(app):
    open_page(app)
    page = app.page
    page.fill("#sepet-adi", "Eşit")
    add(page, "apple", "AAPL")
    add(page, "thyao", "THYAO.IS")
    page.click('#sepet-yontemi [data-yontem="esit"]')
    assert page.locator("#sepet-tablosu input").count() == 0
    assert page.inner_text("#sepet-toplam") == "100"
    page.click("#sepet-kaydet")
    page.wait_for_selector('#sepet-durum[data-durum="tamam"]')
    assert [row["pay"] for row in baskets.load_baskets()["Eşit"]["varliklar"]] == [50, 50]


def test_rename_and_delete(app):
    baskets.save_basket("Bir", "kendi", [{"sembol": "AAPL", "pay": 100}])
    baskets.save_basket("İki", "kendi", [{"sembol": "THYAO.IS", "pay": 100}])
    open_page(app)
    page = app.page
    page.wait_for_selector('tr[data-sembol="AAPL"]')
    page.fill("#sepet-adi", "İki")
    page.click("#sepet-kaydet")
    page.wait_for_selector('#sepet-durum[data-durum="hata"]')
    assert "Bu adla bir sepet var" in page.inner_text("#sepet-durum")
    page.fill("#sepet-adi", "Üç")
    page.click("#sepet-kaydet")
    page.wait_for_selector('#sepet-durum[data-durum="tamam"]')
    assert list(baskets.load_baskets()) == ["Üç", "İki"]
    page.click("#sepet-sil")
    page.click("#sepet-sil")
    page.wait_for_selector('tr[data-sembol="THYAO.IS"]')
    assert list(baskets.load_baskets()) == ["İki"]


def test_index_is_not_offered(app):
    open_page(app)
    app.page.fill("#sepet-ekle", "XU030")
    assert app.page.locator('#sepet-oneriler [data-sembol="XU030.IS"]').count() == 0


@pytest.mark.parametrize("width", [1280, 390])
def test_page_fits_the_window(app, width):
    baskets.save_basket("Dengeli", "kendi", [{"sembol": "AAPL", "pay": 60}, {"sembol": "THYAO.IS", "pay": 40}])
    app.page.set_viewport_size({"width": width, "height": 800})
    open_page(app)
    app.page.wait_for_selector('tr[data-sembol="AAPL"]')
    assert app.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    share = app.page.locator('tr[data-sembol="AAPL"] input').bounding_box()
    assert share["x"] + share["width"] <= width  # pay kutusu kaydırmadan görünür
    app.page.click("#ayarlar", trial=True)


def test_delete_question_does_not_pass_to_another_basket(app):
    for name in ("Bir", "İki"):
        baskets.save_basket(name, "esit", [{"sembol": "AAPL", "pay": 100}])
    open_page(app)
    page = app.page
    page.click('#sepet-listesi button:text-is("Bir")')
    page.click("#sepet-sil")
    page.click('#sepet-listesi button:text-is("İki")')
    assert page.inner_text("#sepet-sil") == "Sil"
    page.click("#sepet-sil")
    assert set(baskets.load_baskets()) == {"Bir", "İki"}


def test_equal_shares_stay_saveable_when_typed_by_hand(app):
    symbols = ["AAPL", "THYAO.IS", "SPY", "QQQ", "GLD", "TLT", "EEM"]  # 7 × 14,29 = 100,03; son pay artığı alır
    baskets.save_basket("Yedi", "esit", [{"sembol": symbol, "pay": 0} for symbol in symbols])
    open_page(app)
    app.page.wait_for_selector('tr[data-sembol="EEM"]')
    app.page.click('#sepet-yontemi [data-yontem="kendi"]')
    assert app.page.input_value('tr[data-sembol="EEM"] input') == "14.26"
    assert app.page.is_enabled("#sepet-kaydet")


def test_two_fast_presses_save_once(app):
    open_page(app)
    page = app.page
    page.fill("#sepet-adi", "Hızlı")
    add(page, "apple", "AAPL")
    sent = []
    page.on("request", lambda request: sent.append(request) if request.method == "PUT" else None)
    page.evaluate("() => { const b = document.getElementById('sepet-kaydet'); b.click(); "
                  "document.getElementById('sepet-adi').dispatchEvent(new Event('input')); b.click(); }")
    page.wait_for_function("() => !document.getElementById('sepet-kaydet').disabled")
    assert len(sent) == 1 and page.is_visible("#sepet-sil")  # yazılan değişiklik ikinci kayıt için bekliyor


def test_basket_cannot_be_deleted_while_its_save_is_running(app):
    baskets.save_basket("Dengeli", "esit", [{"sembol": "AAPL", "pay": 100}])
    open_page(app)
    page = app.page
    page.wait_for_selector('tr[data-sembol="AAPL"]')
    waiting = []
    page.route("**/api/baskets", lambda route: waiting.append(route))  # kayıttan sonraki liste isteği bekletilir
    page.click('#sepet-yontemi [data-yontem="kendi"]')
    with page.expect_request("**/api/baskets"):
        page.click("#sepet-kaydet")
    assert page.is_disabled("#sepet-sil")
    waiting[0].continue_()
    page.wait_for_selector('#sepet-durum[data-durum="tamam"]')
    assert page.is_enabled("#sepet-sil")


def test_names_arrive_when_symbols_load_after_the_page(app):
    baskets.save_basket("Dengeli", "esit", [{"sembol": "AAPL", "pay": 100}])
    page = app.page
    waiting = []
    page.route("**/api/symbols*", lambda route: waiting.append(route))
    page.goto(app.base_url)
    page.click("#sayfa-uzun-vade")
    page.wait_for_selector('tr[data-sembol="AAPL"]')
    assert page.inner_text('tr[data-sembol="AAPL"] .satir-adi') == "AAPL"
    waiting[0].continue_()
    page.wait_for_function("() => document.querySelector('tr[data-sembol=\"AAPL\"] .satir-adi').textContent === 'Apple'")


def test_connection_error_goes_away_after_a_good_reload(app):
    open_page(app)
    page = app.page
    page.fill("#sepet-adi", "Yazılan")  # değişiklik varken liste yenilenir, sayfa yeniden açılmaz
    page.route("**/api/baskets", lambda route: route.abort())
    page.click("#sayfa-sepet-gecmisi")
    page.click("#sayfa-sepet")
    page.wait_for_selector('#sepet-durum[data-durum="hata"]')
    page.unroute("**/api/baskets")
    page.click("#sayfa-sepet-gecmisi")
    page.click("#sayfa-sepet")
    page.wait_for_function("() => !document.getElementById('sepet-durum').textContent")
    assert page.input_value("#sepet-adi") == "Yazılan"


def test_shares_follow_the_language_of_the_page(app):
    baskets.save_basket("Üçlü", "esit", [{"sembol": symbol, "pay": 0} for symbol in ("AAPL", "SPY", "QQQ")])
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    open_page(app)
    app.page.wait_for_selector('tr[data-sembol="AAPL"]')
    assert app.page.inner_text('#sepet-tablosu tr[data-sembol="AAPL"] td:nth-child(2)') == "33.33"


def test_save_error_stays_after_a_good_reload(app):
    baskets.save_basket("Dengeli", "esit", [{"sembol": "AAPL", "pay": 100}])
    open_page(app)
    page = app.page
    page.wait_for_selector('tr[data-sembol="AAPL"]')
    page.fill("#sepet-adi", "Yazılan")
    page.route("**/api/baskets", lambda route: route.abort())
    page.click("#sayfa-sepet-gecmisi")
    page.click("#sayfa-sepet")
    page.wait_for_selector('#sepet-durum[data-durum="hata"]')
    page.route("**/api/baskets/Yaz*", lambda route: route.fulfill(status=400, json={"detail": "Bu ad kullanılıyor."}))
    page.click("#sepet-kaydet")
    page.wait_for_function("() => document.getElementById('sepet-durum').textContent === 'Bu ad kullanılıyor.'")
    page.unroute("**/api/baskets")
    page.click("#sayfa-sepet-gecmisi")
    with page.expect_response("**/api/baskets"):
        page.click("#sayfa-sepet")
    page.wait_for_timeout(200)
    assert page.inner_text("#sepet-durum") == "Bu ad kullanılıyor."
    app.problems.clear()  # beklenen kesik bağlantı ve 400


@pytest.mark.parametrize("layout", ["klasik", "pano"])
def test_workspace_switch_sits_directly_left_of_settings(app, layout):
    app.page.add_init_script(f"localStorage.setItem('vela.yerlesim', '{layout}')")
    open_page(app)
    assert app.page.evaluate("() => document.documentElement.dataset.yerlesim ?? 'klasik'") == layout
    page = app.page
    for width in (1280, 390):  # telefonda da ikisi aynı satırda kalır
        page.set_viewport_size({"width": width, "height": 800})
        for button in ("#alan-strateji", "#sayfa-uzun-vade"):
            page.click(button)
            switch, settings = (page.locator(name).bounding_box() for name in (".alan-secimi", "#ayarlar"))
            assert 0 <= settings["x"] - switch["x"] - switch["width"] <= 20
            assert abs(settings["y"] + settings["height"] / 2 - switch["y"] - switch["height"] / 2) <= 3
            assert settings["x"] + settings["width"] <= width


@pytest.mark.parametrize("language", ["tr", "de"])
@pytest.mark.parametrize("layout", ["klasik", "pano"])
def test_velmast_name_stays_at_the_left_in_both_workspaces(app, layout, language):
    app.page.add_init_script(f"localStorage.setItem('vela.yerlesim', '{layout}'); localStorage.setItem('vela.dil', '{language}')")
    open_page(app)
    page = app.page
    for width in (1280, 390):
        page.set_viewport_size({"width": width, "height": 800})
        for button in ("#alan-strateji", "#sayfa-uzun-vade"):
            page.click(button)
            # yazı gizlenince (font-size: 0) yalnız 22 piksellik logo kalıyordu
            name = page.locator(".ust .marka").bounding_box()
            # Almancada Strateji'nin sekmeleri 1280'de yazıyla birlikte tek satıra sığmaz: orada logo yeter
            only_logo = language == "de" and width == 1280 and button == "#alan-strateji"
            assert name["x"] < 30 and (only_logo or name["width"] > 70)
            if width == 1280:  # ad görünürken üst çubuk yine tek satır
                assert page.locator(".ust").bounding_box()["height"] < 60
