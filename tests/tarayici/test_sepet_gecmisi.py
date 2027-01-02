"""G-2317, G-2318: Sepet sayfasında risk payı ve Uzun Vade → Geçmiş sayfası (sahte fiyatlar: 02.01.2023 – 27.11.2026)."""

from vela.ui import baskets

MIX = [{"sembol": "SPY", "pay": 40}, {"sembol": "AAPL", "pay": 35}, {"sembol": "SXR8.DE", "pay": 25}]


def open_basket(app) -> None:
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.wait_for_selector("#sepet-risk-ozeti:not([hidden])")


def open_history(app) -> None:
    open_basket(app)
    app.page.click("#sepet-dene")
    app.page.wait_for_selector("#sepet-gecmisi-sonuc:not([hidden])")


def number(text: str) -> float:
    return float("".join(c for c in text if c.isdigit() or c in ",-").replace(",", "."))


def test_risk_shares_are_shown_beside_the_money_and_add_up(app):
    open_basket(app)
    page = app.page
    shares = [number(text) for text in page.locator("#sepet-tablosu tbody .sepet-risk-payi").all_inner_texts()]
    assert len(shares) == 3 and abs(sum(shares) - 100) < 0.3
    assert page.locator("#sepet-tablosu tbody .sepet-cubuk").count() == 6
    assert page.locator("#sepet-birlikte-tablosu tbody tr").count() == 3
    page.fill('tr[data-sembol="AAPL"] input', "10")  # toplam 75: eski sayılar kalmaz
    page.wait_for_selector("#sepet-risk-ozeti", state="hidden")
    assert page.is_disabled("#sepet-dene")
    page.fill('tr[data-sembol="SPY"] input', "65")
    page.wait_for_selector("#sepet-risk-ozeti:not([hidden])")


def test_history_shows_figures_charts_comparison_and_tables(app):
    open_history(app)
    page = app.page
    assert page.locator("#sepet-gecmisi-ozet .buyuk-rakam").count() == 4
    assert page.locator("#sepet-gecmisi-bolumler .aday-grafigi canvas").count() > 0
    assert page.eval_on_selector_all("#sepet-gecmisi-bolumler tr[data-sira]", "rows => rows.map(r => r.dataset.sira)") == ["sepet", "esit", "dunya"]
    assert page.locator(".rapor-aylar tbody tr").count() == 4
    period = page.inner_text("#sepet-gecmisi-donem")
    assert "02.01.2023 – 27.11.2026" in period and "vergi hesaba katılmadı" in period and "Hisseler bugün bilinerek seçildi" in period
    assert "21.500" in page.inner_text("#sepet-gecmisi-ozet")  # 10.000 + 46 × 250


def test_inputs_change_the_result_and_are_remembered(app):
    open_history(app)
    page = app.page
    with page.expect_response("**/api/baskets/history") as answer:
        page.fill("#sepet-aylik", "0")
    assert answer.value.json()["ozet"]["sepet"]["paid"] == 10000
    with page.expect_response("**/api/baskets/history") as answer:
        page.fill("#sepet-ilk-gun", "2025-01-01")
        page.dispatch_event("#sepet-ilk-gun", "change")
    assert answer.value.json()["ilk"] == "2025-01-01"
    with page.expect_response("**/api/baskets/history") as answer:
        page.select_option("#sepet-gecmisi-para", "USD")
    assert answer.value.json()["para"] == "USD"
    page.click("#sayfa-sepet")
    assert page.input_value("#sepet-para") == "USD"
    page.reload()
    app.wait_until_ready()
    assert page.input_value("#sepet-aylik") == "0"


def test_no_money_and_no_basket_are_explained(app):
    open_history(app)
    page = app.page
    page.fill("#sepet-aylik", "0")
    with page.expect_response(lambda response: response.status == 400):
        page.fill("#sepet-baslangic", "0")
    page.wait_for_selector('#sepet-gecmisi-durum[data-durum="hata"]')
    assert page.is_hidden("#sepet-gecmisi-sonuc")
    app.problems.clear()  # beklenen 400
    baskets.delete_basket("Dengeli")
    page.click("#sayfa-sepet")
    page.wait_for_function("() => document.getElementById('sepet-adi').value === ''")
    page.click("#sayfa-sepet-gecmisi")
    page.wait_for_function("() => document.getElementById('sepet-gecmisi-durum').textContent.startsWith('Önce Sepet')")


def test_pages_fit_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    open_history(app)
    assert app.page.evaluate("document.documentElement.scrollWidth") <= 390
    app.page.click("#sayfa-sepet")
    assert app.page.evaluate("document.documentElement.scrollWidth") <= 390
    assert app.page.evaluate("(() => { const s = document.getElementById('sepet'); return s.getBoundingClientRect().bottom <= innerHeight; })()")
