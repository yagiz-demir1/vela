"""G-2258, G-2259: çevrilmiş grafikte alarm seviyesi, başka parada ölçülen testte işlem tablosu hangi parada olduğunu söyler."""

from test_strateji_paneli import run_test


def test_alarm_level_follows_the_currency_of_the_chart(app):
    app.open()
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector("#alt-alarm", state="visible")
    local = float(app.page.input_value("#alarm-seviye"))
    assert app.page.inner_text("#alarm-para") == ""

    app.page.evaluate("() => document.querySelector('[data-para=\"USD\"]').click()")
    app.page.wait_for_function("(old) => { const v = document.getElementById('alarm-seviye').value; return v && Number(v) !== old; }", arg=local)
    assert app.page.inner_text("#alarm-para") == "(USD)" and float(app.page.input_value("#alarm-seviye")) < local
    app.page.fill("#alarm-seviye", "1.5")
    app.page.click("#alarm-ekle")
    app.page.wait_for_selector("#alarm-tablosu tbody tr[data-id]")
    assert "1.5 USD" in app.page.inner_text("#alarm-tablosu tbody tr[data-id]")

    app.page.evaluate("() => document.querySelector('[data-para=\"\"]').click()")
    app.page.wait_for_function("(old) => Number(document.getElementById('alarm-seviye').value) === old", arg=local)
    assert app.page.inner_text("#alarm-para") == "" and app.problems == []


def test_alarm_opened_while_the_new_currency_loads_waits_for_its_price(app):
    app.open()
    local = app.page.evaluate("async () => (await import('/static/js/state.js')).state.bars.at(-1).close")
    waiting = []
    app.page.route("**/api/candles**", lambda route: waiting.append(route))
    app.page.evaluate("() => document.querySelector('[data-para=\"USD\"]').click()")
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector("#alt-alarm", state="visible")
    assert app.page.inner_text("#alarm-para") == "(USD)" and app.page.input_value("#alarm-seviye") == ""
    for route in waiting:
        route.continue_()
    app.page.wait_for_function("() => document.getElementById('alarm-seviye').value")
    assert waiting and float(app.page.input_value("#alarm-seviye")) < local and app.problems == []


def test_trade_table_names_its_currencies(app):
    app.open()
    app.page.evaluate("""() => localStorage.setItem('vela.varsayimlar', JSON.stringify({ execution: 'close', borrow_bps: 0, currency: 'USD' }))""")
    app.page.reload()
    app.wait_until_ready()
    run_test(app)
    app.strategy_tab("sonuc")
    heads = app.page.locator("#islem-tablosu thead th").all_inner_texts()
    assert {"Giriş fiyatı (TRY)", "Çıkış fiyatı (TRY)", "Getiri (USD)", "En kötü (USD)", "En iyi (USD)", "Yön"} <= set(heads)
    assert app.problems == []
