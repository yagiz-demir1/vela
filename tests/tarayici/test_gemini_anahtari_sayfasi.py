"""G-920: Gemini anahtarı olmayan kullanıcı ne yapacağını atölyede ve rehberde görür, anahtarı Ayarlar'dan girer."""

import pytest

from test_arastirma import open_research
from test_arastirma_kaynak import without_key
from vela.research import keys


@pytest.fixture
def no_key(monkeypatch, tmp_path):
    for name in (keys.FREE_NAME, keys.PAID_NAME):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))
    asked = []
    monkeypatch.setattr(keys, "default_get", lambda url, secret: asked.append(secret) or b"{}")
    return asked


def test_key_is_entered_from_settings_and_steps_are_shown(app, no_key):
    app.open("#AAPL/1d")
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='entegrasyon']")
    app.page.eval_on_selector("#ayarlar-gemini-bolum", "d => { d.open = true; }")  # G-1780: küçük satırda kapalı durur
    section = app.page.locator(".ayar-icerik[data-bolum='yapay']")
    text = section.inner_text()
    assert "Google AI Studio" in text and "ücretsiz" in text and "Kendi stratejini yaz" in text
    assert section.locator("a").get_attribute("href") == "https://aistudio.google.com/apikey"
    app.page.fill("#ayarlar-gemini-anahtari", "AIza" + "x1Y2" * 9)
    app.page.click("#ayarlar-gemini-kaydet")
    app.page.wait_for_function("() => document.getElementById('ayarlar-gemini-durum').innerText.includes('kaydedildi')")
    assert app.page.input_value("#ayarlar-gemini-anahtari") == "" and len(no_key) == 1
    app.page.click("#ayarlar-gemini-sil")
    app.page.wait_for_function("() => document.getElementById('ayarlar-gemini-durum').innerText.includes('silindi')")
    assert app.page.is_hidden("#ayarlar-gemini-sil")
    assert app.problems == []


def test_workshop_button_opens_the_key_field(app):
    without_key(app)
    open_research(app)
    app.page.click("#anahtar-uyarisi button")
    app.page.wait_for_selector("#ayarlar-gemini-anahtari", state="visible")


def test_guide_tells_where_the_key_goes(fresh_app, no_key):
    fresh_app.open()
    fresh_app.page.wait_for_selector("#rehber", state="visible")
    for _ in range(12):
        if "geriye dönük test" in fresh_app.page.inner_text("#rehber"):
            break
        fresh_app.page.click("#rehber-ileri")
    text = fresh_app.page.inner_text("#rehber")
    assert "Ayarlar → Entegrasyon" in text and "anahtarsız" in text


BUTTON = "#arastirma-kaynak button[data-kaynak=gemini]"


def open_ai_section(app):
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='entegrasyon']")
    app.page.eval_on_selector("#ayarlar-gemini-bolum", "d => { d.open = true; }")  # G-1780: küçük satırda kapalı durur


def test_key_from_environment_cannot_be_replaced_here(app, no_key, monkeypatch):
    """Ortam değişkeni dosyadan önce okunur: burada kaydetmek işe yaramazdı, "kaydedildi" yanıltırdı."""
    monkeypatch.setenv(keys.FREE_NAME, "AIza" + "x1Y2" * 9)
    app.open("#AAPL/1d")
    open_ai_section(app)
    app.page.wait_for_function("() => document.getElementById('ayarlar-gemini-durum').innerText.includes('ortam değişkeninden')")
    assert app.page.is_disabled("#ayarlar-gemini-kaydet") and app.page.is_disabled("#ayarlar-gemini-anahtari")


def test_late_status_answer_does_not_undo_a_deletion(app, no_key):
    keys.save_value(keys.FREE_NAME, "AIza" + "x1Y2" * 9)
    app.open("#AAPL/1d")
    open_ai_section(app)
    app.page.wait_for_selector("#ayarlar-gemini-sil", state="visible")
    app.page.keyboard.press("Escape")
    late = []
    app.page.route("**/api/gemini-anahtari", lambda route: late.append(route) if route.request.method == "GET" else route.continue_())
    open_ai_section(app)
    app.page.click("#ayarlar-gemini-sil")
    app.page.wait_for_function("() => document.getElementById('ayarlar-gemini-durum').innerText.includes('silindi')")
    assert late
    for route in late:
        route.fulfill(json={"var": True, "ucretli": False, "yer": "dosya"})
    app.page.wait_for_timeout(200)
    assert app.page.is_hidden("#ayarlar-gemini-sil")


def test_late_key_answer_does_not_lock_the_workshop_again(app, no_key):
    app.open("#AAPL/1d")
    late = []
    app.page.route("**/api/research/keys", lambda route: late.append(route))
    app.page.evaluate("() => document.dispatchEvent(new CustomEvent('vela:gemini-anahtari'))")
    app.page.evaluate("() => document.dispatchEvent(new CustomEvent('vela:gemini-anahtari'))")
    app.page.wait_for_timeout(200)
    assert len(late) == 2
    late[1].fulfill(json={"free": True, "paid": False, "required": True, "file": "x"})
    app.page.wait_for_function(f"() => !document.querySelector('{BUTTON}').disabled")
    late[0].fulfill(json={"free": False, "paid": False, "required": True, "file": "x"})
    app.page.wait_for_timeout(200)
    assert app.page.evaluate(f"() => document.querySelector('{BUTTON}').disabled") is False
