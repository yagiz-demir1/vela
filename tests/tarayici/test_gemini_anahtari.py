"""G-920: Gemini anahtarı olmayan kullanıcı ne yapacağını atölyede ve rehberde görür, anahtarı Ayarlar'dan girer."""

import pytest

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
    app.page.wait_for_function("() => document.getElementById('ayarlar-deger-yapay').innerText === 'Anahtar yok'")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='yapay']")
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


def test_guide_tells_where_the_key_goes(fresh_app, no_key):
    fresh_app.open()
    fresh_app.page.wait_for_selector("#rehber", state="visible")
    for _ in range(12):
        if "geriye dönük test" in fresh_app.page.inner_text("#rehber"):
            break
        fresh_app.page.click("#rehber-ileri")
    text = fresh_app.page.inner_text("#rehber")
    assert "Ayarlar → Yapay zeka" in text and "anahtarsız" in text
