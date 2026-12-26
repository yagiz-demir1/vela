"""G-099: Yapay zeka araştırması sayfası tarayıcı testleri (sahte model: tests/tarayici/sunucu.py).

Sahte veride (2023-01 … 2026-11) final sınırı kayan 2 yıl; geliştirme dönemi ~2 yıl, kayan pencere (3/1 yıl) için
kısa. Kod gerçekten ayrı süreçte çalışır.
"""

import re

RESEARCH_TIMEOUT = 90_000


def open_research(app):
    app.open()
    app.open_workshop("arastirma")
    assert app.page.is_visible("#arastirma") and not app.page.is_visible("#grafik")
    app._wait("() => document.querySelectorAll('#arastirma-evren option').length > 0", None, 10_000,
              "Evren listesi gelmedi")


def run_research(app, request="Emtialarda trend takip eden stratejiler bul", budget=3):
    app.page.fill("#arastirma-istegi", request)
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.fill("#arastirma-butce", str(budget))
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.text_content("#arastirma-durum")


def select_row(app, name):
    app.page.click(f'#aday-tablosu tbody tr:has-text("{name}")')
    app._wait("(n) => document.getElementById('aday-detay').innerText.includes(n)", name, 5_000, f"{name} seçilmedi")


def test_research_runs_and_shows_candidates_and_details(app):
    open_research(app)
    options = app.page.locator("#arastirma-evren option").all_inner_texts()
    assert any("BIST30" in option for option in options) and any("Emtia" in option for option in options)
    run_research(app)

    status = app.page.text_content("#arastirma-durum")
    assert "Deneme3 / 3" in status and "geliştirme" in status and "sahte model" in status
    assert "Model istekleri: 1 · tahmini ≈ 1,23 ¢" in status  # G-808
    assert "Hatalı aday0 / 3" in status  # G-811
    rows = app.page.locator("#aday-tablosu tbody tr[data-aday]")  # karşılaştırma satırları (G-123) ayrı sayılır
    assert rows.count() == 3
    header = app.page.inner_text("#aday-tablosu thead")
    for text in ("Aday strateji", "Sharpe", "Al-tut'a fark", "Kayan pencere", "Şans olasılığı", "Karar"):
        assert text in header

    select_row(app, "Ortalama üstü")
    detail = app.page.inner_text("#aday-detay")
    assert "@strateji" in app.page.inner_text("#aday-kodu")
    for text in ("Geleceğe bakma testi geçti", "Kayan pencere", "Şansla çıkma olasılığı", "Aynı piyasa riskindeki al-tut", "deneme", "Final dönem"):
        assert text in detail, text
    app.page.wait_for_selector("#aday-grafigi canvas")
    assert app.problems == []


def test_lookahead_candidate_cannot_go_to_final(app):
    open_research(app)
    run_research(app)
    assert "Geleceğe bakıyor" in app.page.inner_text('#aday-tablosu tbody tr:has-text("Yarını bilen")')
    select_row(app, "Yarını bilen")
    assert app.page.is_disabled("#final-test-et")
    assert "geleceğe bakıyor" in app.page.inner_text("#aday-detay").lower()
    assert app.problems == []


def test_final_test_needs_two_presses_and_runs_once(app):
    open_research(app)
    run_research(app)
    select_row(app, "RSI dönüşü")
    app.page.click("#final-test-et")
    assert app.page.get_attribute("#final-test-et", "data-onay") == "bekliyor"
    app.page.click("#final-test-et")
    app._wait("() => document.getElementById('aday-detay').innerText.includes('Final dönem (')", None, 60_000,
              "Final sonucu görünmedi")
    assert app.page.is_disabled("#final-test-et")
    assert app.problems == []


def test_open_in_workshop_puts_code_into_strategy_panel(app):
    open_research(app)
    run_research(app)
    select_row(app, "RSI dönüşü")
    app.page.click("#atolyede-ac")
    assert app.page.is_visible("#grafik") and not app.page.is_visible("#arastirma")
    assert 'ad="RSI dönüşü"' in app.page.input_value("#strateji-kodu")
    assert app.problems == []


def test_back_button_returns_to_chart(app):
    open_research(app)
    app.page.click("#sayfa-anasayfa")
    assert app.page.is_visible("#grafik") and not app.page.is_visible("#arastirma")
    assert app.problems == []


def test_research_uses_panel_assumptions_and_compares_with_and_without_interest(app):
    """G-123: araştırma strateji panelinin varsayımlarını kullanır; her adayın faizsiz hesabı alt satırda görünür."""
    import os
    from pathlib import Path

    (Path(os.environ["VELA_FAIZ_DIR"]) / "USD.csv").write_text("date,annual_pct\n2010-01-01,5.0\n", encoding="utf-8")
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.url.endswith("/api/research/start") else None)
    open_research(app)
    app.page.click("#arastirma-ayarlar-dugmesi")
    assert "aynı gün kapanışı" in app.page.inner_text("#arastirma-varsayim-ozeti")
    assert "nakit faizli" in app.page.inner_text("#arastirma-varsayim-ozeti")
    app.page.click("#arastirma-ayarlar-dugmesi")  # run_research ayarları yeniden açar
    run_research(app)
    assert bodies[-1]["assumptions"] == {"execution": "close", "borrow_bps": 0, "currency": "local", "cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}
    status = app.page.text_content("#arastirma-durum")
    assert "Varsayımlar: aynı gün kapanışı · nakit faizli" in status

    evaluated = app.page.locator("#aday-tablosu tbody tr[data-aday]").count()
    compared = app.page.locator("#aday-tablosu tbody tr.karsilastirma-satiri")
    assert evaluated == 3 and compared.count() >= 2  # hatalı ya da geleceğe bakan adayın da hesabı varsa satırı olur
    assert "faizsiz hesap" in compared.first.inner_text()

    select_row(app, "Ortalama üstü")
    detail = app.page.inner_text("#aday-detay")
    assert "Faizsiz hesapla: getiri" in detail  # "ertesi günün kapanışında" notu sadece açılış varsayımında

    app.page.uncheck("#arastirma-karsilastir")
    assert app.page.locator("#aday-tablosu tbody tr.karsilastirma-satiri").count() == 0
    assert app.page.locator("#aday-tablosu tbody tr[data-aday]").count() == 3
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_selector("#arastirma", state="visible")  # yenilemede açık sayfa geri gelir
    app._wait("() => document.querySelectorAll('#aday-tablosu tbody tr[data-aday]').length === 3", None, 15_000,
              "Son araştırma yeniden yüklenmedi")
    assert not app.page.is_checked("#arastirma-karsilastir")  # seçim tarayıcıda saklanır
    assert app.page.locator("#aday-tablosu tbody tr.karsilastirma-satiri").count() == 0
    app.page.check("#arastirma-karsilastir")
    assert app.page.locator("#aday-tablosu tbody tr.karsilastirma-satiri").count() >= 2

    # Varsayım araştırma sayfasından da değiştirilebilir (aynı pencere); özet güncellenir.
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.click("#arastirma-varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    app.page.select_option("#varsayim-nakit", "none")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert "nakit faizli" not in app.page.inner_text("#arastirma-varsayim-ozeti")
    assert app.problems == []


def pad_to_twenty_candidates(route):
    """Uzun liste için 20 strateji üretip test ettirmek 12 sn sürüyordu; ölçülen şey sayfanın yerleşimi olduğu için
    oturum cevabındaki adaylar kopyalanarak 20'ye tamamlanır (13.12, G-700)."""
    response = route.fetch()
    data = response.json()
    if isinstance(data, dict) and data.get("candidates"):
        real = list(data["candidates"])
        for number in range(20 - len(real)):
            data["candidates"].append({**real[number % len(real)], "id": 90_000 + number, "name": f"kopya_{number}"})
    route.fulfill(response=response, json=data)


def test_long_candidate_list_scrolls_to_the_last_row(app):
    """12.12 (Yağız): çok adayda tablo alttan kesiliyordu, kolon kaymıyordu; sağ paneldeki kod ve grafik de eziliyordu."""
    app.page.route(re.compile(r"/api/research/\d+$"), pad_to_twenty_candidates)
    open_research(app)
    run_research(app)
    assert app.page.locator("#aday-tablosu tbody tr[data-aday]").count() == 20
    app.page.click("#aday-tablosu tbody tr[data-aday]")
    app.page.wait_for_selector("#aday-grafigi canvas")
    sizes = app.page.evaluate("""() => {
        const column = document.querySelector('#arastirma .aday-kolonu');
        const frame = column.querySelector('.tablo-cercevesi');
        return {frame: [frame.clientHeight, frame.scrollHeight], column: [column.clientHeight, column.scrollHeight],
                chart: document.getElementById('aday-grafigi').getBoundingClientRect().height};
    }""")
    assert sizes["frame"][1] <= sizes["frame"][0] + 1, sizes  # tablo çerçevesi içeriğini kesmiyor
    assert sizes["column"][1] > sizes["column"][0], sizes  # uzun liste kolonu kaydırılabilir yapıyor
    assert abs(sizes["chart"] - 150) < 2, sizes  # sağ paneldeki grafik ezilmiyor
    app.page.hover("#arastirma .aday-kolonu")
    app.page.mouse.wheel(0, 5000)
    app._wait("""() => { const c = document.querySelector('#arastirma .aday-kolonu');
        const last = c.querySelector('#aday-tablosu tbody tr:last-child').getBoundingClientRect();
        return last.bottom <= c.getBoundingClientRect().bottom + 1; }""", None, 5_000, "Son aday satırına inilemedi")


def add_failed_candidate(route):
    """Sahte model hatalı aday üretmez: oturum cevabının başına hatalı bir aday eklenir (sıralamada hep en altta)."""
    response = route.fetch()
    data = response.json()
    if isinstance(data, dict) and data.get("candidates"):
        data["candidates"].insert(0, {**data["candidates"][0], "id": 99_999, "name": None, "error": "SyntaxError",
                                      "result": None, "chance_p": None, "edge": None, "decision": "hata"})
    route.fulfill(response=response, json=data)


def mark_first_as_smoothed(route):
    """G-1030: engelden önce eklenmiş, OECD güven serisi kullanan aday (yenisi testte hata verir)."""
    response = route.fetch()
    data = response.json()
    if isinstance(data, dict) and data.get("candidates"):
        data["candidates"][0].update(name="eski_guven", smoothed=["tuketici_guveni_de"], decision="geleceğe bakıyor")
    route.fulfill(response=response, json=data)


def test_old_candidate_with_a_smoothed_series_says_why_it_is_invalid(app):
    app.page.route(re.compile(r"/api/research/\d+$"), mark_first_as_smoothed)
    open_research(app)
    run_research(app)
    select_row(app, "eski_guven")
    detail = app.page.inner_text("#aday-detay")
    assert "tuketici_guveni_de serisinin geçmiş değerleri sonradan değişiyor" in detail
    assert "Geleceğe bakma testi geçti" not in detail
    assert app.page.is_disabled("#final-test-et")


def table_order(app):
    return app.page.evaluate("""() => [...document.querySelectorAll('#aday-tablosu tbody tr')].map((row) =>
        row.dataset.aday ? `${row.dataset.aday}:${row.cells[1].innerText}` : `+${row.dataset.karsilastirma}`)""")


def sharpe_of(entry):
    return float(entry.split(":")[1].replace(",", "."))


def test_candidate_table_sorts_by_column_and_keeps_failed_last(app):
    """12.12 (Yağız): aday tablosu sütun başlığına tıklayınca sıralanır; hatalı aday en altta, karşılaştırma satırı
    adayının altında kalır."""
    app.page.route(re.compile(r"/api/research/\d+$"), add_failed_candidate)
    open_research(app)
    run_research(app)
    app.page.check("#arastirma-karsilastir")
    header = app.page.locator("#aday-tablosu thead th", has_text="Sharpe").first

    header.click()
    order = table_order(app)
    main_rows = [entry for entry in order if not entry.startswith("+")]
    assert main_rows[-1] == "99999:–", order
    values = [sharpe_of(entry) for entry in main_rows[:-1]]
    assert values == sorted(values, reverse=True), order
    assert app.page.get_attribute("#aday-tablosu thead th:nth-child(2)", "aria-sort") == "descending"
    for index, entry in enumerate(order):  # karşılaştırma satırı hemen kendi adayının altında
        if entry.startswith("+"):
            assert order[index - 1].split(":")[0] == entry[1:], order

    header.click()
    main_rows = [entry for entry in table_order(app) if not entry.startswith("+")]
    assert main_rows[-1] == "99999:–", main_rows
    values = [sharpe_of(entry) for entry in main_rows[:-1]]
    assert values == sorted(values), main_rows
    assert app.page.get_attribute("#aday-tablosu thead th:nth-child(2)", "aria-sort") == "ascending"

    app.page.locator("#aday-tablosu thead th", has_text="Karar").click()  # karar: hazır > zayıf > geleceğe bakıyor > hata
    decisions = app.page.locator("#aday-tablosu tbody tr[data-aday] td.karar").all_inner_texts()
    rank = {"Final testine hazır": 0, "Zayıf": 1, "Geleceğe bakıyor": 2, "Hata": 3}
    assert [rank[d] for d in decisions] == sorted(rank[d] for d in decisions), decisions
    assert app.problems == []


# --- G-570: tek ya da birkaç hisseyi aramayla seçme ---


def test_research_runs_on_picked_stocks_and_remembers_them(app):
    open_research(app)
    assert app.page.is_visible("#arastirma-evren")  # Ayarlar açılmadan görünür
    assert not app.page.is_visible("#arastirma-secim")
    app.page.select_option("#arastirma-evren", "__secim__")
    app._wait("() => document.querySelectorAll('#arastirma-sembol option').length > 100", None, 10_000, "Semboller gelmedi")
    app.page.fill("#arastirma-istegi", "Bu hissede trend takip eden stratejiler bul")
    app.page.click("#arastirma-baslat")  # sembol yokken başlamaz
    assert "en az bir hisse" in app.page.text_content("#arastirma-durum")
    app.page.fill("#arastirma-sembol-ara", "thy")
    app.page.press("#arastirma-sembol-ara", "Enter")
    app.page.fill("#arastirma-sembol-ara", "asels")
    app.page.click("#arastirma-sembol-ekle")
    app.page.fill("#arastirma-sembol-ara", "asels")
    app.page.click("#arastirma-sembol-ekle")  # ikinci kez eklenmez
    chips = app.page.locator("#arastirma-secilenler .secilen-sembol")
    assert [chips.nth(i).get_attribute("data-sembol") for i in range(chips.count())] == ["THYAO.IS", "ASELS.IS"]
    app.page.click('#arastirma-secilenler [data-sembol="ASELS.IS"] button')
    assert chips.count() == 1
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.fill("#arastirma-butce", "2")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.text_content("#arastirma-durum")
    assert "Evren: THYAO.IS" in app.page.text_content("#arastirma-durum")
    # Yeniden açılınca seçim yerinde
    app.open()
    if not app.page.is_visible("#arastirma"):
        app.open_workshop("arastirma")
    app._wait("() => document.querySelectorAll('#arastirma-secilenler .secilen-sembol').length === 1", None, 10_000,
              "Seçim geri gelmedi")
    assert app.page.input_value("#arastirma-evren") == "__secim__"


def test_detailed_report_and_maximize(app):
    """G-770: seçili adayın ayrıntılı raporu (ölçüler, yıllar, kayan pencere, semboller) ve "Büyüt" / Esc."""
    open_research(app)
    run_research(app)
    select_row(app, "Ortalama üstü")
    report = app.page.inner_text("#aday-raporu")
    for text in ("Fikir ve kurallar", "Özet ölçüler", "Yıllık getiri", "En büyük düşüş", "Kazanan işlem oranı", "En iyi 5 işlem olmadan getiri",
                 "Piyasada kalma", "Yıllara göre getiri", "Sembollere göre", "n = 50"):
        assert text in report, text
    assert app.page.locator("#aday-raporu .rapor-yillar tbody tr").count() >= 2
    assert app.page.locator("#aday-raporu .rapor-semboller tbody tr").count() >= 2

    narrow = app.page.locator("#aday-detay").bounding_box()["width"]
    app.page.click("#rapor-buyut")
    assert not app.page.is_visible("#aday-tablosu")
    assert app.page.locator("#aday-detay").bounding_box()["width"] > 2 * narrow
    assert app.page.get_attribute("#rapor-buyut", "aria-pressed") == "true"
    app.page.keyboard.press("Escape")
    assert app.page.is_visible("#aday-tablosu")
    assert app.page.get_attribute("#rapor-buyut", "aria-pressed") == "false"
    app.page.click("#rapor-buyut")  # büyükken sayfadan çıkılırsa dönüşte tablo ve üst kısım görünür
    app.page.click("#atolyede-ac")
    app.open_workshop("arastirma")
    assert app.page.is_visible("#aday-tablosu") and app.page.is_visible("#arastirma-baslat")
    assert app.problems == []


def test_save_candidate_with_name_and_send_to_cross_test(app):
    """G-771: aday adlandırılıp kaydedilir, "Kayıtlı stratejiler"de birikir ve keşif listesiyle Çapraz teste gider."""
    open_research(app)
    run_research(app)
    select_row(app, "Ortalama üstü")
    app.page.fill("#aday-kayit-adi", "Benim ortalama fikrim")
    app.page.click("#aday-kaydet")
    row = app.page.locator('#kayitli-fikirler tbody tr[data-kayit="benim-ortalama-fikrim"]')
    row.wait_for()
    assert "Emtia" in row.inner_text() and "Kaydedildi: Benim ortalama fikrim" in app.page.inner_text("#aday-kayit-durum")

    row.locator("button", has_text="Çapraz test").click()
    app._wait("() => document.getElementById('capraz-strateji').value === 'kayit:benim-ortalama-fikrim'", None, 10_000,
              "Kayıtlı strateji çapraz testte seçili değil")
    assert app.page.is_visible("#capraz-kesif") and "Emtia" in app.page.inner_text("#capraz-kesif")
    assert app.problems == []


def test_research_on_the_index_itself_is_a_separate_choice(app):
    """G-805 (Yağız 18.12): listenin hisseleri yerine endeksin kendisinde test ayrı bir seçenek; varsayılan değişmez."""
    open_research(app)
    assert app.page.input_value("#arastirma-evren") == "BIST30"  # varsayılan aynı
    group = app.page.locator('#arastirma-evren optgroup[data-grup="endeks"] option')
    values = [group.nth(i).get_attribute("value") for i in range(group.count())]
    assert "__endeks__:NASDAQ100" in values and not any(v.endswith(":Emtia") for v in values)
    assert "^NDX" not in app.page.inner_text("#arastirma-endeks-notu")  # G-806: hisse listesinde iyimserlik uyarısı var
    app.page.select_option("#arastirma-evren", "__endeks__:NASDAQ100")
    assert "^NDX" in app.page.inner_text("#arastirma-endeks-notu")  # al-tut endeksin kendisi; temettü notu
    app.page.fill("#arastirma-istegi", "Endekste düşüşte nakde geçen stratejiler bul")
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.fill("#arastirma-butce", "2")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.text_content("#arastirma-durum")
    assert "Evren: NASDAQ100 endeksi (^NDX)" in app.page.text_content("#arastirma-durum")
    app.open()  # seçim saklanır
    if not app.page.is_visible("#arastirma"):
        app.open_workshop("arastirma")
    app._wait("() => document.getElementById('arastirma-evren').value === '__endeks__:NASDAQ100'", None, 10_000,
              "Endeks seçimi geri gelmedi")


def test_research_by_asset_type_and_stock_list_warning(app):
    """G-806 (Yağız 18.12): hisse listesi yerine varlık türü (endeksler, emtialar, vadeliler) sabit sepet olarak seçilir;
    hisse listesi seçiliyken bugünkü üyelerin iyimser sonuç verdiği yazılır."""
    open_research(app)
    group = app.page.locator('#arastirma-evren optgroup[data-grup="tur"] option')
    values = [group.nth(i).get_attribute("value") for i in range(group.count())]
    assert values == ["__tur__:endeksler", "__tur__:emtialar", "__tur__:vadeliler"]
    note = app.page.inner_text("#arastirma-endeks-notu")  # varsayılan BIST30: geçmişi var, 2017 öncesi tahmin (G-995)
    assert note == "Her hisse sadece endekste olduğu günlerde sayılır."  # G-1645: ayrıntı üzerine gelince
    detail = app.page.get_attribute("#arastirma-endeks-notu", "title")
    assert "01.07.2017 öncesi tahmin" in detail and "iyimser" in detail
    app.page.select_option("#arastirma-evren", "FTSE100")  # üyelik geçmişi olmayan liste: uyarı görünür
    assert "NVDA" in app.page.inner_text("#arastirma-endeks-notu") and not app.page.get_attribute("#arastirma-endeks-notu", "title")
    app.page.select_option("#arastirma-evren", "DAX40")  # G-1032: üyelik geçmişi olan liste
    note = app.page.inner_text("#arastirma-endeks-notu")
    detail = app.page.get_attribute("#arastirma-endeks-notu", "title")
    assert "sadece endekste olduğu günlerde" in note and "2000" in detail and "tahmin" not in detail
    app.page.select_option("#arastirma-evren", "__endeks__:DAX40")
    assert "temettüler dahil." in app.page.inner_text("#arastirma-endeks-notu")  # DAX getiri endeksidir
    assert "Veri 1987'den başlar" in app.page.inner_text("#arastirma-endeks-notu")  # G-1033
    app.page.select_option("#arastirma-evren", "Emtia")
    assert not app.page.is_visible("#arastirma-endeks-notu")
    app.page.select_option("#arastirma-evren", "__tur__:vadeliler")
    note = app.page.inner_text("#arastirma-endeks-notu")
    assert "sabit" in note and "vade" in note.lower()
    app.page.fill("#arastirma-istegi", "Trendde kalan, düşüşte nakde geçen stratejiler bul")
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.fill("#arastirma-butce", "2")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.text_content("#arastirma-durum")
    assert "Evren: Vadeliler (" in app.page.text_content("#arastirma-durum")
    app.open()  # seçim saklanır
    if not app.page.is_visible("#arastirma"):
        app.open_workshop("arastirma")
    app._wait("() => document.getElementById('arastirma-evren').value === '__tur__:vadeliler'", None, 10_000,
              "Varlık türü seçimi geri gelmedi")
    assert app.problems == []


def test_template_source_runs_without_key_labels_candidates_and_is_remembered(app):
    """G-810: "Kalıplarla backtest" (hazır şablonlar) seçiliyken istek ve anahtar istenmez; adaylar "Şablon" etiketli;
    seçim sayfa yenilenince kalır."""
    open_research(app)
    app.page.click('#arastirma-kaynak [data-kaynak="sablon"]')
    app.page.click('#kosul-kip [data-kip="tara"]')  # G-1642: varsayılan "Kendi koşulların"
    assert app.page.is_hidden("#anahtar-uyarisi")
    # İstek yalnız yapay zekaya yazılır: kutu gizli, önceden yazılmış yazı teste ad olarak gitmez.
    assert app.page.is_hidden("#arastirma-istegi")
    assert app.page.inner_text("#arastirma-baslat") == "Kalıpları test et"
    app.page.evaluate("() => { document.getElementById('arastirma-istegi').value = 'eski istek'; }")
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.fill("#arastirma-butce", "3")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    with app.page.expect_request("**/api/research/start") as sent:
        app.page.click("#arastirma-baslat")
    assert sent.value.post_data_json["request"] == ""
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Şablon taraması bitmedi")
    status = app.page.text_content("#arastirma-durum")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", status
    assert "Kaynak: kalıplarla backtest" in status and "Model" not in status  # G-903: model çağrılmaz
    labels = app.page.locator("#aday-tablosu tbody tr[data-aday] .kaynak-etiketi").all_inner_texts()
    assert labels == ["Şablon"] * 3

    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("arastirma")
    assert app.page.get_attribute('#arastirma-kaynak [data-kaynak="sablon"]', "aria-pressed") == "true"
    assert app.problems == []


# --- G-827: "Kendi seçimim" listesi varlık türüne göre gruplu; tek vadeli seçilebilir ---


def test_own_pick_groups_symbols_by_asset_type_and_runs_on_a_future(app):
    open_research(app)
    own = app.page.locator('#arastirma-evren option[value="__secim__"]').inner_text()
    assert "hisse" in own and "vadeli" in own and "endeks" in own
    app.page.select_option("#arastirma-evren", "__secim__")
    app._wait("() => document.querySelectorAll('#arastirma-sembol option').length > 100", None, 10_000, "Semboller gelmedi")
    groups = app.page.eval_on_selector_all("#arastirma-sembol optgroup", "gs => gs.map(g => g.label)")
    # Bütün emtialar vadeli sözleşme (`=F`): Emtialar grubu boş kalır ve gösterilmez
    assert groups[:5] == ["Hisseler", "Vadeliler", "Endeksler", "Fonlar", "Döviz"], groups
    group_of = "(s) => document.querySelector(`#arastirma-sembol option[value=\"${s}\"]`).parentElement.label"
    assert app.page.evaluate(group_of, "CL=F") == "Vadeliler"
    assert app.page.evaluate(group_of, "THYAO.IS") == "Hisseler"
    assert app.page.evaluate(group_of, "^GSPC") == "Endeksler"
    assert app.page.evaluate(group_of, "GC=F") == "Vadeliler"  # vadeli sözleşme: emtia da olsa vadeliler grubunda
    app.page.fill("#arastirma-sembol-ara", "CL=F")
    app.page.click("#arastirma-sembol-ekle")
    chips = app.page.locator("#arastirma-secilenler .secilen-sembol")
    assert [chips.nth(i).get_attribute("data-sembol") for i in range(chips.count())] == ["CL=F"]
    app.page.fill("#arastirma-istegi", "Petrolde trend takip eden stratejiler bul")
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.fill("#arastirma-butce", "1")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    with app.page.expect_request(lambda r: r.url.endswith("/api/research/start")) as started:
        app.page.click("#arastirma-baslat")
    assert started.value.post_data_json["symbols"] == ["CL=F"]
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert "Evren: CL=F" in app.page.text_content("#arastirma-durum")
    assert app.problems == []


# --- G-828: kendi yazdığın strateji ("Kendi stratejini yaz") ---

OWN_CODE = ('# Kendi fikrim: fiyat 30 günlük ortalamanın üstündeyken içeride\n'
            '@strateji(ad="Benim ortalamam", parametreler={"n": 30})\n'
            'def benim(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n')


def test_own_code_source_loads_a_saved_strategy_and_tests_it(app):
    """G-828: "Kendi yazdığım strateji" seçilince kod alanı görünür, anahtar istenmez; kayıtlı strateji yüklenir;
    tek aday "Kendi" etiketiyle çıkar; kod ve seçim sayfa yenilenince kalır."""
    open_research(app)
    saved = app.page.evaluate("""async (code) => (await fetch('/api/strategies', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code, overwrite: true})})).status""",
                              OWN_CODE)
    assert saved == 200
    assert app.page.is_hidden("#arastirma-kod-satiri")
    app.page.click('#arastirma-kaynak [data-kaynak="kendi"]')
    assert app.page.is_visible("#arastirma-kodu") and app.page.is_hidden("#anahtar-uyarisi")
    app.page.fill("#arastirma-kodu", "")
    assert app.page.is_hidden("#arastirma-istegi")  # kendi kodunda istek yok
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.click("#arastirma-baslat")  # kod yokken başlamaz
    assert "kod" in app.page.text_content("#arastirma-durum").lower()
    app._wait("() => [...document.querySelectorAll('#arastirma-kod-yukle option')].some(o => o.text.includes('Benim ortalamam'))",
              None, 10_000, "Kayıtlı strateji listede yok")
    label = app.page.locator('#arastirma-kod-yukle option:has-text("Benim ortalamam")').get_attribute("value")
    app.page.select_option("#arastirma-kod-yukle", label)
    app._wait("() => document.getElementById('arastirma-kodu').value.includes('Benim ortalamam')", None, 10_000,
              "Kod yüklenmedi")
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Test bitmedi")
    status = app.page.text_content("#arastirma-durum")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", status
    assert "kendi stratejin" in status and "Deneme1 / 1" in status
    rows = app.page.locator("#aday-tablosu tbody tr[data-aday]")
    assert rows.count() == 1 and "Benim ortalamam" in rows.inner_text()
    assert rows.locator(".kaynak-etiketi").inner_text() == "Kendi"
    assert "Kendi fikrim" in app.page.inner_text("#aday-detay")  # rapor ve kod aynı yerde

    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("arastirma")
    assert app.page.get_attribute('#arastirma-kaynak [data-kaynak="kendi"]', "aria-pressed") == "true"
    assert "Benim ortalamam" in app.page.input_value("#arastirma-kodu")
    assert app.problems == []


def test_settings_menu_opens_as_dropdown_overlay_and_sends_values(app):
    open_research(app)
    button = app.page.locator("#arastirma-ayarlar-dugmesi")
    settings = app.page.locator("#arastirma-ayarlar")
    status = app.page.locator("#arastirma-durum")

    assert not settings.is_visible()
    assert button.get_attribute("aria-expanded") == "false"

    status_y_before = status.bounding_box()["y"]

    button.click()
    assert settings.is_visible()
    assert button.get_attribute("aria-expanded") == "true"

    status_y_after = status.bounding_box()["y"]
    assert status_y_before == status_y_after
    position = app.page.evaluate("() => window.getComputedStyle(document.getElementById('arastirma-ayarlar')).position")
    assert position in ("absolute", "fixed")

    btn_box = button.bounding_box()
    settings_box = settings.bounding_box()
    assert settings_box["y"] >= btn_box["y"] + btn_box["height"] - 1

    app.page.keyboard.press("Escape")
    assert not settings.is_visible()
    assert button.get_attribute("aria-expanded") == "false"

    button.click()
    assert settings.is_visible()
    assert button.get_attribute("aria-expanded") == "true"
    app.page.click("#arastirma-istegi")
    assert not settings.is_visible()
    assert button.get_attribute("aria-expanded") == "false"

    button.click()
    assert settings.is_visible()
    app.page.fill("#arastirma-butce", "5")

    # Varsayımlar penceresi menünün içinden açılır; pencere açıkken menü kapanmaz. Sabit maliyet seçilince
    # bps kutusu açılır (piyasaya göre maliyette kapalıdır).
    app.page.click("#arastirma-varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    app.page.select_option("#varsayim-nakit", "none")
    app.page.select_option("#varsayim-maliyet", "fixed")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert settings.is_visible()
    app.page.fill("#arastirma-maliyet", "25")

    app.page.click("#arastirma-istegi")
    assert not settings.is_visible()

    app.page.fill("#arastirma-istegi", "Trend takip eden stratejiler bul")
    app.page.select_option("#arastirma-evren", "Emtia")
    with app.page.expect_request(lambda r: r.url.endswith("/api/research/start")) as req:
        app.page.click("#arastirma-baslat")

    payload = req.value.post_data_json
    assert payload["budget"] == 5
    assert payload["cost_bps"] == 25
    assert payload["assumptions"]["cash"] == "none"
    # sıradaki test yeni araştırma başlatabilsin (sunucu ortak; aynı anda tek oturum çalışır)
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Araştırma bitmedi")
    assert app.problems == []


def test_settings_labels_and_tooltips_in_all_languages(app):
    cases = {
        "tr": {
            "trial_label": "Deneme sayısı",
            "req_label": "Aday / istek",
            "aria_label": "Her model isteğinde kaç aday",
            "tooltip": "Yapay zekadan tek seferde istenen aday sayısı (5–10). Büyük sayı daha az istek ve daha az maliyet demektir; ama hatalı aday oranı artabilir. Toplam deneme sayısı değişmez.",
            "forbidden": ["Bütçe", "İstek başına"],
        },
        "en": {
            "trial_label": "Number of trials",
            "req_label": "Candidates / request",
            "aria_label": "How many candidates per model request",
            "tooltip": "Number of candidates requested from AI at once (5–10). A larger number means fewer requests and lower cost, but the share of broken candidates may increase. The total number of trials does not change.",
            "forbidden": ["Budget", "Per request"],
        },
        "de": {
            "trial_label": "Anzahl der Versuche",
            "req_label": "Kandidaten / Anfrage",
            "aria_label": "Wie viele Kandidaten pro Modellanfrage",
            "tooltip": "Anzahl der auf einmal von der KI angeforderten Kandidaten (5–10). Eine größere Zahl bedeutet weniger Anfragen und geringere Kosten, aber der Anteil fehlerhafter Kandidaten kann steigen. Die Gesamtzahl der Versuche ändert sich nicht.",
            "forbidden": ["Budget", "Pro Anfrage"],
        },
    }
    for lang, exp in cases.items():
        app.page.goto(app.base_url)
        app.page.evaluate("([k, v]) => localStorage.setItem(k, v)", ["vela.dil", lang])
        open_research(app)
        app.page.click("#arastirma-ayarlar-dugmesi")
        settings_text = app.page.inner_text("#arastirma-ayarlar")
        for bad in exp["forbidden"]:
            assert bad not in settings_text
        assert exp["trial_label"] in settings_text
        assert exp["req_label"] in settings_text
        tooltip = app.page.get_attribute("label:has(#arastirma-istek-basina)", "title")
        assert tooltip == exp["tooltip"]
        assert app.page.get_attribute("#arastirma-istek-basina", "aria-label") == exp["aria_label"]
    app.page.evaluate("() => localStorage.removeItem('vela.dil')")
    assert app.problems == []


def test_late_session_answer_does_not_hide_the_input_error(app):
    """Sayfa açılırken istenen eski oturum geç gelirse "en az bir hisse" uyarısının üstüne yazmaz."""
    open_research(app)
    run_research(app)
    waiting = []
    app.page.route(re.compile(r"/api/research/\d+$"), lambda route: waiting.append(route))
    # Yenileme açık sayfayı geri getirir: istek grafik hazır olmadan da gidebilir, bu yüzden önceden beklenir.
    with app.page.expect_request(re.compile(r"/api/research/\d+$")):
        app.page.reload()
    app.wait_until_ready()
    app.open_workshop("arastirma")
    app.page.select_option("#arastirma-evren", "__secim__")
    app.page.fill("#arastirma-istegi", "Bu hissede trend takip eden stratejiler bul")
    app.page.click("#arastirma-baslat")
    assert "en az bir hisse" in app.page.text_content("#arastirma-durum")
    for route in waiting:
        route.continue_()
    app._wait("() => document.querySelectorAll('#aday-tablosu tbody tr[data-aday]').length > 0", None, 10_000, "Oturum gelmedi")
    assert "en az bir hisse" in app.page.text_content("#arastirma-durum")
