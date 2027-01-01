"""G-1675…G-1679: Genel bakış sayfası: özet kartları, günün en çok artan/düşenleri, grup sekmeleri, tek tarih."""

import os
from pathlib import Path

import pandas as pd

from vela.data import daily_series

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


def test_indexes_carry_their_country_flag(app):
    open_overview(app)
    # Her satırda bir bayrak var ve resmi gerçekten yüklenir (resimler tablodan sonra iner: beklenir).
    app.page.wait_for_function("""() => {
        const rows = [...document.querySelectorAll('#piyasa-gruplari table[data-grup="endeksler"] tbody tr')];
        return rows.length > 0 && rows.every((r) => r.querySelector('td.ad img.bayrak')?.naturalWidth > 0);
    }""")
    row = app.page.locator('tr[data-sembol="^N225"] img.bayrak')
    assert row.get_attribute("src").endswith("/jp.svg")
    assert app.page.locator('#piyasa-kartlar [data-sembol="^GDAXI"] img.bayrak').count() == 1
    assert app.page.locator('table[data-grup="doviz"] img.bayrak').count() == 0


def test_currency_buttons_filter_pairs_and_remember_the_choice(app):
    open_overview(app)
    app.page.click('#piyasa-grup-sekmeleri button[data-grup="doviz"]')
    visible = ("() => [...document.querySelectorAll('table[data-grup=\"doviz\"] tbody tr')]"
               ".filter(r => r.offsetParent).map(r => r.dataset.parite)")
    everything = app.page.evaluate(visible)
    app.page.click('.piyasa-para button[data-para="TRY"]')
    assert app.page.evaluate(visible) == [pair for pair in everything if "TRY" in pair.split("/")] != []
    app.page.click('.piyasa-para button[data-para="EUR"]')
    euro = app.page.evaluate(visible)
    assert euro == [pair for pair in everything if "EUR" in pair.split("/")] and "EUR/USD" in euro
    open_overview(app)
    assert app.page.evaluate(visible) == euro
    app.page.click('.piyasa-para button[data-para=""]')
    assert app.page.evaluate(visible) == everything
    assert app.problems == []


def test_official_series_row_names_its_source_and_opens_no_chart(app):
    folder = Path(os.environ["VELA_MAKRO_DIR"])
    daily_series.save("petrol_wti", pd.Series([90.0, 80.0], index=pd.DatetimeIndex(["2026-11-26", "2026-11-27"])), folder)
    open_overview(app)
    app.page.click('#piyasa-grup-sekmeleri button[data-grup="emtia"]')
    row = app.page.locator('tr[data-seri="seri:petrol_wti"]')
    assert "WTI petrol (spot)" in row.inner_text() and "EIA" in row.inner_text()
    assert "vadeli" not in app.page.inner_text('table[data-grup="emtia"]').lower()
    assert "Vadeli sözleşme fiyatı" in app.page.get_attribute('tr[data-sembol="GC=F"]', "title")
    row.click()
    assert app.page.is_visible("#piyasa")
    assert app.page.locator('#piyasa-dusen [data-sembol^="seri:"]').count() == 0
    assert app.problems == []
