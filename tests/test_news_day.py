"""G-1931: bir günün haberlerinden varlık ve şirket konuları (`vela.causal.news_day`, `vela.data.gdelt_titles`)."""

import gzip
import http.client
import json
import urllib.error
from datetime import date

import pytest

from vela.causal import market_day, news_day
from vela.data import gdelt_titles
from vela.data.gdelt_titles import Headline

DAY = date(2026, 12, 16)


def lines(*rows) -> bytes:
    return gzip.compress("\n".join(json.dumps(row) for row in rows).encode())


def raw(title, site="a.test", lang="en", at="2026-12-16T09:01:00Z"):
    return {"date": at, "lang": lang, "domain": site, "title": title, "url": f"https://{site}/x"}


def news(*titles, language="en"):
    return [Headline(f"2026-12-16T09:0{i % 10}", language, f"site{i}.test", title, f"https://site{i}.test/x") for i, title in enumerate(titles)]


def record(headlines, usual=None):
    return news_day.record(headlines, news_day.rarity(), usual or news_day.Usual())


def test_day_is_read_minute_by_minute_and_missing_minutes_are_normal():
    asked = []

    def fetch(url):
        asked.append(url)
        if url.endswith("20261216090100.gal.json.gz"):
            return lines(raw("Oil falls on surplus"), raw("Oil falls on surplus"), raw("Noticia", lang="es"), raw("", site="b.test"))
        return None

    rows = gdelt_titles.day(DAY, fetch)
    assert len(asked) == 24 * 60
    assert rows == [Headline("2026-12-16T09:01", "en", "a.test", "Oil falls on surplus", "https://a.test/x")]


def test_time_is_the_minute_the_headline_was_seen():
    """G-1948: site eski sayfasının başlığını değiştirince satır sayfanın ilk saatini taşır; haber olaydan önceki güne düşerdi."""
    body = lines({**raw("Trump wins"), "date": "2026-12-15T03:28:00Z"})
    assert [row.time for row in gdelt_titles.day(DAY, lambda url: body if url.endswith("104700.gal.json.gz") else None)] == ["2026-12-16T10:47"]


def test_summary_of_the_site_is_kept_and_cleaned():
    body = lines({**raw("Borsa düştü", lang="tr"), "desc": "Karar  sonrasý &quot;sert&quot; düþüþ."}, {**raw("Oil falls", site="b.test"), "desc": None})
    rows = gdelt_titles.day(DAY, lambda url: body if url.endswith("090100.gal.json.gz") else None)
    assert [row.summary for row in rows] == ["", 'Karar sonrası "sert" düşüş.']


def test_broken_line_does_not_lose_the_file():
    body = gzip.compress(b"{broken\n" + json.dumps(raw("Oil falls on surplus")).encode())
    assert len(gdelt_titles.day(DAY, lambda url: body if url.endswith("0901" "00.gal.json.gz") else None)) == 1


def test_turkish_letters_broken_by_the_site_are_repaired():
    body = lines(raw("THY uçaðýna ihbar yapan þüpheli", lang="tr"))
    rows = gdelt_titles.day(DAY, lambda url: body if url.endswith("090100.gal.json.gz") else None)
    assert rows[0].title == "THY uçağına ihbar yapan şüpheli"


def test_day_without_any_file_is_an_error_not_a_quiet_day():
    with pytest.raises(ValueError, match="2026-12-16"):
        gdelt_titles.day(DAY, lambda url: None)


def test_commodity_topic_keeps_the_direction_and_the_news_behind_it():
    out = record(news("Oil prices rise after tanker attack off Hormuz", "Oil jumps as tanker attack near Hormuz fans fear",
                      "Crude climbs on Hormuz tanker attack", "Oil slips after tanker attack in Hormuz",
                      "Tanker struck by drone near Hormuz", "Tanker struck by drone near Hormuz", "Tanker struck by drone near Hormuz"))
    [topic] = out["assets"]["BZ=F"]
    assert {"tanker", "hormuz"} <= set(topic["terms"])
    assert (topic["sites"], topic["up"], topic["down"]) == (4, 3, 1)
    assert topic["title"].startswith(("Oil", "Crude"))
    assert topic["news"] == {"title": "Tanker struck by drone near Hormuz", "sites": 3, "url": "https://site4.test/x", "time": "2026-12-16T09:04"}


def test_plain_gas_prices_of_europe_reach_the_reader():
    out = record(news("European gas prices surge as Nord Stream stays shut", "Dutch gas prices jump after Nord Stream halt", "EU gas prices soar on Nord Stream"))
    assert out["assets"]["NG=F"][0]["up"] == 3


def test_adjective_in_the_news_behind_matches_the_country():
    out = record(news("Oil rises after Libya oilfield halt", "Oil jumps on Libyan oilfield halt", "Oil climbs as Libya oilfield shuts",
                      "Libyan oilfield guards walk out", "Libyan oilfield guards walk out", "Libyan oilfield guards walk out"))
    assert out["assets"]["BZ=F"][0]["news"]["sites"] == 3


def test_own_name_with_apostrophe_or_hyphen_is_not_a_topic():
    out = record(news("McDonald's zorblax", "McDonald’s zorblax again", "Zorblax: McDonald's", "T-Mobile frobnitz", "T-Mobile frobnitz again", "Frobnitz T-Mobile"))
    assert [topic["terms"] for topic in (*out["companies"]["MCD"], *out["companies"]["TMUS"])] == [["zorblax"], ["frobnitz"]]


def test_forms_of_an_everyday_word_are_counted_together():
    usual = news_day.Usual()
    titles = [f"Tesla {word}" for word in ("launch", "launched", "launching") for _ in range(3)]
    for _ in range(news_day.ENOUGH):
        record(news(*titles), usual)
    assert "TSLA" not in record(news(*titles), usual)["companies"]


def test_connection_cut_in_the_middle_is_tried_again(monkeypatch):
    answers = [http.client.IncompleteRead(b"x"), b"tam"]

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

    monkeypatch.setattr(gdelt_titles.urllib.request, "urlopen", lambda *_, **__: Response())
    monkeypatch.setattr(gdelt_titles.download.time, "sleep", lambda _: None)
    assert gdelt_titles.fetch("https://ornek.test") == b"tam"


def test_company_topic_needs_no_known_event_type():
    out = record(news("Boeing hit by zorblax ruling", "Zorblax ruling stuns Boeing", "Boeing appeals zorblax ruling"))
    [topic] = out["companies"]["BA"]
    assert set(topic["terms"][:2]) == {"zorblax", "ruling"}
    assert topic["sites"] == 3


def test_automatic_portfolio_notices_are_not_news():
    out = record(news("Ahrens Partners LLC Acquires New Stake in Caterpillar Inc. (NYSE:CAT)", "Ahrens Partners LLC Buys Shares of Caterpillar Inc. (NYSE:CAT)",
                      "Caterpillar Inc. (NYSE:CAT) Position Raised by Ahrens Partners LLC"))
    assert out["companies"] == {}
    release = record(news(*[f"McKesson (NYSE:MCK) announces zorblax {word}" for word in ("deal", "plan", "unit")]))
    assert release["companies"]["MCK"][0]["terms"][0] == "zorblax"


def test_word_that_is_there_every_day_is_not_news():
    usual = news_day.Usual()
    titles = ("Tesla chief Musk talks", "Musk and Tesla again", "Tesla: Musk posts")
    for _ in range(news_day.WINDOW):
        record(news(*titles), usual)
    assert "TSLA" not in record(news(*titles), usual)["companies"]
    louder = [f"Tesla Musk robovan reveal {i}" for i in range(4)]
    assert record(news(*titles, *louder), usual)["companies"]["TSLA"][0]["terms"][0] == "robovan"


def test_usual_days_can_be_saved_and_read_back():
    usual = news_day.Usual()
    for _ in range(news_day.ENOUGH):
        record(news("Tesla Musk talks", "Tesla Musk posts", "Tesla Musk speaks"), usual)
    again = news_day.Usual.from_json(json.loads(json.dumps(usual.to_json())))
    assert again.of("TSLA") == usual.of("TSLA") != {}


def test_price_is_never_read():
    """Önem fiyata bakmadan ölçülür: modül fiyat kaynaklarını içe aktarmaz."""
    source = (news_day.__file__, gdelt_titles.__file__)
    for path in source:
        with open(path, encoding="utf-8") as file:
            text = file.read()
        assert "yahoo" not in text and "prices(" not in text and "load_prices" not in text


def test_reason_sentence_comes_from_the_summary_of_the_same_news():
    text = "Boeing shares fell on Tuesday after the zorblax ruling because regulators halted deliveries of its largest jet."
    rows = [line._replace(summary=text) for line in news("Boeing hit by zorblax ruling", "Zorblax ruling stuns Boeing", "Boeing appeals zorblax ruling")]
    [topic] = record(rows)["companies"]["BA"]
    assert topic["why"] == {"text": text, "sites": 3, "site": "site0.test", "url": "https://site0.test/x"}
    [oil] = record([line._replace(summary="Oil prices fell on Tuesday because the OPEC decision came as a surprise after weeks of talks, traders said.")
                    for line in news("Oil falls after OPEC decision", "Oil slides on OPEC decision", "Crude drops after OPEC decision")])["assets"]["BZ=F"]
    assert oil["why"]["text"].startswith("Oil prices fell on Tuesday because")
    assert record(news("Boeing hit by zorblax ruling", "Zorblax ruling stuns Boeing", "Boeing appeals zorblax ruling"))["companies"]["BA"][0]["why"] is None


def test_event_of_the_market_is_written_first():
    before = [market_day.count(news("Borsa güne yatay başladı", "Borsa günü yatay tamamladı", "Kedi ağaçta kaldı", language="tr")) for _ in range(5)]
    rows = [line._replace(summary="Borsa zorblax kararının ardından sert düştü.") for line in news(*[f"Borsa sert düştü {i}" for i in range(6)], language="tr")]
    rows += [line._replace(site=f"genel{i}.test") for i, line in enumerate(news(*["Zorblax kararı çıktı"] * 30, language="tr"))]
    out = news_day.record(rows, news_day.rarity(), news_day.Usual(), before)
    assert list(out) == ["areas", "assets", "companies"]
    assert out["areas"]["TR"][0]["title"] == "Zorblax kararı çıktı"


def test_minute_without_a_file_is_known_even_after_a_network_error(monkeypatch):
    """Dakikaların çoğunun dosyası yoktur (404): ilk istekte ağ koparsa ikincisinin 404'ü hata sayılmaz, gün düşmez."""
    answers = [ConnectionResetError("koptu"), urllib.error.HTTPError("https://a.test", 404, "yok", None, None)]

    def open_(*_, **__):
        raise answers.pop(0)

    monkeypatch.setattr(gdelt_titles.urllib.request, "urlopen", open_)
    monkeypatch.setattr(gdelt_titles.time, "sleep", lambda _: None)
    assert gdelt_titles.fetch("https://a.test") is None and answers == []


def test_one_unreachable_minute_is_waited_for(monkeypatch):
    """28.12.2026: ilk günlük koşu, tek dakikanın dosyasına 15 saniye ulaşılamadığı için düştü; bütün gün okunmadan kaldı."""
    asked, waits = [], []

    def open_(*_, **__):
        asked.append(1)
        raise ConnectionResetError("koptu")

    monkeypatch.setattr(gdelt_titles.urllib.request, "urlopen", open_)
    monkeypatch.setattr(gdelt_titles.time, "sleep", waits.append)
    with pytest.raises(OSError, match="5 deneme"):
        gdelt_titles.fetch("https://a.test")
    assert len(asked) == 5 and waits == [5, 10, 20, 40]
