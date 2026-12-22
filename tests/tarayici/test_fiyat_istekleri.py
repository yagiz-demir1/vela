"""G-440: açılışta izleme listesinin fiyatları her sembol için bir kez sorulur.

12.12 ölçümü: liste açılışta iki kez çiziliyordu; ilk parçanın (10 sembol) cevabı gelmeden ikinci çizim aynı parçayı
yeniden soruyordu. Gerçek veride bu, ilk açılışta aynı sembollerin ikinci bir isteği ve tarayıcının sunucuya açtığı
6 bağlantıdan birinin boşa tutulması demekti.
"""

from urllib.parse import parse_qs, urlparse


def test_watchlist_quotes_are_requested_once_per_symbol(app):
    asked: list[str] = []
    app.page.on("request", lambda request: asked.extend(
        parse_qs(urlparse(request.url).query).get("symbols", [""])[0].split(","))
        if "/api/quotes" in request.url else None)
    app.open()
    app._wait("() => { const rows = [...document.querySelectorAll('#sembol-listesi li[data-sembol] .fiyat')];"
              " return rows.length > 0 && rows.every((cell) => cell.textContent.trim() !== ''); }",
              None, 30_000, "listedeki bütün fiyatlar")
    app.page.wait_for_timeout(500)  # geç kalan bir istek de sayılsın
    repeated = sorted({symbol for symbol in asked if asked.count(symbol) > 1})
    assert asked, "fiyat isteği hiç gitmedi"
    assert not repeated, f"aynı sembolün fiyatı birden çok kez soruldu: {repeated}"
    assert not app.problems


REASON = "Yahoo'ya ulaşılamadı. İnternet bağlantısını kontrol edip yeniden deneyin."


def _failing_rows(route, reason):
    symbols = parse_qs(urlparse(route.request.url).query)["symbols"][0].split(",")
    route.fulfill(json=[{"symbol": s, "close": None, "prev_close": None, "change": None, "date": None,
                         "error": f"{s} için veri alınamadı: {reason(s)}", "reason": reason(s)} for s in symbols])


def _note(app, words):
    app.page.wait_for_function("(w) => document.getElementById('fiyat-notu').textContent.includes(w)", arg=words)
    return app.page.inner_text("#fiyat-notu span")


def test_missing_prices_say_why_and_can_be_retried(app):
    """G-910: fiyat gelmeyince sadece "–" değil, nedeni ve "Yeniden dene" düğmesi görünür; fiyat gelince not kapanır."""
    app.page.route("**/api/quotes?*", lambda route: _failing_rows(route, lambda s: REASON))
    app.open()
    text = _note(app, "ulaşılamadı")
    assert text.endswith(REASON) and text[0].isdigit()
    app.page.unroute("**/api/quotes?*")
    app.page.click("#fiyat-notu button")
    app.page.wait_for_function("() => !document.getElementById('fiyat-notu').textContent.includes('ulaşılamadı')")
    assert app.page.locator("#sembol-listesi .fiyat").first.inner_text() not in ("", "–")


def test_different_reasons_point_to_the_row(app):
    app.page.route("**/api/quotes?*", lambda route: _failing_rows(route, lambda s: f"neden {s}"))
    app.open()
    _note(app, "üstüne gelin")
    assert "neden" in app.page.locator("#sembol-listesi .fiyat").first.get_attribute("title")


def test_lost_quote_request_is_explained(app):
    app.page.route("**/api/quotes?*", lambda route: route.abort())
    app.open()
    _note(app, "yerel sunucusuna ulaşılamadı")
