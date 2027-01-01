"""G-816 (Yağız 18.12): ön filtre. Açıkça ilgisiz başlıklar (spor, magazin, hava durumu, yaşam tarzı, kültür-sanat)
modele gönderilmez; kurallar tek dosyadadır (`veri/haber/on_filtre.csv`)."""

import pandas as pd
import pytest

from vela.causal import prefilter


def _rules(tmp_path, *rows):
    path = tmp_path / "filtre.csv"
    path.write_text("konu,alan,kalip\n" + "".join(",".join(row) + "\n" for row in rows), encoding="utf-8")
    return prefilter.load(path)


def test_url_section_and_title_keyword_name_the_topic_and_other_headlines_pass(tmp_path):
    rules = _rules(tmp_path, ("spor", "adres", "sport"), ("kultur", "baslik", "film festival*"),
                   ("spor", "baslik", "super lig"), ("spor", "baslik", "golf"))
    assert prefilter.category("Any title", "https://x.example/Sport/football/123", rules=rules) == "spor"
    assert prefilter.category("Cannes Film Festivali başladı", rules=rules) == "kultur"  # `*`: kelimenin devamı serbest
    assert prefilter.category("SÜPER LİG'de derbi günü", rules=rules) == "spor"  # büyük harf ve Türkçe harf katlanır
    # bölüm adı adresin tam bir parçasıdır; anahtar kelime kelimenin içinde aranmaz
    assert prefilter.category("Fed raises rates", "https://x.example/economy/sportswear-maker-falls", rules=rules) == ""
    assert prefilter.category("Golfech nuclear plant shut after leak", rules=rules) == ""
    assert prefilter.category("Körfez'de golf turnuvası", rules=rules) == "spor"
    assert prefilter.category("", "", rules=rules) == ""


def test_rule_file_with_an_unknown_topic_or_field_or_an_unfolded_pattern_is_refused(tmp_path):
    for row in (("siyaset", "baslik", "secim"), ("spor", "govde", "mac"), ("spor", "baslik", ""),
                ("spor", "baslik", "Süper Lig"), ("spor", "adres", "sport/football")):
        with pytest.raises(ValueError, match="filtre.csv"):
            _rules(tmp_path, row)


def test_repo_rule_file_covers_the_five_topics_and_lets_market_news_through():
    rules = prefilter.load()
    assert {topic for topic, _, _ in rules} == set(prefilter.TOPICS)
    assert len({(field, pattern) for _, field, pattern in rules}) == len(rules)  # aynı kalıp iki kez yazılmaz
    assert prefilter.category("x", "https://www.aa.com.tr/tr/spor/super-lig/123") == "spor"
    assert prefilter.category("x", "https://www.thenationalnews.com/arts-culture/2026/12/12/y/") == "kultur"
    assert prefilter.category("Süper Lig'de haftanın programı") == "spor"
    for title, url in (("Fed faizi 25 baz puan artırdı", "https://www.aa.com.tr/tr/ekonomi/fed/123"),
                       ("Oil rises after hitting 4-month lows", "https://www.investing.com/news/commodities-news/x"),
                       ("Russia strikes Kyiv power grid", "https://www.bbc.co.uk/news/articles/abc"),
                       ("Borsa güne yükselişle başladı", ""), ("Storm shuts Gulf oil ports", ""),
                       ("Ferrari shares fall after profit warning", ""), ("Arsenal of drones shown in Tehran", ""),
                       ("Chipmaker unveils super light laptop battery", "")):  # `*` kısa kökü başka kelimeye uzatmasın
        assert prefilter.category(title, url) == "", title


def test_measure_gives_the_share_of_all_rows_and_of_the_rows_the_model_called_important(tmp_path):
    rules = _rules(tmp_path, ("spor", "adres", "spor"), ("magazin", "baslik", "unlu*"))
    rows = [{"title": f"Haber {k}", "url": f"https://x.example/ekonomi/{k}", "important": "1" if k < 3 else "0"}
            for k in range(7)]
    rows += [{"title": "Derbi", "url": "https://x.example/spor/1", "important": "0"},
             {"title": "Kulüp başkanı tutuklandı", "url": "https://x.example/spor/2", "important": "1"},
             {"title": "Ünlülerin yılbaşı planı", "url": "", "important": "0"}]
    got = prefilter.measure(pd.DataFrame(rows), rules)
    assert (got["rows"], got["filtered"], got["share"]) == (10, 3, 0.3)
    assert (got["important"], got["important_filtered"], got["important_share"]) == (4, 1, 0.25)
    assert got["topics"] == {"spor": 2, "magazin": 1} and got["lost"] == ["Kulüp başkanı tutuklandı"]
    assert got["limit"] == prefilter.LIMIT and got["ok"] is False
    empty = prefilter.measure(pd.DataFrame(columns=["title", "url", "important"]), rules)
    assert (empty["rows"], empty["share"], empty["important_share"], empty["ok"]) == (0, 0.0, 0.0, True)


def test_wikipedia_heading_rule_matches_the_whole_heading_only(tmp_path):
    rules = _rules(tmp_path, ("spor", "wiki", "sports"), ("kultur", "wiki", "arts and culture"),
                   ("spor", "baslik", "tennis"))
    assert prefilter.heading("Sports", rules=rules) == "spor"
    assert prefilter.heading("Arts and Culture", rules=rules) == "kultur"  # büyük-küçük harf farkı sayılmaz
    assert prefilter.heading("Law and crime", rules=rules) == "" and prefilter.heading("", rules=rules) == ""
    assert prefilter.heading("Sports and politics", rules=rules) == ""  # başlığın tamamı eşleşmeli
    assert prefilter.category("Sports", rules=rules) == ""  # başlık kuralı haber başlığına uygulanmaz
    with pytest.raises(ValueError, match="filtre.csv"):
        _rules(tmp_path, ("spor", "wiki", "sport*"))
    assert prefilter.heading("Sports") == "spor" and prefilter.heading("Sport") == "spor"  # depodaki kurallar
    assert prefilter.heading("Arts and culture") == "kultur" and prefilter.heading("Business and economy") == ""


# ---------- G-1655 (26.12.2026): elenen başlık artık kaydedilmiyor; piyasa haberi olabilecek başlık korunur ----------


def test_protected_phrase_sends_the_headline_to_the_model_whatever_rule_it_hits(tmp_path):
    rules = _rules(tmp_path, ("hava", "baslik", "hava durumu"), ("spor", "adres", "spor"), ("hava", "koru", "hurmuz"),
                   ("spor", "koru", "siber saldiri*"))
    assert prefilter.category("İstanbul'da hava durumu", rules=rules) == "hava"
    assert prefilter.category("Hürmüz Boğazı hava durumu nedeniyle kapandı", rules=rules) == ""
    assert prefilter.category("Kulübe siber saldırıda veri çalındı", "https://x.example/spor/1", rules=rules) == ""
    assert prefilter.category("Hürmüz kupası", "https://x.example/spor/2", rules=rules) == ""  # koruma konuya bağlı değil


def test_repo_rules_protect_market_news_and_still_filter_plain_sport_and_weather():
    for title, url in (("İran hava durumu nedeniyle Hürmüz Boğazı'nı gemi trafiğine kapattı", ""),
                       ("Galatasaray'da Sportif A.Ş Bağımsız Yönetim Kurulu Üyesi istifa etti", "https://x.example/spor/1"),
                       ("Saudi Arabia flight cancellations: airlines extend suspensions", "https://x.example/travel/1"),
                       ("Unregulated gambling firms to be banned from sponsoring Premier League clubs", "")):
        assert prefilter.category(title, url) == "", title
    for title, url, topic in (("Galatasaray kupada son 16 turuna yükseldi", "https://x.example/spor/1", "spor"),
                              ("Hava durumu: hissedilen sıcaklık düşüyor", "", "hava"),
                              ("Queen shares new family portrait", "https://x.example/lifestyle/1", "yasam")):
        assert prefilter.category(title, url) == topic, title


# ---------- G-1657 (27.12.2026, Yağız: "şirketlerle ilgili olan magazin kısımlarını istiyoruz") ----------


def test_magazine_section_goes_to_the_model_and_only_tv_listings_are_filtered():
    """Şirket adını kural bilemez ("Nike'tan Durant kararı"): magazin bölümündeki başlığa model karar verir."""
    for title, url in (("Nike'tan Kevin Durant kararı: 20 yıllık ortaklık sona erdi", "https://x.example/magazin/1"),
                       ("Nvidia boss admits affairs", "https://x.example/celebrity/1"),
                       ("Ünlü şarkıcı marka yüzü olduğu şirkete dava açtı", ""),
                       ("'Dunesday' box office falls short of analysts' expectations", "https://x.example/film/1")):
        assert prefilter.category(title, url) == "", title
    assert prefilter.category("25 ARALIK YAYIN AKIŞI: Bu akşam hangi diziler var?", "https://x.example/aktuel/1") == "magazin"


def test_company_news_in_lifestyle_and_culture_sections_is_protected():
    for title, url in (("Luxury label's CEO resigns after party video", "https://x.example/fashion/1"),
                       ("Ünlü kahve zincirine boykot çağrısı", "https://x.example/yasam/yemek/1"),
                       ("Pop star sued by sneaker maker", "https://x.example/music/1"),
                       ("Alleged fraud of the billion-dollar whiskey brand", "https://x.example/food/1")):
        assert prefilter.category(title, url) == "", title
    for title, url, topic in (("Our favourite books of the year", "https://x.example/books/1", "kultur"),
                              ("Singer announces new album", "https://x.example/music/1", "kultur"),
                              ("Where to shop for last-minute gifts", "https://x.example/lifestyle/1", "yasam")):
        assert prefilter.category(title, url) == topic, title
