"""G-1961: açılır listeler sistemin düz listesiyle değil uygulamanın kendi menüsüyle açılır (Yağız 27.12)."""

import pytest
from test_tema_uyumu import set_theme

LISTS = "select:not([multiple], [size])"
OPTION_COLORS = """(select) => [...select.options].filter((o) => o.checkVisibility()).map((o) => {
  const [text, own] = [getComputedStyle(o).color, getComputedStyle(o).backgroundColor];
  return [text, own === 'rgba(0, 0, 0, 0)' ? getComputedStyle(select, '::picker(select)').backgroundColor : own];
})"""


def luminance(color):
    parts = [float(p) / 255 for p in color[color.index("(") + 1:-1].split(",")[:3]]
    r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def open_list(app):
    app.open()
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-olaylar")
    app.page.wait_for_function("() => document.getElementById('olaylar-turu').options.length > 2")
    app.page.click("#olaylar-turu")
    app.page.wait_for_function("() => document.getElementById('olaylar-turu').matches(':open')")
    return app.page.locator("#olaylar-turu")


def test_every_list_uses_the_app_menu(app):
    app.open()
    looks = app.page.eval_on_selector_all(LISTS, "(all) => all.map((s) => [s.id, getComputedStyle(s).appearance])")
    assert len(looks) > 40
    assert [name for name, look in looks if look not in ("base-select", "none")] == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_open_menu_is_readable_and_follows_the_theme(app, theme):
    app.open()
    set_theme(app, theme)
    lists = open_list(app)
    colors = lists.evaluate(OPTION_COLORS)
    assert len(colors) > 2
    assert min(contrast(text, back) for text, back in colors) >= 4.5
    panel = app.page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--kontrol').trim()")
    shown = lists.evaluate("(s) => getComputedStyle(s, '::picker(select)').backgroundColor")
    assert shown == "rgb({}, {}, {})".format(*(int(panel[i:i + 2], 16) for i in (1, 3, 5)))


def test_keyboard_and_mouse_still_choose(app):
    app.open()
    lists = open_list(app)
    app.page.keyboard.press("Escape")
    app.page.wait_for_function("() => !document.getElementById('olaylar-turu').matches(':open')")
    lists.click()
    option = lists.locator("option").nth(1)
    name = option.inner_text()
    option.click()
    app.page.wait_for_selector("#olaylar-dosya h1", state="visible")
    assert app.page.inner_text("#olaylar-dosya h1") == name


def test_long_names_stay_on_one_line(app):
    app.open()
    app.page.click("#sayfa-atolye")
    app.page.click("#sayfa-parametre")
    heights = app.page.eval_on_selector_all(f"#parametre {LISTS}", "(all) => all.filter((s) => s.checkVisibility()).map((s) => s.offsetHeight)")
    assert heights and max(heights) < 48  # iki satır olsa 50'yi geçerdi


def test_escape_closes_only_the_list_and_not_the_menu_around_it(app):
    app.open()
    app.page.click("#sekme-sonuc")
    app.page.click("#test-ayarlari")
    app.page.click("#strateji-donem")
    app.page.wait_for_function("() => document.getElementById('strateji-donem').matches(':open')")
    app.page.keyboard.press("Escape")  # ilk Esc yalnız listeyi kapatır
    app.page.wait_for_function("() => !document.getElementById('strateji-donem').matches(':open')")
    assert app.page.is_visible("#test-ayar-menusu")
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#test-ayar-menusu")
