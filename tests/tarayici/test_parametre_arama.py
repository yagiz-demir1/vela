"""G-830 (Yağız 19.12): "Parametre arama" sekmesi: kayıtlı stratejinin parametreleri aralıklarla, seçilen sembollerde
denenir; sonuçlar parametre sütunlarıyla; seçili kombinasyonun raporu Strateji fikirlerinde açılır."""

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
    assert ids == ["sayfa-gecmis", "sayfa-arastirma", "sayfa-parametre", "sayfa-capraz", "sayfa-nedensellik"]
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
    app.page.fill('tr[data-param="hizli"] input[data-alan="stop"]', "45")
    app.page.fill('tr[data-param="hizli"] input[data-alan="step"]', "1")
    assert "en çok 200" in app.page.inner_text("#parametre-sayi") and app.page.is_disabled("#parametre-baslat")
    # 2 × 2 = 4 kombinasyon
    for name, start, stop, step in (("hizli", "10", "20", "10"), ("yavas", "50", "100", "50")):
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="start"]', start)
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="stop"]', stop)
        app.page.fill(f'tr[data-param="{name}"] input[data-alan="step"]', step)
    assert "Kombinasyon: 4" in app.page.inner_text("#parametre-sayi") and app.page.is_enabled("#parametre-baslat")
    app.page.select_option("#parametre-evren", "Emtia")
    app.page.click("#parametre-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('parametre-durum').dataset.durum)",
              None, RUN_TIMEOUT, "Arama bitmedi")
    assert app.page.get_attribute("#parametre-durum", "data-durum") == "bitti", app.page.inner_text("#parametre-durum")
    header = app.page.locator("#parametre-sonuclar thead").inner_text()
    for text in ("hizli", "yavas", "Sharpe", "Al-tut'a fark", "Deflated Sharpe", "Karar"):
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
    first.locator("button", has_text="Raporu aç").click()
    app._wait("() => document.body.dataset.sayfa === 'arastirma'", None, 5_000, "Geriye dönük test açılmadı")
    app._wait("() => document.querySelector('#aday-tablosu tr.secili') !== null", None, 10_000, "Aday seçilmedi")
    code = app.page.inner_text("#aday-kodu")
    assert f'"hizli": {combo[0]}' in code and f'"yavas": {combo[1]}' in code
    labels = app.page.locator("#aday-tablosu tbody tr[data-aday] .kaynak-etiketi").all_inner_texts()
    assert labels == ["Parametre"] * 4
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
    assert "Sağlamlık haritası (Sharpe)" in text and "Çerçeve: en iyi" in text and "Sağlamlık" in text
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
    assert app.problems == []


def test_chart_panel_has_no_sweep_tab_anymore(app):
    """G-844 (Yağız 19.12): grafik altındaki strateji panelinde "Tarama" sekmesi yok; aynı iş Parametre aramada."""
    app.open()
    assert app.page.locator('[data-alt-sekme="param"]').count() == 0
    assert app.page.locator("#alt-param, #param-izgara, #param-tara").count() == 0
    menu = app.page.eval_on_selector_all(".sekme-seridi [data-alt-sekme]", "bs => bs.map(b => b.dataset.altSekme)")
    assert menu == ["kod", "sonuc", "kayitli", "bugun", "toplu", "portfoy"]  # 19.12: faktör testi Piyasa bakışına taşındı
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
    assert status.startswith("Önceki arama") and "bitti" in status and "Emtia" in status
    color = "(s) => getComputedStyle(document.querySelector(s)).color"
    assert app.page.evaluate(color, "#parametre-durum strong") == app.page.evaluate(color, label)  # hepsi soluk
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
