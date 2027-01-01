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

COMPUTER_ONLY = ("arastirma", "parametre", "capraz", "karma")  # G-1485: telefonda yerinde yazı durur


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
    if name in ("parametre", "capraz") and app.page.evaluate("innerWidth <= 700"):
        return app.page.evaluate("(name) => import('/static/js/pages.js').then((m) => m.showPage(name))", name)
    if name in ("arastirma", "parametre", "capraz") and not app.page.is_visible("#test-sekmeleri"):
        app.page.click("#sayfa-strateji-testi")  # G-2025: atölyenin içindeki ikinci şerit
    if app.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
        app.page.click(f"#sayfa-{name}")
    on_computer = name in COMPUTER_ONLY and app.page.evaluate("innerWidth <= 700")
    app.page.wait_for_selector("#telefonda-yok" if on_computer else f"#{name}", state="visible")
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
        app.page.locator(".alt-baslik button[aria-pressed=true]:visible").last.scroll_into_view_if_needed()
        size = app.page.evaluate("() => document.documentElement.scrollWidth")
        if size > 390 or app.page.evaluate("() => scrollX") != 0:
            wide[name] = size
    assert wide == {}


@pytest.mark.parametrize("layout", ["klasik", "pano"])
def test_phone_chart_and_list_do_not_overlap(sized, layout):
    """G-1482: 390 pikselde grafik ve sembol listesi alt alta; listeye dikey kaydırarak ulaşılır."""
    app = sized(390, layout=layout)
    result = app.page.evaluate("""() => {
      const box = (s) => document.querySelector(s).getBoundingClientRect();
      const chart = box('.grafik-alani'), list = box('.izleme'), times = box('#zaman-dilimleri');
      return { chartWide: chart.width >= 300, chartTall: chart.height >= 300, listWide: list.width >= 380,
        timesAboveChart: times.height > 0 && times.bottom <= chart.top + 1,
        listBelowChart: list.top >= chart.bottom - 1,
        sideways: document.documentElement.scrollWidth > 390 };
    }""")
    assert result == {"chartWide": True, "chartTall": True, "listWide": True, "timesAboveChart": True,
                      "listBelowChart": True, "sideways": False}
    button = app.page.locator(".sembol-listesi li:nth-child(5) button").first
    button.scroll_into_view_if_needed()
    button.click(trial=True)  # başka öğe üstünü kapatmıyor


@pytest.mark.parametrize("layout", ["klasik", "pano"])
def test_phone_has_no_strategy_code_but_alarms_open(sized, layout):
    """G-1484: telefonda grafik ekranında kod bölümü yok; aynı paneldeki alarm sol çubuktan açılır. 701 pikselde kod durur."""
    app = sized(390, layout=layout)
    code, tabs = "#strateji-kodu", ".alt-sekmeler"
    assert app.page.is_hidden("#alt-panel") and app.page.is_hidden(code)
    app.page.click("#sekme-alarm")
    assert app.page.is_visible("#alarm-formu") and app.page.is_hidden(tabs) and app.page.is_hidden(code)
    app.page.wait_for_function("document.querySelector('#alt-panel').getAnimations().every((a) => a.playState === 'finished')")
    box = app.page.evaluate("""() => ['.grafik-alani', '#alt-panel', '.izleme']
      .map((s) => document.querySelector(s).getBoundingClientRect()).flatMap((r) => [r.top, r.bottom])""")
    assert box == sorted(box)  # grafik, alarm, liste alt alta
    app.page.click("#sekme-alarm")  # aynı düğme kapatır
    assert app.page.is_hidden("#alt-panel") and app.page.get_attribute("#sekme-alarm", "aria-pressed") == "false"
    app.page.click("#sekme-alarm")
    assert app.page.is_visible("#alarm-formu")
    app.page.set_viewport_size({"width": 701, "height": 844})
    app.page.click("#sekme-alarm")  # geniş ekranda düğme eskisi gibi: alarm açık kalır
    assert app.page.is_visible("#alarm-formu")
    app.page.click("#grafik-buyut")  # büyütülmüş grafikte panel gizli: düğme kapatmaz, alarmı gösterir
    assert app.page.is_hidden("#alt-panel")
    app.page.click("#sekme-alarm")
    assert app.page.is_visible("#alarm-formu")
    app.page.click("#sekme-kod")
    assert app.page.is_visible(code)


@pytest.mark.parametrize("name", COMPUTER_ONLY)
def test_strategy_test_and_mix_ask_for_a_computer_on_a_phone(sized, name):
    """G-1485: telefonda Strateji testi ve Strateji karması yerine yazı; 701 pikselde sayfa aynen durur."""
    app = sized(390)
    open_page(app, "sayfa-atolye", name)
    assert app.page.is_visible("#telefonda-yok")
    assert app.page.inner_text("#telefonda-yok") == "Bu bölüm için bilgisayara geçiniz."
    assert app.page.is_hidden(f"#{name}") and app.page.is_hidden("#test-sekmeleri")
    app.page.set_viewport_size({"width": 701, "height": 844})
    assert app.page.is_visible(f"#{name}") and app.page.is_hidden("#telefonda-yok")
    app.page.set_viewport_size({"width": 390, "height": 844})
    app.page.click("#sayfa-gecmis")
    assert app.page.is_visible("#gecmis") and app.page.is_hidden("#telefonda-yok")


@pytest.mark.parametrize("width, height", [(1912, 1000), (1280, 800), (390, 844)])
def test_causality_search_opens_in_the_middle(sized, width, height):
    """G-1485: Nedensellik'in arama penceresi sola yaslı değil, ekranın ortasında; arama satırı pencerenin içinde."""
    app = sized(width, height)
    open_page(app, "sayfa-atolye", "nedensellik")
    app.page.click("#nedensel-sembol-ara")
    window = app.page.locator("#nedensel-sembol-penceresi")
    window.wait_for(state="visible")
    app.page.wait_for_function("document.querySelector('#nedensel-sembol-penceresi').getAnimations().every((a) => a.playState === 'finished')")
    box, field = window.bounding_box(), app.page.locator("#nedensel-sembol-arama .arama").bounding_box()
    assert abs(box["x"] + box["width"] / 2 - width / 2) <= 1
    assert box["y"] + box["height"] <= height
    if height == 1000:
        assert abs(box["y"] + box["height"] / 2 - height / 2) <= 1
    assert box["x"] < field["x"] and field["x"] + field["width"] < box["x"] + box["width"]
    assert box["y"] < field["y"] < box["y"] + 20


def test_phone_hides_buttons_that_lead_to_pages_it_does_not_have(sized):
    """G-1484: editör telefonda olmadığı için "Kodu aç" ve "Editörde aç" düğmeleri de görünmez. G-2252: rapordaki "… gönder"
    düğmelerinin gittiği sayfalar da telefonda yok."""
    app = sized(390)
    shown = """() => ['ac', 'editorde-ac', 'gonder-test', 'gonder-parametre', 'gonder-capraz', 'sil'].filter((name) => {
      const button = document.createElement('button');
      button.className = 'dugme kucuk-dugme';
      button.dataset.islem = name;
      document.body.append(button);
      return getComputedStyle(button).display !== 'none';
    })"""
    assert app.page.evaluate(shown) == ["sil"]
    app.page.set_viewport_size({"width": 701, "height": 844})
    assert app.page.evaluate(shown) == ["ac", "editorde-ac", "gonder-test", "gonder-parametre", "gonder-capraz", "sil"]


def test_phone_has_no_way_into_the_indicator_editor(sized):
    """G-2240: telefonda gösterge menüsünde "Kendin yap" yok, göstergeler durur; 701 pikselde düğme yerindedir."""
    app = sized(390)
    app.page.click("#gostergeler")
    assert app.page.is_visible("#gosterge-ara") and app.page.is_visible("#gosterge-menusu [data-gosterge]")
    assert app.page.is_hidden("#gosterge-yaz")
    app.page.set_viewport_size({"width": 701, "height": 844})
    assert app.page.is_visible("#gosterge-yaz")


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
