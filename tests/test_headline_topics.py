"""G-1930: haberin sebebi başlıktan, konu listesi olmadan okunur (`vela.causal.headline_topics`)."""

import pytest

from vela.causal import headline_topics as topics


@pytest.mark.parametrize(("title", "symbol", "direction", "why"), [
    ("Oil prices fall on expectations of coming supply surplus", "BZ=F", -1, "expectations of coming supply surplus"),
    ("Oil prices extend gains as Middle East tanker attacks fan supply concerns", "BZ=F", 1, "middle east tanker attacks fan supply concerns"),
    ("Gold slips after Fed signals rate hike", "GC=F", -1, "fed signals rate hike"),
    ("Libya shutdown sends oil prices higher", "BZ=F", 1, "libya shutdown"),
    ("Natural gas futures plunge after Freeport LNG outage", "NG=F", -1, "freeport lng outage"),
    ("European gas prices surge as Nord Stream stays shut", "NG=F", 1, "nord stream stays shut"),
    ("Supply surplus sends oil prices tumbling", "BZ=F", -1, "supply surplus"),
    ("Rate fears push gold lower", "GC=F", -1, "rate fears"),
    ("Drone attack drives oil prices up", "BZ=F", 1, "drone attack"),
    ("Libya shutdown lifts oil", "BZ=F", 1, "libya shutdown"),
    ("Oil pares gains amid supply surplus", "BZ=F", -1, "supply surplus"),
    ("Gold erases gains on strong dollar data", "GC=F", -1, "strong dollar data"),
    ("Oil trims losses after OPEC cut", "BZ=F", 1, "opec cut"),
    ("Oil extends losses after OPEC hike", "BZ=F", -1, "opec hike"),
    ("Brent crude jumps after drone hits refinery", "BZ=F", 1, "drone hits refinery"),
])
def test_reason_is_the_headline_s_own_words(title, symbol, direction, why):
    assert topics.reasons(title) == [(symbol, direction, why)]


@pytest.mark.parametrize("title", [
    "Oil prices rise",  # sebep yok
    "Supply surplus sends oil prices to the front page",  # yön yok
    "Gas prices fall as summer driving season ends",  # Amerika'da "gas" benzindir
    "Natural gas leak: prices rise after pump falls to $3 a gallon",
    "Brent Faiyaz drops new album with A$AP Rocky",
    "Libyan oil firms expect to cooperate with Chinese counterparts",
    "Sunflower oil prices soar on Ukraine war", "Olive oil prices drop after good harvest",
    "China's June crude imports soar 45 percent as inventories build", "Peru copper production up 20% as mines restart after protests",
    "Biden to ask Gulf alliance to boost oil production", "Barrick gold reserves jump 23% on new project", "Oil stocks climb after Middle East conflict",
    "Gold prices up by Rs 450 per tola", "Gold rates rise by Rs 1,656 per tola to Rs 228,600",
    "Gold medal hopes rise after final", "Petrol station prices up on tax", ""])
def test_headline_without_a_price_and_a_reason_gives_nothing(title):
    assert topics.reasons(title) == []


def test_two_assets_in_one_headline_are_both_read():
    found = topics.reasons("Oil prices jump, gold prices rise after missile strike")
    assert {(symbol, direction) for symbol, direction, _ in found} == {("BZ=F", 1), ("GC=F", 1)}


def story(*titles, language="en"):
    return [topics.Row(f"site{i}.test", title, topics.terms(title)) for i, title in enumerate(titles)]


def test_topic_is_the_word_most_sites_share_and_other_days_do_not():
    """Olay türü hiçbir listede yok: uydurma "zorblax" da yakalanır."""
    rows = story("Zorblax halts exports", "Exports halted by zorblax", "Zorblax scare hits supply", "Supply worries linger", "Supply is fine")
    first = topics.group(rows, topics.Rarity({"supply": 900, "exports": 500, "zorblax": 0}, 100_000))[0]
    assert first.terms[0] == "zorblax"
    assert first.sites == 3
    assert "zorblax" in first.title.lower()


def test_story_told_by_fewer_than_three_sites_is_left_out():
    assert topics.group(story("Zorblax halts exports", "Zorblax again"), topics.Rarity({}, 1000)) == []


def test_same_site_repeating_a_story_counts_once():
    rows = [topics.Row("tek.test", f"Zorblax update {i}", ["zorblax"]) for i in range(9)]
    assert topics.group(rows, topics.Rarity({}, 1000)) == []


def test_country_and_its_adjective_are_one_topic():
    rows = story("Libya halts output", "Libya stops output", "Libya shuts fields", "Libyan fields shut", "Libyan output halts", "Libyan strike")
    found = topics.group(rows, topics.Rarity({}, 1000))
    assert [topic.sites for topic in found] == [6]


def test_words_joined_by_a_hyphen_are_read_one_by_one():
    assert topics.terms("Russia-Ukraine two-week truce") == ["russia", "ukraine", "truce"]


def test_quoted_word_stays_and_country_shortening_is_dropped():
    assert topics.terms("U.S. 'zorblax' ruling: Boeing's appeal") == ["zorblax", "ruling", "boeing", "appeal"]


def test_plural_and_singular_are_one_word():
    assert topics.terms("Inventories, inventory, attacks, attack, series") == ["inventory", "attack", "series"]


def test_name_of_the_site_is_not_a_topic():
    assert topics.terms("Saudi exports hit high | OilPrice.com") == ["saudi", "export"]


def test_own_name_of_the_company_is_never_the_topic():
    assert topics.terms("Nvidia-Aktie: Nvidia'nın Megaspeed ihracatı", own=frozenset({"nvidia"})) == ["megaspeed", "ihracati"]


def test_news_behind_the_price_is_found_by_the_topic_s_words():
    """Petrolün adı geçmeyen tanker haberi, petrol başlıklarının söylediği sözlerle bulunur."""
    rows = story("Tanker hit near Hormuz", "Tanker hit near Hormuz", "Second tanker struck off Hormuz", "Tanker truck crash in Ohio", "Cup final tonight")
    behind = topics.behind(("tanker", "hormuz", "attack"), rows, topics.Rarity({"tanker": 5}, 100_000))
    assert behind == ("Tanker hit near Hormuz", 3)


def test_nothing_is_invented_when_no_news_matches():
    assert topics.behind(("tanker", "hormuz"), story("Cup final tonight"), topics.Rarity({}, 1000)) is None


def test_everyday_words_alone_do_not_point_to_a_news():
    """"trump" ve "job" binlerce başlıkta geçer: ikisini birden taşıyan başlık petrolün haberi sayılmaz."""
    common = topics.Rarity({"trump": 4400, "job": 500, "data": 300}, 100_000)
    assert topics.behind(("job", "data", "trump"), story(*["Trump praises job market"] * 3), common) is None
