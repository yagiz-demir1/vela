"""G-2351: mum mum tekrar oynatma. Seçilen günden sonrası mumda, göstergede ve bilgi satırında görünmez."""
import pytest

from test_cizim_araclari import at, settle


def replay(app):
    return app.page.get_attribute("#grafik", "data-tekrar")


def press(app, name):
    app.page.click(f'[data-tekrar="{name}"]')


@pytest.fixture
def started(app):
    app.open()
    app.page.click("#tekrar-oynat")
    assert replay(app) == "sec"
    settle(app)
    app.page.mouse.move(*at(app, 350, 150))
    app.page.mouse.click(*at(app, 400, 150))
    app._wait("() => Number(document.getElementById('grafik').dataset.tekrar) > 2", None, 10_000, "Tekrar başlamadı")
    return app


def test_replay_steps_forward_and_back_and_shows_only_past_candles(started):
    app = started
    start = int(replay(app))
    times = app.page.evaluate("async () => (await (await fetch('/api/candles?symbol=THYAO.IS')).json()).candles"
                              ".map((c) => c.close)")
    assert start < len(times)
    app.page.mouse.move(5, 5)  # imleç dışarıda: bilgi satırı son görünen mumu yazar
    press(app, "ileri")
    assert int(replay(app)) == start + 1
    shown = app.page.inner_text("#mum-bilgisi").replace(".", "").replace(",", ".")
    assert f"{times[start]:.2f}" in shown
    press(app, "geri")
    press(app, "geri")
    assert int(replay(app)) == start - 1
    press(app, "son")
    assert int(replay(app)) == len(times)
    assert app.page.is_disabled('[data-tekrar="ileri"]')
    press(app, "kapat")
    assert replay(app) == "" and app.page.is_hidden("#tekrar-cubugu")
    assert app.problems == []


def test_screen_stays_where_the_day_was_picked(started):
    """Seçilen mum tıklanan yerde kalır: mavi bölümün sol kenarı o noktadadır."""
    app = started
    app.page.mouse.move(5, 5)
    settle(app)
    date = app.page.inner_text("#tekrar-tarihi")
    app.page.mouse.move(*at(app, 390, 150))
    app.page.mouse.move(*at(app, 400, 150))
    closes = app.page.evaluate("async () => (await (await fetch('/api/candles?symbol=THYAO.IS')).json()).candles"
                               ".map((c) => c.close)")
    shown = app.page.inner_text("#mum-bilgisi").replace(".", "").replace(",", ".")
    assert date and f"{closes[int(replay(app)) - 1]:.2f}" in shown


def test_replay_plays_by_itself_and_pauses(started):
    app = started
    start = int(replay(app))
    for _ in range(3):
        press(app, "hiz")  # 10×
    press(app, "oynat")
    app._wait("(n) => Number(document.getElementById('grafik').dataset.tekrar) >= n", start + 3, 10_000, "Mumlar ilerlemedi")
    press(app, "oynat")
    paused = replay(app)
    app.page.wait_for_timeout(400)
    assert replay(app) == paused
    assert app.problems == []


def test_new_symbol_ends_replay(started):
    app = started
    app.page.click("#zaman-dilimleri button:has-text('1H')")
    app._wait("() => document.getElementById('grafik').dataset.tekrar === ''", None, 10_000, "Tekrar kapanmadı")
    assert app.page.is_hidden("#tekrar-cubugu")
    assert app.problems == []
