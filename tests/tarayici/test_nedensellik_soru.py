"""G-1616: Nedensellik → Soru sor. Cümle seçimlerle kurulur, cevap tek kartta görünür."""

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from test_dil import TURKISH_LETTERS, open_in
from test_nedensellik_ekrani import LEFTOVER, answer, choose, open_hidden, serve, texts
from test_tema_uyumu import set_theme, unreadable

from vela.causal import weekly

CARD = "#nedensel-cevap"
BADGE = f"{CARD} .nedensel-az .nedensel-rozet"
SERIES_JS = Path(weekly.__file__).parents[1] / "web" / "static" / "js" / "series.js"


def found(**changes):
    weeks = [{"date": f"{2024 - i // 12}-{12 - i % 12:02d}-13", "cause": 12.0 + i, "value": -2.0 + i * 0.2} for i in range(24)]
    periods = [{"since": "2005-01-07", "until": "2017-12-29", "n": 0, "mean": None, "usual_low": -2.5, "usual_high": 2.4, "usual": 0.1},
               {"since": "2018-01-05", "until": "2024-11-22", "n": 23, "mean": 0.3, "usual_low": -3.0, "usual_high": 3.0, "usual": 0.2},
               {"since": "2024-11-29", "until": "2026-12-25", "n": 1, "mean": -2.0, "usual_low": -2.0, "usual_high": 2.0, "usual": 0.0}]
    base = {"kind": "relation", "n": 24, "threshold": 11.9, "cause": "us10y", "target": "reit_rel", "few": False, "median": -1.2, "mean": -0.8, "low": -2.2, "high": 0.2,
            "wide_low": -3.7, "wide_high": 1.4, "worst": -7.1, "best": 14.4, "down": 0.75, "up": 0.25, "usual": -0.04, "chance": 0.0009,
            "steady": True, "measured": 2, "prices_missing": [], "periods": periods, "weeks": weeks}
    return base | changes


def serve_questions(app, reply=lambda question: found(cause=question["cause"], target=question["target"])):
    asked = []

    def handle(route):
        question = {key: value[0] for key, value in parse_qs(urlparse(route.request.url).query).items()}
        asked.append(question)
        body = reply(question)
        route.fulfill(status=body.get("status", 200), json=body)

    app.page.route("**/api/questions/ask?**", handle)
    return asked


def start(app, *reply):
    serve(app, answer())
    app.asked = serve_questions(app, *reply)
    app.open("#AAPL/1d")
    ask_tab(app)
    return app


def ask_tab(app):
    choose(app)
    app.page.wait_for_selector("#nedensel-haber-grafik canvas", state="attached")
    open_hidden(app, "nedensel-soru")
    app.page.wait_for_selector(f"{CARD} .nedensel-az, {CARD} .nedensel-hata")


def pick(app, part, value):
    app.page.select_option(f'[data-parca="{part}"]', value)


def test_first_question_is_ready_when_the_section_opens(app):
    start(app)
    assert app.asked == [{"cause": "us10y", "size": "clear", "direction": "up", "target": "stock_rel", "ahead": "0", "symbol": "AAPL", "record": "true"}]
    chosen = app.page.locator("#nedensel-cumle select").evaluate_all("list => list.map((one) => one.selectedOptions[0].text)")
    assert chosen == ["ABD 10 yıllık faizi", "belirgin", "artınca", "Hisse, borsadan farkı", "aynı hafta"]
    assert app.page.input_value("#nedensel-soru-ara") == "Apple"
    assert app.page.is_hidden("#nedensel-sert")
    assert app.problems == []


def test_answer_shows_the_count_the_label_and_six_numbers(app):
    start(app)
    assert app.page.inner_text(f"{CARD} .nedensel-az strong").startswith("24 örnekte 18 kez düştü")
    assert app.page.inner_text(BADGE) == "Tutarlı"
    numbers = " | ".join(texts(app, ".nedensel-altili b"))
    assert numbers == "-%1,2 | -%0,8 | -%2,2 … +%0,2 | -%7,1 … +%14,4 | %0,0 | < %0,1"
    assert "+12 bp ve ötesi" in app.page.locator(f"{CARD} .nedensel-az strong .soru-metin").text_content()


def test_periods_have_one_dot_for_every_week(app):
    start(app)
    rows = app.page.locator(".nedensel-donem:not(.nedensel-aralik-ekseni)")
    assert [rows.nth(i).locator(".nokta").count() for i in range(3)] == [0, 23, 1]
    assert [rows.nth(i).locator(".ortanca").count() for i in range(3)] == [0, 1, 0]
    assert rows.nth(2).locator(".nokta").get_attribute("title") == "13.12.2024: -%2,0 (ABD 10 yıllık faizi +12 bp)"


def test_changing_the_sentence_asks_again_and_known_answers_are_kept(app):
    start(app)
    pick(app, "direction", "down")
    pick(app, "ahead", "4")
    app.page.wait_for_selector("text=Olağan 4 hafta")
    assert app.asked[-1] | {"direction": "down", "ahead": "4", "record": "true"} == app.asked[-1]
    pick(app, "ahead", "0")
    pick(app, "direction", "up")
    app.page.wait_for_selector("text=Olağan hafta")
    assert len(app.asked) == 3


def test_another_stock_can_be_picked_and_stays_picked(app):
    start(app)
    app.page.fill("#nedensel-soru-ara", "microsoft")
    app.page.press("#nedensel-soru-ara", "Enter")
    app.page.wait_for_function("document.querySelector('#nedensel-cevap th:last-child')?.textContent === 'Microsoft, borsadan farkı'")
    assert app.asked[-1]["symbol"] == "MSFT"
    pick(app, "target", "stock")
    app.page.wait_for_function("document.querySelector('#nedensel-cevap th:last-child')?.textContent === 'Microsoft'")
    assert "%60" in app.page.locator(f"{CARD} .nedensel-altili .soru-metin").all_text_contents()[1]  # hisse fiyatlarında veri hatası
    pick(app, "target", "gyo")
    app.page.wait_for_selector(f"{CARD} th >> text=BIST GYO hisseleri", state="attached")
    assert app.page.is_hidden("#nedensel-soru-ara") and "symbol" not in app.asked[-1]
    open_hidden(app, "nedensel-sert")
    assert app.page.input_value("#nedensel-ara") == "Microsoft"


def test_stock_picked_elsewhere_is_asked_when_the_section_opens(app):
    start(app)
    app.page.click('[data-bolum="nedensel-fiyat"]')
    app.page.fill("#nedensel-fiyat-ara", "microsoft")
    app.page.press("#nedensel-fiyat-ara", "Enter")
    open_hidden(app, "nedensel-soru")
    app.page.wait_for_function("document.querySelector('#nedensel-cevap th:last-child')?.textContent === 'Microsoft, borsadan farkı'")
    assert [one["symbol"] for one in app.asked] == ["AAPL", "MSFT"]


def test_ready_questions_fill_the_sentence(app):
    start(app)
    app.page.click("text=TCMB indirince GYO")
    app.page.wait_for_function("document.querySelector('#nedensel-hazir [aria-pressed=\"true\"]').textContent === 'TCMB indirince GYO'")
    app.page.wait_for_selector(BADGE)
    assert app.asked[-1] == {"cause": "tcmb", "size": "any", "direction": "down", "target": "gyo_rel", "ahead": "0", "record": "true"}
    assert app.page.is_disabled('[data-parca="size"]')  # her karar sayılır
    app.page.click("text=Petrol sert düşünce")
    assert app.page.input_value('[data-parca="size"]') == "hard" and app.page.is_enabled('[data-parca="size"]')


@pytest.mark.parametrize(("changes", "label"), [
    ({"steady": False}, "Döneme göre değişiyor"), ({"chance": 0.06}, "Etki görünmüyor"), ({"n": 19}, "Az örnek"), ({"measured": 1}, "Tek dönemde ölçüldü")])
def test_label_follows_the_measurement(app, changes, label):
    start(app, lambda question: found(**changes))
    assert app.page.inner_text(BADGE) == label


def test_every_new_question_tightens_the_limit(app):
    start(app, lambda question: found(chance=0.03))
    assert app.page.inner_text(BADGE) == "Tutarlı"
    pick(app, "size", "hard")
    app.page.wait_for_function(f"document.querySelector('{BADGE}')?.textContent === 'Etki görünmüyor'")  # sınır %2,5
    assert "2 soru, sınır %2,5" in app.page.locator(f"{CARD} .nedensel-az > .soru .soru-metin").text_content()


def test_same_cause_and_target_is_not_asked(app):
    start(app)
    pick(app, "target", "us10y")
    app.page.wait_for_selector("text=Neden ile sonuç aynı")
    assert len(app.asked) == 1


def test_few_examples_give_only_the_weeks(app):
    start(app, lambda question: {"kind": "relation", "n": 3, "few": True, "prices_missing": ["LEN"], "threshold": 30.0, "cause": "us10y", "target": "reit_rel", "weeks": found()["weeks"][:3]})
    assert app.page.inner_text(BADGE) == "Ölçülemiyor"
    assert "Fiyatı alınamadı: LEN" in app.page.inner_text(CARD)
    assert app.page.locator(f"{CARD} tbody tr").count() == 3 and app.page.locator(".nedensel-altili").count() == 0


def test_failed_question_can_be_retried(app):
    replies = [{"status": 502, "detail": "Fiyatı alınamadı: VNQ"}]
    start(app, lambda question: replies.pop() if replies else found())
    assert "Fiyatı alınamadı: VNQ" in app.page.inner_text(CARD)
    app.page.click(f"{CARD} >> text=Yeniden dene")
    app.page.wait_for_selector(BADGE)


def test_sections_keep_their_place(app):
    start(app)
    open_hidden(app, "nedensel-sert")
    app.page.locator(".nedensel-blok h3 button").first.click()
    app.page.wait_for_selector("#nedensel-geri")
    open_hidden(app, "nedensel-soru")
    assert app.page.is_visible(BADGE) and app.page.is_hidden("#nedensel-geri")
    open_hidden(app, "nedensel-sert")
    assert app.page.is_visible("#nedensel-geri") and len(app.asked) == 1


def test_answer_shape_matches_the_server():
    from test_questions import ask, noise

    real = ask(noise(1), noise(2))
    assert set(real) | {"prices_missing"} == set(found()) and set(real["periods"][0]) == set(found()["periods"][0]) and set(real["weeks"][0]) == set(found()["weeks"][0])


def test_names_match_the_server():
    names = SERIES_JS.read_text(encoding="utf-8").split("const NAMES")[1].split("};")[0]
    assert set(re.findall(r"(\w+): '", names)) == set(weekly.SERIES)
    rates = SERIES_JS.read_text(encoding="utf-8").split("new Set([")[1].split("]")[0]
    assert set(re.findall(r"'(\w+)'", rates)) == {name for name, one in weekly.SERIES.items() if one.unit == "bp"}


@pytest.mark.parametrize("language", ["en", "de"])
def test_section_is_translated(app, language):
    serve(app, answer())
    serve_questions(app)
    open_in(app, language)
    ask_tab(app)
    app.page.click(f"{CARD} summary")
    assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_section_is_readable_in_every_theme(app, theme):
    serve(app, answer())
    serve_questions(app)
    set_theme(app, theme, "#AAPL/1d")
    ask_tab(app)
    app.page.click(f"{CARD} summary")
    assert unreadable(app, "#nedensellik") == []


def test_section_fits_a_phone(app):
    app.page.set_viewport_size({"width": 390, "height": 844})
    start(app)
    assert app.page.evaluate("document.getElementById('nedensel-kaydirma').scrollWidth <= innerWidth")
    app.page.click(f"{CARD} summary")
    assert app.page.evaluate("document.getElementById('nedensel-kaydirma').scrollWidth <= innerWidth")
    for mark in app.page.locator(f"{CARD} .nedensel-az .soru").all():
        mark.focus()
        line = app.page.locator(f"{CARD} .nedensel-az").bounding_box()
        tip = mark.locator(".soru-metin").bounding_box()
        assert abs(tip["y"] - line["y"] - line["height"]) < 14 and tip["x"] >= 0 and tip["x"] + tip["width"] <= 390
