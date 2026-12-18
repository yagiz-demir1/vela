"""G-798: Wikipedia "Güncel olaylar" günlük sayfalarından tarihli olay maddeleri. Ağa çıkılmaz: kaynak sahte."""

import json
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from vela.data import wiki_events

MODERN = """{{Current events
|year=2024
|month=03
|day=22
|content=

;Armed conflicts and attacks
*[[Israel–Hamas war]]
**[[Israeli bombing of the Gaza Strip]]
***An [[Israel]]i airstrike on [[Rafah]] kills 12 people. [https://www.aljazeera.com/x (Al Jazeera)]
*[[War against the Islamic State]]
**[[2024 Crocus City Hall attack]]
***Gunmen attack a concert hall near [[Moscow]], killing at least 133 people. [https://www.reuters.com/y (Reuters)] [https://apnews.com/z (AP)]
*A bomb injures eight people in [[Bengaluru]], India. [https://www.reuters.com/w (Reuters)]

;Business and economy
*The [[Swiss National Bank]] unexpectedly cuts its [[Official bank rate|policy rate]] to 1.5%. [https://www.ft.com/q (''Financial Times'')]

;Disasters and accidents
*A [[Moment magnitude scale|magnitude]] 7.4 earthquake strikes [[Taiwan]]. [https://edition.cnn.com/a (CNN)]
**Nine people are killed and more than 900 are injured. [https://www.bbc.com/b (BBC News)]

<!-- All news items above this line -->|}}
"""

OLD = """{{Current events header|2008|09|15}}

<!-- All news items below this line -->
* [[Lehman Brothers]] files for [[Chapter 11, Title 11, United States Code|Chapter 11]] bankruptcy protection, the largest in U.S. history. [http://www.bloomberg.com/x (Bloomberg)]
* [[Hurricane Ike]]:
** The death toll in the [[United States]] rises to 40. [http://news.bbc.co.uk/y (BBC)]
* '''[[2008 Thai political crisis]]''': [[Somchai Wongsawat]] is nominated as prime minister.<ref>x</ref> {{cite web|url=http://x}}
<!-- All news items above this line -->
{{Current events footer}}
"""


def test_page_titles_use_english_month_names():
    assert wiki_events.title(date(2024, 3, 22)) == "Portal:Current events/2024 March 22"
    assert wiki_events.title(date(2008, 9, 5)) == "Portal:Current events/2008 September 5"


def test_modern_page_gives_items_with_category_topics_links_and_sources():
    items = wiki_events.parse(MODERN, date(2024, 3, 22))
    assert [item["category"] for item in items] == ["Armed conflicts and attacks"] * 3 + ["Business and economy"] + [
        "Disasters and accidents"] * 2
    first, second, third, bank, quake, toll = items
    assert first["day"] == date(2024, 3, 22)
    assert first["topics"] == ["Israel–Hamas war", "Israeli bombing of the Gaza Strip"]
    assert first["text"] == "An Israeli airstrike on Rafah kills 12 people."
    assert first["links"] == ["Israel", "Rafah"] and first["sources"] == ["Al Jazeera"]
    assert second["topics"] == ["War against the Islamic State", "2024 Crocus City Hall attack"]
    assert second["text"] == "Gunmen attack a concert hall near Moscow, killing at least 133 people."
    assert second["sources"] == ["Reuters", "AP"]
    assert third["topics"] == [] and third["text"] == "A bomb injures eight people in Bengaluru, India."
    assert bank["text"] == "The Swiss National Bank unexpectedly cuts its policy rate to 1.5%."
    assert bank["links"] == ["Swiss National Bank", "Official bank rate"] and bank["sources"] == ["Financial Times"]
    # Bir olay cümlesinin altındaki ek cümle ayrı maddedir; üstteki cümle konu başlığı değildir.
    assert quake["topics"] == [] and toll["topics"] == []
    assert toll["text"] == "Nine people are killed and more than 900 are injured."


def test_old_page_without_categories_still_gives_items():
    items = wiki_events.parse(OLD, date(2008, 9, 15))
    assert [item["category"] for item in items] == ["", "", ""]
    lehman, ike, thai = items
    assert lehman["text"] == ("Lehman Brothers files for Chapter 11 bankruptcy protection, the largest in U.S. history.")
    assert lehman["links"] == ["Lehman Brothers", "Chapter 11, Title 11, United States Code"]
    assert ike["topics"] == ["Hurricane Ike"] and ike["text"] == "The death toll in the United States rises to 40."
    # Konu başlığı ve olay aynı satırdaysa madde olaydır; alıntı kalıbı ve şablon metne girmez.
    assert thai["topics"] == [] and thai["links"] == ["2008 Thai political crisis", "Somchai Wongsawat"]
    assert thai["text"] == "2008 Thai political crisis: Somchai Wongsawat is nominated as prime minister."


@pytest.mark.parametrize("wikitext", ["", "{{Current events|year=2020|month=1|day=1|content=\n}}",
                                      ";Sports\n*\n*[[File:X.jpg|thumb]]\n* [http://x.com (X)]\n"])
def test_empty_or_markup_only_page_gives_no_items(wikitext):
    assert wiki_events.parse(wikitext, date(2020, 1, 1)) == []


def test_bold_heading_line_and_section_link_are_understood():
    text = ("'''Politics and elections'''\n"
            "*[[2024 Russian presidential election#Results|Vladimir Putin wins]] a fifth term. [https://x.org (TASS)]\n")
    (item,) = wiki_events.parse(text, date(2024, 3, 18))
    assert item["category"] == "Politics and elections" and item["text"] == "Vladimir Putin wins a fifth term."
    assert item["links"] == ["2024 Russian presidential election"]


def test_plain_text_heading_above_deeper_items_is_a_topic_not_an_item():
    """Gerçek sayfa (2020-03-11): konu başlığı her zaman yalın bağlantı değildir; kaynağı olmayan, cümle gibi
    bitmeyen ve altında daha derin madde olan satır konu başlığıdır."""
    text = (";Business and economy\n"
            "*[[Economic impact of the COVID-19 pandemic]]\n"
            "**Aftermath of [[Black Monday (2020)|Black Monday]]\n"
            "***The [[Dow Jones Industrial Average]] plunges 1,400 points. [https://x.com (Fox News)]\n"
            "**The bond market falls.\n"
            "*An estimated revenue loss of USD {{Nowrap|600 million}} is reported. [https://y.com (NYT)]\n")
    dow, bond, loss = wiki_events.parse(text, date(2020, 3, 11))
    assert dow["topics"] == ["Economic impact of the COVID-19 pandemic", "Black Monday (2020)"]
    assert dow["text"] == "The Dow Jones Industrial Average plunges 1,400 points."
    assert bond["topics"] == ["Economic impact of the COVID-19 pandemic"] and bond["text"] == "The bond market falls."
    assert loss["topics"] == [] and loss["text"] == "An estimated revenue loss of USD 600 million is reported."


def test_html_entities_and_invisible_spaces_are_turned_into_plain_text():
    """Gerçek sayfalar (2026-11-26, 2026-07-18): "৳&nbsp;17,000" ve görünmez boşluklu "Central\u200bCommand"."""
    text = ("*Workers reject a ৳&nbsp;17,000 wage at [[H&amp;M]] suppliers&mdash;factories close. [https://x.com (AFP)]\n"
            "*The U.S. Central \u200bCommand reports two deaths.\u00a0[https://y.com (Reuters)]\n")
    wage, deaths = wiki_events.parse(text, date(2026, 11, 26))
    assert wage["text"] == "Workers reject a ৳ 17,000 wage at H&M suppliers—factories close."
    assert wage["links"] == ["H&M"]
    assert deaths["text"] == "The U.S. Central Command reports two deaths."


# --- indirme ----------------------------------------------------------------------------------------------------------------


def _api(pages: dict[str, str], *, split: bool = False):
    """Sahte API: istenen başlıklardan `pages`'te olanları içerikle, olmayanları `missing` döndürür. `split` ise ilk
    cevapta son sayfanın içeriği gelmez ve `continue` döner (büyük cevaplar böyle bölünür)."""
    seen = []

    def text(url: str) -> str:
        query = {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}
        seen.append(query)
        titles = query["titles"].split("|")
        out = []
        for name in titles:
            if name not in pages:
                out.append({"title": name, "missing": True})
            elif split and "rvcontinue" not in query and name == titles[-1]:
                out.append({"pageid": 1, "title": name})
            else:
                out.append({"pageid": 1, "title": name,
                            "revisions": [{"slots": {"main": {"contentmodel": "wikitext", "content": pages[name]}}}]})
        answer = {"query": {"pages": out}}
        if split and "rvcontinue" not in query:
            answer["continue"] = {"rvcontinue": "1|2", "continue": "||"}
        else:
            answer["batchcomplete"] = True
        return json.dumps(answer)
    return text, seen


def test_pages_are_fetched_in_batches_and_missing_days_are_left_out():
    days = [date(2024, 3, 1 + i) for i in range(31)] + [date(2024, 4, 1 + i) for i in range(30)]
    pages = {wiki_events.title(day): f"*item {day}" for day in days if day != date(2024, 3, 5)}
    text, seen = _api(pages)
    found = wiki_events.fetch_pages(days, text)
    assert len(seen) == 2 and len(seen[0]["titles"].split("|")) == wiki_events.BATCH == 50
    assert seen[0]["action"] == "query" and seen[0]["rvprop"] == "content" and seen[0]["formatversion"] == "2"
    assert set(found) == set(days) - {date(2024, 3, 5)} and found[date(2024, 4, 30)] == "*item 2024-04-30"


def test_split_answer_is_continued_until_every_page_has_content():
    days = [date(2024, 3, 1), date(2024, 3, 2)]
    text, seen = _api({wiki_events.title(day): f"*item {day}" for day in days}, split=True)
    found = wiki_events.fetch_pages(days, text)
    assert len(seen) == 2 and seen[1]["rvcontinue"] == "1|2" and set(found) == set(days)


def test_api_error_is_raised_with_its_message():
    with pytest.raises(ValueError, match="ratelimited"):
        wiki_events.fetch_pages([date(2024, 3, 1)], lambda url: json.dumps({"error": {"code": "ratelimited", "info": "x"}}))


# --- ölçüm ------------------------------------------------------------------------------------------------------------------


def test_measure_counts_pages_items_and_categories_per_year():
    days = [date(2008, 9, 15), date(2024, 3, 22), date(2024, 3, 23)]
    text, _ = _api({wiki_events.title(days[0]): OLD, wiki_events.title(days[1]): MODERN})
    report = wiki_events.measure(days, text)
    assert report["years"][2008] == {"days": 1, "pages": 1, "items": 3, "with_category": 0, "with_topic": 1,
                                    "chars": 88 + 48 + 77}
    assert report["years"][2024]["days"] == 2 and report["years"][2024]["pages"] == 1
    assert report["years"][2024]["items"] == 6 and report["years"][2024]["with_category"] == 6
    assert report["categories"]["Armed conflicts and attacks"] == 3 and report["categories"][""] == 3
    assert report["items"] == 9 and report["pages"] == 2


def test_main_prints_the_measurement(monkeypatch, capsys):
    text, _ = _api({wiki_events.title(date(2024, 3, 22)): MODERN})
    monkeypatch.setattr(wiki_events, "fetch_text", text)
    assert wiki_events.main(["olc", "--bas", "2024-03-21", "--son", "2024-03-23", "--ornek", "2024-03-22"]) == 0
    out = capsys.readouterr().out
    assert "2024" in out and "Armed conflicts and attacks" in out and "madde 6" in out
    assert "=== HAM 2024-03-22" in out and ";Business and economy" in out  # biçimi görmek için ham örnek
