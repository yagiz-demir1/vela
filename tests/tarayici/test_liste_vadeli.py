"""G-893: endeks vadelileri (ES, NQ, YM, RTY) Endeksler'den ayrı, "Vadeli" listesinde durur."""

from test_liste_sembol_gorunumu import open_list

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
