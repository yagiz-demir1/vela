"""G-1850…1854: Strateji atölyesi sayfalarının ortak görünümü: ayarlar üstte satır satır, ince çizgi, sonuç tam genişlikte."""

import pytest
from test_gecmis_listeleri import BODY, record

ROW = f"{BODY} tr[data-kayit]"
KINDS = "#gecmis-turleri button"


@pytest.fixture
def history(app):
    rows = [record(21, "Kırılım", 30.0, day=23, kind="tek"), record(22, "Kırılım", 12.0, day=23, kind="capraz"),
            record(23, "Yavaş çıkış", 84.6, day=22), record(24, "Zayıf deneme", 0.1, day=21, promising=False),
            record(25, "Dip alımı", 9.0, day=20, kind="tek") | {"period": "final"}]
    app.page.route("**/api/history", lambda route: route.fulfill(json=rows))
    app.open()
    app.open_workshop("gecmis")
    app.page.wait_for_selector(ROW)
    return app


def shown(app):
    return [int(key.split("-")[-1]) for key in app.page.eval_on_selector_all(ROW, "rows => rows.map(r => r.dataset.kayit)")]


def test_history_filters_by_kind_with_counts(history):
    page = history.page
    assert [text.split() for text in page.locator(KINDS).all_inner_texts()] == [
        ["Tek", "sembol", "2"], ["Çapraz", "test", "1"], ["Atölye", "1"]]
    page.click(f"{KINDS}[data-tur=tek]")
    assert shown(history) == [21, 25]
    page.click(f"{KINDS}[data-tur=atolye]")  # birden çok tür birlikte seçilir
    assert shown(history) == [21, 23, 25]
    page.check("#gecmis-zayiflar")
    assert shown(history) == [21, 23, 24, 25]
    assert page.inner_text(f"{KINDS}[data-tur=atolye] .sayi") == "2"
    page.click(f"{KINDS}[data-tur=tek]")
    page.click(f"{KINDS}[data-tur=atolye]")
    assert len(shown(history)) == 5
    assert history.problems == []


def test_kind_filter_drops_the_selection_of_hidden_records(history):
    history.page.locator(f"{ROW} input").nth(0).check()
    history.page.locator(f"{ROW} input").nth(1).check()
    history.page.click(f"{KINDS}[data-tur=tek]")
    assert "(2)" not in history.page.inner_text("#gecmis-karsilastir")
    assert history.page.is_disabled("#gecmis-karsilastir")


def test_history_is_grouped_by_day_until_a_column_sorts_it(history):
    days = history.page.locator(f"{BODY} tr.gun-satiri")
    assert days.count() == 3 and "23" in days.nth(0).inner_text() and "Aralık" in days.nth(0).inner_text()
    assert "." not in history.page.locator(f"{ROW} .tarih").first.inner_text()  # günü başlıkta: satırda yalnız saat
    history.page.click("#gecmis-tablosu th[data-sirala=getiri]")
    assert days.count() == 0
    assert "." in history.page.locator(f"{ROW} .tarih").first.inner_text()


def test_kind_is_a_dot_and_final_records_are_marked(history):
    first, last = history.page.locator(ROW).first, history.page.locator(ROW).last
    assert first.locator(".tur-noktasi").get_attribute("title") == "Tek sembol"
    colors = history.page.eval_on_selector_all(f"{ROW} .tur-noktasi", "dots => dots.map(d => getComputedStyle(d).backgroundColor)")
    assert len(set(colors[:3])) == 3
    assert "final" in last.inner_text() and "final" not in first.inner_text()


def test_history_has_no_page_title_or_explanation_line(history):
    assert history.page.locator("#gecmis .kucuk-baslik").count() == 0
    assert history.page.inner_text("#gecmis-durum") == ""


@pytest.mark.parametrize("width", [1440, 1000, 390])
def test_history_page_never_scrolls_sideways(history, width):
    history.page.set_viewport_size({"width": width, "height": 850})
    history.page.click(f"{ROW} .satir-adi")
    history.page.wait_for_selector("#gecmis .gecmis-ozeti")
    wide = history.page.evaluate("() => { const s = document.getElementById('gecmis'); return s.scrollWidth - s.clientWidth; }")
    assert wide <= 0
    box = history.page.locator("#gecmis .gecmis-ozeti").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
