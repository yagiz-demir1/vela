"""G-898: "Grafiği gizle" düğmesi: strateji paneli bütün yüksekliği kullanır; düğme ya da Esc grafiği geri getirir."""

import pytest

from test_strateji_paneli import run_test

BUTTON = "#grafigi-gizle"


@pytest.fixture
def wide(app):
    app.page.set_viewport_size({"width": 1920, "height": 940})
    app.open()
    app.page.wait_for_timeout(500)  # açılış animasyonu
    return app


def height(app, selector: str) -> float:
    box = app.page.locator(selector).bounding_box()
    return box["height"] if box else 0


def test_button_hides_the_chart_and_brings_it_back(wide):
    before = height(wide, "#alt-panel"), height(wide, "#grafik")
    assert wide.page.get_attribute(BUTTON, "aria-pressed") == "false"
    wide.page.click(BUTTON)
    assert wide.page.is_hidden(".grafik-alani") and wide.page.is_hidden("#cizim-araclari")
    assert height(wide, "#alt-panel") >= 940 * 0.8
    assert wide.page.is_visible(".izleme") and wide.page.is_visible(".ust")  # sembol seçimi ve sayfalar durur
    assert wide.page.get_attribute(BUTTON, "aria-pressed") == "true"
    wide.page.click(BUTTON)
    assert abs(height(wide, "#alt-panel") - before[0]) <= 1
    wide.page.wait_for_function("(h) => Math.abs(document.querySelector('#grafik canvas').closest('#grafik').getBoundingClientRect().height - h) <= 1",
                                arg=before[1])
    assert wide.problems == []


def test_escape_restores_but_not_while_typing_code(wide):
    wide.page.click(BUTTON)
    wide.page.click("#strateji-kodu")
    wide.page.keyboard.press("Escape")
    assert wide.page.is_hidden(".grafik-alani")
    wide.page.click("#sekme-sonuc")
    wide.page.click("#test-ayarlari")  # açık menü: ilk Esc menüyü kapatır
    wide.page.keyboard.press("Escape")
    assert wide.page.is_hidden("#test-ayar-menusu") and wide.page.is_hidden(".grafik-alani")
    wide.page.keyboard.press("Escape")
    assert wide.page.is_visible(".grafik-alani")
    assert wide.page.get_attribute(BUTTON, "aria-pressed") == "false"


def test_a_test_runs_while_the_chart_is_hidden(wide):
    wide.page.click(BUTTON)
    run_test(wide)
    wide.strategy_tab("sonuc")
    assert wide.page.is_visible("#alt-sonuc") and "%" in wide.page.inner_text("#alt-sonuc")
    assert wide.page.is_hidden(".grafik-alani")
    wide.page.click(BUTTON)
    # Grafik kütüphanesi kutunun yeni boyutunu bir sonraki karede öğrenir (22.12: GitHub'da ara sıra düşüyordu).
    wide.page.wait_for_selector("#grafik canvas >> nth=0", state="visible", timeout=5_000)
    assert wide.problems == []


def test_choice_is_not_remembered(wide):
    wide.page.click(BUTTON)
    wide.page.reload()
    wide.wait_until_ready()
    assert wide.page.is_visible(".grafik-alani")
