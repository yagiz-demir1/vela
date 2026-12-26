"""G-1675…G-1679: Genel bakış sayfası: özet kartları, günün en çok artan/düşenleri, grup sekmeleri, tek tarih."""

CARDS = ["XU100.IS", "^GDAXI", "^NDX", "^GSPC", "USDTRY=X", "GC=F", "BZ=F", "^TNX"]


def open_overview(app, width=None, height=None):
    if width:
        app.page.set_viewport_size({"width": width, "height": height})
    app.open()
    app.open_market("piyasa")
    app.page.wait_for_function("() => document.getElementById('piyasa-durum').dataset.durum === 'tamam'",
                               timeout=60_000)


def visible_groups(app):
    return app.page.eval_on_selector_all(
        "#piyasa-gruplari table", "ts => ts.filter(t => t.offsetParent).map(t => t.dataset.grup)")


def test_summary_cards_show_main_markets_and_open_the_chart(app):
    open_overview(app)
    cards = app.page.locator("#piyasa-kartlar button")
    assert [cards.nth(i).get_attribute("data-sembol") for i in range(cards.count())] == CARDS
    assert "DAX" in cards.nth(1).inner_text() and "%" in cards.nth(1).inner_text()
    cards.nth(1).click()
    app.page.wait_for_selector("#piyasa", state="hidden")
    assert "GDAXI" in app.page.evaluate("() => decodeURIComponent(location.hash)")


def test_movers_list_the_biggest_daily_changes_without_yields_and_vix(app):
    open_overview(app)
    changes = app.page.evaluate("""async () => {
        const groups = await Promise.all(['endeksler', 'doviz', 'emtia'].map(
            async (g) => (await (await fetch('/api/market-summary?group=' + g)).json()).rows));
        return groups.flat().filter((r) => !r.error && r.symbol !== '^VIX').sort((a, b) => b['1g'] - a['1g'])
            .map((r) => r.symbol);
    }""")
    symbols = "es => es.map(e => e.dataset.sembol)"
    assert app.page.eval_on_selector_all("#piyasa-artan button", symbols) == changes[:5]
    assert app.page.eval_on_selector_all("#piyasa-dusen button", symbols) == changes[::-1][:5]


def test_tabs_show_one_group_and_remember_the_choice(app):
    open_overview(app)
    assert visible_groups(app) == ["endeksler"]
    assert app.page.is_hidden("#piyasa-faizler")
    app.page.click('#piyasa-grup-sekmeleri button[data-grup="tahvil"]')
    assert visible_groups(app) == ["tahvil"]
    assert app.page.locator("#piyasa-faizler .faiz-karti").count() == 3
    assert app.page.is_visible("#piyasa-faizler")
    open_overview(app)
    assert visible_groups(app) == ["tahvil"]


def test_date_is_written_once_and_help_is_closed(app):
    open_overview(app)
    assert "27.11.2026" in app.page.inner_text("#piyasa-tarih")
    assert "27.11.2026" not in app.page.inner_text("#piyasa-gruplari")
    assert "Piyasa özeti" not in app.page.inner_text("#piyasa").title()
    assert app.page.is_hidden("#piyasa .piyasa-yardim ul")
    app.page.click("#piyasa .piyasa-yardim summary")
    assert "YBB" in app.page.inner_text("#piyasa .piyasa-yardim ul")


def test_narrow_window_scrolls_as_a_whole_and_keeps_all_columns(app):
    open_overview(app, 900, 700)
    wide = app.page.eval_on_selector("#piyasa-icerik", "e => e.scrollWidth - e.clientWidth")
    table = app.page.eval_on_selector('#piyasa-gruplari table[data-grup="endeksler"]',
                                      "t => t.offsetWidth - t.parentElement.clientWidth")
    assert wide <= 0 and table <= 0
    app.page.eval_on_selector("#piyasa-icerik", "e => e.scrollTo(0, e.scrollHeight)")
    assert app.page.eval_on_selector("#piyasa-tarih", "e => e.getBoundingClientRect().bottom") < 0
    assert app.problems == []
