"""G-892: Endeksler listesinde Yahoo işaretleri (`^`, `.NYB`) görünmez, uzun kod adın üstüne binmez."""

import pytest

ROWS = """() => [...document.querySelectorAll('#sembol-listesi li[data-sembol]')].map((li) => {
  const code = li.querySelector('.kod');
  const text = document.createRange();
  text.selectNodeContents(code);
  const box = text.getBoundingClientRect();
  return { symbol: li.dataset.sembol, code: code.textContent, title: li.querySelector('button').title,
           fits: code.scrollWidth <= code.clientWidth, oneLine: text.getClientRects().length === 1,
           end: box.right, name: li.querySelector('.ad').getBoundingClientRect().left };
})"""


def open_list(app, label):
    app.page.click(f'#liste-secimi button:text-is("{label}")')
    app._wait("(l) => document.querySelector('#liste-secimi button[aria-pressed=\"true\"]')?.innerText === l",
              label, 10_000, f"{label} seçilmedi")


@pytest.mark.parametrize("width, height", [(1920, 940), (1280, 800)])  # 1280'de panel 320 px
def test_index_codes_are_clean_and_do_not_touch_the_name(app, width, height):
    app.page.set_viewport_size({"width": width, "height": height})
    app.open()
    open_list(app, "Endeksler")
    rows = {row["symbol"]: row for row in app.page.evaluate(ROWS)}
    codes = {symbol: row["code"] for symbol, row in rows.items()}
    assert codes["^NDX"] == "NDX" and codes["DX-Y.NYB"] == "DXY" and codes["^STOXX50E"] == "STOXX50E"
    assert not [code for code in codes.values() if "^" in code or ".NYB" in code]
    for symbol, row in rows.items():
        assert row["fits"] and row["oneLine"] and row["end"] <= row["name"], row
        assert symbol in row["title"]  # gerçek sembol ipucunda durur
    # Başlık satırı da aynı genişlikte sütun kullanır.
    lefts = app.page.evaluate("""() => ['.liste-baslik .bosluk', '#sembol-listesi li[data-sembol] .ad']
      .map((s) => document.querySelector(s).getBoundingClientRect().left)""")
    assert abs(lefts[0] - lefts[1]) <= 1, lefts


def test_chart_still_uses_the_real_symbol(app):
    app.open()
    open_list(app, "Endeksler")
    app.page.click('#sembol-listesi li[data-sembol="^NDX"] button')
    app._wait("() => decodeURIComponent(location.hash).startsWith('#^NDX/')", None, 20_000, "^NDX açılmadı")
    app.wait_until_ready()
    assert app.problems == []


def test_other_lists_keep_the_narrow_code_column(app):
    """Geniş kod sütunu sadece uzun kod olan listede: hisse adlarına yer kalsın."""
    app.open()
    width = "() => document.querySelector('#sembol-listesi .kod').getBoundingClientRect().width"
    narrow = app.page.evaluate(width)
    open_list(app, "Endeksler")
    assert app.page.evaluate(width) > narrow
    open_list(app, "BIST 30")
    assert app.page.evaluate(width) == narrow
