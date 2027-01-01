"""G-1792: Nedensellik ekranında bir blokun açılması: neden zinciri, o günlerin olayları, benzer geçmiş günler."""

import copy
import json

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import CARDS, LEFTOVER, answer, block, serve, show, texts
from test_tema_uyumu import set_theme, unreadable

FILE = "#nedensel-dosya"
FIELD = {"move": -4.0, "shares": {"market": -1.0, "rate": -3.5, "oil": 0.2, "gold": 0.1, "currency": 0.0, "rest": 0.2}}


def spread(days, chance):
    return {"days": days, "n": 12, "median": -1.2, "low": -3.3, "high": 1.7, "wide_low": -4.4, "wide_high": 3.1, "worst": -9.4, "best": 20.4,
            "down": 0.58, "usual": 0.1, "chance": chance}


SIMILAR = {"kind": "forecast", "n": 12, "few": False, "times": 4.6, "source": "company", "down": True, "milder": 8, "typical": {"median": -5.4, "low": -9.0, "high": -3.2},
           "days": [{"date": "2022-10-19", "move": -5.0, "count": 1, "symbol": "AAPL", "after": {"5": 2.0, "20": None}},
                    {"date": "2020-03-12", "move": -7.0, "count": 3, "symbol": "MSFT", "after": {"5": -1.5, "20": 4.0}}],
           "after": [spread(1, 0.002), spread(5, 0.4), spread(20, 0.6), spread(60, 0.8)],
           "back": {"n": 12, "median": 24, "within": 0.92, "month": 0.42}}
FEW = SIMILAR | {"n": 2, "few": True, "after": [], "back": None}


def measured(changes=None):
    """Ekranın örnek cevabı; faiz blokunun sektör payları ve neden hareketleri dolu."""
    found = copy.deepcopy(answer())
    for one in found["blocks"]:
        one |= {"moves": {"market": -0.6, "rate": -7.4, "oil": -3.0, "gold": -0.8, "currency": -0.3},
                "known": {"market": True, "rate": True, "oil": False, "gold": False, "currency": False}, "field": copy.deepcopy(FIELD)}
    found["blocks"][0] |= {"back_after": 54}
    for day, change in (changes or {}).items():
        next(one for one in found["blocks"] if one["peak"] == day).update(change)
    return found


def serve_similar(app, *answers):
    asked, left = [], list(answers)

    def reply(route):
        asked.append(route.request.url.split("/similar?")[1])
        found = left.pop(0) if len(left) > 1 else left[0]
        route.fulfill(status=found.get("status", 200), json=found)

    app.page.route("**/api/causality/*/similar?*", reply)
    return asked


def start(app, found=None, *similar):
    app.asked = serve(app, found or measured())
    app.similar = serve_similar(app, *(similar or [SIMILAR]))
    app.open("#AAPL/1d")
    show(app)
    return app


def open_card(app, day):
    app.page.click(f'{CARDS}[data-gun="{day}"]')
    app.page.wait_for_selector(f"{FILE} h1")


def test_card_opens_and_back_returns_to_the_same_place(app):
    start(app)
    app.page.locator(CARDS).last.scroll_into_view_if_needed()
    place = app.page.evaluate("() => document.getElementById('nedensel-kaydirma').scrollTop")
    open_card(app, "2023-03-10")
    assert app.page.inner_text(f"{FILE} h1") == "ABD faizi yükseldi" and app.page.is_hidden(".nedensel-duzen")
    assert app.page.evaluate("() => document.getElementById('nedensel-kaydirma').scrollTop") == 0
    assert app.page.evaluate("() => document.activeElement.id") == "nedensel-geri"
    app.page.keyboard.press("Enter")
    assert app.page.is_hidden(FILE) and app.page.is_visible("#nedensel-grafik")
    assert abs(app.page.evaluate("() => document.getElementById('nedensel-kaydirma').scrollTop") - place) < 2
    assert app.page.evaluate("() => document.activeElement.closest('[data-gun]').dataset.gun") == "2023-03-10"
    assert app.problems == []


def test_dot_on_the_chart_opens_its_block(app):
    start(app)
    app.page.locator('.nedensel-dokun[data-gun="2023-10-17"]').click(force=True)
    app.page.wait_for_selector(f"{FILE} h1")
    assert app.page.inner_text(f"{FILE} h1") == "Bilanço"


def middle(app, dot):
    """Noktanın ortası, tek adımda okunur: pencere oturunca grafik yeniden çizilir, tutulan düğüm kaybolabilir."""
    return app.page.evaluate("""(dot) => { const box = document.querySelector(`.nedensel-nokta${dot}`).getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2]; }""", dot)


def test_close_dots_open_the_one_that_is_clicked(app):
    found = measured()
    at = found["days"].index("2024-07-01")
    found["blocks"].insert(3, copy.deepcopy(found["blocks"][2]) | {"peak": found["days"][at + 3], "start": found["days"][at + 3], "sources": []})
    start(app, found)
    for i in (2, 3):
        x, y = middle(app, f"[data-gun='{found['blocks'][i]['peak']}']")
        app.page.mouse.click(x + (-2 if i == 2 else 2), y)
        assert app.page.inner_text(f"{FILE} h1") == ["Yönetici değişikliği", "Şirkete özel düşüş"][i - 2]
        app.page.click("#nedensel-geri")


def test_going_back_does_not_replace_the_dots_under_the_mouse(app):
    start(app)
    settle = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 50))))"
    app.page.evaluate(settle)
    app.page.evaluate("() => { document.querySelector('.nedensel-nokta').kalan = true; }")
    open_card(app, "2024-07-01")
    app.page.evaluate(settle)
    app.page.click("#nedensel-geri")
    app.page.evaluate(settle)
    assert app.page.evaluate("() => document.querySelector('.nedensel-nokta').kalan === true")
    app.page.set_viewport_size({"width": 1000, "height": 800})  # genişlik değişince yine çizilir
    app.page.wait_for_function("() => !document.querySelector('.nedensel-nokta').kalan")


def test_filtered_dots_cannot_be_clicked(app):
    start(app)
    app.page.click('[data-tur="rate"]')
    assert app.page.eval_on_selector_all(".nedensel-dokun", "nodes => nodes.map((n) => n.dataset.gun)") == ["2023-03-10"]
    app.page.mouse.click(*middle(app, "[data-gun='2024-07-01']"))
    assert app.page.is_hidden(FILE)


def test_summary_line_says_where_it_came_from_and_when_it_was_back(app):
    start(app)
    open_card(app, "2023-03-10")
    line = app.page.inner_text(".nedensel-kunye")
    assert "Apple" in line and "-%6,0" in line and "Genel nedenlerden" in line and "54 günde geri döndü" in line
    app.page.click("#nedensel-geri")
    open_card(app, "2024-07-01")
    line = app.page.inner_text(".nedensel-kunye")
    assert "Şirkete özel" in line and "40 gündür geri dönmedi" in line


def test_chain_goes_from_the_general_causes_over_the_sector_to_the_stock(app):
    start(app)
    open_card(app, "2023-03-10")
    causes, sector, stock = (text.replace("?", "") for text in texts(app, ".nedensel-halka"))
    assert "ABD 10 yıllık faizi -7 baz puan" in causes and "S&P 500 -%0,6" in causes and "petrol" not in causes
    assert causes.index("ABD 10") < causes.index("S&P 500")  # payı büyük olan önce
    assert "Teknoloji sektörü -%4,0" in sector
    assert "Faizden -%3,5" in sector and "Borsadan -%1,0" in sector and "Diğer nedenler +%0,3" in sector and "Sektörün kendisi +%0,2" in sector
    assert "Apple -%6,0" in stock and "Sektörden -%5,0" in stock and "Şirkete özel -%1,0" in stock
    assert app.page.locator(".nedensel-ok").count() == 2


def test_chain_without_a_sector_has_two_links(app):
    found = measured() | {"sector": None}
    for one in found["blocks"]:
        one["field"] = None
    start(app, found)
    open_card(app, "2024-11-05")
    causes, stock = texts(app, ".nedensel-halka")
    assert "S&P 500" in causes and "faizi" not in causes and "Borsadan +%4,5" in stock


def test_day_measured_against_the_market_does_not_name_the_sector(app):
    """Sektör ortalaması o gün yoksa sunucu borsaya göre ölçer (`by_sector`)."""
    start(app, measured({"2024-11-05": {"by_sector": False, "field": None}}))
    card = app.page.inner_text(f'{CARDS}[data-gun="2024-11-05"]')
    assert "Borsa yükseldi" in card and "Borsadan" in card and "ektör" not in card
    open_card(app, "2024-11-05")
    stock = texts(app, ".nedensel-halka")[1]
    assert "Borsa %1 oynadığında" in app.page.locator(".nedensel-halka .soru-metin").last.text_content()
    assert "Borsadan" in stock and "Borsadan" in app.page.inner_text(".nedensel-kunye") and "ektör" not in stock


def test_direction_of_the_similar_days_is_the_hardest_day(app):
    """Bloğun toplamı düşüş, en sert günü yükseliş olabilir; benzerler en sert güne göre seçilir."""
    start(app, None, SIMILAR | {"down": False, "typical": {"median": 5.4, "low": 3.2, "high": 9.0}})
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-aralik")
    said = app.page.inner_text(".nedensel-sayilar")
    assert "O günkü çıkış" in said and "Geri verme" in said and "düşüş" not in said


def test_sector_blocks_open_from_the_chain_and_open_themselves(app):
    start(app)
    open_card(app, "2023-03-10")
    app.page.click(".nedensel-halka #nedensel-sektor")
    app.page.wait_for_selector("#nedensel-hisse")
    assert app.asked[-1] == "AAPL?sector=true" and app.page.is_hidden(FILE)
    open_card(app, "2023-03-10")
    assert len(texts(app, ".nedensel-halka")) == 2 and "Apple" not in app.page.inner_text(FILE)
    assert app.similar[-1] == "day=2023-03-10&record=true&sector=true" and app.page.locator("[data-benzer]").count() == 0


def test_events_of_those_days_have_links(app):
    start(app)
    open_card(app, "2024-07-01")
    rows = app.page.locator(".nedensel-kayit")
    assert texts(app, ".nedensel-kayit") == ["Şirketin resmî bildirimi Yönetici değişikliği SEC", "Haber <b>Chief leaves</b> reuters.com"]
    link = rows.first.locator("a")
    assert link.get_attribute("href") == "https://www.sec.gov/a" and link.get_attribute("target") == "_blank" and "noopener" in link.get_attribute("rel")
    app.page.click("#nedensel-geri")
    open_card(app, "2024-12-03")
    assert app.page.is_visible("text=Kaynak bulunamadı")


def test_unsafe_address_is_not_a_link(app):
    start(app, measured({"2024-07-01": {"sources": [{"kind": "news", "title": "x", "date": "2024-07-01", "url": "javascript:alert(1)", "orgs": 4}]}}))
    open_card(app, "2024-07-01")
    assert app.page.locator(".nedensel-kayit").count() == 1 and app.page.locator(".nedensel-kayit a").count() == 0


def test_world_event_opens_in_the_events_page(app):
    start(app)
    open_card(app, "2024-11-05")
    assert "Seçim" in texts(app, ".nedensel-kayit")[0]
    app.page.click("[data-olay]")
    app.page.wait_for_selector("#olaylar-dosya h1")
    assert app.page.inner_text("#olaylar-dosya h1") == "ABD seçimi: Trump yeniden"


def test_similar_days_have_numbers_and_ranges(app):
    start(app)
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-aralik")
    assert app.similar == ["day=2024-07-01&record=true"]
    cells = " ".join(texts(app, ".nedensel-sayilar > div"))
    assert "12 gün" in cells and "-%5,4" in cells and "8 örnekten sert" in cells and "24 gün" in cells
    rows = texts(app, ".nedensel-aralik")
    assert [row.split(" gün")[0] for row in rows] == ["1", "5", "20", "60"]
    assert "-%1,2" in rows[0] and "%58 düştü" in rows[0] and "en kötü -%9,4" in rows[0] and "en iyi +%20,4" in rows[0]
    assert texts(app, ".nedensel-sonra .nedensel-rozet") == ["1 gün sonrası olağandan farklı"]
    boxes = app.page.locator(".nedensel-aralik").first.locator(".nedensel-ray > *").evaluate_all("nodes => nodes.map(n => [n.className, n.getBoundingClientRect().left])")
    places = {name.split()[-1]: left for name, left in boxes}
    assert places["genis"] < places["orta"] < places["ortanca"] < places["olagan"]


def test_no_difference_from_usual_days_is_said(app):
    start(app, None, SIMILAR | {"after": [spread(1, 0.02), spread(5, 0.4)]})
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-aralik")
    assert texts(app, ".nedensel-sonra .nedensel-rozet") == ["Olağan günlerden farkı yok"]


def test_examples_can_be_listed(app):
    start(app)
    open_card(app, "2024-07-01")
    app.page.click(f"{FILE} summary")
    rows = texts(app, f"{FILE} tbody tr")
    assert len(rows) == 2 and "19.10.2022" in rows[0] and "+%2,0" in rows[0] and "yok" in rows[0]


def test_few_examples_are_listed_without_a_range(app):
    start(app, None, FEW)
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(f"{FILE} tbody tr")
    said = app.page.inner_text(".nedensel-benzer")
    assert "2 benzer gün var" in said and "Örnek az" in said and app.page.locator(".nedensel-aralik").count() == 0


def test_no_example_at_all(app):
    start(app, None, FEW | {"n": 0, "days": [], "typical": None, "milder": 0})
    open_card(app, "2024-07-01")
    app.page.wait_for_selector("text=Benzer gün yok")
    assert app.page.locator(f"{FILE} table").count() == 0


def test_similar_days_of_the_sector_are_asked_once(app):
    start(app, None, SIMILAR, SIMILAR | {"n": 40})
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-aralik")
    app.page.click('[data-benzer="peers"]')
    app.page.wait_for_selector("text=40 gün")
    assert app.similar == ["day=2024-07-01&record=true", "day=2024-07-01&record=true&peers=true"]
    assert app.page.get_attribute('[data-benzer="peers"]', "aria-pressed") == "true"
    assert app.page.evaluate("() => document.activeElement.dataset.benzer") == "peers"
    app.page.click(f"{FILE} summary")
    assert "Microsoft +2" in texts(app, f"{FILE} tbody tr")[1]
    app.page.click('[data-benzer="own"]')
    app.page.wait_for_selector("text=12 gün")
    assert len(app.similar) == 2


def test_failed_similar_days_can_be_retried(app):
    start(app, None, {"status": 502, "detail": "Fiyatı alınamadı: GC=F"}, SIMILAR)
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-benzer .nedensel-hata")
    assert "GC=F" in app.page.inner_text(".nedensel-benzer") and app.page.locator(".nedensel-halka").count() == 3
    app.page.click(".nedensel-benzer .nedensel-hata button")
    app.page.wait_for_selector(".nedensel-aralik")


def test_late_similar_days_of_another_block_are_dropped(app):
    held = []
    app.asked = serve(app, measured())
    app.page.route("**/similar?day=2024-07-01&*", lambda route: held.append(route))
    app.page.route("**/similar?day=2024-12-03&*", lambda route: route.fulfill(json=SIMILAR | {"n": 77}))
    app.open("#AAPL/1d")
    show(app)
    open_card(app, "2024-07-01")
    app.page.click("#nedensel-geri")
    open_card(app, "2024-12-03")
    app.page.wait_for_selector("text=77 gün")
    held[0].fulfill(json=SIMILAR)
    app.page.wait_for_timeout(200)
    assert "77 gün" in app.page.inner_text(".nedensel-benzer")


def test_neighbour_blocks_are_one_click_away(app):
    start(app)
    open_card(app, "2024-07-01")
    assert texts(app, "[data-git]") == ["‹ Bilanço", "Teknoloji sektörü yükseldi ›"]
    app.page.click("[data-git] >> nth=1")
    assert app.page.inner_text(f"{FILE} h1") == "Teknoloji sektörü yükseldi"
    app.page.click("[data-git] >> nth=1")
    assert texts(app, "[data-git]") == ["‹ Teknoloji sektörü yükseldi"]


def test_another_stock_closes_the_block(app):
    start(app)
    open_card(app, "2024-07-01")
    app.page.click("#nedensel-geri")
    app.page.fill("#nedensel-ara", "MSFT")
    app.page.press("#nedensel-ara", "Enter")
    app.page.wait_for_function("() => document.querySelector('#nedensel-icerik h1')?.textContent === 'Microsoft'")
    assert app.page.is_hidden(FILE)


@pytest.mark.parametrize("language", ["en", "de"])
def test_opened_block_is_translated(app, language):
    app.asked = serve(app, measured())
    serve_similar(app, SIMILAR, FEW, FEW | {"n": 0, "days": []}, SIMILAR | {"after": [spread(1, 0.5)], "back": SIMILAR["back"] | {"median": None}})
    open_in(app, language)
    show(app)
    letters = TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ"
    for one in measured()["blocks"]:
        open_card(app, one["peak"])
        app.page.wait_for_selector(".nedensel-benzer :is(.nedensel-sayilar, .nedensel-az)")
        assert app.page.evaluate(LEFTOVER, letters) == []
        said = app.page.inner_text(FILE)
        assert not any(word in f" {said} " for word in (" gün ", " günde ", " ortanca ", " yok ", "Sektörden", "Haber ")), said
        app.page.click("#nedensel-geri")


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_opened_block_is_readable_in_every_theme(app, theme):
    serve(app, measured())
    serve_similar(app, SIMILAR)
    set_theme(app, theme)
    show(app)
    open_card(app, "2024-07-01")
    app.page.wait_for_selector(".nedensel-aralik")
    assert unreadable(app, FILE) == []


def test_opened_block_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    start(app)
    open_card(app, "2023-03-10")
    app.page.wait_for_selector(".nedensel-aralik")
    sizes = app.page.evaluate("() => { const box = document.getElementById('nedensel-kaydirma'); return [box.scrollWidth, box.clientWidth]; }")
    assert sizes[0] == sizes[1]
    tops = app.page.eval_on_selector_all(".nedensel-halka", "nodes => nodes.map((n) => n.getBoundingClientRect().top)")
    assert tops == sorted(set(tops))


def test_answer_shape_matches_the_server():
    """Sahte cevabın alanları sunucununkiyle aynı: `similar_days` ayrı bir testte ölçülür."""
    from test_blocks import similar

    real = similar({row: (-6.0, 0, 0, 0) for row in range(300, 1240, 40)}, 1220)
    assert set(real) == set(SIMILAR) and set(real["after"][0]) == set(SIMILAR["after"][0]) and set(real["back"]) == set(SIMILAR["back"])
    assert set(real["days"][0]) == set(SIMILAR["days"][0]) and json.dumps(real)
