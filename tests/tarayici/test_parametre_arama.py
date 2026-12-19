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
    app._wait("() => document.body.dataset.sayfa === 'arastirma'", None, 5_000, "Strateji fikirleri açılmadı")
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
