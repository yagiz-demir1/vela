"""G-1603 (Yağız 26.12): grafikteki "!" işaretleri haber arşivinden değil Olaylar listesinden gelir. Basınca olayın adı ve
kısa açıklaması çıkar, oradan Olaylar ekranındaki kaydı açılır. Varsayılan kapalı."""

from test_dil import LEFTOVER_SCRIPT, TURKISH_LETTERS, open_in, wait_for_chart
from test_olaylar_ekrani import RECORDS, fake_prices

TOGGLE = "#dunya-olaylari"
BADGES = "#olay-katmani .olay-isareti.dunya"
POPUP = "#olay-detayi"
SHOWN = [one for one in RECORDS if "2023-01-02" <= one["date"] <= "2026-11-27"]  # sahte fiyatların aralığı


def wait_for_marks(app, count=len(SHOWN)):
    app.page.wait_for_function(
        "(n) => document.getElementById('olay-katmani').dataset.dunyaSayisi === String(n)", arg=count)


def show_marks(app, address="#THYAO.IS/1w"):
    fake_prices(app)
    app.open(address)
    app.page.click(TOGGLE)
    wait_for_marks(app)


def record(record_id):
    return next(one for one in RECORDS if one["id"] == record_id)


def open_popup(app, record_id):
    app.page.locator(f'{BADGES}[data-kayit="{record_id}"]').click()
    app.page.wait_for_selector(POPUP, state="visible")
    return app.page.locator(POPUP)


def test_marks_are_off_by_default_come_from_the_event_list_and_are_remembered(app):
    asked = []
    app.page.on("request", lambda request: asked.append(request.url))
    app.open("#THYAO.IS/1w")
    assert app.page.get_attribute(TOGGLE, "aria-pressed") == "false"
    assert app.page.locator(BADGES).count() == 0
    assert not [url for url in asked if "olaylar.json" in url]  # kapalıyken liste istenmez

    app.page.click(TOGGLE)
    wait_for_marks(app)
    assert app.page.locator(BADGES).count() == len(SHOWN)
    assert not [url for url in asked if "/api/news/archive" in url]

    app.page.reload()
    app.wait_until_ready()
    wait_for_marks(app)
    app.page.click(TOGGLE)
    assert app.page.locator(BADGES).count() == 0
    assert app.problems == []


def test_marks_stay_when_the_symbol_changes(app):
    show_marks(app)
    app.open("#AAPL/1w")
    wait_for_marks(app)
    assert app.page.locator(BADGES).count() == len(SHOWN)


def test_click_shows_name_date_and_short_text(app):
    show_marks(app)
    popup = open_popup(app, "us-tariffs-2025")
    text, event = popup.inner_text(), record("us-tariffs-2025")
    assert event["title"]["tr"] in text and "02.04.2025" in text and event["text"]["tr"] in text
    app.page.keyboard.press("Escape")
    assert not popup.is_visible()


def test_events_on_the_same_bar_are_listed_together(app):
    show_marks(app)
    text = open_popup(app, "hormuz-2026").inner_text()
    assert record("hormuz-2026")["title"]["tr"] in text and record("iran-war-2026")["title"]["tr"] in text


def test_popup_opens_the_record_on_the_events_page(app):
    show_marks(app)
    for record_id in ("us-tariffs-2025", "assad-2024"):  # ikincide sayfa daha önce açılmıştır
        open_popup(app, record_id).locator(f'button[data-kayit="{record_id}"]').click()
        app.page.wait_for_selector("#olaylar-dosya h1", state="visible")
        assert app.page.inner_text("#olaylar-dosya h1") == record(record_id)["title"]["tr"]
        assert not app.page.is_visible(POPUP)
        app.page.click("#sayfa-anasayfa")
    assert app.problems == []


def test_popup_is_in_the_chosen_language(app):
    fake_prices(app)
    open_in(app, "en")
    app.page.evaluate("() => { location.hash = '#THYAO.IS/1w'; }")
    app.page.reload()
    wait_for_chart(app, "Volume")
    app.page.click(TOGGLE)
    wait_for_marks(app)
    text = open_popup(app, "us-tariffs-2025").inner_text()
    event = record("us-tariffs-2025")
    assert event["title"]["en"] in text and event["text"]["en"] in text
    assert not set(TURKISH_LETTERS) & set(text)
    assert app.page.evaluate(LEFTOVER_SCRIPT.replace("document.body", "document.getElementById('olay-detayi')"), TURKISH_LETTERS) == []


def test_list_that_cannot_be_read_is_asked_again(app):
    broken = lambda route: route.fulfill(json={}, status=200)  # noqa: E731
    app.page.route("**/static/olaylar.json", broken)
    app.open("#THYAO.IS/1w")
    app.page.click(TOGGLE)
    app.page.wait_for_function("() => document.getElementById('durum').innerText.includes('Dünya olayları')")
    app.page.unroute("**/static/olaylar.json", broken)
    app.page.click(TOGGLE)
    app.page.click(TOGGLE)
    wait_for_marks(app)


def broken_list(app, waiting=None):
    app.page.route("**/static/olaylar.json",
                   lambda route: waiting.append(route) if waiting is not None else route.fulfill(json={}))


def test_background_reads_do_not_write_over_the_status_line(app):
    """Yalnız düğmeye basınca uyarılır: seçim saklıyken her açılışta ve sembolde aynı hata çıkmaz."""
    app.page.add_init_script("localStorage.setItem('vela.haberler.arsivIsaretleri', '1')")
    broken_list(app)
    with app.page.expect_response("**/static/olaylar.json"):
        app.open("#THYAO.IS/1w")
    with app.page.expect_response("**/static/olaylar.json"):
        app.open("#AAPL/1w")
    app.page.wait_for_timeout(200)
    assert "Dünya olayları" not in app.page.inner_text("#durum")


def test_no_warning_when_marks_are_off_before_the_answer(app):
    waiting = []
    broken_list(app, waiting)
    app.open("#THYAO.IS/1w")
    with app.page.expect_request("**/static/olaylar.json"):
        app.page.click(TOGGLE)
    app.page.click(TOGGLE)
    with app.page.expect_response("**/static/olaylar.json"):
        waiting[0].fulfill(json={})
    app.page.wait_for_timeout(200)
    assert "Dünya olayları" not in app.page.inner_text("#durum")


def test_opening_a_record_leaves_the_maximised_chart(app):
    """Büyütülmüş grafikte üst çubuk gizlidir: Olaylar ekranı çıkış yolu olmadan açılmasın."""
    show_marks(app)
    app.page.click("#grafik-buyut")
    open_popup(app, "us-tariffs-2025").locator("button").click()
    app.page.wait_for_selector("#olaylar-dosya h1", state="visible")
    assert app.page.is_visible("#sayfa-anasayfa")
