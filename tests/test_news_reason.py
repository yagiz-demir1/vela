"""G-1933: olayın sebebini haberin kendi cümlesiyle söyleme (`vela.causal.news_reason`)."""

from vela.causal.news_reason import Reason, reason, sentences
from vela.data.gdelt_titles import Headline

OIL = "Oil prices fall as IEA warns of supply surplus"


def article(site, title, summary="", language="en"):
    return Headline("2026-11-16T09:00", language, site, title, f"https://{site}/x", summary)


def oil(text):
    return "oil" in text.lower()


def test_cut_last_sentence_is_not_a_sentence():
    row = article("a.test", "Oil falls", 'Oil fell on Monday. Traders expect "more" barrels. The agency said that the')
    assert sentences(row) == ["Oil falls", "Oil fell on Monday.", 'Traders expect "more" barrels.']


def test_sentence_that_adds_the_reason_is_taken_with_its_source():
    text = "Oil prices fell on Monday because the IEA sees a record supply surplus of four million barrels next year."
    rows = [article("a.test", OIL, text), article("b.test", OIL, text), article("c.test", OIL, "The weather was fine after the storm in Paris on Monday, officials said.")]
    assert reason([OIL], rows, oil) == Reason(text, 2, "a.test", "https://a.test/x")


def test_headline_repeated_in_other_words_is_not_a_reason():
    assert reason([OIL], [article("a.test", OIL, "Oil prices fall as IEA warns of supply surplus, warns of surplus supply as oil falls.")], oil) is None


def test_sentence_without_the_asset_or_the_link_word_is_not_a_reason():
    rows = [article("a.test", OIL, "The IEA warns that a supply surplus is building because output keeps rising in Brazil and Guyana."),
            article("b.test", OIL, "Oil prices fall: the IEA warns of a large supply surplus building quickly in Brazil and Guyana.")]
    assert reason([OIL], rows, oil) is None


def test_turkish_sentence_is_read():
    title = "Borsa İstanbul güne sert düşüşle başladı"
    text = "Borsa İstanbul, belediye başkanının gözaltına alınmasının ardından güne yüzde 6,9 sert düşüşle başladı."
    assert reason([title], [article("a.test", title, text, "tr")], lambda text: "Borsa" in text).text == text


def test_summary_cut_with_three_dots_is_unfinished():
    row = article("a.test", "Oil falls", "Oil fell on Monday. It fell because the IEA sees a surplus and traders were...")
    assert sentences(row) == ["Oil falls", "Oil fell on Monday."]


def test_abbreviation_is_not_the_end_of_a_sentence():
    text = "The surplus was described to the U.S. Senate by J. Powell and Boeing Inc. Chairman Smith."
    assert sentences(article("a.test", "Oil falls", text)) == ["Oil falls", text]
