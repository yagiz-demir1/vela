"""G-1608: Olaylar'da bir tür seçilince o türün bütün örnekleri tek tabloda: olaydan 1 gün, 1 hafta ve 1 ay sonrası,
üstünde ortadaki değer, kaçında yükseldiği ve şans olasılığı."""

import re

import pytest
from test_arastirma import link_ai
from test_dil import TURKISH_LETTERS, open_in
from test_olaylar_ekrani import LEFTOVER, RECORDS, ROWS, SIDEWAYS, fake_prices, open_events, settle
from test_tema_uyumu import set_theme, unreadable

from vela.web.world_events_api import event_types

TYPES = event_types()
API = "**/api/world-events/types/*"
FILE = "#olaylar-dosya"
CAUSE_WORDS = re.compile(r"etkiledi|neden oldu|yüzünden|caused|because of|affected|impact|verursacht|beeinflusst|ausgelöst|wegen", re.I)
LUCK = {"tests": 48, "limit": 0.05, "expected": 2.4, "found": 2}


CUT = """() => [...document.querySelectorAll('.olaylar-tur-tablosu :is(td, th)')].flatMap((cell) => {
  const box = cell.getBoundingClientRect();
  const texts = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    if (texts.currentNode.parentElement.closest('.soru-metin')) continue; // kapalı ipucu
    const words = document.createRange();
    words.selectNodeContents(texts.currentNode);
    if ([...words.getClientRects()].some((b) => b.width && (b.right > box.right + 1 || b.left < box.left - 1))) return [cell.textContent];
  }
  return [];
})"""  # hücresinden taşıp komşusunun üstüne binen yazılar


def span(n, median, up, chance):
    return {"n": n, "median": median, "up": up, "chance": chance}


def rows_of(kind, symbol, step):
    rows = []
    for i, record in enumerate(row for row in RECORDS if row["type"] == kind):
        counted = ["d1", "d5", "d20"] if record["date"] < "2024-10-01" else ["d1", "d5"] if record["date"] < "2024-11-20" else []
        rows.append({"id": record["id"], "date": record["date"], "symbol": symbol, "d1": 0.01 * step + i / 1000, "d5": -0.02 * step,
                     "d20": 0.123 * step, "counted": counted})
    return rows


def answer(kind):
    n = sum(row["type"] == kind and row["date"] < "2024-11-20" for row in RECORDS)
    known = n >= 5
    summaries = {
        "^GSPC": [span(n, -0.0002, 6, 0.7 if known else None), span(n, 0.0045, 7, 0.81 if known else None),
                  span(n, 0.0064, 8, 0.63 if known else None)],
        "GC=F": [span(n, 0.0054, 11, 0.0002 if known else None), span(n, 0.0094, 9, 0.346 if known else None),
                 span(n, 0.0141, 9, 0.67 if known else None)],
    }
    markets = [{"symbol": symbol, "rows": rows_of(kind, symbol, step), "summary": dict(zip(("d1", "d5", "d20"), summaries[symbol]))}
               for step, symbol in ((1, "^GSPC"), (2, "GC=F"))]
    if kind == "war":
        markets[0]["rows"][-1] |= {"symbol": None, "d1": None, "d5": None, "d20": None, "counted": []}
    if kind == "other_election":
        own = rows_of(kind, "^FTSE", 1)
        markets.insert(0, {"symbol": "own", "rows": own, "summary": markets[0]["summary"]})
    return {"type": kind, "until": "2024-11-29", "markets": markets, "missing": [], "luck": LUCK}


def fake_tables(app):
    fake_prices(app)
    app.page.route(API, lambda route: route.fulfill(json=answer(route.request.url.split("/")[-1])))


def choose(app, kind):
    app.page.select_option("#olaylar-turu", kind)
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek", state="visible")


def wait_for(app, ready):
    """Tutulan isteğin yakalanmasını bekler: `expect_request` yakalayıcıdan önce döner."""
    for _ in range(250):
        if ready():
            return
        app.page.wait_for_timeout(20)
    raise AssertionError("istek gelmedi")


def cells(app, selector):
    return app.page.locator(f"{FILE} {selector} td").all_inner_texts()


def title(app):
    return app.page.inner_text(f"{FILE} h1")


def test_one_choice_opens_the_table_with_every_example(app):
    fake_tables(app)
    app.open()
    open_events(app)
    assert app.page.locator("#olaylar-turu option").all_inner_texts() == ["Olay türü seç", *(row["title"]["tr"] for row in TYPES)]
    choose(app, "war")
    assert title(app) == "Savaş ve saldırı"
    names = app.page.locator(f"{FILE} .olaylar-ornek button").all_inner_texts()
    assert names == [row["title"]["tr"] for row in RECORDS if row["type"] == "war"]
    assert app.page.locator(f"{FILE} th").all_inner_texts()[1:] == ["1 gün", "1 hafta", "1 ay"]
    assert cells(app, ".olaylar-ozet >> nth=0 >>")[1:] == ["%0,0", "+%0,5", "+%0,6"]
    assert cells(app, ".olaylar-ozet >> nth=1 >>")[1:] == ["6/13", "7/13", "8/13"]
    assert cells(app, ".olaylar-ozet >> nth=2 >>")[1:] == ["%70", "%81", "%63"]
    assert "13 örnek: sonrasındaki hareket şanstan ayırt edilmiyor." in app.page.inner_text(FILE)
    assert app.problems == []


def test_market_can_be_changed(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    assert cells(app, ".olaylar-ornek >> nth=0 >>")[1:] == ["+%1,0", "-%2,0", "+%12,3"]
    app.page.click(f"{FILE} [data-piyasa='GC=F']")
    assert cells(app, ".olaylar-ornek >> nth=0 >>")[1:] == ["+%2,0", "-%4,0", "+%24,6"]
    assert "Sonrasında Altın" in app.page.inner_text(f"{FILE} h2")
    assert app.page.get_attribute(f"{FILE} [data-piyasa='GC=F']", "aria-pressed") == "true"
    assert app.page.evaluate("() => document.activeElement.dataset.piyasa") == "GC=F"
    assert cells(app, ".olaylar-ozet >> nth=2 >>")[1] == "<%0,1"  # sıfır olasılık yazılmaz
    text = app.page.inner_text(f"{FILE} .olaylar-metin")
    assert "1 gün" in text and "48 hesap" in text and "beklenen 2,4" in text  # düşük olasılık tek başına öne çıkmaz


def test_examples_outside_the_summary_are_marked(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    newest, oldest = (app.page.locator(f"{FILE} .olaylar-ornek small").nth(i).inner_text() for i in (0, -1))
    assert newest == "13.07.2026 · hesaba katılmadı" and oldest.endswith("fiyat yok")
    assert cells(app, ".olaylar-ornek >> nth=-1 >>")[1:] == ["–", "–", "–"]
    app.page.click("#olaylar-geri")
    choose(app, "us_election")
    row = app.page.locator(f"{FILE} .olaylar-ornek", has_text="05.11.2024")
    assert "1 ay hesaba katılmadı" in row.inner_text()
    assert row.locator("td.sayilmaz").count() == 1


def test_few_examples_say_so(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "energy")
    assert "3 örnek var: genel bir sonuç için az." in app.page.inner_text(FILE)
    assert cells(app, ".olaylar-ozet >> nth=2 >>")[1:] == ["örnek az"] * 3


def test_foreign_elections_open_with_their_own_index(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "other_election")
    assert app.page.inner_text(f"{FILE} [data-piyasa][aria-pressed='true']") == "Kendi endeksi"
    assert "FTSE 100" in app.page.locator(f"{FILE} .olaylar-ornek small").first.inner_text()


def test_row_opens_the_event_and_back_returns_to_the_table(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    app.page.click(f"{FILE} [data-piyasa='GC=F']")
    app.page.click(f"{FILE} .olaylar-ornek button >> nth=1")
    war = [row for row in RECORDS if row["type"] == "war"]
    assert title(app) == war[1]["title"]["tr"]
    app.page.click(f"{FILE} [data-yon='eski']")  # komşular aynı türden
    assert title(app) == war[2]["title"]["tr"]
    app.page.click("#olaylar-geri")
    assert title(app) == "Savaş ve saldırı"
    assert app.page.get_attribute(f"{FILE} [data-piyasa='GC=F']", "aria-pressed") == "true"
    assert app.page.evaluate("() => document.activeElement.dataset.git") == war[2]["id"]
    app.page.keyboard.press("Escape")
    app.page.wait_for_selector("#olaylar-liste", state="visible")
    assert app.page.evaluate("() => document.activeElement.id") == "olaylar-turu"
    assert app.page.input_value("#olaylar-turu") == ""
    app.page.click(ROWS)  # listeden açılan olay listeye döner
    app.page.click("#olaylar-geri")
    assert app.page.locator("#olaylar-liste").is_visible()
    assert app.problems == []


def test_failed_table_can_be_retried(app):
    fake_prices(app)
    calls = []

    def reply(route):
        calls.append(1)
        route.fulfill(status=502, json={"detail": "kaynak yok"}) if len(calls) == 1 else route.fulfill(json=answer("war"))

    app.page.route(API, reply)
    app.open()
    open_events(app)
    app.page.select_option("#olaylar-turu", "war")
    app.page.click(f"{FILE} .olaylar-kutu button")
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek")
    assert len(calls) == 2


def test_late_answer_does_not_replace_what_is_open(app):
    fake_prices(app)
    waiting = {}
    app.page.route(API, lambda route: waiting.__setitem__(route.request.url.split("/")[-1], route))
    app.open()
    open_events(app)
    with app.page.expect_request(API):
        app.page.select_option("#olaylar-turu", "war")
    app.page.click("#olaylar-geri")
    with app.page.expect_request(API):
        app.page.select_option("#olaylar-turu", "deal")
    wait_for(app, lambda: len(waiting) == 2)
    waiting["deal"].fulfill(json=answer("deal"))
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek")
    with app.page.expect_response(API):
        waiting["war"].fulfill(json=answer("war"))
    settle(app)
    assert title(app) == next(row["title"]["tr"] for row in TYPES if row["id"] == "deal")
    assert app.page.locator(f"{FILE} .olaylar-ornek").count() == sum(row["type"] == "deal" for row in RECORDS)


@pytest.mark.parametrize("width", [400, 1280])
@pytest.mark.parametrize("language", ["tr", "en", "de"])
def test_table_fits_and_names_no_cause_in_every_language(app, language, width):
    app.page.set_viewport_size({"width": width, "height": 860})
    fake_tables(app)
    open_in(app, language)
    if width == 400:  # Inter kurulu olmayan bilgisayarda yazı daha geniş çizilir
        app.page.add_style_tag(content='body { font-family: "DejaVu Sans", Verdana, sans-serif; }')
    open_events(app)
    for kind in ("war", "us_election", "energy", "other_election"):
        choose(app, kind)
        settle(app)
        for market in range(app.page.locator(f"{FILE} [data-piyasa]").count()):
            app.page.locator(f"{FILE} [data-piyasa]").nth(market).click()
            assert app.page.evaluate(SIDEWAYS) == [0], kind
            assert app.page.evaluate(CUT) == [], kind
            text = app.page.evaluate(f"() => document.querySelector('{FILE}').textContent")
            assert not CAUSE_WORDS.search(text), CAUSE_WORDS.search(text)
            if language != "tr":
                assert app.page.evaluate(LEFTOVER, TURKISH_LETTERS if language == "en" else "çğışÇĞİŞ") == []
        app.page.click("#olaylar-geri")
    assert app.problems == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_table_is_readable_in_both_themes(app, theme):
    fake_tables(app)
    set_theme(app, theme)
    open_events(app)
    choose(app, "war")
    settle(app)
    assert unreadable(app, FILE) == []


def test_real_server_answer_fills_the_table(app):
    app.open()
    open_events(app)
    app.page.select_option("#olaylar-turu", "war")
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek", timeout=60_000)
    assert app.page.locator(f"{FILE} .olaylar-ornek").count() == sum(row["type"] == "war" for row in RECORDS)
    assert app.problems == []


def test_renewed_prices_also_renew_the_table(app):
    fake_prices(app, missing=["^GDAXI"])
    calls = []

    def reply(route):
        calls.append(1)
        route.fulfill(json=answer("war"))

    app.page.route(API, reply)
    app.open()
    open_events(app)
    app.page.wait_for_selector("#olaylar-durum button")
    choose(app, "war")
    with app.page.expect_response(API):
        app.page.click("#olaylar-durum button")
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek")
    assert len(calls) == 2 and title(app) == "Savaş ve saldırı"


def test_back_keeps_the_place_when_a_market_is_missing(app):
    """Alınamayan piyasa varken tablo yeniden istenir, ama eldeki tablo yerinde kalır: sayfa başa dönmez, odak kaybolmaz."""
    fake_prices(app)
    waiting = []

    app.page.route(API, lambda route: route.fulfill(json=answer("war") | {"missing": ["^GDAXI"]}))
    app.open()
    open_events(app)
    choose(app, "war")
    settle(app)
    last = app.page.locator(f"{FILE} .olaylar-ornek button").last
    last.scroll_into_view_if_needed()
    key, place = last.get_attribute("data-git"), app.page.evaluate("() => document.getElementById('olaylar-kaydirma').scrollTop")
    app.page.route(API, lambda route: waiting.append(route))
    last.click()
    with app.page.expect_request(API):
        app.page.click("#olaylar-geri")
    wait_for(app, lambda: waiting)
    where = "() => [document.activeElement.dataset.git, document.getElementById('olaylar-kaydirma').scrollTop]"
    assert place > 100 and app.page.evaluate(where) == [key, place]
    with app.page.expect_response(API):
        waiting[-1].fulfill(json=answer("war"))
    settle(app)
    assert app.page.evaluate(where) == [key, place]
    assert app.problems == []


def test_only_the_newest_answer_of_a_type_counts(app):
    fake_prices(app)
    waiting = []
    app.page.route(API, lambda route: waiting.append(route))
    app.open()
    open_events(app)
    for _ in range(2):
        with app.page.expect_request(API):
            app.page.select_option("#olaylar-turu", "war")
        app.page.click("#olaylar-geri")
    with app.page.expect_request(API):
        app.page.select_option("#olaylar-turu", "war")
    wait_for(app, lambda: len(waiting) == 3)
    waiting[2].fulfill(json=answer("war"))
    app.page.wait_for_selector(f"{FILE} .olaylar-ornek")
    with app.page.expect_response(API):
        waiting[0].fulfill(status=502, json={"detail": "kaynak yok"})
    settle(app)
    assert app.page.locator(f"{FILE} .olaylar-ornek").count() == 18
    app.page.click("#olaylar-geri")
    choose(app, "war")
    assert len(waiting) == 3  # geç gelen hata, eldeki tabloyu da silmedi


def test_same_day_event_of_another_type_keeps_its_neighbours(app):
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    app.page.click(f"{FILE} [data-git='iran-war-2026']")
    app.page.click(f"{FILE} .olaylar-aynigun [data-git='hormuz-2026']")
    energy = [row["id"] for row in RECORDS if row["type"] == "energy"]
    older = app.page.get_attribute(f"{FILE} [data-yon='eski']", "data-git")
    assert older == energy[energy.index("hormuz-2026") + 1]
    app.page.click("#olaylar-geri")
    assert title(app) == "Savaş ve saldırı"  # tabloya, geldiği yere döner
    assert app.page.evaluate("() => document.activeElement.id") == "olaylar-geri"


@pytest.mark.parametrize("key", ["ArrowDown", "End"])
def test_arrow_keys_open_the_list_of_types_not_the_first_table(app, key):
    """Kapalı listede ok tuşu Windows'ta hemen `change` verir; o zaman hep ilk türün tablosu açılırdı."""
    fake_tables(app)
    app.open()
    open_events(app)
    app.page.evaluate("""() => { const list = document.getElementById('olaylar-turu');
      window.acildi = 0; list.showPicker = () => { window.acildi += 1; }; list.focus(); }""")
    app.page.keyboard.press(key)
    assert app.page.evaluate("() => window.acildi") == 1
    assert app.page.input_value("#olaylar-turu") == "" and not app.page.locator(FILE).is_visible()


# G-1609: "MCP ile incele" bağlı yapay zekâ programına yapıştırılacak soruyu kopyalar

ASK, NOTE = "#olaylar-incele", "#olaylar-incele-not"


def test_question_for_the_connected_ai_names_the_type_and_the_market(app):
    link_ai(app)
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    app.page.click(f"{FILE} [data-piyasa='GC=F']")
    app.page.click(ASK)
    app.page.wait_for_function(f"() => document.querySelector('{NOTE}').textContent.includes('kopyalandı')")
    text = app.page.evaluate("() => navigator.clipboard.readText()")
    assert 'type: "war"' in text and 'symbol: "GC=F"' in text and "world_events" in text and "Savaş ve saldırı" in text
    assert "kaynak" in text and "örnek sayısı" in text and "nedeni oydu deme" in text
    app.page.locator(f"{FILE} [data-piyasa]").first.click()
    assert not app.page.locator(NOTE).is_visible()  # başka piyasanın sorusu henüz kopyalanmadı
    assert app.problems == []


def test_question_leads_to_the_settings_without_a_link(app):
    link_ai(app, on=False)
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    app.page.click(ASK)
    app.page.locator(NOTE).get_by_role("button", name="Yapay zekânı bağla").click()
    app.page.wait_for_selector("#ayarlar-baglanti-programlar .yz-satir", state="visible")
    assert app.problems == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_question_is_written_in_the_chosen_language(app, language):
    link_ai(app)
    fake_tables(app)
    open_in(app, language)
    open_events(app)
    choose(app, "war")
    app.page.click(ASK)
    app.page.wait_for_function(f"() => document.querySelector('{NOTE}').textContent")
    text = app.page.evaluate("() => navigator.clipboard.readText()")
    assert 'type: "war"' in text and not re.search(f"[{TURKISH_LETTERS}]" if language == "en" else "[çğışÇĞİŞ]", text), text


def test_site_has_no_question_button(app):
    """Sitede MCP bağlantısı yok (G-1781)."""
    fake_tables(app)
    app.open()
    open_events(app)
    choose(app, "war")
    assert app.page.locator(ASK).is_visible()
    app.page.evaluate("() => { document.documentElement.dataset.kip = 'web'; }")
    assert not app.page.locator(ASK).is_visible()


@pytest.mark.parametrize("linked", [True, False])
def test_renewed_table_keeps_the_answer_to_the_question(app, linked):
    """Eksik piyasa arkada yeniden istenir; o sırada basılan düğmenin sonucu ve odağı silinmez."""
    link_ai(app, on=linked)
    fake_prices(app)
    app.page.route(API, lambda route: route.fulfill(json=answer("war") | {"missing": ["^GDAXI"]}))
    app.open()
    open_events(app)
    choose(app, "war")
    app.page.click("#olaylar-geri")
    waiting = []
    app.page.route(API, lambda route: waiting.append(route))
    choose(app, "war")
    wait_for(app, lambda: waiting)
    app.page.click(ASK)
    app.page.wait_for_selector(NOTE, state="visible")
    said = app.page.inner_text(NOTE)
    with app.page.expect_response(API):
        waiting[0].fulfill(json=answer("war"))
    settle(app)
    assert app.page.locator(NOTE).count() == 1 and app.page.inner_text(NOTE) == said
    assert app.page.evaluate("() => '#' + document.activeElement.id") == ASK
    app.page.evaluate(f"() => document.querySelector('{NOTE}').replaceChildren()")
    app.page.click(ASK)  # yeni düğme de aynı yazıya bağlı
    app.page.wait_for_function(f"() => document.querySelector('{NOTE}').textContent")


def test_every_type_opens_with_every_market(app):
    """G-1610: seçilebilen bütün tür ve piyasalar açılır; hiçbiri boş ya da hatalı yazı göstermez (sunucunun kendi cevabı)."""
    app.open()
    open_events(app)
    for kind in (row["id"] for row in TYPES):
        app.page.select_option("#olaylar-turu", kind)
        app.page.wait_for_selector(f"{FILE} .olaylar-ornek", timeout=60_000)
        markets = app.page.locator(f"{FILE} [data-piyasa]")
        assert markets.count() >= 5, kind
        for i in range(markets.count()):
            markets.nth(i).click()
            text = app.page.text_content(FILE)
            assert markets.nth(i).get_attribute("aria-pressed") == "true" and not re.search(r"NaN|undefined|null|\[object", text), kind
            assert app.page.locator(f"{FILE} .olaylar-ornek").count() == sum(row["type"] == kind for row in RECORDS)
        app.page.click("#olaylar-geri")
    assert app.problems == []
