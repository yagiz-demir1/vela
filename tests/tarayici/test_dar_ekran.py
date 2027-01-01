"""G-1480…G-1483: dar pencerede ve telefonda sütunlara ulaşılır, sayfa yana kaymaz, grafik ekranı üst üste binmez."""

import pytest
from sayfa import GUIDE_SEEN_SCRIPT, AppPage

STRATEGIES = ["Teyitli yavaş çıkış", "Ortalama kesişimi (20/50), oynaklık hedefli", "Dört ufuklu momentum oylaması"]
TARGETS = ["^NDX", "BIST100 (100 sembol)", "NASDAQ100 (101 sembol)"]
# (üst düğme, alt sayfalar)
PAGES = {"sayfa-piyasa-bakisi": ["piyasa", "gezgin", "isi-haritasi", "veri-sagligi"],
         "sayfa-tarama-sistemleri": ["tarayici", "faktor"],
         "sayfa-atolye": ["gecmis", "karma", "nedensellik", "arastirma", "parametre", "capraz"],
         "sayfa-haberler": ["olaylar", "takvim", "basliklar", "haber-arsivi"]}


def history_row(number):
    """Gerçek kayıtlar kadar geniş bir geçmiş satırı: uzun ad, uzun hedef, beş haneli getiri."""
    workshop = number % 3 == 0
    row = {"id": number + 1, "kind": "atolye" if workshop else "toplu", "created_at": "2026-12-20T14:05:00Z",
           "strategy": STRATEGIES[number % 3], "target": TARGETS[number % 3], "count": 1, "period": "gelistirme",
           "origin": None, "promising": True,
           "metrics": {"total_return": 129.71, "real_total_return": 61.2, "sharpe": 0.66, "trades": 1575},
           "benchmark": {"total_return": 74.46, "sharpe": 0.6}}
    return row | ({"candidate_id": 1000 + number, "session_id": 5} if workshop else {})


@pytest.fixture
def sized(browser, server):
    """Verilen genişlikte açılmış uygulama."""
    contexts = []

    def make(width, height=844, layout="klasik"):
        context = browser.new_context(viewport={"width": width, "height": height}, locale="tr-TR")
        context.add_init_script(f"localStorage.setItem('vela.yerlesim', '{layout}')")
        context.add_init_script(GUIDE_SEEN_SCRIPT)
        contexts.append(context)
        app = AppPage(context.new_page(), server.url)
        app.open()
        return app

    yield make
    for context in contexts:
        context.close()
    server.wait_idle()


def open_page(app, group, name):
    if not app.page.is_visible(f"#{group.replace('sayfa-', '').replace('-bakisi', '').replace('-sistemleri', '')}-sekmeleri"):
        app.page.click(f"#{group}")
    if name in ("arastirma", "parametre", "capraz") and not app.page.is_visible("#test-sekmeleri"):
        app.page.click("#sayfa-strateji-testi")  # G-2025: atölyenin içindeki ikinci şerit
    if app.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
        app.page.click(f"#sayfa-{name}")
    app.page.wait_for_selector(f"#{name}", state="visible")
    app.wait_for_entrance()


@pytest.mark.parametrize("width", [1440, 1280])
def test_history_columns_fit_without_sideways_scroll(sized, width):
    """G-1480: bütün sütunlar çerçevenin içinde; hiçbir sütun kaldırılmaz."""
    app = sized(width, 900)
    app.page.route("**/api/history*", lambda route: route.fulfill(json=[history_row(n) for n in range(9)]))
    open_page(app, "sayfa-atolye", "gecmis")
    app.page.wait_for_function("() => document.querySelectorAll('#gecmis-tablosu tbody tr[data-kayit]').length === 9")
    result = app.page.evaluate("""() => {
      const frame = document.querySelector('#gecmis .tablo-cercevesi');
      const edge = Math.min(frame.getBoundingClientRect().right, innerWidth);
      const heads = [...frame.querySelectorAll('thead th')].filter((e) => e.offsetParent);
      return { scroll: frame.scrollWidth - frame.clientWidth, headers: heads.length,
        outside: heads.filter((e) => e.getBoundingClientRect().right > edge + 1).map((e) => e.innerText) };
    }""")
    assert result == {"scroll": 0, "headers": 11, "outside": []}


@pytest.mark.parametrize("group", PAGES)
def test_phone_pages_do_not_scroll_sideways(sized, group):
    """G-1481: 390 pikselde sayfanın kendisi yana kaymaz; sığmayan sekmeler kendi şeridinde kayar."""
    app = sized(390)
    wide = {}
    for name in PAGES[group]:
        open_page(app, group, name)
        app.page.locator(f"#sayfa-{name}").scroll_into_view_if_needed()
        size = app.page.evaluate("() => document.documentElement.scrollWidth")
        if size > 390 or app.page.evaluate("() => scrollX") != 0:
            wide[name] = size
    assert wide == {}


@pytest.mark.parametrize("layout", ["klasik", "pano"])
def test_phone_chart_and_list_do_not_overlap(sized, layout):
    """G-1482: 390 pikselde grafik, strateji paneli ve sembol listesi alt alta; üçüne de dikey kaydırarak ulaşılır."""
    app = sized(390, layout=layout)
    result = app.page.evaluate("""() => {
      const box = (s) => document.querySelector(s).getBoundingClientRect();
      const chart = box('.grafik-alani'), panel = box('#alt-panel'), list = box('.izleme');
      const times = box('#zaman-dilimleri'), tabs = box('.alt-sekmeler'), run = box('#strateji-test-et');
      return { chartWide: chart.width >= 300, chartTall: chart.height >= 300, listWide: list.width >= 380,
        timesAboveChart: times.height > 0 && times.bottom <= chart.top + 1,
        panelBelowChart: panel.top >= chart.bottom - 1, listBelowPanel: list.top >= panel.bottom - 1,
        runInTabs: run.bottom <= tabs.bottom + 1 && run.right <= 391 && tabs.bottom <= panel.bottom + 1,
        sideways: document.documentElement.scrollWidth > 390 };
    }""")
    assert result == {"chartWide": True, "chartTall": True, "listWide": True, "timesAboveChart": True,
                      "panelBelowChart": True, "listBelowPanel": True, "runInTabs": True, "sideways": False}
    for selector in ("#strateji-test-et", ".sembol-listesi li:nth-child(5) button"):
        button = app.page.locator(selector).first
        button.scroll_into_view_if_needed()
        button.click(trial=True)  # başka öğe üstünü kapatmıyor


def test_phone_drawing_toolbar_stays_inside_the_chart(sized):
    """G-1482: seçili çizimin renk, kalınlık ve saydamlık düğmeleri dar grafikte kesilmez."""
    app = sized(390)
    outside = app.page.evaluate("""() => {
      const bar = document.querySelector('#cizim-stili'), chart = document.querySelector('.grafik-alani').getBoundingClientRect();
      bar.hidden = false;
      const edges = [...bar.querySelectorAll('button')].filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect());
      return edges.length ? edges.filter((r) => r.left < chart.left || r.right > chart.right || r.bottom > chart.bottom).length : -1;
    }""")
    assert outside == 0


def test_phone_layout_keeps_the_range_mark_of_similar_days(sized):
    """G-1482: Nedensellik'teki "orta" aralık işareti de `.orta` sınıfındadır; yerleşim kuralı onu silmez."""
    app = sized(390)
    display = app.page.evaluate("""() => {
      const mark = document.createElement('i');
      mark.className = 'orta';
      document.body.append(mark);
      return getComputedStyle(mark).display;
    }""")
    assert display != "contents"


@pytest.mark.parametrize("group", PAGES)
def test_narrow_tables_can_be_scrolled_to_every_column(sized, group):
    """G-1483: 768 pikselde tablosu sığmayan çerçeve kesmez, yana kayar."""
    app = sized(768, 900)
    cut = {}
    for name in PAGES[group]:
        open_page(app, group, name)
        found = app.page.evaluate("""() => [...document.querySelectorAll('.tablo-cercevesi')]
          .filter((e) => e.offsetParent && e.scrollWidth > e.clientWidth + 1
            && !['auto', 'scroll'].includes(getComputedStyle(e).overflowX))
          .map((e) => e.querySelector('table')?.id ?? '')""")
        if found:
            cut[name] = found
    assert cut == {}
