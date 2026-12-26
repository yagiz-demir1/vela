"""Tarayıcı testleri ve ajanın ekran görüntüsü için sahte veriyle çalışan yerel web sunucusu (G-079, G-082).

İnternete çıkılmaz: her sembol için sabit tohumlu rastgele yürüyüşle günlük ve saatlik mumlar üretilir;
aynı sembol her seferinde aynı grafiği verir. Hisselerin finansal tabloları sabit değerlerdir (`fake_financials_source`). `FAILING_SYMBOLS`'daki semboller veri hatası verir; hata mesajının
ekranda göründüğü bununla test edilir.

Kullanım:
    with RunningServer(store_root) as server:
        ...  # server.url → "http://127.0.0.1:<port>/"
"""

import socket
import threading
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import uvicorn

from vela.data.index_info import members as index_members
from vela.data.symbols import get_symbol
from vela.web.app import create_app

START, END = "2023-01-02", "2026-11-27"
FAILING_SYMBOLS = frozenset({"SNDK"})


def fake_source(ticker: str, start, end) -> pd.DataFrame:
    """`load_prices` biçiminde sahte kaynak: 2023-01-02 … 2026-11-27 arası iş günleri."""
    if ticker in FAILING_SYMBOLS:
        raise ConnectionError(f"{ticker}: sahte kaynak hatası (test)")
    rng = np.random.default_rng(zlib.crc32(ticker.encode("utf-8")))
    index = pd.bdate_range(START, END, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, len(index))))
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, len(index)))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, len(index)))
    volume = rng.integers(1_000_000, 20_000_000, len(index)).astype(float)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume,
                         "raw_close": close}, index=index)  # ham kapanış: F/K, PD/DD (piyasa değeri) için


def fake_hourly_source(ticker: str) -> pd.DataFrame:
    """`load_hourly` biçiminde sahte saatlik kaynak: 2–5 Kasım 2026, sembolün saat diliminde 10:00–17:00 mumları.
    BTCUSDT'de Haziran 2024'ten beri her saat (G-1472: geliştirme döneminde de saatlik veri olsun)."""
    if ticker in FAILING_SYMBOLS:
        raise ConnectionError(f"{ticker}: sahte saatlik kaynak hatası (test)")
    timezone = get_symbol(ticker)["timezone"]
    index = pd.DatetimeIndex([pd.Timestamp(f"2026-11-0{day} {hour}:00", tz=timezone)
                              for day in range(2, 6) for hour in range(10, 18)])
    if ticker == "BTCUSDT":
        index = pd.date_range("2024-06-01", END, freq="h", tz=timezone)
    rng = np.random.default_rng(zlib.crc32((ticker + "_1h").encode("utf-8")))
    base = 100.0 + np.cumsum(rng.normal(0, 0.5, len(index)))
    return pd.DataFrame({
        "open": base,
        "high": base + 0.5,
        "low": base - 0.5,
        "close": base + 0.2,
        "volume": 1000.0
    }, index=index)


def _statement(rows: dict[str, list[float]], dates: list[str]) -> pd.DataFrame:
    """Yahoo biçiminde tablo: satırlar kalem adı, sütunlar dönem sonu tarihi."""
    return pd.DataFrame(rows, index=pd.to_datetime(dates)).T


def fake_financials_source(ticker: str) -> dict:
    """`get_financials`'ın `source` biçiminde sahte finansal tablolar (bütün hisselerde aynı değerler).

    Yıllık 2022–2024, çeyreklik 2025 Ç2–Ç3. FAVÖK satırı ve temettü verimi bilerek yok: ekranda "–" görünmeli.
    Değerlere `test_sahte_finansal.py` ve Finansallar ekranı testleri dayanır; değiştirirsen ikisini de güncelle.
    """
    if ticker in FAILING_SYMBOLS:
        raise ConnectionError(f"{ticker}: sahte finansal kaynak hatası (test)")
    years = ["2022-12-31", "2023-12-31", "2024-12-31"]
    quarters = ["2025-06-30", "2025-09-30"]
    return {
        "income_annual": _statement({
            "Total Revenue": [260e9, 474e9, 690e9], "Gross Profit": [70e9, 130e9, 180e9],
            "Operating Income": [40e9, 85e9, 110e9], "Net Income": [80e9, 160e9, 227e9],
            "Diluted EPS": [58.0, 116.0, 164.5],
            # G-900: yalnız "Ayrıntılı" tabloda görünen satırlar
            "Research And Development": [1e9, 2e9, 3.5e9], "Diluted Average Shares": [1.38e9, 1.38e9, 1.38e9],
            "Write Off": [None, None, None]}, years),
        "income_quarterly": _statement({
            "Total Revenue": [185e9, 230e9], "Gross Profit": [48e9, 66e9], "Operating Income": [30e9, 45e9],
            "Net Income": [41e9, 72e9], "Diluted EPS": [29.7, 52.2]}, quarters),
        "balance_annual": _statement({
            "Total Assets": [600e9, 900e9, 1250e9], "Total Liabilities Net Minority Interest": [380e9, 520e9, 760e9],
            "Stockholders Equity": [220e9, 380e9, 490e9], "Cash And Cash Equivalents": [60e9, 95e9, 120e9],
            "Total Debt": [210e9, 260e9, 330e9]}, years),
        "balance_quarterly": _statement({
            "Total Assets": [1300e9, 1380e9], "Total Liabilities Net Minority Interest": [780e9, 835e9],
            "Stockholders Equity": [520e9, 545e9], "Cash And Cash Equivalents": [118e9, 131e9],
            "Total Debt": [340e9, 352e9]}, quarters),
        "cashflow_annual": _statement({
            "Operating Cash Flow": [70e9, 120e9, 150e9], "Capital Expenditure": [-30e9, -55e9, -70e9],
            "Free Cash Flow": [40e9, 65e9, 80e9]}, years),
        "cashflow_quarterly": _statement({
            "Operating Cash Flow": [38e9, 51e9], "Capital Expenditure": [-17e9, -21e9],
            "Free Cash Flow": [21e9, 30e9]}, quarters),
        "info": {"marketCap": 404e9, "trailingPE": 4.1, "priceToBook": 0.82},
    }


# Araştırma sayfası (G-099) için sahte model: her istekte aynı üç aday (biri geleceğe bakıyor).
RESEARCH_CODES = [
    '@strateji(ad="Ortalama üstü", parametreler={"n": 50})\ndef o(f, g, p):\n'
    '    ort = g.sma(p.n)\n    return f.close > ort, f.close < ort\n',
    '@strateji(ad="RSI dönüşü", parametreler={"n": 14})\ndef r(f, g, p):\n'
    '    rsi = g.rsi(p.n)\n    return rsi < 35, rsi > 60\n',
    '@strateji(ad="Yarını bilen")\ndef y(f, g, p):\n'
    '    yarin = f.close.shift(-1)\n    return yarin > f.close, yarin < f.close\n',
]


class FakeResearchProposer:
    """Gemini'nin yerine: ağa çıkmaz, anahtar istemez."""

    model = "sahte model"
    usage = {}

    def propose(self, request, history, count):
        return RESEARCH_CODES[:count]

    def cost_summary(self):  # G-808: durum satırındaki "Model istekleri N · tahmini ≈ X ¢"
        return {"requests": 1, "usd": 0.0123, "unknown": [], "models": {}}


def fake_index_weights(url: str) -> str:
    """Endeks ağırlıkları (G-1621): DAX'ın fon dosyası (ilk hisse 41, ötekiler 1'er; toplam 80). Öteki kaynaklar kapalı."""
    if "portfolioId=251464&" not in url:
        raise ConnectionError("sahte kaynak kapalı (test)")
    lines = ['Fund Holdings as of,"Dec 24, 2026"', "Ticker,Name,Asset Class,Weight (%)"]
    symbols = sorted(row["symbol"] for row in index_members("^GDAXI"))
    lines += [f"{symbol.removesuffix('.DE')},x,Equity,{41 if at == 0 else 1}" for at, symbol in enumerate(symbols)]
    return "\n".join([*lines, "EUR,x,Cash,0.4"])


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fake_journal() -> str:
    """İleri test günlüğü (06.12): iki varlık, iki strateji, üç gün; internete çıkılmaz."""
    lines = ["asof,ticker,strategy,params,position,close,prev_date,prev_close,code_version,recorded_at"]
    days = ["2026-11-25", "2026-11-26", "2026-11-27"]
    closes = {"AAPL": [100.0, 110.0, 121.0], "THYAO.IS": [300.0, 297.0, 303.0]}
    positions = {("AAPL", "ma_crossover"): [1, 1, 1], ("AAPL", "rsi_reversion"): [0, 0, 1],
                 ("THYAO.IS", "ma_crossover"): [1, 0, 0], ("THYAO.IS", "rsi_reversion"): [0, 1, 1]}
    for i, day in enumerate(days):
        for (ticker, strategy), held in positions.items():
            previous = (days[i - 1], closes[ticker][i - 1]) if i else ("", "")
            lines.append(f'{day},{ticker},{strategy},"{{}}",{held[i]}.0,{closes[ticker][i]},'
                         f"{previous[0]},{previous[1]},v,t")
    return "\n".join(lines) + "\n"


def fake_events_source(ticker: str) -> dict:
    """`get_corporate_actions`'ın `source` biçiminde sahte olaylar (bütün hisselerde aynı; 07.12).

    Temettü: 2024-05-10 (1,50) ve 2025-05-12 (2,00); bölünme: 2025-06-10 (2:1); bilanço: 2025-02-05 (beklentinin
    üstünde), 2025-08-06 (altında), 2025-11-05 (tahmin yok) ve gelecekte 2099-02-04. Değerlere `test_olay_isaretleri.py`
    dayanır.
    """
    if ticker in FAILING_SYMBOLS:
        raise ConnectionError(f"{ticker}: sahte olay kaynağı hatası (test)")
    days = ["2024-05-09", "2024-05-10", "2025-05-09", "2025-05-12", "2025-06-10"]
    history = pd.DataFrame({
        "Close": [100.0, 98.0, 100.0, 99.0, 50.0],
        "Dividends": [0.0, 1.5, 0.0, 2.0, 0.0],
        "Stock Splits": [0.0, 0.0, 0.0, 0.0, 2.0],
    }, index=pd.DatetimeIndex(days))
    earnings = pd.DataFrame({
        "EPS Estimate": [1.0, 1.2, 1.1, float("nan")],
        "Reported EPS": [float("nan"), 1.1, 1.3, 0.9],
        "Surprise(%)": [float("nan"), -8.33, 18.18, float("nan")],
    }, index=pd.DatetimeIndex(["2099-02-04", "2025-08-06", "2025-02-05", "2025-11-05"]))
    return {"history": history, "earnings": earnings}


def fake_calendar() -> str:
    """Ekonomik takvim (07.12): bugüne göre iki geçmiş, üç yaklaşan olay; internete çıkılmaz."""
    from datetime import date, timedelta

    from vela.data import calendar

    def day(offset: int) -> str:
        return (date.today() + timedelta(days=offset)).isoformat()

    return calendar.to_csv([
        calendar.make_row("tcmb_faiz", day(-40), time_utc="11:00", actual="36", previous="37"),
        calendar.make_row("us_tufe", day(-20), time_utc="13:30", period="2026-10", actual="3.1", previous="3"),
        calendar.make_row("fed_faiz", day(3), time_utc="19:00", previous="3.875"),
        calendar.make_row("tcmb_faiz", day(5), time_utc="11:00", previous="36"),
        calendar.make_row("uk_tufe", day(9), time_utc="07:00", period="2026-11", previous="3.6"),
    ])


def fake_causal_ask(prompt: str) -> str:
    """Nedensellik sekmesinin sahte modeli (G-146): istemdeki ilk iki sektörden bir zincir önerir."""
    import json
    import re

    if "SADECE sınıflamak" in prompt:  # tek soru kutusu (G-424): petrolün sert düşüşü sorulmuş sayılır
        if "güncel durum" in prompt.split("Soru:")[1].split("\n")[0]:
            return json.dumps({"mode": "durum", "events": []})
        return json.dumps({"mode": "olay", "events": ["sert_dusus:BZ=F", "jeopolitik:catisma"]})
    if "numaralı haber başlıkları" in prompt:  # RSS başlık taraması (G-477): ilk başlık petrol, ikincisi listede yok
        return json.dumps([{"n": 1, "type": "sert_dusus:BZ=F", "summary": "Petrol fiyatı bir günde sert düştü."},
                           {"n": 2, "type": "diger", "summary": "Bir şirket yeni fabrika açtı."}])
    if "sayfa metni" in prompt:  # sayfa teyidi (G-478): okunan ilk haberin özeti sayfadan kesinleşir
        return json.dumps([{"n": 1, "type": "sert_dusus:BZ=F", "summary": "OPEC kararından sonra petrol bir günde sert düştü."}])
    if "neden-sonuç zinciri kurmak" in prompt:  # haberden zincir (G-474): iki geçerli, bir geçersiz (süre) zincir
        premise = prompt.split("Öncül (kullanıcının yazdığı): ")[1].split("\n")[0]
        series = re.findall(r"- (close:[^ ]+): ", prompt.split("Seriler (kod: ad):")[1].split("Olay türleri")[0])[0]
        first = {"text": premise, "news": 1 if "Güncel haberler" in prompt else 0, "event": "yok"}

        def chain(steps, direction, days, mechanism):
            return {"steps": [first, *({"text": text, "news": 0, "event": event} for text, event in steps)],
                    "prediction": {"series": series, "direction": direction, "days": days}, "mechanism": mechanism}

        return json.dumps({"chains": [
            chain([("Petrol fiyatı sert düşer", "sert_dusus:BZ=F"), ("Sektörün gelir beklentisi zayıflar", "yok")],
                  "asagi", 5, "Sahte zincir: gelişme petrolü düşürür, sektör geriler"),
            chain([("Jeopolitik gerilim yatışır", "jeopolitik:yumusama")], "yukari", 20, "Sahte karşı senaryo"),
            chain([("Geçersiz süreli zincir", "yok")], "yukari", 7, "Sahte geçersiz zincir")]})
    if "SADE DİLLE" in prompt:  # sonuç açıklaması (G-154): sayı içermeyen sahte metin denetimden geçer
        return "Sahte açıklama: neden olduğunda zincir her zamankinden sık gerçekleşti."
    sectors = re.findall(r"- (close:sektor:[^ ]+) ", prompt)[:2]
    chain = {"mechanism": "Sahte mekanizma: petrol düşünce sektörler etkilenir",
             "cause": {"column": "close:BZ=F", "direction": "down"},
             "steps": [{"column": column, "direction": "down", "lag": [1, 1]} for column in sectors]}
    if "TEK BİR" in prompt and "close:XU100.IS" in prompt:  # soru çevirisi (G-153): son adım endeksten arındırılır
        chain["steps"][-1]["market"] = "close:XU100.IS"
    return "```json\n" + json.dumps([chain]) + "\n```"


CAUSAL_STRONG: list[bool] = []  # G-153: sahte modelin hangi çağrıda "güçlü model" istendiği


CAUSAL_OPTIONS: list[dict] = []  # G-155: fabrikaya verilen seçenekler (ücretli geçiş vb.)


def fake_causal_factory(strong: bool = False, **options):
    CAUSAL_STRONG.append(strong)
    CAUSAL_OPTIONS.append(options)
    return fake_causal_ask


def fake_news_refresh(path):
    """G-167: "Başlıkları güncelle"nin sahtesi; ağa çıkmaz, arşive bir şey yazmaz."""
    return {"new": 3, "total": 3, "failed": {}, "archive": {"status": "indirildi", "new": 2},
            "company": {"status": "okundu"}}


def fake_pit_source(ticker: str, first: bool) -> tuple[dict, list]:
    """Nokta-zamanlı finansal kaynak (G-285, `fundamentals_pit.load` biçiminde): sahte tablolar, açıklama günü yok.

    Faktör testinde (G-390) hisseler sıralanabilsin diye net kâr sembole göre 0,5–1,5 katıyla çarpılır.
    """
    tables = fake_financials_source(ticker)
    scale = 0.5 + (zlib.crc32(ticker.encode("utf-8")) % 1000) / 1000
    for key in ("income_annual", "income_quarterly"):
        if key in tables and "Net Income" in tables[key].index:
            tables[key] = tables[key].copy()
            tables[key].loc["Net Income"] *= scale
    for key in ("balance_annual", "balance_quarterly"):  # G-931: pay sayısı → piyasa değeri, F/K, PD/DD
        tables[key] = tables[key].copy()
        tables[key].loc["Ordinary Shares Number"] = 1.38e9
    return tables, []


# Kağıt işlem kaydının "şimdi"si (07.12): testler değiştirir (takip anı ve kayıt anı); sahte veri 27.11'de biter.
PAPER_CLOCK = {"now": datetime(2026, 11, 2, 12, 0, tzinfo=UTC)}


class RequestCounter:
    """ASGI sarmalayıcı: kaç istek başladı, kaçı hâlâ sürüyor (testler arası bekleme için, `RunningServer.wait_idle`)."""

    def __init__(self, app):
        self.app = app
        self.started = 0
        self.active = 0
        self.lock = threading.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        with self.lock:
            self.started += 1
            self.active += 1
        try:
            return await self.app(scope, receive, send)
        finally:
            with self.lock:
                self.active -= 1


CAUSAL_SEARCHES: list[str] = []  # G-470: sahte haber aramasına gelen istemler


def fake_causal_search(strong: bool = False):
    """Google aramalı Gemini'nin yerine (G-470): iki gün önceki iki haberi sabit olay türleriyle döndürür."""
    def search(prompt: str, schema: dict | None = None) -> dict:
        import json
        from datetime import UTC, datetime, timedelta

        CAUSAL_SEARCHES.append(prompt)
        day = (datetime.now(UTC) - timedelta(days=2)).strftime("%Y-%m-%d")
        items = [{"type": "sert_dusus:BZ=F", "summary": "Petrol fiyatı bir günde sert düştü.", "date": day,
                  "source": "Sahte Ajans"},
                 {"type": "sirket:temettu", "summary": "Bir şirket temettü kararı açıkladı.", "date": day, "source": "KAP"}]
        return {"text": json.dumps(items), "sources": [{"title": "ornek.com", "url": "https://ornek.com/haber"}],
                "queries": ["bist 100 haber"], "model": "sahte arama"}
    return search


NEWS_FETCHES: list[str] = []  # G-477: sahte RSS okuyucuya gelen adresler


FEED_TIME: dict[str, str] = {}  # akışların ortak yayın zamanı (ilk okumada bir kez)


def fake_news_fetch(url: str) -> str:
    """Haber sitelerinin RSS akışı yerine (G-477): Investing adresleri okunamaz, diğerleri aynı üç güncel başlığı verir.
    Haber sayfaları (G-478): ilk başlığın sayfası okunur, ikincisininki ücret duvarı gibi 403 verir."""
    from datetime import UTC, datetime, timedelta

    NEWS_FETCHES.append(url)
    if url.endswith("/ornek/0"):
        return ("<html><body><nav><p>Menü</p></nav><article><p>" + "Oil prices fell sharply after the OPEC decision. " * 8
                + "</p></article></body></html>")
    if "investing.com" in url or "/ornek/" in url:
        raise OSError("HTTP Error 403: Forbidden")
    # Bütün akışlar aynı yayın zamanını verir: her okumada saat yeniden alınırsa sonraki saniyede okunan akışın
    # başlığı "daha yeni" sayılır ve aynı başlığın kaynağı okuma hızına göre değişir (CI'da CNBC Finance çıkmıştı).
    if "when" not in FEED_TIME:
        FEED_TIME["when"] = (datetime.now(UTC) - timedelta(hours=2)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    when = FEED_TIME["when"]
    items = "".join(f"<item><title>{title}</title><link>https://www.cnbc.com/ornek/{k}</link><pubDate>{when}</pubDate></item>"
                    for k, title in enumerate(("Oil plunges after OPEC decision", "Şirket yeni fabrika açtı", "Magazin haberi")))
    return f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>x</title>{items}</channel></rss>'


SCAN_PROMPTS: list[str] = []  # G-650: sahte formül çevirmenine gelen istemler


def fake_scan_ask(prompt: str, schema=None) -> str:
    """Tarayıcı'nın sahte formül çevirmeni (G-650): "boş" geçerse geçersiz formül, yoksa RSI + banka sektörü."""
    import json

    SCAN_PROMPTS.append(prompt)
    if "Kullanıcının isteği: boş" in prompt:
        return json.dumps({"formula": "close + 1", "universe": "", "sector": "", "explanation": "", "unsupported": []})
    return json.dumps({"formula": "rsi(close, 14) > 0 and volume > 0", "universe": "BIST30", "sector": "Banka",
                       "explanation": "RSI sıfırın üstünde ve hacim var.", "unsupported": ["yabancı payı"]})


class RunningServer:
    """Uygulamayı arka planda (ayrı iş parçacığında) boş bir portta çalıştırır."""

    def __init__(self, store_root, port: int | None = None):
        self.store_root = Path(store_root)
        self.port = port or free_port()
        # Ekrandan yapılan strateji testleri geçici veritabanına yazılır (G-095), depodaki results/ dosyasına değil.
        app = create_app(source=fake_source, store_root=store_root, hourly_source=fake_hourly_source,
                         financials_source=fake_financials_source, results_db=Path(store_root) / "sonuclar.sqlite",
                         research_proposer=lambda keys: FakeResearchProposer(), forward_fetch=fake_journal,
                         calendar_fetch=fake_calendar, events_source=fake_events_source,
                         paper_clock=lambda: PAPER_CLOCK["now"], causal_ask=fake_causal_factory,
                         news_refresh=fake_news_refresh, fundamentals_pit_source=fake_pit_source,
                         causal_search=fake_causal_search, news_fetch=fake_news_fetch,
                         scan_ask=lambda: fake_scan_ask, index_weights_fetch=fake_index_weights)
        self.requests = RequestCounter(app)
        self.server = uvicorn.Server(uvicorn.Config(self.requests, host="127.0.0.1", port=self.port,
                                                    log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def __enter__(self) -> "RunningServer":
        self.thread.start()
        deadline = time.monotonic() + 20
        while not self.server.started:
            if time.monotonic() > deadline or not self.thread.is_alive():
                raise RuntimeError("Sahte veriyle web sunucusu başlamadı.")
            time.sleep(0.05)
        return self

    def forget_daily_prices(self) -> None:
        """Önceki testlerin depoya yazdığı günlük fiyatları siler (sunucu bütün testlerde aynı)."""
        for path in (self.store_root / "1d").glob("*.parquet"):
            path.unlink(missing_ok=True)

    def wait_idle(self, quiet: float = 0.05, timeout: float = 5.0) -> None:
        """Süren istek kalmayana ve `quiet` saniye yeni istek gelmeyene kadar bekler (en çok `timeout`).

        Neden (12.12): testin sayfası kapanırken giden son istek (ör. arayüz ayarını dosyaya yazan PUT ya da
        sayfa kapanırken giden sendBeacon) sunucuya bir sonraki test başladıktan sonra ulaşıyordu. Sunucu dosya
        yolunu istek anındaki ortamdan okuduğu için önceki testin risk ayarı sonraki testin dosyasına yazılıyor,
        sonraki testin sayfası onunla açılıyordu (risk paneli testi GitHub'da ara sıra düşüyordu).
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            before = self.requests.started
            if self.requests.active == 0:
                time.sleep(quiet)
                if self.requests.active == 0 and self.requests.started == before:
                    return
            else:
                time.sleep(0.01)
        import warnings

        warnings.warn(f"Sahte sunucu {timeout:g} sn içinde boşalmadı ({self.requests.active} istek sürüyor): "
                      "bu testin geç kalan isteği sonraki testin dosyalarına yazabilir.", stacklevel=2)

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)
