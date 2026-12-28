"""Strateji karması (07.12; 10.12'ye kadar adı "Portföy"; 24.12'den beri Strateji atölyesinin sayfası): birden çok strateji aynı hesapta test edilir;
korelasyon tablosu ve sermaye eğrileri."""

ROWS = "#portfoy-kollar .portfoy-kol"


def open_tab(app):
    app.open()
    app.open_workshop("karma")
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
    app.page.click("#portfoy-sekmeleri [data-bolum=benzerlik]")  # G-1854: üç sekme
    assert app.page.is_visible("#portfoy-korelasyon") and app.page.locator("#portfoy-korelasyon tbody tr").count() == 2
    assert app.page.is_visible("#portfoy-grafigi")
    summary = app.page.inner_text("#portfoy-ozet")
    assert "Karma getirisi" in summary and "Sharpe" in summary
    assert "Geliştirme dönemi" in app.page.text_content("#portfoy-ozet")  # "?" açıklamasında
    assert "Korelasyon nedensellik değildir" in app.page.text_content("#portfoy-notlar")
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


def test_strategy_mix_is_a_workshop_page_not_a_chart_tab(app):
    """24.12 (Yağız): karma testi grafik ekranından Strateji atölyesine taşındı. Ad "Portföy" değil (10.12)."""
    app.open()
    assert app.page.locator("#sekme-portfoy").count() == 0 and app.page.locator("#alt-panel #portfoy-test-et").count() == 0
    app.open_workshop("karma")
    assert app.page.text_content("#sayfa-karma").strip() == "Strateji karması"
    assert app.page.get_attribute("#sayfa-karma", "aria-pressed") == "true"
    assert "Portföy" not in app.page.inner_text("#karma")
    assert app.page.is_hidden("#grafik") and app.page.is_hidden("#alt-panel")  # tam sayfa
    app.page.click("#sayfa-anasayfa")
    assert not app.page.is_visible("#karma")
    assert app.problems == []


def test_cost_and_risk_rules_are_set_on_the_page(app):
    open_tab(app)
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/portfolio") else None)
    for index in range(2):
        app.page.locator(ROWS).nth(index).locator(".portfoy-hedef").select_option("Emtia")
    app.page.click("#karma [data-risk-ac]")
    app.page.fill("#risk-oynaklik", "15")
    app.page.click("#risk-formu button[type=submit]")
    assert "15" in app.page.text_content("#karma [data-risk-ozeti]")
    assert app.page.is_disabled("#karma-maliyet") and app.page.is_hidden("#karma-maliyet")  # maliyet piyasaya göre (varsayılan)
    assert "piyasaya göre" in app.page.inner_text("label:has(#karma-maliyet)")  # G-2108: kullanılmayan "10 bps" görünmez
    app.page.click("#karma [data-varsayim-ac]")
    app.page.select_option("#varsayim-maliyet", "fixed")
    app.page.click("#varsayim-formu button[type=submit]")
    app.page.fill("#karma-maliyet", "25")
    run(app)
    assert bodies[-1]["cost_bps"] == 25 and bodies[-1]["risk"]["vol_target_pct"] == 15
    app.page.fill("#karma-maliyet", "")
    with app.page.expect_response("**/api/strategy/portfolio", timeout=90_000):
        app.page.click("#portfoy-test-et")
    assert bodies[-1]["cost_bps"] == 10  # boş kutu maliyetsiz test demek değil
    assert app.problems == []


def test_intraday_orders_from_the_risk_window_show_their_counts(app):
    """G-1450: Risk penceresindeki kâr al karmada da çalışır; özet kaç işlemin emirle kapandığını yazar."""
    open_tab(app)
    for index in range(2):
        app.page.locator(ROWS).nth(index).locator(".portfoy-hedef").select_option("Emtia")
    app.page.click("#karma [data-risk-ac]")
    app.page.fill("#risk-kar", "3")
    app.page.click("#risk-formu button[type=submit]")
    run(app)
    row = app.page.inner_text("#portfoy-ozet .emir-satiri")
    assert "Kâr alla çıkış" in row and "Sırası bilinmeyen gün" in row
    assert app.problems == []
