"""Strateji karması sekmesi (07.12; 10.12'ye kadar adı "Portföy"): birden çok strateji aynı hesapta test edilir;
korelasyon tablosu ve sermaye eğrileri."""

ROWS = "#portfoy-kollar .portfoy-kol"


def open_tab(app):
    app.open()
    app.strategy_tab("portfoy")
    app.page.wait_for_function("() => document.querySelectorAll('#portfoy-kollar .portfoy-kol').length >= 2")


def run(app, expect="tamam"):
    app.page.click("#portfoy-test-et")
    app._wait("(state) => document.getElementById('portfoy-durum').dataset.durum === state", expect, 90_000,
              f"Karma testi '{expect}' durumuna gelmedi")


def test_two_strategies_are_tested_together_with_correlation(app):
    open_tab(app)
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/portfolio") else None)
    rows = app.page.locator(ROWS)
    assert rows.count() == 2
    for index in range(2):
        rows.nth(index).locator(".portfoy-hedef").select_option("Emtia")
    run(app)

    sleeves = bodies[-1]["sleeves"]
    assert len(sleeves) == 2 and all(sleeve["universe"] == "Emtia" for sleeve in sleeves)
    assert all("@strateji" in sleeve["code"] for sleeve in sleeves) and "weight" not in sleeves[0]
    table = app.page.locator("#portfoy-tablosu tbody tr")
    assert table.count() == 3  # iki strateji ve portföy satırı
    assert "Hepsi birlikte" in table.nth(2).inner_text()
    assert "%50" in table.nth(0).inner_text()  # pay boşsa eşit
    assert app.page.is_visible("#portfoy-korelasyon") and app.page.locator("#portfoy-korelasyon tbody tr").count() == 2
    assert app.page.is_visible("#portfoy-grafigi")
    summary = app.page.inner_text("#portfoy-ozet")
    assert "Karma getirisi" in summary and "Karma Sharpe" in summary
    assert "Geliştirme dönemi" in app.page.inner_text("#portfoy-baslik")
    assert "Korelasyon nedensellik değildir" in app.page.inner_text("#portfoy-notlar")
    assert app.problems == []


def test_rows_can_be_added_removed_and_weights_must_be_complete(app):
    open_tab(app)
    sent = []
    app.page.on("request", lambda request: sent.append(request.url)
                if request.url.endswith("/api/strategy/portfolio") else None)
    app.page.click("#portfoy-ekle")
    assert app.page.locator(ROWS).count() == 3
    app.page.locator(ROWS).nth(2).locator(".portfoy-sil").click()
    assert app.page.locator(ROWS).count() == 2

    app.page.locator(ROWS).nth(0).locator(".portfoy-pay").fill("70")
    run(app, expect="hata")
    assert "Payı ya her stratejiye yaz ya hiçbirine" in app.page.inner_text("#portfoy-durum")
    assert sent == []  # eksik payla istek gönderilmez

    app.page.locator(ROWS).nth(0).locator(".portfoy-sil").click()
    run(app, expect="hata")
    assert "En az iki strateji" in app.page.inner_text("#portfoy-durum")
    assert app.problems == []


def test_tab_is_named_strategy_mix_not_portfolio(app):
    """10.12 (Yağız): Vela alım-satım platformu değil; sekmenin adı "Portföy" değil "Strateji karması"."""
    app.open()
    assert app.page.text_content("#sekme-portfoy").strip() == "Strateji karması"
    app.strategy_tab("portfoy")
    assert app.page.get_attribute("#sekme-portfoy", "aria-selected") == "true"
    assert "Portföy" not in app.page.inner_text("#alt-portfoy")
    assert app.problems == []
