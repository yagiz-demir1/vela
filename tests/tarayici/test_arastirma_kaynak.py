"""G-860 (Yağız 19.12): Geriye dönük test sayfasının üç kaynağı görünür düğmedir: "Kendi stratejini yaz",
"Kalıplarla backtest", "Yapay zekayla". "Yapay zekâsız" ifadesi sayfada geçmez.

G-1781 (Yağız 27.12): "Yapay zekayla" program içinde model çağırmaz; bağlı programa yapıştırılacak isteği verir.
"""

import os
from pathlib import Path

import pytest

from test_arastirma import RESEARCH_TIMEOUT, ask_ai, link_ai, open_research, run_as_ai, run_research
from test_strateji_paneli import run_test

SOURCES = {"kendi": "Kendi stratejini yaz", "sablon": "Kalıplarla backtest", "yapay": "Yapay zekayla"}


def source_button(app, value):
    return app.page.locator(f'#arastirma-kaynak button[data-kaynak="{value}"]')


def test_sources_are_buttons_with_new_names(app):
    open_research(app)
    for value, name in SOURCES.items():
        button = source_button(app, value)
        assert button.is_visible() and button.is_enabled(), value
        assert button.inner_text().strip() == name
    text = app.page.inner_text("#arastirma").lower()
    assert "zekâsız" not in text and "zekasız" not in text
    source_button(app, "yapay").click()
    assert source_button(app, "yapay").get_attribute("aria-pressed") == "true"
    assert app.page.is_visible("#arastirma-istegi")


def test_ai_needs_the_link_and_leads_to_the_connect_button(app):
    link_ai(app, on=False)
    app.page.add_init_script("localStorage.setItem('vela.arastirma.kaynak', 'gemini')")  # G-1781'den önce saklanan seçim
    open_research(app)
    assert source_button(app, "yapay").get_attribute("aria-pressed") == "true"
    app.page.fill("#arastirma-istegi", "x")  # son aramanın isteği boş kutuya geç gelebilir; kullanıcı yazıp silince gelmez
    app.page.fill("#arastirma-istegi", "")
    app.page.click("#arastirma-baslat")
    assert "Önce isteğini yaz" in app.page.inner_text("#arastirma-durum")
    app.page.fill("#arastirma-istegi", "Trend takip eden stratejiler bul")
    app.page.click("#arastirma-baslat")
    app.page.locator("#arastirma-yz-not").get_by_role("button", name="Yapay zekânı bağla").click()
    app.page.wait_for_selector("#ayarlar-baglanti-ac", state="visible")
    assert app.problems == []


def test_ai_request_carries_the_wish_and_the_page_settings(app):
    open_research(app)
    ask_ai(app, "Düşüşte nakde geçen fikirler")
    app.page.select_option("#arastirma-evren", "Emtia")
    assert app.page.inner_text("#arastirma-baslat") == "İsteği kopyala"
    app.page.fill("#arastirma-istegi", "")
    app.page.click("#arastirma-baslat")
    assert "Önce isteğini yaz" in app.page.inner_text("#arastirma-durum")
    app.page.fill("#arastirma-istegi", "Düşüşte nakde geçen fikirler")
    app.page.route("**/api/research/sessions", lambda route: route.abort())
    app.page.click("#arastirma-baslat")  # sunucu cevap vermedi: eski arama yeni sanılmasın, istek verilmez
    app.page.wait_for_function("() => { const d = document.getElementById('arastirma-durum');"
                               " return d.dataset.durum === 'hata' && !d.textContent.includes('Önce isteğini yaz'); }")
    app.page.wait_for_timeout(200)  # konsol iletisi de gelsin
    app.page.unroute("**/api/research/sessions")
    assert app.page.is_hidden("#arastirma-yz-not")
    app.problems.clear()  # kesilen istek
    text = run_as_ai(app, 2)
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti"
    assert "İstek: Düşüşte nakde geçen fikirler" in text and "start_search" in text and '"universe":"Emtia"' in text
    assert app.page.locator("#aday-tablosu tbody tr[data-aday]").count() == 2  # yapay zekânın araması kendiliğinden açıldı
    assert app.problems == []


def test_waiting_for_the_ai_stops_when_the_user_moves_on(app):
    open_research(app)
    run_research(app, budget=1)
    shown = app.page.inner_text("#aday-tablosu")
    app.page.click("#arastirma-baslat")
    app.page.wait_for_selector("#arastirma-yz-not", state="visible")
    source_button(app, "kendi").click()
    polls = []
    app.page.on("request", lambda r: polls.append(r.url) if r.url.endswith("/api/research/sessions") else None)
    app.page.wait_for_timeout(3_500)
    assert polls == [] and app.page.inner_text("#aday-tablosu") == shown
    assert app.problems == []


def test_ai_request_is_shown_when_the_clipboard_is_closed(app):
    app.page.add_init_script("navigator.clipboard.writeText = () => Promise.reject(new Error('kapalı'))")
    open_research(app)
    ask_ai(app, "Trend takip eden stratejiler bul")
    app.page.click("#arastirma-baslat")
    app.page.wait_for_selector("#arastirma-yz-not pre")
    assert "start_search" in app.page.inner_text("#arastirma-yz-not pre")
    assert app.problems == []


def test_ai_settings_and_notes_show_only_for_the_ai_source(app):
    """G-903: yapay zekaya özel alan ve not öbür kaynaklarda görünmez; her kaynağın kendi kısa notu vardır."""
    open_research(app)
    notes = {"yapay": "isteği kopyala, bağlı yapay zeka programına yapıştır", "sablon": "Hazır strateji kalıplarının parametreleri denenir.",
             "kendi": "Yazdığın tek strateji test edilir."}
    for source in ("sablon", "kendi", "yapay"):
        source_button(app, source).click()
        if source == "sablon":
            app.page.click('#kosul-kip [data-kip="tara"]')  # G-1642: varsayılan "Kendi koşulların"
        app.page.click("#arastirma-ayarlar-dugmesi")
        assert app.page.is_visible("#arastirma-ayarlar")
        assert app.page.is_visible("#arastirma-butce") == (source != "kendi"), source  # tek aday: sayı sorulmaz
        assert app.page.is_visible("#arastirma-maliyet"), source
        note = app.page.inner_text("#arastirma-amac-notu")
        assert notes[source] in note, note
        assert ("yapay zeka" in note) == (source == "yapay"), note
        app.page.click("#arastirma-ayarlar-dugmesi")  # açık menü kaynak düğmelerini örter
    assert app.problems == []


def test_status_names_the_source_but_no_model_cost(app):
    open_research(app)
    run_research(app)
    text = app.page.text_content("#arastirma-durum")
    assert "Kaynak: Yapay zekayla" in text and "Durumbitti" in text and "Model" not in text
    assert app.page.locator("#aday-tablosu .kaynak-etiketi").first.inner_text() == "Yapay zeka"


def test_settings_menu_stays_inside_the_window(app):
    """G-903 (22.12): menü sağ kenardan taşıyordu, varsayım özeti kesik görünüyordu."""
    open_research(app)
    app.page.click("#arastirma-ayarlar-dugmesi")
    for width in (1440, 1280, 1024):
        app.page.set_viewport_size({"width": width, "height": 900})
        box = app.page.locator("#arastirma-ayarlar").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, (width, box)
        inside = app.page.evaluate("() => { const m = document.getElementById('arastirma-ayarlar'); return m.scrollWidth <= m.clientWidth; }")
        assert inside, width


def test_ready_example_fills_the_box_and_runs_intraday(app):
    """G-970: hazır örnek kod kutusuna yazılır; gün içi strateji test edilir ve işlem zamanı sonuçta yazar."""
    open_research(app)
    source_button(app, "kendi").click()
    box = app.page.locator("#arastirma-kod-ornek")
    assert box.locator("option").count() == 17
    box.select_option(label="Açılış boşluğu: dünden düşük açılırsa al, kapanışta sat")
    assert 'zaman="gun_ici"' in app.page.input_value("#arastirma-kodu") and box.input_value() == ""
    app.page.click(".arastirma-zaman-notu summary")
    assert "f.dun.close" in app.page.inner_text(".arastirma-zaman-notu")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Test bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.inner_text("#arastirma-durum")
    assert "İşlem zamanı koddan" in app.page.inner_text("#aday-detay"), app.page.inner_text("#aday-detay")
    assert app.problems == []


@pytest.fixture
def zero_rates():
    """Vadeli faiz dosyası olmadan ölçülmez (G-1512); test bitince dosyalar silinir."""
    files = [Path(os.environ["VELA_FAIZ_DIR"]) / f"{currency}.csv" for currency in ("USD", "TRY")]
    for file in files:
        file.write_text("date,annual_pct\n2000-01-01,0\n", encoding="utf-8")
    yield
    for file in files:
        file.unlink()


def test_layered_example_shows_the_layer_report_here_and_in_the_single_test(app, zero_rates):
    """G-1222: vadeliyle korunma örneği atölyede ve grafiğin altındaki tek testte çalışır; raporda katman tablosu vardır."""
    open_research(app)
    source_button(app, "kendi").click()
    app.page.locator("#arastirma-kod-ornek").select_option(label="Korunma, vadeli: riskli dönemde yarısını kapat")
    code = app.page.input_value("#arastirma-kodu").replace('"trend": 200', '"trend": 20')
    app.page.fill("#arastirma-kodu", code)
    app.page.click("#arastirma-katman-notu summary")
    assert "teminat=10" in app.page.inner_text("#arastirma-katman-notu")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Test bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.inner_text("#arastirma-durum")
    report = app.page.inner_text("#aday-raporu")
    assert "Vadeli açığa satış, en çok 0,50 kat" in report and "Boştaki paranın faizi" in report, report

    app.page.click("#sayfa-anasayfa")
    app.page.fill("#strateji-kodu", code)
    run_test(app)
    assert "Vadeli açığa satış" in app.page.locator("#strateji-katmanlar").text_content()
    assert "Vadeli · kısa" in app.page.locator("#islem-tablosu").text_content()
    app.page.fill("#strateji-kodu", '@strateji(ad="Düz")\ndef k(f, g, p):\n    return f.close > g.sma(20), f.close < g.sma(20)\n')
    run_test(app)
    assert app.page.locator("#strateji-katmanlar").text_content() == ""
    assert app.problems == []


def test_settings_menu_fits_the_screen_for_every_source(app):
    """G-1036: "Kendi stratejini yaz"da istek kutusu gizlenince Ayarlar düğmesi sola kayar; sağa yaslı menü ekranın
    solundan taşıyor, "Varsayımlar" düğmesi görünmüyordu."""
    open_research(app)
    for width in (1024, 1400):
        app.page.set_viewport_size({"width": width, "height": 800})
        for source in SOURCES:
            source_button(app, source).click()
            app.page.click("#arastirma-ayarlar-dugmesi")
            menu = app.page.locator("#arastirma-ayarlar").bounding_box()
            assert menu["x"] >= 0 and menu["x"] + menu["width"] <= width, (width, source, menu)
            app.page.locator("#arastirma-varsayimlar").click(trial=True)  # görünür ve başka bir şeyin altında değil
            app.page.click("#arastirma-ayarlar-dugmesi")
    assert app.problems == []


def test_start_day_is_sent_shown_and_optional(app):
    """G-1037: Ayarlar'daki başlangıç günü teste gider, "Dönem" o günden başlar; boşken gönderilmez ve satır görünmez."""
    open_research(app)
    source_button(app, "kendi").click()
    sent = []
    app.page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/research/start") else None)
    status = app.page.locator("#arastirma-durum")
    for day in ("", "2023-06-01"):
        app.page.click("#arastirma-ayarlar-dugmesi")
        app.page.fill("#arastirma-baslangic", day)
        app.page.click("#arastirma-ayarlar-dugmesi")
        app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
        app.page.click("#arastirma-baslat")
        app.page.wait_for_function("n => document.querySelectorAll('#aday-tablosu tbody tr[data-aday]').length > 0"
                                   " && document.getElementById('arastirma-durum').dataset.durum === 'bitti'"
                                   " && document.getElementById('arastirma-durum').textContent.includes('Başlangıç günü') === n",
                                   arg=bool(day), timeout=60_000)
        assert sent[-1].get("start", "") == day
    assert "01.06.2023 (önceki veri sadece göstergeleri ısıttı)" in status.inner_text()
    assert "Dönem: 01.06.2023" in status.inner_text()
    assert app.problems == []


def test_late_session_list_does_not_replace_a_just_started_test(app):
    """Sayfa yüklenirken "Test et"e basılınca geç gelen oturum listesi eski sonucu yeni testin yerine yazmaz."""
    open_research(app)
    run_research(app, budget=1)
    held, started = [], []
    app.page.route("**/api/research/sessions", lambda route: held.append(route))
    app.page.route("**/api/research/start", lambda route: started.append(route))
    open_research(app)
    source_button(app, "kendi").click()
    while not held:
        app.page.wait_for_timeout(50)
    app.page.click("#arastirma-baslat")
    while not started:
        app.page.wait_for_timeout(50)
    with app.page.expect_response("**/api/research/sessions"):
        held[0].continue_()
    app.page.wait_for_timeout(500)
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "calisiyor"
    started[0].continue_()
    app.page.wait_for_function("() => document.getElementById('arastirma-durum').dataset.durum === 'bitti'", timeout=60_000)
    assert "kendi stratejin" in app.page.inner_text("#arastirma-durum").lower()


LATE_CODE = '@strateji(ad="Faiz")\ndef f(f, g, p):\n    r = g.faiz_try()\n    return r > 0, r < 0\n'


def test_series_that_starts_late_is_shown_as_missing_data(app):
    """G-1161: gösterge serisi testten geç başlıyorsa strateji sessizce nakitte kalmış görünmez."""
    (Path(os.environ["VELA_FAIZ_DIR"]) / "TRY.csv").write_text("date,annual_pct\n2024-01-15,40.0\n", encoding="utf-8")
    app.open()
    app.page.fill("#strateji-kodu", LATE_CODE)
    run_test(app)
    boxes = app.page.locator("#strateji-notlar .uyari-kutusu").all_inner_texts()
    assert any("Eksik veri: Politika faizi – Türkiye serisi 15.01.2024 gününde başlıyor" in text for text in boxes), boxes

    open_research(app)
    source_button(app, "kendi").click()
    app.page.fill("#arastirma-kodu", LATE_CODE)
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.select_option("#arastirma-evren", "BIST30")
    app.page.keyboard.press("Escape")  # açık menü düğmeyi örtebilir
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Kendi kodu bitmedi")
    status = app.page.inner_text("#arastirma-durum")
    assert "Eksik veri" in status and "Politika faizi – Türkiye serisi 15.01.2024 gününde başlıyor" in status
    assert app.problems == []


def test_option_example_says_what_other_symbols_need(app):
    """G-1373: opsiyon örneği seçilince, oynaklık endeksi olmayan sembolde ne yazılacağı görünür; öteki örnekte görünmez."""
    open_research(app)
    source_button(app, "kendi").click()
    note = app.page.locator("#arastirma-kod-notu")
    box = app.page.locator("#arastirma-kod-ornek")
    assert note.is_hidden()
    label = next(text for text in box.locator("option").all_inner_texts() if "satım opsiyonu" in text.lower())
    box.select_option(label=label)
    assert note.is_visible() and "oynaklik=g.hv(30)" in note.inner_text()
    box.select_option(label="Açılış boşluğu: dünden düşük açılırsa al, kapanışta sat")
    assert note.is_hidden()
    assert app.problems == []
