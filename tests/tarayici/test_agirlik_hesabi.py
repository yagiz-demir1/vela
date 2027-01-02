"""G-2333: Uzun Vade → Sepet → Hesapla: önerilen paylar, görüş ve kullanma (sahte fiyatlar: 02.01.2023 – 27.11.2026)."""

import pytest
from test_sepet_gecmisi import MIX, number

from vela.ui import baskets

SHARES = "#sepet-hesap-tablosu .oneri"


def open_weights(app) -> dict:
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.wait_for_selector("#sepet-tablosu tr[data-sembol]")
    with app.page.expect_response("**/api/baskets/weights") as answer:
        app.page.click("#sepet-hesapla")
    app.page.wait_for_selector("#sepet-hesap-kullan:enabled")
    return answer.value.json()


def suggested(app) -> list[float]:
    return [number(text) for text in app.page.locator(SHARES).all_inner_texts()]


def choose(app, method) -> dict:
    with app.page.expect_response("**/api/baskets/weights") as answer:
        app.page.click(f'[data-hesap="{method}"]')
    app.page.wait_for_selector("#sepet-hesap-kullan:enabled")
    return answer.value.json()


def test_suggestion_stands_beside_the_present_shares_and_changes_nothing(app):
    found = open_weights(app)
    page = app.page
    assert suggested(app) == [row["oneri"] for row in found["varliklar"]] and sum(suggested(app)) == pytest.approx(100)
    assert page.locator("#sepet-hesap-tablosu td.soluk").all_inner_texts() == ["%40", "%35", "%25"]
    assert page.is_hidden("#sepet-tablosu") and page.is_hidden("#sepet-dene")
    page.click("#sepet-hesap-vazgec")
    assert page.is_visible("#sepet-tablosu") and page.is_visible("#sepet-dene")  # kaydedilecek değişiklik yok
    assert baskets.load_baskets()["Dengeli"]["varliklar"] == MIX


def test_used_shares_are_saved_with_their_source_and_marked(app):
    found = open_weights(app)
    page = app.page
    page.click("#sepet-hesap-kullan")
    typed = [float(page.input_value(f'#sepet-tablosu tr[data-sembol="{row["sembol"]}"] input')) for row in found["varliklar"]]
    assert typed == [row["oneri"] for row in found["varliklar"]]
    page.wait_for_function("() => document.getElementById('sepet-buyume-not').textContent.includes('fiyatlarla hesaplandı')")
    page.click("#sepet-kaydet")
    page.wait_for_selector("#sepet-dene")
    assert baskets.load_baskets()["Dengeli"]["hesap"] == {"yontem": "risk", "gun": found["son"]}
    page.click("#sepet-dene")
    page.wait_for_function("() => document.getElementById('sepet-gecmisi-donem').textContent.includes('fiyatlarla hesaplandı')")


def test_share_typed_afterwards_removes_the_mark(app):
    open_weights(app)
    page = app.page
    page.click("#sepet-hesap-kullan")
    first, second = (page.locator("#sepet-tablosu input").nth(i) for i in range(2))
    total = float(first.input_value()) + float(second.input_value())
    first.fill("20")
    second.fill(str(round(total - 20, 1)))
    page.click("#sepet-kaydet")
    page.wait_for_selector("#sepet-dene")
    assert "hesap" not in baskets.load_baskets()["Dengeli"]
    assert "fiyatlarla hesaplandı" not in page.inner_text("#sepet-buyume-not")


def test_view_changes_the_suggestion_and_the_box_keeps_the_cursor(app):
    open_weights(app)
    page = app.page
    plain = choose(app, "gorus")
    assert suggested(app) == [40, 35, 25]  # görüş yokken kendi payı
    box = page.locator('#sepet-hesap-tablosu tr[data-sembol="AAPL"] input')
    assert number(box.get_attribute("placeholder")) == plain["varliklar"][1]["varsayilan"]
    with page.expect_response("**/api/baskets/weights") as answer:
        box.fill("45")
    assert answer.value.request.post_data_json["gorusler"] == [{"sembol": "AAPL", "getiri": 45, "guven": "orta"}]
    page.wait_for_selector("#sepet-hesap-kullan:enabled")
    assert suggested(app)[1] > 35 and box.evaluate("node => node === document.activeElement")


def test_refused_calculation_cannot_be_used(app):
    open_weights(app)
    page = app.page
    choose(app, "ortalama")
    page.select_option("#sepet-para", "TRY")
    page.wait_for_selector('#sepet-hesap-durum[data-durum="hata"]')
    assert "enflasyon tahmini" in page.inner_text("#sepet-hesap-durum") and page.is_disabled("#sepet-hesap-kullan")
    assert set(page.locator(SHARES).all_inner_texts()) == {"–"}


def test_other_basket_closes_the_panel_and_one_asset_has_nothing_to_calculate(app):
    baskets.save_basket("Tek", "kendi", [{"sembol": "SPY", "pay": 100}])
    baskets.save_basket("Eşit", "esit", MIX)
    app.open()
    page = app.page
    page.click("#sayfa-uzun-vade")
    page.wait_for_selector("#sepet-tablosu tr[data-sembol]")
    page.click('#sepet-listesi button:text-is("Eşit")')
    page.click("#sepet-hesapla")
    assert page.is_visible("#sepet-hesap")
    page.click('#sepet-listesi button:text-is("Tek")')
    assert page.is_hidden("#sepet-hesap") and page.is_visible("#sepet-tablosu") and page.is_disabled("#sepet-hesapla")


def test_long_past_is_compared_with_equal_shares(app):
    def answered(route):
        found = route.fetch().json()
        found["gecmis"] = {"ilk": "2013-01-02", "yontem": {"yillik": 0.05, "dusus": -0.2}, "esit": {"yillik": 0.06, "dusus": -0.39}}
        route.fulfill(json=found)

    app.page.route("**/api/baskets/weights", answered)
    open_weights(app)
    text = app.page.inner_text("#sepet-hesap-gecmisi")
    assert "02.01.2013" in text and "Risk Parity" in text and "Eşit pay" in text and "39" in text


def test_panel_fits_a_phone(app):
    open_weights(app)
    choose(app, "gorus")
    app.page.set_viewport_size({"width": 390, "height": 844})
    assert app.page.evaluate("document.documentElement.scrollWidth") <= 390
