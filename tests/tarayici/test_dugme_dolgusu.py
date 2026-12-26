"""G-1715 (Yağız 26.12): düğmenin içi, üzerine gelince menü çizgisi gibi ortadan iki yana renkle dolar; imleç gidince
ortaya kapanır. Üst menüdeki sayfa düğmelerinde çizgi zaten var, onlar dolmaz."""

import pytest

FILL = "el => { const s = getComputedStyle(el); return [s.backgroundImage.startsWith('linear-gradient'), s.backgroundSize, s.backgroundPosition]; }"
# Yazı rengi ile (zemin + üstüne binen dolgu) arasındaki WCAG karşıtlığı; renkleri tarayıcının kendisi tuvalde karar.
CONTRAST = """el => {
  const s = getComputedStyle(el);
  const fill = s.backgroundImage.match(/(color|rgba?)\\([^)]*\\)/)[0];
  const ctx = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d');
  const paint = (colors) => {
    for (const c of colors) { ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); }
    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const base = getComputedStyle(document.body).backgroundColor;
  const back = paint([base, s.backgroundColor, fill]);
  const text = paint([s.color]);
  return (Math.max(back, text) + 0.05) / (Math.min(back, text) + 0.05);
}"""


def look(app, selector):
    app.page.wait_for_timeout(400)  # dolgu geçişi 220 ms
    return app.page.eval_on_selector(selector, FILL)


@pytest.mark.parametrize("button", ["#strateji-test-et", ".dugme-grubu button:not([aria-pressed='true']) >> nth=0",
                                    ".arac:not(.secili) >> nth=0"])
def test_button_fills_from_the_middle_on_hover_and_empties_after(app, button):
    app.open()
    target = app.page.locator(button)
    app.page.mouse.move(0, 0)
    app.page.wait_for_timeout(400)
    assert target.evaluate(FILL) == [True, "0% 100%", "50% 50%"]
    target.hover()
    app.page.wait_for_timeout(400)
    assert target.evaluate(FILL) == [True, "100% 100%", "50% 50%"]
    app.page.mouse.move(0, 0)
    app.page.wait_for_timeout(400)
    assert target.evaluate(FILL)[1] == "0% 100%"
    assert app.problems == []


def test_fill_is_animated(app):
    app.open()
    moving = app.page.eval_on_selector("#strateji-test-et", "el => getComputedStyle(el).transitionProperty")
    assert "background-size" in moving


def test_disabled_button_does_not_fill(app):
    app.open()
    app.page.eval_on_selector("#strateji-test-et", "el => { el.disabled = true; }")
    app.page.hover("#strateji-test-et", force=True)
    assert look(app, "#strateji-test-et")[1] == "0% 100%"


def test_top_bar_page_button_keeps_only_its_line(app):
    app.open()
    app.page.hover("#sayfa-piyasa-bakisi")
    assert look(app, "#sayfa-piyasa-bakisi")[0] is False


@pytest.mark.parametrize("theme", ["koyu", "acik"])
@pytest.mark.parametrize("line", ["beyaz", "mavi", "yesil", "turuncu", "mor", "sari"])
def test_text_stays_readable_on_the_fill(app, theme, line):
    app.open()
    app.page.evaluate("([t, l]) => { document.documentElement.dataset.tema = t; document.documentElement.dataset.cizgi = l; }",
                      [theme, line])
    for button in ["#strateji-test-et", ".dugme-grubu button:not([aria-pressed='true']) >> nth=0"]:
        target = app.page.locator(button)
        target.hover()
        app.page.wait_for_timeout(400)
        assert target.evaluate(CONTRAST) >= 4.5, button


# Seçili düğme "Test et" gibi dolu görünür: zemin `--vurgu`, yazı `--vurgu-yazi`; üzerine gelince de öyle kalır.
SOLID = """el => { const probe = document.body.appendChild(document.createElement('i'));
  probe.style.cssText = 'background: var(--vurgu); color: var(--vurgu-yazi)';
  const want = getComputedStyle(probe), got = getComputedStyle(el);
  const same = [got.backgroundColor === want.backgroundColor, got.color === want.color];
  probe.remove(); return same; }"""


@pytest.mark.parametrize("theme", ["koyu", "acik"])
@pytest.mark.parametrize("button", [".dugme-grubu button[aria-pressed='true'] >> visible=true >> nth=0",
                                    ".arac.secili >> nth=0"])
def test_selected_button_is_solid_like_the_run_button(app, theme, button):
    app.open()
    app.page.evaluate("t => { document.documentElement.dataset.tema = t; }", theme)
    target = app.page.locator(button)
    app.page.mouse.move(0, 0)
    app.page.wait_for_timeout(400)
    assert target.evaluate(SOLID) == [True, True]
    target.hover()
    app.page.wait_for_timeout(400)
    assert target.evaluate(SOLID) == [True, True]
    assert target.evaluate(CONTRAST) >= 4.5
    assert app.problems == []
