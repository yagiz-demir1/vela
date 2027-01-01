"""G-341 (Yağız 11.12): Test varsayımlarında sonuç para birimi TL / EUR ve karşılaştırma (al-tut, endeks, faiz)."""

from test_strateji_paneli import run_single


def choose(app, currency, benchmark):
    app.reveal("#varsayimlar")
    app.page.click("#varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    app.page.select_option("#varsayim-para", currency)
    app.page.select_option("#varsayim-karsilastirma", benchmark)
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")


def test_index_benchmark_and_eur_result(app):
    app.open()  # THYAO.IS: BIST → BIST 100
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/test") else None)
    choose(app, "EUR", "index")
    label = app.page.inner_text("#varsayimlar")
    assert "EUR" in label and "endekse karşı" in label
    run_single(app)
    assert bodies[-1]["benchmark"] == "index" and bodies[-1]["assumptions"]["currency"] == "EUR"
    assert "benchmark" not in bodies[-1]["assumptions"]
    cards = app.page.inner_text("#strateji-ozet .kartlar")
    assert "BIST 100 endeksi" in cards and "Sharpe farkı (karşılaştırmaya göre)" in cards
    notes = app.page.inner_text("#strateji-notlar")
    assert "EUR bazında" in notes and "Karşılaştırma: BIST 100 endeksi al-tut (EUR" in notes

    app.page.reload()  # seçim saklanır
    app.wait_until_ready()
    assert "endekse karşı" in app.page.inner_text("#varsayimlar")
    choose(app, "TRY", "hold")
    run_single(app)
    assert bodies[-1]["benchmark"] == "hold"
    assert "Al-tut" in app.page.inner_text("#strateji-ozet .kartlar")
    assert not app.problems, app.problems


def test_history_shows_which_benchmark_was_used(app):
    """İnceleme 11.12: geçmişte bütün satırlar "Al-tut" görünüyordu; endekse karşı test kendi adıyla görünür."""
    from test_gecmis_sayfasi import ROWS, clear_history, open_history

    app.open()
    clear_history(app)
    choose(app, "local", "index")
    run_single(app)
    choose(app, "local", "hold")
    run_single(app)
    open_history(app, 2)
    for i in range(2):
        app.page.locator(f"{ROWS} input[type=checkbox]").nth(i).check()
    app.page.click("#gecmis-karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablosu")
    rows = app.page.locator('#karsilastirma-tablosu tr:has(th:text-is("Varsayımlar")) td')  # G-1850: kayıtlar yan yana
    assert "karşılaştırma" not in rows.nth(0).inner_text()  # en yeni: al-tut
    assert "karşılaştırma: BIST 100 endeksi" in rows.nth(1).inner_text()
    assert not app.problems, app.problems
