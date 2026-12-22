"""G-891: izleme listesi "Son" ve "Günlük" başlığına basınca sıralanır: azalan, artan, özgün sıra."""

import pytest

from test_listelerim import ROWS, row_symbols
from test_liste_siralama import open_list, saved_order

# Sembol → (son fiyat, dünkü kapanış); fiyatı None olan satırın verisi yok.
VALUES = [(10.0, 0.01), (30.0, -0.05), (None, None), (20.0, 0.03)]


@pytest.fixture
def listed(app):
    """Fiyatları bilinen liste: ilk dört sembol VALUES, gerisi 1,00 ve %0."""
    app.page.route("**/api/quotes*", lambda route: route.fulfill(json=[quote(symbol) for symbol in asked(route)]))
    order = []

    def asked(route):
        from urllib.parse import parse_qs, urlparse
        symbols = parse_qs(urlparse(route.request.url).query)["symbols"][0].split(",")
        order.extend(s for s in symbols if s not in order)
        return symbols

    def quote(symbol):
        index = order.index(symbol)
        close, change = VALUES[index] if index < len(VALUES) else (1.0, 0.0)
        return {"symbol": symbol, "date": "2026-12-21", "close": close, "change": change,
                "error": None if close else "veri yok"}

    app.open()
    app._wait("(s) => [...document.querySelectorAll(s)].every((li) => li.querySelector('.fiyat').textContent)",
              ROWS, 20_000, "Fiyatlar gelmedi")
    return app


def header(column):
    return f'.liste-baslik button[data-sirala="{column}"]'


@pytest.mark.parametrize("column, best, worst", [("degisim", [3, 0], 1), ("fiyat", [1, 3], None)])
def test_header_cycles_descending_ascending_original(listed, column, best, worst):
    app = listed
    original = row_symbols(app)
    app.page.click(header(column))
    down = row_symbols(app)
    assert down[:2] == [original[i] for i in best] and "▼" in app.page.inner_text(header(column))
    assert down[-1] == original[2]  # verisi olmayan sonda
    app.page.click(header(column))
    up = row_symbols(app)
    assert "▲" in app.page.inner_text(header(column))
    assert up[-1] == original[2] and up[-2] == original[best[0]]
    if worst is not None:
        assert up[0] == original[worst]
    app.page.click(header(column))
    assert row_symbols(app) == original
    assert app.page.inner_text(header(column)).strip() in ("Son", "Günlük")
    assert app.problems == []


def test_other_column_starts_over_and_other_list_resets(listed):
    app = listed
    original = row_symbols(app)
    app.page.click(header("degisim"))
    app.page.click(header("fiyat"))
    assert row_symbols(app)[0] == original[1]
    assert "▼" in app.page.inner_text(header("fiyat")) and "▼" not in app.page.inner_text(header("degisim"))
    open_list(app, "NASDAQ 100")
    assert app.page.locator(".liste-baslik button[data-yon]").count() == 0
    open_list(app, "BIST 30")
    assert row_symbols(app) == original


def test_sorting_does_not_touch_the_saved_manual_order(listed):
    app = listed
    app.page.locator(ROWS).nth(1).locator("button").first.focus()
    app.page.keyboard.press("Alt+ArrowUp")
    manual, saved = row_symbols(app), saved_order(app)
    app.page.click(header("degisim"))
    app.page.locator(ROWS).nth(1).locator("button").first.focus()
    app.page.keyboard.press("Alt+ArrowUp")  # sütuna göre sıralıyken satır taşınmaz
    assert app.page.locator(f'{ROWS}[draggable="true"]').count() == 0
    assert saved_order(app) == saved
    app.page.click(header("degisim"))
    app.page.click(header("degisim"))
    assert row_symbols(app) == manual
    assert app.page.locator(f'{ROWS}[draggable="true"]').count() == len(manual)


def test_headers_with_arrow_fit_their_columns(listed):
    app = listed
    for column in ("fiyat", "degisim"):
        app.page.click(header(column))
        fits = app.page.eval_on_selector(header(column), """(b) => { const r = document.createRange();
          r.selectNodeContents(b); const t = r.getBoundingClientRect(), c = b.parentElement.getBoundingClientRect();
          return t.left >= c.left && t.right <= c.right && b.getClientRects().length === 1; }""")
        assert fits, column
