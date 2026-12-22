"""G-918: ilk açılışta arayüz dili sistemin dilidir; dil seçmiş ya da uygulamayı zaten kullanan kişide değişmez."""

import pytest
from sayfa import AppPage, PAGE_SIZE

from test_dil import LANGUAGE_KEY, wait_for_chart

CHART_WORD = {"tr": "Hacim", "en": "Volume", "de": "Volumen"}


@pytest.fixture
def open_with(browser, server):
    """Verilen sistem diliyle yeni bir tarayıcı açar; `stored`: açılıştan önce kayıtlı `vela.*` ayarları."""
    contexts = []

    def start(system_locale: str, stored: dict | None = None) -> AppPage:
        context = browser.new_context(viewport=PAGE_SIZE, locale=system_locale)
        contexts.append(context)
        # Sunucudaki ayar dosyası başka testten dolu kalmış olabilir: ilk açılış boş dosyayla denenir.
        context.route("**/api/arayuz-ayarlari", lambda route: route.fulfill(json={"ayarlar": stored or {}}))
        app = AppPage(context.new_page(), server.url)
        app.page.goto(app.base_url)
        return app

    yield start
    for context in contexts:
        context.close()


def language(app) -> str:
    return app.page.evaluate("() => document.documentElement.lang")


@pytest.mark.parametrize("system_locale, expected", [("de-AT", "de"), ("en-GB", "en"), ("tr-TR", "tr"), ("fr-FR", "en")])
def test_first_start_uses_the_system_language(open_with, system_locale, expected):
    app = open_with(system_locale)
    wait_for_chart(app, CHART_WORD[expected])
    assert language(app) == expected
    assert app.page.input_value("#ayarlar-dil") == expected
    app.page.reload()  # ikinci açılışta (artık başka ayarlar da kayıtlı) dil aynı kalır
    wait_for_chart(app, CHART_WORD[expected])
    assert language(app) == expected
    assert app.problems == []


@pytest.mark.parametrize("stored, expected", [
    ({LANGUAGE_KEY: "tr"}, "tr"),  # seçilmiş dil önce gelir
    ({LANGUAGE_KEY: "de"}, "de"),
    ({"vela.rehber": "goruldu"}, "tr"),  # güncellemeden önceki kullanıcı: dili kendiliğinden değişmez
])
def test_existing_user_keeps_the_language(open_with, stored, expected):
    app = open_with("en-US", stored)
    wait_for_chart(app, CHART_WORD[expected])
    assert language(app) == expected
