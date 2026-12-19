"""G-860 (Yağız 19.12): Gemini anahtarı olmayan bilgisayarda Geriye dönük test sayfası kilitlenmez.

Üç kaynak görünür düğmedir: "Kendi stratejini yaz", "Kalıplarla backtest", "Yapay zekayla". Anahtar yoksa sadece
"Yapay zekayla" kilitlidir; öbür ikisi seçilip çalıştırılabilir. "Yapay zekâsız" ifadesi sayfada geçmez.
"""

import json

from test_arastirma import RESEARCH_TIMEOUT, open_research

SOURCES = {"kendi": "Kendi stratejini yaz", "sablon": "Kalıplarla backtest", "gemini": "Yapay zekayla"}


def without_key(app):
    """Sahte sunucu anahtar istemez; gerçek uygulamadaki anahtarsız durumu taklit eder."""
    body = json.dumps({"free": False, "paid": False, "required": True, "file": "C:/Adiutorius/anahtarlar.env"})
    app.page.route("**/api/research/keys",
                   lambda route: route.fulfill(status=200, content_type="application/json", body=body))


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
    source_button(app, "gemini").click()
    assert source_button(app, "gemini").get_attribute("aria-pressed") == "true"
    assert app.page.is_visible("#arastirma-istegi")


def test_without_key_only_ai_is_locked_and_templates_run(app):
    without_key(app)
    app.page.add_init_script("localStorage.setItem('vela.arastirma.kaynak', 'gemini')")
    open_research(app)
    app._wait("() => document.querySelector('#arastirma-kaynak [data-kaynak=gemini]').disabled", None, 10_000,
              "Yapay zekayla kilitlenmedi")
    assert source_button(app, "kendi").is_enabled() and source_button(app, "sablon").is_enabled()
    # Kayıtlı seçim Gemini olsa da anahtarsız açılışta çalışan bir seçenek seçili gelir.
    assert source_button(app, "gemini").get_attribute("aria-pressed") == "false"
    assert source_button(app, "sablon").get_attribute("aria-pressed") == "true"
    note = app.page.inner_text("#anahtar-uyarisi")
    assert app.page.is_visible("#anahtar-uyarisi") and "Yapay zekayla" in note and "anahtarlar.env" in note
    assert app.page.is_enabled("#arastirma-baslat")

    source_button(app, "kendi").click()
    assert app.page.is_visible("#arastirma-kodu")
    source_button(app, "sablon").click()
    app.page.click("#arastirma-ayarlar-dugmesi")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.fill("#arastirma-butce", "2")
    app.page.click("#arastirma-baslat")
    app._wait("() => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById('arastirma-durum').dataset.durum)",
              None, RESEARCH_TIMEOUT, "Kalıplarla backtest bitmedi")
    assert app.page.get_attribute("#arastirma-durum", "data-durum") == "bitti", app.page.inner_text("#arastirma-durum")
