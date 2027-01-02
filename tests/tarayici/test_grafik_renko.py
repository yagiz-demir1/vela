"""G-2354: Renko, grafik türü olarak. Göstergeler, çizimler ve tekrar oynatma tuğlalarla da çalışır."""
from test_cizim_araclari import at, click, pick, settle, wait_count
from test_gostergeler import add_sma, legend_has

STATE = """async () => {
  const { state } = await import('/static/js/state.js');
  return { brick: state.brick, bars: state.bars.map(({ time, open, close }) => [time, open, close]),
    candles: state.candles.length, sma: state.indicators.flatMap((ind) => ind.data ?? []).filter((row) => row.sma > 0).length };
}"""


def chart(app):
    return app.page.evaluate(STATE)


def choose(app, selector, value):
    app.page.click("#grafik-ayarlari-dugmesi")
    with app.page.expect_response(lambda r: "/api/candles" in r.url):
        app.page.select_option(selector, value)
    app.page.keyboard.press("Escape")
    app._wait("async () => (await import('/static/js/state.js')).state.barsReady", None, 10_000, "mumlar gelmedi")
    settle(app)


def test_renko_draws_equal_bricks_and_comes_back_to_candles(app):
    app.open()
    add_sma(app)
    legend_has(app, "(20)")
    app.page.keyboard.press("Escape")
    choose(app, "#grafik-turu", "renko")
    app._wait("async () => (await import('/static/js/state.js')).state.indicators[0]?.series.length > 0", None, 10_000, "SMA çizilmedi")
    medium = chart(app)
    size = medium["brick"]
    assert size > 0 and len(medium["bars"]) > 20
    assert all(abs(abs(close - start) - size) < 1e-6 for _, start, close in medium["bars"])
    assert medium["sma"] > len(medium["bars"]) / 2  # gösterge tuğlaların üstünde
    assert "Renko" in app.page.inner_text("#mum-bilgisi")

    app.page.click("#grafik-ayarlari-dugmesi")
    assert app.page.is_visible("#grafik-tugla")
    app.page.keyboard.press("Escape")
    choose(app, "#grafik-tugla", "buyuk")
    large = chart(app)
    assert large["brick"] > size and len(large["bars"]) < len(medium["bars"])

    app.page.reload()
    app.wait_until_ready()
    assert chart(app)["brick"] == large["brick"]  # seçim saklandı
    choose(app, "#grafik-turu", "mum")
    candles = chart(app)
    assert candles["brick"] == 0 and len(candles["bars"]) == candles["candles"]
    assert app.problems == []


def test_profile_and_replay_work_on_bricks(app):
    app.open()
    choose(app, "#grafik-turu", "renko")
    pick(app, "hacim-capa")
    click(app, 400, 200)
    wait_count(app, 1)
    app.page.wait_for_function("() => Object.values(JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri || '{}'))[0]?.mum > 1")
    total = len(chart(app)["bars"])
    app.page.keyboard.press("Escape")
    app.page.click("#tekrar-oynat")
    settle(app)
    app.page.mouse.move(*at(app, 350, 150))
    app.page.mouse.click(*at(app, 400, 150))
    app._wait("() => Number(document.getElementById('grafik').dataset.tekrar) > 2", None, 10_000, "Tekrar başlamadı")
    shown = len(chart(app)["bars"])
    assert shown < total
    app.page.click('[data-tekrar="ileri"]')
    assert len(chart(app)["bars"]) == shown + 1
    assert app.problems == []
