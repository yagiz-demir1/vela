"""G-893: endeks vadelileri (ES, NQ, YM, RTY) Endeksler'den ayrı, "Vadeli" listesinde durur."""

from test_dil import open_in, wait_for_chart
from test_liste_sembol_gorunumu import open_list
from test_strateji_paneli import run_test

ROWS = """() => [...document.querySelectorAll('#sembol-listesi li[data-sembol]')].map((li) =>
  [li.dataset.sembol, li.querySelector('.kod').textContent, li.querySelector('.ad').textContent])"""


def symbols(app, label: str) -> list[str]:
    open_list(app, label)
    return [row[0] for row in app.page.evaluate(ROWS)]


def test_index_futures_have_their_own_list(app):
    app.open()
    assert not [symbol for symbol in symbols(app, "Endeksler") if symbol.endswith("=F")]
    assert symbols(app, "Vadeli") == ["ES=F", "NQ=F", "YM=F", "RTY=F"]
    rows = app.page.evaluate(ROWS)
    assert [code for _, code, _ in rows] == ["ES", "NQ", "YM", "RTY"]
    assert all(name.endswith("(vadeli)") for _, _, name in rows), rows


def test_commodity_futures_stay_in_the_commodity_list(app):
    app.open()
    commodities = symbols(app, "Emtia")
    assert {"GC=F", "CL=F", "ZW=F"} <= set(commodities)
    assert not set(commodities) & set(symbols(app, "Vadeli"))


def test_selecting_a_future_opens_the_futures_list_and_its_chart(app):
    app.open("#ES=F/1d")
    assert app.page.inner_text('#liste-secimi button[aria-pressed="true"]') == "Vadeli"
    assert app.page.locator('#sembol-listesi li[data-sembol="ES=F"] button[aria-current="true"]').count() == 1
    assert app.problems == []


def test_chart_and_test_result_warn_about_spliced_contracts(app):
    """G-1520: petrol, gaz ve tahılda uyarı grafikte sürekli, test sonucunda uyarı kutusunda durur; altında yoktur."""
    app.open("#CL=F/1d")
    wait_for_chart(app, "Vadeli seri: sözleşme geçişleri düzeltilmemiş")
    assert "gerçek fondan (USO) yılda yaklaşık 10 puan fazla" in app.page.inner_text("#mum-bilgisi")
    app.page.fill("#strateji-kodu", '@strateji(ad="Ort")\ndef k(f, g, p):\n    o = g.sma(20)\n    return f.close > o, f.close < o\n')
    run_test(app)
    boxes = app.page.locator("#strateji-notlar .uyari-kutusu").all_inner_texts()
    assert sum(text.startswith("Vadeli seri: CL=F") for text in boxes) == 1, boxes
    app.open("#GC=F/1d")
    wait_for_chart(app, "GC=F")
    wait_for_chart(app, "Hacim")
    assert "Vadeli seri" not in app.page.inner_text("#mum-bilgisi")
    assert app.problems == []


def test_chart_warning_is_translated(app):
    for language, word in (("en", "contract rolls are not adjusted"), ("de", "Kontraktwechsel sind nicht bereinigt")):
        open_in(app, language)
        app.page.evaluate("() => { location.hash = '#NG=F/1d'; }")
        wait_for_chart(app, word)
