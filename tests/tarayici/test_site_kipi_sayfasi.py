"""Site kipi (G-1300): sayfa sunucuda çalışmayan masaüstü işlerini göstermez, geri kalanı çalışır."""

import json
import os
from pathlib import Path

import pytest
from sayfa import GUIDE_SEEN_SCRIPT, PAGE_SIZE, AppPage
from sunucu import RunningServer, free_port
from test_ayarlar import open_section

from vela.web.ui_settings_api import write_settings

DESKTOP_ONLY = {"veri": ["#ayarlar-veri-guncelle"], "hatalar": ["#ayarlar-hata-klasor", "#ayarlar-hata-rapor"],
                "hakkinda": ["#ayarlar-guncelleme"]}


@pytest.fixture
def site(browser, tmp_path, monkeypatch):
    port = free_port()  # program ayarı açılırken okur: port önce bilinmeli
    monkeypatch.setenv("VELA_WEB_ADRESI", f"http://127.0.0.1:{port}")
    monkeypatch.chdir(tmp_path)  # kutunun kimliği çalışma klasörüne yazılır
    context = browser.new_context(viewport=PAGE_SIZE, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    # G-1355: kutudaki yeni kişi English görür; bu testler Türkçe metni denetlediği için kutuda dil seçilmiş
    write_settings({"vela.dil": "tr", "vela.rehber": "goruldu"})
    with RunningServer(tmp_path / "site-deposu", port) as server:
        yield AppPage(context.new_page(), server.url)
        context.close()
        server.wait_idle()


def open_settings(app) -> list[str]:
    app.page.click("#ayarlar")
    app.page.wait_for_selector("#ayarlar-penceresi[open]")
    return app.page.eval_on_selector_all(".ayar-icerik", "es => es.filter(e => { e = e.cloneNode(); e.hidden = false;"
                                          " document.querySelector('.ayar-govde').append(e); const shown = getComputedStyle(e).display !== 'none';"
                                          " e.remove(); return shown; }).map(e => e.dataset.bolum)")


def test_site_hides_desktop_jobs_and_keeps_the_rest(site):
    site.open()
    site.page.wait_for_selector("html[data-kip='web']")
    rows = open_settings(site)
    assert not {"yedek", "yapay"} & set(rows) and {"veri", "hatalar", "hakkinda"} <= set(rows)
    for section, selectors in DESKTOP_ONLY.items():
        open_section(site, section)
        for selector in selectors:
            assert site.page.is_hidden(selector), selector
    assert site.page.is_hidden("#surum-bandi")
    assert site.problems == []  # kapalı adreslere istek gitmez


def test_site_has_no_ai_choices(site):
    """G-1781: sitede yapay zekâ bağlantısı yoktur; ona dayanan iki seçenek de görünmez, saklı seçim çalışan birine döner."""
    site.page.add_init_script("localStorage.setItem('vela.arastirma.kaynak', 'yapay')")
    site.open()
    site.open_workshop("arastirma")
    assert site.page.is_hidden("#arastirma-kaynak [data-kaynak='yapay']") and site.page.is_hidden("#arastirma-istegi")
    assert site.page.get_attribute("#kosul-kip [data-kip='kosul']", "aria-pressed") == "true"
    site.open_market("tarayici")
    site.page.click('#tarayici [data-panel="formul"]')
    assert site.page.is_hidden('#tarayici [data-panel="yazi"]')
    assert site.page.is_visible("#tarama-kosulu") and site.page.is_hidden("#tarama-yazi") and site.page.is_hidden("#tarama-cevir")
    assert site.problems == []


def test_site_page_can_save(site):
    """Değiştiren istek sitenin kendi adresinden kabul edilir: ayar sunucudaki dosyaya yazılır."""
    site.open()
    open_settings(site)
    open_section(site, "tema")
    with site.page.expect_response(lambda answer: "/api/arayuz-ayarlari" in answer.url and answer.request.method != "GET") as saved:
        site.page.select_option("#ayarlar-tema", "acik")
    assert saved.value.status == 200
    values = json.loads(Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"]).read_text(encoding="utf-8"))
    assert values["vela.tema"] == "acik"


def test_settings_left_by_another_person_are_dropped(site):
    """Bütün kutular aynı adreste: aynı tarayıcıda önce başkası girdiyse onun ayarları bu kişinin kutusuna geçmez."""
    settings = Path(os.environ["VELA_ARAYUZ_AYAR_DOSYASI"])
    site.open()
    site.page.evaluate("""() => {
        localStorage.setItem('vela.strateji.kod', 'başkasının kodu');
        localStorage.setItem('vela-kutu', 'baskasinin-kutusu');
    }""")
    site.page.wait_for_function("() => localStorage.getItem('vela-gonderilecek') === '[]'")
    site.page.goto("about:blank")
    settings.unlink()  # yeni kişinin kutusu boş
    site.open()
    assert site.page.evaluate("() => localStorage.getItem('vela.strateji.kod')") != "başkasının kodu"
    assert not settings.exists() or "başkasının" not in settings.read_text(encoding="utf-8")
    # Kendi ayarı yenilemede kalır.
    site.page.evaluate("() => localStorage.setItem('vela.tema', 'acik')")
    site.open()
    assert site.page.evaluate("() => localStorage.getItem('vela.tema')") == "acik"


def test_desktop_still_shows_everything(app):
    app.open()
    assert app.page.evaluate("() => document.documentElement.dataset.kip") is None
    assert "yedek" in open_settings(app)
    for section, selectors in DESKTOP_ONLY.items():
        open_section(app, section)
        for selector in selectors:
            assert app.page.is_visible(selector), selector
        assert app.page.locator(f".ayar-icerik[data-bolum='{section}'] .yalniz-site").locator("visible=true").count() == 0
