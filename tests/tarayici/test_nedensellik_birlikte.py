"""G-1617: Nedensellik → Sebepler birlikte ve Zincir."""

from urllib.parse import parse_qs, urlparse

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import LEFTOVER, answer, choose, open_hidden, serve, texts
from test_tema_uyumu import set_theme, unreadable

JOINT, PATH = "#nedensel-birlikte", "#nedensel-zincir"
STATES = ("steady", "varies", "unclear", "steady")
LINK_STATES = ("strong", "weak", "broken", "varies")
LOADED = "() => ![...document.querySelectorAll('.nedensel-bolum [role=status]')].some((n) => n.textContent === 'Yükleniyor…')"


def joint(target, causes):
    found = [{"name": name, "share": 0.3 - i * 0.08, "size": 12.0, "effect": 1.5 - i, "low": 1.0 - i, "high": 2.0 - i, "state": STATES[i]}
             for i, name in enumerate(causes)]
    explained = sum(one["share"] for one in found)
    weeks = [{"date": date, "move": move, "parts": [move / 10 * (i + 1) for i in range(len(causes))], "rest": move / 5}
             for date, move in (("2024-11-22", 2.6), ("2020-03-13", -9.1), ("2020-11-06", 7.0))]
    return {"kind": "relation", "n": 360, "target": target, "few": False, "explained": explained, "low": explained - 0.1, "high": explained + 0.1, "causes": found,
            "against": [{"count": i, "n": 200 - 60 * i, "mean": 1.8 - 1.5 * i, "down": 0.2 * i} for i in range(len(causes) + 1)][:4],
            "weeks": weeks, "prices_missing": []}


def path(links):
    found = [{"value": 13.0 - i * 13.6, "low": 10.0 - i * 13.6, "high": 18.0 - i * 13.6, "fit": 0.12 + i / 5, "state": LINK_STATES[i]} for i in range(len(links) - 1)]
    return {"kind": "relation", "n": 360, "few": False, "step": 25, "since": "2018-01-05", "until": "2024-11-22", "links": found, "total": {"value": -0.6, "low": -0.95, "high": -0.36},
            "direct": {"value": -0.17, "low": -0.93, "high": 0.53}, "weakest": 0, "fit": 0.0005, "prices_missing": []}


def serve_linked(app, reply=None):
    """Sorulan adresleri döndürür; `reply(yol, sorgu)` cevabı değiştirir."""
    asked = []

    def handle(route):
        address = urlparse(route.request.url)
        kind, query = address.path.rsplit("/", 1)[1], parse_qs(address.query)
        asked.append((kind, query))
        body = (reply and reply(kind, query)) or (joint(query["target"][0], query["cause"]) if kind == "together" else path(query["link"]))
        route.fulfill(status=body.get("status", 200), json=body)

    app.page.route("**/api/questions/**", handle)
    return asked


def open_section(app, section):
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas", state="attached")
    open_hidden(app, section[1:])
    app.page.wait_for_selector(f"{section} .nedensel-az, {section} .nedensel-hata, {section} [role=status]")
    app.page.wait_for_function(LOADED)  # "Yükleniyor…" yazısı da [role=status]


def start(app, section, reply=None):
    serve(app, answer())
    app.asked = serve_linked(app, reply)
    app.open("#AAPL/1d")
    open_section(app, section)
    return app


def settle(app, count):
    """`count` soru soruldu ve son cevap çizildi."""
    app.page.wait_for_function(LOADED)
    assert len(app.asked) == count


# --- Sebepler birlikte --------------------------------------------------------------------------------------------


def test_joint_causes_open_with_the_usual_question(app):
    start(app, JOINT)
    assert app.asked == [("together", {"target": ["reit"], "period": ["1"], "cause": ["spx", "us10y", "credit", "dollar"]})]
    assert app.page.inner_text(f"{JOINT} .nedensel-az strong").startswith("4 sebep oynamanın %72 kadarını açıklıyor")
    assert texts(app, f"{JOINT} .nedensel-sebep > b") == [
        "S&P 500", "%30", "ABD 10 yıllık faizi", "%22", "Riskli şirket tahvilleri", "%14", "Dolar endeksi", "%6", "Açıklanamayan", "%28"]
    assert texts(app, f"{JOINT} .nedensel-rozet") == ["Tutarlı", "Değişken", "Belirsiz", "Tutarlı"]
    assert app.problems == []


def test_at_most_four_causes_and_never_none(app):
    start(app, JOINT)
    pills = app.page.locator("#nedensel-sebepler button")
    assert pills.locator("visible=true").count() == 12 and app.page.locator("#nedensel-sebepler button:disabled").count() == 8
    for place, name in enumerate(("us10y", "credit", "dollar"), 2):
        app.page.click(f'[data-sec="{name}"]')
        settle(app, place)
    assert app.page.is_disabled('[data-sec="spx"]') and app.page.locator("#nedensel-sebepler button:disabled").count() == 1


def test_colour_stays_with_its_cause(app):
    start(app, JOINT)
    colour = "() => getComputedStyle(document.querySelector('[data-sec=\"dollar\"] .nedensel-renk')).backgroundColor"
    before = app.page.evaluate(colour)
    app.page.click('[data-sec="spx"]')
    settle(app, 2)
    assert app.page.evaluate(colour) == before
    app.page.click('[data-sec="oil"]')
    settle(app, 3)
    assert app.asked[-1][1]["cause"] == ["oil", "us10y", "credit", "dollar"]


def test_new_target_brings_its_own_causes(app):
    start(app, JOINT)
    app.page.select_option("#nedensel-varlik select", "gyo")
    settle(app, 2)
    assert app.asked[-1][1]["cause"] == ["bist", "usdtry", "spx", "tcmb"]
    app.page.select_option("#nedensel-varlik select", "bist")
    settle(app, 3)
    assert app.asked[-1][1]["cause"] == ["usdtry", "spx", "tcmb", "emerging"] and app.page.locator('[data-sec="bist"]').count() == 0
    app.page.select_option("#nedensel-varlik select", "us5y")
    settle(app, 4)
    assert "credit" not in app.asked[-1][1]["cause"] and app.page.locator('[data-sec="credit"]').count() == 0  # bu faizden hesaplanır


def test_period_can_be_changed_and_known_answers_are_kept(app):
    start(app, JOINT)
    app.page.click("text=Son dönem")
    settle(app, 2)
    assert app.asked[-1][1]["period"] == ["2"]
    app.page.click("text=2018–2024")
    settle(app, 2)


def test_week_is_split_between_the_causes(app):
    start(app, JOINT)
    card = f"{JOINT} .nedensel-ikili > :last-child"
    app.page.select_option(f"{card} select", "2020-03-13")
    assert texts(app, f"{card} .nedensel-pay b") == ["-%0,9", "-%1,8", "-%2,7", "-%3,6", "-%1,8"]


def test_too_short_period_is_said(app):
    start(app, JOINT, lambda kind, query: {"n": 12, "few": True, "target": "reit", "prices_missing": []})
    assert "Bu dönemde yeterli veri yok." in app.page.inner_text(JOINT)


# --- Zincir -------------------------------------------------------------------------------------------------------


def test_chain_shows_every_link_and_the_end(app):
    start(app, PATH)
    assert app.asked == [("chain", {"link": ["us3m", "us5y", "us10y", "reit_rel"]})]
    assert app.page.inner_text(f"{PATH} .nedensel-az strong") == "ABD 3 aylık faizi +25 bp → ABD emlak, borsadan farkı -%0,60"
    assert texts(app, f"{PATH} .nedensel-sayilar b") == ["-%0,95 … -%0,36", "-%0,17", "1. bağ", "< %0,1"]
    assert texts(app, f"{PATH} .nedensel-aktarim b") == ["+13 bp", "-1 bp", "-%14,2"]
    assert texts(app, f"{PATH} .nedensel-rozet") == ["Güçlü", "Zayıf", "Kopuk"]
    assert app.problems == []


def test_links_can_be_changed_added_and_removed(app):
    start(app, PATH)
    app.page.focus('[data-halka="3"]')
    app.page.select_option('[data-halka="3"]', "spx")
    settle(app, 2)
    assert app.asked[-1][1]["link"] == ["us3m", "us5y", "us10y", "spx"]
    assert app.page.evaluate("document.activeElement.dataset.halka") == "3"
    app.page.click("#nedensel-halka-ekle")
    settle(app, 3)
    assert app.asked[-1][1]["link"] == ["us3m", "us5y", "us10y", "tcmb", "spx"] and app.page.locator("#nedensel-halka-ekle").count() == 0
    for place in range(4, 7):
        app.page.locator("[data-cikar]").first.click()
        settle(app, place)
    assert app.asked[-1][1]["link"] == ["tcmb", "spx"] and app.page.locator("[data-cikar]").count() == 0  # iki halkadan az zincir olmaz


def test_other_links_stay_in_place_while_one_changes(app):
    start(app, PATH)
    app.page.evaluate("document.querySelector('[data-halka=\"3\"]').isaret = true")
    app.page.select_option('[data-halka="0"]', "oil")
    app.page.focus('[data-halka="3"]')
    settle(app, 2)
    assert app.page.evaluate("document.activeElement.isaret") is True


def test_same_link_twice_is_not_asked(app):
    start(app, PATH)
    app.page.focus('[data-halka="1"]')
    app.page.select_option('[data-halka="1"]', "us3m")
    assert app.page.evaluate("document.activeElement.dataset.halka") == "1"
    assert "Aynı halka iki kez var" in app.page.inner_text(PATH)
    assert len(app.asked) == 1 and app.page.locator(f"{PATH} .nedensel-aktarim b").count() == 0
    app.page.select_option('[data-halka="1"]', "us5y")
    app.page.wait_for_selector(f"{PATH} .nedensel-aktarim b")


def test_ready_chains_and_failures(app):
    broken = [True]
    start(app, PATH, lambda kind, query: {"status": 502, "detail": "Fiyatı alınamadı: BZ=F"} if query["link"][0] == "oil" and broken and broken.pop() else None)
    app.page.click("text=Petrolden S&P 500’e")
    app.page.wait_for_selector(f"{PATH} >> text=Fiyatı alınamadı: BZ=F")
    app.page.click(f"{PATH} >> text=Yeniden dene")
    app.page.wait_for_selector(f"{PATH} .nedensel-az")
    assert app.asked[-1][1]["link"] == ["oil", "energy", "spx"]


# --- İkisi --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["en", "de"])
def test_sections_are_translated(app, language):
    serve(app, answer())
    serve_linked(app)
    open_in(app, language)
    for section in (JOINT, PATH):
        open_section(app, section)
        app.page.wait_for_selector(f"{section} .nedensel-az")
        assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
        said = app.page.inner_text(section)
        assert not any(word in said for word in ("oynuyor", "oynaman", "Hiçbiri", "Pay", "Orta", "halka", "Zincir")), said


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_sections_are_readable_in_every_theme(app, theme):
    serve(app, answer())
    serve_linked(app)
    set_theme(app, theme, "#AAPL/1d")
    for section in (JOINT, PATH):
        open_section(app, section)
        app.page.wait_for_selector(f"{section} .nedensel-az")
        assert unreadable(app, section) == []


def test_sections_fit_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    start(app, JOINT)
    for section in (JOINT, PATH):
        open_section(app, section)
        app.page.wait_for_selector(f"{section} .nedensel-az")
        assert app.page.evaluate("document.getElementById('nedensel-kaydirma').scrollWidth <= innerWidth")


def test_fake_answers_have_the_shape_of_the_server():
    from test_together import explain, frame, linked, plain
    from test_questions import UNTIL

    from vela.causal import together

    a, b = plain(1), plain(2)
    real, fake = explain(frame(y=a + b + plain(3), a=a, b=b), ["a", "b"]), joint("reit", ["spx", "oil"])
    assert set(real) | {"prices_missing", "kind"} == set(fake) and all(set(real[key][0]) == set(fake[key][0]) for key in ("causes", "against", "weeks"))
    real, fake = together.chain(linked(20), ["a", "b", "c"], first_unit="bp", until=UNTIL), path(["a", "b", "c"])
    assert set(real) | {"prices_missing", "kind"} == set(fake) and set(real["links"][0]) == set(fake["links"][0])
