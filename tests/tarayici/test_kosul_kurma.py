"""G-1640 … G-1642: "Kalıplarla backtest"te kendi koşullarını kurma.

Kullanıcı hazır ya da kendi yazdığı göstergelerden giriş ve çıkış koşulu kurar, sayıları değiştirir, test eder ve
kalıbını saklar. Test "kendi" kaynağıyla çalışır: deneme sayılır, son dönem kilitli kalır.
G-1643 … G-1646: basit hâl (tek koşul listesi), gelişmiş hâl ve sayfanın yeni düzeni.
"""

from test_arastirma import RESEARCH_TIMEOUT, open_research

ENTRY = "#kosul-giris-satirlari .kural-satiri"
EXIT = "#kosul-cikis-satirlari .kural-satiri"
OWN_INDICATOR = '''@gosterge(ad="Kanalım", parametreler={"n": 10}, panel="fiyat")
def kanal(f, g, p):
    orta = f.close.rolling(p.n).mean()
    return {"ust": orta * 1.01, "alt": orta * 0.99}
'''


def open_rules(app, mode="gelismis"):
    open_research(app)
    app.page.click('#arastirma-kaynak [data-kaynak="sablon"]')
    app.page.click(f'#kosul-kip [data-kip="{mode}"]')
    app.page.wait_for_selector(ENTRY)


def pick(box, text, value):
    """Basit hâlin tek kutusu: yazar, listedeki seçeneğe basar."""
    box.click()
    box.fill(text)
    box.page.click(f'.tek-kutu-listesi button[data-deger="{value}"]')


def saved(app, key):
    return app.page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", f"vela.arastirma.{key}")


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
        assert app.page.is_visible("#kosul-cikis-satirlari") == bool(item["rules"]["exit"]), item["key"]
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


def test_simple_conditions_hold_the_position_until_one_breaks(app):
    """G-1643, G-1644: varsayılan hâl basittir; ve/veya, ayrı çıkış, keser ve kaç mum önce sorulmaz."""
    open_research(app)
    app.page.click('#arastirma-kaynak [data-kaynak="sablon"]')
    app.page.wait_for_selector(ENTRY)
    names = app.page.locator("#kosul-kip button").all_inner_texts()
    assert names == ["Kendi koşulların", "Kendi koşulların (gelişmiş)", "Bütün kalıplar"]
    assert app.page.get_attribute('[data-kip="kosul"]', "aria-pressed") == "true"
    for hidden in ("#kosul-giris-bag", "#kosul-cikis-bag", "#kosul-cikis-ekle", "#kosul-gosterge", "#kosul-aralik"):
        assert app.page.is_hidden(hidden), hidden
    app.page.click("#kosul-giris-ekle")
    row = app.page.locator(ENTRY).nth(1)
    assert row.locator("select.islem option").all_inner_texts() == ["büyüktür", "küçüktür"]
    assert row.locator("input.gecikme").first.is_hidden() and row.locator("select.zaman-dilimi").first.is_hidden()
    box = row.locator(".tek-kutu input").first
    pick(box, "macd", "macd:macd")
    assert "MACD" in box.input_value()
    # Yalnız ana ayar görünür; ötekiler düğmeyle açılır.
    left = row.locator(".seri-secici").first
    shown = left.locator("input[data-param]:visible")
    assert shown.count() == 1
    left.get_by_role("button", name="Diğer ayarlar").click()
    assert shown.count() == 3
    row.locator("input.esik").fill("0")
    sent = run(app)
    assert sent["source"] == "kendi" and "return (c1 & c2), ~(c1 & c2)" in sent["code"]
    assert '"macd_fast": 12' in sent["code"] and '"sma_window": 50' in sent["code"]
    assert "hata" not in app.page.inner_text("#aday-tablosu tbody tr[data-aday]").lower()
    app.page.locator(f"{ENTRY} .kural-sil").nth(1).click()
    app.page.locator(f"{ENTRY} .kural-sil").click()  # son koşul silinmez
    assert app.page.locator(ENTRY).count() == 1 and app.page.inner_text("#kosul-hata") == "En az bir koşul olmalı."
    assert app.problems == []


def test_indicator_box_works_with_the_keyboard(app):
    open_rules(app, "kosul")
    box = app.page.locator(f"{ENTRY} .tek-kutu input").first
    before = box.input_value()
    box.click()
    assert app.page.locator(".tek-kutu-listesi .kucuk-baslik").count() > 3  # gruplar görünür
    box.press("Escape")
    assert app.page.locator(".tek-kutu-listesi:visible").count() == 0 and box.input_value() == before
    box.fill("rsi")
    box.press("Enter")
    assert app.page.locator(f"{ENTRY} select.seri").first.input_value() == "rsi:rsi"
    chosen = box.input_value()
    assert chosen != before
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "70"  # eşik göstergenin ölçeğine uyar
    box.fill("yokboylebirsey")
    assert "Eşleşen gösterge yok" in app.page.inner_text(".tek-kutu-listesi:visible")
    app.page.click("#kosul-adi")  # yarım yazı seçimi değiştirmez
    assert box.input_value() == chosen and app.page.locator(f"{ENTRY} select.seri").first.input_value() == "rsi:rsi"
    assert app.problems == []


def test_simple_conditions_move_to_advanced_and_nothing_is_lost(app):
    open_rules(app, "gelismis")
    app.page.locator(f"{ENTRY} input.esik").fill("21")
    app.page.click('[data-kip="kosul"]')
    app.page.click('[data-kip="gelismis"]')  # basitte bir şey değişmedi: gelişmiş form yerinde
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "21"
    app.page.click('[data-kip="kosul"]')
    app.page.locator(f"{ENTRY} input[data-param=window]:visible").fill("33")
    app.page.click('[data-kip="tara"]')
    app.page.click('[data-kip="gelismis"]')
    assert app.page.locator(f"{ENTRY} select.seri").first.input_value() == "close"
    assert app.page.locator(f"{ENTRY} input[data-param=window]:visible").input_value() == "33"
    assert app.page.input_value("#kosul-cikis-bag") == "giris" and app.page.is_hidden("#kosul-cikis-satirlari")
    assert "return (c1), ~(c1)" in run(app)["code"]  # anlam aynı
    # Ayrı çıkış istenince girişin tersiyle başlar.
    app.page.select_option("#kosul-cikis-bag", "veya")
    assert app.page.locator(f"{EXIT} select.islem").input_value() == "<"
    # Taşımadan önceki gelişmiş koşullar geri alınabilir.
    app.page.click('[data-kip="kosul"]')
    app.page.click('[data-kip="gelismis"]')
    assert app.page.locator(f"{EXIT} select.islem").input_value() == "<"
    app.page.click('[data-kip="kosul"]')
    app.page.locator(f"{ENTRY} input[data-param=window]:visible").fill("44")
    app.page.click('[data-kip="gelismis"]')
    assert "taşındı" in app.page.inner_text("#kosul-durum")
    app.open()  # düğme program yeniden açılınca da durur
    app.open_workshop("arastirma")
    app.page.wait_for_selector(ENTRY)
    app.page.click("#kosul-geri")
    assert app.page.is_hidden("#kosul-geri")
    assert app.page.locator(f"{ENTRY} input[data-param=window]:visible").input_value() == "33"
    assert app.problems == []


def test_pattern_with_its_own_exit_opens_in_advanced(app):
    """Ayrı çıkışı olan kalıp basite çevrilirse anlamı değişir: gelişmişte açılır ve söylenir."""
    open_rules(app, "kosul")
    app.page.select_option("#kosul-kalip", "hazir:ortalama-kesisimi")
    assert app.page.get_attribute('[data-kip="kosul"]', "aria-pressed") == "true"
    assert saved(app, "kosullar-basit")["exit"] is None
    app.page.select_option("#kosul-kalip", "hazir:rsi-donusu")
    assert app.page.get_attribute('[data-kip="gelismis"]', "aria-pressed") == "true"
    assert "gelişmiş hâlde açıldı" in app.page.inner_text("#kosul-durum")
    assert app.page.locator(f"{EXIT} input.esik").input_value() == "70"
    app.page.click('[data-kip="kosul"]')
    assert app.page.input_value("#kosul-adi").startswith("Ortalama kesişimi")  # basit form yerinde
    app.page.click("#kosul-kaydet")
    app.open()
    app.open_workshop("arastirma")
    app.page.wait_for_selector(ENTRY)
    app.page.select_option("#kosul-kalip", index=1)  # kendi kalıbı: ayrı çıkışsız saklanır
    assert app.page.get_attribute('[data-kip="kosul"]', "aria-pressed") == "true"
    assert app.problems == []


def test_pattern_opened_from_simple_keeps_the_advanced_conditions(app):
    open_rules(app, "gelismis")
    app.page.locator(f"{ENTRY} input.esik").fill("21")
    app.page.click('[data-kip="kosul"]')
    app.page.locator(f"{ENTRY} input[data-param=window]:visible").fill("33")
    app.page.select_option("#kosul-kalip", "hazir:rsi-donusu")  # gelişmişte açılır
    app.page.locator(f"{EXIT} input.esik").fill("61")
    app.open()  # basitteki eski değişiklik, sonradan düzenlenen kalıbın üstüne yazılmaz
    app.open_workshop("arastirma")
    app.page.wait_for_selector(ENTRY)
    assert app.page.locator(f"{EXIT} input.esik").input_value() == "61"
    app.page.click("#kosul-geri")
    assert app.page.locator(f"{ENTRY} input.esik").input_value() == "21"
    app.page.click('[data-kip="kosul"]')
    assert app.page.locator(f"{ENTRY} input[data-param=window]:visible").input_value() == "33"
    assert app.problems == []


def test_unfinished_row_blocks_the_switch_and_says_why(app):
    open_rules(app, "gelismis")
    app.page.locator(f"{ENTRY} input.esik").fill("")
    app.page.click("#kosul-giris-ekle")
    app.page.click('[data-kip="kosul"]')
    assert app.page.get_attribute('[data-kip="gelismis"]', "aria-pressed") == "true"
    assert app.page.inner_text("#kosul-hata") == "Eşik bir sayı olmalı."
    assert app.page.locator(ENTRY).count() == 2
    app.page.locator(f"{ENTRY} input.esik").first.fill("25")
    app.page.click('[data-kip="kosul"]')
    app.page.click('[data-kip="gelismis"]')
    assert app.page.locator(ENTRY).count() == 2
    assert app.problems == []


def test_settings_top_right_and_test_bottom_right_stay_in_a_small_window(app):
    """G-1645: üç kaynakta da "Ayarlar" sağ üstte, "Test et" formun sağ altında; küçük pencerede ikisi de görünür."""
    open_rules(app)
    app.page.set_viewport_size({"width": 1100, "height": 560})
    for source in ("sablon", "kendi", "gemini"):
        app.page.click(f'#arastirma-kaynak [data-kaynak="{source}"]')
        for top in (0,) if source == "gemini" else (0, 150):  # yapay zekanın formu kısadır, kaymadan sığar
            app.page.evaluate("(top) => { document.getElementById('arastirma').scrollTop = top; }", top)
            page = app.page.locator("#arastirma").bounding_box()
            settings, test = (app.page.locator(s).bounding_box() for s in ("#arastirma-ayarlar-dugmesi", "#arastirma-baslat"))
            for box in (settings, test):
                assert page["y"] <= box["y"] and box["y"] + box["height"] <= 560, (source, top, box)
                assert page["x"] + page["width"] - box["x"] - box["width"] < 40, (source, top, box)
            assert settings["y"] - page["y"] < 40 and test["y"] > settings["y"] + settings["height"]
            on_top = """(id) => { const b = document.getElementById(id).getBoundingClientRect();
                return document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2).closest('button')?.id === id; }"""
            assert app.page.evaluate(on_top, "arastirma-ayarlar-dugmesi") and app.page.evaluate(on_top, "arastirma-baslat")
    assert app.problems == []


def test_long_notes_are_behind_the_sign_and_the_header(app):
    """G-1647: vadeli serisi ve deneme sayısı notları sayfada yer kaplamaz, üzerine gelince okunur."""
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    open_rules(app, "kosul")
    run(app)
    status = app.page.locator("#arastirma-durum")
    assert "nearest contracts" not in status.inner_text() and "Commodities ⚠" in status.inner_text()
    assert "Futures series: CL=F" in status.locator(".uyari-isareti").get_attribute("title")
    assert "Every trial counts" not in app.page.inner_text("#arastirma")
    assert "Every trial counts" in app.page.get_attribute("#aday-tablosu th:nth-child(5)", "title")
    app.page.select_option("#arastirma-evren", "__tur__:endeksler")
    run(app, "__tur__:endeksler")
    assert status.locator(".uyari-isareti").count() == 0  # vadeli yoksa işaret de yok
    assert app.problems == []


def test_old_result_is_marked_until_the_form_is_tested(app):
    """G-1646: durum satırı ekrandaki sonucun formdaki seçimle çıkmadığını belli eder."""
    open_rules(app, "kosul")
    assert app.page.is_hidden("#arastirma-amac-notu")
    run(app)
    status = app.page.locator("#arastirma-durum")
    assert "Önceki test" not in status.inner_text()
    app.page.select_option("#arastirma-evren", "BIST30")
    assert status.inner_text().startswith("Önceki test") and "Evren: Emtia" in status.inner_text()
    app.page.select_option("#arastirma-evren", "Emtia")
    assert "Önceki test" not in status.inner_text()
    app.open()
    app.open_workshop("arastirma")
    app._wait("() => document.getElementById('arastirma-durum').textContent.includes('Önceki test')", None, 10_000,
              "Eski sonuç belli edilmedi")
    assert app.problems == []


def test_new_indicators_are_found_and_tested_in_simple_conditions(app):
    """G-1690, G-1691: yeni göstergelerin çıktıları basit koşulda aranır, seçilir ve test edilir."""
    open_rules(app, "kosul")
    pick(app.page.locator(f"{ENTRY} .tek-kutu input").first, "ortalamaya uzaklık", "ortalama_uzaklik:ortalama_uzaklik")
    app.page.locator(f"{ENTRY} input.esik").first.fill("0")
    app.page.click("#kosul-giris-ekle")
    row = app.page.locator(ENTRY).nth(1)
    pick(row.locator(".tek-kutu input").first, "kaçıncı işlem", "takvim:ay_gunu")
    row.locator("input.esik").fill("3")
    sent = run(app)
    assert "ortalama_uzaklik(" in sent["code"] and "takvim(" in sent["code"] and "ay_gunu" in sent["code"]
    assert app.page.locator("#aday-tablosu tbody tr[data-aday]").count() == 1
    assert app.problems == []


def set_bar(app, bar):
    app.page.click(f'#arastirma-mum [data-mum="{bar}"]')


def pressed(app):
    return app.page.get_attribute('#arastirma-mum button[aria-pressed="true"]', "data-mum")


def choose_crypto(app):
    app.page.select_option("#arastirma-evren", "__secim__")
    while (chips := app.page.locator("#arastirma-secilenler .secilen-sembol button")).count():
        chips.first.click()
    app.page.select_option("#arastirma-sembol", "BTCUSDT")
    app.page.click("#arastirma-sembol-ekle")


def test_symbols_and_candles_are_below_the_conditions_under_one_line(app):
    """G-1712: çizgi koşulların üstünden başlar; altında koşullar, sonra semboller ve yanında mum seçimi."""
    open_rules(app, "kosul")
    top = {name: app.page.locator(name).bounding_box()["y"] for name in
           ("#kosul-kip", ".test-girdileri", "#kosul-formu", "#arastirma-evren-satiri", "#arastirma-baslat")}
    assert sorted(top, key=top.get) == list(top)
    assert app.page.evaluate("() => getComputedStyle(document.querySelector('.test-girdileri')).borderTopWidth") == "1px"
    bars, symbols = (app.page.locator(name).bounding_box() for name in ("#arastirma-mum", "#arastirma-evren"))
    assert bars["x"] > symbols["x"] and abs(bars["y"] - symbols["y"]) < 20
    app.page.hover("#arastirma-mum .soru")
    tip = app.page.locator("#arastirma-mum .soru-metin")
    assert tip.is_visible()
    box = tip.bounding_box()
    size = app.page.viewport_size
    assert box["y"] >= 0 and box["x"] >= 0 and box["x"] + box["width"] <= size["width"]
    for source, area in (("kendi", "#arastirma-kod-satiri"), ("gemini", "#arastirma-evren-satiri")):
        app.page.click(f'#arastirma-kaynak [data-kaynak="{source}"]')
        assert app.page.is_hidden("#kosul-kip") and app.page.is_visible(area) and app.page.is_visible("#arastirma-mum")
    assert app.problems == []


def test_weekly_candles_are_tested_and_remembered(app):
    open_rules(app, "kosul")
    assert pressed(app) == "1d"
    set_bar(app, "1w")
    sent = run(app)
    assert sent["timeframe"] == "1w"
    status = app.page.locator("#arastirma-durum")
    assert "Haftalık" in status.inner_text() and "Önceki test" not in status.inner_text()
    app.page.click("#aday-tablosu tbody tr[data-aday]")
    assert "haftanın son işlem gününün kapanışında" in app.page.inner_text("#aday-detay")
    assert app.page.inner_text("#aday-kodu").startswith("# Mum: 1w")
    assert app.page.locator("#aday-detay button", has_text="Başka sembollerde test et").is_enabled()
    set_bar(app, "1d")
    assert status.inner_text().startswith("Önceki test")  # mum değişince sonuç eski sayılır
    set_bar(app, "1w")
    app.open()
    app.open_workshop("arastirma")
    app._wait("() => document.querySelector('#arastirma-mum [data-mum=\"1w\"]').getAttribute('aria-pressed') === 'true'",
              None, 10_000, "Mum seçimi hatırlanmadı")
    assert app.problems == []


def test_weekly_candidate_stays_weekly_in_the_cross_test_and_the_saved_list(app):
    """G-1774: aday kaydedilir, çapraz teste gider, atölyede açılır; hepsinde ölçüldüğü mumla."""
    open_rules(app, "kosul")
    set_bar(app, "1w")
    run(app)
    app.page.click("#aday-tablosu tbody tr[data-aday]")
    app.page.fill("#aday-kayit-adi", "Haftalık aday")
    app.page.click("#aday-kaydet")
    app._wait("() => document.querySelector('#kayitli-fikirler tbody').textContent.includes('haftalık')", None, 10_000,
              "Kayıtlı stratejide mum yazmıyor")
    app.page.click("#aday-detay button:has-text('Başka sembollerde test et')")
    app.page.wait_for_selector("#capraz-listeler input")
    for box in app.page.locator("#capraz-listeler input").all():
        box.set_checked(box.get_attribute("value") == "Emtia")
    with app.page.expect_request("**/api/strategy/batch") as sent:
        app.page.click("#capraz-baslat")
    assert "# Mum: 1w\n" in sent.value.post_data_json["code"]
    app._wait("() => document.getElementById('capraz-notlar').textContent.includes('Haftalık mum')", None, 60_000,
              "Çapraz test haftalık çalışmadı")
    app.open_workshop("arastirma")
    app.page.click("#aday-detay button:has-text('Atölyede aç')")
    assert app.page.evaluate("() => document.getElementById('strateji-mum').value") == "1w"
    assert app.problems == []


def test_hourly_code_is_never_tested_on_daily_candles(app):
    """G-1774: saatlik yazılmış kod kripto olmayan sembolde günlüğe dönmez; Günlük'e basınca koddaki mum da değişir."""
    app.open()
    app.open_workshop("arastirma")
    app.page.click('#arastirma-kaynak [data-kaynak="kendi"]')
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.fill("#arastirma-kodu", '# Mum: 4h\n@strateji(ad="Dört saat")\ndef k(f, g, p):\n    ust = f.close > g.sma(20)\n    return ust, ~ust\n')
    app.page.click("#arastirma-baslat")
    assert "saatlik mumla çalışıyor" in app.page.inner_text("#arastirma-durum")
    app.page.click('#arastirma-kaynak [data-kaynak="sablon"]')
    set_bar(app, "1w")  # kalıpların mumu; öbür kaynakta duran koda dokunmaz
    app.page.click('#arastirma-kaynak [data-kaynak="kendi"]')
    assert app.page.input_value("#arastirma-kodu").startswith("# Mum: 4h\n")
    app.page.fill("#arastirma-kodu", "# Mum: 1w\nx = 1\n")
    assert pressed(app) == "1w"
    app.page.select_option("#arastirma-kod-ornek", "0")
    assert pressed(app) == "1d"  # örnekler günlük mum için yazıldı
    app.page.fill("#arastirma-kodu", "# Mum: 1w\n@strateji(ad='x')\n")
    set_bar(app, "1d")
    assert app.page.input_value("#arastirma-kodu").startswith("@strateji")
    assert app.problems == []


def test_hourly_candles_open_only_for_crypto(app):
    """G-1711: saatlik veri geliştirme döneminde yalnız kriptoda var; başka sembolde seçilemez, kriptoda çalışır."""
    open_rules(app, "kosul")
    app.page.select_option("#arastirma-evren", "Emtia")
    hourly = app.page.locator('#arastirma-mum [data-mum="4h"]')
    assert hourly.is_disabled() and "kripto" in hourly.get_attribute("title")
    choose_crypto(app)
    set_bar(app, "4h")
    app.page.select_option("#arastirma-evren", "Emtia")
    assert pressed(app) == "1d"
    app.page.select_option("#arastirma-evren", "__secim__")
    assert pressed(app) == "4h"  # kripto yeniden seçilince seçim geri gelir
    sent = run(app, "__secim__")
    assert sent["timeframe"] == "4h" and sent["symbols"] == ["BTCUSDT"]
    app.page.click("#aday-tablosu tbody tr[data-aday]")
    assert "sonraki mumun açılışı" in app.page.inner_text("#arastirma-durum")
    detail = app.page.locator("#aday-detay")
    assert "4 saatlik mum" in detail.inner_text() and detail.locator("button", has_text="Final").count() == 0
    app.open_workshop("gecmis")
    app.page.locator("#gecmis-zayiflar").check()
    app._wait("() => document.getElementById('gecmis-tablosu').textContent.includes('4 saat')", None, 10_000,
              "Geçmişte mum boyu yazmıyor")
    assert app.problems == []
