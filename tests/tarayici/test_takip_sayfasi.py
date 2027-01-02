"""G-2323: Uzun Vade → Takip sayfası. Sahte olaylar bütün hisselerde aynı: 2024 ve 2025'te temettü, 10.06.2025'te 2:1 bölünme."""

from vela.ui import baskets, trades


def buy(day, symbol, units, price, side="al"):
    return trades.save_trade({"tarih": day, "sembol": symbol, "yon": side, "adet": units, "fiyat": price, "masraf": 0})


def open_holdings(app):
    app.open()
    app.page.click("#sayfa-uzun-vade")
    app.page.click("#sayfa-takip")
    app.page.wait_for_function("() => document.getElementById('takip-durum').dataset.durum !== 'calisiyor'")
    return app.page


def cells(page, symbol):
    return page.locator(f'#takip-varliklar tr[data-sembol="{symbol}"] td').all_inner_texts()


def test_first_purchase_is_typed_edited_and_deleted(app):
    page = open_holdings(app)
    assert page.inner_text("#takip-durum") == "Yaptığın ilk alımı aşağıya yaz." and page.is_hidden("#takip-sonuc")
    assert page.is_hidden("#grafik") and page.is_hidden("#sembol-ara")
    page.fill("#takip-sembol", "vodafone")
    page.click('#takip-oneriler [data-sembol="VOD.L"]')
    assert page.inner_text("#takip-birim") == "(peni)"
    page.fill("#takip-sembol", "aapl")  # listeden seçmeden tam kod da yeter
    page.fill("#takip-gun", "2025-07-01")
    page.fill("#takip-adet", "4")
    page.fill("#takip-fiyat", "100")
    page.click("#takip-kaydet")
    page.wait_for_selector('#takip-varliklar tr[data-sembol="AAPL"]')
    assert cells(page, "AAPL")[1] == "4" and page.input_value("#takip-adet") == ""
    page.click("#takip-islemleri tbody button:has-text('Düzenle')")
    page.fill("#takip-adet", "5")
    page.click("#takip-kaydet")
    page.wait_for_function("() => document.querySelector('#takip-varliklar tbody td:nth-child(2)').textContent === '5'")
    assert len(trades.load_trades()) == 1 and page.is_hidden("#takip-vazgec")
    remove = page.locator("#takip-islemleri tbody button:has-text('Sil')")
    remove.click()
    page.locator("#takip-islemleri tbody button").nth(1).click()
    page.wait_for_selector("#takip-sonuc", state="hidden")
    assert trades.load_trades() == {}


def test_split_dividend_target_and_new_money_are_shown(app):
    baskets.save_basket("Dengeli", "kendi", [{"sembol": "AAPL", "pay": 50}, {"sembol": "SPY", "pay": 50}])
    buy("2024-05-02", "AAPL", 1000, 100)
    page = open_holdings(app)
    page.wait_for_selector('#takip-varliklar tr[data-sembol="SPY"]')  # alınmamış ama hedefte
    row = cells(page, "AAPL")
    assert row[1] == "2.000" and (row[5], row[6], row[7]) == ("%100,0", "%50,0", "+50,0")  # bölünme: 1.000 → 2.000 adet
    assert page.locator("#takip-varliklar .sapti").count() == 2
    figures = page.inner_text("#takip-ozet")
    assert "brüt temettü içinde" in figures and "5 puan sınırını aştı" in figures
    page.fill("#takip-yeni", "100")
    page.wait_for_selector("#takip-varliklar th:has-text('Yeni paradan')")
    assert cells(page, "SPY")[8].startswith("€100") and cells(page, "AAPL")[8] == "–"
    assert " adet" in cells(page, "SPY")[8]  # alınmamış hedefin de kaç adet edeceği yazar
    page.click("#takip-sepetleri button:has-text('Hedefsiz')")
    page.wait_for_function("() => document.querySelectorAll('#takip-varliklar th').length === 6")
    page.reload()
    page.click("#sayfa-uzun-vade")
    page.wait_for_selector("#takip-varliklar table")  # son sayfa ve "Hedefsiz" seçimi hatırlanır
    assert page.get_attribute("#takip-sepetleri button:has-text('Hedefsiz')", "aria-pressed") == "true"


def test_refused_trade_keeps_the_form_and_says_why(app):
    buy("2025-07-01", "AAPL", 4, 100)
    page = open_holdings(app)
    page.fill("#takip-sembol", "yok böyle")
    page.fill("#takip-adet", "9")
    page.fill("#takip-fiyat", "120")
    page.click("#takip-kaydet")
    assert page.inner_text("#takip-form-durum") == "Varlığı listeden seç."
    page.fill("#takip-sembol", "AAPL")
    page.select_option("#takip-yon", "sat")
    page.click("#takip-kaydet")
    page.wait_for_function("() => document.getElementById('takip-form-durum').textContent.includes('elde bu kadar AAPL yok')")
    assert page.input_value("#takip-adet") == "9" and len(trades.load_trades()) == 1
    app.problems.clear()  # beklenen 400


def test_choosing_a_suggestion_with_enter_does_not_save(app):
    page = open_holdings(app)
    page.fill("#takip-adet", "4")
    page.fill("#takip-fiyat", "100")
    page.fill("#takip-sembol", "VOD.L")
    assert page.inner_text("#takip-birim") == "(peni)"  # listeden seçmeden yazılan tam kodda da
    page.fill("#takip-sembol", "vodafone")
    assert page.inner_text("#takip-birim") == ""
    page.press("#takip-sembol", "ArrowDown")
    page.press("#takip-sembol", "Enter")
    assert page.input_value("#takip-sembol") == "VOD.L" and trades.load_trades() == {}
    page.wait_for_timeout(300)
    assert trades.load_trades() == {} and page.input_value("#takip-adet") == "4"


def test_value_typed_while_saving_is_kept(app):
    page = open_holdings(app)
    held = []
    page.route("**/api/trades", lambda route: held.append(route))
    page.fill("#takip-sembol", "AAPL")
    page.fill("#takip-adet", "4")
    page.fill("#takip-fiyat", "100")
    page.click("#takip-kaydet")
    page.wait_for_function("() => document.getElementById('takip-kaydet').disabled")
    page.fill("#takip-adet", "9")
    held[0].continue_()
    page.wait_for_selector('#takip-varliklar tr[data-sembol="AAPL"]')
    assert page.input_value("#takip-adet") == "9" and cells(page, "AAPL")[1] == "4"


def test_deleting_the_edited_record_returns_the_form_to_adding(app):
    buy("2025-07-01", "AAPL", 4, 100)
    page = open_holdings(app)
    held = []
    page.route("**/api/trades/*", lambda route: held.append(route))
    page.click("#takip-islemleri tbody button:has-text('Düzenle')")
    page.locator("#takip-islemleri tbody button").nth(1).click()
    page.locator("#takip-islemleri tbody button").nth(1).click()
    page.wait_for_function("() => document.getElementById('takip-kaydet').disabled")
    page.fill("#takip-adet", "9")
    held[0].continue_()
    page.wait_for_function("() => document.getElementById('takip-kaydet').textContent === 'Ekle'")
    assert page.is_hidden("#takip-vazgec") and trades.load_trades() == {}


def test_page_fits_the_phone(app):
    buy("2024-05-02", "AAPL", 10, 100)
    page = open_holdings(app)
    page.set_viewport_size({"width": 390, "height": 800})
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
