"""G-1601: Haberler → Olaylar. Solda tarih cetveli, yanında dünya olayları ve büyük ülke seçimleri; başlığa basınca
başlık büyüyerek üste çıkar, altında açıklama, süre ve sonrasındaki piyasa hareketi açılır."""

import json
from datetime import datetime, timedelta

import pytest
from test_dil import LEFTOVER_SCRIPT, TURKISH_LETTERS, open_in
from test_tema_uyumu import set_theme, unreadable

from vela.web.world_events_api import EVENTS_FILE

LEFTOVER = LEFTOVER_SCRIPT.replace("document.body", "document.getElementById('olaylar')")  # yalnız bu sayfa

ROWS = "#olaylar-cetvel .olaylar-satir"
RECORDS = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))["records"]
TOMORROW = datetime.now() + timedelta(days=1)
API = "**/api/world-events/effects"


def market(symbol, d5, *, unusual=True, back=None, watched=250, own=False, path=False):
    row = {"symbol": symbol, "base": "2008-09-12", "d1": d5 / 2, "d5": d5, "d20": None, "strength": 3.0 if unusual else 0.4,
           "unusual": unusual, "back": back, "watched": watched, "own": own}
    if path:
        row |= {"path": [round((i - 20) * d5 / 60, 4) for i in range(81)], "path_at": 20}
    return row


EFFECTS = {row["id"]: [] for row in RECORDS} | {
    "financial-crisis-2008": [market("GC=F", 0.132, back=28, path=True), market("^GSPC", -0.012, unusual=False, back=6)],
    "us-tariffs-2025": [market("^GDAXI", -0.122, path=True)],
    "hormuz-2026": [market("BZ=F", 0.2, watched=200, path=True)],
    "iran-war-2026": [market("BZ=F", 0.2, watched=200, path=True)],
    "germany-2025": [market("^GDAXI", 0.01, unusual=False, own=True, path=True)],
}


def fake_prices(app, effects=EFFECTS, missing=()):
    app.page.route(API, lambda route: route.fulfill(json={"effects": effects, "missing": list(missing)}))


def open_events(app):
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-olaylar")
    app.page.wait_for_selector(f"{ROWS} >> nth=0")
    app.wait_for_entrance()


def open_record(app, record_id):
    app.page.click(f'{ROWS}[data-kayit="{record_id}"]')
    app.page.wait_for_selector("#olaylar-dosya h1", state="visible")


def settle(app):
    app.page.evaluate("() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})))")


def texts(app, selector):
    return app.page.locator(selector).all_inner_texts()


def test_ruler_lists_every_record_with_its_date_newest_first(app):
    fake_prices(app)
    app.open()
    open_events(app)
    assert app.page.locator(ROWS).count() == len(RECORDS)
    assert texts(app, f"{ROWS} .olaylar-tarih")[:2] == ["03.11.2026", "13.07.2026"]
    assert texts(app, "#olaylar-cetvel .olaylar-yil")[:3] == ["2026", "2025", "2024"]
    ruler = app.page.locator("#olaylar-cetvel .olaylar-yil").first.bounding_box()
    row = app.page.locator(ROWS).first.bounding_box()
    assert ruler["x"] < row["x"]  # cetvel solda
    lehman = app.page.locator(f'{ROWS}[data-kayit="financial-crisis-2008"]')
    app.page.wait_for_function("() => document.querySelector('[data-kayit=\"financial-crisis-2008\"]').textContent.includes('Altın')")
    assert "+%13,2" in lehman.inner_text()
    assert "DAX" not in app.page.locator(f'{ROWS}[data-kayit="germany-2025"]').inner_text()  # olağan hareket yazılmaz
    assert "Sürüyor" in app.page.locator(f'{ROWS}[data-kayit="iran-war-2026"]').inner_text()

    app.page.click("#olaylar-suzgec [data-tur='election']")
    assert app.page.locator(ROWS).count() == sum(row["kind"] == "election" for row in RECORDS)
    app.page.click("#olaylar-suzgec [data-tur='event']")
    assert app.page.locator(ROWS).count() == sum(row["kind"] == "event" for row in RECORDS)
    assert app.problems == []


def test_rows_do_not_overlap_and_the_last_one_is_reachable(app):
    fake_prices(app)
    app.open()
    open_events(app)
    boxes = app.page.eval_on_selector_all(ROWS, "rows => rows.map(r => r.getBoundingClientRect()).map(b => [b.top, b.bottom])")
    assert all(after[0] >= before[1] for before, after in zip(boxes, boxes[1:]))
    app.page.locator(ROWS).last.click()
    assert app.page.inner_text("#olaylar-dosya h1") == RECORDS[-1]["title"]["tr"]


def test_clicking_a_title_grows_it_to_the_top_and_shows_the_event(app):
    fake_prices(app)
    app.open()
    open_events(app)
    row = app.page.locator(f'{ROWS}[data-kayit="financial-crisis-2008"]')
    row.scroll_into_view_if_needed()
    scrolled = app.page.evaluate("() => document.getElementById('olaylar-kaydirma').scrollTop")
    start = row.locator(".olaylar-ad").bounding_box()
    small = row.evaluate("e => parseFloat(getComputedStyle(e.querySelector('.olaylar-ad')).fontSize)")
    # Animasyon ilk karede tutulur: başlık listedeki yerinden ve boyundan başlamalı.
    first = app.page.evaluate("""() => {
      document.querySelector('[data-kayit="financial-crisis-2008"]').click();
      const title = document.querySelector('#olaylar-dosya h1');
      const [grow] = title.getAnimations();
      grow.pause(); grow.currentTime = 0;
      const box = title.getBoundingClientRect(); grow.play();
      return { x: box.x, y: box.y, height: box.height };
    }""")
    assert abs(first["x"] - start["x"]) < 3 and abs(first["y"] - start["y"]) < 6
    settle(app)
    title = app.page.locator("#olaylar-dosya h1")
    assert title.evaluate("e => parseFloat(getComputedStyle(e).fontSize)") > 1.8 * small
    page_top = app.page.locator("#olaylar").bounding_box()["y"]
    assert title.bounding_box()["y"] - page_top < 120
    assert not app.page.locator("#olaylar-liste").is_visible()

    record = next(r for r in RECORDS if r["id"] == "financial-crisis-2008")
    body = app.page.inner_text("#olaylar-dosya")
    assert record["text"]["tr"] in body and "15.09.2008" in body
    assert "28 işlem günü" in body and "Altın bu sürede eski seviyesine döndü" in body
    cells = texts(app, "#olaylar-dosya tbody tr >> nth=0 >> td")
    assert cells == ["Altın", "+%6,6", "+%13,2", "–"]
    assert "etkiledi" not in body and "neden oldu" not in body
    assert app.page.locator("#olaylar-dosya svg path").get_attribute("d").count("L") == 80
    links = app.page.eval_on_selector_all("#olaylar-dosya .olaylar-kaynak a", "as => as.map(a => [a.href, a.target, a.rel])")
    assert [href.rstrip("/") for href, _, _ in links] == [url.rstrip("/") for url in record["sources"]]
    assert all(target == "_blank" and "noopener" in rel for _, target, rel in links)

    app.page.keyboard.press("Escape")
    app.page.wait_for_selector("#olaylar-dosya", state="hidden")
    assert app.page.locator(ROWS).count() == len(RECORDS)
    assert abs(app.page.evaluate("() => document.getElementById('olaylar-kaydirma').scrollTop") - scrolled) < 2
    assert app.page.evaluate("() => document.activeElement.dataset.kayit") == "financial-crisis-2008"
    assert app.problems == []


def test_back_button_neighbours_and_same_day_events(app):
    fake_prices(app)
    app.open()
    open_events(app)
    open_record(app, "iran-war-2026")
    settle(app)
    app.page.click("#olaylar-dosya .olaylar-aynigun button")  # Hürmüz aynı gün başladı
    assert app.page.inner_text("#olaylar-dosya h1") == "Hürmüz Boğazı'nın kapanması"
    ids = [row["id"] for row in RECORDS]
    app.page.click("#olaylar-dosya [data-yon='eski']")
    assert app.page.inner_text("#olaylar-dosya h1") == RECORDS[ids.index("hormuz-2026") + 1]["title"]["tr"]
    app.page.click("#olaylar-dosya [data-yon='yeni']")
    assert app.page.inner_text("#olaylar-dosya h1") == RECORDS[ids.index("hormuz-2026")]["title"]["tr"]
    app.page.click("#olaylar-geri")
    app.page.wait_for_selector("#olaylar-liste", state="visible")
    assert app.page.evaluate("() => document.activeElement.dataset.kayit") == "hormuz-2026"
    assert app.problems == []


def test_events_without_prices_say_so(app):
    fake_prices(app, missing=["^GDAXI"])
    app.open()
    open_events(app)
    open_record(app, "russia-2000")
    body = app.page.inner_text("#olaylar-dosya")
    assert "Ölçülemedi" in body and app.page.locator("#olaylar-dosya table").count() == 0
    assert "DAX" in app.page.inner_text("#olaylar-durum")


def test_list_works_when_prices_fail_and_can_be_retried(app):
    calls = []

    def answer(route):
        calls.append(1)
        if len(calls) == 1:
            route.fulfill(status=502, json={"detail": "kaynak yok"})
        else:
            route.fulfill(json={"effects": EFFECTS, "missing": []})

    app.page.route(API, answer)
    app.open()
    open_events(app)
    app.page.wait_for_selector("#olaylar-durum button")
    open_record(app, "financial-crisis-2008")
    app.page.click("#olaylar-durum button")
    app.page.wait_for_selector("#olaylar-dosya tbody tr")  # açık olay da dolar
    assert app.page.locator("#olaylar-durum button").count() == 0


def test_failed_downloads_are_not_shown_as_missing_history(app):
    """Sunucu tek tek alınamayan piyasada da 200 döner: `missing` dolu, etkiler boş."""
    fake_prices(app, {row["id"]: [] for row in RECORDS}, missing=["^GSPC", "^GDAXI"])
    app.open()
    open_events(app)
    app.page.wait_for_selector("#olaylar-durum button")
    open_record(app, "us-tariffs-2025")
    body = app.page.inner_text("#olaylar-dosya")
    assert body.count("Fiyatlar alınamadı") == 2 and "Bu tarihin fiyatı yok" not in body


def test_missing_vix_alone_does_not_explain_an_empty_event(app):
    fake_prices(app, missing=["^VIX"])
    app.open()
    open_events(app)
    app.page.wait_for_selector("#olaylar-durum button")
    empty = next(name for name, rows in EFFECTS.items() if not rows)
    open_record(app, empty)
    body = app.page.inner_text("#olaylar-dosya")
    assert "Bu tarihin fiyatı yok" in body and "Fiyatlar alınamadı" not in body


def test_prices_arriving_late_keep_the_focus_and_the_title(app):
    waiting = []
    app.page.route(API, lambda route: waiting.append(route))
    app.open()
    with app.page.expect_request(API):
        open_events(app)
    open_record(app, "financial-crisis-2008")
    app.page.evaluate("() => { document.querySelector('#olaylar-dosya h1').dataset.ayni = '1'; }")
    waiting[0].fulfill(json={"effects": EFFECTS, "missing": []})
    app.page.wait_for_selector("#olaylar-dosya tbody tr")
    assert app.page.evaluate("() => document.activeElement.id") == "olaylar-geri"
    assert app.page.get_attribute("#olaylar-dosya h1", "data-ayni") == "1"  # başlık yerinde kaldı, animasyonu kesilmedi


def test_prices_arriving_late_keep_the_focused_row(app):
    waiting = []
    app.page.route(API, lambda route: waiting.append(route))
    app.open()
    with app.page.expect_request(API):
        open_events(app)
    app.page.focus(f'{ROWS}[data-kayit="us-tariffs-2025"]')
    waiting[0].fulfill(json={"effects": EFFECTS, "missing": []})
    app.page.wait_for_selector("#olaylar-cetvel .olaylar-oran")
    assert app.page.evaluate("() => document.activeElement.dataset.kayit") == "us-tariffs-2025"


def test_renewed_prices_keep_the_focused_market(app):
    waiting = []
    app.page.route(API, lambda route: waiting.append(route))
    app.open()
    with app.page.expect_request(API):
        open_events(app)
    open_record(app, "financial-crisis-2008")
    waiting[0].fulfill(json={"effects": EFFECTS, "missing": ["^VIX"]})
    app.page.wait_for_selector("#olaylar-dosya tbody tr")
    with app.page.expect_request(API):
        app.page.click("#olaylar-durum button")
    app.page.click('#olaylar-dosya [data-cizgi="GC=F"]')
    waiting[1].fulfill(json={"effects": EFFECTS, "missing": []})
    app.page.wait_for_selector("#olaylar-durum", state="hidden")
    assert app.page.evaluate("() => document.activeElement.dataset.cizgi") == "GC=F"


def test_failed_daily_refresh_is_tried_again_on_the_next_visit(app):
    calls = []

    def answer(route):
        calls.append(1)
        if len(calls) == 2:
            route.fulfill(status=502, json={"detail": "kaynak yok"})
        else:
            route.fulfill(json={"effects": EFFECTS, "missing": []})

    app.page.route(API, answer)
    app.open()
    open_events(app)
    app.page.wait_for_selector("#olaylar-cetvel .olaylar-oran")
    app.page.clock.install(time=TOMORROW)  # program gece açık kaldı
    app.page.click("#sayfa-takvim")
    app.page.click("#sayfa-olaylar")
    app.page.wait_for_selector("#olaylar-durum button")
    app.page.click("#sayfa-takvim")
    app.page.click("#sayfa-olaylar")
    app.page.wait_for_selector("#olaylar-durum", state="hidden")
    assert len(calls) == 3


@pytest.mark.parametrize("language", ["tr", "en", "de"])
def test_chart_labels_do_not_overlap_for_a_recent_event(app, language):
    app.page.set_viewport_size({"width": 390, "height": 844})
    for days in (31, 37, 44):
        recent = market("^GSPC", -0.02, watched=days, path=True)
        recent["path"] = recent["path"][: 21 + days]
        app.page.unroute(API)
        fake_prices(app, EFFECTS | {"us-midterm-2026": [recent]})
        open_in(app, language)
        open_events(app)
        open_record(app, "us-midterm-2026")
        app.page.wait_for_selector("#olaylar-dosya svg path")
        settle(app)
        gap = app.page.evaluate("""() => {
          const event = document.querySelector('.olaylar-an-adi').getBoundingClientRect();
          return [...document.querySelectorAll('#olaylar-dosya svg .olaylar-eksen')].map((e) => e.getBoundingClientRect())
            .filter((b) => b.bottom > event.top && b.left < event.right && b.right > event.left).length; }""")
        assert gap == 0, days


def test_clicked_market_shows_its_own_chart(app):
    fake_prices(app, EFFECTS | {"financial-crisis-2008": [market("GC=F", 0.132, path=True), market("^GSPC", -0.1, path=True),
                                                          market("^VIX", 1.404, path=True)]})
    app.open()
    open_events(app)
    open_record(app, "financial-crisis-2008")
    settle(app)
    line = "#olaylar-dosya svg path"
    app.page.add_style_tag(content=".olaylar-eksen { letter-spacing: 1.5px; }")  # geniş yazı tipi olan bilgisayar
    first = app.page.get_attribute(line, "d")
    assert app.page.get_attribute("#olaylar-dosya svg", "aria-label").startswith("Altın")
    row = app.page.locator("#olaylar-dosya tbody tr", has_text="VIX")
    row.locator("td").last.click()  # satırın her yeri tıklanır
    assert app.page.get_attribute("#olaylar-dosya svg", "aria-label").startswith("VIX")
    assert app.page.get_attribute(line, "d") != first
    cut = app.page.evaluate("""() => {
      const chart = document.querySelector('#olaylar-dosya svg');
      return [...chart.querySelectorAll('text')].filter((e) => e.getBoundingClientRect().left < chart.getBoundingClientRect().left).length; }""")
    assert cut == 0  # "+%140,4" hangi yazı tipiyle olursa olsun sığar
    pressed = app.page.locator('#olaylar-dosya tbody button[aria-pressed="true"]')
    assert pressed.count() == 1 and pressed.inner_text() == "VIX"
    assert app.page.evaluate("() => document.activeElement.dataset.cizgi") == "^VIX"
    assert "Altın eski seviyesine dönmedi" in app.page.inner_text("#olaylar-dosya")  # süre kutusu ilk piyasayı anlatır

    app.page.set_viewport_size({"width": 900, "height": 800})  # en değişince seçilen piyasa kalır
    assert app.page.get_attribute("#olaylar-dosya svg", "aria-label").startswith("VIX")
    app.page.keyboard.press("Escape")
    open_record(app, "us-tariffs-2025")
    assert app.page.get_attribute("#olaylar-dosya svg", "aria-label").startswith("DAX")
    assert app.problems == []


def test_no_movement_when_the_system_asks_for_less(browser, server):
    from sayfa import GUIDE_SEEN_SCRIPT, AppPage
    context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="tr-TR", reduced_motion="reduce")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    app = AppPage(context.new_page(), server.url)
    fake_prices(app)
    app.open()
    open_events(app)
    running = app.page.evaluate("""() => { document.querySelector('[data-kayit="financial-crisis-2008"]').click();
      return document.getElementById('olaylar').getAnimations({ subtree: true }).length; }""")
    context.close()
    assert running == 0


SIDEWAYS = """() => { const box = document.getElementById('olaylar-kaydirma');
  return [box.scrollWidth - box.clientWidth, ...[...box.querySelectorAll('*')].filter((e) => e.checkVisibility()
    && !(e instanceof SVGElement) && e.getBoundingClientRect().right > innerWidth + 1).map((e) => e.className || e.tagName)]; }"""


@pytest.mark.parametrize("language", ["tr", "en", "de"])
def test_phone_width_has_no_sideways_scroll(app, language):
    app.page.set_viewport_size({"width": 390, "height": 844})
    fake_prices(app)
    open_in(app, language)
    open_events(app)
    assert app.page.evaluate(SIDEWAYS) == [0]
    boxes = app.page.eval_on_selector_all(ROWS, "rows => rows.map(r => r.getBoundingClientRect()).map(b => [b.top, b.bottom])")
    assert all(after[0] >= before[1] for before, after in zip(boxes, boxes[1:]))
    cut = app.page.eval_on_selector_all(f"{ROWS} .olaylar-baslik", """(titles) => titles
        .filter((t) => t.scrollWidth > t.clientWidth || t.scrollHeight > t.clientHeight + 1).map((t) => t.textContent)""")
    assert cut == []  # başlıklar telefonda da bütün okunur (yazı tipi ne olursa olsun)
    open_record(app, "financial-crisis-2008")
    settle(app)
    assert app.page.evaluate(SIDEWAYS) == [0]


@pytest.mark.parametrize("language,length,effect,ongoing", [
    ("en", "12 days", "28 trading days", "Ongoing"), ("de", "12 Tage", "28 Handelstage", "Dauert an")])
def test_english_and_german(app, language, length, effect, ongoing):
    fake_prices(app)
    open_in(app, language)
    open_events(app)
    assert ongoing in app.page.locator(f'{ROWS}[data-kayit="iran-war-2026"]').inner_text()
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
    for record_id, expected in [("israel-iran-2025", length), ("financial-crisis-2008", effect), ("iran-war-2026", ""), ("us-midterm-2026", "")]:
        open_record(app, record_id)
        record = next(r for r in RECORDS if r["id"] == record_id)
        body = app.page.inner_text("#olaylar-dosya")
        assert record["title"][language] in body and record["text"][language] in body and expected in body
        assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
        app.page.click("#olaylar-geri")
    assert app.problems == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_readable_in_both_themes(app, theme):
    fake_prices(app)
    set_theme(app, theme)
    open_events(app)
    settle(app)
    assert unreadable(app, "#olaylar") == []
    for record_id in ("financial-crisis-2008", "germany-2025"):
        open_record(app, record_id)
        settle(app)
        assert unreadable(app, "#olaylar-dosya") == []
        app.page.click("#olaylar-geri")


def test_real_server_answer_fills_the_page(app):
    """Sahte fiyat kaynağıyla sunucunun kendi cevabı: 2023 sonrası olayda tablo ve çizgi gelir."""
    app.open()
    open_events(app)
    open_record(app, "us-tariffs-2025")
    app.page.wait_for_selector("#olaylar-dosya tbody tr", timeout=60_000)
    assert app.page.locator("#olaylar-dosya tbody tr").count() == 6
    assert "VIX" in app.page.locator("#olaylar-dosya tbody tr").last.inner_text()
    assert app.page.locator("#olaylar-dosya svg path").count() == 1
    assert app.problems == []
