"""G-895: üst şeritte hangi listelerin durduğunu ve sırasını kullanıcı seçer; gerisi "Daha fazla" menüsünde."""

import json

DEFAULT = ["NASDAQ 100", "S&P 500", "DAX 40", "FTSE 100", "Emtia", "Tahvil"]
STRIP = "#liste-secimi button[data-liste]"
MORE = "#liste-daha-fazla"
MENU = "#liste-menusu"


def strip(app) -> list[str]:
    return app.page.eval_on_selector_all(STRIP, "(buttons) => buttons.map((b) => b.innerText)")


def saved(app):
    return json.loads(app.page.evaluate("() => localStorage.getItem('vela.listeSekmeleri')") or "null")


def edit(app) -> None:
    app.page.click(MORE)
    app.page.click("#listeleri-duzenle")


def toggle(app, label: str) -> None:
    app.page.click(f'{MENU} label:has-text("{label}") input')


def test_first_start_shows_the_six_default_lists_in_order(app):
    app.open()
    assert strip(app) == DEFAULT
    assert app.page.inner_text(MORE) == "BIST 30"  # açık liste üstte değil: adı "Daha fazla" düğmesinde görünür
    assert app.page.get_attribute(MORE, "aria-pressed") == "true"
    app.page.click('#liste-secimi button:text-is("Emtia")')
    assert app.page.inner_text(MORE) == "⋯" and app.page.get_attribute(MORE, "aria-pressed") is None
    assert app.problems == []


def test_other_lists_open_from_the_menu(app):
    app.open()
    assert app.page.is_hidden(MENU)
    app.page.click(MORE)
    others = app.page.eval_on_selector_all(f"{MENU} button[data-liste]", "(buttons) => buttons.map((b) => b.innerText)")
    assert {"BIST 30", "BIST 100", "MDAX", "Döviz", "Endeksler", "Vadeli"} <= set(others)
    assert not set(others) & set(DEFAULT)
    app.page.click(f'{MENU} button:text-is("Döviz")')
    assert app.page.is_hidden(MENU)
    assert app.page.inner_text('#liste-secimi button[aria-pressed="true"]') == "Döviz"
    app.page.wait_for_selector('#sembol-listesi li[data-sembol="EURUSD=X"]')
    app.page.click(MORE)
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden(MENU)
    assert app.problems == []


def test_checking_and_unchecking_changes_the_strip_and_is_remembered(app):
    app.open()
    edit(app)
    toggle(app, "BIST 100")
    toggle(app, "Tahvil")
    wanted = ["NASDAQ 100", "S&P 500", "DAX 40", "FTSE 100", "Emtia", "BIST 100"]
    assert strip(app) == wanted
    assert saved(app) == ["NASDAQ100", "SP500", "DAX40", "FTSE100", "emtia", "BIST100"]
    app.page.reload()
    app.wait_until_ready()
    assert strip(app) == wanted
    assert app.problems == []


def test_order_changes_by_dragging_and_with_the_keyboard(app):
    app.open()
    edit(app)
    row = MENU + ' label[data-liste="{}"]'
    app.page.drag_and_drop(row.format("tahvil"), row.format("NASDAQ100"), target_position={"x": 30, "y": 3})
    assert strip(app) == ["Tahvil", "NASDAQ 100", "S&P 500", "DAX 40", "FTSE 100", "Emtia"]
    app.page.focus(row.format("tahvil") + " input")
    app.page.keyboard.press("Alt+ArrowDown")
    assert strip(app)[:2] == ["NASDAQ 100", "Tahvil"]
    app.page.reload()
    app.wait_until_ready()
    assert strip(app)[:2] == ["NASDAQ 100", "Tahvil"]
    assert app.problems == []


def test_unchecking_the_open_list_keeps_it_visible(app):
    app.open()
    app.page.click('#liste-secimi button:text-is("Emtia")')
    edit(app)
    toggle(app, "Emtia")
    assert "Emtia" not in strip(app)
    assert app.page.inner_text(MORE) == "Emtia" and app.page.get_attribute(MORE, "aria-pressed") == "true"
    assert app.page.locator('#sembol-listesi li[data-sembol="GC=F"]').count() == 1


def test_own_list_joins_the_strip_and_can_be_moved_to_the_menu(app):
    app.open()
    edit(app)
    toggle(app, "Tahvil")  # seçim kayıtlıyken de yeni liste üste eklenir
    app.page.keyboard.press("Escape")
    app.page.click("#yeni-liste")
    app.page.fill("#yeni-liste-adi", "Benim")
    app.page.press("#yeni-liste-adi", "Enter")
    app._wait("() => document.querySelector('#liste-secimi button[aria-pressed=\"true\"]')?.innerText === 'Benim'",
              None, 10_000, "Yeni liste seçilmedi")
    assert strip(app)[-1] == "Benim" and saved(app)[-1] == "kullanici:Benim"
    app.page.click('#liste-secimi button:text-is("Emtia")')
    edit(app)
    toggle(app, "Benim")
    assert "Benim" not in strip(app)
    app.page.keyboard.press("Escape")
    app.page.click(MORE)
    assert app.page.is_visible(f'{MENU} button:text-is("Benim")')
    assert app.problems == []


def test_menu_stays_inside_the_window(app):
    app.page.set_viewport_size({"width": 1100, "height": 620})
    app.open()
    edit(app)
    box = app.page.locator(MENU).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 1100 and box["y"] + box["height"] <= 620, box
