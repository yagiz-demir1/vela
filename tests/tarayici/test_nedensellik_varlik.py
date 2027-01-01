"""G-2050, G-2051: Nedensellik'te endeks, emtia ve sektör de aranır; aynı Etkiler ekranı açılır."""

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import LEFTOVER, answer, choose, serve, texts
from test_nedensellik_haber import CARDS, WINDOW, sharp
from test_tema_uyumu import set_theme, unreadable

NAMES = "#nedensel-sembol-penceresi .sp-satir"
GOLD = answer(symbol="GC=F", name="Altın (vadeli)", asset="emtia", country=None, sector=None, parts=[], blocks=[], events=[
    sharp("commodity", "2024-08-05", "2024-08-06", 4.0, read=True, sure=True, time="2024-08-05T08:00", url="https://www.example.com/a", headline="Gold jumps on haven demand",
          title={"tr": "Güvenli liman alımı", "en": "Haven buying", "de": "Käufe als sicherer Hafen"}) | {"shares": {"Kendine özel": 2.5, "Öteki emtia": 1.0, "Dolar": 0.5}},
    sharp("commodity", "2024-11-06", "2024-11-06", -3.0, kind="unknown") | {"shares": {"Kendine özel": -1.0, "Öteki emtia": -0.5, "Dolar": -1.5}},
])
INDEX = answer(symbol="^GSPC", asset="endeks", country=None, sector=None, parts=[], blocks=[], events=[
    sharp("market", "2024-08-05", "2024-08-05", -3.0, kind="wide", up=False) | {"shares": {"Teknoloji": -4.0, "Finans": -3.0, "Enerji": -2.0}}])


def pick(app, words, at=None):
    app.page.fill("#nedensel-sembol-ara", words)
    if at:
        app.page.locator(at).first.click()
    else:
        app.page.wait_for_selector(f"{NAMES}[aria-selected=true]")
        app.page.press("#nedensel-sembol-ara", "Enter")
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")


def opened(app, found, words, language=None, at=None):
    """`searchable` gerçek sunucudan gelir."""
    asked = serve(app, found)
    app.page.route("**/api/causality/searchable", lambda route: route.continue_())
    if language:
        open_in(app, language)
    else:
        app.open("#AAPL/1d")
    with app.page.expect_response("**/api/causality/searchable"):
        app.open_workshop("nedensellik")
    pick(app, words, at)
    # Kutular dönem seçilince 120 ms sonra yeniden kurulur: eskileri okunmasın diye seçimle aynı anda kaldırılır.
    app.page.evaluate("""(cards) => {
        document.querySelectorAll(cards).forEach((card) => card.remove());
        document.querySelector('#nedensel-sure button:last-child').click();
    }""", CARDS)
    app.page.wait_for_selector(CARDS)
    return asked


def test_window_has_a_section_for_sectors_indexes_and_commodities(app):
    app.open("#AAPL/1d")
    with app.page.expect_response("**/api/causality/searchable"):
        app.open_workshop("nedensellik")
    app.page.click("#nedensel-sembol-ara")
    parts = app.page.locator("#nedensel-sembol-penceresi .gm-ad")
    app.page.wait_for_function("document.querySelectorAll('#nedensel-sembol-penceresi .gm-ad').length === 4")
    assert parts.all_inner_texts() == ["Hisseler", "Sektörler", "Endeksler", "Emtia"]
    app.page.click('#nedensel-sembol-penceresi [data-bolum="sektor"]')
    assert texts(app, "#nedensel-sembol-penceresi .menu-grup-basligi") == ["Türkiye", "ABD", "Almanya", "İngiltere", "Japonya"]
    app.page.click('#nedensel-sembol-penceresi [data-bolum="emtia"]')
    assert app.page.locator(NAMES).count() == 9
    assert app.problems == []


def test_commodity_has_its_own_shares_and_no_layers(app):
    assert opened(app, GOLD, "altın") == ["GC%3DF"]
    assert app.page.inner_text("#nedensel-haberler h1") == "Altın" == app.page.inner_text("#nedensel-yeni")
    assert texts(app, f"{CARDS} h3") == ["Sebep bulunamadı", "Güvenli liman alımı"]
    second = texts(app, CARDS)[1]
    assert "Kendine özel +%2,5" in second and "Öteki emtia +%1,0" in second and "Dolar +%0,5" in second
    assert app.page.locator("#nedensel-kim button").count() == 0
    assert app.page.locator("#nedensel-sekmeler button:visible").all_text_contents() == ["Etkiler"]
    app.page.click(f"{CARDS} >> text=Güvenli liman alımı")
    app.page.wait_for_selector(WINDOW)
    assert "Haberlere göre" in app.page.inner_text(WINDOW) and app.page.inner_text(f"{WINDOW} blockquote") == "Gold jumps on haven demand"
    assert app.problems == []


def test_index_shows_the_sectors_that_moved_most(app):
    assert opened(app, INDEX, "s&p 500") == ["%5EGSPC"]
    [card] = texts(app, CARDS)
    assert "Borsa geneli düşüş" in card and "Teknoloji -%4,0" in card and "Finans -%3,0" in card and "Enerji -%2,0" in card
    assert app.page.locator(f"{CARDS} .nedensel-pay .sector").count() == 3


def test_stock_after_a_commodity_has_both_sections_again(app):
    serve(app, answer(events=[]))
    app.page.route("**/api/causality/searchable", lambda route: route.continue_())
    app.open("#AAPL/1d")
    choose(app)
    app.page.click("#nedensel-sekmeler >> text=Ne kadarı fiyatlandı")
    app.page.click("#nedensel-sekmeler >> text=Etkiler")
    app.page.unroute("**/api/causality/**")
    serve(app, GOLD, answer(events=[]))
    app.page.click("#nedensel-yeni")
    pick(app, "altın")
    app.page.wait_for_selector('[data-bolum="nedensel-fiyat"]', state="hidden", timeout=5_000)
    app.page.click("#nedensel-yeni")
    pick(app, "AAPL")
    app.page.wait_for_selector('[data-bolum="nedensel-fiyat"]', state="visible", timeout=5_000)


def test_sector_is_opened_by_its_name(app):
    asked = opened(app, answer(symbol="BAC", events=INDEX["events"][:0] + [sharp("sector", "2024-08-05", "2024-08-05", -3.0, kind="wide", up=False)],
                               sector={"name": "Banka", "shared": False, "count": 8}), "banka", at="#nedensel-sembol-penceresi .sp-satir:has-text('ABD')")
    assert asked == ["BAC?sector=true"]
    assert app.page.inner_text("#nedensel-haberler h1") == "Banka sektörü · ABD" == app.page.inner_text("#nedensel-yeni")
    app.page.click("#nedensel-mcp")
    app.page.wait_for_selector("#nedensel-mcp-kutu", state="visible")
    assert app.problems == []


def test_stocks_can_be_searched_when_the_list_of_the_others_is_closed(app):
    asked = serve(app, answer(events=[]))
    app.page.route("**/api/causality/searchable", lambda route: route.fulfill(status=503, json={"detail": "kapalı"}))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")
    assert asked == ["AAPL"]


def test_two_late_answers_do_not_list_the_others_twice(app):
    late = []
    serve(app, answer(events=[]))
    app.page.route("**/api/causality/searchable", lambda route: late.append(route))
    app.open("#AAPL/1d")
    app.open_workshop("nedensellik")
    choose(app)
    app.page.click("#nedensel-yeni")
    app.page.wait_for_timeout(200)
    assert len(late) == 2
    for route in late:
        route.fulfill(json={"sectors": [], "assets": ["GC=F"]})
    pick(app, "GC=F")
    app.page.click("#nedensel-yeni")
    app.page.fill("#nedensel-sembol-ara", "GC=F")
    app.page.wait_for_selector(f"{NAMES}[aria-selected=true]")
    assert app.page.locator(NAMES).count() == 1


def test_searched_sector_never_offers_its_stand_in_stock(app):
    sector = answer(symbol="BAC", events=[sharp("sector", "2024-08-05", "2024-08-05", -3.0, kind="wide", up=False)], sector={"name": "Banka", "shared": False, "count": 8})
    opened(app, sector, "banka", at="#nedensel-sembol-penceresi .sp-satir:has-text('ABD')")
    app.page.route("**/api/causality/*/linked*", lambda route: None)  # cevap henüz gelmedi
    app.page.click("#nedensel-sekmeler >> text=Ne kadarı fiyatlandı")
    app.page.wait_for_selector("#nedensel-fiyat-cevap", state="visible")
    assert app.page.is_hidden("#nedensel-fiyat-kim")


@pytest.mark.parametrize(("language", "words", "title"), [("en", "gold", "Gold"), ("de", "gold", "Gold")])
def test_page_is_translated(app, language, words, title):
    opened(app, GOLD, words, language)
    assert app.page.inner_text("#nedensel-haberler h1") == title
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_page_is_readable_in_every_theme(app, theme):
    set_theme(app, theme)
    opened(app, GOLD, "altın")
    assert unreadable(app, "#nedensellik") == []
