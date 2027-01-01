"""G-1840…G-1842: "Sembol ara"ya basınca açılan bölümlü pencere."""

import csv

import pytest
from vela.web.app import STATIC_DIR

WINDOW = "#sembol-penceresi"
ROWS = f"{WINDOW} .sp-satir"


def open_window(app):
    app.open()
    app.page.click("#sembol-ara")
    app.page.wait_for_selector(WINDOW, state="visible")
    app.wait_for_entrance()  # açılış animasyonu sürerken ölçülen yerler kayar


def headings(app):
    return app.page.locator(f"{WINDOW} .gm-liste .menu-grup-basligi").all_inner_texts()


def selected(app):
    return app.page.locator(f'{WINDOW} .sp-satir[aria-selected="true"]').get_attribute("data-sembol")


def test_window_is_divided_into_sections(app):
    open_window(app)
    names = app.page.locator(f"{WINDOW} .gm-ad").all_inner_texts()
    assert names == ["Hisseler", "Endeksler", "Emtia", "Döviz", "Faiz", "Kripto", "Fonlar"]
    assert headings(app)[0] == "BIST 30"
    app.page.click(f'{WINDOW} [data-pazar="Almanya"]')
    assert headings(app)[:2] == ["DAX 40", "MDAX"]
    app.page.click(f'{WINDOW} [data-bolum="emtia"]')
    assert app.page.locator(f'{ROWS}[data-sembol="GC=F"] .sp-ad').inner_text() == "Altın"
    assert not app.page.is_visible(f"{WINDOW} .sp-pazar")
    app.page.click(f'{WINDOW} [data-bolum="tahvil"]')
    app.page.click(f'{ROWS}[data-sembol="^TNX"]')
    app.wait_for_legend("^TNX")
    assert not app.page.is_visible(WINDOW)
    assert app.problems == []


def test_typing_searches_every_section_and_enter_opens_the_best(app):
    open_window(app)
    app.page.keyboard.type("altın")
    assert selected(app) == "GC=F"
    assert {"Emtia", "Hisseler", "Fonlar"} <= set(headings(app))
    app.page.click(f'{WINDOW} [data-bolum="fon"]')
    assert headings(app) == ["Fonlar"]
    app.page.keyboard.press("Enter")  # odak kutuda kaldı
    app.wait_for_legend("GDX")  # eşitlikte dosya sırası
    assert app.problems == []


def test_keyboard_moves_in_the_grid_and_escape_closes(app):
    open_window(app)
    app.page.keyboard.press("ArrowDown")
    first = selected(app)
    app.page.keyboard.press("ArrowRight")
    second = selected(app)
    app.page.keyboard.press("ArrowDown")
    below = selected(app)
    boxes = [app.page.locator(f'{ROWS}[data-sembol="{symbol}"]').bounding_box() for symbol in (first, second, below)]
    assert boxes[0]["y"] == boxes[1]["y"] < boxes[2]["y"] and boxes[1]["x"] == boxes[2]["x"]
    app.page.keyboard.press("Escape")
    assert not app.page.is_visible(WINDOW)


def test_window_closes_outside_and_other_buttons_do_not_move(app):
    app.open()
    place = app.page.locator("#gostergeler").bounding_box()
    app.page.click("#sembol-ara")
    assert app.page.locator("#gostergeler").bounding_box() == place
    app.page.mouse.click(1300, 860)
    assert not app.page.is_visible(WINDOW)
    app.page.click("#sembol-ara")
    app.page.click("#sayfa-piyasa-bakisi", force=True)
    assert not app.page.is_visible(WINDOW)


@pytest.mark.parametrize("width", [1440, 800, 420])
def test_window_fits_the_screen(app, width):
    app.page.set_viewport_size({"width": width, "height": 700})
    open_window(app)
    box, search = (app.page.locator(s).bounding_box() for s in (WINDOW, "#sembol-arama .arama"))
    assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= 700
    assert box["x"] < search["x"] and search["x"] + search["width"] < box["x"] + box["width"]
    assert box["y"] < search["y"] < box["y"] + 57


def test_english_window_finds_both_names(app):
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    open_window(app)
    assert app.page.locator(f"{WINDOW} .gm-ad").all_inner_texts()[4] == "Rates"
    for text in ("gold", "altın"):
        app.page.fill("#sembol-ara", text)
        assert selected(app) == "GC=F"
    assert app.page.locator(f'{ROWS}[data-sembol="GC=F"] .sp-ad').inner_text() == "Gold"


def test_every_currency_has_a_flag():
    script = (STATIC_DIR / "js" / "symbol-groups.js").read_text(encoding="utf-8")
    flags = {path.stem for path in (STATIC_DIR / "vendor" / "bayrak").glob("*.svg")}
    with open("veri/semboller.csv", encoding="utf-8") as file:
        codes = {code for row in csv.DictReader(file) if row["asset_class"] == "doviz" for code in row["name"].split("/")}
    listed = dict(part.strip().split(": ") for part in
                  script.split("COUNTRY_OF_CURRENCY = {")[1].split("}")[0].replace("\n", " ").split(",") if part.strip())
    assert codes <= set(listed)
    assert {listed[code].strip("'") for code in codes} <= flags


def test_misspelled_text_is_suggested_but_not_opened_by_enter(app):
    open_window(app)
    before = app.page.evaluate("() => location.hash")
    app.page.keyboard.type("garnati")
    assert app.page.locator(ROWS).first.get_attribute("data-sembol") == "GARAN.IS"
    app.page.keyboard.press("Enter")
    assert "bulunamadı" in app.status()
    assert app.page.evaluate("() => location.hash") == before
    app.page.keyboard.press("ArrowDown")
    app.page.keyboard.press("Enter")
    app.wait_for_legend("GARAN.IS")


def test_text_left_in_the_closed_window_still_opens_with_enter(app):
    open_window(app)
    app.page.keyboard.type("garan")
    app.page.mouse.click(1000, 890)  # sayfanın altındaki boş satır
    assert not app.page.is_visible(WINDOW)
    app.page.press("#sembol-ara", "Enter")
    app.wait_for_legend("GARAN.IS")


def test_focus_never_gets_stuck_in_the_window(app):
    open_window(app)
    app.page.keyboard.type("apple")
    app.page.locator(f'{WINDOW} [data-bolum="doviz"]').click(force=True)  # sonucu olmayan bölüm
    assert app.page.evaluate("() => document.activeElement.id") == "sembol-ara"
    assert selected(app) == "AAPL"
    app.page.keyboard.press("Tab")
    assert not app.page.is_visible(WINDOW)


def test_browser_back_shortcut_is_not_taken_by_the_window(app):
    open_window(app)
    app.page.keyboard.press("ArrowDown")
    chosen = selected(app)
    taken = app.page.evaluate("""() => !document.getElementById('sembol-ara').dispatchEvent(
        new KeyboardEvent('keydown', { key: 'ArrowLeft', altKey: true, bubbles: true, cancelable: true }))""")
    assert not taken and selected(app) == chosen


@pytest.mark.parametrize("language", ["tr", "en", "de"])
def test_ready_wait_knows_the_page_language(app, language):
    """Yavaş açılan sayfada bekleyiş dilden bağımsızdır: ilk tıklama pencereyi açar."""
    app.page.add_init_script(f"localStorage.setItem('vela.dil', '{language}')")
    app.page.add_init_script(
        "const send = window.fetch.bind(window); window.fetch = async (input, init) => {"
        " if (String(input?.url ?? input).includes('/api/symbols')) await new Promise((r) => setTimeout(r, 1500));"
        " return send(input, init); };")
    app.open()
    app.page.click("#sembol-ara")
    app.page.wait_for_selector(WINDOW, state="visible", timeout=5_000)
