"""G-1640 … G-1642: "Kalıplarla backtest"te kendi koşullarını kurma.

Kullanıcı hazır ya da kendi yazdığı göstergelerden giriş ve çıkış koşulu kurar, sayıları değiştirir, test eder ve
kalıbını saklar. Test "kendi" kaynağıyla çalışır: deneme sayılır, son dönem kilitli kalır.
"""

from test_arastirma import RESEARCH_TIMEOUT, open_research

ENTRY = "#kosul-giris-satirlari .kural-satiri"
EXIT = "#kosul-cikis-satirlari .kural-satiri"
OWN_INDICATOR = '''@gosterge(ad="Kanalım", parametreler={"n": 10}, panel="fiyat")
def kanal(f, g, p):
    orta = f.close.rolling(p.n).mean()
    return {"ust": orta * 1.01, "alt": orta * 0.99}
'''


def open_rules(app):
    open_research(app)
    app.page.click('#arastirma-kaynak [data-kaynak="sablon"]')
    app.page.wait_for_selector(ENTRY)


def run(app, universe="Emtia"):
    """Testi başlatır, bitmesini bekler; sunucuya giden isteği döndürür."""
    app.page.select_option("#arastirma-evren", universe)
    with app.page.expect_request("**/api/research/start") as sent:
        app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Koşulların testi bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.inner_text("#arastirma-durum")
    return sent.value.post_data_json


def test_pattern_fills_the_conditions_and_changed_numbers_are_tested(app):
    open_rules(app)
    assert app.page.is_visible("#kosul-formu") and app.page.is_hidden("#arastirma-istegi")
    assert app.page.inner_text("#arastirma-baslat") == "Test et"
    app.page.select_option("#kosul-kalip", "hazir:rsi-donusu")
    row = app.page.locator(ENTRY)
    assert row.count() == 1 and row.locator("select.seri").first.input_value() == "rsi:rsi"
    row.locator('input[data-param="window"]').first.fill("7")
    row.locator("input.esik").fill("45")
    app.page.locator(f"{EXIT} input.esik").fill("55")
    # İkinci koşul: kapanış 20 günlük ortalamanın üstünde
    app.page.click("#kosul-giris-ekle")
    second = row.nth(1)
    second.locator("select.seri").first.select_option("close")
    assert second.locator("select.sag-tur").input_value() == "seri"  # kapanış sayıyla değil ortalamayla başlar
    second.locator("select.islem").select_option(">")
    right = second.locator(".seri-secici").nth(1)
    right.locator('input[data-param="window"]').fill("20")
    app.page.select_option("#kosul-giris-bag", "veya")
    sent = run(app)
    assert sent["source"] == "kendi" and sent["request"] == "Kendi koşullarım: RSI dönüşü (30/70)"
    assert '"rsi_window": 7' in sent["code"] and '"esik_1": 45.0' in sent["code"] and '"sma_window": 20' in sent["code"]
    assert "(c1 | c2)" in sent["code"]
    row = app.page.locator("#aday-tablosu tbody tr[data-aday]")
    assert row.count() == 1 and "RSI dönüşü" in row.inner_text()
    assert "final, kilitli" in app.page.inner_text("#arastirma-durum")
    assert app.page.evaluate("() => fetch('/api/research/sessions').then((r) => r.json()).then((s) => s[0].source)") == "kendi"
    assert app.problems == []


def test_every_ready_pattern_fits_the_form(app):
    """13 kalıbın her göstergesi listede bulunur; formdan okunan kural kalıbın kuralıdır."""
    open_rules(app)
    templates = app.page.evaluate("() => fetch('/api/strategy/templates').then((r) => r.json())")
    assert len(templates) == 13
    for item in templates:
        app.page.select_option("#kosul-kalip", f"hazir:{item['key']}")
        stored = app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.arastirma.kosullar'))")
        assert stored["name"] == item["title"]
        assert (stored["entry"], stored["exit"]) == (item["rules"]["entry"], item["rules"]["exit"]), item["key"]
    assert app.problems == []


def test_threshold_follows_the_scale_of_the_chosen_indicator(app):
    open_rules(app)
    row = app.page.locator(ENTRY)
    series, search = row.locator("select.seri").first, row.locator("input.secim-ara").first
    search.fill("boğa mum")  # yazınca ilk eşleşen seçilir
    assert series.input_value().startswith("boga_mum:")
    assert row.locator("input.esik").input_value() == "0" and row.locator("select.islem").input_value() == ">"
    search.fill("")
    series.select_option("sma:sma")
    assert row.locator("select.sag-tur").input_value() == "seri"
    assert row.locator("select.seri").nth(1).input_value() == "close"
    series.select_option("rsi:rsi")
    assert row.locator("input.esik").is_visible() and row.locator("select.seri").nth(1).is_hidden()
    assert row.locator("input.esik").input_value() == "70"
    groups = series.locator("optgroup").evaluate_all("(nodes) => nodes.map((n) => n.label)")
    assert "Hareketli ortalamalar" in groups and "Finansal oranlar" in groups
    # Haftalık değerde "kaç mum önce" sorulmaz.
    lag = row.locator("input.gecikme").first
    assert lag.is_visible()
    row.locator("select.zaman-dilimi").first.select_option("1w")
    assert lag.is_hidden()
    assert app.problems == []


def test_own_indicator_written_here_is_chosen_with_its_output_and_tested(app):
    """G-1641: "Yeni gösterge yaz" → kaydet → listenin başında; çıktısı ve ayarı seçilir, test edilir; silinince söylenir."""
    open_rules(app)
    app.page.click("#kosul-gosterge")
    app.page.fill("#gosterge-kodu", OWN_INDICATOR)
    app.page.click("#gosterge-editor-kaydet")
    app.page.wait_for_function("() => document.getElementById('gosterge-editor-durum').dataset.durum === 'tamam'", timeout=30_000)
    app.page.click("#gosterge-editor-kapat")
    row = app.page.locator(ENTRY)
    left = row.locator(".seri-secici").first
    assert left.locator("optgroup").first.get_attribute("label") == "Kendi göstergelerim"
    left.locator("select.seri").select_option("ozel:kanalim")
    left.locator("select.cikti").wait_for(state="visible", timeout=30_000)
    assert left.locator("select.cikti option").all_inner_texts() == ["ust", "alt"]
    left.locator("select.cikti").select_option("alt")
    left.locator('input[data-param="n"]').fill("5")
    assert left.locator("select.zaman-dilimi").is_disabled()
    row.locator("select.islem").select_option(">")
    sent = run(app)
    assert '"ozel_kanalim_n": 5' in sent["code"] and '"alt")' in sent["code"]
    assert app.page.locator("#aday-tablosu tbody tr[data-aday] ").count() == 1
    assert "hata" not in app.page.inner_text("#aday-tablosu tbody tr[data-aday]").lower()

    app.page.click("#kosul-gosterge")
    app.page.select_option("#gosterge-editor-kayitli", "kanalim")
    app.page.wait_for_selector("#gosterge-editor-sil", state="visible")
    app.page.click("#gosterge-editor-sil")
    app.page.click("#gosterge-editor-sil")
    app.page.wait_for_function("() => document.getElementById('gosterge-editor-durum').textContent.includes('Silindi')")
    app.page.click("#gosterge-editor-kapat")
    assert "silinmiş" in left.locator("select.seri option:checked").inner_text()
    app.page.click("#arastirma-baslat")
    app.page.wait_for_function("() => document.getElementById('arastirma-durum').textContent.includes('Gösterge silinmiş')")
    assert app.problems == []


def test_own_pattern_is_saved_opened_changed_and_deleted(app):
    open_rules(app)
    app.page.fill("#kosul-adi", "Dipten al")
    app.page.locator(f"{ENTRY} input.esik").fill("25")
    app.page.click("#kosul-kaydet")
    assert app.page.input_value("#kosul-kalip") == "benim:Dipten al"
    app.page.select_option("#kosul-kalip", "hazir:macd")
    assert app.page.is_hidden("#kosul-sil")
    app.open()  # program yeniden açılınca: form son hâliyle, kalıp listede
    app.open_workshop("arastirma")
    app.page.wait_for_selector(ENTRY)
    assert app.page.input_value("#kosul-adi") == "MACD (12, 26, 9)"
    app.page.select_option("#kosul-kalip", "benim:Dipten al")
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "25"
    app.page.locator(f"{ENTRY} input.esik").fill("20")
    app.page.click("#kosul-kaydet")  # açık kalıbın üstüne tek basışta yazılır
    # Aynı adı başka bir kalıba vermek ikinci basış ister.
    app.page.select_option("#kosul-kalip", "hazir:macd")
    app.page.fill("#kosul-adi", "Dipten al")
    app.page.click("#kosul-kaydet")
    assert "Üstüne yazmak için" in app.page.inner_text("#kosul-durum")
    app.page.select_option("#kosul-kalip", "benim:Dipten al")
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "20"
    app.page.click("#kosul-sil")
    app.page.click("#kosul-sil")
    assert app.page.locator('#kosul-kalip option[value="benim:Dipten al"]').count() == 0
    assert app.problems == []


def test_missing_number_is_explained_and_nothing_is_tested(app):
    open_rules(app)
    started = []
    app.page.on("request", lambda r: started.append(r.url) if r.url.endswith("/api/research/start") else None)
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.locator(f"{ENTRY} input.esik").fill("")
    app.page.click("#arastirma-baslat")
    app.page.wait_for_function("() => document.getElementById('arastirma-durum').textContent.includes('Eşik bir sayı olmalı')")
    app.page.locator(f"{EXIT} .kural-sil").click()  # son koşul silinmez
    assert app.page.locator(EXIT).count() == 1 and "en az bir koşul" in app.page.inner_text("#kosul-hata")
    assert started == [] and app.problems == []


def test_numbers_can_be_searched_in_ranges(app):
    """"Sayıları aralıkla dene": aynı koşullar, seçili sembollerle Parametre arama'da açılır."""
    open_rules(app)
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.click("#kosul-aralik")
    app.page.wait_for_selector('#parametre-araliklar tr[data-param="rsi_window"]')
    app.page.wait_for_function("() => document.getElementById('parametre-evren').value === 'Emtia'")
    assert "Benim kalıbım" in app.page.inner_text("#parametre-gonderilen")
    assert "Sonuç geçmişinden" not in app.page.inner_text("#parametre-gonderilen")
    assert app.problems == []


def test_result_is_visible_in_a_low_window_and_names_follow_the_language(app):
    """Form uzundur: alçak pencerede sonuç tablosu sıfıra ezilmez, test başlayınca ekrana gelir. Ad seçili dildedir."""
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    app.page.set_viewport_size({"width": 1366, "height": 700})
    open_rules(app)
    assert app.page.input_value("#kosul-adi") == "My pattern"
    app.page.select_option("#kosul-kalip", "hazir:rsi-donusu")
    assert app.page.input_value("#kosul-adi") == "RSI reversal (30/70)"
    assert "Weak spot:" in app.page.inner_text("#kosul-durum")
    run(app)  # bitince tablo yeniden çizilmez
    box = app.page.locator("#aday-tablosu tbody tr[data-aday]").first.bounding_box()
    assert box["y"] + box["height"] < 700
    assert app.problems == []


def test_clicks_before_the_lists_arrive_do_not_lose_the_saved_conditions(app):
    open_rules(app)
    app.page.locator(f"{ENTRY} input.esik").fill("22")
    waiting = []
    app.page.route("**/api/strategy/templates", lambda route: waiting.append(route))
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector("#kosul-formu", state="visible")
    app.page.locator("#kosul-adi").click(force=True)
    app.page.locator("#kosul-giris-ekle").click(force=True)
    assert app.page.locator(ENTRY).count() == 0
    for route in waiting:
        route.continue_()
    app.page.wait_for_selector(ENTRY)
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "22"
    assert app.problems == []


def test_close_is_never_compared_with_itself(app):
    open_rules(app)
    left = app.page.locator(f"{ENTRY} select.seri").first
    left.select_option("sma:sma")
    right = app.page.locator(f"{ENTRY} select.seri").nth(1)
    assert right.input_value() == "close"
    left.select_option("close")
    assert right.input_value() == "sma:sma"


def test_output_that_the_indicator_no_longer_has_is_dropped(app):
    open_rules(app)
    save = """async (code) => { await fetch('/api/custom-indicators', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code, overwrite: true})}); }"""
    app.page.evaluate(save, OWN_INDICATOR)
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector(ENTRY)
    app.page.locator(f"{ENTRY} select.seri").first.select_option("ozel:kanalim")
    app.page.locator(f"{ENTRY} select.cikti").first.select_option("alt")
    one = OWN_INDICATOR.replace('{"ust": orta * 1.01, "alt": orta * 0.99}', '{"orta": orta}')
    app.page.evaluate(save, one)
    # "/api/indicator?" (hesap) beklenir; "**/api/indicator**" deseni gösterge listesini (/api/indicators) de yakalıyordu.
    with app.page.expect_response(lambda response: "/api/indicator?" in response.url):
        app.open()  # form saklanan hâliyle ("alt") açılır
        app.open_workshop("arastirma")
        app.page.wait_for_selector(ENTRY)
    app.page.wait_for_timeout(200)
    app.page.select_option("#arastirma-evren", "Emtia")
    assert '"alt"' not in run(app)["code"]


def test_ranges_need_a_symbol(app):
    open_rules(app)
    app.page.select_option("#arastirma-evren", "__secim__")
    app.page.click("#kosul-aralik")
    assert "en az bir hisse" in app.page.inner_text("#kosul-hata")
    assert app.page.is_visible("#arastirma")
