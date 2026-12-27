"""G-1618: Nedensellik → "MCP ile incele". Hazır soru kopyalanır, bağlı yapay zekânın notu blokta görünür."""

import pytest
from test_arastirma import link_ai
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_blok import FILE, open_card, serve_similar, SIMILAR
from test_nedensellik_ekrani import CARDS, LEFTOVER, answer, serve, show, texts
from test_nedensellik_soru import serve_questions
from test_tema_uyumu import set_theme, unreadable

BUTTON, PANEL = "#nedensel-mcp", "#nedensel-mcp-kutu"
NOTE = {"day": "2024-07-01", "start": "2024-07-01", "end": "2024-07-01", "sector": False, "text": "Şirketin başkanı <b>ayrıldı</b>.",
        "other": "ABD faizi", "sources": [{"title": "Chief leaves", "url": "https://www.reuters.com/a"}, {"title": "Apple 8-K", "url": "https://www.sec.gov/b"}],
        "written": "2026-12-27T05:00:00+00:00"}


def start(app, *, on=True, notes=()):
    app.asked = serve(app, answer(notes=list(notes)))
    serve_similar(app, SIMILAR)
    app.notes = list(notes)
    app.page.route("**/api/causality/*/notes*", lambda route: route.fulfill(json=app.notes))
    link_ai(app, on)
    app.open("#AAPL/1d")
    show(app)
    return app


def copied(app):
    app.page.click(f"{PANEL} button.birincil")
    app.page.wait_for_function("() => document.getElementById('nedensel-mcp-kutu').textContent.includes('kopyalandı')")
    return app.page.evaluate("() => navigator.clipboard.readText()")


def test_without_a_link_the_panel_leads_to_the_settings(app):
    start(app, on=False)
    app.page.click(BUTTON)
    app.page.wait_for_selector(f"{PANEL} h2")
    assert app.page.inner_text(f"{PANEL} h2") == "Yapay zekân henüz bağlı değil"
    app.page.click(f"{PANEL} button")
    app.page.wait_for_selector("#ayarlar[open], #ayarlar:not([hidden])")
    assert app.page.is_hidden(PANEL)


def test_request_of_the_block_list_names_the_stock_and_no_number(app):
    start(app)
    app.page.click(BUTTON)
    text = copied(app)
    assert "Apple (AAPL)" in text and "save_block_note" in text and "stock_blocks" in text
    assert text == app.page.locator(f"{PANEL} .nedensel-istek").evaluate("node => node.textContent")


def test_request_of_an_open_block_names_its_days_but_not_its_move(app):
    start(app)
    open_card(app, "2024-11-05")
    app.page.click(BUTTON)
    text = copied(app)
    assert "2024-11-05 – 2024-11-07" in text and "Apple (AAPL)" in text
    assert "5,0" not in text and "%" not in text  # ayrılmış dönemin sayıları yapay zekâya gitmez


def test_request_on_the_effects_asks_for_the_events_not_a_hidden_block(app):
    start(app)
    open_card(app, "2024-11-05")
    app.page.click('[data-bolum="nedensel-haber"]')
    app.page.click(BUTTON)
    text = copied(app)
    assert "Apple (AAPL)" in text and "borsayı" in text and "2024-11-05" not in text and "save_block_note" not in text


def test_request_of_a_question_is_the_question_on_the_screen(app):
    start(app)
    serve_questions(app)
    app.page.click('[data-bolum="nedensel-soru"]')
    app.page.click(BUTTON)
    text = copied(app)
    assert "ABD 10 yıllık faizi bir haftada belirgin artınca, Hisse, borsadan farkı aynı hafta ne yaptı?\nHisse: Apple (AAPL)\n" in text
    app.page.click("text=Faiz artınca emlak, borsaya göre")
    app.page.click(BUTTON)
    text = copied(app)
    assert "ABD 10 yıllık faizi bir haftada belirgin artınca, ABD emlak, borsadan farkı aynı hafta ne yaptı?" in text and "AAPL" not in text
    assert "measure_cause" in text and "bekleniyor" not in app.page.inner_text(PANEL)
    app.page.click('[data-bolum="nedensel-birlikte"]')
    assert app.page.is_hidden(PANEL)  # bölüm değişince eski soru kalmaz
    app.page.click(BUTTON)
    assert "ABD emlak hisseleri neyle oynuyor?" in (text := copied(app)) and "S&P 500" in text and "Bakır" not in text
    app.page.click('[data-bolum="nedensel-zincir"]')
    app.page.click(BUTTON)
    assert " → " in copied(app)


def test_note_appears_in_the_open_block_when_the_answer_comes(app):
    start(app)
    open_card(app, "2024-07-01")
    assert app.page.locator(f"{FILE} .nedensel-not").count() == 0
    app.page.click(BUTTON)
    copied(app)
    assert "Cevap bekleniyor" in app.page.inner_text(PANEL)
    app.notes = [NOTE]
    app.page.wait_for_selector(f"{FILE} .nedensel-not", timeout=12_000)
    note = app.page.inner_text(f"{FILE} .nedensel-not")
    assert "Şirketin başkanı <b>ayrıldı</b>." in note and "ABD faizi" in note
    links = app.page.locator(f"{FILE} .nedensel-not a").evaluate_all("nodes => nodes.map(n => [n.textContent, n.href, n.rel])")
    assert links == [["Chief leaves", "https://www.reuters.com/a", "noopener"], ["Apple 8-K", "https://www.sec.gov/b", "noopener"]]
    assert app.page.is_hidden(PANEL)
    assert app.problems == []


def test_waiting_goes_on_after_a_look_at_the_sector(app):
    start(app)
    asked = []
    app.page.route("**/api/causality/*/notes*", lambda route: (asked.append(route.request.url), route.fulfill(json=app.notes)))
    app.page.click(BUTTON)
    copied(app)
    copied(app)  # ikinci kopyalama ikinci bir bekleme başlatmaz
    app.page.keyboard.press("Escape")
    app.page.click("#nedensel-sektor")
    app.page.wait_for_selector("#nedensel-hisse")
    app.notes = [NOTE | {"day": "2024-12-03", "start": "2024-12-03", "end": "2024-12-03"}]
    app.page.wait_for_timeout(6_000)
    assert asked == [] and "Yapay zekânın notu" not in app.page.inner_text("#nedensel-yillar")  # hissenin notu sektörün blokuna yazılmaz
    app.page.click("#nedensel-hisse")
    app.page.wait_for_selector("#nedensel-sektor")
    app.page.wait_for_function("() => document.getElementById('nedensel-yillar').textContent.includes('Yapay zekânın notu')", timeout=8_000)
    assert len(asked) == 1


def test_note_of_another_block_does_not_move_the_open_one(app):
    start(app, notes=[NOTE])
    app.page.click(BUTTON)
    copied(app)
    open_card(app, "2024-07-01")
    app.page.click(BUTTON)
    app.page.wait_for_selector(f"{PANEL} button.birincil")
    app.page.evaluate("() => { document.querySelector('.nedensel-not').dataset.ayni = 'evet'; }")
    app.notes = [NOTE, NOTE | {"day": "2024-12-03", "start": "2024-12-03", "end": "2024-12-03"}]
    app.page.wait_for_function("() => document.getElementById('nedensel-yillar').textContent.includes('Yapay zekânın notu')", timeout=12_000)
    assert app.page.locator(".nedensel-not[data-ayni]").count() == 1 and app.page.is_visible(PANEL)


def test_changed_question_does_not_keep_the_old_request(app):
    start(app)
    serve_questions(app)
    app.page.click('[data-bolum="nedensel-soru"]')
    app.page.click(BUTTON)
    app.page.wait_for_selector(f"{PANEL} button.birincil")
    app.page.select_option('[data-parca="cause"]', "oil")
    assert app.page.is_hidden(PANEL)
    app.page.click(BUTTON)
    assert "Brent petrol" in copied(app)


def test_request_names_the_sector_before_its_blocks_arrive(app):
    start(app)
    waiting = []
    app.page.route("**/api/causality/AAPL?sector=true", lambda route: waiting.append(route))
    app.page.click("#nedensel-sektor")
    app.page.click(BUTTON)
    assert "sector: true" in copied(app)
    for route in waiting:
        route.fulfill(json=answer())


def test_unreadable_address_does_not_break_the_page(app):
    start(app, notes=[NOTE | {"day": "2024-12-03", "sources": [{"title": "Haber", "url": "https://a.com:99999/x"}]}])
    assert texts(app, f"{CARDS} p")[0].startswith("Yapay zekânın notu")
    assert app.problems == []


def test_kept_note_is_in_the_block_and_replaces_the_missing_source_on_the_card(app):
    start(app, notes=[NOTE, NOTE | {"day": "2024-12-03", "start": "2024-12-03", "end": "2024-12-03"}])
    assert texts(app, f"{CARDS} p")[0] == "Yapay zekânın notu · reuters.com"
    assert texts(app, f"{CARDS} p")[2] == "Resmî bildirim · SEC +1"  # programın bulduğu kaynak önce gelir
    open_card(app, "2024-07-01")
    assert app.page.locator(f"{FILE} .nedensel-not").count() == 1
    app.page.click("#nedensel-geri")
    open_card(app, "2024-11-05")
    assert app.page.locator(f"{FILE} .nedensel-not").count() == 0


def test_text_can_be_selected_when_the_clipboard_is_closed(app):
    start(app)
    app.page.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(new Error('izin yok')); }")
    app.page.click(BUTTON)
    app.page.click(f"{PANEL} button.birincil")
    app.page.wait_for_selector(f"{PANEL} .nedensel-bekliyor")
    assert "Panoya yazılamadı" in app.page.inner_text(PANEL)
    assert app.page.inner_text(PANEL).count("save_block_note") == 1


def test_escape_closes_the_panel_and_returns_to_the_button(app):
    start(app)
    app.page.click(BUTTON)
    app.page.wait_for_selector(f"{PANEL} button.birincil")
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden(PANEL) and app.page.get_attribute(BUTTON, "aria-expanded") == "false"
    assert app.page.evaluate("() => document.activeElement.id") == "nedensel-mcp"


def test_no_button_on_the_site(app):
    start(app)
    assert app.page.is_visible(BUTTON)
    app.page.evaluate("() => { document.documentElement.dataset.kip = 'web'; }")
    assert app.page.is_hidden(BUTTON)


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_panel_and_note_are_readable(app, theme):
    start(app, notes=[NOTE])
    set_theme(app, theme)
    show(app)
    open_card(app, "2024-07-01")
    app.page.click(BUTTON)
    copied(app)
    assert unreadable(app, "#nedensellik") == []


def test_panel_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    start(app)
    app.page.click(BUTTON)
    app.page.wait_for_selector(f"{PANEL} button.birincil")
    box = app.page.locator(PANEL).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    assert app.page.evaluate("() => document.documentElement.scrollWidth") == 390  # sekmeler bütün sayfayı yana kaydırmaz
    assert app.page.inner_text(BUTTON) == "MCP"
    assert app.page.locator(f"{PANEL} button.birincil").bounding_box()["height"] >= 44


@pytest.mark.parametrize("language", ["en", "de"])
def test_panel_in_other_languages(app, language):
    app.asked = serve(app, answer(notes=[NOTE | {"text": "Chief left.", "other": "Rates"}]))
    serve_similar(app, SIMILAR)
    link_ai(app)
    open_in(app, language)
    show(app)
    open_card(app, "2024-07-01")
    app.page.click(BUTTON)
    app.page.click(f"{PANEL} button.birincil")
    app.page.wait_for_selector(f"{PANEL} .nedensel-bekliyor")
    text = app.page.evaluate("() => navigator.clipboard.readText()")
    letters = TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ"
    assert not set(text.replace("Türk Hava Yolları", "")) & set(letters), text
    assert app.page.evaluate(LEFTOVER, letters) == []
