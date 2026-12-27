"""Haberler → Ekonomik takvim (07.12; yeni ekran G-1833): faiz satırı, ay görünümü, yaklaşan/geçmiş listesi, açılan satır."""

from datetime import date, timedelta

import pytest

from sayfa import GUIDE_SEEN_SCRIPT, AppPage

ROW = "#takvim-liste .takvim-satir[data-olay]"


def open_calendar(app):
    app.open()
    app.page.click("#sayfa-haberler")
    if app.page.get_attribute("#sayfa-takvim", "aria-pressed") != "true":
        app.page.click("#sayfa-takvim")
    app.page.wait_for_selector(ROW)


def events(app):
    return app.page.eval_on_selector_all(ROW, "rows => rows.map(row => row.dataset.olay)")


def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


def test_news_header_opens_economic_calendar(app):
    open_calendar(app)
    assert app.page.is_hidden("#grafik")
    assert app.page.is_visible("#haberler-sekmeleri") and app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-haberler", "aria-pressed") == "true"
    assert app.page.get_attribute("#sayfa-takvim", "aria-pressed") == "true"

    app.page.click("#sayfa-haberler")  # G-853: başlık açıkken basılırsa sayfa açık kalır
    assert app.page.is_visible("#takvim")
    app.page.click("#sayfa-anasayfa")  # grafiğe "Anasayfa" döndürür
    app.page.wait_for_selector("#takvim", state="hidden")
    assert app.page.is_hidden("#haberler-sekmeleri")
    app.page.click("#sayfa-haberler")
    app.page.wait_for_selector("#takvim", state="visible")
    assert app.problems == []


def test_upcoming_and_past_lists(app):
    open_calendar(app)
    assert events(app) == ["fed_faiz", "tcmb_faiz", "uk_tufe", "fed_faiz"]
    first = app.page.locator(ROW).nth(0)
    assert "Fed faiz kararı" in first.inner_text() and "ABD" in first.inner_text()
    assert first.locator(".takvim-kalan").inner_text() == "3 gün"
    assert first.locator(".takvim-onceki").inner_text() == "%3,75–4"  # hedef aralık
    later = app.page.locator(ROW).nth(3)
    assert later.locator(".takvim-onceki").inner_text() == ""  # arada bir karar daha var: önceki bilinmez
    assert app.page.locator("#takvim-liste .takvim-kalan").filter(has_text="gün").count() == 1

    app.page.click("#takvim-gecmis")
    assert events(app) == ["us_tufe", "tcmb_faiz", "fed_faiz"]  # yeniden eskiye
    latest, decision, held = (app.page.locator(ROW).nth(i) for i in range(3))
    assert "%3,1" in latest.inner_text() and "Eki 2026" in latest.inner_text()
    assert latest.locator(".takvim-deger em").inner_text() == "▲"
    assert decision.locator(".takvim-deger em").inner_text() == "▼"  # 37'den 36'ya indirim
    assert held.locator(".takvim-deger em").count() == 0
    app.page.click("#takvim-yaklasan")
    assert len(events(app)) == 4
    assert app.problems == []


def test_type_dots_filter_the_list_and_the_month(app):
    open_calendar(app)
    app.page.click("#takvim-turler [data-tur=enflasyon]")
    assert events(app) == ["uk_tufe"]
    assert app.page.locator("#takvim-izgara u[data-tur=faiz]").count() == 0
    app.page.click("#takvim-turler [data-tur=istihdam]")
    assert app.page.inner_text("#takvim-liste") == "Bu seçimle olay yok."
    app.page.click("#takvim-turler [data-tur=istihdam]")  # ikinci basış süzgeci kaldırır
    assert len(events(app)) == 4
    assert app.problems == []


def test_bank_rate_opens_the_next_decision(app):
    open_calendar(app)
    banks = app.page.locator("#takvim-faizler button")
    assert banks.count() == 2  # açıklanmış faizi olan bankalar
    assert "%3,75–4" in banks.nth(0).inner_text() and "değişmedi" in banks.nth(0).inner_text()
    assert "▼ 1 puan" in banks.nth(1).inner_text() and "sıradaki" in banks.nth(1).inner_text()
    app.page.click("#takvim-turler [data-tur=enflasyon]")
    banks.nth(1).click()
    opened = app.page.locator(f"{ROW}[aria-expanded=true]")
    assert opened.get_attribute("data-olay") == "tcmb_faiz" and opened.get_attribute("data-gun") == day(5)
    assert app.page.inner_text(".takvim-ayrinti-ust b") == "%36"
    assert app.page.get_attribute(".takvim-ayrinti-ust a", "href").startswith("https://www.tcmb.gov.tr/")
    app.page.wait_for_selector(".takvim-cizim circle")  # tek açıklama: çizgi yok, nokta var
    opened.click()
    assert app.page.locator(".takvim-ayrinti").count() == 0
    assert app.problems == []


def test_month_grid_moves_and_jumps_to_a_day(app):
    open_calendar(app)
    title = app.page.inner_text("#takvim-ay-adi")
    app.page.click("#takvim-onceki-ay")
    assert app.page.inner_text("#takvim-ay-adi") != title
    past = day(-40)
    for _ in range(3):
        if app.page.locator(f"#takvim-izgara [data-gun='{past}']").count():
            break
        if app.page.is_disabled("#takvim-onceki-ay"):
            break
        app.page.click("#takvim-onceki-ay")
    app.page.click(f"#takvim-izgara [data-gun='{past}']")
    assert app.page.get_attribute("#takvim-gecmis", "aria-pressed") == "true"  # geçmiş gün: geçmiş sekmesi
    assert app.page.locator(f"{ROW}[data-gun='{past}']").count() == 1
    assert "secili" in app.page.get_attribute(f"#takvim-izgara [data-gun='{past}']", "class")
    assert app.problems == []


def test_failed_load_leaves_a_visible_retry(app):
    app.page.route("**/api/calendar*", lambda route: route.fulfill(status=500, json={"detail": "bozuk"}))
    app.open()
    app.page.click("#sayfa-haberler")
    if app.page.get_attribute("#sayfa-takvim", "aria-pressed") != "true":
        app.page.click("#sayfa-takvim")
    app.page.wait_for_selector("#takvim-durum[data-durum=hata]")
    assert app.page.inner_text("#takvim-yenile") == "Yenile"
    app.page.unroute("**/api/calendar*")
    app.page.click("#takvim-yenile")
    app.page.wait_for_selector(ROW)
    assert app.page.inner_text("#takvim-yenile").startswith("Son güncelleme")


def test_day_follows_a_clock_change_while_the_page_is_open(app):
    row = {"id": "jp_tufe:2026-11", "event": "jp_tufe", "country": "JP", "category": "enflasyon", "title": "Japonya",
           "date": "2099-12-17", "time_utc": "23:30", "period": "2099-11", "actual": "", "forecast": "", "previous": "2",
           "unit": "%", "source": "x", "url": "https://example.com"}
    app.page.route("**/api/calendar*", lambda route: route.fulfill(json={
        "rows": [row], "countries": {"JP": "Japonya"}, "categories": {}, "events": [], "updated": None, "warning": None}))
    open_calendar(app)
    app.page.evaluate("import('/static/js/clock.js').then(m => m.setClockSettings({zone: 'Asia/Tokyo'}))")
    app.page.click("#takvim-turler [data-tur=enflasyon]")
    assert app.page.get_attribute(ROW, "data-gun") == "2099-12-18"
    app.page.evaluate("import('/static/js/clock.js').then(m => m.setClockSettings({zone: 'America/New_York'}))")
    app.page.click("#takvim-turler [data-tur=enflasyon]")
    assert app.page.get_attribute(ROW, "data-gun") == "2099-12-17"
    app.page.evaluate("import('/static/js/clock.js').then(m => m.setClockSettings({zone: ''}))")


@pytest.mark.parametrize("width", [1440, 900, 390])
def test_no_sideways_scroll_and_thin_lines(browser, server, width):
    context = browser.new_context(viewport={"width": width, "height": 844}, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    app = AppPage(context.new_page(), server.url)
    app.open()
    app.page.evaluate("document.getElementById('sayfa-haberler').click()")
    app.page.evaluate("document.getElementById('sayfa-takvim').click()")
    app.page.wait_for_selector(ROW)
    box = app.page.eval_on_selector("#takvim-kaydirma", "e => [e.scrollWidth, e.clientWidth]")
    side = app.page.eval_on_selector(".takvim-liste-kolonu", "e => [getComputedStyle(e).borderLeftWidth, getComputedStyle(e).borderTopWidth]")
    problems = app.problems
    context.close()
    assert box[0] <= box[1]
    assert side == (["1px", "0px"] if width > 1000 else ["0px", "1px"])
    assert problems == []
