"""G-106: tarayıcının geri/ileri tuşları uygulamanın içinde gezinir (sembol, sekme, sayfa)."""

ROWS = "#sembol-listesi li[data-sembol]"


def hash_parts(app) -> list[str]:
    return app.page.evaluate("() => decodeURIComponent(location.hash.slice(1)).split('/')")


def pick_row(app, index: int) -> str:
    row = app.page.locator(ROWS).nth(index)
    symbol = row.get_attribute("data-sembol")
    row.locator("button").first.click()
    app.wait_for_legend(symbol + " · ")
    return symbol


def current_row(app) -> str:
    return app.page.get_attribute(f'{ROWS}:has(button[aria-current="true"])', "data-sembol")


def test_back_and_forward_move_between_symbols(app):
    app.open()
    first = hash_parts(app)[0]
    second = pick_row(app, 1)
    third = pick_row(app, 2)
    assert len({first, second, third}) == 3

    app.page.go_back()
    app.wait_for_legend(second + " · ")
    assert hash_parts(app)[0] == second
    assert current_row(app) == second
    app.page.go_back()
    app.wait_for_legend(first + " · ")
    app.page.go_forward()
    app.wait_for_legend(second + " · ")
    app.page.go_forward()
    app.wait_for_legend(third + " · ")
    assert app.problems == []


def test_timeframe_replaces_and_tabs_push(app):
    app.open()
    length = app.page.evaluate("() => history.length")
    app.page.click("#zaman-dilimleri button:text-is('1H')")
    app.page.wait_for_function("() => location.hash.endsWith('/1w')")
    assert app.page.evaluate("() => history.length") == length  # zaman dilimi geçmişe eklenmez

    app.page.click("#sekme-finansallar")
    app.page.wait_for_selector("#finansallar", state="visible")
    assert hash_parts(app)[1] == "finansallar"
    app.page.go_back()
    app.page.wait_for_selector("#finansallar", state="hidden")
    assert app.page.is_visible(".grafik-alani")
    assert hash_parts(app)[1] == "1w"
    assert app.page.get_attribute("#zaman-dilimleri button:text-is('1H')", "aria-pressed") == "true"
    app.page.go_forward()
    app.page.wait_for_selector("#finansallar", state="visible")
    assert app.problems == []


def test_back_and_forward_open_and_close_pages(app):
    app.open()
    list_requests = []
    app.page.on("request", lambda request: list_requests.append(request.url) if "/api/strategies" in request.url else None)

    app.open_market("piyasa")
    app.page.wait_for_selector("#piyasa", state="visible")
    app.open_market("tarayici")
    app.page.wait_for_selector("#tarayici", state="visible")
    app.page.go_back()
    app.page.wait_for_selector("#piyasa", state="visible")
    app.page.go_back()
    app.page.wait_for_selector("#piyasa", state="hidden")
    assert app.page.evaluate("() => document.body.dataset.sayfa") == ""
    assert app.page.is_visible(".grafik-alani")
    app.page.go_forward()
    app.page.go_forward()
    app.page.wait_for_selector("#tarayici", state="visible")
    assert app.page.get_attribute("#sayfa-tarayici", "aria-pressed") == "true"

    app.page.click("#sayfa-anasayfa")  # sayfayı düğmeyle kapatmak da geçmişe yazılır
    app.page.wait_for_selector("#tarayici", state="hidden")
    app.open_workshop("arastirma")
    app.page.wait_for_selector("#arastirma", state="visible")
    app.page.go_back()
    app.page.wait_for_selector("#arastirma", state="hidden")
    opened = len(list_requests)
    app.page.go_forward()  # geri/ileri ile açılınca da açılış işi çalışır (kayıtlı stratejiler yeniden okunur)
    app.page.wait_for_selector("#arastirma", state="visible")
    app.page.wait_for_function("(n) => performance.getEntriesByType('resource')"
                               ".filter((e) => e.name.includes('/api/strategies')).length > n", arg=opened)
    # Atölye (06.12) önce son açılan alt sayfayla (ilk kez: sonuç geçmişi) açılır, sonra araştırmaya geçilir:
    # geri tuşu sırayla sonuç geçmişi, grafik, tarayıcı.
    app.page.go_back()
    app.page.wait_for_selector("#gecmis", state="visible")
    app.page.go_back()
    app.page.wait_for_selector("#gecmis", state="hidden")
    app.page.go_back()
    app.page.wait_for_selector("#tarayici", state="visible")
    assert app.problems == []


def test_editing_the_address_changes_the_chart(app):
    app.open()
    app.page.evaluate("() => { location.hash = '#AAPL/1d'; }")
    app.wait_for_legend("AAPL · ")
    assert hash_parts(app) == ["AAPL", "1d"]
    assert app.problems == []


def test_reload_keeps_the_open_page(app):
    app.open()
    app.open_workshop("gecmis")
    app.page.wait_for_selector("#gecmis", state="visible")
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_selector("#gecmis", state="visible")
    assert app.page.get_attribute("#sayfa-gecmis", "aria-pressed") == "true"
    app.page.click("#sayfa-gecmis")  # G-853: aynı düğme grafiğe döndürmez
    assert app.page.is_visible("#gecmis")
    app.page.click("#sayfa-anasayfa")  # "Anasayfa" döndürür; yenileyince grafik kalır
    app.page.wait_for_selector("#gecmis", state="hidden")
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => document.body.dataset.sayfa") == ""
    assert app.problems == []
