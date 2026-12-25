"""G-1355 (Yağız 24.12): ilk kez açan İngilizce görür (sistem Türkçe olsa da); eskiden beri kullananın dili değişmez."""

import json

import pytest
from sayfa import PAGE_SIZE, AppPage

ANSWER = "() => [localStorage.getItem('vela.dil'), document.documentElement.lang]"


@pytest.fixture
def brand_new(browser, server):
    """Saklaması bomboş, ilk kez açan kişi."""
    context = browser.new_context(viewport=PAGE_SIZE, locale="tr-TR")
    yield AppPage(context.new_page(), server.url)
    context.close()
    server.wait_idle()


def open_with(app, script: str | None):
    if script:
        app.page.add_init_script(script)
    app.open()


def test_first_visit_on_a_turkish_system_is_english_and_stays_english(brand_new):
    open_with(brand_new, None)
    assert brand_new.page.evaluate(ANSWER) == ["en", "en"]
    brand_new.page.reload()
    brand_new.page.wait_for_function("document.documentElement.style.visibility === ''")
    assert brand_new.page.evaluate(ANSWER) == ["en", "en"]


def test_existing_user_who_never_chose_stays_turkish(app):
    open_with(app, None)  # `app`: rehberi görmüş, yani programı eskiden beri kullanan biri
    assert app.page.evaluate(ANSWER) == ["tr", "tr"]


@pytest.mark.parametrize("chosen", ["tr", "de"])
def test_chosen_language_is_kept(brand_new, chosen):
    open_with(brand_new, f"localStorage.setItem('vela.dil', {json.dumps(chosen)})")
    assert brand_new.page.evaluate(ANSWER) == [chosen, chosen]


def test_ready_strategy_names_are_shown_in_english_even_in_data_cells(brand_new):
    """G-1358: kayıttaki ad Türkçe kalır; `translate="no"` hücresinde bile İngilizcesi görünür, başka metin değişmez."""
    open_with(brand_new, None)
    brand_new.page.evaluate("""() => {
      const cell = (text) => Object.assign(document.createElement('span'), { textContent: text, translate: false });
      const box = Object.assign(document.createElement('div'), { id: 'dil-denemesi' });
      box.append(cell('RSI dönüşü'), cell('Bollinger kırılımı (n=20)'), cell('Akçansa (borsadan çıktı)'), cell('Benim Kaydet'));
      document.body.append(box);
    }""")
    brand_new.page.wait_for_function("document.querySelector('#dil-denemesi span').textContent !== 'RSI dönüşü'")
    shown = brand_new.page.eval_on_selector_all("#dil-denemesi span", "els => els.map(e => e.textContent)")
    assert shown == ["RSI reversal", "Bollinger breakout (n=20)", "Akçansa (delisted)", "Benim Kaydet"]


def test_first_screen_example_code_has_english_comments(brand_new):
    open_with(brand_new, None)
    code = brand_new.page.input_value("#strateji-kodu")
    assert code.startswith("# Example:") and '@strateji(ad="Ortalama kesişimi"' in code


def test_new_user_stays_english_when_settings_could_not_be_read_at_first(brand_new):
    brand_new.page.route("**/api/arayuz-ayarlari", lambda route: route.fulfill(status=500, body="x"))
    brand_new.page.goto(brand_new.base_url)
    brand_new.page.wait_for_function("localStorage.getItem('vela-yeni') === '1'")
    brand_new.page.evaluate("() => localStorage.setItem('vela.rehber', 'goruldu')")
    brand_new.page.unroute("**/api/arayuz-ayarlari")
    brand_new.page.reload()
    brand_new.page.wait_for_function("localStorage.getItem('vela.dil') !== null")
    assert brand_new.page.evaluate(ANSWER) == ["en", "en"]
