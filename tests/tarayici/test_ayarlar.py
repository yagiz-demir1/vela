"""Ayarlar düğmesi (10.12, Yağız): üst çubuğun sağında, "özel çalışma alanı"nın hemen sağında içi boş dişli simgesi;
basınca şimdilik boş "Ayarlar" penceresi açılır."""

import os
import re
from pathlib import Path


def open_section(app, name):
    """Ayarlar listesinde satıra basar; bölüm açılır."""
    group = app.page.get_attribute(f".ayar-icerik[data-bolum='{name}']", "data-grup")
    app.page.click(f"#ayarlar-liste .ayar-oge[data-bolum='{group}']")
    app.page.wait_for_selector(f".ayar-icerik[data-bolum='{name}']", state="visible")


def test_settings_button_sits_right_of_workspace_and_is_an_outline_gear(app):
    app.open()
    # Yeri: üst çubukta "özel çalışma alanı" yazısının hemen sağı, çubuğun en sağı
    assert app.page.evaluate("() => document.querySelector('.ust .kullanici').nextElementSibling.id") == "ayarlar"
    assert app.page.evaluate("() => document.querySelector('.ust').lastElementChild.id") == "ayarlar"
    assert app.page.get_attribute("#ayarlar", "aria-label") == "Ayarlar"
    # Simge: içi boş dişli ve ortasında içi boş delik; arama simgesiyle aynı çizgi stili
    icon = app.page.evaluate("""() => {
        const svg = document.querySelector('#ayarlar svg');
        const search = document.querySelector('.ust .arama svg');
        return {
            fill: svg.getAttribute('fill'), stroke: svg.getAttribute('stroke'),
            width: svg.getAttribute('stroke-width'), searchWidth: search.getAttribute('stroke-width'),
            gear: svg.querySelectorAll('path').length, hole: svg.querySelectorAll('circle').length,
            filled: [...svg.querySelectorAll('path, circle')].some(e => e.getAttribute('fill')
                && e.getAttribute('fill') !== 'none'),
        };
    }""")
    assert icon == {"fill": "none", "stroke": "currentColor", "width": "2", "searchWidth": "2",
                    "gear": 1, "hole": 1, "filled": False}
    assert app.problems == []


def test_settings_open_as_full_page_with_icon_menu_beside_content(app):
    """G-1660 (26.12): Ayarlar tam sayfa; solda simgeli menü, sağda seçilen bölüm; bölümler arası tek tık."""
    app.open()
    app.page.click("#ayarlar")
    size = app.page.viewport_size
    app.page.wait_for_timeout(300)  # açılış animasyonu
    box = app.page.locator("#ayarlar-penceresi").bounding_box()
    assert (box["x"], box["y"], box["width"], box["height"]) == (0, 0, size["width"], size["height"])
    # Açılınca Arayüz seçili (tema, açılış ekranı, saat birlikte); menü ve içerik yan yana
    assert app.page.inner_text("#ayarlar-bolum-baslik") == "Arayüz"
    assert app.page.get_attribute("#ayarlar-liste [data-bolum='arayuz']", "aria-current") == "page"
    menu = app.page.locator("#ayarlar-liste").bounding_box()
    content = app.page.locator(".ayar-icerik[data-bolum='tema']").bounding_box()
    assert content["x"] >= menu["x"] + menu["width"]
    # Her görünen satırda simge var
    missing = app.page.eval_on_selector_all(
        "#ayarlar-liste .ayar-oge:not([hidden]):not(.cikis)", "es => es.filter(e => !e.querySelector('svg.ayar-ikon')).length")
    assert missing == 0
    shown = app.page.eval_on_selector_all(".ayar-icerik:not([hidden])", "es => es.map(e => e.dataset.bolum)")
    assert shown == ["tema", "acilis", "saat"]
    assert "Language" in app.page.inner_text("#ayarlar-liste [data-bolum='dil']")  # dili bilmeyen de bulur
    open_section(app, "dil")
    assert app.page.is_visible("#ayarlar-liste") and app.page.is_hidden(".ayar-icerik[data-bolum='tema']")
    assert app.page.inner_text("#ayarlar-bolum-baslik") == "Dil"
    assert app.page.eval_on_selector_all("#ayarlar-liste [aria-current]", "es => es.map(e => e.dataset.bolum)") == ["dil"]
    assert app.problems == []


def test_full_page_settings_scroll_down_in_a_small_window(app):
    app.page.set_viewport_size({"width": 480, "height": 420})
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "yapay")
    sizes = app.page.eval_on_selector("#ayarlar-penceresi", "d => [d.scrollWidth, d.clientWidth, d.scrollHeight, d.clientHeight]")
    assert sizes[0] <= sizes[1] and sizes[2] > sizes[3]
    app.page.locator("#ayarlar-gemini-kaydet").scroll_into_view_if_needed()
    menu = app.page.locator("#ayarlar-liste").bounding_box()
    content = app.page.locator(".ayar-icerik[data-bolum='yapay']").bounding_box()
    assert content["y"] >= menu["y"] + menu["height"]  # dar pencerede içerik menünün altında
    app.page.click("#ayarlar-kapat")
    assert not app.page.is_visible("#ayarlar-penceresi")
    assert app.problems == []


def test_settings_button_opens_and_closes_empty_window(app):
    app.open()
    assert not app.page.is_visible("#ayarlar-penceresi")
    app.page.click("#ayarlar")
    assert app.page.is_visible("#ayarlar-penceresi")
    assert app.page.inner_text("#ayarlar-baslik") == "Ayarlar"
    # Satır satır liste (Yağız 10.12); Çıkış tarayıcıda yok
    rows = app.page.eval_on_selector_all("#ayarlar-liste .ayar-oge:not([hidden]) .ayar-ad", "es => es.map(e => e.innerText)")
    assert rows == ["Arayüz", "Dil", "Veri", "Entegrasyon", "Detaylar"]  # G-1660; Hesap bu sürümde kapalı
    open_section(app, "veri")
    assert app.page.inner_text("#ayarlar-bolum-baslik") == "Veri"
    assert app.page.is_visible("#ayarlar-liste") and app.page.inner_text("#ayarlar-baslik") == "Ayarlar"
    app.page.click("#ayarlar-kapat")
    assert not app.page.is_visible("#ayarlar-penceresi")
    app.page.click("#ayarlar")
    app.page.keyboard.press("Escape")
    assert not app.page.is_visible("#ayarlar-penceresi")
    assert app.problems == []


def test_settings_button_stays_on_narrow_screen(app):
    app.page.set_viewport_size({"width": 1280, "height": 800})
    app.open()
    assert not app.page.is_visible(".ust .kullanici")  # dar ekranda yazı gizlenir
    assert app.page.is_visible("#ayarlar")  # düğme kalır
    assert app.problems == []


def test_exit_shows_only_in_desktop_window_and_calls_app(app):
    app.open()
    app.page.click("#ayarlar")
    assert not app.page.is_visible("#ayarlar-cikis")  # tarayıcıda program kapatılamaz
    app.page.click("#ayarlar-kapat")
    # Masaüstü penceresi (pywebview) gibi davran: api.cikis gelir, 'pywebviewready' olayı atılır
    app.page.evaluate("""() => {
        window.cikisSayisi = 0;
        window.pywebview = { api: { cikis: () => { window.cikisSayisi += 1; return Promise.resolve(); } } };
        window.dispatchEvent(new Event('pywebviewready'));
    }""")
    app.page.click("#ayarlar")
    assert app.page.inner_text("#ayarlar-cikis") == "Çıkış"
    app.page.click("#ayarlar-cikis")
    assert app.page.evaluate("() => window.cikisSayisi") == 1
    assert app.problems == []


def test_language_menu_lists_languages_with_turkish_selected(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "dil")
    assert app.page.input_value("#ayarlar-dil") == "tr"
    options = app.page.eval_on_selector_all("#ayarlar-dil option", "os => os.map(o => [o.value, o.disabled])")
    assert options == [["tr", False], ["en", False], ["de", False]]  # G-160/G-450: İngilizce ve Almanca (çeviri: test_dil.py)
    assert app.problems == []


def test_about_shows_version_and_checks_for_updates(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "hakkinda")
    app.page.wait_for_function("() => document.getElementById('ayarlar-surum').innerText.includes('sürüm')")
    calls = []

    def answer(route):
        calls.append(route.request.url)
        route.fulfill(json={"durum": "yeni", "surum": "v2026.12.11"})
    app.page.route("**/api/guncelleme", answer)
    app.page.click("#ayarlar-guncelleme")
    app.page.wait_for_function("() => document.getElementById('ayarlar-guncelleme-durum').innerText.includes('v2026.12.11')")
    assert "yeniden aç" in app.page.inner_text("#ayarlar-guncelleme-durum")
    assert len(calls) == 1
    assert app.problems == []


def test_data_section_shows_last_update_and_refreshes_now(app, server):
    # Önceki testler (ısı haritası, tarama) yüzlerce sembol yazmış olabilir: hepsini yenilemek 30 sn'ye sığmaz (23.12).
    server.forget_daily_prices()
    app.open()  # grafik açılınca THYAO.IS depoya yazılır
    app.page.wait_for_load_state("networkidle")  # listenin fiyatları da depoya yazılsın: sayı okunurken artmasın
    app.page.click("#ayarlar")
    open_section(app, "veri")
    app.page.wait_for_function("() => document.getElementById('ayarlar-veri-durum').innerText.includes('Son güncelleme')")
    count = int(re.search(r"(\d+) sembol kayıtlı", app.page.inner_text("#ayarlar-veri-durum")).group(1))
    assert count >= 1  # grafik ve liste
    app.page.click("#ayarlar-veri-guncelle")
    app.page.wait_for_function("() => document.getElementById('ayarlar-veri-is').innerText.includes('Bitti')",
                               timeout=30_000)
    assert f"{count}/{count}" in app.page.inner_text("#ayarlar-veri-is")
    assert app.page.is_enabled("#ayarlar-veri-guncelle")
    assert app.problems == []


def test_clock_setting_changes_zone_and_hour_format_and_is_kept(app):
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "saat")
    assert app.page.input_value("#ayarlar-saat-dilimi") == ""  # varsayılan: bilgisayarın saati
    assert app.page.input_value("#ayarlar-saat-bicimi") == "24"
    noon_utc = "() => import('/static/js/clock.js').then(m => m.formatMoment(new Date('2026-12-10T12:00:00Z'), " \
               "{ hour: '2-digit', minute: '2-digit' }))"
    app.page.select_option("#ayarlar-saat-dilimi", "America/New_York")
    assert app.page.evaluate(noon_utc) == "07:00"
    app.page.select_option("#ayarlar-saat-bicimi", "12")
    assert app.page.evaluate(noon_utc) == "ÖÖ 07:00"
    app.page.select_option("#ayarlar-saat-dilimi", "Asia/Tokyo")
    app.page.select_option("#ayarlar-saat-bicimi", "24")
    assert app.page.evaluate(noon_utc) == "21:00"
    # Seçim saklanır
    app.page.reload()
    app.wait_until_ready()
    app.page.click("#ayarlar")
    open_section(app, "saat")
    assert app.page.input_value("#ayarlar-saat-dilimi") == "Asia/Tokyo"
    assert app.page.evaluate(noon_utc) == "21:00"
    app.page.evaluate("() => localStorage.removeItem('vela.saat')")
    assert app.problems == []


CHART_CORNER = """() => {
    const pixels = [...document.querySelectorAll('#grafik canvas')].map((canvas) => {
        try { return [...canvas.getContext('2d').getImageData(3, 3, 1, 1).data]; } catch { return null; }
    }).filter((p) => p && p[3] > 0);
    return pixels[0];
}"""
BODY_BACKGROUND = "() => getComputedStyle(document.body).backgroundColor"


def test_theme_light_dark_and_system_apply_to_page_and_chart(app):
    app.open()
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "koyu"
    assert app.page.evaluate(BODY_BACKGROUND) == "rgb(11, 11, 11)"
    app.page.click("#ayarlar")
    open_section(app, "tema")
    assert app.page.input_value("#ayarlar-tema") == "koyu"

    app.page.select_option("#ayarlar-tema", "acik")
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "acik"
    assert app.page.evaluate(BODY_BACKGROUND) == "rgb(255, 255, 255)"
    app.page.wait_for_function(f"() => ({CHART_CORNER})()?.[0] > 240")  # grafik zemini de açık

    app.page.emulate_media(color_scheme="dark")
    app.page.select_option("#ayarlar-tema", "sistem")
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "koyu"
    app.page.emulate_media(color_scheme="light")  # sistem değişince sayfa da değişir
    app.page.wait_for_function("() => document.documentElement.dataset.tema === 'acik'")

    app.page.select_option("#ayarlar-tema", "acik")
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == "acik"  # saklanır
    app.page.evaluate("() => localStorage.removeItem('vela.tema')")
    assert app.problems == []


def test_page_error_is_recorded_and_shown_in_error_log(app):
    """G-185: sayfadaki yakalanmamış hata bu bilgisayardaki hata kayda yazılır; Ayarlar → Hata kaydı'nda görünür."""
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "hatalar")
    app.page.wait_for_function("() => document.getElementById('ayarlar-hata-durum').innerText.includes('boş')")
    app.page.click("#ayarlar-kapat")
    with app.page.expect_response(lambda r: r.url.endswith("/api/hatalar") and r.request.method == "POST") as sent:
        app.page.evaluate("() => { setTimeout(() => { throw new Error('deneme hatası 185'); }); }")
    assert sent.value.status == 200
    app.page.click("#ayarlar")
    open_section(app, "hatalar")
    app.page.wait_for_function("() => document.getElementById('ayarlar-hata-metin').innerText.includes('deneme hatası 185')")
    text = app.page.inner_text("#ayarlar-hata-metin")
    assert "[arayüz]" in text and "Error: deneme hatası 185" in text
    assert "1 kayıt" in app.page.inner_text("#ayarlar-hata-durum")
    app.page.click("#ayarlar-hata-temizle")
    app.page.wait_for_function("() => document.getElementById('ayarlar-hata-durum').innerText.includes('boş')")
    assert app.page.is_hidden("#ayarlar-hata-metin")
    assert app.page.is_disabled("#ayarlar-hata-kopyala")
    # Beklenen tek sorun bizim attığımız hata
    assert [p for p in app.problems if "deneme hatası 185" not in p] == []


def test_backup_and_restore_bring_back_strategies_and_settings(app):
    """G-186: Ayarlar → Yedekleme: yedek al, veri değişsin, geri yükle; stratejiler ve arayüz ayarları geri gelir."""
    strategies = Path(os.environ["VELA_STRATEJI_DIR"])
    strategies.mkdir(parents=True, exist_ok=True)
    (strategies / "yedek_deneme.py").write_text("# yedeklenecek strateji\n", encoding="utf-8")
    app.open()
    app.page.evaluate("() => localStorage.setItem('vela.deneme', 'bir')")
    app.page.click("#ayarlar")
    open_section(app, "yedek")
    app.page.wait_for_function("() => document.getElementById('ayarlar-yedek-durum').innerText.startsWith('Klasör:')")
    assert app.page.eval_on_selector_all("#ayarlar-yedek-liste option", "os => os.length") == 0
    app.page.click("#ayarlar-yedek-al")
    app.page.wait_for_function("() => document.getElementById('ayarlar-yedek-durum').innerText.includes('Yedek kaydedildi')")
    assert os.environ["VELA_YEDEK_DIR"] in app.page.inner_text("#ayarlar-yedek-durum")
    assert app.page.eval_on_selector_all("#ayarlar-yedek-liste option", "os => os.length") == 1
    name = app.page.input_value("#ayarlar-yedek-liste")

    # Yedekten sonra: strateji silindi, ayar değişti
    (strategies / "yedek_deneme.py").unlink()
    app.page.evaluate("() => localStorage.setItem('vela.deneme', 'iki')")
    app.page.click("#ayarlar-yedek-geri")
    assert app.page.is_visible("#ayarlar-yedek-onay") and app.page.is_visible("#ayarlar-yedek-uyari")
    with app.page.expect_navigation(timeout=15_000):
        app.page.click("#ayarlar-yedek-onay")
    assert (strategies / "yedek_deneme.py").is_file()
    assert app.page.evaluate("() => localStorage.getItem('vela.deneme')") == "bir"

    # Geri yüklemeden önceki durum da yedeklendi; dosyadan ekleme listeye yeni satır koyar
    # Ayarlar düğmesi sayfa kurulunca (start → setupSettings) bağlanır: yeniden yüklenen sayfanın hazır olması beklenir.
    app.wait_until_ready()
    app.page.click("#ayarlar")
    open_section(app, "yedek")
    app.page.wait_for_function("() => document.querySelectorAll('#ayarlar-yedek-liste option').length === 2")
    app.page.set_input_files("#ayarlar-yedek-dosya-girdi", str(Path(os.environ["VELA_YEDEK_DIR"]) / name))
    app.page.wait_for_function("() => document.querySelectorAll('#ayarlar-yedek-liste option').length === 3")
    assert app.page.input_value("#ayarlar-yedek-liste").startswith("yuklenen-")
    assert app.problems == []


def test_news_search_cap_is_shown_and_saved_in_settings(app):
    """G-424: Ayarlar → Haber araması: aylık sınır kutusu ve kullanılan/kalan sayacı."""
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "arama")
    app.page.wait_for_function("() => document.querySelector('#ayarlar-arama-sinir').value === '1000'")
    assert "0 / 1000 arama kullanıldı; 1000 kaldı" in app.page.inner_text("#ayarlar-arama-durum")
    app.page.fill("#ayarlar-arama-sinir", "200")
    app.page.click("#ayarlar-arama-kaydet")
    app.page.wait_for_function("() => document.querySelector('#ayarlar-arama-durum').textContent.includes('/ 200')")
    saved = app.page.evaluate("() => fetch('/api/causal/situation/budget').then((r) => r.json())")
    assert saved["limit"] == 200 and saved["used"] == 0
    for wrong in ("-5", ""):  # boş kutu 0 sayılmaz: sınır yanlışlıkla sıfırlanıp aramayı kapatmasın
        app.page.evaluate("() => { document.querySelector('#ayarlar-arama-durum').textContent = ''; }")
        app.page.fill("#ayarlar-arama-sinir", wrong)
        app.page.click("#ayarlar-arama-kaydet")
        assert "tam sayı olmalı" in app.page.inner_text("#ayarlar-arama-durum")
    saved = app.page.evaluate("() => fetch('/api/causal/situation/budget').then((r) => r.json())")
    assert saved["limit"] == 200
    assert app.problems == []


def test_data_section_shows_the_data_pack_state(app):
    """G-621: anahtar yokken veri paketi satırı paketin kapalı olduğunu ve nedenini yazar."""
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "veri")
    app.page.wait_for_function("() => document.getElementById('ayarlar-paket-durum').innerText.includes('Veri paketi')")
    assert "giriş yapılmadı" in app.page.inner_text("#ayarlar-paket-durum")
    assert app.problems == []


def test_data_section_points_to_sign_in_and_has_no_key_box(app, monkeypatch):
    """G-984 (Yağız 22.12): veri anahtarı bölümü kalktı; veri paketi hesapla iner."""
    monkeypatch.delenv("VELA_VERI_ANAHTARI", raising=False)
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "veri")
    app.page.wait_for_selector("#ayarlar-paket-uyari", state="visible")
    text = app.page.inner_text("#ayarlar-paket-uyari")
    assert "Ayarlar → Hesap" in text and "Testlerin sonucu" in text
    section = app.page.locator(".ayar-icerik[data-bolum='veri']")
    assert section.locator("input").count() == 0 and "anahtar" not in section.inner_text().lower()
    assert app.problems == []


def test_problem_report_is_saved_with_one_click(app):
    """G-919: kayıtlı hata olmasa da rapor kaydedilir; dosyanın yeri ekranda yazar."""
    app.open("#AAPL/1d")
    app.page.click("#ayarlar")
    open_section(app, "hatalar")
    app.page.click("#ayarlar-hata-rapor")
    app.page.wait_for_function("() => document.getElementById('ayarlar-hata-durum').innerText.includes('sorun-raporu.txt')")
    assert app.problems == []


def test_waiting_update_is_shown_without_asking(app):
    """G-1270: yeni sürüm kurulamadıysa program bunu açılışta kendisi söyler; güncelse susar."""
    answer = {"durum": "yeni", "surum": "v2026.12.24", "neden": "Erişim engellendi",
              "indir": "https://x/releases/latest/download/Velmast.exe"}
    app.page.route("**/api/guncelleme", lambda route: route.fulfill(json=answer))
    app.open()
    app.page.wait_for_selector("#surum-bandi", state="visible")
    text = app.page.inner_text("#surum-bandi")
    assert "Erişim engellendi" in text
    assert app.page.get_attribute("#surum-bandi a", "href")== answer["indir"]
    app.page.click("#surum-bandi button")
    assert app.page.is_hidden("#surum-bandi")
    answer.pop("neden")
    app.page.reload()
    app.page.wait_for_selector("#surum-bandi", state="visible")
    assert "yeniden aç" in app.page.inner_text("#surum-bandi") and app.page.is_hidden("#surum-bandi a")
    answer.update(durum="guncel")
    with app.page.expect_response("**/api/guncelleme"):
        app.page.reload()
    app.wait_until_ready()
    assert app.page.is_hidden("#surum-bandi")
    assert app.problems == []


def test_uninstall_button_is_only_in_the_installed_program(app):
    """G-1275: tarayıcıda düğme yok; kurulu programda kaldırıcıyı açar."""
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "hakkinda")
    assert app.page.is_hidden("#ayarlar-kaldir")
    app.page.evaluate("""() => {
      window.pywebview = { api: { cikis() {}, kaldir() { window.kaldirildi = (window.kaldirildi ?? 0) + 1; } } };
      window.dispatchEvent(new Event('pywebviewready'));
    }""")
    app.page.click("#ayarlar-kaldir")
    assert app.page.evaluate("window.kaldirildi") == 1
    assert app.problems == []


def test_enter_in_a_settings_field_saves_instead_of_closing(app):
    """G-1660: tam sayfada kutuya yazıp Enter'a basınca sayfa kapanmaz, değer kaydedilir."""
    app.open()
    app.page.click("#ayarlar")
    open_section(app, "arama")
    app.page.wait_for_function("() => document.querySelector('#ayarlar-arama-sinir').value === '1000'")
    app.page.fill("#ayarlar-arama-sinir", "500")
    app.page.press("#ayarlar-arama-sinir", "Enter")
    app.page.wait_for_function("() => document.querySelector('#ayarlar-arama-durum').textContent.includes('/ 500')")
    assert app.page.is_visible("#ayarlar-penceresi")
    assert app.problems == []
