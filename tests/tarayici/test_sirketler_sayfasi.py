"""G-2324: Uzun Vade → Şirketler sayfası. Sahte kaynakta bütün hisselerin bilançosu aynı, SNDK'nınki okunamaz."""

import json

from vela.ui import baskets


def save(name, *symbols):
    share = 100 // len(symbols)
    shares = [100 - share * (len(symbols) - 1), *[share] * (len(symbols) - 1)]
    baskets.save_basket(name, "kendi", [{"sembol": s, "pay": p} for s, p in zip(symbols, shares, strict=True)])


def open_companies(app):
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.click("#sayfa-sirketler")
    settled(app.page)
    return app.page


def settled(page):
    page.wait_for_function("() => document.getElementById('sirketler-durum').dataset.durum !== 'calisiyor'")


def cells(page, symbol):
    return page.locator(f'#sirketler-tablosu tr[data-sembol="{symbol}"] td').all_inner_texts()


def order(page):
    return page.eval_on_selector_all("#sirketler-tablosu tbody tr", "rows => rows.map(row => row.dataset.sembol)")


def fake(page, path, answer):
    asked = []

    def reply(route):
        asked.append(json.loads(route.request.post_data))
        status, body = answer(asked[-1])
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    page.route(f"**{path}", reply)
    return asked


def test_page_without_a_basket_says_what_to_do(app):
    page = open_companies(app)
    assert page.inner_text("#sirketler-durum") == "Önce Sepet sayfasında bir sepet kaydet."
    assert page.is_hidden("#sirketler-cerceve") and page.is_hidden("#sirketler-hesapla") and page.is_hidden("#grafik")


def test_statements_of_the_stocks_in_the_basket_are_listed(app):
    save("Karma", "AAPL", "SPY", "SNDK")
    save("Fonlar", "SPY")
    page = open_companies(app)
    assert order(page) == ["AAPL", "SNDK"]  # fonun bilançosu yok
    # 690/474, 227/690, 227/490, 330/490; F/K grafikteki hesap (G-2329), kaynağın hazır 4,1'i değil
    assert cells(page, "AAPL")[1:] == ["+%45,6", "%32,9", "%46,3", "0,67", "1,11", cells(page, "AAPL")[6], "–", "–"]
    assert cells(page, "SNDK")[1:] == ["–"] * 8
    assert page.locator('#sirketler-tablosu tr[data-sembol="SNDK"] .uyari-isareti').count() == 1
    assert page.inner_text("#sirketler-not") == "Hisse olmadığı için burada yok: SPY"
    page.click("#sirketler-sepetleri button:has-text('Fonlar')")
    assert page.inner_text("#sirketler-durum") == "Bu sepette hisse yok." and page.is_hidden("#sirketler-cerceve")
    page.reload()
    page.click("#sayfa-uzun-vade")
    page.wait_for_selector("#sirketler-sepetleri button[aria-pressed='true']:has-text('Fonlar')")  # seçim hatırlanır
    app.problems.clear()  # SNDK'nın beklenen hatası


def test_old_record_is_replaced_when_the_new_one_arrives(app):
    # G-2328: süresi geçmiş kayıt fiyatlı oranları boş gelir; yenisi inince sayfaya yeniden girmeden dolmalı
    save("Hisseler", "AAPL")
    page = app.page
    asked = []

    def reply(route):
        asked.append(route.request.url)
        answer = route.fetch().json()
        if len(asked) < 3:
            answer = {**answer, "stale": True, "stats": {**answer["stats"], "pe": None, "pb": None}}
        route.fulfill(json=answer)

    page.route("**/api/financials?*", reply)
    page.clock.install()
    open_companies(app)
    pe = page.locator('#sirketler-tablosu tr[data-sembol="AAPL"] td').nth(5)
    assert pe.inner_text() == "–"
    for seconds in (5, 10):  # financials.js: REFRESH_WAITS
        with page.expect_response("**/api/financials?*"):
            page.clock.run_for(seconds * 1000)
    page.wait_for_function("(row) => document.querySelector(row).textContent === '1,11'",
                           arg='#sirketler-tablosu tr[data-sembol="AAPL"] td:nth-child(6)')
    page.clock.run_for(60_000)
    assert len(asked) == 3  # yenisi geldi: bir daha sorulmaz


def test_valuation_and_score_are_asked_only_by_the_button(app):
    save("Hisseler", "THYAO.IS", "AAPL", "MSFT")
    sign = {"cheap": 2, "expensive": 0, "signals": 5}
    page = app.page
    valued = fake(page, "/api/scan/valuation", lambda asked: (200, {"rows": [
        {"symbol": "AAPL", "verdict": {"key": "pahali", "label": "Pahalı", **sign}},
        {"symbol": "MSFT", "verdict": {"key": "ucuz", "label": "Ucuz", **sign}}], "errors": {"THYAO.IS": "Fiyat verisi güncel değil"}}))
    scored = fake(page, "/api/factor/score", lambda asked: (400, {"detail": "Liste okunamadı."}) if asked["universe"] == "BIST100"
                  else (200, {"rows": [{"symbol": "AAPL", "toplam": 40.5}], "missing": {"MSFT": "Puanlanamadı: fiyat yok."}}))
    open_companies(app)
    assert valued == [] and scored == []
    page.click("#sirketler-hesapla")
    settled(page)
    assert valued == [{"symbols": ["THYAO.IS", "AAPL", "MSFT"]}]
    assert sorted(item["universe"] for item in scored) == ["BIST100", "SP500"]  # her hisse kendi endeksiyle
    assert cells(page, "AAPL")[7:] == ["Pahalı", "40,5 / 69"] and cells(page, "MSFT")[7:] == ["Ucuz", "–"]
    row = page.locator('#sirketler-tablosu tr[data-sembol="MSFT"] td')
    assert row.nth(8).get_attribute("title") == "Puanlanamadı: fiyat yok."
    assert page.locator('#sirketler-tablosu tr[data-sembol="THYAO.IS"] td').nth(7).get_attribute("title") == "Fiyat verisi güncel değil"
    assert page.inner_text("#sirketler-durum") == "Liste okunamadı." and page.is_enabled("#sirketler-hesapla")  # biri düşse öbürü yazılır
    page.click("#sirketler-tablosu th:has-text('Değerleme')")
    assert order(page) == ["MSFT", "AAPL", "THYAO.IS"]  # ucuz önce, bilinmeyen sonda
    app.problems.clear()  # beklenen 400


def test_row_opens_the_financials_and_back_returns(app):
    save("Hisseler", "MSFT", "AAPL")
    page = open_companies(app)
    page.click('#sirketler-tablosu tr[data-sembol="MSFT"]')
    page.wait_for_function("() => location.hash === '#MSFT/finansallar'")
    assert page.is_visible("#sekme-finansallar") and page.is_hidden("#sirketler")
    assert page.get_attribute("#sekme-finansallar", "aria-selected") != "false"
    page.go_back()
    page.wait_for_selector("#sirketler-tablosu tr[data-sembol='MSFT']")
    assert app.problems == []


def test_page_fits_the_phone(app):
    save("Hisseler", "AAPL")
    page = open_companies(app)
    page.set_viewport_size({"width": 390, "height": 800})
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
