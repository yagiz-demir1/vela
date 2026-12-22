"""G-890: izleme listesinin satırları sürüklenerek (ya da Alt+ok ile) sıralanır; sıra liste başına saklanır."""

import json

from test_listelerim import ROWS, row_symbols


def open_list(app, label):
    app.page.click(f'#liste-secimi button:text-is("{label}")')
    app._wait("(l) => document.querySelector('#liste-secimi button[aria-pressed=\"true\"]')?.innerText === l",
              label, 10_000, f"{label} seçilmedi")


def drag(app, source, target, below=False):
    box = app.page.locator(ROWS).nth(target).bounding_box()
    app.page.locator(ROWS).nth(source).drag_to(
        app.page.locator(ROWS).nth(target), target_position={"x": 40, "y": box["height"] - 3 if below else 3})


def saved_order(app):
    return json.loads(app.page.evaluate("() => localStorage.getItem('vela.listeSirasi')") or "{}")


def test_dragged_order_is_kept_per_list_after_reload(app):
    app.open()
    bist = row_symbols(app)
    open_list(app, "NASDAQ 100")
    before = row_symbols(app)
    drag(app, 2, 0)
    expected = [before[2], before[0], before[1], *before[3:]]
    assert row_symbols(app) == expected
    assert saved_order(app) == {"NASDAQ100": expected}
    app.page.reload()
    app.wait_until_ready()
    open_list(app, "NASDAQ 100")
    assert row_symbols(app) == expected
    open_list(app, "BIST 30")
    assert row_symbols(app) == bist  # başka liste etkilenmez
    assert app.problems == []


def test_row_can_be_dropped_below_another_row(app):
    app.open()
    before = row_symbols(app)
    drag(app, 0, 2, below=True)
    assert row_symbols(app)[:4] == [before[1], before[2], before[0], before[3]]
    assert app.page.locator("#sembol-listesi .birak-ust, #sembol-listesi .birak-alt, #sembol-listesi .suruklenen").count() == 0


def test_click_still_opens_the_symbol_and_drag_does_not(app):
    app.open()
    start = app.page.evaluate("() => location.hash")
    drag(app, 3, 1)
    assert app.page.evaluate("() => location.hash") == start
    symbol = row_symbols(app)[1]
    app.page.locator(ROWS).nth(1).locator("button").first.click()
    app._wait("(s) => decodeURIComponent(location.hash).startsWith(`#${s}/`)", symbol, 20_000, "Sembol açılmadı")
    app.wait_until_ready()
    assert app.problems == []


def test_alt_arrow_moves_the_focused_row(app):
    app.open()
    before = row_symbols(app)
    app.page.locator(ROWS).nth(1).locator("button").first.focus()
    app.page.keyboard.press("Alt+ArrowUp")
    assert row_symbols(app)[:2] == [before[1], before[0]]
    app.page.keyboard.press("Alt+ArrowDown")  # odak satırda kalır
    assert row_symbols(app) == before
