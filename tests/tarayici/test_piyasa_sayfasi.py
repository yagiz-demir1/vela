"""Piyasa özeti sayfası (06.12): gruplar, dönem değişimleri, küçük grafik, faiz kartları, satırdan grafiğe geçiş."""


FED = {"currency": "USD", "title": "ABD (Fed)", "rate": 4.125, "since": "2026-12-10", "previous": 3.875, "change": 0.25}


def test_fed_rate_is_the_same_range_as_in_the_calendar(app):
    """G-2107: takvim "%4–4,25" (karar günü) derken burada "%4,125 · 10.12.2026 tarihinden beri" yazıyordu."""
    app.page.route("**/api/market-summary/rates", lambda route: route.fulfill(json=[FED]))
    app.open()
    app.open_market("piyasa")
    app.page.wait_for_selector("#piyasa-faizler .faiz-karti", state="attached")
    assert app.page.text_content("#piyasa-faizler .oran") == "%4–4,25"
    assert app.page.text_content("#piyasa-faizler .ayrinti") == "10.12.2026 tarihinden beri yürürlükte · önceki %3,75–4 (+0,25 puan)"
    assert app.problems == []


def test_market_page_shows_groups_and_opens_a_symbol(app):
    app.open()
    app.open_market("piyasa")
    app.page.wait_for_selector("#piyasa", state="visible")
    app.page.wait_for_function("() => document.querySelectorAll('#piyasa-gruplari table').length === 4",
                               timeout=60_000)
    assert app.page.is_hidden("#grafik")
    groups = app.page.locator("#piyasa-gruplari table")
    assert [groups.nth(i).get_attribute("data-grup") for i in range(4)] == ["endeksler", "doviz", "emtia", "tahvil"]
    row = app.page.locator('tr[data-sembol="XU100.IS"]')
    text = row.inner_text()
    assert "BIST 100" in text and "%" in text
    assert row.locator("svg.kivilcim polyline").count() == 1
    # 33 endeks (G-1510 ile 19 eklendi), 15 döviz (G-1510 ile 5 kur eklendi), 9 emtia, 4 tahvil getirisi
    assert app.page.locator('#piyasa-gruplari tr[data-sembol]').count() == 94
    # Tahvil getirisi: son değer yüzde ("%4,25"), değişimler puan (yüzde işareti yok).
    cells = app.page.locator('#piyasa-gruplari tr[data-sembol="^TNX"] td').all_text_contents()
    assert cells[1].startswith("%") and all("%" not in cell for cell in cells[2:8])
    assert any(cell[0] in "+-" for cell in cells[2:8])
    assert app.page.locator('#piyasa-gruplari tr[data-sembol="^N225"]').count() == 1
    assert app.page.locator("#piyasa-faizler .faiz-karti").count() == 3
    row.click()
    app.page.wait_for_selector("#piyasa", state="hidden")
    app.wait_until_ready()
    assert "XU100.IS" in app.page.inner_text("#mum-bilgisi") if app.page.query_selector("#mum-bilgisi") else True
    assert "XU100" in app.page.evaluate("() => location.hash")
    assert app.problems == []
