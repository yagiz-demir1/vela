"""G-2327: Uzun Vade'nin kendi görünümü: kutular, sepetin büyümesi ve zemin (sahte fiyatlar: 02.01.2023 – 27.11.2026)."""

import pytest
from test_sepet_gecmisi import MIX, number

from vela.ui import baskets

FIGURE = "#sepet-buyume-rakamlar .buyuk-rakam:first-child strong"


def open_basket(app) -> None:
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.wait_for_selector(FIGURE)


def test_basket_page_draws_the_growth_of_one_payment(app):
    with app.page.expect_response("**/api/baskets/history") as answer:
        open_basket(app)
    request, found = answer.value.request.post_data_json, answer.value.json()
    assert (request["baslangic"], request["aylik"], request["bas"]) == (10000, 0, None)
    page = app.page
    page.wait_for_selector("#sepet-buyume-grafik canvas")
    assert number(page.inner_text(FIGURE).replace(".", "")) == round(found["ozet"]["sepet"]["final"])
    notes = page.inner_text("#sepet-buyume-not")
    assert "vergi hesaba katılmadı" in notes and "Hisseler bugün bilinerek seçildi" in notes


def test_pointer_on_the_chart_shows_the_value_of_that_day(app):
    open_basket(app)
    page = app.page
    final = page.inner_text(FIGURE)
    box = page.locator("#sepet-buyume-grafik").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + 100)
    page.wait_for_function("([selector, text]) => document.querySelector(selector).textContent !== text", arg=[FIGURE, final])
    assert "27.11.2026" not in page.inner_text("#sepet-buyume-rakamlar .buyuk-rakam:first-child")
    page.mouse.move(5, 5)
    page.wait_for_function("([selector, text]) => document.querySelector(selector).textContent === text", arg=[FIGURE, final])


def test_growth_follows_unsaved_shares_but_not_the_name(app):
    open_basket(app)
    page = app.page
    sent = []
    page.on("request", lambda request: sent.append(request.url) if request.url.endswith("/history") else None)
    page.fill("#sepet-adi", "Yeni ad")
    page.wait_for_timeout(800)  # bekleme süresi (500 ms) geçtiği halde istek yok
    assert sent == [] and page.is_visible(FIGURE)
    page.fill('#sepet-tablosu tr[data-sembol="AAPL"] input', "10")  # toplam 75
    page.wait_for_selector(FIGURE, state="detached")
    assert "%100" in page.inner_text("#sepet-buyume-durum")
    with page.expect_response("**/api/baskets/history") as answer:
        page.fill('#sepet-tablosu tr[data-sembol="SPY"] input', "65")
    assert [row["pay"] for row in answer.value.request.post_data_json["varliklar"]] == [65, 10, 25]


def test_only_the_button_that_works_is_shown(app):
    open_basket(app)
    page = app.page
    assert page.is_visible("#sepet-dene") and page.is_hidden("#sepet-kaydet")
    page.fill("#sepet-adi", "Yeni ad")
    assert page.is_hidden("#sepet-dene") and page.is_enabled("#sepet-kaydet")
    page.click("#sepet-kaydet")
    page.wait_for_selector("#sepet-dene")
    assert page.is_hidden("#sepet-kaydet")


def test_strip_is_as_wide_as_the_shares(app):
    open_basket(app)
    widths = app.page.eval_on_selector_all("#sepet-seridi i", "parts => parts.map(part => part.style.width)")
    assert widths == ["40%", "35%", "25%"]


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece"])
def test_background_differs_a_little_from_the_strategy_side(app, theme):
    app.page.add_init_script(f"localStorage.setItem('vela.tema', '{theme}')")
    open_basket(app)
    # Aynı programın parçası: zemin başka ama yakın; kutu da zeminden ayrılır.
    strategy, page_ground, card = app.page.evaluate("""() => {
      const pixel = (color) => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = color; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3); };
      return [document.body, document.getElementById('sepet'), document.getElementById('sepet-buyume')].map((node) => pixel(getComputedStyle(node).backgroundColor));
    }""")
    far = [max(abs(a - b) for a, b in zip(one, other, strict=True)) for one, other in ((strategy, page_ground), (page_ground, card))]
    assert all(3 <= distance <= 40 for distance in far), (strategy, page_ground, card)


def test_boxes_stand_side_by_side_and_stack_on_a_phone(app):
    open_basket(app)
    page = app.page
    growth, shares = (page.locator(name).bounding_box() for name in ("#sepet-buyume", ".uzun-paylar"))
    assert growth["y"] == shares["y"] and growth["x"] + growth["width"] < shares["x"]
    page.set_viewport_size({"width": 390, "height": 844})
    growth, shares = (page.locator(name).bounding_box() for name in ("#sepet-buyume", ".uzun-paylar"))
    assert growth["x"] == shares["x"] and growth["y"] + growth["height"] < shares["y"]
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
