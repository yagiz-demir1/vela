"""Gece veri hazırlama 3: haber başlığı arşivi (`vela.data.news`; iş akışı gizli `vela-veri` deposunda)."""

import pytest

from vela.data import news

NOW = "2026-12-08T17:30:00Z"

RSS2 = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Fed</title>
<item><title>  Federal Reserve issues
 FOMC statement </title><link>https://www.federalreserve.gov/a.htm</link>
<pubDate>Wed, 10 Dec 2025 19:00:00 GMT</pubDate><description>uzun metin saklanmaz</description></item>
<item><title>Tarihsiz &amp; kısa</title><link>https://www.federalreserve.gov/b.htm</link></item>
</channel></rss>"""

RDF = """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel><title>BoJ</title></channel>
<item rdf:about="https://www.boj.or.jp/x.htm"><title>Statement on Monetary Policy</title>
<link>https://www.boj.or.jp/x.htm</link><dc:date>2025-12-19T12:05:00+09:00</dc:date></item>
</rdf:RDF>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>ECB</title>
<entry><title>Monetary policy decisions</title><link rel="alternate" href="https://www.ecb.europa.eu/p.html"/>
<published>2025-12-18T13:15:00+01:00</published><updated>2025-12-19T08:00:00+01:00</updated></entry>
</feed>"""


def test_rss2_items_keep_only_title_link_and_time():
    items = news.parse_feed(RSS2)
    assert items[0] == {"title": "Federal Reserve issues FOMC statement", "url": "https://www.federalreserve.gov/a.htm",
                        "published_utc": "2025-12-10T19:00:00Z"}
    assert items[1] == {"title": "Tarihsiz & kısa", "url": "https://www.federalreserve.gov/b.htm",
                        "published_utc": ""}


def test_rss1_rdf_items_are_read():
    assert news.parse_feed(RDF) == [{"title": "Statement on Monetary Policy", "url": "https://www.boj.or.jp/x.htm",
                                     "published_utc": "2025-12-19T03:05:00Z"}]


def test_atom_entries_use_the_first_publication_time():
    assert news.parse_feed(ATOM) == [{"title": "Monetary policy decisions", "url": "https://www.ecb.europa.eu/p.html",
                                      "published_utc": "2025-12-18T12:15:00Z"}]


def test_broken_feed_raises():
    with pytest.raises(ValueError):
        news.parse_feed("<html>bakımda</html")
    with pytest.raises(ValueError):
        news.parse_feed("<html><body>RSS değil</body></html>")


def test_items_without_title_or_link_are_skipped_and_long_titles_cut():
    text = ("<rss><channel><item><title></title><link>https://x/1</link></item>"
            f"<item><title>{'a' * 500}</title><link>https://x/2</link></item>"
            "<item><title>bağlantısız</title></item></channel></rss>")
    items = news.parse_feed(text)
    assert [item["url"] for item in items] == ["https://x/2"]
    assert len(items[0]["title"]) == news.MAX_TITLE


def test_merge_only_appends_and_never_changes_old_rows():
    first = news.merge([], [{"source": "fed", "title": "A", "url": "https://x/a", "published_utc": ""}], now=NOW)
    assert first[0]["first_seen_utc"] == NOW and first[0]["id"]
    later = news.merge(first, [{"source": "fed", "title": "A (düzeltildi)", "url": "https://x/a", "published_utc": ""},
                               {"source": "fed", "title": "B", "url": "https://x/b", "published_utc": ""}],
                       now="2026-12-08T20:30:00Z")
    assert later[0] == first[0]  # başlık sonradan değişse de ilk görülen kalır
    assert [row["title"] for row in later] == ["A", "B"]
    assert later[1]["first_seen_utc"] == "2026-12-08T20:30:00Z"


def test_same_link_in_two_sources_is_two_rows_but_repeat_in_one_source_is_one():
    rows = news.merge([], [{"source": "fed", "title": "A", "url": "https://x/a", "published_utc": ""},
                           {"source": "fed", "title": "A", "url": "https://x/a", "published_utc": ""},
                           {"source": "ecb", "title": "A", "url": "https://x/a", "published_utc": ""}], now=NOW)
    assert [row["source"] for row in rows] == ["fed", "ecb"]


def test_run_saves_archive_and_reports_failed_sources(tmp_path):
    path = tmp_path / "haberler.csv"
    feeds = {"fed": RSS2, "boj": RDF}

    def fetch(url):
        for code, text in feeds.items():
            if url == news.SOURCES[code].url:
                return text
        raise OSError("403")

    summary = news.run(path, fetch=fetch, now=NOW, sources=["fed", "boj", "ecb"])
    assert summary["new"] == 3 and summary["total"] == 3
    assert summary["failed"] == {"ecb": "OSError: 403"}
    assert news.exit_code(summary) == 0  # üçte biri düştü: sınır yarı
    rows = news.load(path)
    assert {row["source"] for row in rows} == {"fed", "boj"}
    again = news.run(path, fetch=fetch, now="2026-12-08T20:30:00Z", sources=["fed", "boj", "ecb"])
    assert again["new"] == 0 and again["total"] == 3
    assert news.load(path) == rows


def test_exit_code_is_red_when_most_sources_fail(tmp_path):
    def fetch(url):
        raise OSError("ağ yok")

    summary = news.run(tmp_path / "h.csv", fetch=fetch, now=NOW, sources=["fed", "ecb"])
    assert news.exit_code(summary) == 1
    assert not (tmp_path / "h.csv").exists() or news.load(tmp_path / "h.csv") == []


def test_every_source_is_an_official_https_feed():
    """Topluluğa açılacak üründe sadece resmi kaynakların başlık ve bağlantısı saklanır."""
    assert len(news.default_sources()) >= 6
    for code in news.default_sources():  # varsayılan kaynaklar resmi RSS; şirket kaynakları test_sec_edgar.py'de
        source = news.SOURCES[code]
        assert source.url.startswith("https://"), code
        assert source.title and source.country, code


def test_declared_encoding_is_respected():
    data = '<?xml version="1.0" encoding="ISO-8859-1"?><rss><channel><item><title>Café crème ç</title>' \
           '<link>https://x/1</link></item></channel></rss>'
    assert news.parse_feed(data.encode("iso-8859-1"))[0]["title"] == "Café crème ç"
    assert news.parse_feed(data)[0]["title"] == "Café crème ç"  # metin olarak da


def test_atom_link_before_the_rss_link_and_guid_fallback():
    text = ('<rss xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            '<item><title>T</title><atom:link href="https://z" rel="self"/><link>https://a</link></item>'
            '<item><title>G</title><guid>https://g</guid></item>'
            '<item><title>Y</title><guid isPermaLink="false">https://y</guid></item></channel></rss>')
    assert [item["url"] for item in news.parse_feed(text)] == ["https://a", "https://g"]


def test_html_entities_do_not_break_the_feed():
    text = "<rss><channel><item><title>a&nbsp;b &rsquo;c&rsquo; &amp; d</title><link>https://x</link></item></channel></rss>"
    assert news.parse_feed(text)[0]["title"] == "a b ’c’ & d"


def test_time_without_zone_is_left_empty():
    text = ('<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><item><title>X</title><link>https://x</link>'
            '<dc:date>2025-12-19T12:05:00</dc:date></item></rdf:RDF>')
    assert news.parse_feed(text)[0]["published_utc"] == ""


def test_xhtml_atom_title_is_read():
    text = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title type="xhtml">'
            '<div xmlns="http://www.w3.org/1999/xhtml">Decision <b>now</b></div></title>'
            '<link href="https://e"/></entry></feed>')
    assert news.parse_feed(text)[0]["title"] == "Decision now"


def test_feed_without_readable_items_counts_as_failed(tmp_path):
    summary = news.run(tmp_path / "h.csv", fetch=lambda url: "<rss><channel></channel></rss>", now=NOW,
                       sources=["fed"])
    assert summary["failed"] == {"fed": "akışta okunabilen başlık yok"}
    assert news.exit_code(summary) == 1


def _row(source, published, first_seen=NOW, url=None):
    return {"id": url or f"{source}{published}", "source": source, "title": "t", "url": url or f"https://x/{published}",
            "published_utc": published, "first_seen_utc": first_seen}


def test_every_source_has_a_quiet_limit():
    """G-148: her kaynak için "bu kadar gün yeni başlık yoksa akış bozulmuş olabilir" sınırı."""
    for code, source in news.SOURCES.items():
        assert isinstance(source.max_quiet_days, int) and source.max_quiet_days > 0, code


def test_source_health_flags_quiet_untimed_and_empty_sources():
    """G-148: sessizleşen akış (ör. TCMB PPK, son kayıt 2025-03), yayın zamanı vermeyen akış ve hiç kaydı olmayan kaynak."""
    rows = [_row("fed", "2026-12-04T21:30:00Z"), _row("fed", "2026-11-01T14:00:00Z"),
            _row("tcmb_ppk", "2025-03-20T16:49:57Z"), _row("tcmb_ppk", "", first_seen="2026-12-08T17:25:32Z", url="u1"),
            _row("tcmb_basin", "", first_seen="2026-12-08T17:25:32Z")]
    health = news.source_health(rows, now=NOW, sources=["fed", "tcmb_ppk", "tcmb_basin", "ecb"])
    assert health["fed"]["status"] == "tamam" and health["fed"]["rows"] == 2
    assert health["fed"]["newest_utc"] == "2026-12-04T21:30:00Z" and health["fed"]["quiet_days"] == 3
    # arşivin ilk çalışmasında görülen zamansız satır "yeni" sayılmaz: eski akış taze görünmesin
    assert health["tcmb_ppk"]["status"] == "sessiz" and health["tcmb_ppk"]["quiet_days"] > 600
    assert health["tcmb_basin"]["status"] == "tamam"  # zaman hiç yoksa sessizlik arşivin başından ölçülür
    assert health["tcmb_basin"]["newest_utc"] is None and health["tcmb_basin"]["quiet_days"] == 0
    assert health["tcmb_basin"]["untimed_share"] == 1.0 and health["fed"]["untimed_share"] == 0.0
    later = rows + [_row("tcmb_basin", "", first_seen="2026-12-09T03:46:06Z", url="u2")]
    assert news.source_health(later, now=NOW, sources=["tcmb_basin"])["tcmb_basin"]["newest_utc"] == "2026-12-09T03:46:06Z"
    assert health["ecb"] == {"status": "kayıt yok", "rows": 0, "newest_utc": None, "quiet_days": None,
                             "untimed_share": None, "max_quiet_days": news.SOURCES["ecb"].max_quiet_days}


def test_main_writes_run_summary_with_health(tmp_path, monkeypatch):
    """G-148: iş akışı her çalışmada özeti (zaman, yeni satır, okunamayan, kaynak sağlığı) dosyaya yazar; boş geçen
    çalışma da iz bırakır (arşivde yeni satır olmasa bile)."""
    import json

    iea = '<a href="/news/oil"><h5>Oil</h5><div>7 December 2026</div></a>'  # akış değil sayfa (G-1923)
    pages = {news.SOURCES["fed"].url: RSS2, news.SOURCES["iea"].url: iea}
    monkeypatch.setattr(news, "default_fetch", lambda url: pages.get(url, RDF))
    archive, summary_file = tmp_path / "haberler.csv", tmp_path / "haber-ozet.json"
    assert news.main(["--dosya", str(archive), "--ozet", str(summary_file)]) == 0
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    assert summary["new"] == 2 + len(news.default_sources()) - 1 and set(summary["health"]) == set(news.default_sources())
    assert summary["health"]["fed"]["rows"] == 2
    assert news.main(["--dosya", str(archive), "--ozet", str(summary_file)]) == 0
    assert json.loads(summary_file.read_text(encoding="utf-8"))["new"] == 0


def test_source_added_later_is_judged_from_its_own_first_read():
    """G-148 (inceleme): başlangıç kaynak başına; sonradan eklenen eski akışın zamansız satırları onu taze göstermez."""
    rows = [_row("fed", "2026-12-04T21:30:00Z", first_seen="2026-12-01T00:00:00Z"),
            _row("tcmb_ppk", "2025-03-20T16:49:57Z", first_seen="2026-12-08T17:25:32Z"),
            _row("tcmb_ppk", "", first_seen="2026-12-08T17:25:32Z", url="u1")]
    health = news.source_health(rows, now=NOW, sources=["tcmb_ppk"])
    assert health["tcmb_ppk"]["status"] == "sessiz"
    assert health["tcmb_ppk"]["newest_utc"] == "2025-03-20T16:49:57Z"


def test_sec_filing_time_is_corrected_when_it_is_read_again_other_rows_never_change():
    """G-1053: SEC zamanı yanlış (4–5 saat ileri) yazılmış eski satır, aynı bildirim yeniden okununca düzelir."""
    def item(source, published, title="A"):
        return {"source": source, "title": title, "url": "https://x/" + source, "published_utc": published}

    old = news.merge([], [item("sec_edgar", "2026-12-23T03:19:32Z"), item("fed", "2026-12-22T10:00:00Z")], now=NOW)
    before = [dict(row) for row in old]
    later = news.merge(old, [item("sec_edgar", "2026-12-22T22:19:32Z", "A (yeni ad)"),
                             item("fed", "2026-12-22T09:00:00Z")], now="2026-12-23T06:00:00Z")
    assert later == [{**before[0], "published_utc": "2026-12-22T22:19:32Z"}, before[1]]  # başlık, ilk görülme aynı
    assert old == before  # verilen liste yerinde değiştirilmez
    assert news.merge(later, [item("sec_edgar", "")], now=NOW) == later  # okunamayan zaman eskisini silmez


def test_run_saves_a_corrected_sec_time_even_without_new_rows(tmp_path, monkeypatch):
    from vela.data import sec_edgar

    path = tmp_path / "haberler.csv"
    filing = {"title": "AAPL 8-K: Önemli olay", "url": "https://sec/1", "published_utc": "2026-12-23T03:19:32Z"}
    monkeypatch.setattr(sec_edgar, "read", lambda fetch: [filing])
    news.run(path, now=NOW, sources=["sec_edgar"])
    monkeypatch.setattr(sec_edgar, "read", lambda fetch: [{**filing, "published_utc": "2026-12-22T22:19:32Z"}])
    summary = news.run(path, now=NOW, sources=["sec_edgar"])
    assert summary["new"] == 0
    assert [row["published_utc"] for row in news.load(path)] == ["2026-12-22T22:19:32Z"]


def test_feed_quirks_of_the_added_institutions_are_read():
    """G-1920: FAO akışı BOM ile başlar ve saati "12:00:00 Z" yazar; FDA "EST" yazar."""
    page = ('\ufeff<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><item><title>Food Price Index</title>'
            '<link>https://x/1</link><description /><pubDate>Fri, 04 Dec 2026 12:00:00 Z</pubDate></item><item><title>Approval</title>'
            '<link>https://x/2</link><pubDate>Fri, 18 Dec 2026 17:34:36 EST</pubDate></item></channel></rss>').encode("utf-8")
    assert [row["published_utc"] for row in news.parse_feed(page)] == ["2026-12-04T12:00:00Z", "2026-12-18T22:34:36Z"]
