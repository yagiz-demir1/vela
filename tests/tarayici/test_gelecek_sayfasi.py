"""G-2331: Uzun Vade → Gelecek sayfası. Sahte fiyatlar dört yıldan kısadır; en kısa geçmiş şartı bu testlerde üç yıldır."""

import pytest
from test_sepet_gecmisi import MIX, number

from vela.engine import future_range
from vela.ui import baskets

MIDDLE = "#gelecek-ozet .buyuk-rakam:first-child strong"


@pytest.fixture(autouse=True)
def _three_years_are_enough(monkeypatch):
    monkeypatch.setattr(future_range, "MIN_MONTHS", 36)


def open_future(app) -> dict:
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    with app.page.expect_response("**/api/baskets/future") as answer:
        app.page.click("#sayfa-gelecek")
    app.page.wait_for_selector("#gelecek-sonuc:not([hidden])")
    return answer.value.json()


def digits(text: str) -> float:
    return number(text.replace(".", ""))


def test_page_shows_the_range_the_probability_and_the_chart(app):
    found = open_future(app)
    page = app.page
    assert digits(page.inner_text(MIDDLE)) == round(found["bantlar"]["p50"][-1])
    summary = page.inner_text("#gelecek-ozet")
    assert "15 yıl sonra" in summary and "Hedefe ulaşma olasılığı" in summary and "Yatırılandan az kalma" in summary
    assert page.is_hidden("#grafik") and page.locator("#gelecek").bounding_box()["y"] < 80  # grafik ekranı arkada kalmaz
    assert page.locator("#gelecek-grafik canvas").count() > 0
    legend = page.inner_text("#gelecek-grafik .egri-aciklamasi")
    assert "10 sonuçtan 9'u" in legend and "Sonuçların yarısı" in legend and "Hedef" in legend
    notes = page.inner_text("#gelecek-notlar")
    assert "55.000" in notes and "Söz değil, olasılık aralığı" in notes and "yılda %2 enflasyonla" in notes


def test_bands_are_painted_around_the_middle_line(app):
    open_future(app)
    # Son ayların sütununda en az üç ayrı ton vardır: zemin, açık bant ve koyu bant.
    shades = app.page.evaluate("""() => {
      const found = new Set();
      for (const canvas of document.querySelectorAll('#gelecek-grafik canvas')) {
        if (canvas.width < 300 || canvas.height < 200) continue;
        const pixels = canvas.getContext('2d').getImageData(Math.round(canvas.width * 0.93), 0, 1, canvas.height).data;
        const runs = {};
        for (let i = 0; i < pixels.length; i += 4) { const key = pixels.slice(i, i + 4).join(); runs[key] = (runs[key] ?? 0) + 1; }
        for (const [key, count] of Object.entries(runs)) if (count > 8) found.add(key);
      }
      return found.size;
    }""")
    assert shades >= 3


def test_empty_target_hides_the_probability(app):
    open_future(app)
    with app.page.expect_response("**/api/baskets/future") as answer:
        app.page.fill("#gelecek-hedef", "")
    assert answer.value.json()["hedef"] is None
    app.page.wait_for_function("() => !document.getElementById('gelecek-ozet').textContent.includes('Hedefe ulaşma')")
    assert "Hedef" not in app.page.inner_text("#gelecek-grafik .egri-aciklamasi")


def test_years_and_money_are_remembered(app):
    open_future(app)
    page = app.page
    with page.expect_response("**/api/baskets/future") as answer:
        page.select_option("#gelecek-yil", "20")
        page.fill("#gelecek-aylik", "400")
    request = answer.value.request.post_data_json
    assert (request["yil"], request["aylik"], request["dengeleme"]) == (20, 400, "ceyrek")
    page.reload()
    page.wait_for_selector("#gelecek-sonuc:not([hidden])")
    assert (page.input_value("#gelecek-yil"), page.input_value("#gelecek-aylik")) == ("20", "400")


def test_lira_choice_of_the_other_pages_becomes_euro_here(app):
    app.page.add_init_script("localStorage.setItem('vela.uzun.para', 'TRY')")
    found = open_future(app)
    assert found["para"] == "EUR" and app.page.input_value("#gelecek-para") == "EUR"
    assert app.page.locator("#gelecek-para option").all_inner_texts() == ["Avro", "Dolar"]


def test_short_history_says_why_there_is_no_range(app, monkeypatch):
    monkeypatch.setattr(future_range, "MIN_MONTHS", 60)
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.click("#sayfa-gelecek")
    app.page.wait_for_selector('#gelecek-durum[data-durum="hata"]')
    assert "en az 5 yıllık ortak geçmiş" in app.page.inner_text("#gelecek-durum") and app.page.is_hidden("#gelecek-sonuc")


def test_without_a_basket_the_page_says_what_to_do(app):
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.click("#sayfa-gelecek")
    app.page.wait_for_function("() => document.getElementById('gelecek-durum').textContent.startsWith('Önce Sepet')")


def test_page_fits_a_phone(app):
    open_future(app)
    app.page.set_viewport_size({"width": 390, "height": 844})
    assert app.page.evaluate("document.documentElement.scrollWidth") <= 390
