"""G-1460: Sortino, kâr faktörü ve ortalama en kötü / en iyi nokta tablolarda; dar pencerede tablo yana kayar, satırın
adı yerinde kalır."""

import pytest

from vela.config import HOLDOUT_START

from test_portfoy_testi import ROWS as SLEEVES, open_tab, run as run_mix
from test_strateji_karsilastirma import run_compare
from test_strateji_paneli import BATCH_ROWS, run_batch, run_test

LABELS = ("Sortino", "Kâr faktörü", "Ort. en kötü / en iyi")
NARROW = {"width": 1000, "height": 760}


def named_cells(app, table, row):
    """Satırın hücreleri, sütun adıyla."""
    heads = app.page.locator(f"{table} thead th").all_text_contents()
    return dict(zip(heads, app.page.locator(row).first.locator("td").all_text_contents(), strict=True))


def check_scrolling(app, table):
    """Tablo sona kaydırılınca son sütun görünür, ilk sütun kutunun solunda kalır; sayfa yana taşmaz."""
    box = app.page.evaluate("""(id) => {
        const table = document.querySelector(id);
        let frame = table.parentElement;
        while (!['auto', 'scroll'].includes(getComputedStyle(frame).overflowX)) frame = frame.parentElement;
        frame.scrollLeft = 1e6;
        const area = frame.getBoundingClientRect();
        const cells = [...table.tBodies[0].rows[0].cells].map((cell) => cell.getBoundingClientRect());
        return { scrolled: frame.scrollLeft, left: area.left, right: area.right, first: cells[0].left,
          last: cells.at(-1).right, page: document.documentElement.scrollWidth - innerWidth };
    }""", table)
    assert box["last"] <= box["right"] + 1 and box["page"] <= 0, box
    assert box["left"] - 1 <= box["first"] <= box["left"] + 20, box
    return box["scrolled"]


def test_batch_row_shows_the_numbers_of_the_single_test(app, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", HOLDOUT_START)  # uygulamadaki sabit sınır; kayan sınırda dönemler bir gün oynar
    app.open()
    run_batch(app)
    row = app.page.locator(BATCH_ROWS).first
    symbol = row.get_attribute("data-sembol")
    cells = named_cells(app, "#toplu-tablosu", BATCH_ROWS)
    assert "Portföy Sortino" in app.page.inner_text("#toplu-ozet") and "Portföy kâr faktörü" in app.page.inner_text("#toplu-ozet")
    assert "MAE" in app.page.get_attribute("#toplu-tablosu th[data-olcu=en-kotu-iyi]", "title")
    app.page.set_viewport_size(NARROW)
    assert check_scrolling(app, "#toplu-tablosu") > 0
    covered = app.page.evaluate("""() => {
        const table = document.querySelector('#toplu-tablosu');
        let frame = table.parentElement;
        while (!['auto', 'scroll'].includes(getComputedStyle(frame).overflowY)) frame = frame.parentElement;
        frame.scrollTop = 45;
        const head = table.tHead.rows[0].cells[0];
        const box = head.getBoundingClientRect();
        const found = [2, box.height - 2].map((y) => document.elementFromPoint(box.left + 12, box.top + y));
        const answer = { moved: frame.scrollTop, onTop: found.every((node) => node === head) };
        frame.scrollTop = 0;
        return answer;
    }""")
    assert covered["moved"] > 0 and covered["onTop"]  # başlığın üstüne satır binmez
    row.click()
    app.wait_for_legend(symbol + " · ")
    run_test(app)
    single = dict(app.page.eval_on_selector_all(
        "#strateji-metrikler tbody tr", "rows => rows.map(r => [r.children[0].textContent, r.children[1].textContent])"))
    for label in LABELS:
        assert cells[label] == single[label] != "–"
    assert app.problems == []


def test_mix_shows_the_measures(app):
    open_tab(app)
    for index in range(2):
        app.page.locator(SLEEVES).nth(index).locator(".portfoy-hedef").select_option("Emtia")
    run_mix(app)
    cells = named_cells(app, "#portfoy-tablosu", "#portfoy-tablosu tbody tr")
    total = named_cells(app, "#portfoy-tablosu", "#portfoy-tablosu tr.portfoy-toplam")
    assert "–" not in [part[label] for part in (cells, total) for label in LABELS[:2]]
    assert "Karma Sortino" in app.page.inner_text("#portfoy-ozet")
    app.page.set_viewport_size(NARROW)
    check_scrolling(app, "#portfoy-tablosu")
    assert app.problems == []


def test_comparison_in_a_narrow_window_scrolls_to_the_last_column(app):
    app.open()
    run_compare(app)
    cells = named_cells(app, "#strateji-metrikler", "#strateji-metrikler tr.karsilastirma-strateji")
    assert "–" not in [cells[label] for label in LABELS]
    app.page.set_viewport_size(NARROW)
    assert check_scrolling(app, "#strateji-metrikler") > 0
    names = app.page.eval_on_selector_all("#strateji-metrikler tr.karsilastirma-strateji td:first-child",
                                          "cells => cells.map(c => [c.title, c.textContent])")
    assert names and all(title == text for title, text in names)  # kısalan ad ve parametreler ipucunda tam
    assert app.problems == []


@pytest.mark.parametrize("measured", [True, False])
def test_history_comparison_shows_the_measures_and_leaves_old_records_empty(app, measured):
    app.open()
    run_test(app)
    run_test(app)
    if not measured:  # ölçülerden önceki kayıt: sunucu alanları boş verir
        def old(route):
            rows = route.fetch().json()
            for row in rows:
                row.update(dict.fromkeys(("sortino", "bench_sortino", "profit_factor", "hit_rate", "avg_worst", "avg_best")))
            route.fulfill(json=rows)
        app.page.route("**/api/history/compare", old)
    app.open_workshop("gecmis")
    boxes = app.page.locator("#gecmis-tablosu tbody input[type=checkbox]")
    boxes.nth(1).wait_for()
    boxes.nth(0).check()
    boxes.nth(1).check()
    app.page.click("#gecmis-karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablosu")
    cells = dict(app.page.eval_on_selector_all("#karsilastirma-tablosu tbody tr",  # G-1850: ölçüler satır, kayıtlar sütun
                                               "rows => rows.map(r => [r.cells[0].textContent, r.cells[1].textContent])"))
    assert all((cells[label] == "–") is not measured for label in LABELS)
    app.page.set_viewport_size(NARROW)
    check_scrolling(app, "#karsilastirma-tablosu")
    assert app.problems == []
