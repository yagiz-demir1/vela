"""Haber kaydının okuduğu RSS akışları ve başlık toplama (G-477; kayıt: `causal.headline_log`).

Haber sitelerinin kendi yayımladığı akışlardan sadece başlık, bağlantı ve yayın zamanı alınır; akıştaki açıklama alanı
atılır (`news.Source.read`), haber metni saklanmaz. Başlıklar dış kaynaktan gelen veridir. Bir kaynak okunamazsa
diğerleri kullanılır ve okunamayan kaynak adıyla bildirilir; hiçbiri okunamazsa `Unreadable`.
"""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from vela.causal import common
from vela.data import news

WINDOW_HOURS = 48  # bundan eski başlık taranmaz
MAX_TITLES = 120  # bir okumada dönen en çok başlık (en yeniler)
MAX_PER_FEED = 15  # bir akıştan alınan en çok başlık (en yeniler): kalabalık dünya akışı ekonomiyi itmesin (G-481)

FEEDS: tuple[news.Source, ...] = (
    news.Source("cnbc_ekonomi", "CNBC Economy", "US", url="https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    news.Source("cnbc_finans", "CNBC Finance", "US", url="https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    news.Source("cnbc_dunya", "CNBC World", "US", url="https://www.cnbc.com/id/100727362/device/rss/rss.html"),
    news.Source("marketwatch", "MarketWatch", "US", url="https://feeds.marketwatch.com/marketwatch/topstories"),
    news.Source("investing_ekonomi", "Investing.com Economy", "US", url="https://www.investing.com/rss/news_14.rss"),
    news.Source("investing_borsa", "Investing.com Stock Market", "US", url="https://www.investing.com/rss/news_25.rss"),
    news.Source("investing_emtia", "Investing.com Commodities", "US", url="https://www.investing.com/rss/news_11.rss"),
    news.Source("investing_doviz", "Investing.com Forex", "US", url="https://www.investing.com/rss/news_1.rss"),
    news.Source("bloomberght", "Bloomberg HT", "TR", url="https://www.bloomberght.com/rss/tum-haberler.xml"),
    news.Source("aa_ekonomi", "Anadolu Ajansı Ekonomi", "TR", url="https://www.aa.com.tr/tr/rss/default?cat=ekonomi"),
    # G-481 (Yağız 12.12): büyük siyasi ve dünya haberleri. Reuters 2020'den beri RSS yayımlamıyor (yok).
    news.Source("aa_guncel", "Anadolu Ajansı Güncel", "TR", url="https://www.aa.com.tr/tr/rss/default?cat=guncel"),
    news.Source("aa_dunya", "Anadolu Ajansı Dünya", "TR", url="https://www.aa.com.tr/tr/rss/default?cat=dunya"),
    news.Source("trt_gundem", "TRT Haber Gündem", "TR", url="https://www.trthaber.com/gundem_articles.rss"),
    news.Source("trt_dunya", "TRT Haber Dünya", "TR", url="https://www.trthaber.com/dunya_articles.rss"),
    news.Source("bbc_dunya", "BBC World", "UK", url="https://feeds.bbci.co.uk/news/world/rss.xml"),
    news.Source("aljazeera", "Al Jazeera", "QA", url="https://www.aljazeera.com/xml/rss/all.xml"),
    news.Source("guardian_dunya", "The Guardian World", "UK", url="https://www.theguardian.com/world/rss"),
    news.Source("nyt_dunya", "New York Times World", "US", url="https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    news.Source("dw", "DW News", "DE", url="https://rss.dw.com/rdf/rss-en-top"),
)
POLITICAL = frozenset({"aa_guncel", "aa_dunya", "trt_gundem", "trt_dunya", "bbc_dunya", "aljazeera", "guardian_dunya",
                       "nyt_dunya", "dw"})  # konu "siyaset" (siyaset ve dünya); diğerleri "ekonomi"
# G-780 (Yağız 13.12): kaydın ek akışları.
EXTRA_FEEDS: tuple[news.Source, ...] = (
    # resmi kurumlar, Türk ekonomi basını, Asya; ABD ve Avrupa basını, Orta Doğu, Rusya
    # Adresler GitHub makinesinde denendi (`headline_log --dene`, 13.12). Okunamadığı için çıkarılanlar: BLS ve OPEC (403),
# IMF ve Yahoo Finance (404, iki adres daha denendi), Times of Israel ve Arab News (403), eski WSJ akışı (2025'te durmuş),
# NTV Ekonomi (Ekim'den beri yeni başlık yok). Resmi kurumlar kayıtta `news.SOURCES`'tan gelir (`headline_log.OFFICIAL`).
    news.Source("dunya", "Dünya gazetesi", "TR", url="https://www.dunya.com/rss"),
    news.Source("hurriyet_ekonomi", "Hürriyet Ekonomi", "TR", url="https://www.hurriyet.com.tr/rss/ekonomi"),
    news.Source("nikkei_asia", "Nikkei Asia", "JP", url="https://asia.nikkei.com/rss/feed/nar"),
    news.Source("ft_dunya", "Financial Times World", "UK", url="https://www.ft.com/world?format=rss"),
    news.Source("npr_dunya", "NPR World", "US", url="https://feeds.npr.org/1004/rss.xml"),
    news.Source("politico", "Politico", "US", url="https://rss.politico.com/politics-news.xml"),
    news.Source("politico_avrupa", "Politico Europe", "BE", url="https://www.politico.eu/feed/"),
    news.Source("euronews", "Euronews", "FR", url="https://www.euronews.com/rss?level=theme&name=news"),
    news.Source("france24", "France 24", "FR", url="https://www.france24.com/en/rss"),
    news.Source("economist", "The Economist Finance", "UK", url="https://www.economist.com/finance-and-economics/rss.xml"),
    news.Source("middle_east_eye", "Middle East Eye", "UK", url="https://www.middleeasteye.net/rss"),
    news.Source("al_monitor", "Al-Monitor", "US", url="https://www.al-monitor.com/rss"),
    news.Source("tass", "TASS (Rus devlet ajansı)", "RU", url="https://tass.com/rss/v2.xml"),
    news.Source("moscow_times", "The Moscow Times", "NL", url="https://www.themoscowtimes.com/rss/news"),
    news.Source("meduza", "Meduza (İngilizce)", "LV", url="https://meduza.io/rss/en/all"),
    news.Source("kyiv_independent", "Kyiv Independent", "UA", url="https://kyivindependent.com/news-archive/rss/"),
    news.Source("jpost", "Jerusalem Post", "IL", url="https://www.jpost.com/rss/rssfeedsfrontpage.aspx"),
    news.Source("the_national", "The National (BAE)", "AE", url="https://www.thenationalnews.com/arc/outboundfeeds/rss/?outputType=xml"),
    news.Source("asharq_alawsat", "Asharq Al-Awsat (İngilizce)", "SA", url="https://english.aawsat.com/feed"),
    news.Source("ekonomim", "Ekonomim", "TR", url="https://www.ekonomim.com/rss"),
    news.Source("haberturk_ekonomi", "Habertürk Ekonomi", "TR", url="https://www.haberturk.com/rss/ekonomi.xml"),
    news.Source("wsj_dunya", "Wall Street Journal World", "US", url="https://feeds.content.dowjones.io/public/rss/RSSWorldNews"),
    news.Source("haaretz", "Haaretz", "IL", url="https://www.haaretz.com/srv/haaretz-latest-headlines"),
    news.Source("cnbce", "CNBC-e", "TR", url="https://www.cnbce.com/rss"),
    news.Source("scmp_ekonomi", "South China Morning Post Economy", "HK", url="https://www.scmp.com/rss/92/feed"),
    # G-1921: Dünya Altın Konseyi'nin akışı yok, koşulları izinsiz bağlantıyı bile yasaklıyor; altın talebi haberleri buradan.
    news.Source("scmp_altin", "South China Morning Post Gold", "HK", max_quiet_days=60, url="https://www.scmp.com/rss/522194/feed"),
)
TOPIC_FEEDS = frozenset({"scmp_altin"})  # tek konulu, seyrek akış: sessizlik sınırı haber sitesininki değil kendi `max_quiet_days`'i
EXTRA_POLITICAL = frozenset({"wsj_dunya", "ft_dunya", "npr_dunya", "politico", "politico_avrupa", "euronews", "france24",
                             "middle_east_eye", "al_monitor", "tass", "moscow_times", "meduza", "kyiv_independent", "jpost",
                             "the_national", "asharq_alawsat", "haaretz"})
# G-819 (Yağız 18.12): önem kuralı olayı kaç FARKLI kuruluşun yazdığına bakar; aynı kuruluşun akışları tek kuruluş
# sayılır. Kuruluş → akış kodları (resmi kurumlar dahil); burada olmayan akış kendi kuruluşudur. Sadece aynı markanın
# akışları yazılır: ortak sahiplik (WSJ ve MarketWatch) ya da lisanslı ad (CNBC-e) aynı kuruluş sayılmaz.
ORGANISATIONS = {"Anadolu Ajansı": ("aa_ekonomi", "aa_guncel", "aa_dunya"), "TRT Haber": ("trt_gundem", "trt_dunya"),
                 "CNBC": ("cnbc_ekonomi", "cnbc_finans", "cnbc_dunya"),
                 "Investing.com": ("investing_ekonomi", "investing_borsa", "investing_emtia", "investing_doviz"),
                 "Politico": ("politico", "politico_avrupa"), "TCMB": ("tcmb_basin", "tcmb_ppk"),
                 "South China Morning Post": ("scmp_ekonomi", "scmp_altin")}
READ_WORKERS = 8  # akışlar birlikte okunur: biri zaman aşımına düşse de diğerleri beklemez


class Unreadable(Exception):
    """Hiçbir haber kaynağı okunamadı."""


def organisations() -> dict[str, str]:
    """Kayıttaki kaynak adı (akış başlığı) → kuruluş (`ORGANISATIONS`); eşlemede olmayan kaynak kendi kuruluşudur."""
    titles = {source.code: source.title for source in (*news.SOURCES.values(), *FEEDS, *EXTRA_FEEDS)}
    return {titles[code]: name for name, codes in ORGANISATIONS.items() for code in codes}


def _key(title: str) -> str:
    return " ".join(common.fold(title).split())


def collect(fetch: news.Fetch, moment: pd.Timestamp,
            feeds: tuple[news.Source, ...] | None = None, limit: int = MAX_TITLES,
            per_feed: int = MAX_PER_FEED, *, window_hours: float = WINDOW_HOURS,
            report: dict[str, dict] | None = None,
            copies: dict[str, set[str]] | None = None) -> tuple[list[dict], dict[str, str]]:
    """Kaynakları okur → (başlıklar, okunamayan kaynaklar {ad: hata}). Başlıklar: son `window_hours` saat, aynı başlık
    bir kez (en yeni yayın), en yeni üstte (yayın zamanı olmayan sona; bugünün sayılır), en çok `limit` (`MAX_TITLES`);
    {"n", "title", "url", "source", "date", "published"}.

    `report` (G-802) verilirse kaynak kodu → okuma sonucu yazılır (`scan_health.step` için): okunamayan kaynakta
    {"error"}; okunanda {"items", "newest", "oldest" (akıştaki tarihli başlıkların en yenisi ve en eskisi, pencereden
    bağımsız; tarihli başlık yoksa None), "mark" (başlık listesinin izi: liste değişmediyse aynı kalır)}.
    `copies` (G-1980) verilirse katlanmış başlık → onu yazan bütün kaynaklar: ajans haberi birçok sitede aynı başlıkla çıkar."""
    feeds = FEEDS if feeds is None else feeds
    moment = pd.Timestamp(moment)
    found: dict[str, dict] = {}
    failed: dict[str, str] = {}

    def read(source: news.Source):
        try:
            return source.read(fetch), None
        except Exception as error:  # bir kaynak diğerlerini durdurmaz
            return None, f"{type(error).__name__}: {error}"[:200]

    with ThreadPoolExecutor(max_workers=max(1, min(READ_WORKERS, len(feeds)))) as pool:
        answers = list(pool.map(read, feeds))  # akış sırasıyla birleşir: eşit zamanlı aynı başlıkta öndeki kalır
    for source, (items, error) in zip(feeds, answers):
        if error is None and not items:
            error = "akışta okunabilen başlık yok"
        if error is not None:
            failed[source.title] = error
            if report is not None:
                report[source.code] = {"error": error}
            continue
        topic = "siyaset" if source.code in POLITICAL or source.code in EXTRA_POLITICAL else "ekonomi"
        recent, times = [], []
        for order, item in enumerate(items):
            at = pd.to_datetime(item["published_utc"] or None, errors="coerce", utc=True)
            at = None if pd.isna(at) else at.tz_localize(None)
            if at is not None:
                times.append(at)
            if at is not None and not pd.Timedelta(days=-1) <= moment - at <= pd.Timedelta(hours=window_hours):
                continue
            recent.append((at, order, item))
        if report is not None:
            mark = hashlib.sha256("\n".join(sorted(_key(item["title"]) for item in items)).encode("utf-8")).hexdigest()[:12]
            report[source.code] = {"items": len(items), "newest": max(times, default=None),
                                   "oldest": min(times, default=None), "mark": mark}
        # G-481: akış başına en çok MAX_PER_FEED başlık (en yeniler; tarihsizler sonda, akış sırası korunur)
        recent.sort(key=lambda entry: (entry[0] is None, -(entry[0].value if entry[0] is not None else 0), entry[1]))
        for at, _, item in recent[:per_feed]:
            row = {"title": item["title"], "url": item["url"], "source": source.title, "topic": topic, "at": at}
            if copies is not None:
                copies.setdefault(_key(item["title"]), set()).add(source.title)
            old = found.get(_key(item["title"]))
            if old is None or (at is not None and (old["at"] is None or at > old["at"])):
                found[_key(item["title"])] = row
    if feeds and len(failed) == len(feeds):
        raise Unreadable("Hiçbir haber kaynağı okunamadı (" + "; ".join(f"{k}: {v}" for k, v in failed.items())[:600] + ")")
    dated = sorted((row for row in found.values() if row["at"] is not None), key=lambda row: row["at"], reverse=True)
    rows = (dated + [row for row in found.values() if row["at"] is None])[:limit]
    return [{"n": n, "title": row["title"], "url": row["url"], "source": row["source"], "topic": row["topic"],
             "date": (row["at"] if row["at"] is not None else moment).strftime("%Y-%m-%d"),
             "published": row["at"].strftime(common.STAMP) if row["at"] is not None else ""}
            for n, row in enumerate(rows, start=1)], failed
