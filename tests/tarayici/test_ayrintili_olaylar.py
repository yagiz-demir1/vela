"""G-1960: Olaylar → Detaylı. Büyük olaylar kalın, küçükler ince, aynı cetvelde; konu, yıl ve sözcükle süzülür."""

import json

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_olaylar_ekrani import LEFTOVER, RECORDS, ROWS, SIDEWAYS, fake_prices, market, open_events, settle, texts
from test_tema_uyumu import set_theme, unreadable

from vela.web.world_events_api import DETAILS_FILE

DETAILS = json.loads(DETAILS_FILE.read_text(encoding="utf-8"))["records"]
API = "**/api/world-events/details/effects"
RAID = "corruption-raids-shake-turkey-2013"
BITCOIN = "bitcoins-first-block-is-created-2009"
EFFECTS = {row["id"]: [] for row in DETAILS} | {
    RAID: [market("XU100.IS", -0.11, own=True, path=True), market("USDTRY=X", 0.02, unusual=False, own=True, path=True)],
}
TOPIC = "#olaylar-konular [data-konu='{}']"


def fake_detail_prices(app, effects=EFFECTS, missing=()):
    app.page.route(API, lambda route: route.fulfill(json={"effects": effects, "missing": list(missing)}))


def open_details(app, language=None):
    fake_prices(app)
    open_in(app, language) if language else app.open()
    open_events(app)
    app.page.click("#olaylar-suzgec [data-tur='detail']")
    app.page.wait_for_selector(f'{ROWS}.kucuk')


def row(app, record_id):
    return app.page.locator(f'{ROWS}[data-kayit="{record_id}"]')


def test_detailed_stands_next_to_all_and_lists_small_and_major_events(app):
    fake_detail_prices(app)
    open_details(app)
    assert texts(app, "#olaylar-suzgec button") == ["Tümü", "Detaylı", "Dünya olayları", "Seçimler"]
    assert app.page.locator(ROWS).count() == len(DETAILS) + len(RECORDS)
    days = [text.split(".")[::-1] for text in texts(app, f"{ROWS} .olaylar-tarih")]
    assert days == sorted(days, reverse=True)
    weight = "e => Number(getComputedStyle(e.querySelector('.olaylar-baslik')).fontWeight)"
    assert row(app, "financial-crisis-2008").evaluate(weight) > row(app, RAID).evaluate(weight)
    app.page.wait_for_function(f"() => document.querySelector('[data-kayit=\"{RAID}\"]').textContent.includes('BIST 100')")
    assert "-%11" in row(app, RAID).inner_text() and "USD/TRY" not in row(app, RAID).inner_text()

    app.page.click("#olaylar-suzgec [data-tur='all']")
    assert app.page.locator(ROWS).count() == len(RECORDS)
    assert not app.page.locator("#olaylar-konular").is_visible()
    assert app.problems == []


def test_topic_year_and_words_narrow_the_list(app):
    fake_detail_prices(app)
    open_details(app)
    app.page.click(TOPIC.format("company"))
    companies = [r for r in DETAILS if r["topic"] == "company"]
    assert app.page.locator(ROWS).count() == len(companies)
    app.page.select_option("#olaylar-yil-sec", "2023")
    expected = sum(r["date"].startswith("2023") for r in companies)
    assert app.page.locator(ROWS).count() == expected and app.page.inner_text("#olaylar-sayi") == f"{expected} kayıt"
    app.page.click(TOPIC.format("big"))
    assert app.page.locator(ROWS).count() == sum(r["date"].startswith("2023") for r in RECORDS)
    app.page.click(TOPIC.format(""))
    app.page.select_option("#olaylar-yil-sec", "")
    app.page.fill("#olaylar-ara", "ISTANBUL secim")
    found = texts(app, f"{ROWS} .olaylar-ad")
    assert found and len(found) < 20
    app.page.fill("#olaylar-ara", "bulunmayan sözcük")
    assert app.page.locator(ROWS).count() == 0
    assert app.page.inner_text("#olaylar-cetvel") == "Bu seçimde olay yok."
    assert app.problems == []


def test_small_event_opens_with_its_own_markets_and_returns(app):
    fake_detail_prices(app)
    open_details(app)
    app.page.select_option("#olaylar-yil-sec", "2013")
    row(app, RAID).click()
    settle(app)
    page = app.page.inner_text("#olaylar-dosya")
    assert "BIST 100" in page and "S&P 500" not in page and "Olay ne kadar sürdü?" not in page
    assert "neden oldu" not in page
    app.page.click("#olaylar-geri")
    settle(app)
    assert row(app, RAID).evaluate("e => e === document.activeElement")
    assert app.page.input_value("#olaylar-yil-sec") == "2013"  # seçim geri dönünce durur


def test_event_without_a_market_shows_no_price_card(app):
    fake_detail_prices(app)
    open_details(app)
    row(app, BITCOIN).click()
    settle(app)
    assert app.page.locator("#olaylar-dosya .olaylar-piyasa").count() == 0
    assert app.page.locator("#olaylar-dosya .olaylar-kaynak a").count() == 1


def test_missing_price_is_named_and_the_list_still_works(app):
    fake_detail_prices(app, {row["id"]: [] for row in DETAILS}, ["XU100.IS"])
    open_details(app)
    row(app, RAID).click()
    app.page.get_by_text("Fiyatlar alınamadı").wait_for()


def test_prices_that_fail_can_be_tried_again(app):
    app.page.route(API, lambda route: route.fulfill(status=503, json={"detail": "kapalı"}))
    open_details(app)
    app.page.wait_for_selector("#olaylar-durum button")
    app.page.unroute(API)
    fake_detail_prices(app)
    app.page.click("#olaylar-durum button")
    app.page.wait_for_function(f"() => document.querySelector('[data-kayit=\"{RAID}\"]').textContent.includes('BIST 100')")
    assert not app.page.locator("#olaylar-durum").is_visible()


@pytest.mark.parametrize("width", [390, 1280])
def test_rows_do_not_overlap_and_nothing_is_cut(app, width):
    app.page.set_viewport_size({"width": width, "height": 844})
    fake_detail_prices(app)
    open_details(app, "de")
    assert app.page.evaluate(SIDEWAYS) == [0]
    boxes = app.page.eval_on_selector_all(ROWS, "rows => rows.map(r => r.getBoundingClientRect()).map(b => [b.top, b.bottom])")
    assert all(after[0] >= before[1] - 0.5 for before, after in zip(boxes, boxes[1:]))
    cut = app.page.eval_on_selector_all(f"{ROWS} .olaylar-baslik", """(titles) => titles
        .filter((t) => t.scrollWidth > t.clientWidth || t.scrollHeight > t.clientHeight + 1).map((t) => t.textContent)""")
    assert cut == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_english_and_german(app, language):
    # Her piyasa bir satırda ekrana gelsin (hangi olayda olduğu önemsiz): adların hepsi çevrilmiş olmalı.
    named = sorted({symbol for r in DETAILS for symbol in r.get("markets", [])})
    effects = {r["id"]: [market(symbol, 0.05, own=True, path=True)] for r, symbol in zip(DETAILS, named)}
    fake_detail_prices(app, effects)
    open_details(app, language)
    app.page.wait_for_function("() => document.querySelectorAll('.olaylar-tepki .olaylar-oran').length > 100")
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
    cut = "cells => cells.filter((c) => c.scrollWidth > c.clientWidth).map((c) => c.textContent)"
    assert app.page.eval_on_selector_all(".sik .olaylar-tepki", cut) == []  # sayı "…" ile kesilmez
    assert app.problems == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_readable_in_both_themes(app, theme):
    fake_detail_prices(app)
    fake_prices(app)
    set_theme(app, theme)
    open_events(app)
    app.page.click("#olaylar-suzgec [data-tur='detail']")
    app.page.select_option("#olaylar-yil-sec", "2013")
    settle(app)
    assert unreadable(app, "#olaylar") == []


def test_both_lists_keep_their_own_warning(app):
    main = "**/api/world-events/effects"
    app.page.route(API, lambda route: route.fulfill(status=503, json={"detail": "kapalı"}))
    app.page.route(main, lambda route: route.fulfill(status=503, json={"detail": "kapalı"}))
    app.open()
    open_events(app)
    app.page.click("#olaylar-suzgec [data-tur='detail']")
    app.page.wait_for_selector(f"{ROWS}.kucuk")
    app.page.unroute(API)
    fake_detail_prices(app)
    app.page.click("#olaylar-durum button")  # ayrıntılı liste düzelir, ana liste hâlâ alınamıyor
    app.page.wait_for_function(f"() => document.querySelector('[data-kayit=\"{RAID}\"]').textContent.includes('BIST 100')")
    app.page.wait_for_selector("#olaylar-durum button")
    app.page.unroute(main)
    fake_prices(app)
    app.page.click("#olaylar-durum button")
    app.page.wait_for_selector("#olaylar-durum", state="hidden")


def test_missing_markets_are_named_and_a_long_list_is_shortened(app):
    fake_detail_prices(app, EFFECTS, ["XU100.IS", "USDTRY=X", "^HSI", "^KS11", "NVDA", "TSLA", "AAPL", "META"])
    open_details(app)
    app.page.wait_for_selector("#olaylar-durum button")
    line = app.page.inner_text("#olaylar-durum")
    assert "BIST 100, USD/TRY" in line and "Tesla +2" in line and "Apple" not in line
    app.page.click("#olaylar-suzgec [data-tur='all']")  # ana listenin eksiği yok
    assert not app.page.locator("#olaylar-durum").is_visible()


def test_missing_prices_are_asked_again_on_the_next_visit(app):
    fake_detail_prices(app, {row["id"]: [] for row in DETAILS}, ["XU100.IS"])
    open_details(app)
    app.page.wait_for_selector("#olaylar-durum button")
    app.page.unroute(API)
    fake_detail_prices(app)
    app.page.click("#sayfa-takvim")
    app.page.click("#sayfa-olaylar")
    app.page.wait_for_function(f"() => document.querySelector('[data-kayit=\"{RAID}\"]').textContent.includes('BIST 100')")


def test_events_measured_from_the_same_close_on_the_same_market_name_each_other(app):
    tariffs, package = "us-tariffs-on-canada-and-mexico-begin-2025", "germany-plans-huge-defence-and-debt-package-2025"
    other = "pkk-declares-a-ceasefire-with-turkey-2025"
    fake_detail_prices(app, EFFECTS | {tariffs: [market("RHM.DE", 0.05, own=True, path=True)], package: [market("RHM.DE", 0.05, own=True, path=True)],
                                       other: [market("XU100.IS", 0.05, own=True, path=True)]})
    open_details(app)
    app.page.select_option("#olaylar-yil-sec", "2025")
    row(app, tariffs).click()
    settle(app)
    twins = app.page.locator("#olaylar-dosya .olaylar-aynigun button")
    assert twins.evaluate_all("nodes => nodes.map((n) => n.dataset.git)") == [package]


def test_bond_yield_is_written_in_points(app):
    record = next(r for r in DETAILS if "^TNX" in r.get("markets", []))
    yields = market("^TNX", 0.2, own=True, path=True) | {"points": True}
    fake_detail_prices(app, EFFECTS | {record["id"]: [yields]})
    open_details(app)
    app.page.wait_for_function(f"() => document.querySelector('[data-kayit=\"{record['id']}\"]').textContent.includes('+0,20')")
