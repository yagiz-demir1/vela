"""G-1935: borsayı ve sektörü o gün sarsan olay (`vela.causal.market_day`)."""

import time

from vela.causal import market_day
from vela.data.gdelt_titles import Headline

QUIET = ["Borsa güne yatay başladı", "Borsa günün ilk yarısında yatay seyretti", "Borsa günü yatay tamamladı", "Borsada takas tarihi"]
LIFE = ["Zorbank için plaj konseri", "Köprü trafiği arttı", "Kedi ağaçta kaldı"]


def day(*parts, language="tr"):
    """`parts`: (başlık, kaç sitede, özet)."""
    out = []
    for number, (title, sites, *summary) in enumerate(parts):
        out += [Headline("2026-05-21T09:00", language, f"s{number}-{i}.test", title, f"https://s{number}-{i}.test/x", *summary) for i in range(sites)]
    return market_day.count(out), out


def quiet(times=10):
    return [day(*((title, 4) for title in QUIET), *((title, 6) for title in LIFE))[0] for _ in range(times)]


def test_story_that_burst_in_the_general_press_is_the_event():
    counts, rows = day(("Borsa güne sert düşüşle başladı", 6, "Borsa zorblax kararının ardından sert düştü."), ("Borsa günü ekside tamamladı", 3),
                       ("Zorblax kararı çıktı", 30), ("Zorblax kararına tepki", 8), ("Kedi ağaçta kaldı", 6))
    [story] = market_day.stories("TR", counts, quiet(), rows)
    assert story["title"] == "Zorblax kararı çıktı"
    assert (story["named"], story["of"], story["sites"]) == (6, 9, 38)
    assert story["url"].startswith("https://s2-") and story["time"] == "2026-05-21T09:00"


def test_market_words_are_not_an_event():
    counts, rows = day(("Borsa güne sert düşüşle başladı", 20), ("Borsada devre kesici devreye girdi", 20), ("Kedi ağaçta kaldı", 6))
    assert market_day.stories("TR", counts, quiet(), rows) == []


def test_story_of_every_day_is_not_an_event():
    before = [day(("Borsa güne yatay başladı", 6, "Borsa zorblax beklentisiyle yatay."), ("Zorblax görüşmesi sürüyor", 30))[0] for _ in range(10)]
    counts, rows = day(("Borsa güne yatay başladı", 6, "Borsa zorblax beklentisiyle yatay."), ("Zorblax görüşmesi sürüyor", 32))
    assert market_day.stories("TR", counts, before, rows) == []


def test_big_news_that_the_market_press_does_not_name_is_left_out():
    counts, rows = day(("Borsa güne yatay başladı", 6), ("Zorblax konseri iptal", 60))
    assert market_day.stories("TR", counts, quiet(), rows) == []


def test_sector_event_is_read_the_same_way():
    before = [day(("Airline stocks edge higher", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Airline stocks drop after Zorblax airport closure", 7), ("Zorblax airport closed after fire", 40), language="en")
    [story] = market_day.stories("Havayolu", counts, before, rows)
    assert story["title"] == "Zorblax airport closed after fire"


def test_same_word_in_another_story_is_not_the_event():
    before = [day(("Steel stocks edge higher", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Steel stocks climb as European commission plans import quotas", 7), ("Senator quits trade commission", 90),
                       ("European commission drafts steel import quotas", 12), language="en")
    [story] = market_day.stories("Demir çelik", counts, before, rows)
    assert story["title"] == "European commission drafts steel import quotas"


def test_second_word_must_be_news_too():
    """"Bağlı" ile "sistem" borsa haberinde devre kesiciyi, basında telefonu anlatır; "sistem" her günkü sözdür."""
    before = [day(*((title, 4) for title in QUIET), ("Okulda yeni sistem", 30))[0] for _ in range(10)]
    counts, rows = day(("Borsada zorbağlı sistem devreye girdi", 8), ("Telefona zorbağlı sistem geliyor", 30))
    assert market_day.stories("TR", counts, before, rows) == []


def test_sector_leaves_out_the_event_of_the_whole_market():
    before = [day(("Chip stocks edge higher", 4), ("Wall Street edges higher", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Chip stocks drop after zorblax ruling", 7), ("Wall Street drops after zorblax ruling", 9), ("Zorblax ruling shocks the world", 40), language="en")
    assert market_day.stories("Yarı iletken", counts, before, rows)
    found = market_day.all_stories(counts, before, rows)
    assert list(found) == ["US"]


def test_few_of_many_sector_articles_are_not_the_sector_event():
    before = [day(("Chip stocks edge higher", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Chip stocks drop after zorblax ruling", 4), ("Chip stocks edge higher", 30), ("Zorblax ruling shocks the world", 40), language="en")
    assert market_day.stories("Yarı iletken", counts, before, rows) == []


def test_counts_can_be_saved():
    counts, _ = day(("Borsa güne sert düşüşle başladı", 6), ("Zorblax kararı çıktı", 30))
    assert market_day.Counts.from_json(counts.to_json()) == counts


def test_one_event_is_written_once():
    counts, rows = day(("Borsa zorblax mahkemesi kırpılı gümrüğü iptal edince düştü", 9), ("Zorblax mahkemesi kırpılı gümrüğü iptal etti", 40))
    assert [story["title"] for story in market_day.stories("TR", counts, quiet(), rows)] == ["Zorblax mahkemesi kırpılı gümrüğü iptal etti"]


def test_holiday_shared_with_the_market_press_is_not_an_event():
    """G-2230: "yılbaşında borsa açık mı" ile dizi takvimi yalnız takvim sözlerini paylaşır (29.12.2026)."""
    counts, rows = day(("Borsa yılbaşında açık mı? 1 Ocak salı işlem var mı", 8), ("Yılbaşı haftasında yeni bölümü olmayan diziler: salı, 3 Ocak", 40))
    assert market_day.stories("TR", counts, quiet(), rows) == []


def test_weekday_is_not_an_event_in_german():
    before = [day(("Dax wenig verändert", 4), ("Katze im Baum", 10), language="de")[0] for _ in range(10)]
    counts, rows = day(("Dax am Mittwoch im Oktober fester", 8), ("Lotto am Mittwoch: Zahlen vom 22. Oktober", 40), language="de")
    assert market_day.stories("DE", counts, before, rows) == []


def test_new_years_eve_is_not_an_event_in_english():
    """G-2233: 31.12.2026 ve 1.01.2027'de ABD borsasının nedeni havai fişek ve gözaltı haberiydi."""
    before = [day(("Wall Street little changed", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Wall Street slips in New Year's Eve trading before celebrations", 8),
                       ("New Year's Eve fireworks and celebrations around the world", 40), language="en")
    assert market_day.stories("US", counts, before, rows) == []


def test_real_event_of_a_holiday_week_is_still_found():
    counts, rows = day(("Borsa yılbaşı öncesi zorblax kararıyla yükseldi", 8), ("Zorblax kararı çıktı", 30), ("Yılbaşı dizileri", 40))
    assert [story["title"] for story in market_day.stories("TR", counts, quiet(), rows)] == ["Zorblax kararı çıktı"]


def test_holiday_season_can_be_the_event_of_a_sector():
    """Perakende ve turizmde tatil işin kendisidir; yalnız borsanın bütününde olay sayılmaz."""
    before = [day(("Retail stocks edge higher", 4), ("Cats on a tree", 10), language="en")[0] for _ in range(10)]
    counts, rows = day(("Retail stocks climb on zorblax christmas demand", 7), ("Zorblax christmas demand beats forecasts", 40), language="en")
    assert market_day.stories("Perakende", counts, before, rows)


def test_calendar_names_do_not_take_other_words_with_them():
    found = market_day.words("tr", "Ocakta bayramda haziranda pazartesiye yılbaşında aralığında")
    assert set(found) <= market_day._calendar("TR") and len(found) == 6
    assert not set(market_day.words("tr", "Pazarlık hazırlık Bayraktar bayrak")) & market_day._calendar("TR")
    assert set(market_day.words("de", "Feiertage Feiertagen")) <= market_day._calendar("DE")
    assert not {"bayram", "tatil"} & market_day._calendar("TR/Turizm")
    assert set(market_day.words("tr", "Ağustos ağustosta ağustosun")) == {"agustos"} <= market_day._calendar("TR")


def test_crafted_word_does_not_stall_the_count():
    """Ekler belirsiz bölünür ("ini" = in+i, i+ni): sınırsız tekrar uzun sözde üstel süre tutardı."""
    start = time.perf_counter()
    assert market_day.words("tr", "ocak" + "ini" * 24 + "x") == ["ocaki"]
    assert time.perf_counter() - start < 0.3
