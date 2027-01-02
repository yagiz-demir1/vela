"""G-2352: ekranı ikiye böl. Sağda ikinci grafik; seçim saklanır, tekrar oynatmada sonrası orada da görünmez."""
from test_cizim_araclari import at, settle


def ready(app, text):
    app._wait("(text) => (document.getElementById('ikinci-grafik').dataset.hazir ?? '').startsWith(text)", text,
              10_000, f"İkinci grafik hazır olmadı: {text}")


def candle_count(app):
    return int(app.page.get_attribute("#ikinci-grafik", "data-mum"))


def test_split_shows_weekly_of_same_symbol_and_is_remembered(app):
    app.open()
    assert app.page.is_hidden("#ikinci-grafik")  # varsayılan kapalı
    full = app.page.locator("#grafik").bounding_box()["width"]
    app.page.click("#ekrani-bol")
    ready(app, "THYAO.IS/1w")
    assert 0 < candle_count(app) < full
    assert app.page.locator("#grafik").bounding_box()["width"] < 0.6 * full
    app.page.click('#ikinci-grafik [data-dilim="1mo"]')
    ready(app, "THYAO.IS/1mo")
    app.open()
    ready(app, "THYAO.IS/1mo")
    app.page.click("#ekrani-bol")
    assert app.page.is_hidden("#ikinci-grafik")
    assert app.page.locator("#grafik").bounding_box()["width"] == full
    assert app.problems == []


def test_crosshair_moves_in_both_charts(app):
    app.open()
    app.page.click("#ekrani-bol")
    ready(app, "THYAO.IS/1w")
    settle(app)
    last = app.page.inner_text("#mum-bilgisi")
    before = app.page.inner_text("#ikinci-grafik .mum-bilgisi")
    app.page.mouse.move(*at(app, 60, 120))
    app.page.mouse.move(*at(app, 70, 130))
    app._wait("(old) => document.querySelector('#ikinci-grafik .mum-bilgisi').innerText !== old", before, 10_000,
              "İmleç ikinci grafikte gezmedi")
    main = app.page.inner_text("#mum-bilgisi")
    box = app.page.locator("#ikinci-grafik").bounding_box()
    app.page.mouse.move(box["x"] + 60, box["y"] + 150)
    app.page.mouse.move(box["x"] + 70, box["y"] + 160)
    app._wait("(old) => document.getElementById('mum-bilgisi').innerText !== old", main, 10_000,
              "İmleç ana grafikte gezmedi")
    app.page.mouse.move(box["x"] - 5, box["y"] - 30)  # fare grafikten çıktı: öteki grafikte de imleç kalmaz
    app._wait("(old) => document.getElementById('mum-bilgisi').innerText === old", last, 10_000,
              "İmleç ana grafikte asılı kaldı")
    assert app.problems == []


def test_replay_hides_the_future_in_the_second_chart(app):
    app.open()
    app.page.click("#ekrani-bol")
    ready(app, "THYAO.IS/1w")
    everything = candle_count(app)
    app.page.click("#tekrar-oynat")
    settle(app)
    app.page.mouse.click(*at(app, 150, 150))
    app._wait("() => Number(document.getElementById('grafik').dataset.tekrar) > 2", None, 10_000, "Tekrar başlamadı")
    assert 0 < candle_count(app) < everything
    app.page.click('[data-tekrar="kapat"]')
    assert candle_count(app) == everything
    assert app.problems == []
