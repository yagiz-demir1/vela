"""G-1670, G-1671: strateji panelini sekme çubuğuna küçültme ve tekrar eden grup adının kalkması."""

import pytest

from test_strateji_paneli import run_test

BUTTON = "#paneli-kucult"


@pytest.fixture
def wide(app):
    app.page.set_viewport_size({"width": 1920, "height": 940})
    app.open()
    app.page.wait_for_timeout(500)  # açılış animasyonu
    return app


def height(app, selector: str) -> float:
    box = app.page.locator(selector).bounding_box()
    return box["height"] if box else 0


def collapsed(app) -> bool:
    return app.page.is_hidden("#alt-kod") and height(app, "#alt-panel") < 70


def test_button_leaves_only_the_tab_bar_and_brings_the_panel_back(wide):
    before = height(wide, "#alt-panel"), height(wide, "#grafik")
    wide.page.click(BUTTON)
    assert collapsed(wide) and wide.page.is_visible("#sekme-kod") and wide.page.is_visible("#strateji-test-et")
    assert height(wide, "#grafik") > before[1] + 100
    assert wide.page.inner_text(BUTTON) == "▴"
    wide.page.click(BUTTON)
    assert abs(height(wide, "#alt-panel") - before[0]) <= 1
    assert wide.page.inner_text(BUTTON) == "▾" and wide.page.is_visible("#alt-kod")
    assert wide.problems == []


@pytest.mark.parametrize("target", ["#sekme-kod", "#sekme-kayitli", "#strateji-kaydet"])
def test_using_the_bar_opens_the_panel(wide, target):
    wide.page.click(BUTTON)
    wide.page.click(target)
    assert not collapsed(wide)


def test_test_button_opens_the_panel(wide):
    wide.page.click(BUTTON)
    run_test(wide)
    assert wide.page.is_visible("#strateji-ozet")
    assert wide.problems == []


def test_hiding_the_chart_and_collapsing_exclude_each_other(wide):
    wide.page.click(BUTTON)
    wide.page.click("#grafigi-gizle")
    assert wide.page.is_hidden(".grafik-alani") and wide.page.is_visible("#alt-kod")
    wide.page.click(BUTTON)
    assert wide.page.is_visible(".grafik-alani") and collapsed(wide)
    assert wide.page.get_attribute("#grafigi-gizle", "aria-pressed") == "false"


def test_choice_is_remembered(wide):
    wide.page.click(BUTTON)
    wide.page.reload()
    wide.wait_until_ready()
    assert collapsed(wide)
    wide.page.click(BUTTON)
    wide.page.reload()
    wide.wait_until_ready()
    assert wide.page.is_visible("#alt-kod")


def test_group_name_is_not_repeated_under_the_top_menu(wide):
    for nav in ("#piyasa-sekmeleri", "#tarama-sekmeleri", "#atolye-sekmeleri", "#test-sekmeleri", "#haberler-sekmeleri"):
        assert wide.page.locator(f"{nav} .kucuk-baslik").count() == 0
        assert wide.page.get_attribute(nav, "aria-label")
