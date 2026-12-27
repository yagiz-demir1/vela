"""G-1923: IEA haber sayfası okuyucusu (`vela.data.iea`). Sayfa örneği elle yazıldı; başlık, etiket ve gün sırası gerçek listenindir."""

from vela.data import news

PAGE = """<html><body><a href="/news">All news</a><ul>
<li><a href="/news/global-coal-demand-rises-in-2026"><div>News</div><h5>Global coal demand rises &amp; gas prices
   climb</h5><div>17 December 2026</div><figcaption>Coal train</figcaption></a></li>
<li><a href="https://www.iea.org/commentaries/buy-or-wait"><div>Commentary</div><h5>Buy or wait?</h5><div>17 December 2026</div></a></li>
<li><a href="https://www.iea.org/news/electricity-jobs-surge"><div>News</div><h5>Electricity jobs surge</h5><div>5 December 2026</div></a></li>
<li><a href="/news/electricity-jobs-surge">Electricity jobs surge 5 December 2026</a></li>
<li><a href="/news?page=2">Next</a></li></ul></body></html>"""


def test_news_page_gives_title_address_and_day():
    asked = []

    def fetch(url):
        asked.append(url)
        return PAGE.encode("utf-8")

    rows = news.SOURCES["iea"].read(fetch)
    assert asked == ["https://www.iea.org/news"]  # çalışma başına tek istek
    assert rows == [
        {"title": "Global coal demand rises & gas prices climb", "url": "https://www.iea.org/news/global-coal-demand-rises-in-2026",
         "published_utc": "2026-12-17T00:00:00Z"},
        {"title": "Electricity jobs surge", "url": "https://www.iea.org/news/electricity-jobs-surge", "published_utc": "2026-12-05T00:00:00Z"}]


def test_day_without_an_hour_is_not_taken_as_midnight():
    row = {"source": "iea", "published_utc": "2026-12-17T00:00:00Z"}
    assert news.published(row) == "" and news.published({**row, "source": news.SOURCES["iea"].title}) == ""


def test_changed_page_is_reported_as_unreadable(tmp_path):
    summary = news.run(tmp_path / "h.csv", fetch=lambda url: "<html><p>yeni tasarım</p></html>", now="2026-12-27T16:00:00Z", sources=["iea"])
    assert summary["failed"] == {"iea": "akışta okunabilen başlık yok"}
