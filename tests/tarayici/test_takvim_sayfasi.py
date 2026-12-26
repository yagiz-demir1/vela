"""Haberler → Ekonomik takvim (07.12): üstteki "Haberler" başlığı, alt başlık şeridi, yaklaşan ve geçmiş olaylar, süzgeç."""

UPCOMING = "#takvim-yaklasan tbody tr[data-olay]"
PAST = "#takvim-gecmis tbody tr[data-olay]"


def test_news_header_opens_economic_calendar(app):
    app.open()
    app.page.click("#sayfa-haberler")
    app.page.wait_for_selector("#takvim", state="visible")
    app.page.wait_for_selector(UPCOMING)
    assert app.page.is_hidden("#grafik")
    assert app.page.is_visible("#haberler-sekmeleri") and app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-haberler", "aria-pressed") == "true"
    assert app.page.get_attribute("#sayfa-takvim", "aria-pressed") == "true"

    assert app.page.locator(UPCOMING).count() == 3 and app.page.locator(PAST).count() == 2
    first = app.page.locator(UPCOMING).nth(0)
    assert first.get_attribute("data-olay") == "fed_faiz" and "siradaki" in first.get_attribute("class")
    assert "Fed faiz kararı" in first.inner_text() and "%3,875" in first.inner_text()
    latest = app.page.locator(PAST).nth(0)  # geçmiş: yeniden eskiye
    assert latest.get_attribute("data-olay") == "us_tufe" and "%3,1" in latest.inner_text()
    assert "Eki 2026" in latest.inner_text()
    decision = app.page.locator(f'{PAST}[data-olay="tcmb_faiz"] td.deger').first
    assert "asagi" in decision.get_attribute("class")  # 37'den 36'ya indirim
    link = app.page.locator(f"{UPCOMING} td.olay a").first
    assert link.get_attribute("href").startswith("https://www.federalreserve.gov/")

    app.page.select_option("#takvim-ulke", "TR")
    assert app.page.locator(UPCOMING).count() == 1 and app.page.locator(PAST).count() == 1
    app.page.select_option("#takvim-ulke", "hepsi")
    app.page.select_option("#takvim-tur", "enflasyon")
    assert app.page.locator(UPCOMING).count() == 1 and app.page.locator(PAST).count() == 1
    assert app.page.text_content("#takvim-sayilar").startswith("Yaklaşan1")

    app.page.click("#sayfa-haberler")  # G-853: başlık açıkken basılırsa sayfa açık kalır
    assert app.page.is_visible("#takvim")
    app.page.click("#sayfa-anasayfa")  # grafiğe "Anasayfa" döndürür
    app.page.wait_for_selector("#takvim", state="hidden")
    assert app.page.is_hidden("#haberler-sekmeleri")
    app.page.click("#sayfa-haberler")
    app.page.wait_for_selector("#takvim", state="visible")
    assert app.problems == []
