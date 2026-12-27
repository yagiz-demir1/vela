"""G-1970…G-1973: ikinci ana ekran yerleşimi "Pano" (Ayarlar → Arayüz). Varsayılan ekran değişmez."""

import json

import pytest

STRIP = ["XU100.IS", "^GSPC", "^NDX", "^GDAXI", "USDTRY=X", "GC=F", "BZ=F"]
CHOICE = "#ayarlar-yerlesim"
KEY = "vela.yerlesim"
LAYOUT = "() => document.documentElement.dataset.yerlesim"
# Ana ekranın her görünen düğmesi, kutusu ve bağlantısı (kimliği olanlar)
CONTROLS = """() => [...document.querySelectorAll('button[id], input[id], select[id], a[id]')]
  .filter((el) => el.getClientRects().length).map((el) => el.id).sort()"""


def box(app, selector: str) -> dict:
    return app.page.locator(selector).first.bounding_box()


def choose(app, value: str) -> None:
    app.page.click("#ayarlar")
    app.page.wait_for_selector(CHOICE, state="visible")
    app.page.select_option(CHOICE, value)
    app.page.click("#ayarlar-kapat")


def start_with(app, layout: str = "pano", size=(1920, 1032), address: str = "", **stored) -> None:
    app.page.set_viewport_size({"width": size[0], "height": size[1]})
    values = {KEY: layout, **stored}
    app.page.add_init_script(f"for (const [k, v] of Object.entries({json.dumps(values)})) "
                             "if (localStorage.getItem(k) === null) localStorage.setItem(k, v)")
    app.open(address)
    app.wait_for_entrance()


@pytest.fixture
def pano(app):
    start_with(app)
    return app


def wait_strip(app) -> None:
    app._wait("(n) => document.querySelectorAll('#piyasa-seridi button svg polyline').length === n", len(STRIP), 20_000,
              "Piyasa şeridi dolmadı")


# --- Ayar -------------------------------------------------------------------------------------------------------


def test_default_screen_stays_as_it_was(app):
    app.open()
    app.wait_for_entrance()
    assert app.page.evaluate(LAYOUT) == "klasik"
    assert app.page.is_hidden("#piyasa-seridi") and app.page.is_hidden("#grafik-ust")
    assert box(app, ".izleme")["x"] > box(app, "#grafik")["x"] > box(app, "#cizim-araclari")["x"]
    assert app.page.locator(".ust #zaman-dilimleri, .ust .sekmeler, .ust #gostergeler").count() == 3
    assert app.page.locator(".kod-araclari #hazir-stratejiler, .kod-araclari #kural-kurucu").count() == 2
    assert app.page.locator("#sembol-listesi svg").count() == 0
    assert app.page.inner_text("#yeni-liste") == "+ Yeni liste"
    assert "THYAO.IS" in app.legend() and "%" in app.legend()
    assert app.problems == []


def test_choice_applies_at_once_and_survives_reopening(app):
    app.open()
    choose(app, "pano")
    assert app.page.evaluate(LAYOUT) == "pano" and app.page.is_visible("#piyasa-seridi")
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate(LAYOUT) == "pano" and app.page.is_visible("#grafik-ust")
    app.page.click("#ayarlar")
    assert app.page.input_value(CHOICE) == "pano"
    assert app.problems == []


def test_unknown_stored_value_opens_the_default_screen(app):
    start_with(app, "baska")
    assert app.page.evaluate(LAYOUT) == "klasik" and app.page.is_hidden("#piyasa-seridi")
    assert app.problems == []


def test_switching_back_restores_the_default_screen_and_keeps_typed_code(app):
    app.open()
    order = """() => ['.ust', '.kod-araclari', '.alt-sekmeler', '#grafik-ust']
      .map((s) => [...document.querySelector(s).children].map((el) => el.id || el.className || el.tagName))"""
    before = app.page.evaluate(order), app.page.evaluate(CONTROLS)
    app.page.fill("#strateji-kodu", "# yarım kalan kod")
    choose(app, "pano")
    choose(app, "klasik")
    assert (app.page.evaluate(order), app.page.evaluate(CONTROLS)) == before
    assert app.page.input_value("#strateji-kodu") == "# yarım kalan kod"
    assert app.page.locator("#sembol-listesi svg").count() == 0 and app.page.inner_text("#yeni-liste") == "+ Yeni liste"
    assert app.problems == []


# --- Yerleşim ---------------------------------------------------------------------------------------------------


def test_every_control_of_the_default_screen_is_also_there(app):
    start_with(app, "klasik")
    default = set(app.page.evaluate(CONTROLS))
    choose(app, "pano")
    assert default - set(app.page.evaluate(CONTROLS)) == set()


def test_list_is_on_the_left_and_tools_on_the_right(pano):
    assert box(pano, ".izleme")["x"] < box(pano, "#grafik")["x"] < box(pano, "#cizim-araclari")["x"]
    pano.page.click("#cizgi-menusu-dugmesi")
    menu = box(pano, "#cizgi-menusu")
    assert menu["x"] + menu["width"] <= box(pano, "#cizim-araclari")["x"] + 1  # menü grafiğe doğru açılır
    assert pano.problems == []


def test_market_strip_shows_seven_markets_and_opens_them(pano):
    wait_strip(pano)
    rows = pano.page.locator("#piyasa-seridi button")
    assert rows.evaluate_all("els => els.map((el) => el.dataset.sembol)") == STRIP
    assert all("%" in text for text in rows.all_inner_texts())
    rows.nth(3).click()
    pano.wait_for_legend("^GDAXI")
    assert pano.page.inner_text("#sembol-ozeti b") == "GDAXI"
    assert pano.problems == []


def test_market_without_a_price_does_not_break_the_strip(app):
    app.page.route("**/api/quotes*", lambda route: route.fulfill(json=[
        {"symbol": s, "close": None, "change": None, "date": None, "error": "Veri yok."} for s in STRIP]))
    start_with(app)
    app._wait("() => document.querySelectorAll('#piyasa-seridi strong').length === 7"
              " && [...document.querySelectorAll('#piyasa-seridi strong')].every((el) => el.textContent === '–')",
              None, 10_000, "Fiyatsız piyasalar çizgiyle görünmedi")
    assert app.problems == []


def test_symbol_row_follows_the_chart(pano):
    pano.wait_for_legend("THYAO.IS")
    assert pano.page.inner_text("#sembol-ozeti b") == "THYAO"
    price = pano.page.inner_text("#sembol-ozeti strong")
    assert price and price in pano.page.text_content("#mum-bilgisi")
    pano.page.locator("#sembol-listesi li[data-sembol]:not([data-sembol='THYAO.IS']) button").first.click()
    pano.page.wait_for_function("(p) => { const s = document.querySelector('#sembol-ozeti strong');"
                                " return s && s.textContent !== p; }", arg=price)
    assert pano.page.inner_text("#sembol-ozeti b") != "THYAO"
    assert pano.problems == []


def test_legend_repeats_nothing_until_a_candle_is_pointed_at(pano):
    pano.wait_for_legend("THYAO.IS")
    assert "THYAO" not in pano.legend() and "%" not in pano.legend() and "Hacim" in pano.legend()
    area = box(pano, "#grafik")
    pano.page.mouse.move(area["x"] + area["width"] / 3, area["y"] + area["height"] / 3)
    pano.page.wait_for_function("() => document.querySelector('#mum-bilgisi').innerText.includes('%')")


def test_chart_controls_work_from_the_symbol_row(pano):
    pano.page.click("#grafik-ust #zaman-dilimleri button:text-is('1H')")
    pano.wait_for_legend(" · 1H")
    pano.page.mouse.move(5, 5)
    shade = "els => els.map((el) => getComputedStyle(el).backgroundColor)"
    plain, chosen = (pano.page.eval_on_selector_all(f"#zaman-dilimleri button:text-is('{t}')", shade) for t in ("1G", "1H"))
    assert plain != chosen  # seçili zaman dilimi görünür
    pano.page.click("#grafik-ust #sekme-finansallar")
    pano.page.wait_for_selector("#finansallar", state="visible")
    assert pano.page.is_visible("#sembol-ozeti") and pano.page.is_hidden("#finansal-baslik")  # ad bir kez yazar
    pano.page.click("#grafik-ust #sekme-grafik")
    pano.page.click("#grafik-ust #gostergeler")
    pano.page.wait_for_selector("#gosterge-menusu", state="visible")
    menu = box(pano, "#gosterge-menusu")
    assert menu["y"] + menu["height"] <= 1032
    assert pano.problems == []


# --- Liste ------------------------------------------------------------------------------------------------------


def test_list_rows_have_a_month_line_and_sorting_still_works(pano):
    pano._wait("() => document.querySelectorAll('#sembol-listesi li svg polyline').length > 5", None, 20_000,
               "Satırlarda çizgi yok")
    first = "() => document.querySelector('#sembol-listesi li[data-sembol]').dataset.sembol"
    pano._wait("() => [...document.querySelectorAll('#sembol-listesi li .fiyat')].every((el) => el.textContent)", None,
               30_000, "Fiyatlar gelmedi")
    pano.page.click('.liste-baslik button[data-sirala="degisim"]')
    best = pano.page.evaluate(first)
    pano.page.click('.liste-baslik button[data-sirala="degisim"]')
    assert pano.page.evaluate(first) != best
    assert pano.problems == []


def test_own_list_can_be_made_and_emptied(pano):
    assert pano.page.inner_text("#yeni-liste") == "+"
    pano.page.click("#yeni-liste")
    pano.page.fill("#yeni-liste-adi", "Pano listem")
    pano.page.press("#yeni-liste-adi", "Enter")
    pano.page.click("#listeye-ekle")
    pano.page.wait_for_selector("#sembol-listesi li[data-sembol='THYAO.IS'] .liste-cikar")
    row, remove = box(pano, "#sembol-listesi li button"), box(pano, "#sembol-listesi .liste-cikar")
    assert remove["x"] >= row["x"] + row["width"] - 1 and abs(remove["y"] - row["y"]) < row["height"]
    pano.page.click("#sembol-listesi .liste-cikar")
    pano.page.wait_for_selector("#sembol-listesi .liste-bos")
    assert pano.problems == []


# --- Strateji paneli --------------------------------------------------------------------------------------------


def test_result_column_appears_only_with_a_result(pano):
    from test_strateji_paneli import run_test
    assert pano.page.is_hidden(".ozet-kolonu")
    assert box(pano, "#strateji-kodu")["width"] > 1200
    run_test(pano)
    pano.page.click("#sekme-kod")
    assert pano.page.is_visible("#strateji-ozet .kartlar")
    tops = pano.page.eval_on_selector_all("#strateji-ozet .kartlar > .kart:not(.reel-satiri)",
                                          "els => els.map((el) => Math.round(el.getBoundingClientRect().top))")
    assert len(tops) == 6 and len(set(tops)) == 1  # altı sayı tek satırda
    assert pano.problems == []


@pytest.mark.parametrize("button, opened", [("#hazir-stratejiler", "#hazir-menusu"), ("#kural-kurucu", "dialog[open]")])
def test_ready_strategies_open_from_a_collapsed_panel_and_from_another_tab(app, button, opened):
    start_with(app, **{"vela.altPanelKucuk": "1"})
    app.page.click(button)
    app.page.wait_for_selector(opened, state="visible")
    assert app.page.is_visible("#strateji-kodu")
    app.page.keyboard.press("Escape")
    app.page.keyboard.press("Escape")
    app.page.click("#sekme-kayitli")
    app.page.click(button)
    app.page.wait_for_selector(opened, state="visible")
    assert app.page.is_visible("#strateji-kodu")
    assert app.problems == []


# --- Öbür görünümler ve pencereler ------------------------------------------------------------------------------


def test_other_pages_hide_the_pano_parts(pano):
    pano.page.click("#sayfa-haberler")
    pano.page.wait_for_selector("#haberler-sekmeleri", state="visible")
    assert pano.page.is_hidden("#piyasa-seridi") and pano.page.is_hidden("#grafik-ust") and pano.page.is_hidden("#sembol-arama")
    pano.page.click("#sayfa-anasayfa")
    assert pano.page.is_visible("#piyasa-seridi") and pano.page.is_visible("#grafik-ust")
    assert pano.problems == []


def test_maximized_chart_hides_the_strip_and_names_the_symbol(pano):
    pano.page.click("#grafik-buyut")
    assert pano.page.is_hidden("#piyasa-seridi") and pano.page.is_hidden(".izleme") and pano.page.is_hidden("#grafik-ust")
    assert "THYAO.IS" in pano.legend()  # sembol satırı gizliyken adı grafiğin üstünde yazar
    pano.page.keyboard.press("Escape")
    assert pano.page.is_visible("#piyasa-seridi")
    pano.page.click("#grafigi-gizle")
    assert pano.page.is_hidden("#grafik") and pano.page.is_hidden("#piyasa-seridi") and pano.page.is_visible("#strateji-kodu")


@pytest.mark.parametrize("width, height", [(1280, 720), (1024, 700), (2560, 1300)])
def test_nothing_is_cut_off_in_other_window_sizes(app, width, height):
    start_with(app, size=(width, height))
    app.page.wait_for_timeout(300)
    assert app.page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    for selector in ("#ayarlar", "#sembol-ara", "#gostergeler", "#zaman-dilimleri", "#strateji-test-et", "#paneli-kucult", "#cizim-gizle"):
        area = box(app, selector)
        assert area["x"] >= 0 and area["x"] + area["width"] <= width and area["y"] + area["height"] <= height, selector
    assert box(app, "#grafik")["height"] > 100
    assert app.problems == []


# --- Gözden geçirmede bulunanlar --------------------------------------------------------------------------------


def test_ready_strategies_button_also_closes_its_menu(pano):
    pano.page.click("#hazir-stratejiler")
    pano.page.wait_for_selector("#hazir-menusu", state="visible")
    pano.page.click("#hazir-stratejiler")
    pano.page.wait_for_selector("#hazir-menusu", state="hidden")


def test_strip_opens_the_chart_from_the_financials_tab(pano):
    pano.page.click("#sekme-finansallar")
    pano.page.click("#piyasa-seridi button >> nth=5")
    pano.wait_for_legend("GC=F")
    assert pano.page.is_visible("#grafik") and pano.page.is_hidden("#finansallar")


def test_maximized_chart_still_shows_the_last_change(pano):
    pano.wait_for_legend("THYAO.IS")
    pano.page.click("#grafik-buyut")
    pano.page.hover("#cizim-gizle")  # imleç grafiğin dışında
    pano.page.wait_for_selector("#mum-bilgisi[data-son]")
    assert pano.page.is_visible("#mum-bilgisi .degisim")


@pytest.mark.parametrize("language", ["tr", "de"])
@pytest.mark.parametrize("width", [1024, 1210, 1280, 1510])
def test_symbol_row_never_runs_under_the_tabs(app, width, language):
    start_with(app, size=(width, 800), address="#XU100.IS/1d", **{"vela.dil": language})
    app._wait("() => document.querySelector('#sembol-ozeti strong')", None, 10_000, "Fiyat gelmedi")
    last, tabs = box(app, "#sembol-ozeti > :last-child"), box(app, "#grafik-ust .sekmeler")
    assert last["x"] + last["width"] <= tabs["x"] or last["y"] + last["height"] <= tabs["y"]


def test_rows_asked_before_switching_get_their_lines(app):
    """Fiyatlar yüklenirken Pano'ya geçilir: yolda olan (çizgisiz) istek dönünce çizgiler yine gelir."""
    waiting = []
    app.page.route("**/api/quotes*", lambda route: route.continue_() if "spark" in route.request.url else waiting.append(route))
    app.open()
    app.page.wait_for_timeout(300)
    assert waiting
    choose(app, "pano")
    for route in list(waiting):
        route.continue_()
    app._wait("() => [...document.querySelectorAll('#sembol-listesi li')].slice(0, 9)"
              ".every((li) => li.querySelector('svg polyline'))", None, 20_000, "İlk satırlarda çizgi yok")


def test_strip_retries_soon_after_a_failed_request_and_says_why(app):
    app.page.clock.install()
    broken = {"on": True}
    names = "%5EGSPC%2C%5ENDX"  # yalnız şeridin isteği
    app.page.route("**/api/quotes*", lambda route: route.fulfill(status=503, json={"detail": "Sunucu meşgul."})
                   if broken["on"] and names in route.request.url else route.continue_())
    start_with(app)
    app._wait("() => document.querySelector('#piyasa-seridi strong').textContent === '–'", None, 10_000, "Çizgi yok")
    assert "Sunucu meşgul." in app.page.get_attribute("#piyasa-seridi button", "title")
    broken["on"] = False
    app.page.clock.run_for(20_000)
    wait_strip(app)


def test_strip_fills_when_a_hidden_window_is_shown(app):
    app.page.add_init_script("window.gizli = true; Object.defineProperty(document, 'hidden', { get: () => window.gizli });")
    start_with(app)
    assert app.page.locator("#piyasa-seridi svg").count() == 0
    app.page.evaluate("() => { window.gizli = false; document.dispatchEvent(new Event('visibilitychange')); }")
    wait_strip(app)
