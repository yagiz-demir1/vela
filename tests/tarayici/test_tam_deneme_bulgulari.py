"""25.12 tam denemesi (bulgular-13), ekran tarafı: karma ve faktör eğrisinin sayıları (G-1533). Göstergeler `tests/test_ust_dilim_seriler.py`de, karma ve toplu test `tests/test_karma_eski_yillar.py`dedir."""

import re

import test_faktor_testi as factor
import test_portfoy_testi as mix

# Tuvale yazılan yazılar, tuvalin içinde olduğu kutunun kimliğiyle saklanır (eksen sayıları HTML'de yok).
SPY = """
window.yazilar = {};
const fill = CanvasRenderingContext2D.prototype.fillText;
CanvasRenderingContext2D.prototype.fillText = function (text, ...rest) {
  const box = this.canvas.closest?.('[id$="-grafigi"]');
  if (box) (window.yazilar[box.id] ??= new Set()).add(String(text));
  return fill.call(this, text, ...rest);
};
"""


def axis_numbers(app, box):
    app.page.wait_for_function("(id) => [...(window.yazilar[id] ?? [])].some((text) => /^\\d+[.,]\\d+$/.test(text))", arg=box)
    texts = app.page.evaluate("(id) => [...window.yazilar[id]]", box)
    return [text for text in texts if re.fullmatch(r"\d+[.,]\d+", text)]


def test_mix_and_factor_curves_write_numbers_like_the_other_curves(app):
    app.page.add_init_script(SPY)
    mix.open_tab(app)
    for index in range(2):
        app.page.locator(mix.ROWS).nth(index).locator(".portfoy-hedef").select_option("Emtia")
    mix.run(app)
    numbers = axis_numbers(app, "portfoy-grafigi")
    assert numbers and not [text for text in numbers if "." in text], numbers
    assert app.page.locator("#portfoy-grafigi a[href*='tradingview']").count() == 0

    factor.open_tab(app)
    app.page.select_option("#faktor-liste", "BIST30")
    app.page.select_option("#faktor-oran", "roe")
    app.page.fill("#faktor-n", "5")
    factor.run(app)
    numbers = axis_numbers(app, "faktor-grafigi")
    assert numbers and not [text for text in numbers if "." in text], numbers
    assert app.page.locator("#faktor-grafigi a[href*='tradingview']").count() == 0
    assert app.problems == []
