"""Faktör testi sekmesi (G-390): listenin hisseleri finansal orana göre sıralanır, en iyi / en kötü N hisse test edilir."""

from test_dil import open_in, turkish_leftovers


def open_tab(app, tab="portfoy"):
    app.open()
    app.open_market("faktor")  # G-930: Tarama sistemleri altında, Tarayıcı'nın sağında
    app.page.click(f'[data-faktor-sekme="{tab}"]')
    app.page.wait_for_function("() => document.querySelectorAll('#faktor-oran option').length >= 9")


def direction(app):
    return app.page.get_attribute('#faktor-yon [aria-pressed="true"]', "data-yon")


def set_dates(app, start, end):
    """Tarih kayan satırdadır (G-1993)."""
    if not app.page.is_visible("#faktor-baslangic"):
        app.page.click('#faktor-ayar [data-panel="tarih"]')
    app.page.fill("#faktor-baslangic", start)
    app.page.fill("#faktor-bitis", end)


def run(app, expect="tamam"):
    app.page.click("#faktor-test-et")
    app._wait("(state) => document.getElementById('faktor-durum').dataset.durum === state", expect, 120_000,
              f"Faktör testi '{expect}' durumuna gelmedi")


def test_factor_test_ranks_a_list_and_shows_best_worst_list_and_index(app):
    open_tab(app)
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/factor") else None)
    assert "Emtia" not in app.page.inner_text("#faktor-liste")  # hisse olmayan liste sunulmaz
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "fk")
    assert direction(app) == "dusuk"  # F/K: düşük olan iyi
    app.page.select_option("#faktor-oran", "roe")
    assert direction(app) == "yuksek"
    app.page.fill("#faktor-n", "5")
    run(app)

    body = bodies[-1]
    assert body["universe"] == "BIST30" and body["factor"] == "roe" and body["n"] == 5 and body["every"] == "ay"
    rows = app.page.locator("#faktor-tablosu tbody tr")
    assert rows.count() == 4  # en iyi, en kötü, eşit ağırlıklı liste, endeks
    assert "En iyi 5" in rows.nth(0).inner_text() and "XU030.IS" in rows.nth(3).inner_text()  # G-1170: listenin kendi endeksi
    figures = app.page.locator("#faktor-rakamlari .buyuk-rakam")  # G-1993: portföylerin yıllık getirisi büyük yazar
    assert figures.count() == 4 and "yıllık" in figures.nth(0).inner_text() and "%" in figures.nth(0).inner_text()
    summary = app.page.inner_text("#faktor-ozet")
    assert "En iyi N kazandı" in summary and "Şans olasılığı" in summary
    assert not app.page.is_visible("#faktor-notlar")
    app.page.click('#faktor-portfoy [data-panel="ayrinti"]')  # G-1993: notlar kayan satırda
    app.page.wait_for_selector("#faktor-notlar", state="visible")
    assert "Son dengeleme" in app.page.inner_text("#faktor-secilenler")
    assert app.page.is_visible("#faktor-grafigi")
    assert "Geliştirme dönemi" in app.page.text_content("#faktor-baslik")
    notes = app.page.inner_text("#faktor-notlar")  # G-840: hangi veriyle yapıldığı ve imzası görünür
    assert "Finansal veri kaynağı:" in notes and "Veri imzası: fiyat " in notes
    assert "hayatta kalma" not in notes  # BIST 30: o günkü üyelerle (G-995)
    app.page.select_option("#faktor-liste", "MDAX")  # üyelik geçmişi olmayan liste
    run(app)
    warnings = app.page.locator("#faktor-uyarilar p").all_inner_texts()  # uyarı paneli açmadan görünür
    assert any("hayatta kalma yanılgısı" in text for text in warnings)
    assert app.problems == []


def test_chosen_start_and_end_are_sent_and_shown_in_the_title(app):
    """G-841 (Yağız 19.12): faktör testinin tarihi değiştirilebilir; boş alan eski davranış."""
    open_tab(app)
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/factor") else None)
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "roe")
    app.page.fill("#faktor-n", "5")
    set_dates(app, "", "")
    assert "bütün veri" in app.page.inner_text("#faktor-tarih-ozeti")
    run(app)
    assert bodies[-1]["start"] is None and bodies[-1]["end"] is None
    whole = app.page.text_content("#faktor-baslik")
    set_dates(app, "2023-01-01", "2024-06-30")
    assert "01.01.2023" in app.page.inner_text("#faktor-tarih-ozeti")
    run(app)
    assert bodies[-1]["start"] == "2023-01-01" and bodies[-1]["end"] == "2024-06-30"
    title = app.page.text_content("#faktor-baslik")
    assert title != whole and "28.06.2024" in title  # bitiş seçilen günde ya da hemen önce
    set_dates(app, "", "")
    assert app.problems == []


def test_english_factor_tab_shows_no_turkish_text(app):
    open_in(app, "en")
    app.open_market("faktor")
    app.page.click('[data-faktor-sekme="portfoy"]')
    app.page.wait_for_function("() => document.querySelectorAll('#faktor-oran option').length >= 9")
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "roe")
    app.page.fill("#faktor-n", "5")
    app.page.click("#faktor-test-et")
    app.page.wait_for_selector("#faktor-rakamlari .buyuk-rakam", timeout=120_000)
    app.page.click('#faktor-portfoy [data-panel="ayrinti"]')
    app.page.wait_for_selector("#faktor-notlar", state="visible")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_todays_ranking_lists_stocks_by_current_ratio_without_a_backtest(app):
    """G-850 (Yağız 19.12): "güncel olana göre sonuç, geriye dönük olmasın": bugünkü sıralama tablosu."""
    open_tab(app, "bugun")
    urls = []
    app.page.on("request", lambda request: urls.append(request.url) if request.method == "POST" else None)
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "roe")
    app.page.fill("#faktor-n", "3")
    app.page.click("#faktor-guncel-et")
    app._wait("(state) => document.getElementById('faktor-guncel-durum').dataset.durum === state", "tamam", 120_000,
              "Bugünkü sıralama gelmedi")
    assert any(url.endswith("/api/factor/current") for url in urls)
    assert not any(url.endswith("/api/strategy/factor") for url in urls)  # geçmiş testi çalışmadı
    assert app.page.is_visible("#faktor-guncel")
    rows = app.page.locator("#faktor-guncel-tablosu tbody tr[data-sembol]")
    assert rows.count() >= 6
    assert rows.nth(0).locator("td").nth(0).inner_text() == "1"
    # G-1993: ilk 3 seçilendir, altlarına çizgi çekilir; ötekiler soluk
    assert rows.evaluate_all("(items) => items.map((item) => item.classList.contains('secilmeyen'))") == (
        [False] * 3 + [True] * (rows.count() - 3))
    head = app.page.locator("#faktor-guncel-tablosu thead").inner_text()
    # G-871 (Yağız 19.12, "girdileri de gösterelim"): ROE'nin kalemleri sütundadır (net kâr ve defter değeri)
    assert "Bilanço" in head and "Defter değeri (özkaynak)" in head and "Net kâr (son 4 çeyrek)" in head
    inputs = rows.nth(0).locator("[data-girdi]")
    assert inputs.evaluate_all("(items) => items.map((item) => item.dataset.girdi)") == ["net_kar", "ozkaynak"]
    assert inputs.nth(1).inner_text() != "–"
    summary = app.page.inner_text("#faktor-guncel-ozet")
    assert str(rows.count()) in summary and "BIST30" in summary and "kapanışı" in summary
    assert "Veri imzası" in app.page.text_content("#faktor-guncel-notlar")
    symbol = rows.nth(0).get_attribute("data-sembol")
    rows.nth(0).click()  # satır grafiği açar
    app.page.wait_for_selector("#faktor", state="hidden")
    assert symbol in app.page.url
    assert app.problems == []


def test_factor_page_sits_right_of_the_scanner_in_scan_systems_and_left_the_strategy_menu(app):
    """Yağız 19.12: Tarayıcı'nın sağında; 22.12 (G-930): ikisi birlikte Tarama sistemleri altında."""
    app.open()
    app.open_market("faktor")
    ids = app.page.eval_on_selector_all("#tarama-sekmeleri button", "bs => bs.map(b => b.id)")
    assert ids.index("sayfa-faktor") == ids.index("sayfa-tarayici") + 1
    assert app.page.is_visible("#faktor") and not app.page.is_visible("#grafik")
    assert app.page.locator('[data-alt-sekme="faktor"]').count() == 0  # strateji panelinin Diğer menüsünde yok
    app.page.click("#sayfa-anasayfa")
    app._wait("() => document.body.dataset.sayfa === ''", None, 5_000, "Grafiğe dönülmedi")
    assert app.problems == []


def test_page_has_three_tabs_and_each_shows_only_its_own_controls(app):
    """G-930 (Yağız 22.12): solda bugünkü sıralama, ortada yeni puanlama, en sağda portföy testi."""
    app.open()
    app.open_market("faktor")
    tabs = app.page.locator("#faktor-sekmeleri button")
    assert tabs.all_inner_texts() == ["Bugünkü sıralama", "Puanlama", "Portföy testi"]
    shown = {
        "bugun": ({"#faktor-liste", "#faktor-guncel-et"}, {"#faktor-test-et", "#faktor-siklik", "#faktor-portfoy", "#puan-liste"}),
        "puan": ({"#puan-liste", "#puan-hesapla"}, {"#faktor-liste", "#faktor-guncel-et", "#faktor-test-et", "#faktor-portfoy"}),
        "portfoy": ({"#faktor-liste", "#faktor-test-et", "#faktor-siklik"}, {"#faktor-guncel-et", "#puan-hesapla", "#faktor-bugun"}),
    }
    assert tabs.nth(0).get_attribute("aria-pressed") == "true"  # ilk açılış: soldaki sekme
    for name, (visible, hidden) in shown.items():
        app.page.click(f'[data-faktor-sekme="{name}"]')
        assert app.page.get_attribute(f'[data-faktor-sekme="{name}"]', "aria-pressed") == "true"
        assert all(app.page.is_visible(selector) for selector in visible), name
        assert all(app.page.is_hidden(selector) for selector in hidden), name
    app.page.click("#sayfa-anasayfa")
    app.open_market("faktor")
    assert app.page.get_attribute('[data-faktor-sekme="portfoy"]', "aria-pressed") == "true"  # açık sekme korunur
    assert app.problems == []


def test_chart_of_a_test_finished_behind_another_tab_is_drawn_when_the_tab_opens(app):
    """G-930: test sürerken başka sekmeye geçilirse grafik gizli (0 genişlikte) kutuya çizilmez."""
    open_tab(app)
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "roe")
    app.page.fill("#faktor-n", "5")
    app.page.click("#faktor-test-et")
    app.page.click('[data-faktor-sekme="bugun"]')
    app._wait("(state) => document.getElementById('faktor-durum').dataset.durum === state", "tamam", 60_000,
              "Test bitmedi")
    assert app.page.locator("#faktor-grafigi canvas").count() == 0
    app.page.click('[data-faktor-sekme="portfoy"]')
    app.page.wait_for_selector("#faktor-grafigi canvas", state="visible")


# --- G-931 (Yağız 22.12): "teknik temel puanlama diyelim, 2 kısım olsun, ikisini ayrı ayrı görelim" -----------------

def run_score(app):
    app.page.select_option("#puan-liste", "BIST100")
    app.page.click("#puan-hesapla")
    app._wait("(state) => document.getElementById('puan-durum').dataset.durum === state", "tamam", 120_000,
              "Puanlar gelmedi")


def points(app, key):
    texts = app.page.locator(f'#puan-tablosu [data-puan="{key}"]').all_inner_texts()
    return [float(text.replace(",", ".")) for text in texts]


def test_score_tab_shows_fundamental_and_technical_points_in_their_own_columns(app):
    open_tab(app, "puan")
    run_score(app)
    head = app.page.locator("#puan-tablosu thead th").all_inner_texts()
    assert head[4:] == ["Toplam", "Temel", "Ucuzluk", "Kalite", "Teknik"]
    assert "69" in app.page.get_attribute("#puan-tablosu th:nth-child(5)", "title")
    assert app.page.inner_text("#puan-renkleri").split() == ["Ucuzluk", "23", "Kalite", "23", "Teknik", "23"]
    total, basic, technical = points(app, "toplam"), points(app, "temel"), points(app, "teknik")
    assert len(total) >= 50 and total == sorted(total, reverse=True)
    assert all(abs(a - b - c) < 0.11 for a, b, c in zip(total, basic, technical))
    assert max(basic) <= 46 and max(technical) <= 23
    first = app.page.locator("#puan-tablosu tbody tr").first
    first.click()  # G-1993: satıra basınca ölçüler açılır, yeniden basınca kapanır
    measures = app.page.locator("#puan-tablosu .puan-olculeri [data-olcu]")
    assert measures.evaluate_all("(items) => items.map((item) => item.dataset.olcu)") == [
        "fk", "pddd", "fd_favok", "piotroski", "net_marj", "brut_varlik", "borc_ozk", "momentum", "karsilastirma"]
    assert "%" in app.page.inner_text('#puan-tablosu [data-olcu="brut_varlik"]')
    first.press("Enter")
    assert measures.count() == 0
    app.page.click("#puan-tablosu th:nth-child(9)")  # yeniden istek atmadan sıralanır
    technical = points(app, "teknik")
    assert technical == sorted(technical, reverse=True)
    assert "Veri imzası" in app.page.text_content("#puan-notlar")
    assert app.problems == []


def test_english_score_tab_shows_no_turkish_text(app):
    open_in(app, "en")
    app.open_market("faktor")
    app.page.click('[data-faktor-sekme="puan"]')
    app.page.wait_for_function("() => document.querySelectorAll('#puan-liste option').length > 0")
    run_score(app)
    app.page.click("#puan-tablosu tbody tr >> nth=0")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_score_is_offered_only_in_the_portfolio_test_and_shows_the_yearly_gap(app):
    """G-948: 69 puan (toplam, temel, teknik) portföy testinde seçilir; bugünkü sıralamada görünmez."""
    open_tab(app)
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "puan_toplam")
    assert direction(app) == "yuksek"
    app.page.fill("#faktor-n", "5")
    run(app)
    assert "69 puan: toplam" in app.page.text_content("#faktor-baslik")
    assert "Listeye yıllık fark" in app.page.inner_text("#faktor-ozet")
    app.page.click('[data-faktor-sekme="bugun"]')
    assert app.page.input_value("#faktor-oran") != "puan_toplam"
    assert app.page.locator('#faktor-oran option[value^="puan_"]:not([disabled])').count() == 0
    assert app.problems == []


def test_stocks_that_could_not_be_ranked_open_in_a_sliding_row(app):
    """G-1993: sıralanmayanlar nedeniyle birlikte düğmenin altında açılır; satır sayısı ile özet tutar."""
    open_tab(app, "bugun")
    app.page.evaluate("""async () => {
      const { showMissing } = await import('/static/js/factor-score.js');
      document.getElementById('faktor-guncel').hidden = false;
      showMissing('faktor-bugun', 'faktor-guncel-eksik', 'faktor-guncel-eksikler', '3 hisse sıralanmadı',
        { 'A.IS': 'Finansal veri yok.', 'B.IS': 'Finansal veri yok.', 'C.IS': 'Zarar açıkladı.' });
    }""")
    app.page.click("#faktor-guncel-eksik")
    app.page.wait_for_selector("#faktor-guncel-eksikler", state="visible")
    assert app.page.locator("#faktor-guncel-eksikler li").all_inner_texts() == [
        "Finansal veri yok. A.IS, B.IS", "Zarar açıkladı. C.IS"]
    app.page.click("#faktor-guncel-eksik")
    app.page.wait_for_selector("#faktor-guncel-eksikler", state="hidden")


def test_settings_sit_on_their_own_row_under_the_tabs(app):
    """G-2260 (Yağız 01.01.2027): liste, oran, yön ve N sekmelerin ve çizginin altındaki satırdadır."""
    app.open()
    app.open_market("faktor")
    for tab, control in (("bugun", "#faktor-liste"), ("puan", "#puan-liste"), ("portfoy", "#faktor-liste")):
        app.page.click(f'[data-faktor-sekme="{tab}"]')
        line = app.page.locator("#faktor-ayar .faktor-sekme-satiri").bounding_box()
        assert app.page.locator(control).bounding_box()["y"] >= line["y"] + line["height"], tab
        tabs = app.page.locator("#faktor-sekmeleri").bounding_box()
        action = app.page.locator("#faktor-ayar button.birincil:visible").bounding_box()
        assert abs((tabs["y"] + tabs["height"] / 2) - (action["y"] + action["height"] / 2)) < 10, tab
    assert app.problems == []
