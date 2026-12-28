"""G-1791: Strateji atölyesi → Nedensellik. Hisseyi son beş yılda ne oynattı: grafik, paylar ve yıl yıl bloklar."""

import json

import pytest
from test_dil import LEFTOVER_SCRIPT, TURKISH_LETTERS, open_in
from test_tema_uyumu import set_theme, unreadable

from vela.web.world_events_api import EVENTS_FILE

LEFTOVER = LEFTOVER_SCRIPT.replace("document.body", "document.getElementById('nedensellik')")
CARDS = "#nedensel-yillar .nedensel-blok"
CAUSES = ("market", "rate", "oil", "gold", "currency")
ELECTION = {"kind": "world", "id": "us-2024", "date": "2024-11-05", "url": ""}
MANAGER = {"kind": "filing", "code": "5.02", "date": "2024-07-01", "title": "", "url": "https://www.sec.gov/a"}


def block(day, move, *, own, kind="company", cause=None, cause_move=None, sources=(), end=None):
    shares = dict.fromkeys((*CAUSES, "rest"), 0.0) | {"rate" if cause == "rate" else "rest": move - own, "own": own}
    return {"start": day, "end": end or day, "peak": day, "move": move, "times": 3.0, "shares": shares, "kind": kind, "cause": cause,
            "cause_move": cause_move, "back_after": None, "waited": 40, "moves": {}, "known": {}, "beta": 1.0, "field": None,
            "sources": list(sources)}


BLOCKS = [
    block("2023-03-10", -6.0, own=-1.0, kind="sector", cause="rate", cause_move=14.0, sources=[{"kind": "rate", "bank": "fed_faiz", "points": 25, "date": "2023-03-10", "level": 5.0, "url": ""}]),
    block("2023-10-17", 4.0, own=3.5, sources=[{"kind": "earnings", "date": "2023-10-17", "eps_estimate": 1.2, "eps_actual": 1.3, "surprise_pct": 8, "url": ""}]),
    block("2024-07-01", -9.0, own=-8.0, sources=[MANAGER, {"kind": "news", "title": "<b>Chief leaves</b>", "date": "2024-07-01", "url": "https://www.reuters.com/a", "orgs": 4}]),
    block("2024-11-05", 5.0, own=0.5, kind="sector", sources=[ELECTION], end="2024-11-07"),
    block("2024-12-03", -3.0, own=-2.5),
]


def answer(**changes):
    days = [f"{year}-{month:02d}-{day:02d}" for year in (2023, 2024) for month in range(1, 13) for day in range(1, 29)]
    base = {"symbol": "AAPL", "name": "Apple", "country": "us", "since": "2023-01-01", "until": "2024-12-28",
            "sector": {"name": "Teknoloji", "shared": False, "count": 12}, "move": 24.5,
            "parts": [{"name": "market", "points": 20.0}, {"name": "other", "points": -2.5}, {"name": "rest", "points": 1.0}, {"name": "own", "points": 6.0}],
            "years": [{"year": 2023, "move": 10.0}, {"year": 2024, "move": 13.2}], "days": days,
            "change": [round(i * 24.5 / (len(days) - 1), 2) for i in range(len(days))],
            "close": [round(100 + i * 24.5 / (len(days) - 1), 2) for i in range(len(days))], "events": [], "blocks": BLOCKS, "sources_missing": [], "prices_missing": [],
            "notes": []}
    return base | changes


def serve(app, *answers):
    """Sırayla verilen cevaplar (sonuncusu kalır); istenen adresleri döndürür."""
    asked, left = [], list(answers)

    def reply(route):
        path = route.request.url.split("/api/causality/")[1]
        if path == "searchable":  # aramanın sektör listesi
            return route.fulfill(json={"sectors": [], "assets": []})
        asked.append(path)
        found = left.pop(0) if len(left) > 1 else left[0]
        route.fulfill(status=found.get("status", 200), json=found)

    app.page.route("**/api/causality/**", reply)
    return asked


def choose(app, symbol="AAPL"):
    """Sayfayı açar; açılışta yalnız arama kutusu vardır."""
    app.open_workshop("nedensellik")
    if app.page.is_visible("#nedensel-kapi"):
        app.page.fill("#nedensel-sembol-ara", symbol)
        app.page.press("#nedensel-sembol-ara", "Enter")


def open_hidden(app, section):
    """Sekmesi ekranda gizli bölümü açar (G-1945): kodu duruyor, geri açılınca çalışmalı."""
    app.page.eval_on_selector(f'[data-bolum="{section}"]', "button => { button.hidden = false; }")
    app.page.click(f'[data-bolum="{section}"]')


def show(app):
    """Sert hareketler bölümü."""
    choose(app)
    open_hidden(app, "nedensel-sert")
    app.page.wait_for_selector("#nedensel-grafik path", state="attached")


@pytest.fixture
def screen(app):
    app.asked = serve(app, answer())
    app.open("#AAPL/1d")
    show(app)
    return app


def texts(app, selector):
    return [text.replace("\n", " ") for text in app.page.locator(selector).all_inner_texts()]


def test_is_the_last_tab_of_the_workshop(screen):
    assert screen.page.locator("#atolye-sekmeleri button").last.inner_text() == "Nedensellik"
    assert screen.asked == ["AAPL"]
    assert screen.page.inner_text("#nedensel-icerik h1") == "Apple" and screen.page.input_value("#nedensel-ara") == "Apple"
    assert "+%24,5" in screen.page.inner_text("#nedensel-icerik .nedensel-baslik")
    assert screen.page.is_hidden(".govde") and screen.page.is_hidden("#karma")
    assert screen.problems == []


def test_blocks_are_listed_by_year_newest_first(screen):
    assert texts(screen, ".nedensel-yil-basi") == ["2024 +%13,2", "2023 +%10,0"]
    assert texts(screen, f"{CARDS} h3") == ["Şirkete özel düşüş", "Teknoloji sektörü yükseldi", "Yönetici değişikliği", "Bilanço", "ABD faizi yükseldi"]
    second = texts(screen, CARDS)[1]
    assert "5–7 Kas" in second.replace(" – ", "–") and "+%5,0" in second and "Sektörden +%4,5" in second and "Şirkete özel +%0,5" in second


def test_last_line_of_a_card_is_its_source(screen):
    assert texts(screen, f"{CARDS} p") == [
        "Haber kaynağı bulunamadı", "ABD seçimi: Trump yeniden", "Resmî bildirim · SEC +1", "Hisse başı kâr 1,30, beklenti 1,20", "Fed faizi +25 baz puan"]


def test_filter_shows_one_type_and_a_second_click_shows_all(screen):
    assert texts(screen, ".nedensel-tur") == ["Bilanço 1 %4,0", "Şirket duyurusu 1 %9,0", "Nedeni belirsiz 1 %3,0", "Sektörün kendisi 1 %5,0",
                                              "ABD faizi 1 %6,0", "Olay ve seçim 1"]
    screen.page.click('[data-tur="rate"]')
    assert texts(screen, f"{CARDS} h3") == ["ABD faizi yükseldi"] and texts(screen, ".nedensel-yil-basi h2") == ["2023"]
    assert screen.page.locator(".nedensel-nokta:not(.sonuk)").count() == 1
    assert screen.page.evaluate("() => document.activeElement.dataset.tur") == "rate"
    screen.page.click('[data-tur="world"]')
    assert texts(screen, f"{CARDS} h3") == ["Teknoloji sektörü yükseldi"]
    screen.page.click('[data-tur="world"]')
    assert screen.page.locator(CARDS).count() == len(BLOCKS)


def test_chart_has_a_dot_for_each_block_and_names_the_known_events(screen):
    dots = screen.page.eval_on_selector_all(".nedensel-nokta", "dots => dots.map(d => [d.dataset.gun, d.classList.contains('company')])")
    assert dots == [[one["peak"], one["kind"] == "company"] for one in BLOCKS]
    names = screen.page.locator(".nedensel-ad")
    assert set(names.all_text_contents()) == {"Yönetici değişikliği", "ABD seçimi: Trump yeniden", "Fed faizi +25 baz puan", "Bilanço"}
    boxes = names.evaluate_all("nodes => nodes.map(n => n.getBoundingClientRect()).map(b => [b.left, b.right, b.top, b.bottom])")
    assert not any(a[0] < b[1] and a[1] > b[0] and a[2] < b[3] and a[3] > b[2] for i, a in enumerate(boxes) for b in boxes[i + 1:])
    frame = screen.page.locator("#nedensel-grafik").bounding_box()
    assert all(box[0] >= frame["x"] and box[1] <= frame["x"] + frame["width"] for box in boxes)
    assert "Yönetici değişikliği" in screen.page.locator('.nedensel-nokta[data-gun="2024-07-01"] title').text_content()


def test_parts_of_the_whole_move_are_written(screen):
    assert texts(screen, ".nedensel-paylar > div") == ["Borsadan +%20,0", "Diğer nedenler -%2,5", "Sektörün kendisi +%1,0", "Şirkete özel +%6,0"]


def test_log_scale_only_for_a_large_range(app):
    big = answer()
    big["change"] = [value * 20 for value in big["change"]]
    serve(app, answer(), big)
    app.open("#AAPL/1d")
    show(app)
    assert app.page.is_hidden("#nedensel-log")
    app.page.click("#nedensel-sektor")
    app.page.wait_for_selector("#nedensel-log", state="visible")


def test_search_opens_another_stock(screen):
    screen.page.fill("#nedensel-ara", "micros")
    screen.page.press("#nedensel-ara", "Enter")
    screen.page.wait_for_function("() => document.querySelector('#nedensel-icerik h1')?.textContent === 'Microsoft'")
    assert screen.asked == ["AAPL", "MSFT"] and screen.page.input_value("#nedensel-ara") == "Microsoft"


def test_stock_that_left_the_exchange_is_not_offered(app):
    serve(app, answer())
    app.open("#AAPL/1d")
    gone = app.page.evaluate("() => fetch('/api/symbols').then((r) => r.json()).then((rows) => rows.find((row) => row.delisted).symbol)")
    show(app)
    app.page.fill("#nedensel-ara", gone)
    assert gone not in app.page.inner_text("#nedensel-oneriler")


def test_sector_blocks_and_the_way_back(app):
    asked = serve(app, answer(), answer(parts=[{"name": "market", "points": 20.0}, {"name": "rest", "points": 4.5}],
                                        blocks=[block("2024-11-05", 5.0, own=0.0, kind="sector")]), answer())
    app.open("#AAPL/1d")
    show(app)
    app.page.click("#nedensel-sektor")
    app.page.wait_for_selector("#nedensel-hisse")
    assert asked == ["AAPL", "AAPL?sector=true"] and app.page.inner_text("#nedensel-icerik h1") == "Teknoloji sektörü"
    assert texts(app, ".nedensel-pay span") == ["Genel nedenler", "Kendisi"]
    assert "Şirkete özel" not in app.page.inner_text("#nedensellik")
    app.page.click("#nedensel-hisse")
    app.page.wait_for_selector("#nedensel-sektor")
    assert app.page.inner_text("#nedensel-icerik h1") == "Apple"


def test_stock_without_a_sector_is_split_into_market_and_company(app):
    serve(app, answer(sector=None, parts=[{"name": "market", "points": 20.0}, {"name": "own", "points": 4.5}],
                      blocks=[block("2024-11-05", 5.0, own=1.0, kind="sector", cause="market", cause_move=2.0)]))
    app.open("#AAPL/1d")
    show(app)
    assert app.page.is_visible("text=Sektörü ölçülemedi") and app.page.locator("#nedensel-sektor").count() == 0
    assert texts(app, ".nedensel-pay span") == ["Şirkete özel", "Borsadan"] and texts(app, f"{CARDS} h3") == ["Borsa yükseldi"]


def test_closed_sources_and_missing_prices_are_named(app):
    serve(app, answer(sources_missing=["news", "rates"], prices_missing=["MSFT"]))
    app.open("#AAPL/1d")
    show(app)
    said = app.page.inner_text("#nedensel-kaynak")
    assert "5 blokun 4 tanesinde kaynak var" in said
    assert "haberler" in said and "faiz kararları" in said and "Fiyatı alınamadı: MSFT" in said


def test_error_is_shown_and_can_be_retried(app):
    serve(app, {"status": 502, "detail": "Fiyatı alınamadı: GC=F"}, answer())
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector(".nedensel-hata")
    assert "Fiyatı alınamadı: GC=F" in app.page.locator(".nedensel-hata").first.inner_text()
    app.page.locator(".nedensel-hata button").first.click()
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")


def test_late_answer_of_the_previous_stock_is_dropped(app):
    held = []
    app.page.route("**/api/causality/AAPL", lambda route: held.append(route))
    app.page.route("**/api/causality/MSFT", lambda route: route.fulfill(json=answer(move=77.0)))
    app.open("#AAPL/1d")
    choose(app)
    open_hidden(app, "nedensel-sert")
    app.page.wait_for_selector("#nedensel-icerik .nedensel-golgeler")
    app.page.fill("#nedensel-ara", "MSFT")
    app.page.press("#nedensel-ara", "Enter")
    app.page.wait_for_selector("#nedensel-grafik path", state="attached")
    held[0].fulfill(json=answer(move=11.0))
    app.page.wait_for_timeout(200)
    assert app.page.inner_text("#nedensel-icerik h1") == "Microsoft" and "+%77,0" in app.page.inner_text("#nedensel-icerik .nedensel-baslik")


def test_news_titles_are_text_not_html(app):
    serve(app, answer(blocks=[block("2024-07-01", -9.0, own=-8.0, sources=[{"kind": "news", "title": "<b>Chief leaves</b>", "date": "2024-07-01", "url": "", "orgs": 4}])]))
    app.open("#AAPL/1d")
    show(app)
    assert texts(app, f"{CARDS} p") == ["<b>Chief leaves</b>"]


@pytest.mark.parametrize("language", ["en", "de"])
def test_page_is_translated(app, language):
    serve(app, answer(sources_missing=["earnings", "filings", "news", "rates", "world"], prices_missing=["MSFT"]))
    open_in(app, language)
    show(app)
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
    title = {"en": "Technology sector rose", "de": "Sektor Technologie gestiegen"}[language]
    assert title in texts(app, f"{CARDS} h3")
    earnings = {"en": "Earnings", "de": "Quartalszahlen"}[language]
    assert earnings in texts(app, f"{CARDS} h3") and earnings in app.page.locator(".nedensel-ad").all_text_contents()


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_page_is_readable_in_every_theme(app, theme):
    serve(app, answer())
    set_theme(app, theme)
    show(app)
    app.page.click('[data-tur="rate"]')
    assert unreadable(app, "#nedensellik") == []


def test_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    serve(app, answer())
    app.open("#AAPL/1d")
    show(app)
    sizes = app.page.evaluate("() => { const box = document.getElementById('nedensel-kaydirma'); return [box.scrollWidth, box.clientWidth]; }")
    assert sizes[0] == sizes[1]
    app.page.locator(CARDS).last.scroll_into_view_if_needed()
    assert app.page.locator(CARDS).last.is_visible()


def test_world_records_used_here_exist():
    assert "us-2024" in {row["id"] for row in json.loads(EVENTS_FILE.read_text(encoding="utf-8"))["records"]}
