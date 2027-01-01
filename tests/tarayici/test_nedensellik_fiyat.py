"""G-1619: Nedensellik → Ne kadarı fiyatlandı."""

from urllib.parse import unquote

import pytest
from test_arastirma import link_ai
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import LEFTOVER, answer, choose, open_hidden, texts
from test_nedensellik_mcp import BUTTON, copied
from test_tema_uyumu import set_theme, unreadable

BOX = "#nedensel-fiyat-cevap"
VERDICTS = {"1w": "more", "1m": "reflected", "3m": "less", "6m": "unclear"}
WEEKS = [f"{year}-{month:02d}-{day:02d}" for year in (2025, 2026) for month in range(1, 13) for day in (3, 10, 17, 24)]


def link(name, beta, *, steady=True, from_sector=False, lasts=True):
    """`lasts` değilse yalnız kısa süreler gelir."""
    spans = {span: {"moved": 20.0 + i, "expected": 8.0 + i, "actual": -3.0 + 4 * i, "usual": 6.0 + i, "verdict": verdict,
                    "kind": "forecast" if verdict == "less" else "relation"}
             for i, (span, verdict) in enumerate(VERDICTS.items()) if lasts or span in ("1w", "1m")}
    return {"name": name, "beta": beta, "error": abs(beta) / 5, "steady": steady, "from_sector": from_sector, "until": WEEKS[-1], "spans": spans,
            "path": [round(i / 8, 2) for i in range(len(WEEKS))]}


LINKS = [link("oil", 0.45), link("rate10", -0.06, steady=False, lasts=False), link("currency", -0.7, from_sector=True)]


def linked(links=LINKS, **changes):
    base = {"country": "us", "sector": {"name": "Enerji", "shared": False}, "links": links, "unlinked": ["gas", "copper", "gold", "iron"],
            "weeks": WEEKS, "actual": [round(-i / 10, 2) for i in range(len(WEEKS))], "name": "Apple", "prices_missing": [],
            "market_beta": 1.1, "until": WEEKS[-1], "track": {"judged": 0, "hits": 0, "enough": False}}
    return base | changes


def serve(app, reply=linked):
    """İstenen (hisse, yol, sektör mü) üçlüleri; `reply()` bölümün cevabını verir."""
    app.asked = []

    def handle(route):
        path, _, query = unquote(route.request.url.split("/api/causality/")[1]).partition("?")
        if path == "searchable":  # aramanın sektör listesi
            return route.fulfill(json={"sectors": [], "assets": []})
        symbol, _, kind = path.partition("/")
        app.asked.append((symbol, kind, "sector=true" in query))
        found = reply() if kind == "linked" else answer(symbol=symbol)
        route.fulfill(status=found.get("status", 200), json=found)

    app.page.route("**/api/causality/**", handle)
    return app


def open_section(app):
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas", state="attached")
    app.page.click('[data-bolum="nedensel-fiyat"]')
    app.page.wait_for_selector(f"{BOX} .nedensel-kutu, {BOX} .nedensel-hata")
    return app


def start(app, reply=linked):
    serve(app, reply).open("#AAPL/1d")
    return open_section(app)


def sentence(app):
    return app.page.evaluate("[...document.querySelectorAll('#nedensel-fiyat .nedensel-cumle > span')].map((n) => n.querySelector('input')?.value ?? n.textContent).join('')")


def test_shows_what_the_stock_depends_on_strongest_first(app):
    start(app)
    assert sentence(app) == "Apple neye bağlı?" and app.asked[-1] == ("AAPL", "linked", False)
    assert texts(app, ".nedensel-veriler button") == ["Brent petrol +%10 → +%4,4", "ABD 10 yıllık faizi +25 bp → -%1,5", "Dolar endeksi +%5 → -%3,4"]
    assert app.page.get_attribute('[data-sec="oil"]', "aria-pressed") == "true"
    assert texts(app, f"{BOX} .nedensel-az .nedensel-rozet") == ["Tutarlı bağ"]
    tip = app.page.locator(f"{BOX} .nedensel-az .soru").last
    assert "Doğal gaz, Bakır, Altın, Demir cevheri" in tip.inner_html()
    assert app.problems == []


def test_another_linked_data_can_be_chosen(app):
    start(app)
    app.page.click('[data-sec="rate10"]')
    assert texts(app, f"{BOX} .nedensel-az .nedensel-rozet") == ["Değişken bağ"]
    assert app.page.inner_text(f"{BOX} .nedensel-sayilar").startswith("ABD 10 yıllık faizi\n+21 bp")
    assert app.page.evaluate("document.activeElement.dataset.sec") == "rate10"
    app.page.click('[data-sec="currency"]')
    assert texts(app, f"{BOX} .nedensel-az .nedensel-rozet") == ["Tutarlı bağ", "Sektöründen"]
    assert [kind for _, kind, _ in app.asked].count("linked") == 1  # seçim yeniden ölçtürmez


@pytest.mark.parametrize(("span", "name", "result", "expected"), [
    ("1 hafta", "1w", "Beklenenden fazla", "+%8,0"), ("3 ay", "3m", "Tam yansımamış", "+%10,0"), ("6 ay", "6m", "Ayırt edilemiyor", "+%11,0")])
def test_period_changes_the_result(app, span, name, result, expected):
    start(app)
    assert app.page.inner_text(f"{BOX} .nedensel-sayilar .nedensel-rozet") == "Yansımış"
    before = app.page.get_attribute(".nedensel-sure", "width")
    app.page.click(f"{BOX} .nedensel-kutu-basi >> text={span}")
    assert app.page.get_attribute(f'[data-sec="{name}"]', "aria-pressed") == "true"
    assert app.page.inner_text(f"{BOX} .nedensel-sayilar .nedensel-rozet") == result
    assert texts(app, f"{BOX} .nedensel-pay > b")[0] == expected
    app.page.wait_for_function("(old) => document.querySelector('.nedensel-sure')?.getAttribute('width') !== old", arg=before)


def test_opens_with_a_month_and_long_periods_only_where_the_effect_lasts(app):
    start(app)
    periods = f"{BOX} .nedensel-kutu-basi button"
    assert texts(app, periods) == ["1 hafta", "1 ay", "3 ay", "6 ay"]
    assert app.page.get_attribute('[data-sec="1m"]', "aria-pressed") == "true"
    app.page.click('[data-sec="6m"]')
    app.page.click('[data-sec="rate10"]')
    assert texts(app, periods) == ["1 hafta", "1 ay"] and app.page.get_attribute('[data-sec="1m"]', "aria-pressed") == "true"
    app.page.click('[data-sec="oil"]')
    assert app.page.get_attribute('[data-sec="6m"]', "aria-pressed") == "true"  # seçimi unutulmaz
    assert app.problems == []


def test_chart_of_a_short_period_is_short_and_starts_at_zero(app):
    start(app)
    first = f"{BOX} .nedensel-anahtar"
    app.page.wait_for_selector(f"{BOX} svg path.gerceklesen", state="attached")
    seen = {}
    for period in ("1m", "6m"):
        app.page.click(f'[data-sec="{period}"]')
        app.page.wait_for_selector(f"{BOX} svg path.gerceklesen", state="attached")
        app.page.mouse.move(0, 0)
        app.page.hover(f"{BOX} svg", position={"x": 2, "y": 100})
        seen[period] = app.page.inner_text(first)
    assert all("%0,0" in words for words in seen.values()) and "Haz 2026" in seen["1m"] and "Oca 2025" in seen["6m"], seen


def test_chart_names_the_week_under_the_mouse(app):
    start(app)
    app.page.wait_for_selector(f"{BOX} svg path.gerceklesen", state="attached")
    app.page.hover(f"{BOX} svg", position={"x": 300, "y": 100})
    words = app.page.inner_text(f"{BOX} .nedensel-anahtar")
    assert "Beklenen +%" in words and "Gerçekleşen -%" in words and "202" in words
    app.page.mouse.move(0, 0)
    assert "%" not in app.page.inner_text(f"{BOX} .nedensel-anahtar")


def test_late_data_says_where_it_ends(app):
    late = LINKS[0] | {"until": WEEKS[-3], "path": LINKS[0]["path"][:-2]}
    start(app, lambda: linked([late]))
    assert "Verinin son haftası: 10 Ara 2026" in app.page.inner_text(f"{BOX} .nedensel-az")
    box = app.page.locator(f"{BOX} svg").bounding_box()
    app.page.hover(f"{BOX} svg", position={"x": box["width"] - 3, "y": 100})
    words = app.page.inner_text(f"{BOX} .nedensel-anahtar")
    assert "Beklenen\n" in words and "Gerçekleşen -%" in words and app.problems == []


def test_slider_answers_any_size(app):
    start(app)
    line = f"{BOX} .nedensel-dene p"
    assert app.page.inner_text(line).startswith("+%4,4 (+%2,9 … +%5,9)")
    app.page.fill(f"{BOX} .nedensel-dene input", "-50")
    assert app.page.inner_text(f"{BOX} .nedensel-dene label b") == "-%50"
    assert app.page.inner_text(line).startswith("-%26,8 (-%33,9 … -%18,9)")
    app.page.fill(f"{BOX} .nedensel-dene input", "0")
    assert app.page.inner_text(line).startswith("%0,0")


def test_stock_and_sector_are_shared_with_the_blocks(app):
    start(app)
    app.page.click("#nedensel-fiyat-kim >> text=Sektörü")
    app.page.wait_for_function("document.querySelector('#nedensel-fiyat-kim [data-sec=sector]').getAttribute('aria-pressed') === 'true'")
    app.page.wait_for_selector(".nedensel-veriler")
    assert app.asked[-1] == ("AAPL", "linked", True)
    app.page.fill("#nedensel-fiyat-ara", "microsoft")
    app.page.click('#nedensel-fiyat-oneriler [data-sembol="MSFT"]')
    app.page.wait_for_selector(".nedensel-veriler")
    assert app.asked[-1] == ("MSFT", "linked", False) and sentence(app) == "Microsoft neye bağlı?"
    assert ("MSFT", "", False) not in app.asked  # bloklar ancak Etkiler açılınca istenir
    open_hidden(app, "nedensel-sert")
    app.page.wait_for_selector("#nedensel-grafik path", state="attached")
    assert app.asked[-1] == ("MSFT", "", False) and app.page.input_value("#nedensel-ara") == "Microsoft"
    app.page.click('[data-bolum="nedensel-fiyat"]')
    open_hidden(app, "nedensel-sert")
    assert app.asked[-1] == ("MSFT", "", False) and len(app.asked) == 5


def test_request_for_the_ai_names_the_sector_on_the_screen(app):
    link_ai(app, True)
    start(app)
    app.page.click(BUTTON)
    assert "Apple neye bağlı? Brent petrol\nHisse: Apple (AAPL)\n" in copied(app)
    app.page.click("#nedensel-fiyat-kim >> text=Sektörü")
    app.page.click(BUTTON)
    assert "Hissenin sektörü: Apple (AAPL, sector: true)" in copied(app)


def test_stock_without_a_link_leads_to_its_events(app):
    start(app, lambda: linked([], unlinked=["oil", "gold"]))
    assert app.page.inner_text(f"{BOX} h2").startswith("Ölçülebilen bir veri bağı yok")
    app.page.click("text=Etkilerini gör ›")
    assert app.page.is_visible("#nedensel-haber-grafik") and app.page.is_hidden("#nedensel-fiyat")


def test_stock_without_a_sector_has_no_sector_button(app):
    start(app, lambda: linked(sector=None))
    assert app.page.is_hidden("#nedensel-fiyat-kim")


def test_failure_can_be_tried_again(app):
    broken = [True]
    start(app, lambda: {"status": 502, "detail": "Fiyatı alınamadı: AAPL"} if broken and broken.pop() else linked())
    assert "Fiyatı alınamadı: AAPL" in app.page.inner_text(BOX)
    app.page.click(f"{BOX} >> text=Yeniden dene")
    app.page.wait_for_selector(".nedensel-veriler")


@pytest.mark.parametrize("language", ["en", "de"])
def test_section_is_translated(app, language):
    serve(app)
    open_in(app, language)
    open_section(app)
    for name in ("oil", "currency"):
        app.page.click(f'[data-sec="{name}"]')
        assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
    said = app.page.inner_text("#nedensel-fiyat")
    assert not any(word in said for word in ("Beklenen", "Hisse", "Kendin", "neye", "Sektör", "Petrol")), said


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_section_is_readable_in_every_theme(app, theme):
    serve(app)
    set_theme(app, theme, "#AAPL/1d")
    open_section(app)
    app.page.wait_for_selector(f"{BOX} svg text")
    assert unreadable(app, "#nedensel-fiyat") == []


def test_section_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    start(app)
    assert app.page.evaluate("document.getElementById('nedensel-kaydirma').scrollWidth <= innerWidth")


def test_fake_answer_has_the_shape_of_the_server():
    from test_linked import DATA, ask, prices, walk

    real, fake = ask(prices(steps=DATA["^GSPC"] + 0.6 * DATA["BZ=F"] + walk(50, 0.004))), linked()
    assert set(real) | {"name", "prices_missing", "track"} == set(fake) and set(real["links"][0]) == set(fake["links"][0])
    assert set(real["links"][0]["spans"]) == set(VERDICTS) and set(real["links"][0]["spans"]["1m"]) == set(LINKS[0]["spans"]["1m"])


# --- Tür ve tahmin kaydı (G-2149) ---------------------------------------------------------------------------------


KIND = f"{BOX} .nedensel-kutu-basi .nedensel-turu > span:first-child"


def forecast(**changes):
    return {"id": "a", "source": "linked", "symbol": "AAPL", "sector": False, "about": {"link": "oil", "span": "1w", "weeks": 1}, "base": "2026-12-18",
            "due": "2026-12-25", "expected": 3.2, "usual": 0, "unit": "%", "claims": True, "state": "waiting", "score": None} | changes


def serve_forecasts(app, rows, *, damaged=0, scored=None):
    """`scored`: puanlanınca gelen satırlar."""
    known = [rows]

    def score(route):
        if scored:
            known[0] = scored
        route.fulfill(json={"scored": len(scored or [])})

    app.page.route("**/api/forecasts", lambda route: route.fulfill(json={"rows": known[0], "damaged": damaged}))
    app.page.route("**/api/forecasts/score", score)


def test_each_answer_has_one_kind(app):
    serve_forecasts(app, [])
    start(app)
    assert texts(app, KIND) == ["İlişki", "İlişki"]
    app.page.click(f'{BOX} [data-sec="3m"]')
    assert texts(app, KIND) == ["Tahmin · Doğrulanmadı", "İlişki"]
    assert app.page.is_hidden("#nedensel-tahminler")
    app.page.click("#nedensel-sekmeler >> text=Etkiler")
    assert texts(app, "#nedensel-haberler .nedensel-turu > span:first-child") == ["Açıklama"]
    assert app.problems == []


def test_hit_rate_is_written_when_there_are_enough_results(app):
    serve_forecasts(app, [])
    start(app, lambda: linked(track={"judged": 40, "hits": 23, "enough": True}))
    app.page.click(f'{BOX} [data-sec="3m"]')
    assert texts(app, KIND)[0] == "Tahmin · 40 sonucun 23 tanesi tuttu"
    assert texts(app, KIND)[1] == "İlişki"  # isabet yalnız tahminde yazılır


def test_forecast_record_shows_unscored_and_scored_rows(app):
    rate = {"about": {"link": "rate10", "span": "3m", "weeks": 4}, "symbol": "SAP.DE", "sector": True, "id": "b", "state": "late"}
    score = {"start": "2026-12-18", "end": "2026-12-25", "actual": -1.1, "hit": False, "inside": None}
    serve_forecasts(app, [forecast(), forecast(**rate)], scored=[forecast(state="scored", score=score), forecast(**rate)])
    start(app)
    app.page.wait_for_selector("#nedensel-tahminler >> text=Tutmadı")
    assert texts(app, "#nedensel-tahminler tbody td:nth-child(2)") == ["Apple Brent petrol · 1 hafta", "SAP · Sektörü Euro 10 yıllık faizi · Son 3 ayın kalanı, 4 haftada"]
    assert texts(app, "#nedensel-tahminler tbody td:nth-child(4)") == ["-%1,1", "—"]
    assert texts(app, "#nedensel-tahminler tbody td:last-child") == ["Tutmadı", "Doğrulanmadı Sonucu okunamadı"]
    assert app.problems == []


def test_changed_record_is_said(app):
    serve_forecasts(app, [forecast()], damaged=2)
    start(app)
    app.page.wait_for_selector("#nedensel-tahminler tbody tr")
    assert "Kayıtta 2 yer sonradan değişmiş" in app.page.inner_text("#nedensel-tahminler")
    assert texts(app, "#nedensel-tahminler tbody td:last-child")[0].startswith("Doğrulanmadı ")


@pytest.mark.parametrize("language", ["en", "de"])
def test_forecast_record_is_translated(app, language):
    serve_forecasts(app, [forecast(), forecast(id="c", state="condition", source="ask", due=None, about={"cause": "us10y", "target": "reit", "weeks": 4}, symbol=None)], damaged=1)
    serve(app)
    open_in(app, language)
    open_section(app)
    app.page.click(f'{BOX} [data-sec="3m"]')
    app.page.wait_for_selector("#nedensel-tahminler tbody tr")
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
