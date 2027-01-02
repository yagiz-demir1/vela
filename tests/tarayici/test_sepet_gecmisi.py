"""G-2317, G-2318: Sepet sayfasında risk payı ve Uzun Vade → Geçmiş sayfası (sahte fiyatlar: 02.01.2023 – 27.11.2026)."""

from vela.ui import baskets

MIX = [{"sembol": "SPY", "pay": 40}, {"sembol": "AAPL", "pay": 35}, {"sembol": "SXR8.DE", "pay": 25}]


def open_basket(app) -> None:
    baskets.save_basket("Dengeli", "kendi", MIX)
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.click("#sepet-risk > summary")  # G-2327: risk ayrıntısı kapalı başlar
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
    shares = [number(text) for text in page.locator("#sepet-risk-tablosu tbody .sepet-risk-payi").all_inner_texts()]
    assert len(shares) == 3 and abs(sum(shares) - 100) < 0.3
    assert page.locator("#sepet-risk-tablosu tbody .sepet-cubuk").count() == 6
    assert page.locator("#sepet-birlikte-tablosu tbody tr").count() == 3
    page.fill('#sepet-tablosu tr[data-sembol="AAPL"] input', "10")  # toplam 75: eski sayılar kalmaz
    page.wait_for_selector("#sepet-risk-ozeti", state="hidden")
    assert page.is_disabled("#sepet-dene")
    page.fill('#sepet-tablosu tr[data-sembol="SPY"] input', "65")
    page.wait_for_selector("#sepet-risk-ozeti:not([hidden])")


def test_history_shows_figures_charts_comparison_and_tables(app):
    open_history(app)
    page = app.page
    assert page.locator("#sepet-gecmisi-ozet .buyuk-rakam").count() == 4
    assert page.locator("#sepet-gecmisi-birikim .aday-grafigi canvas").count() > 0
    assert page.locator("#sepet-gecmisi-bolumler .aday-grafigi canvas").count() == 0  # kapalı kutuda çizilmez
    page.click("#sepet-gecmisi-ayrinti > summary")
    page.wait_for_selector("#sepet-gecmisi-bolumler .aday-grafigi canvas")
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


def test_hindsight_warning_comes_when_symbols_load_late(app):
    baskets.save_basket("Dengeli", "kendi", MIX)
    page = app.page
    waiting = []
    page.route("**/api/symbols*", lambda route: waiting.append(route))
    page.goto(app.base_url)
    page.click("#sayfa-uzun-vade")
    page.click("#sayfa-sepet-gecmisi")
    page.wait_for_selector("#sepet-gecmisi-sonuc:not([hidden])")
    assert "Hisseler bugün" not in page.inner_text("#sepet-gecmisi-donem")
    waiting[0].continue_()
    page.wait_for_function("() => document.getElementById('sepet-gecmisi-donem').textContent.includes('Hisseler bugün bilinerek')")


def test_list_that_arrives_late_still_shows_the_chosen_basket(app):
    baskets.save_basket("Tek", "esit", [{"sembol": "AAPL", "pay": 100}])
    open_history(app)
    page = app.page
    page.click("#sayfa-sepet")
    page.click('#sepet-listesi button:text-is("Tek")')
    waiting = []
    page.route("**/api/baskets", lambda route: waiting.append(route))
    with page.expect_request("**/api/baskets"):
        page.click("#sayfa-sepet-gecmisi")
    page.fill("#sepet-aylik", "100")  # liste gelmeden hesap istenir: eski sepetle
    sent = []
    page.on("request", lambda request: sent.append(request.post_data_json) if request.url.endswith("/history") else None)
    with page.expect_response("**/api/baskets/history"):
        waiting[0].continue_()
    page.wait_for_function("() => !document.getElementById('sepet-gecmisi-durum').textContent")
    assert len(sent[-1]["varliklar"]) == 1 and page.get_attribute('#sepet-gecmisi-listesi button:text-is("Tek")', "aria-pressed") == "true"


def test_currency_chosen_on_the_other_page_renews_the_risk_of_a_draft(app):
    open_history(app)
    page = app.page
    page.click("#sayfa-sepet")
    page.fill("#sepet-adi", "Yeni ad")
    page.click("#sayfa-sepet-gecmisi")
    page.select_option("#sepet-gecmisi-para", "USD")
    with page.expect_response("**/api/baskets/risk") as answer:
        page.click("#sayfa-sepet")
    assert answer.value.request.post_data_json["para"] == "USD" and page.input_value("#sepet-adi") == "Yeni ad"


def test_currency_works_when_the_browser_stores_nothing(app):
    app.page.add_init_script("Storage.prototype.setItem = () => { throw new Error('kapalı'); }")
    open_history(app)
    with app.page.expect_response("**/api/baskets/history") as answer:
        app.page.select_option("#sepet-gecmisi-para", "USD")
    assert answer.value.json()["para"] == "USD"


def test_old_risk_is_not_shown_under_another_basket(app):
    baskets.save_basket("Öteki", "kendi", [{"sembol": "SPY", "pay": 50}, {"sembol": "AAPL", "pay": 50}])
    open_basket(app)
    page = app.page
    waiting = []
    page.route("**/api/baskets/risk", lambda route: waiting.append(route))
    with page.expect_request("**/api/baskets/risk"):
        page.click('#sepet-listesi button[aria-pressed="false"]:not(#sepet-yeni)')
    assert page.is_hidden("#sepet-risk-ozeti") and page.is_hidden("#sepet-birlikte")
    waiting[0].continue_()
    page.wait_for_selector("#sepet-risk-ozeti:not([hidden])")


def test_late_old_list_does_not_replace_the_new_one(app):
    open_history(app)
    page = app.page
    waiting, hold = [], [True]
    page.route("**/api/baskets", lambda route: waiting.append(route) if hold else route.continue_())
    page.click("#sayfa-sepet")
    with page.expect_request("**/api/baskets"):
        page.click("#sayfa-sepet-gecmisi")
    hold.clear()
    page.click("#sayfa-sepet")
    with page.expect_response("**/api/baskets/history"):
        page.click("#sayfa-sepet-gecmisi")
    assert len(waiting) == 2
    for route in waiting:
        route.fulfill(json=[{"ad": "Eski", "yontem": "esit", "varliklar": [{"sembol": "AAPL", "pay": 100}]}])
    page.wait_for_timeout(300)
    assert page.inner_text("#sepet-gecmisi-listesi") == "Dengeli"
