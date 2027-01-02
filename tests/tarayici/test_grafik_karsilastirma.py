"""G-2343: başka bir sembolü grafiğin üstüne koymak."""

import json

ROWS = "#karsilastirma-listesi .karsilastirma-satiri"
READY = f"(n) => {{ const rows = [...document.querySelectorAll('{ROWS}')]; return rows.length === n && rows.every((r) => r.innerText.includes('%')); }}"


def saved(app):
    return json.loads(app.page.evaluate("() => localStorage.getItem('vela.karsilastir')") or "[]")


def compare_with(app, text):
    app.page.click("#karsilastir-dugmesi")
    app.page.fill("#grafik-karsilastir-ara", text)
    app.page.wait_for_selector("#grafik-karsilastir-penceresi .sp-satir")
    app.page.keyboard.press("Enter")


def test_another_symbol_can_be_put_on_the_chart_and_removed(app):
    app.open("#THYAO.IS/1d")
    assert app.page.locator(ROWS).count() == 0
    compare_with(app, "GARAN")
    app.page.wait_for_function(READY, arg=2)  # ana sembol ve eklenen
    assert saved(app) == ["GARAN.IS"]
    compare_with(app, "GARAN")  # ikinci kez eklenmez
    assert saved(app) == ["GARAN.IS"]

    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(READY, arg=2)
    # Yüzdeler ekrandaki ilk mumdan hesaplanır: geçmişe kaydırınca değişir.
    start = f"() => document.querySelector('{ROWS}').title"  # başlangıç tarihi
    before = app.page.evaluate(start)
    box = app.page.locator("#grafik").bounding_box()
    app.page.mouse.move(box["x"] + 300, box["y"] + 200)
    app.page.mouse.down()
    app.page.mouse.move(box["x"] + 600, box["y"] + 200, steps=5)
    app.page.mouse.up()
    app.page.wait_for_function(f"(old) => ({start})() !== old", arg=before)

    app.page.goto(app.base_url + "#THYAO.IS/1w")
    app.wait_for_legend("1H")
    app.page.wait_for_function(READY, arg=2)
    app.page.click(f"{ROWS} .gosterge-kaldir")
    app.page.wait_for_function(f"() => document.querySelectorAll('{ROWS}').length === 0")
    assert saved(app) == []
    assert app.problems == []


def test_the_open_symbol_is_not_compared_with_itself(app):
    app.open("#THYAO.IS/1d")
    compare_with(app, "GARAN")
    app.page.wait_for_function(READY, arg=2)
    app.page.goto(app.base_url + "#GARAN.IS/1d")
    app.wait_for_legend("GARAN")
    app.page.wait_for_function(f"() => document.querySelectorAll('{ROWS}').length === 0")
    app.page.goto(app.base_url + "#THYAO.IS/1d")
    app.page.wait_for_function(READY, arg=2)
    assert app.problems == []


def test_compared_symbols_share_a_percent_scale_or_get_their_own_price_scale(app):
    app.open("#THYAO.IS/1d")
    compare_with(app, "GARAN")
    app.page.wait_for_function(READY, arg=2)
    chosen = "[data-olcek][aria-pressed=true]"
    assert app.page.get_attribute(chosen, "data-olcek") == "yuzde"
    assert app.page.locator(".karsilastirma-fiyati").count() == 0
    app.page.click("[data-olcek=fiyat]")
    app.page.wait_for_function("() => document.querySelectorAll('.karsilastirma-fiyati').length === 1")
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(READY, arg=2)
    assert app.page.get_attribute(chosen, "data-olcek") == "fiyat"
    app.page.click("#log-olcek")
    app.page.click("#log-olcek")
    app.page.click("[data-olcek=yuzde]")
    app.page.wait_for_function("() => document.querySelectorAll('.karsilastirma-fiyati').length === 0")
    app.page.click(f"{ROWS} .gosterge-kaldir")
    app.page.wait_for_function(f"() => document.querySelectorAll('{ROWS}').length === 0")
    assert app.page.locator("[data-olcek]").count() == 0
    assert app.problems == []


def test_changing_the_timeframe_with_the_mouse_on_the_chart_keeps_the_comparison(app):
    """G-2354: yüklenirken gelen imleç olayı eski başlangıcı yeni mumlarda arayıp grafiği boş bırakıyordu."""
    app.open("#THYAO.IS/1d")
    compare_with(app, "GARAN")
    app.page.wait_for_function(READY, arg=2)
    box = app.page.locator("#grafik").bounding_box()
    loaded = "async (tf) => { const { state } = await import('/static/js/state.js'); return state.barsReady && state.timeframe === tf; }"
    for timeframe in ("1w", "1d", "1w"):
        # Geçmişe kaydır: başlangıç mumu değişir, imleç grafiğin üstünde kalır.
        app.page.mouse.move(box["x"] + 300, box["y"] + 200)
        app.page.mouse.down()
        app.page.mouse.move(box["x"] + 600, box["y"] + 200, steps=5)
        app.page.mouse.up()
        app.page.goto(app.base_url + f"#THYAO.IS/{timeframe}")
        app._wait(loaded, timeframe, 10_000, "yeni mumlar gelmedi")
        app.page.wait_for_function(READY, arg=2)
    assert app.problems == []
