"""G-477: haber kaydının RSS akışları ve başlık toplama."""

import urllib.parse

import pandas as pd
import pytest

from vela.causal import headlines
from vela.data import news

NOW = pd.Timestamp("2026-12-12 16:00")


def _feed(*items):
    rows = "".join(f"<item><title>{title}</title><link>{url}</link>"
                   + (f"<pubDate>{pd.Timestamp(when).strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate>" if when else "")
                   + "<description>uzun metin saklanmaz</description></item>" for title, url, when in items)
    return f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>x</title>{rows}</channel></rss>'


FEEDS = (news.Source("bir", "Birinci Ajans", "US", url="https://bir.example/rss"),
         news.Source("iki", "İkinci Ajans", "TR", url="https://iki.example/rss"),
         news.Source("bozuk", "Bozuk Kaynak", "US", url="https://bozuk.example/rss"))
PAGES = {
    "https://bir.example/rss": _feed(("Fed raises rates by 25 bp", "https://bir.example/fed", "2026-12-12 14:00"),
                                     ("Old story", "https://bir.example/old", "2026-12-09 10:00"),
                                     ("Celebrity news", "https://bir.example/celeb", "2026-12-12 15:00")),
    "https://iki.example/rss": _feed(("FED RAISES RATES BY 25 BP", "https://iki.example/fed", "2026-12-12 14:30"),
                                     ("Petrol sert düştü", "https://iki.example/petrol", "2026-12-11 20:00"),
                                     ("Tarihsiz başlık", "https://iki.example/t", None)),
}


def _fetch(url):
    if url not in PAGES:
        raise OSError("HTTP 403")
    return PAGES[url]


def test_headlines_are_collected_from_the_last_two_days_once_each_and_a_failing_feed_is_reported():
    rows, failed = headlines.collect(_fetch, NOW, feeds=FEEDS)
    assert [row["title"] for row in rows] == ["Celebrity news", "FED RAISES RATES BY 25 BP", "Petrol sert düştü", "Tarihsiz başlık"]
    assert [row["n"] for row in rows] == [1, 2, 3, 4]  # en yeni üstte; tarihsiz sona; aynı başlık bir kez (en yenisi)
    assert rows[1]["source"] == "İkinci Ajans" and rows[1]["url"] == "https://iki.example/fed"
    assert rows[2]["date"] == "2026-12-11" and rows[3]["date"] == "2026-12-12"  # tarihsiz başlık bugünün sayılır
    assert list(failed) == ["Bozuk Kaynak"] and "403" in failed["Bozuk Kaynak"]
    # G-481: bir akıştan en çok MAX_PER_FEED, hepsinden en çok MAX_TITLES başlık
    crowd = tuple(news.Source(f"a{k}", f"Ajans {k}", "US", url=f"https://a{k}.example/rss") for k in range(10))
    many = {f"https://a{k}.example/rss": _feed(*((f"Başlık {k}-{j}", f"https://a{k}.example/{j}", "2026-12-12 10:00")
                                                 for j in range(200))) for k in range(10)}
    assert len(headlines.collect(lambda url: many[url], NOW, feeds=crowd[:1])[0]) == headlines.MAX_PER_FEED
    assert len(headlines.collect(lambda url: many[url], NOW, feeds=crowd)[0]) == headlines.MAX_TITLES < 10 * headlines.MAX_PER_FEED


def test_no_readable_feed_is_an_explicit_error():
    def broken(url):
        raise OSError("ağ yok")

    with pytest.raises(headlines.Unreadable, match="Hiçbir haber kaynağı okunamadı"):
        headlines.collect(broken, NOW, feeds=FEEDS)


GOOD = [{"n": 2, "type": "faiz_artis:TRY", "summary": "Merkez bankası faiz artırdı."}]


# --- G-478: önemli bulunan başlığın sayfası okunur; özet ve olay türü sayfa metninden kesinleşir ---

ARTICLE = """<html><head><title>x</title><style>p{color:red}</style><script>var gizli = "betik metni";</script></head>
<body><nav><p>Menü yazısı</p></nav><article><h1>Fed raises rates</h1>
<p>The Federal Reserve raised its policy rate by 25 basis points on Friday &amp; signalled more hikes.</p>
<p>Chair said inflation remains <b>too high</b>. """ + "Uzun gövde cümlesi. " * 400 + """</p></article>
<footer><p>Çerez bildirimi</p></footer></body></html>"""


SITE_FEEDS = FEEDS[:2]
TEXT = "Fed faizi 50 baz puan artırdı ve yeni artırımların geleceğini söyledi. " * 5


PICKED = [{"n": 2, "type": "faiz_artis:TRY", "summary": "Fed faiz artırdı."},
          {"n": 3, "type": "diger", "summary": "Petrol düştü."}]


# --- G-481: siyasi ve dünya haberleri ------------------------------------------------------------------------------

def test_political_and_world_feeds_are_scanned_beside_the_economy_feeds():
    """G-481 (Yağız 12.12): büyük siyasi haberler de taranır (AA, TRT Haber, BBC, Al Jazeera, Guardian, NYT, DW).
    Her akışın konusu bellidir."""
    codes = {feed.code for feed in headlines.FEEDS}
    assert headlines.POLITICAL <= codes and len(headlines.POLITICAL) >= 6
    sites = {urllib.parse.urlsplit(feed.url).hostname for feed in headlines.FEEDS}
    for host in ("aa.com.tr", "trthaber.com", "bbci.co.uk", "aljazeera.com", "theguardian.com", "nytimes.com"):
        assert any(site.endswith(host) for site in sites), host
    assert all(feed.url.startswith("https://") for feed in headlines.FEEDS)
    assert "reuters" not in " ".join(feed.url for feed in headlines.FEEDS)  # Reuters 2020'den beri RSS yayımlamıyor


POLITICS = (news.Source("bir", "Birinci Ajans", "US", url="https://bir.example/rss"),
            news.Source("dunya", "Dünya Ajansı", "UK", url="https://dunya.example/rss"))


def test_one_busy_feed_cannot_crowd_out_the_others_and_every_row_has_its_topic(monkeypatch):
    monkeypatch.setattr(headlines, "POLITICAL", frozenset({"dunya"}))
    busy = _feed(*((f"Dünya başlığı {k}", f"https://dunya.example/{k}", "2026-12-12 15:00") for k in range(60)))
    pages = {"https://bir.example/rss": PAGES["https://bir.example/rss"], "https://dunya.example/rss": busy}
    rows, failed = headlines.collect(lambda url: pages[url], NOW, feeds=POLITICS)
    world = [row for row in rows if row["source"] == "Dünya Ajansı"]
    assert len(world) == headlines.MAX_PER_FEED and failed == {}
    assert {row["topic"] for row in world} == {"siyaset"}
    assert {row["topic"] for row in rows if row["source"] == "Birinci Ajans"} == {"ekonomi"}
    assert world[0]["title"] == "Dünya başlığı 0"  # aynı zamanlı başlıklarda akıştaki sıra korunur


def test_feeds_are_read_in_parallel_but_ties_go_to_the_earlier_feed():
    """Akışlar birlikte okunur (biri zaman aşımına düşse de diğerleri bekletmez); sonuç akış sırasına göre birleşir:
    aynı başlık aynı anda iki akışta varsa öndeki akışın satırı kalır."""
    import threading
    import time

    started = []
    lock = threading.Lock()
    same = ("Ateşkes ilan edildi", "2026-12-12 15:00")
    pages = {"https://bir.example/rss": _feed((same[0], "https://bir.example/ates", same[1])),
             "https://dunya.example/rss": _feed((same[0], "https://dunya.example/ates", same[1]))}

    def slow(url):
        with lock:
            started.append(url)
        time.sleep(0.45 if url.startswith("https://bir.") else 0.3)  # öndeki akış geç gelir
        return pages[url]

    begin = time.monotonic()
    rows, _ = headlines.collect(slow, NOW, feeds=POLITICS)
    assert len(rows) == 1 and rows[0]["source"] == "Birinci Ajans"
    assert len(started) == 2 and time.monotonic() - begin < 0.7  # sırayla okunsa 0,75 sn


# ---------- G-802: tarama sağlığı için okuma raporu; kesinti sonrası daha geriye okuma ----------


def test_collect_reports_each_feed_reading_and_can_read_further_back():
    report = {}
    rows, failed = headlines.collect(_fetch, NOW, feeds=FEEDS, report=report)
    assert report["bozuk"] == {"error": failed["Bozuk Kaynak"]}
    assert report["bir"]["items"] == 3 and report["bir"]["newest"] == pd.Timestamp("2026-12-12 15:00")
    assert report["bir"]["oldest"] == pd.Timestamp("2026-12-09 10:00")  # pencere dışındaki başlık da okumanın parçası
    assert len(report["bir"]["mark"]) == 12 and report["bir"]["mark"] != report["iki"]["mark"]
    again = {}
    headlines.collect(_fetch, NOW + pd.Timedelta(hours=4), feeds=FEEDS, report=again)
    assert again["iki"]["mark"] == report["iki"]["mark"]  # liste aynıysa iz aynı (tarihsiz akışta "yeni başlık yok")
    empty = {}
    headlines.collect(lambda url: _feed() if "bir" in url else _fetch(url), NOW, feeds=FEEDS, report=empty)
    assert empty["bir"] == {"error": "akışta okunabilen başlık yok"}
    assert "Old story" not in [row["title"] for row in rows]  # 78 saatlik başlık 48 saatlik pencerenin dışında
    wide, _ = headlines.collect(_fetch, NOW, feeds=FEEDS, window_hours=96)
    assert "Old story" in [row["title"] for row in wide]


# --- G-819: önem kuralı için kuruluş eşlemesi. Aynı kuruluşun akışları tek kuruluş sayılır; eşleme tek yerdedir. ---


def test_feeds_of_one_organisation_share_one_organisation_name():
    names = headlines.organisations()
    assert (names["Anadolu Ajansı Ekonomi"] == names["Anadolu Ajansı Güncel"] == names["Anadolu Ajansı Dünya"]
            == "Anadolu Ajansı")
    assert names["CNBC Economy"] == names["CNBC Finance"] == names["CNBC World"] == "CNBC"
    assert names["TCMB basın duyuruları"] == names["TCMB PPK kararları"] == "TCMB"  # resmi kurumun iki akışı
    # CNBC-e ayrı bir Türk kuruluşudur; tek akışlı kaynak eşlemede yoktur ve kendi kuruluşu sayılır
    assert "CNBC-e" not in names and "BBC World" not in names


def test_organisation_groups_name_existing_feeds_and_every_feed_at_most_once():
    from vela.causal import headline_log

    codes = [code for group in headlines.ORGANISATIONS.values() for code in group]
    assert len(codes) == len(set(codes))  # bir akış iki kuruluşa yazılamaz
    assert set(codes) <= {source.code for source in headline_log.sources()}  # silinen akış eşlemede kalmasın
    assert all(len(group) > 1 for group in headlines.ORGANISATIONS.values())  # tek akışlı kuruluş yazılmaz
