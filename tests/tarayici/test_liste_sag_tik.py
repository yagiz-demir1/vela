"""G-1720, G-1721: kendi listemde sağ tık menüsü. G-1722: endeks listesinin başında endeksin kendisi."""

from test_listelerim import CHIPS, ROWS, create_list, row_symbols, selected_chip, server_lists

MENU = ".satir-menusu"
ADD = "#liste-ekle-kutusu"
HEAD = "#endeks-satiri li[data-endeks]"


def own_list(app, symbols):
    from vela.ui.watchlists import change_watchlist

    app.open()
    create_list(app, "Benim")
    change_watchlist("Benim", symbols, [])
    app.page.reload()
    app.wait_until_ready()


def right_click(app, symbol):
    app.page.click(f'{ROWS}[data-sembol="{symbol}"] > button:first-child', button="right")


def choose(app, text):
    app.page.click(f"{MENU} button:text-is('{text}')")


def wait_rows(app, expected):
    app._wait("""(want) => JSON.stringify([...document.querySelectorAll('#sembol-listesi li[data-sembol]')]
                   .map((li) => li.dataset.sembol)) === JSON.stringify(want)""", expected, 10_000, f"Satırlar {expected} olmadı")


def test_delete_from_menu(app):
    own_list(app, ["AKBNK.IS", "GARAN.IS"])
    right_click(app, "AKBNK.IS")
    assert app.page.locator(f"{MENU} button").all_inner_texts() == ["Üstüne sembol ekle", "Sembolü sil"]
    choose(app, "Sembolü sil")
    wait_rows(app, ["GARAN.IS"])
    assert server_lists(app)["Benim"] == ["GARAN.IS"]
    assert app.page.locator(MENU).count() == 0
    assert app.problems == []


def test_add_above_row_and_order_is_kept(app):
    own_list(app, ["AKBNK.IS", "GARAN.IS"])
    right_click(app, "GARAN.IS")
    choose(app, "Üstüne sembol ekle")
    app.page.fill(ADD, "thy")
    app.page.press(ADD, "Enter")  # ilk öneri
    wait_rows(app, ["AKBNK.IS", "THYAO.IS", "GARAN.IS"])
    assert app.page.locator(ADD).count() == 0
    assert "THYAO.IS" in server_lists(app)["Benim"]
    app.page.reload()
    app.wait_until_ready()
    wait_rows(app, ["AKBNK.IS", "THYAO.IS", "GARAN.IS"])

    right_click(app, "AKBNK.IS")  # listede olan sembol o satırın üstüne taşınır
    choose(app, "Üstüne sembol ekle")
    app.page.fill(ADD, "GARAN")
    app.page.locator(".liste-ekle [data-sembol='GARAN.IS']").click()
    wait_rows(app, ["GARAN.IS", "AKBNK.IS", "THYAO.IS"])
    assert app.problems == []


def test_add_while_sorted_by_column_returns_to_own_order(app):
    own_list(app, ["AKBNK.IS", "GARAN.IS"])
    app.page.click('.liste-baslik button[data-sirala="fiyat"]')
    right_click(app, "AKBNK.IS")
    choose(app, "Üstüne sembol ekle")
    app.page.fill(ADD, "THYAO")
    app.page.press(ADD, "Enter")
    wait_rows(app, ["THYAO.IS", "AKBNK.IS", "GARAN.IS"])
    assert app.page.locator(".sira-isareti").count() == 0


def test_escape_closes_menu_and_box(app):
    own_list(app, ["AKBNK.IS"])
    right_click(app, "AKBNK.IS")
    app.page.keyboard.press("Escape")
    assert app.page.locator(MENU).count() == 0
    right_click(app, "AKBNK.IS")
    app.page.click(".liste-baslik .bosluk")  # dışarı tıklama
    assert app.page.locator(MENU).count() == 0
    right_click(app, "AKBNK.IS")
    choose(app, "Üstüne sembol ekle")
    app.page.press(ADD, "Escape")
    app.page.wait_for_selector(ADD, state="detached")
    assert row_symbols(app) == ["AKBNK.IS"]
    assert app.problems == []


def test_menu_keys_stay_in_the_menu_and_tab_closes_it(app):
    own_list(app, ["AKBNK.IS"])
    app.page.evaluate("() => { window.sizan = []; document.addEventListener('keydown', (e) => window.sizan.push(e.key)); }")
    right_click(app, "AKBNK.IS")
    app.page.keyboard.press("Delete")
    app.page.keyboard.press("Escape")
    assert app.page.evaluate("() => window.sizan") == []
    right_click(app, "AKBNK.IS")
    app.page.keyboard.press("Tab")
    app.page.keyboard.press("Tab")
    assert app.page.locator(MENU).count() == 0
    assert app.problems == []


def test_ready_lists_have_no_menu(app):
    app.open()
    app.page.locator(ROWS).first.click(button="right")
    assert app.page.locator(MENU).count() == 0


def test_index_is_pinned_on_top_of_its_list(app):
    app.open()
    head = app.page.locator(HEAD)
    assert head.get_attribute("data-endeks") == "XU030.IS"
    app._wait("() => document.querySelector('#endeks-satiri .fiyat').textContent !== ''", None, 30_000, "Endeks fiyatı yok")
    members = row_symbols(app)
    assert len(members) == 30 and "XU030.IS" not in members
    app.page.click('.liste-baslik button[data-sirala="fiyat"]')
    assert head.get_attribute("data-endeks") == "XU030.IS"
    app.page.click(f"{HEAD} button")
    app.wait_for_legend("XU030.IS · ")
    assert selected_chip(app) == "BIST 30"
    assert app.page.get_attribute(f"{HEAD} button", "aria-current") == "true"
    # Sütunlar üyelerle aynı hizada.
    lefts = app.page.evaluate("""() => ['#endeks-satiri .fiyat', '#sembol-listesi .fiyat', '#endeks-satiri .degisim',
        '#sembol-listesi .degisim'].map((s) => document.querySelector(s).getBoundingClientRect().left)""")
    assert abs(lefts[0] - lefts[1]) < 1 and abs(lefts[2] - lefts[3]) < 1, lefts
    app.open_list("Emtia")
    assert app.page.locator(HEAD).count() == 0
    assert app.problems == []


def test_long_prices_fit_the_last_column(app):
    """G-1723: endeks fiyatı (DAX 24.340,00, Nikkei 51.234,56) "Son" sütununa sığar."""
    app.open()
    app.page.wait_for_selector(f"{HEAD} .fiyat")
    app._wait("() => document.querySelector('#endeks-satiri .fiyat').textContent !== ''", None, 30_000, "Fiyat yok")
    for selector in (f"{HEAD} .fiyat", f"{ROWS} .fiyat"):
        fits = app.page.eval_on_selector(selector, """(cell) => { cell.textContent = '124.000,00';
            return cell.scrollWidth <= cell.clientWidth; }""")
        assert fits, selector
