"""Piyasa özeti sayfası (06.12): gruplar, dönem değişimleri, küçük grafik, faiz kartları, satırdan grafiğe geçiş."""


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
    # 14 endeks (07.12'de 9 eklendi), 10 döviz (USD/JPY ve G-894 ile 4 kur eklendi), 9 emtia, 4 tahvil getirisi
    assert app.page.locator('#piyasa-gruplari tr[data-sembol]').count() == 37
    # Tahvil getirisi: son değer yüzde ("%4,25"), değişimler puan (yüzde işareti yok).
    cells = app.page.locator('#piyasa-gruplari tr[data-sembol="^TNX"] td').all_text_contents()
    assert cells[2].startswith("%") and all("%" not in cell for cell in cells[3:9])
    assert any(cell[0] in "+-" for cell in cells[3:9])
    assert app.page.locator('#piyasa-gruplari tr[data-sembol="^N225"]').count() == 1
    assert app.page.locator("#piyasa-faizler .faiz-karti").count() == 3
    row.click()
    app.page.wait_for_selector("#piyasa", state="hidden")
    app.wait_until_ready()
    assert "XU100.IS" in app.page.inner_text("#mum-bilgisi") if app.page.query_selector("#mum-bilgisi") else True
    assert "XU100" in app.page.evaluate("() => location.hash")
    assert app.problems == []
