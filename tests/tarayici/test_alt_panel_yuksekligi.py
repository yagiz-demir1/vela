"""G-896: strateji paneli alçak açılır, grafiğe daha çok yer kalır; panel üst kenarından sürüklenerek boyutlanır."""

import pytest

KEY = "vela.altPanelYuksekligi"
HANDLE = "#alt-panel-ayirici"
SIZES = """() => ({ chart: document.querySelector('.grafik-alani').getBoundingClientRect().height,
  panel: document.getElementById('alt-panel').getBoundingClientRect().height })"""


@pytest.fixture
def wide(app):
    app.page.set_viewport_size({"width": 1920, "height": 940})
    app.open()
    app.strategy_tab("kod")
    app.page.wait_for_timeout(500)  # açılış animasyonu
    return app


def sizes(app) -> dict:
    return app.page.evaluate(SIZES)


def drag(app, dy: int) -> None:
    box = app.page.locator(HANDLE).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    app.page.mouse.move(x, y)
    app.page.mouse.down()
    app.page.mouse.move(x, y + dy, steps=4)
    app.page.mouse.up()


def test_chart_gets_most_of_the_window_by_default(wide):
    size = sizes(wide)
    assert size["chart"] >= 940 * 0.55 and size["panel"] <= 940 * 0.35, size
    assert size["panel"] < 290  # eski yükseklikten alçak
    assert wide.problems == []


def test_dragging_resizes_and_the_height_is_remembered(wide):
    before = sizes(wide)
    drag(wide, -120)
    after = sizes(wide)
    assert abs(after["panel"] - before["panel"] - 120) <= 2, (before, after)
    assert abs(before["chart"] - after["chart"] - 120) <= 2, (before, after)
    assert float(wide.page.evaluate("(key) => localStorage.getItem(key)", KEY)) == round(after["panel"])
    wide.page.reload()
    wide.wait_until_ready()
    wide.page.wait_for_timeout(500)
    assert abs(sizes(wide)["panel"] - after["panel"]) <= 1
    wide.page.dblclick(HANDLE)  # çift tık: varsayılan yükseklik
    assert abs(sizes(wide)["panel"] - before["panel"]) <= 1
    assert wide.page.evaluate("(key) => localStorage.getItem(key)", KEY) is None
    assert wide.problems == []


def test_height_has_limits_also_in_a_smaller_window(wide):
    drag(wide, 900)
    assert sizes(wide)["panel"] >= 100
    drag(wide, -900)
    size = sizes(wide)
    assert size["chart"] >= 150, size
    wide.page.set_viewport_size({"width": 1100, "height": 620})  # büyükken saklanan yükseklik küçük pencereyi doldurmaz
    wide.page.wait_for_timeout(200)
    assert sizes(wide)["chart"] >= 100, sizes(wide)


def test_keyboard_resizes(wide):
    before = sizes(wide)["panel"]
    wide.page.focus(HANDLE)
    wide.page.keyboard.press("ArrowUp")
    assert sizes(wide)["panel"] > before
    wide.page.keyboard.press("ArrowDown")
    assert abs(sizes(wide)["panel"] - before) <= 1


@pytest.mark.parametrize("name, scroller", [("kod", "#strateji-kodu"), ("kayitli", "#alt-kayitli")])
def test_panel_content_scrolls_to_its_end(wide, name, scroller):
    wide.strategy_tab(name)
    end = wide.page.evaluate("""([selector, name]) => {
      const root = document.querySelector(selector);
      if (root.tagName === 'TEXTAREA') {
        root.value = Array.from({ length: 200 }, (_, i) => `# ${i}`).join('\\n');
        root.scrollTop = root.scrollHeight;
        return root.scrollTop > 0 && root.getBoundingClientRect().bottom <= innerHeight;
      }
      const body = root.querySelector('tbody');
      for (let i = 0; i < 60; i += 1) { const tr = document.createElement('tr'); tr.innerHTML = '<td>x</td>'; body.append(tr); }
      const last = body.lastElementChild;
      last.scrollIntoView({ block: 'end' });
      const box = last.getBoundingClientRect();
      return box.bottom <= document.getElementById('alt-panel').getBoundingClientRect().bottom + 1;
    }""", [scroller, name])
    assert end
