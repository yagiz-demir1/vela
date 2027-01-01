"""G-1940…G-1942: Nedensellik → Etkiler. Açılışta yalnız arama kutusu; sonra haberin seçtiği borsa, sektör ve şirket olayları."""

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import LEFTOVER, answer, choose, open_hidden, serve, texts
from test_tema_uyumu import set_theme, unreadable

CARDS = "#nedensel-olaylar .nedensel-blok"
WINDOW = "#nedensel-olay"


def event(layer, day, title, sites, move, shares, **more):
    return {"layer": layer, "day": day, "time": f"{day}T08:00", "title": title, "url": "https://www.example.com/a", "sites": sites, "move": move,
            "shares": dict(zip(("company", "sector", "market"), shares, strict=True)), "usual": [-2.0, 2.0], "beyond": abs(move) > 2} | more


EVENTS = [
    event("market", "2023-03-10", "Bank failure shakes markets", 300, -4.0, (-0.5, -0.5, -3.0)),
    event("company", "2024-02-08", "Apple beats estimates", 40, 5.0, (4.0, 0.5, 0.5), why="Shares rose after the company beat estimates.",
          why_url="https://news.example.org/b"),
    event("sector", "2024-07-10", "Chip rules tightened", 80, 0.5, (0.1, 0.6, -0.2)),
    event("market", "2024-11-06", "<b>Election</b> result", 500, 3.0, (0.2, 0.8, 2.0)),
]

WRITTEN = event("market", "2024-09-04", {"tr": "Büyük olay", "en": "Big event", "de": "Großes Ereignis"}, None, -3.0, (-0.5, 0.5, -3.0),
                why={"tr": "Yatırımcılar sattı.", "en": "Investors sold.", "de": "Anleger verkauften."})


@pytest.fixture
def screen(app):
    app.asked = serve(app, answer(events=EVENTS))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")
    app.page.click("#nedensel-sure >> text=5 yıl")
    app.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === {len(EVENTS)}")
    return app


def test_page_opens_with_only_a_search_box(app):
    asked = serve(app, answer(events=EVENTS))
    app.open("#AAPL/1d")
    app.open_workshop("nedensellik")
    assert app.page.is_visible("#nedensel-sembol-ara") and asked == []
    assert app.page.is_hidden("#nedensel-sekmeler") and app.page.is_hidden("#nedensel-kaydirma")
    app.page.click("#nedensel-sembol-ara")
    assert app.page.is_visible("#nedensel-sembol-penceresi .sp-satir")
    app.page.fill("#nedensel-sembol-ara", "micros")
    app.page.press("#nedensel-sembol-ara", "Enter")
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")
    assert asked == ["MSFT"] and app.page.is_hidden("#nedensel-kapi") and app.page.inner_text("#nedensel-yeni") == "Microsoft"
    assert app.problems == []


def test_only_two_sections_are_on_the_screen(screen):
    tabs = "#nedensel-sekmeler button:visible"
    assert screen.page.locator(tabs).all_text_contents() == ["Etkiler", "Ne kadarı fiyatlandı"]
    screen.page.click("#nedensel-sekmeler >> text=Ne kadarı fiyatlandı")
    assert screen.page.is_visible("#nedensel-fiyat") and screen.page.is_hidden("#nedensel-haber")
    assert screen.page.is_visible("#nedensel-mcp")


def test_search_again_can_be_left_without_choosing(screen):
    screen.page.click("#nedensel-yeni")
    assert screen.page.is_visible("#nedensel-sembol-penceresi .sp-satir") and screen.page.is_hidden("#nedensel-kaydirma")
    screen.page.keyboard.press("Escape")
    assert screen.page.is_visible("#nedensel-haberler h1") and screen.asked == ["AAPL"]


def test_boxes_are_under_their_year_with_three_shares(screen):
    assert texts(screen, "#nedensel-olaylar .nedensel-yil-basi h2") == ["2024", "2023"]
    assert texts(screen, f"{CARDS} h3") == ["<b>Election</b> result", "Chip rules tightened", "Apple beats estimates", "Bank failure shakes markets"]
    first = texts(screen, CARDS)[0]
    assert "+%3,0" in first and "Şirket +%0,2" in first and "Sektör +%0,8" in first and "Borsa +%2,0" in first and "500 sitede" in first


def test_layers_are_counted_and_can_be_hidden(screen):
    assert texts(screen, "#nedensel-kim .nedensel-tur") == ["Şirket 1 %5,0", "Sektör 1 %0,5", "Borsa 2 %4,0"]
    screen.page.click('[data-katman="market"]')
    assert texts(screen, f"{CARDS} h3") == ["Chip rules tightened", "Apple beats estimates"]
    assert screen.page.locator(".nedensel-ust-cizim .market").count() == 0
    screen.page.click('[data-katman="market"]')
    assert screen.page.locator(CARDS).count() == 4


def test_chart_marks_the_events_and_the_period_filters_the_boxes(screen):
    assert screen.page.locator(".nedensel-ust-cizim .nedensel-isaret").count() == 4
    assert "Bank failure shakes markets" in screen.page.locator(".nedensel-ust-cizim text").all_text_contents()
    screen.page.click("#nedensel-sure >> text=6 ay")
    screen.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === 1")
    assert texts(screen, f"{CARDS} h3") == ["<b>Election</b> result"]


def test_box_grows_and_tells_the_reason_in_the_words_of_the_news(screen):
    screen.page.click(f"{CARDS} >> text=Apple beats estimates")
    screen.page.wait_for_selector(WINDOW)
    assert screen.page.inner_text(f"{WINDOW} h2") == "Apple beats estimates"
    assert screen.page.inner_text(f"{WINDOW} blockquote") == "Shares rose after the company beat estimates."
    shown = screen.page.inner_text(WINDOW)
    assert "İlk gün" in shown and "1 hafta" in shown and "1 ay" in shown and "Olağanı" not in shown
    assert texts(screen, f"{WINDOW} a") == ["example.com ↗", "news.example.org ↗"]
    screen.page.keyboard.press("Escape")
    screen.page.wait_for_selector(WINDOW, state="hidden")
    assert screen.page.evaluate("() => document.activeElement.textContent") == "Apple beats estimates"


def test_title_is_in_the_language_of_the_page_and_the_original_is_the_source(app):
    """G-2002, G-2003: okunmuş haberin başlığı çevrilidir; basının başlığı ve aynı günün öbür haberi açılan kutuda, bağlantısıyla."""
    read = WRITTEN | {"day": "2024-11-06", "read": True, "sites": 30, "headline": "Trump gewinnt", "url": "https://www.example.de/a",
                      "more": [{"title": {"tr": "Öteki", "en": "Other", "de": "Anderes"}, "headline": "Dollar steigt", "url": "https://example.org/c",
                                "read": True, "why": {"tr": "Sebep.", "en": "The dollar rose.", "de": "Grund."}}]}
    serve(app, answer(events=[read]))
    open_in(app, "en")
    choose(app)
    app.page.click(f"{CARDS} >> text=Big event")
    app.page.wait_for_selector(WINDOW)
    assert texts(app, f"{WINDOW} a") == ["Trump gewinnt · example.de ↗", "Dollar steigt · example.org ↗"]
    assert app.page.inner_text(f"{WINDOW} .nedensel-ayni-gun h3") == "Other" and "The dollar rose." in app.page.inner_text(WINDOW)
    assert app.page.inner_text(f"{WINDOW} h2") == "Big event" and app.problems == []


def sharp(layer, first, last, move, **more):
    """Sert hareket: `from`–`until` arası tek olay."""
    return {name: value for name, value in event(layer, last, None, None, move, (move, 0.2, 0.3)).items() if name not in ("title", "sites", "url", "time")} \
        | {"from": first, "until": last, "usual": None, "beyond": True} | more


SHARP = [
    sharp("company", "2024-03-04", "2024-03-08", -14.0, read=True, sure=True, time="2024-03-04T08:00", url="https://www.example.de/a",
          headline="Aktie fällt: Unicredit macht Tempo", title={"tr": "Devralma teklifi: UniCredit", "en": "Takeover bid: UniCredit", "de": "Übernahmeangebot: UniCredit"}),
    sharp("company", "2024-06-03", "2024-06-03", 9.0, kind="unknown"),
    sharp("market", "2024-08-05", "2024-08-06", 7.0, kind="wide", up=False),  # borsaya ters giden hisse: ad borsanın yönüdür
]


def open_sharp(app, events=SHARP):
    serve(app, answer(events=events))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas")
    app.page.click("#nedensel-sure >> nth=0 >> css=button:last-child")


def test_sharp_move_is_one_box_with_its_days_and_reason(app):
    """G-2000: birkaç güne yayılan düşüş tek kutudur; başlığı sayfanın dilinde, basınınki açılan kutuda tırnak içinde."""
    open_sharp(app)
    app.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === 3")
    assert texts(app, f"{CARDS} h3") == ["Borsa geneli düşüş", "Şirkete özel sebep bulunamadı", "Devralma teklifi: UniCredit"]
    assert "4–8 Mar 2024" in texts(app, CARDS)[2]
    app.page.click(f"{CARDS} >> text=Devralma teklifi")
    shown = app.page.inner_text(WINDOW)
    assert "4–8 Mar 2024" in shown and "Haberlere göre" in shown and "Dönem" in shown and "1 ay" in shown and "1 hafta" not in shown
    assert app.page.inner_text(f"{WINDOW} blockquote") == "Aktie fällt: Unicredit macht Tempo" and texts(app, f"{WINDOW} a") == ["example.de ↗"]
    assert app.problems == []


def test_sharp_move_without_a_reason_says_only_that(app):
    open_sharp(app)
    app.page.click(f"{CARDS} >> text=Şirkete özel sebep bulunamadı")
    assert app.page.inner_text(f"{WINDOW} h2") == "Şirkete özel sebep bulunamadı"
    assert app.page.locator(f"{WINDOW} :is(blockquote, a, small:text('Haberlere göre'), .nedensel-gerekce)").count() == 0
    assert app.page.locator(".nedensel-ust-cizim .sebepsiz, .nedensel-ust-cizim .secili").count() == 1


def test_every_sharp_move_is_listed(app):
    """Öbür olaylar katman başına sınırlıdır, sert hareketler değil; sert hareketler onların yerini almaz."""
    many = [sharp("company", f"2024-{month:02d}-{day:02d}", f"2024-{month:02d}-{day:02d}", 9.0, kind="unknown") for month in range(1, 11) for day in (5, 20)]
    open_sharp(app, many + [event("company", "2024-11-05", "Small news", 3, 1.0, (0.9, 0.0, 0.1))])
    app.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === 21")


def test_going_back_closes_the_window(screen):
    screen.page.click(f"{CARDS} >> text=Apple beats estimates")
    screen.page.wait_for_selector(WINDOW)
    screen.page.go_back()
    screen.page.wait_for_selector(WINDOW, state="hidden")
    assert not screen.page.evaluate("() => document.querySelector('dialog#nedensel-olay').open")
    screen.page.go_forward()
    assert screen.page.locator(f"{CARDS} >> text=Apple beats estimates").is_visible()


def test_event_without_a_written_reason_says_so_and_shows_the_usual_range(screen):
    screen.page.click(f"{CARDS} >> text=Chip rules tightened")
    shown = screen.page.inner_text(WINDOW)
    assert "Haberlerde sebep yazmıyor" in shown and "-%2,0 … +%2,0" in shown
    screen.page.click(f"{WINDOW} .nedensel-kapat")
    screen.page.wait_for_selector(WINDOW, state="hidden")


@pytest.mark.parametrize(("language", "title", "why", "says"), [("tr", "Büyük olay", "Yatırımcılar sattı.", "Haberlere göre"),
                                                                ("en", "Big event", "Investors sold.", "According to the news"),
                                                                ("de", "Großes Ereignis", "Anleger verkauften.", "Laut den Nachrichten")])
def test_written_reason_is_shown_in_the_language_of_the_page_not_as_a_quote(app, language, title, why, says):
    serve(app, answer(events=[*EVENTS, WRITTEN]))
    open_in(app, language)
    choose(app)
    app.page.click(f"{CARDS} >> text={title}")
    app.page.wait_for_selector(WINDOW)
    shown = app.page.inner_text(WINDOW)
    assert why in shown and says in shown and "null" not in shown and "undefined" not in shown
    assert app.page.locator(f"{WINDOW} blockquote").count() == 0
    assert app.page.locator(f"{WINDOW} >> text={why}").bounding_box()["height"] < 40  # tek satır
    assert title in app.page.locator(".nedensel-ust-cizim text").all_text_contents()


def test_reason_written_by_the_ai_is_called_a_comment(app):
    serve(app, answer(events=[WRITTEN | {"title": "Real headline", "sites": 120, "read": True}]))
    app.open("#AAPL/1d")
    choose(app)
    app.page.click(f"{CARDS} >> text=Real headline")
    app.page.wait_for_selector(WINDOW)
    shown = app.page.inner_text(WINDOW)
    assert "Yapay zekâ yorumu" in shown and "Yatırımcılar sattı." in shown and "Haberlere göre" not in shown


def test_written_market_events_come_before_the_most_read_ones(app):
    many = [event("market", f"2024-0{month}-{day}", f"News {month} {day}", 900, 1.0, (0.2, 0.3, 0.5)) for month in (5, 6, 7, 8) for day in (13, 14, 15, 16)]
    serve(app, answer(events=[*many, WRITTEN]))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector(f"{CARDS} >> text=Büyük olay")
    assert app.page.locator(CARDS).count() == 12


def filed(day, own, **more):
    row = event("company", day, "", None, own, (own, 0.0, 0.0)) | more
    return {name: value for name, value in row.items() if value not in ("", None) or name == "code"}


@pytest.mark.parametrize(("language", "titles", "says"), [
    ("tr", ["Bilanço beklentinin altında", "İhale Süreci: Kazanıldı", "Yönetici değişikliği", "Ara rakamlar açıklandı"], "Hisse başı kâr 1,00, beklenti 1,20"),
    ("en", ["Earnings missed estimates", "İhale Süreci: Kazanıldı", "Management change", "Interim figures published"], "Earnings per share 1.00, expected 1.20")])
def test_company_filings_are_events_and_the_largest_company_share_comes_first(app, language, titles, says):
    own = [filed("2024-08-08", -9.0, kind="earnings", eps_actual=1.0, eps_estimate=1.2), filed("2024-07-09", 6.0, kind="filing", title="İhale Süreci: Kazanıldı"),
           filed("2024-06-10", 4.0, kind="filing", code="5.02"), filed("2024-06-07", 3.0, kind="filing", code="2.02")]
    small = [event("company", f"2024-05-{day}", f"News {day}", 900, 0.2, (0.1, 0.1, 0.0)) for day in range(10, 20)]
    serve(app, answer(events=[*small, *own]))
    open_in(app, language) if language != "tr" else app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector(CARDS)
    found = texts(app, f"{CARDS} h3")
    assert len(found) == 8 and found[:4] == titles
    assert titles[0] in app.page.locator(".nedensel-ust-cizim text").all_text_contents()
    app.page.click(f"{CARDS} >> text={titles[0]}")
    assert says in app.page.inner_text(WINDOW) and "sebep" not in app.page.inner_text(WINDOW)


def test_closed_news_pack_is_said_even_when_written_events_are_shown(app):
    serve(app, answer(events=[WRITTEN], sources_missing=["pack"]))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector(f"{CARDS} >> text=Büyük olay")
    assert app.page.is_visible("#nedensel-olaylar >> text=Haber paketi şu an alınamadı")


def test_closed_company_sources_are_named(app):
    serve(app, answer(sources_missing=["earnings", "filings", "world"]))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-olaylar >> text=Şu an alınamadı: bilanço tarihleri, şirket bildirimleri")
    assert app.page.locator("#nedensel-olaylar >> text=Bu dönemde büyük olay yok").count() == 1


def test_closed_news_pack_is_said_and_moves_still_open(app):
    serve(app, answer(sources_missing=["pack"]))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-olaylar >> text=Haber paketi şu an alınamadı")
    open_hidden(app, "nedensel-sert")
    app.page.wait_for_selector("#nedensel-grafik path", state="attached")
    assert "alınamadı" not in app.page.inner_text("#nedensel-kaynak")  # paket blokların kaynağı değil


def test_period_is_kept_when_the_stock_was_chosen_in_another_section(app):
    serve(app, answer(events=EVENTS))
    app.open("#AAPL/1d")
    choose(app)
    shown = "() => document.querySelector('#nedensel-donem span')?.textContent"
    app.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === 2")
    expected = app.page.evaluate(shown)
    open_hidden(app, "nedensel-sert")
    app.page.fill("#nedensel-ara", "Microsoft")
    app.page.press("#nedensel-ara", "Enter")
    app.page.wait_for_function("() => document.getElementById('nedensel-yeni').textContent === 'Microsoft'")
    app.page.click('[data-bolum="nedensel-haber"]')
    app.page.wait_for_function(f"document.querySelectorAll('{CARDS}').length === 2")
    assert app.page.evaluate(shown) == expected


def test_moves_include_the_first_day_and_agree_with_the_hard_moves(screen):
    assert texts(screen, "#nedensel-olaylar .nedensel-yil-basi span") == ["+%13,2", "+%10,0"]


def test_period_move_starts_from_the_close_before_it(app):
    days = answer()["days"]
    serve(app, answer(events=EVENTS, change=[5.0] * len(days), close=[105.0] * len(days)))  # yalnız ilk gün oynamış
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector("#nedensel-donem b")
    assert app.page.inner_text("#nedensel-donem b") == "%0,0"
    app.page.click("#nedensel-sure >> text=5 yıl")
    app.page.wait_for_function("() => document.querySelector('#nedensel-donem b').textContent === '+%5,0'")


def test_marks_stay_on_the_line_when_the_price_axis_is_dragged(screen):
    chart = screen.page.locator("#nedensel-haber-grafik")
    room = chart.bounding_box()
    x, y = room["x"] + room["width"] - 15, room["y"] + 60
    screen.page.mouse.move(x, y)
    screen.page.wait_for_timeout(200)
    before = chart.screenshot()
    screen.page.mouse.down()
    screen.page.mouse.move(x, y + 90, steps=5)
    screen.page.mouse.up()
    screen.page.mouse.move(x, y)
    screen.page.wait_for_timeout(200)
    assert chart.screenshot() == before


@pytest.mark.parametrize("language", ["en", "de"])
def test_page_is_translated(app, language):
    serve(app, answer(events=EVENTS))
    open_in(app, language)
    choose(app)
    app.page.wait_for_selector(CARDS)
    app.page.locator(f"{CARDS} h3 button").first.click()
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
    assert {"en": "sites", "de": "Seiten"}[language] in app.page.inner_text(WINDOW)


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_page_is_readable_in_every_theme(app, theme):
    serve(app, answer(events=EVENTS))
    set_theme(app, theme)
    choose(app)
    app.page.wait_for_selector(CARDS)
    assert unreadable(app, "#nedensellik") == []


def test_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    serve(app, answer(events=EVENTS))
    app.open("#AAPL/1d")
    choose(app)
    app.page.wait_for_selector(CARDS)
    sizes = app.page.evaluate("() => { const box = document.getElementById('nedensel-kaydirma'); return [box.scrollWidth, box.clientWidth]; }")
    assert sizes[0] == sizes[1]
    app.page.locator(f"{CARDS} h3 button").first.click()
    box = app.page.locator(WINDOW).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
