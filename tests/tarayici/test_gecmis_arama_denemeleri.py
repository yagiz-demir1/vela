"""G-1595: Sonuç geçmişinde arama satırı açılınca aramadaki bütün denemeler görünür, yalnız en iyisi değil."""

import pytest
from test_dil import open_in, turkish_leftovers
from test_gecmis_ayrintisi import DETAIL, TABLE, open_detail, open_history
from test_parametre_arama import RUN_TIMEOUT

IDEAS = ["Kisa ortalama ustu", "Orta ortalama ustu", "Uzun ortalama ustu", "Kisa ortalama alti", "Uzun ortalama alti"]
RULES = ["f.close > g.sma(10)", "f.close > g.sma(20)", "f.close > g.sma(50)", "f.close < g.sma(10)", "f.close < g.sma(50)"]
LINES = "\n".join(f"        lambda: {rule},  # {i} {idea}" for i, (rule, idea) in enumerate(zip(RULES, IDEAS), 1))
CODE = ('@strateji(ad="Fikir listesi", parametreler={"fikir": 1})\ndef fikirler(f, g, p):\n    K = [\n'
        f'{LINES}\n    ]\n    x = K[p.fikir - 1]()\n    return x, ~x\n')
RUNS = f"{DETAIL} .arama-denemeleri tbody tr[data-aday]"


def run_search(app):
    """5 fikirli arama; bitince oturumun numarası."""
    session = app.page.evaluate("""async (code) => (await (await fetch('/api/research/start', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({source: 'parametre', code, universe: 'Emtia',
        ranges: {fikir: {start: 1, stop: 5, step: 1}}, cost_bps: 10, assumptions: {}})})).json()).session_id""", CODE)
    for _ in range(RUN_TIMEOUT // 250):  # `wait_for_function` söz (promise) dönen ifadeyi beklemez (G-1150)
        if app.page.evaluate("async (id) => (await (await fetch(`/api/research/${id}`)).json()).session.status", session) != "calisiyor":
            break
        app.page.wait_for_timeout(250)
    return session


def test_search_row_lists_every_run_with_its_idea(app):
    app.open()
    session = run_search(app)
    trials = app.page.evaluate("async () => (await (await fetch('/api/history')).json()).length")
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="arama-{session}"]')
    rows = app.page.locator(RUNS)
    assert rows.count() == 5
    text = app.page.inner_text(f"{DETAIL} .arama-denemeleri")
    for number, idea in enumerate(IDEAS, 1):
        assert idea in text and f"fikir = {number}" in text, idea
    best = app.page.locator(f'{TABLE} tr[data-kayit="arama-{session}"]').get_attribute("data-aday")
    assert rows.first.get_attribute("data-aday") == best  # listedeki satır tablonun ilk satırıdır
    assert app.page.evaluate("async () => (await (await fetch('/api/history')).json()).length") == trials  # yeni kayıt yok
    chosen = rows.nth(3).get_attribute("data-aday")
    rows.nth(3).locator("button").click()
    shown = app.page.locator(f"{DETAIL} h2 + span")  # G-1822: rapor o ayara geçer; oradan atölyedeki adaya
    app._wait("() => document.querySelector('.rapor-adi .soluk-not').textContent.includes('fikir = ')", None, 5_000, "Rapor değişmedi")
    assert shown.count() == 1
    app.page.click(f"{DETAIL} button[data-islem=atolyede-ac]")
    app.page.wait_for_selector(f'#aday-tablosu tr.secili[data-aday="{chosen}"]')
    assert app.problems == []


def test_long_search_draws_the_best_rows_first_and_the_rest_on_demand(app):
    app.open()
    session = run_search(app)

    def many(route):
        data = route.fetch().json()
        data["candidates"] += [{**data["candidates"][0], "id": 100_000 + i} for i in range(299)]
        data["candidates"].append({**data["candidates"][0], "id": 200_000, "result": None, "error": "Süre doldu", "decision": "hata"})
        route.fulfill(json=data)

    app.page.route(f"**/api/research/{session}", many)
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="arama-{session}"]')
    assert app.page.locator(RUNS).count() == 50
    app.page.click(f"{DETAIL} button[data-islem=butun-denemeler]")
    assert app.page.locator(RUNS).count() == 305
    assert app.page.locator(f"{DETAIL} button[data-islem=butun-denemeler]").is_hidden()
    failed = app.page.locator(RUNS).last  # sonuç vermeyen deneme en altta, nedeniyle
    assert "Hata" in failed.inner_text() and failed.locator("td.hata").get_attribute("title") == "Süre doldu"
    assert app.problems == []


@pytest.mark.parametrize("language, title", [("en", "All runs in this search (5)"), ("de", "Alle Läufe dieser Suche (5)")])
def test_runs_are_translated_but_idea_names_are_not(app, language, title):
    open_in(app, language)
    session = run_search(app)
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="arama-{session}"]')
    app.page.wait_for_selector(RUNS)
    app.page.wait_for_timeout(300)
    shown = app.page.locator(f"{DETAIL} .arama-denemeleri").inner_text()
    assert IDEAS[0] in shown  # fikrin adı veridir, çevrilmez
    assert title in app.page.locator(f"{DETAIL} .rapor-basligi").all_text_contents()
    if language == "en":  # Almancada ö ve ü zaten var; sözlüğün eksiğini `test_ceviri` denetler
        assert turkish_leftovers(app) == []
    assert app.problems == []
