"""G-830 (Yağız 19.12): "Parametre arama" sekmesi: kayıtlı stratejinin parametreleri aralıklarla, seçilen sembollerde
denenir; sonuçlar parametre sütunlarıyla; seçili kombinasyonun raporu Strateji fikirlerinde açılır."""

from test_arastirma import candidate_report

RUN_TIMEOUT = 120_000
CODE = ('# Fikrim: kısa ortalama uzunun üstündeyken içeride\n'
        '@strateji(ad="Arama kesişimi", parametreler={"hizli": 20, "yavas": 60, "tur": "sma"})\n'
        'def kesisim(f, g, p):\n    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')


def save_strategy(app, code=CODE):
    status = app.page.evaluate("""async (code) => (await fetch('/api/strategies', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code, overwrite: true})})).status""", code)
    assert status == 200


def test_tab_sits_between_ideas_and_cross_test(app):
    app.open()
    app.open_workshop("parametre")
    ids = app.page.eval_on_selector_all("#atolye-sekmeleri button", "bs => bs.map(b => b.id)")
    assert ids == ["sayfa-gecmis", "sayfa-arastirma", "sayfa-parametre", "sayfa-capraz", "sayfa-karma", "sayfa-nedensellik"]
    assert app.page.is_visible("#parametre") and not app.page.is_visible("#grafik")
    assert app.problems == []


def test_param_search_fills_ranges_runs_and_opens_the_report(app):
    app.open()
    save_strategy(app)
    app.open_workshop("parametre")
    app._wait("() => [...document.querySelectorAll('#parametre-strateji option')].some(o => o.text.includes('Arama kesişimi'))",
              None, 10_000, "Kayıtlı strateji listede yok")
    value = app.page.locator('#parametre-strateji option:has-text("Arama kesişimi")').get_attribute("value")
    app.page.select_option("#parametre-strateji", value)
    rows = app.page.locator("#parametre-araliklar tbody tr[data-param]")
    app._wait("() => document.querySelectorAll('#parametre-araliklar tbody tr[data-param]').length === 2", None, 10_000,
              "Parametre satırları gelmedi")  # "tur" metin: aranmaz
    assert [rows.nth(i).get_attribute("data-param") for i in range(2)] == ["hizli", "yavas"]
    assert app.page.input_value('tr[data-param="hizli"] input[data-alan="start"]') == "10"
    # Çok kombinasyon: başlat kapalı
    app.page.fill('tr[data-param="hizli"] input[data-alan="start"]', "1")
    app.page.fill('tr[data-param="hizli"] input[data-alan="stop"]', "201")  # 201 değer (G-906: sınır 200)
    app.page.fill('tr[data-param="hizli"] input[data-alan="step"]', "1")
    app._wait("() => document.getElementById('parametre-sayi').textContent.includes('en çok 200 değer')", None, 10_000,
              "Değer sınırı uyarısı gelmedi")  # sınır sunucudan ayrı istekle gelir
    assert app.page.is_disabled("#parametre-baslat")
    # 2 × 2 = 4 kombinasyon
    for name, start, stop, step in (("hizli", "10", "20", "10"), ("yavas", "50", "100", "50")):
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="start"]', start)
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="stop"]', stop)
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="step"]', step)
    assert app.page.inner_text("#parametre-baslat") == "4 ayarı dene" and app.page.is_enabled("#parametre-baslat")
    app.page.select_option("#parametre-evren", "Emtia")
    app.page.click("#parametre-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('parametre-durum').dataset.durum)",
              None, RUN_TIMEOUT, "Arama bitmedi")
    assert app.page.get_attribute("#parametre-durum", "data-durum") == "bitti", app.page.inner_text("#parametre-durum")
    header = app.page.locator("#parametre-sonuclar thead").inner_text()
    for text in ("hizli", "yavas", "Sharpe", "Al-tut'a fark", "Şans olasılığı", "Karar"):
        assert text in header, text
    results = app.page.locator("#parametre-sonuclar tbody tr[data-aday]")
    assert results.count() == 4
    combos = {tuple(results.nth(i).locator("td").all_inner_texts()[:2]) for i in range(4)}
    assert combos == {("10", "50"), ("10", "100"), ("20", "50"), ("20", "100")}
    sharpes = [float(results.nth(i).locator("td").nth(2).inner_text().replace(",", ".").replace("−", "-"))
               for i in range(4)]
    assert sharpes == sorted(sharpes, reverse=True)  # en iyi üstte
    first = results.nth(0)
    combo = first.locator("td").all_inner_texts()[:2]
    first.locator("button", has_text="Raporu aç").click()  # G-1823: rapor aynı sayfada, büyüyen pencerede
    report = app.page.locator(".rapor-penceresi")
    report.locator(".rapor-govdesi").wait_for()
    assert app.page.evaluate("() => document.body.dataset.sayfa") == "parametre"
    assert f"hizli = {combo[0]}, yavas = {combo[1]}" in report.locator(".rapor-ustu").inner_text()
    report.locator("button[data-islem=atolyede-ac]").click()
    app._wait("() => document.body.dataset.sayfa === 'arastirma'", None, 5_000, "Geriye dönük test açılmadı")
    app._wait("() => document.querySelector('#aday-tablosu tr.acik') !== null", None, 10_000, "Aday seçilmedi")
    candidate_report(app)
    code = app.page.inner_text(".rapor-penceresi .aday-kodu")
    assert f'"hizli": {combo[0]}' in code and f'"yavas": {combo[1]}' in code
    assert app.page.locator("#aday-tablosu tbody tr[data-aday]").count() == 4
    assert app.problems == []


def test_late_answer_of_the_opening_choice_does_not_reset_entered_ranges(app):
    """19.12 (GitHub'da ara sıra düşüyordu): sayfa açılırken ilk strateji yüklenirken kullanıcı strateji seçip aralık
    girerse, ilk seçimin geç gelen cevabı tabloyu yeniden çizip girilen değerleri silmemeli."""
    app.open()
    save_strategy(app)
    # İlk (sayfa açılışındaki) seçimin cevabı 1,5 sn geç gelir.
    app.page.evaluate("""() => {
        const original = window.fetch;
        window.__geciken = 0;
        window.fetch = (input, init) => {
            const url = typeof input === 'string' ? input : input.url;
            if (url.includes('/api/research/params') && window.__geciken++ === 0) {
                return new Promise((done) => setTimeout(() => done(original(input, init)), 1500));
            }
            return original(input, init);
        };
    }""")
    app.open_workshop("parametre")
    app._wait("() => [...document.querySelectorAll('#parametre-strateji option')].some(o => o.text.includes('Arama kesişimi'))",
              None, 10_000, "Kayıtlı strateji listede yok")
    value = app.page.locator('#parametre-strateji option:has-text("Arama kesişimi")').get_attribute("value")
    app.page.select_option("#parametre-strateji", value)
    app._wait("() => document.querySelectorAll('#parametre-araliklar tbody tr[data-param]').length === 2", None, 10_000,
              "Parametre satırları gelmedi")
    app.page.fill('tr[data-param="hizli"] input[data-alan="start"]', "7")
    app.page.wait_for_timeout(2_500)  # geciken ilk cevap bu arada gelir
    assert app.page.evaluate("window.__geciken") >= 2
    assert app.page.input_value('tr[data-param="hizli"] input[data-alan="start"]') == "7"
    assert app.problems == []


# --- G-844: grafik altındaki Tarama sekmesinin ısı haritası ve sağlam bölgesi burada ----------------------------------

MAP_CODE = ('@strateji(ad="Harita kesişimi", parametreler={"hizli": 10, "yavas": 50})\n'
            'def harita(f, g, p):\n    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')
# k = 5'te fiyat hiçbir zaman ortalamanın 5 katını geçmez: işlem yok
NO_TRADE_CODE = ('@strateji(ad="Işlemsiz eşik", parametreler={"n": 20, "k": 1})\n'
                 'def esik(f, g, p):\n    return f.close > g.sma(p.n) * p.k, f.close < g.sma(p.n)\n')


def run_search(app, name, ranges):
    app.open_workshop("parametre")
    app._wait("(name) => [...document.querySelectorAll('#parametre-strateji option')].some(o => o.text.includes(name))",
              name, 10_000, "Kayıtlı strateji listede yok")
    value = app.page.locator(f'#parametre-strateji option:has-text("{name}")').get_attribute("value")
    app.page.select_option("#parametre-strateji", value)
    app._wait("(n) => document.querySelectorAll('#parametre-araliklar tbody tr[data-param]').length === n", len(ranges),
              10_000, "Parametre satırları gelmedi")
    for param, (start, stop, step) in ranges.items():
        app.page.fill(f'tr[data-param="{param}"] input[data-alan="start"]', start)
        app.page.fill(f'tr[data-param="{param}"] input[data-alan="stop"]', stop)
        app.page.fill(f'tr[data-param="{param}"] input[data-alan="step"]', step)
    app.page.select_option("#parametre-evren", "Emtia")
    app.page.click("#parametre-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('parametre-durum').dataset.durum)",
              None, RUN_TIMEOUT, "Arama bitmedi")
    assert app.page.get_attribute("#parametre-durum", "data-durum") == "bitti", app.page.inner_text("#parametre-durum")


def test_two_param_search_shows_heatmap_with_best_and_robust_middle(app):
    app.open()
    save_strategy(app, MAP_CODE)
    run_search(app, "Harita kesişimi", {"hizli": ("5", "15", "5"), "yavas": ("40", "60", "10")})
    app.page.wait_for_selector("#parametre-harita:not([hidden])")
    cells = app.page.locator("#parametre-harita td")
    assert cells.count() == 9  # 3 × 3
    assert app.page.locator("#parametre-harita td[data-en-iyi]").count() == 1
    assert app.page.locator("#parametre-harita td[data-saglam]").count() <= 1
    text = app.page.inner_text("#parametre-harita")
    assert "Sharpe haritası" in text and "çerçeve: en iyi" in text
    # G-1011, G-1852: en iyi ayar, bütün ayarların ortalaması, al-tut, sağlamlık ve sağlam bölge yan yana
    figures = app.page.locator("#parametre-ortalama .buyuk-rakam")
    names = [figures.nth(i).locator(".rakam-adi").evaluate("node => node.firstChild.textContent") for i in range(5)]
    assert figures.count() == 5 and names == ["En iyi ayar", "Bütün ayarların ortalaması", "Al-tut", "Sağlamlık", "Sağlam bölgenin ortası"]
    first_sharpe = app.page.locator("#parametre-sonuclar tbody tr[data-aday]").nth(0).locator("td").nth(2).inner_text()
    assert figures.nth(0).locator("strong").inner_text() == first_sharpe
    assert " / 9" in app.page.inner_text("#parametre-ortalama")
    # En iyi hücre tablonun en üstündeki kombinasyon
    best = app.page.locator("#parametre-harita td[data-en-iyi]")
    top = app.page.locator("#parametre-sonuclar tbody tr[data-aday]").nth(0).locator("td").all_inner_texts()
    assert best.get_attribute("data-params") == f"hizli={top[0]}, yavas={top[1]}"
    assert app.problems == []


def test_no_trade_combos_are_marked_and_never_ranked_best(app):
    app.open()
    save_strategy(app, NO_TRADE_CODE)
    run_search(app, "Işlemsiz eşik", {"n": ("10", "30", "10"), "k": ("1", "5", "4")})
    rows = app.page.locator("#parametre-sonuclar tbody tr[data-aday]")
    assert rows.count() == 6
    header = app.page.locator("#parametre-sonuclar thead").inner_text()
    assert "İşlem" in header
    texts = [rows.nth(i).locator("td").all_inner_texts() for i in range(6)]
    k_column = 1  # n, k sırasıyla
    marked = [t for t in texts if "İşlem yok" in " ".join(t)]
    assert len(marked) == 3 and all(t[k_column] == "5" for t in marked)
    assert all(t[k_column] == "1" for t in texts[:3])  # işlemli olanlar üstte (en iyi seçimine giriyor)
    assert app.page.locator("#parametre-sonuclar tbody tr[data-islem-yok]").count() == 3
    assert app.page.locator('#parametre-harita td.islem-yok').count() == 3
    assert "işlem yok" in app.page.inner_text("#parametre-harita")
    assert "Ortalamaya girmeyen ayar: 3" in app.page.text_content("#parametre-ortalama")
    assert app.problems == []


def test_chart_panel_has_no_sweep_tab_anymore(app):
    """G-844 (Yağız 19.12): grafik altındaki strateji panelinde "Tarama" sekmesi yok; aynı iş Parametre aramada."""
    app.open()
    assert app.page.locator('[data-alt-sekme="param"]').count() == 0
    assert app.page.locator("#alt-param, #param-izgara, #param-tara").count() == 0
    menu = app.page.eval_on_selector_all(".sekme-seridi [data-alt-sekme]", "bs => bs.map(b => b.dataset.altSekme)")
    assert menu == ["kod", "sonuc", "kayitli", "toplu"]  # 19.12: faktör testi Piyasa bakışına taşındı
    assert app.problems == []


# --- G-905: sayfa yeniden açılınca görünen sonuç önceki aramanın ----------------------------------------------------

def test_status_of_an_earlier_search_is_labelled_until_a_new_one_starts(app):
    app.open()
    save_strategy(app, MAP_CODE)
    ranges = {"hizli": ("5", "10", "5"), "yavas": ("40", "40", "10")}
    run_search(app, "Harita kesişimi", ranges)
    label = "#parametre-durum .onceki-arama"
    assert app.page.locator(label).count() == 0  # bu sayfada başlatılan arama önceki değildir
    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("parametre")
    app.page.wait_for_selector(label)
    status = app.page.inner_text("#parametre-durum")
    assert status.startswith("Önceki arama") and "Emtia" in status
    assert "Durum: bitti" in app.page.text_content("#parametre-durum")
    color = "(s) => getComputedStyle(document.querySelector(s)).color"
    assert app.page.evaluate(color, f"{label} + span") == app.page.evaluate(color, label)  # hepsi soluk
    app.page.select_option("#parametre-evren", index=0)  # form değişir, sonuç hâlâ önceki aramanın
    assert app.page.input_value("#parametre-evren") != "Emtia"
    assert app.page.locator(label).count() == 1
    run_search(app, "Harita kesişimi", ranges)
    assert app.page.locator(label).count() == 0
    assert app.problems == []


def test_late_answer_of_the_same_choice_keeps_typed_ranges(app):
    """Aynı strateji yeniden seçilince geç gelen cevap tabloyu yeniden kurup yazılan aralığı silmez."""
    app.open()
    save_strategy(app)
    app.open_workshop("parametre")
    app._wait("() => [...document.querySelectorAll('#parametre-strateji option')].some(o => o.text.includes('Arama kesişimi'))",
              None, 10_000, "Kayıtlı strateji listede yok")
    value = app.page.locator('#parametre-strateji option:has-text("Arama kesişimi")').get_attribute("value")
    app.page.select_option("#parametre-strateji", value)
    rows = "() => document.querySelectorAll('#parametre-araliklar tbody tr[data-param]').length === 2"
    app._wait(rows, None, 10_000, "Parametre satırları gelmedi")
    app.page.wait_for_load_state("networkidle")
    waiting = []
    app.page.route("**/api/strategies/*", lambda route: waiting.append(route))  # cevap bekletilir
    with app.page.expect_request("**/api/strategies/*"):
        app.page.select_option("#parametre-strateji", value)
    start = 'tr[data-param="hizli"] input[data-alan="start"]'
    app.page.fill(start, "3")
    with app.page.expect_response("**/api/research/params"):
        waiting[0].continue_()
    app.page.wait_for_timeout(300)  # cevap işlensin
    assert app.page.input_value(start) == "3"
    assert app.problems == []


# --- G-906: süre tahmini, büyük arama uyarısı ve onayı, sayfa değişse de süren arama ------------------------------------

LONG_WARNING = "Çok kombinasyon, en iyisinin şansla iyi çıkma ihtimalini artırır; şans testi bunu hesaba katar."
RATES = {"max_values": 200, "max_combos": 5000, "base_seconds": 0.6, "symbol_seconds": 0.004}


def fixed_rates(app):
    """Tahmin bu bilgisayardaki önceki aramanın hızına göre değişir: testte sabit paylar."""
    app.page.route("**/api/research/param-limits", lambda route: route.fulfill(json=RATES))


def fill_ranges(app, name, ranges):
    app.open_workshop("parametre")
    app._wait("(name) => [...document.querySelectorAll('#parametre-strateji option')].some(o => o.text.includes(name))",
              name, 10_000, "Kayıtlı strateji listede yok")
    app.page.select_option("#parametre-strateji", app.page.locator(
        f'#parametre-strateji option:has-text("{name}")').get_attribute("value"))
    app._wait("(n) => document.querySelectorAll('#parametre-araliklar tbody tr[data-param]').length === n", len(ranges),
              10_000, "Parametre satırları gelmedi")
    app.page.wait_for_load_state("networkidle")
    for param, values in ranges.items():
        for field, value in zip(("start", "stop", "step"), values, strict=True):
            app.page.fill(f'tr[data-param="{param}"] input[data-alan="{field}"]', value)


def pick_symbol(app, symbol="GC=F"):
    app.page.select_option("#parametre-evren", "__secim__")
    app.page.wait_for_selector(f'#parametre-sembol option[value="{symbol}"]', state="attached")
    app.page.select_option("#parametre-sembol", symbol)
    app.page.click("#parametre-sembol-ekle")


def stop_search(app):
    app.page.click("#parametre-durdur")
    app._wait("() => document.getElementById('parametre-durum').dataset.durum === 'durduruldu'", None, 30_000,
              "Arama durmadı")


def test_estimate_follows_the_ranges_and_symbols_and_big_search_warns(app):
    fixed_rates(app)
    app.open()
    save_strategy(app, MAP_CODE)
    fill_ranges(app, "Harita kesişimi", {"hizli": ("1", "50", "1"), "yavas": ("51", "60", "1")})  # 500
    pick_symbol(app)
    assert app.page.inner_text("#parametre-sure") == "yaklaşık 5 dk"  # 500 × (0,6 + 0,004) sn
    assert app.page.is_hidden("#parametre-cok")
    app.page.fill('tr[data-param="hizli"] input[data-alan="stop"]', "51")  # 510
    assert app.page.is_visible("#parametre-cok") and app.page.text_content("#parametre-cok .soru-metin") == LONG_WARNING
    app.page.fill('tr[data-param="hizli"] input[data-alan="stop"]', "200")
    assert app.page.inner_text("#parametre-sure") == "yaklaşık 20 dk"  # 2.000 kombinasyon
    app.page.select_option("#parametre-evren", "Emtia")
    count = int(app.page.get_attribute('#parametre-evren option[value="Emtia"]', "data-sayi"))
    assert count > 1
    assert app.page.inner_text("#parametre-sure") == f"yaklaşık {round(2000 * (0.6 + count * 0.004) / 60)} dk"
    app.page.fill('tr[data-param="yavas"] input[data-alan="stop"]', "76")  # 200 × 26 = 5.200
    assert "en çok 5.000" in app.page.inner_text("#parametre-sayi") and app.page.is_disabled("#parametre-baslat")
    assert app.page.inner_text("#parametre-sure") == ""
    app.page.fill('tr[data-param="yavas"] input[data-alan="stop"]', "51")
    app.page.fill('tr[data-param="hizli"] input[data-alan="stop"]', "10")
    assert app.page.inner_text("#parametre-sure") == "1 dakikadan az"
    assert app.problems == []


def test_big_search_asks_first_no_keeps_the_form_and_yes_starts(app):
    fixed_rates(app)
    app.open()
    save_strategy(app, MAP_CODE)
    fill_ranges(app, "Harita kesişimi", {"hizli": ("1", "51", "1"), "yavas": ("60", "69", "1")})  # 510 × 1 sembol
    pick_symbol(app)
    started = []
    app.page.on("request", lambda request: started.append(1) if request.url.endswith("/api/research/start") else None)
    app.page.click("#parametre-baslat")
    dialog = app.page.locator("#arama-onayi")
    assert ("Bu arama yaklaşık 5 dk sürebilir (510 kombinasyon × 1 sembol). Devam etmek istiyor musunuz?"
            in dialog.inner_text())
    dialog.locator("button", has_text="Hayır").click()
    assert not dialog.is_visible() and started == []
    assert app.page.input_value('tr[data-param="hizli"] input[data-alan="stop"]') == "51"
    app.page.click("#parametre-baslat")
    app.page.keyboard.press("Escape")  # Esc de hayırdır
    assert not dialog.is_visible() and started == []
    app.page.click("#parametre-baslat")
    dialog.locator("button", has_text="Evet").click()
    app._wait("() => document.getElementById('parametre-durum').textContent.includes('Kalan süre')", None, 60_000,
              "Kalan süre görünmedi")  # en az iki kombinasyon bitti
    assert "/ 510" in app.page.inner_text("#parametre-durum")
    stop_search(app)
    assert app.page.locator("#parametre-sonuclar tbody tr[data-aday]").count() >= 2  # o ana kadarki sonuçlar kalır
    assert started == [1] and app.problems == []


def test_search_goes_on_across_pages_and_reload_with_an_indicator(app):
    fixed_rates(app)
    app.open()
    save_strategy(app, MAP_CODE)
    fill_ranges(app, "Harita kesişimi", {"hizli": ("5", "14", "1"), "yavas": ("40", "50", "10")})  # 20: onay sorulmaz
    pick_symbol(app)
    app.page.click("#parametre-baslat")
    app.page.wait_for_selector("#parametre-durdur:visible")
    indicator = app.page.locator("#arama-gostergesi")
    assert indicator.is_hidden()  # kendi sayfasında gösterge yok
    app.page.click("#sayfa-anasayfa")
    indicator.wait_for(state="visible")
    assert indicator.inner_text().startswith("Parametre araması sürüyor ") and indicator.inner_text().endswith("/ 20")
    height = app.page.locator(".ust").bounding_box()["height"]
    app.page.reload()
    app.wait_until_ready()
    indicator.wait_for(state="visible")
    assert app.page.locator(".ust").bounding_box()["height"] == height  # gösterge üst çubuğu büyütmez
    indicator.click()
    app._wait("() => document.body.dataset.sayfa === 'parametre'", None, 5_000, "Gösterge sayfayı açmadı")
    app._wait("() => document.getElementById('parametre-durum').textContent.includes('Kalan süre')", None, 30_000,
              "Dönüşte kalan süre görünmüyor")
    app.page.click("#sayfa-anasayfa")
    app._wait("() => document.getElementById('arama-gostergesi').hidden", None, RUN_TIMEOUT, "Arama bitmedi")
    app.open_workshop("parametre")
    app._wait("() => document.getElementById('parametre-durum').dataset.durum === 'bitti'", None, 10_000, "Sonuç gelmedi")
    assert app.page.locator("#parametre-sonuclar tbody tr[data-aday]").count() == 20
    assert app.problems == []


def test_huge_result_draws_the_best_rows_first_and_opens_the_full_report(app):
    """Binlerce satır: önce en iyi 500'ü çizilir; kısa cevaplı adayın raporu tek başına okunan tam sonuçla açılır."""
    app.open()
    save_strategy(app, MAP_CODE)
    run_search(app, "Harita kesişimi", {"hizli": ("5", "10", "5"), "yavas": ("40", "50", "10")})

    def enlarge(route):
        data = route.fetch().json()
        first = data["candidates"][0]
        for candidate in data["candidates"]:
            candidate["result"] = {**{k: candidate["result"][k] for k in ("metrics", "benchmark", "windows", "lookahead")},
                                   "partial": True}
        for number in range(596):  # en kötüler
            result = {**first["result"], "metrics": {**first["result"]["metrics"], "sharpe": -5 - number}}
            data["candidates"].append({**first, "id": 10_000_000 + number, "result": result})
        route.fulfill(json=data)

    import re
    app.page.route(re.compile(r"/api/research/\d+$"), enlarge)
    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("parametre")
    rows = app.page.locator("#parametre-sonuclar tbody tr[data-aday]")
    app._wait("() => document.querySelectorAll('#parametre-sonuclar tbody tr[data-aday]').length === 500", None, 10_000,
              "İlk 500 satır çizilmedi")
    app.page.click("text=İlk 500 gösteriliyor; 600 satırın hepsini göster")
    assert rows.count() == 600 and app.page.is_hidden("#parametre-hepsi")
    rows.nth(0).locator("button", has_text="Raporu aç").click()
    app.page.wait_for_selector(".rapor-penceresi .egri-kutusu canvas")  # pencerede de tam sonuç
    app.page.click(".rapor-penceresi button[data-islem=atolyede-ac]")
    app.page.wait_for_selector("#aday-tablosu .aday-grafigi canvas")
    assert app.page.locator("#aday-tablosu tr.acik").count() > 0  # sermaye eğrisi tam sonuçtan
    assert "600 adayın 500 tanesi gösteriliyor" in app.page.inner_text("#aday-tablosu")
    assert app.problems == []


# --- G-904: sınır aşılınca neden ve adım önerisi -------------------------------------------------------------------------

THREE_CODE = ('@strateji(ad="Üç sayı", parametreler={"hizli": 10, "yavas": 50, "esik": 1})\n'
              'def uc(f, g, p):\n    return g.sma(p.hizli) > g.sma(p.yavas) * p.esik, g.sma(p.hizli) < g.sma(p.yavas)\n')


def test_exceeded_limits_say_why_and_one_click_suggests_the_steps(app):
    from vela.research.param_grid import MAX_COMBOS, MAX_VALUES

    def tr(value):
        return f"{value:,}".replace(",", ".")

    app.open()
    save_strategy(app, THREE_CODE)
    count = 2 * MAX_VALUES
    fill_ranges(app, "Üç sayı", {name: ("1", str(count), "1") for name in ("hizli", "yavas", "esik")})
    cells = app.page.locator("#parametre-araliklar .deger-sayisi")
    assert cells.nth(0).inner_text() == f"hizli: {tr(count)} değer, en çok {tr(MAX_VALUES)}. Adım en az 2 olmalı"
    assert app.page.inner_text("#parametre-sayi") == f"Toplam {tr(count ** 3)} kombinasyon, en çok {tr(MAX_COMBOS)}."
    assert app.page.is_disabled("#parametre-baslat")
    suggest = app.page.locator("#parametre-adim-oner")
    suggest.click()
    app._wait("() => !document.getElementById('parametre-baslat').disabled", None, 5_000, "Öneri aramayı açmadı")
    assert suggest.is_hidden()
    total = 1
    for text in cells.all_inner_texts():
        total *= int(text)  # sınır içinde sadece sayı yazar, mesaj yok
    assert 1 < total <= MAX_COMBOS and app.page.inner_text("#parametre-baslat") == f"{tr(total)} ayarı dene"
    # Toplam sığsa da tek parametre sınırı aşabilir.
    for name in ("yavas", "esik"):
        app.page.uncheck(f'tr[data-param="{name}"] input[data-alan="dene"]')
    for field, value in (("start", "10"), ("stop", "1000"), ("step", "1")):
        app.page.fill(f'tr[data-param="hizli"] input[data-alan="{field}"]', value)
    assert app.page.inner_text("#parametre-sayi") == f"Bir parametre en çok {tr(MAX_VALUES)} değer alabilir."
    suggest.click()
    app._wait("() => !document.getElementById('parametre-baslat').disabled", None, 5_000, "Öneri aramayı açmadı")
    assert app.page.input_value('tr[data-param="hizli"] input[data-alan="step"]') == "5" and cells.nth(0).inner_text() == "199"
    # Geçersiz aralıkta öneri yok: önce aralık düzeltilmeli.
    app.page.fill('tr[data-param="hizli"] input[data-alan="step"]', "0")
    assert suggest.is_hidden() and "sıfırdan büyük" in app.page.inner_text("#parametre-sayi")
    assert app.problems == []
