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
