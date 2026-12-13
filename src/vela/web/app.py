"""Web uygulamasının arka ucu (G-074, G-078, G-082, G-087, G-083).

Yeni arayüz (tarayıcıda çalışan sayfa, `static/`) veriyi buradan JSON olarak alır:
- `GET /api/symbols`: sembol listesi (`veri/semboller.csv`).
- `GET /api/candles?symbol=…&timeframe=…[&currency=TRY|USD|EUR]`: depodaki mumlar (G-340: istenen para biriminde). Sembol depoda yoksa önce indirilir; depodaki
  veri eskiyse yenilenir (günlük 6 saat, saatlik 1 saat eskiyse; yenileme başarısız olursa eski veri uyarıyla verilir).
- `GET /api/indicators`: kayıtlı teknik göstergelerin listesi ve tanımları.
- `GET /api/indicator`: hesaplanmış gösterge değerleri.
- `GET /api/financials`: şirketin finansal tabloları ve temel oranları.
- `GET /api/financials/peers`: aynı pazar ve sektördeki şirketlerle oran karşılaştırması (G-204).
- `GET /api/explorer`: sektör gezgini; ülkeler, endeksler, sektörler ve şirketler (G-380).
- `GET /api/events`: grafikteki işaretler için temettü, bölünme ve bilanço tarihleri (07.12).
- `GET /api/watchlists`: hazır ve kullanıcı izleme listeleri.
- `PUT /api/watchlists/{ad}`: kullanıcı listesi kaydeder.
- `DELETE /api/watchlists/{ad}`: kullanıcı listesi siler.
- `GET /api/drawings?symbol=`: sembolün grafikteki çizimleri (G-096).
- `PUT /api/drawings?symbol=`: sembolün bütün çizimlerini kaydeder; sadece kendi sayfamızdan (G-096).
- `/api/research/...`: yapay zeka araştırması (G-099, `research_api.py`).
- `GET /api/scan`: formül koşuluyla evren taraması (G-101, `scan_api.py`).
- `/api/strategies...`: kayıtlı Python stratejileri (G-103, `strategies_api.py`).
- `POST /api/strategy/batch`: Python stratejisini bir listenin bütün sembollerinde test eder (G-108, `batch_api.py`).
- `POST /api/strategy/compare`: birkaç strateji ve al-tut seçili sembolde yan yana (07.12, `compare_api.py`).
- `POST /api/strategy/sweep`: Python stratejisinin parametre taraması (G-112, `sweep_api.py`).
- `GET /api/quotes`: izleme listesi için son kapanış ve günlük değişim (G-114, `quotes_api.py`).
- `/api/alarms...`: fiyat, koşul ve strateji alarmları (06.12, `alarms_api.py`).
- `GET /api/forward`: ileri test günlüğü özeti (06.12, `forward_api.py`).
- `/api/paper...`: kağıt işlem kaydı, kendi stratejilerin gerçek zamanlı sinyali ve backtestle farkı (07.12, `paper_api.py`).
- `/api/market-summary...`: piyasa özeti (06.12, `market_api.py`).
- `/api/calendar`: ekonomik takvim (07.12, `calendar_api.py`).
- `/api/custom-indicators...`: kendi göstergeleri (06.12, `custom_indicators_api.py`); `/api/indicators` ve
  `/api/indicator` onları `ozel:<dosya>` adıyla da verir.
- `GET /api/data-health`: veri sağlığı, bir listedeki sessiz veri hataları (G-136, `health_api.py`).
- `/api/history...`: sonuç geçmişi ve karşılaştırma (G-117, `history_api.py`); test yolları sonucu kendiliğinden kaydeder.
- `POST /api/strategy/test`: ekranda yazılan Python stratejisini seçili sembolde test eder (G-094). Kod çalıştıran
  istek sadece kendi sayfamızdan kabul edilir (`check_own_page`, KARARLAR 29.11). Test sabit final sınırına uyar:
  varsayılan geliştirme dönemi, istenirse final dönemi (G-095).
- `GET /`: ön yüz.

Çekirdek (veri, göstergeler, motor) burada tekrar yazılmaz; sadece çağrılır.
"""

import math
import mimetypes
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import vela.data.chart_currency as chart_currency
from vela.data.explorer import explorer_tree
from vela.data.fundamentals import compare_financials, get_financials
import vela.data.fundamentals_pit as fundamentals_pit
from vela.data.corporate_actions import get_corporate_actions
import vela.data.intraday as intraday
from vela.data.loader import forget_latest_day
from vela.data.quality import clean_prices
from vela.data.store import read_prices, resample_prices, store_path, update_store
from vela.data.symbols import get_symbol, load_symbols
import vela.indicators.builtin  # noqa: F401  (yerleşik göstergeler kayıt sistemine eklenir)
from vela.indicators import registry, relative
from vela.indicators.timeframe import TIMEFRAME_NAMES, higher_indicator, is_higher
from vela.engine.backtest import run_backtest
from vela.results import history as results_history
from vela.metrics import equity_metrics, finite_or_none, hit_rate, trade_count
from vela.results.db import count_trials, log_trial
from vela.strategies.sandbox import run_strategy_code
from vela.validation.holdout import holdout_start, split_holdout
from vela.validation.monte_carlo import monte_carlo
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, effective_cost, limited_positions, shown_cost,
                                  measure_currency, measured, usd_window)
from vela.web.alarms_api import register_alarm_routes
from vela.web.guide_api import register_guide_routes
from vela.web.ui_settings_api import register_ui_settings_routes
from vela.web.answer_language import AnswerLanguage
from vela.web.news_api import register_news_routes
from vela.web.calendar_api import register_calendar_routes
from vela.web.compare_api import register_compare_routes
from vela.web.forward_api import register_forward_routes
from vela.web.paper_api import register_paper_routes
from vela.web.scorecard_api import register_scorecard_routes, workspace_chain_rows
from vela.web.market_api import register_market_routes
from vela.web.custom_indicators_api import (
    custom_definitions, custom_indicator_response, register_custom_indicator_routes,
)
from vela.web.batch_api import register_batch_routes
from vela.web.portfolio_api import register_portfolio_routes
from vela.web.factor_api import register_factor_routes
from vela.web.risk_settings import (RiskSettings, limit_drawdown, risk_notes, risk_summary, sized_positions,
                                   stored_assumptions)
from vela.web.builder_api import register_builder_routes
from vela.web.status_api import register_status_routes
from vela.web.health_api import register_health_routes
from vela.web.causal_api import default_workspace, register_causal_routes
from vela.web.history_api import register_history_routes, remember
from vela.web.quotes_api import register_quote_routes
from vela.web.benchmarks import CASH_LABEL, HOLD_LABEL, benchmark_equity
from vela.web.real_returns import real_summary
from vela.web.regime_api import register_regime_routes, strategy_regimes
from vela.web.research_api import register_research_routes
from vela.web.scan_api import register_scan_routes
from vela.web.strategies_api import register_strategy_routes
from vela.web.sweep_api import register_sweep_routes
from vela.web.version import installed_version
from vela.web import version as version_module
from vela.web.data_refresh_api import register_data_refresh_routes
from vela.web import error_log
from vela.web.backup import register_backup_routes
from vela.validation.sharpe_test import sharpe_diff_test, sharpe_excess_test
import vela.ui.drawings as drawings
import vela.ui.watchlists as watchlists
from vela.ui.workshop import trade_list

STATIC_DIR = Path(__file__).resolve().parent / "static"
SECTOR_INDICATORS = ("sektor_rsi_fark", "sektor_getiri_fark")  # G-630: diğer hisselerin mumlarını okur

# Depoda olan zaman dilimleri.
DAILY_TIMEFRAMES = ("1d", "1w", "1mo")
HOURLY_TIMEFRAMES = ("1h", "2h", "4h")
VALID_TIMEFRAMES = DAILY_TIMEFRAMES + HOURLY_TIMEFRAMES

# Depoda olmayan bir sembol istendiğinde bu tarihten bugüne kadarki günlük veri indirilir.
HISTORY_START = "2000-01-01"
# Depodaki veri bundan eskiyse istenince yenilenir (önbellek sadece eksik günleri indirir).
# Not: gün içinde açılan mum, o günün ilk indirmesindeki hâliyle kalır; ertesi günkü yenilemede düzelir.
REFRESH_AFTER = timedelta(hours=6)
# Aynı sembolün süren indirmesi en fazla bu kadar beklenir (indirme takılırsa istekler sonsuza kadar beklemesin).
LOCK_WAIT_SECONDS = 120
REFRESH_HOURLY_AFTER = timedelta(hours=1)
# Temizlenmiş günlük verisi bellekte tutulan sembol sayısı (sembol başına ~0,4 MB; 150 sembol ~60 MB).
DAILY_MEMORY_MAX = 150
# Çok sembollü sayfalarda (tarayıcı, piyasa bakışı, fiyat sütunları, toplu/portföy testi, alarmlar, durum)
# eskimiş semboller en fazla bu kadarı aynı anda indirilir (08.12 optimizasyon; önce tek tek indiriliyordu).
PREFETCH_WORKERS = 6
# Ön indirmede alınan hata en fazla bu kadar saniye hatırlanır (aynı isteğin döngüsü için; sonra yeniden denenir).
PREFETCH_ERROR_SECONDS = 60

SYMBOL_FIELDS = ("symbol", "name", "group", "exchange", "currency", "asset_class", "sector", "indices")

# Kod çalıştıran istekleri kabul eden adlar (sadece bu bilgisayar; KARARLAR 29.11). Sunucuya geçince burası değişir.
OWN_HOSTS = ("127.0.0.1", "localhost")
# Deneme kaydı (aşırı uyum koruması, G-039): ekrandan yapılan her strateji testi bir deneme.
DEFAULT_RESULTS_DB = "results/sonuclar.sqlite"

# Windows'ta kayıt defteri .js dosyalarını "text/plain" yapabiliyor; tarayıcı o zaman JavaScript
# modüllerini yüklemez ve sayfa boş kalır. Türü burada sabitliyoruz.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")


class WatchlistUpdate(BaseModel):
    """İzleme listesi güncelleme verisi (G-083)."""
    symbols: list[str]


class DrawingsUpdate(BaseModel):
    """Sembolün bütün çizimleri (G-096); her çizimin biçimi `vela.ui.drawings` içinde denetlenir."""
    drawings: list[Any]


class StrategyTest(BaseModel):
    """Strateji testi isteği (G-094). JSON olmalı: başka sitenin formu JSON gönderemez."""
    code: str
    symbol: str
    timeframe: str = "1d"
    params: dict[str, Any] = {}
    cost_bps: float = 10.0
    period: str = "gelistirme"  # "gelistirme" ya da "final" (G-095)
    assumptions: Assumptions = Assumptions()  # test varsayımları (G-111); verilmezse kapanış, 0, yerel
    risk: RiskSettings = RiskSettings()  # zarar kes, işlem başına risk, azami düşüş; verilmezse kapalı
    # G-341: karşılaştırma "hold" (al-tut; eski davranış), "index" (piyasanın endeksi) ya da "cash" (politika faizi).
    # Varsayımların dışında: sadece tek testte (toplu test, tarama, karma al-tut ile karşılaştırır).
    benchmark: Literal["hold", "index", "cash"] = "hold"
    # G-395: kullanıcının seçtiği tarih aralığı (seçili dönemin içinde). Boşsa dönemin tamamı (eski davranış).
    start: date | None = None
    end: date | None = None
    # Yağız 11.12 (G-395): final (saklanan) döneminin başladığı gün de seçilebilir; boşsa sabit sınır (G-045).
    cutoff: date | None = None


# Strateji testinin dönemleri (G-095): geliştirme (varsayılan) ve final (ayrılmış dönem, G-045).
PERIODS = ("gelistirme", "final")
PERIOD_NAMES = {"gelistirme": "geliştirme", "final": "final"}


def sharpe_summary(equity: pd.Series, benchmark: pd.Series, deposit: bool = False) -> dict | None:
    """Strateji ve karşılaştırma günlük getirilerinin Sharpe farkı testi (G-061); 30 günden kısa veride None.

    `deposit`: karşılaştırma mevduat faizi. Onun Sharpe'ı tanım gereği 0'dır (kendi faizine göre); test stratejinin
    faizin üstündeki getirisinin Sharpe'ının 0'dan farkıdır (ham faiz serisinin Sharpe'ı 15–20 çıkar, inceleme 11.12).
    """
    strategy_returns = equity.pct_change().dropna()
    benchmark_returns = benchmark.pct_change().dropna()
    if len(strategy_returns) < 30:
        return None
    if deposit:
        test = sharpe_excess_test(strategy_returns, benchmark_returns)
    else:
        test = sharpe_diff_test(strategy_returns, benchmark_returns)
    return {"diff": finite_or_none(test["diff"]), "p_value": finite_or_none(test["p_value"])}


def period_boundary(cutoff: str | None, final: pd.DataFrame) -> str | None:
    """Final döneminin başladığı gün (YYYY-AA-GG): sabit sınır, yoksa kayan sınırdaki ilk final günü."""
    if cutoff:
        return pd.Timestamp(cutoff).date().isoformat()
    return final.index[0].date().isoformat() if not final.empty else None


def chosen_range(period_prices: pd.DataFrame, period: str, cutoff: str | None, final: pd.DataFrame,
                 start: date | None, end: date | None) -> tuple[pd.DataFrame, str | None]:
    """G-395: dönemin fiyatlarını kullanıcının seçtiği aralığa keser; dönem dışına taşan uç sınıra kırpılır.

    Ayrılmış (final) dönem sınırı değişmez: geliştirmede bitiş sınırdan sonraysa sınırın öncesine, finalde başlangıç
    sınırdan önceyse sınıra çekilir ve not döner. Aralıkta veri yoksa ValueError.
    """
    if start is not None and end is not None and start > end:
        raise ValueError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
    if start is None and end is None:
        return period_prices, None
    boundary = period_boundary(cutoff, final)
    note = None
    if boundary is not None:
        if period == "gelistirme" and end is not None and end >= date.fromisoformat(boundary):
            note = (f"Bitiş tarihi ayrılmış dönemin içindeydi; test {boundary} öncesinde bitti. "
                    "Sonrası için dönemi Final seç.")
        if period == "final" and start is not None and start < date.fromisoformat(boundary):
            note = f"Başlangıç tarihi ayrılmış dönemden önceydi; test {boundary} gününden başladı."
    selected = period_prices
    if start is not None:
        selected = selected[selected.index >= pd.Timestamp(start)]
    if end is not None:
        selected = selected[selected.index <= pd.Timestamp(end)]
    if selected.empty:
        raise ValueError("Seçilen tarih aralığında veri yok.")
    return selected, note


def moved_boundary_note(chosen: date | None, default: str | None, period: str) -> str | None:
    """G-395: sınır varsayılandan sonraya alınıp geliştirmede test edilirse saklanan veri kullanılmış olur: uyarı."""
    if chosen is None or default is None or period != "gelistirme":
        return None
    if chosen <= date.fromisoformat(pd.Timestamp(default).date().isoformat()):
        return None
    return (f"Final sınırı varsayılandan ({pd.Timestamp(default).date().isoformat()}) sonraya alındı: geliştirme dönemi "
            f"saklanan verinin {chosen.isoformat()} öncesine kadarki kısmını içeriyor. Bu veriye göre ayar yapmak "
            "aşırı uyum riskini artırır; sonucu ileride tutacak diye okuma.")


def today() -> date:
    """Bugünün tarihi (UTC). Testler değiştirebilsin diye ayrı fonksiyon."""
    return datetime.now(UTC).date()


def single_deflated_sharpe(results_db, history_id: int | None) -> dict:
    """Tek testin deflated Sharpe'ı ve hesaba giren deneme sayısı (`history.comparison` ile aynı hesap).

    Geçmişte aynı dönemde en az iki kayıt yoksa ya da kayıt yazılamadıysa None.
    """
    if history_id is None:
        return {"deflated_sharpe": None, "dsr_trials": None}
    try:
        row = results_history.comparison(str(results_db), [history_id])[0]
    except Exception:  # veritabanı okunamadı: sonuç yine gösterilir
        return {"deflated_sharpe": None, "dsr_trials": None}
    return {"deflated_sharpe": finite_or_none(row["deflated_sharpe"]), "dsr_trials": row["n_trials"]}


def clean_candles(df: pd.DataFrame) -> pd.DataFrame:
    """Grafiğin gördüğü mumlar: UTC zaman indeksi, sıralı, tekrarsız, OHLC'si dolu, boş hacim 0 (varsa `raw_close`).

    `/api/candles` ve göstergeler (`/api/indicator`) aynı mumları kullanır; böylece göstergenin her noktası bir
    mumun zamanına denk gelir (G-078).
    """
    prices = ["open", "high", "low", "close"]
    extra = ["raw_close"] if "raw_close" in df.columns else []  # düzeltilmemiş kapanış (11.12): f.raw_close
    extra += [c for c in df.columns if str(c).startswith("fin_")]  # finansal oranlar (G-284): fk() …
    data = df[prices + ["volume"] + extra].astype(float)
    index = pd.DatetimeIndex(data.index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    data.index = index
    data = data[~data.index.duplicated(keep="last")].sort_index()
    data = data.replace([float("inf"), float("-inf")], float("nan")).dropna(subset=prices)
    data["volume"] = data["volume"].fillna(0.0)
    return data


def unix_seconds(index) -> list[int]:
    """Zamanlar → UNIX saniyesi (UTC). Saat dilimi olmayan tarihler (günlük veri) UTC gece yarısı sayılır.

    Mumlar, göstergeler ve sermaye eğrileri aynı çeviriyi kullanır; böylece noktalar mumlarla hizalanır.
    """
    index = pd.DatetimeIndex(index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    # asi8 indeksin birimine bağlı (pandas 3'te ns olmayabilir); farkı saniyeye bölmek her birimde doğru.
    return [int(t) for t in (index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)]


def series_to_points(series: pd.Series) -> list[dict]:
    """Seri → [{time, value}] (boş değerler atlanır)."""
    return [{"time": t, "value": v} for t, v in zip(unix_seconds(series.index), map(finite_or_none, series))
            if v is not None]


def trade_to_json(row: dict) -> dict:
    """İşlem listesi satırı (G-070) → JSON: tarihler YYYY-AA-GG, gün tam sayı, boş değerler null."""
    out = {}
    for key, value in row.items():
        if isinstance(value, pd.Timestamp):
            out[key] = value.date().isoformat()
        elif isinstance(value, str):
            out[key] = value
        else:
            number = finite_or_none(value)
            out[key] = int(number) if key == "gun" and number is not None else number
    return out


def check_own_page(request: Request) -> None:
    """Kod çalıştıran istek sadece kendi sayfamızdan gelebilir; değilse 403 (KARARLAR 29.11).

    - Host adı 127.0.0.1 ya da localhost olmalı: başka bir ad bu bilgisayarı gösterse bile (DNS yeniden bağlama)
      kabul edilmez.
    - Origin varsa aynı bilgisayar ve aynı port (http) olmalı; "null" ya da başka site reddedilir. Origin
      yoksa (komut satırı) kabul edilir: tarayıcılar POST isteğinde Origin'i her zaman gönderir.
    """
    host, port = request.url.hostname, request.url.port
    if host not in OWN_HOSTS:
        raise HTTPException(403, "Bu istek sadece bu bilgisayardaki sayfadan kabul edilir.")
    origin = request.headers.get("origin")
    if origin is not None:
        allowed = {f"http://{name}" + (f":{port}" if port else "") for name in OWN_HOSTS}
        if origin not in allowed:
            raise HTTPException(403, "Kod çalıştıran istek sadece kendi sayfamızdan kabul edilir.")


def candles_to_json(df: pd.DataFrame) -> list[dict]:
    """OHLCV tablosunu grafiğin beklediği listeye çevirir: [{time, open, high, low, close, volume}].

    `time` UNIX saniyesidir (UTC). Saat dilimi olmayan tarihler (günlük veri) UTC gece yarısı sayılır.
    - Açılış, yüksek, düşük ya da kapanışı boş olan satırlar atlanır. Neden: NaN JSON'a yazılamaz;
      sunucu hata verirdi.
    - Boş hacim 0 olur.
    - Satırlar eskiden yeniye sıralanır; aynı zaman iki kez varsa sonuncusu kalır. Neden: grafik
      kütüphanesi sırasız ya da tekrar eden zamanda çizmeyi bırakır.
    """
    if df.empty:
        return []
    data = clean_candles(df)
    return [
        {"time": t, "open": o, "high": h, "low": low, "close": c, "volume": v}
        for t, o, h, low, c, v in zip(unix_seconds(data.index), data["open"], data["high"], data["low"],
                                      data["close"], data["volume"])
    ]


def create_app(source=None, store_root=None, hourly_source=None, financials_source=None,
               results_db=None, research_proposer=None, research_runner=None, forward_fetch=None, paper_clock=None,
               calendar_fetch=None, events_source=None, causal_ask=None, news_fetch=None,
               news_refresh=None, fundamentals_pit_source=None, causal_search=None, scan_ask=None) -> FastAPI:
    """Uygulamayı kurar.

    source: fiyat kaynağı (`load_prices` biçiminde); testler sahte kaynak verir, yoksa yfinance.
    store_root: veri deposu klasörü; yoksa `VELA_DEPO_DIR` ya da `.cache/depo`.
    hourly_source: saatlik fiyat kaynağı (`load_hourly` biçiminde); testlerde sahte kaynak verilir.
    financials_source: finansal tablo kaynağı (`get_financials` biçiminde); testlerde sahte kaynak verilir.
    results_db: deneme veritabanı (G-094); yoksa `VELA_SONUC_DB` ya da `results/sonuclar.sqlite`.
    research_proposer, research_runner: araştırmanın modeli ve kod çalıştırıcısı (G-099); testlerde sahte,
    yoksa Gemini ve ayrı süreç.
    forward_fetch: ileri test günlüğünü indiren fonksiyon (06.12); testlerde sahte, yoksa GitHub.
    paper_clock: kağıt işlem kaydının şimdiki anı (07.12); testlerde sabit, yoksa saat.
    events_source: temettü, bölünme ve bilanço kaynağı (`get_corporate_actions` biçiminde); testlerde sahte.
    calendar_fetch: ekonomik takvimi indiren fonksiyon (07.12); testlerde sahte, yoksa GitHub.
    causal_ask: nedensellik sekmesinin modeli (istem → metin işlevi döndüren fabrika; G-146); testlerde sahte, yoksa
    Gemini. causal_search: güncel durumun Google aramalı modeli (fabrika; G-421); testlerde sahte, yoksa Gemini.
    news_fetch: başlık akışı okuyucu; testlerde sahte, yoksa internet. news_refresh: "Başlıkları güncelle"
    (G-167: gizli arşiv + KAP/NSM); testlerde sahte, yoksa `news_sync.refresh`.
    fundamentals_pit_source: nokta-zamanlı finansal kaynak (G-285, `fundamentals_pit.load` biçiminde); testlerde sahte.
    scan_ask: Tarayıcı'da yazıdan formül çeviren model (G-650; fabrika); testlerde sahte, yoksa Gemini.
    """
    results_db = str(results_db or os.environ.get("VELA_SONUC_DB", DEFAULT_RESULTS_DB))
    app = FastAPI(title="Vela", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(AnswerLanguage)  # G-215: sayfa English ise Gemini de İngilizce cevaplar
    # G-185: beklenmeyen sunucu ve arayüz hataları bu bilgisayardaki hata kaydına (Ayarlar → Hata kaydı)
    error_log.install_hooks()
    error_log.register_error_log_routes(app, check_own_page=check_own_page)

    # Aynı sembol için aynı anda gelen istekler (ör. iki tıklama) birlikte indirmesin: sembol başına kilit.
    locks: dict[str, threading.Lock] = {}
    locks_guard = threading.Lock()

    def symbol_lock(symbol: str) -> threading.Lock:
        with locks_guard:
            return locks.setdefault(symbol, threading.Lock())

    # Nokta-zamanlı finansal kayıtlar Finansallar sekmesinin önbelleğiyle aynı yerde (G-285).
    fundamentals_cache = Path(store_root) / "finansallar" if store_root is not None else None

    def is_fresh(symbol: str) -> bool:
        path = store_path(symbol, "1d", root=store_root)
        return path.is_file() and time.time() - path.stat().st_mtime < REFRESH_AFTER.total_seconds()

    def is_hourly_fresh(symbol: str) -> bool:
        path = store_path(symbol, "1h", root=store_root)
        return path.is_file() and time.time() - path.stat().st_mtime < REFRESH_HOURLY_AFTER.total_seconds()

    # Ön indirmede (prefetch_daily) hata veren semboller: aynı isteğin döngüsü onları bir daha indirmeye
    # çalışmasın diye hata bir kez hatırlanır ve ilk okumada kullanılır (sonraki istek yeniden dener).
    prefetch_errors: dict[str, tuple[float, str]] = {}  # sembol → (an, hata); en fazla PREFETCH_ERROR_SECONDS
    prefetch_guard = threading.Lock()

    def download(symbol: str) -> str | None:
        """Sembolü indirip depoya yazar. Döner: hata mesajı ya da None."""
        with prefetch_guard:
            remembered = prefetch_errors.pop(symbol, None)
        if remembered is not None and time.monotonic() - remembered[0] < PREFETCH_ERROR_SECONDS:
            return remembered[1]
        end = (today() + timedelta(days=1)).isoformat()  # [start, end): bugün dahil
        result = update_store([symbol], HISTORY_START, end, source=source, root=store_root)
        return result["hatalar"].get(symbol)

    def read_or_download(symbol: str, timeframe: str, read: bool = True) -> tuple[pd.DataFrame | None, str | None]:
        """Depodaki mumlar ve varsa uyarı. Depoda yoksa indirir; eskiyse yeniler.

        `read=False`: sadece depo tazelenir, tablo kurulmaz (None döner). Tarama dosyayı kendi okur (G-670: her
        sembolde temizlik ve finansal oran hesabı boşuna yapılıyordu).

        Aynı sembolün indirmesi başka bir istekte sürüyorsa en fazla LOCK_WAIT_SECONDS beklenir: takılan bir
        indirme (gerçek veri denemesi, 06.12) bütün listeyi kilitlemesin. Süre dolunca kayıtlı veri varsa o
        gösterilir, yoksa 503.
        """
        lock = symbol_lock(symbol)
        if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
            hourly = timeframe in HOURLY_TIMEFRAMES
            if store_path(symbol, "1h" if hourly else "1d", root=store_root).is_file():
                busy = "Veri şu an başka bir istekte güncelleniyor; son kaydedilen veri gösteriliyor."
                if hourly:
                    return intraday.read_hourly(symbol, timeframe, root=store_root), busy
                return checked_daily(symbol, timeframe, busy) if read else (None, busy)
            raise HTTPException(503, f"{symbol} verisi şu an başka bir istekte indiriliyor; biraz sonra tekrar deneyin.")
        try:
            return _read_or_download_locked(symbol, timeframe, read)
        finally:
            lock.release()

    def prefetch_daily(symbols) -> None:
        """Eskimiş (ya da depoda olmayan) günlük verileri aynı anda indirir; sonra her sembol depodan okunur.

        Sonuç değişmez: okuma yine `read_or_download` ile yapılır, sadece bekleme kısalır. Hata veren sembolün
        hatası, aynı istekteki okumada kullanılmak üzere bir kez hatırlanır (iki kez indirilmez).
        """
        stale = []
        for symbol in dict.fromkeys(symbols):
            try:
                get_symbol(symbol)
            except KeyError:
                continue
            if not is_fresh(symbol):
                stale.append(symbol)
        if len(stale) < 2:
            return

        def fetch(symbol: str) -> None:
            lock = symbol_lock(symbol)
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                return  # başka istek indiriyor; döngü onu bekler
            try:
                if is_fresh(symbol):
                    return
                try:
                    error = download(symbol)
                except Exception as exc:  # beklenmeyen hata da sadece bu sembolü etkiler
                    error = str(exc)
                if error is not None:
                    with prefetch_guard:
                        prefetch_errors[symbol] = (time.monotonic(), error)
            finally:
                lock.release()

        with ThreadPoolExecutor(max_workers=min(PREFETCH_WORKERS, len(stale))) as pool:
            list(pool.map(fetch, stale))

    def read_clean_candles(symbol: str, timeframe: str) -> tuple[pd.DataFrame, str | None]:
        """Grafiğin gördüğü mumlar (göstergeler bunlarla hesaplanır, G-078) ve varsa uyarı."""
        df, warning = read_or_download(symbol, timeframe)
        return (clean_candles(df) if not df.empty else df), warning

    def read_in_currency(symbol: str, timeframe: str, currency: str | None) -> tuple[pd.DataFrame, str | None]:
        """Mumlar istenen para biriminde (G-340); `currency` boşsa sembolün kendi parası (eski davranış).

        Haftalık/aylık mumlar çevrilmiş günlüklerden kurulur; saatlikte bir önceki günün kuru (geleceğe bakmaz).
        Çevrilemeyen istekte 400.
        """
        if not currency:
            return read_or_download(symbol, timeframe)
        info = get_symbol(symbol)
        try:
            chart_currency.check_target(info, currency)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

        def read_fx(fx_symbol: str) -> pd.DataFrame:
            return clean_candles(read_or_download(fx_symbol, "1d")[0])

        try:
            if timeframe in DAILY_TIMEFRAMES and timeframe != "1d":
                daily, warning = read_or_download(symbol, "1d")
                converted, note = chart_currency.convert(clean_candles(daily) if not daily.empty else daily,
                                                         info, currency, read_fx)
                df = resample_prices(converted, timeframe) if not converted.empty else converted
            else:
                df, warning = read_or_download(symbol, timeframe)
                df, note = chart_currency.convert(clean_candles(df) if not df.empty else df, info, currency,
                                                  read_fx, intraday=timeframe in HOURLY_TIMEFRAMES)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return df, " · ".join(filter(None, [warning, note])) or None

    def _read_or_download_locked(symbol: str, timeframe: str, read: bool = True) -> tuple[pd.DataFrame | None, str | None]:
        """Kilit alınmışken: depodaki mumlar ve varsa uyarı."""
        warning = None
        if timeframe in HOURLY_TIMEFRAMES:
            if not is_hourly_fresh(symbol):
                error = None
                try:
                    result = intraday.update_hourly_store([symbol], source=hourly_source, root=store_root)
                    error = result.get("hatalar", {}).get(symbol)
                except Exception as exc:
                    error = str(exc)
                if error is not None:
                    if not store_path(symbol, "1h", root=store_root).is_file():
                        raise HTTPException(502, f"{symbol} için saatlik veri alınamadı: {error}")
                    warning = f"Veri güncellenemedi, son kaydedilen veri gösteriliyor ({error})"
            return intraday.read_hourly(symbol, timeframe, root=store_root), warning
        else:
            if not is_fresh(symbol):
                error = download(symbol)
                if error is not None:
                    if not store_path(symbol, "1d", root=store_root).is_file():
                        raise HTTPException(502, f"{symbol} için veri alınamadı: {error}")
                    warning = f"Veri güncellenemedi, son kaydedilen veri gösteriliyor ({error})"
            return checked_daily(symbol, timeframe, warning) if read else (None, warning)

    # Temizlenmiş günlük veri bellekte (08.12): sembol → (dosyanın değişme zamanı ve boyutu, tablo, notlar).
    # Dosya değişmedikçe Parquet yeniden okunmaz ve temizlik yeniden yapılmaz; en son kullanılan
    # DAILY_MEMORY_MAX sembol tutulur. Çağıran hep kopya alır.
    daily_memory: dict[str, tuple[tuple[int, int], pd.DataFrame, list[str]]] = {}
    daily_memory_guard = threading.Lock()

    def cleaned_daily(symbol: str) -> tuple[pd.DataFrame, list[str]]:
        """Depodaki günlük veri, temizlenmiş (`data.quality`) ve notlarıyla."""
        try:
            stat = store_path(symbol, "1d", root=store_root).stat()
            key = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            key = None  # dosya yok: read_prices kendi hatasını verir
        with daily_memory_guard:
            hit = daily_memory.get(symbol)
            if hit is not None and hit[0] == key:
                daily_memory[symbol] = daily_memory.pop(symbol)  # en son kullanılan sona
                return hit[1].copy(), list(hit[2])
        daily, notes = clean_prices(read_prices(symbol, timeframe="1d", root=store_root))
        if key is not None:
            with daily_memory_guard:
                daily_memory.pop(symbol, None)
                daily_memory[symbol] = (key, daily.copy(), list(notes))
                while len(daily_memory) > DAILY_MEMORY_MAX:
                    daily_memory.pop(next(iter(daily_memory)))
        return daily, notes

    def with_fundamentals(symbol: str, daily: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
        """Hisselerde nokta-zamanlı finansal oranlar (G-285, `fin_*` sütunları). İstekte fk() gibi bir ad geçtiyse
        (`fundamentals_pit.want`) veri indirilir ve kapsam notu döner; geçmediyse sadece önbellek eklenir."""
        try:
            info = get_symbol(symbol)
        except KeyError:
            info = {}
        return fundamentals_pit.attach(symbol, daily, info.get("asset_class") == "hisse", cache_dir=fundamentals_cache,
                                       source=fundamentals_pit_source, currency=info.get("currency"))

    def checked_daily(symbol: str, timeframe: str, warning: str | None) -> tuple[pd.DataFrame, str | None]:
        """Günlük veri temizlenir (`data.quality`); haftalık ve aylık mumlar temizlenmiş günlükten üretilir.

        Notlar uyarıya "Veri uyarısı:" diye eklenir ve `attrs["veri_uyarilari"]`da durur (toplu test sembolüyle gösterir).
        """
        daily, notes = cleaned_daily(symbol)
        daily, fin_note = with_fundamentals(symbol, daily)
        if fin_note:
            notes = [*notes, fin_note]
        data = daily if timeframe == "1d" else resample_prices(daily, timeframe)
        data.attrs["veri_uyarilari"] = notes
        if notes:
            warning = " ".join(filter(None, [warning, "Veri uyarısı: " + " ".join(notes)]))
        return data, warning

    @app.get("/api/surum")
    def version() -> dict:
        """Kurulu sürüm (06.12): ekranın altında gösterilir."""
        return installed_version()

    @app.get("/api/guncelleme")
    def update_check() -> dict:
        """Ayarlar → Hakkında (10.12): GitHub'da yeni Vela.exe sürümü var mı."""
        return version_module.update_status()

    @app.get("/api/symbols")
    def symbols() -> list[dict]:
        records = load_symbols().to_dict("records")
        return [{field: row[field] for field in SYMBOL_FIELDS} for row in records]

    @app.get("/api/explorer")
    def explorer() -> dict:
        """Sektör gezgini (G-380): ülke → endeks/sektör → şirket, sembol listesinden."""
        return explorer_tree()

    @app.get("/api/candles")
    def candles(symbol: str = Query(...), timeframe: str = Query("1d"), currency: str | None = Query(None)) -> dict:
        try:
            info = get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None
        if timeframe not in VALID_TIMEFRAMES:
            raise HTTPException(400, f"Bilinmeyen zaman dilimi: {timeframe!r}. Geçerli: {', '.join(VALID_TIMEFRAMES)}")
        df, warning = read_in_currency(symbol, timeframe, currency)  # G-340: TL / USD / EUR
        return {
            "symbol": symbol,
            "name": info["name"],
            "currency": info["currency"],
            "display_currency": currency or info["currency"],
            "timeframe": timeframe,
            "candles": candles_to_json(df),
            "warning": warning,
        }

    @app.get("/api/indicators")
    def indicators() -> list[dict]:
        """Kayıtlı göstergeleri ve tanımlarını döndürür (G-078)."""
        return [
            {
                "name": defn.name,
                "title": defn.title,
                "display": defn.display,
                "levels": list(defn.levels),
                "outputs": defn.outputs,
                "params": defn.param_specs,
            }
            for name in registry.names()
            for defn in [registry.get(name)]
        ] + custom_definitions()  # 06.12: kendi göstergeleri

    @app.get("/api/indicator")
    def indicator(  # async değil: indirme ve hesap sunucunun diğer isteklerini bekletmesin
        request: Request,
        symbol: str = Query(...),
        timeframe: str = Query("1d"),
        name: str = Query(...)
    ) -> dict:
        """Belirli bir sembol ve parametreler için gösterge değerlerini hesaplar (G-078)."""
        try:
            get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}")

        if timeframe not in VALID_TIMEFRAMES:
            raise HTTPException(400, f"Bilinmeyen zaman dilimi: {timeframe!r}. Geçerli: {', '.join(VALID_TIMEFRAMES)}")

        # 08.12 çoklu zaman dilimi: göstergeyi haftalık/aylık mumlarda hesaplayıp bu grafiğin mumlarına yaz.
        # Grafikten büyük olmayan kaynak yok sayılır (ör. haftalık grafikte "haftalık").
        source_timeframe = request.query_params.get("source_timeframe") or None
        currency = request.query_params.get("currency") or None  # G-340: gösterge çevrilmiş mumlardan

        def read_candles(sym: str, tf: str) -> tuple[pd.DataFrame, str | None]:
            df, warning = read_in_currency(sym, tf, currency)
            return (clean_candles(df) if not df.empty else df), warning
        if source_timeframe is not None and source_timeframe not in TIMEFRAME_NAMES:
            raise HTTPException(400, f"Bilinmeyen kaynak zaman dilimi: {source_timeframe!r}. Geçerli: 1w, 1mo")
        if source_timeframe is not None and not is_higher(source_timeframe, timeframe):
            source_timeframe = None

        if name.startswith("ozel:"):  # 06.12: kayıtlı kendi göstergesi (kod ayrı süreçte çalışır)
            if source_timeframe:
                raise HTTPException(400, "Kendi göstergelerinde başka zaman dilimi henüz seçilemiyor.")
            check_own_page(request)
            query = {k: v for k, v in request.query_params.items()
                     if k not in ("symbol", "timeframe", "name", "source_timeframe", "currency")}
            return custom_indicator_response(name, symbol, timeframe, query, read_candles=read_candles,
                                             unix_seconds=unix_seconds)

        try:
            defn = registry.get(name)
        except ValueError as e:
            raise HTTPException(400, str(e))

        # Parametrelerin query string'den ayıklanması ve tür dönüşümü
        params = {}
        query_dict = dict(request.query_params)
        fixed_params = {"symbol", "timeframe", "name", "source_timeframe", "currency"}

        for key, val in query_dict.items():
            if key in fixed_params:
                continue
            if key not in defn.param_specs:
                raise HTTPException(400, f"Bilinmeyen parametre: {key}")
            
            spec = defn.param_specs[key]
            try:
                if spec["type"] == "int":
                    params[key] = int(val)
                elif spec["type"] == "float":
                    params[key] = float(val)
                else:
                    params[key] = val
            except ValueError:
                raise HTTPException(400, f"{key} parametresi geçersiz bir sayı.")

        # 11.12 (G-231), G-601: endeks mumları sadece grafiğin diliminde
        if source_timeframe and name in ("goreli_guc", "endeks_fark", *SECTOR_INDICATORS):
            raise HTTPException(400, "Bu göstergede başka zaman dilimi henüz seçilemiyor.")

        # Verinin yüklenmesi ve hesaplama
        fundamentals_pit.want(name)  # G-285: finansal oran göstergesi istendiyse veri indirilir
        df, warning = read_candles(symbol, timeframe)  # grafiğin gördüğü mumlarla aynı (G-078, G-340)
        if timeframe in HOURLY_TIMEFRAMES and fundamentals_pit.mentions(name) and not df.empty:  # G-521: fk_yuzdelik
            df, _ = with_fundamentals(symbol, df)  # saatlik mumlar günlük depodan geçmez: oranlar burada eklenir
        try:
            if source_timeframe and timeframe == "1w":
                # Haftalık grafikte aylık değer günlük veriden kurulur (haftalık mumlar ay sınırını aşar),
                # sonra her haftanın son işlem gününe okunur.
                daily_df = read_candles(symbol, "1d")[0]
                result_df = higher_indicator(daily_df, source_timeframe, name, **params).reindex(df.index)
            elif source_timeframe:
                result_df = higher_indicator(df, source_timeframe, name, **params)
            else:
                # 11.12 (G-231): endekse göre göreli güç endeksin mumlarını aynı yoldan okur.
                df.attrs.update(symbol=symbol, timeframe=timeframe)
                # G-630: sektöre göre farkta diğer hisseler de grafiğin para biriminde (aynı pazar, aynı para)
                peer_loader = ((lambda ticker, tf: read_candles(ticker, tf)[0]) if name in SECTOR_INDICATORS
                               else (lambda ticker, tf: clean_candles(read_or_download(ticker, tf)[0])))
                with relative.use_loader(peer_loader):
                    result_df = registry.compute(name, df, **params)
        except ValueError as e:
            raise HTTPException(400, str(e))

        # Kullanılan parametrelerin (varsayılanlar dahil) toplanması
        final_params = {}
        for p_name, spec in defn.param_specs.items():
            final_params[p_name] = params.get(p_name, spec.get("default"))

        times = unix_seconds(result_df.index)

        # Çıktıların formatlanması (NaN değerlerin elenmesi)
        series = []
        for out in defn.outputs:
            pts = []
            if out in result_df.columns:
                vals = result_df[out].to_numpy(float)
                for t, v in zip(times, vals):
                    if math.isfinite(v):
                        pts.append({"time": t, "value": float(v)})
            series.append({"output": out, "points": pts})

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "name": name,
            "title": defn.title,
            "display": defn.display,
            "levels": list(defn.levels),
            "params": final_params,
            "source_timeframe": source_timeframe,
            "series": series,
            "warning": warning
        }

    @app.get("/api/financials")
    def financials(  # async değil: indirme sunucunun diğer isteklerini bekletmesin
        symbol: str = Query(...),
        period: str = Query("annual"),
        tum: bool = Query(False),
    ) -> dict:
        """Şirketin finansal tablolarını ve özet oranlarını döndürür (G-087). `tum`: bütün dönemler (G-287)."""
        try:
            get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None

        if period not in ("annual", "quarterly"):
            raise HTTPException(400, f"Geçersiz dönem: {period}. 'annual' veya 'quarterly' olmalıdır.")

        cache_dir = Path(store_root) / "finansallar" if store_root is not None else None
        try:
            return get_financials(
                symbol=symbol,
                period=period,
                source=financials_source,
                cache_dir=cache_dir,
                stale_ok=True,  # G-360: eski kayıt beklemeden gösterilir, arka planda yenilenir
                full_history=tum,
            )
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için finansal tablolar alınamadı: {exc}") from exc

    @app.get("/api/financials/peers")
    def financial_peers(  # async değil: şirketler sırayla indirilebilir
        symbol: str = Query(...),
        period: str = Query("annual"),
        extra: str = Query("", description="Virgülle ayrılmış, karşılaştırmaya elle eklenen semboller (en çok 5)"),
    ) -> dict:
        """Şirketi aynı pazar ve sektördeki hisselerle aynı oranlarda karşılaştırır (G-204)."""
        try:
            get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None
        if period not in ("annual", "quarterly"):
            raise HTTPException(400, f"Geçersiz dönem: {period}. 'annual' veya 'quarterly' olmalıdır.")
        cache_dir = Path(store_root) / "finansallar" if store_root is not None else None
        extras = [item.strip().upper() for item in extra.split(",") if item.strip()]
        try:
            return compare_financials(symbol, period=period, extra=extras, source=financials_source,
                                      cache_dir=cache_dir, stale_ok=True)
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için finansal tablolar alınamadı: {exc}") from exc

    @app.get("/api/events")
    def events(symbol: str = Query(...)) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        """Grafikteki olay işaretleri: temettü, bölünme ve bilanço tarihleri (07.12)."""
        try:
            get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None
        cache_dir = Path(store_root) / "olaylar" if store_root is not None else None
        try:
            return get_corporate_actions(symbol, source=events_source, cache_dir=cache_dir)
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için temettü ve bilanço tarihleri alınamadı: {exc}") from exc

    @app.get("/api/watchlists")
    def get_watchlists():
        """Hazır ve kullanıcı izleme listelerini döndürür (G-083)."""
        all_lists = watchlists.load_watchlists()
        return [
            {"name": name, "symbols": syms, "builtin": name in watchlists.BUILTIN}
            for name, syms in all_lists.items()
        ]

    @app.put("/api/watchlists/{name}")
    def put_watchlist(name: str, data: WatchlistUpdate):
        """Kullanıcı izleme listesini kaydeder veya günceller (G-083)."""
        try:
            watchlists.save_watchlist(name, data.symbols)
            return {"name": name, "symbols": data.symbols, "builtin": False}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/watchlists/{name}")
    def delete_watchlist(name: str):
        """Kullanıcı izleme listesini siler (G-083)."""
        if name in watchlists.BUILTIN:
            raise HTTPException(400, f"{name} hazır bir liste; silinemez.")

        # ui/watchlists.delete_watchlist olmayan listeyi sessizce geçer, ancak API 404 dönmeli.
        all_lists = watchlists.load_watchlists()
        if name not in all_lists:
            raise HTTPException(404, f"Liste bulunamadı: {name}")

        watchlists.delete_watchlist(name)
        return {"status": "ok"}

    def known_symbol(symbol: str) -> None:
        try:
            get_symbol(symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None

    def drawing_key(symbol: str, currency: str | None) -> str:
        """G-340: başka para biriminde gösterilen grafiğin çizimleri ayrı saklanır (fiyat seviyeleri farklı)."""
        known_symbol(symbol)
        if not currency or currency == get_symbol(symbol)["currency"]:  # kendi parası: aynı çizimler
            return symbol
        if currency not in chart_currency.CHART_CURRENCIES:
            raise HTTPException(400, f"Bilinmeyen para birimi: {currency!r}")
        return f"{symbol}@{currency}"

    @app.get("/api/drawings")
    def get_drawings(symbol: str = Query(...), currency: str | None = Query(None)) -> dict:
        """Sembolün grafikteki çizimleri (G-096)."""
        return {"symbol": symbol, "drawings": drawings.load_drawings(drawing_key(symbol, currency))}

    @app.put("/api/drawings")
    def put_drawings(request: Request, body: DrawingsUpdate, symbol: str = Query(...),
                     currency: str | None = Query(None)) -> dict:
        """Sembolün bütün çizimlerini kaydeder (G-096). Dosyaya yazan istek sadece kendi sayfamızdan."""
        check_own_page(request)
        key = drawing_key(symbol, currency)
        try:
            saved = drawings.save_drawings(key, body.drawings)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"symbol": symbol, "drawings": saved}

    @app.get("/api/strategy/periods")
    def strategy_periods(symbol: str = Query(...)) -> dict:
        """G-395: sembolün varsayılan geliştirme ve ayrılmış (final) dönemleri; Test ayarlarındaki not için."""
        known_symbol(symbol)
        df, _ = read_or_download(symbol, "1d")
        prices = clean_candles(df) if not df.empty else df
        if prices.empty:
            raise HTTPException(502, f"{symbol} için veri yok.")
        prices.index = prices.index.tz_localize(None)
        cutoff = holdout_start()
        development, final = split_holdout(prices, years=2, cutoff=cutoff)

        def span(part: pd.DataFrame) -> dict | None:
            return ({"start": part.index[0].date().isoformat(), "end": part.index[-1].date().isoformat()}
                    if not part.empty else None)

        return {"symbol": symbol, "development": span(development), "final": span(final),
                "cutoff": period_boundary(cutoff, final)}

    @app.post("/api/strategy/test")
    def strategy_test(request: Request, body: StrategyTest) -> dict:  # async değil: test sunucuyu bekletmesin
        """Python stratejisini seçili sembolün günlük verisinde test eder; her test bir deneme sayılır (G-094)."""
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        try:
            get_symbol(body.symbol)
        except KeyError:
            raise HTTPException(404, f"Bilinmeyen sembol: {body.symbol}") from None
        if body.timeframe != "1d":
            raise HTTPException(400, "Strateji testi şimdilik sadece günlük (1d) veride yapılır.")
        if body.period not in PERIODS:
            raise HTTPException(400, f"Bilinmeyen dönem: {body.period!r}; seçenekler: {', '.join(PERIODS)}.")

        fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        df, warning = read_or_download(body.symbol, "1d")
        prices = clean_candles(df) if not df.empty else df  # grafiğin gördüğü mumlar
        if prices.empty:
            raise HTTPException(502, f"{body.symbol} için veri yok.")
        prices.index = prices.index.tz_localize(None)  # günlük veri: saat dilimsiz tarih (çekirdekteki gibi)
        prices_all = prices

        # Sabit final sınırı (G-045, G-095). Geliştirmede kod final verisini hiç görmez; finalde pozisyonlar
        # bütün veriden hesaplanır (göstergeler ısınsın), sonra final günlerine kesilir.
        default_cutoff = holdout_start()
        cutoff = body.cutoff.isoformat() if body.cutoff else default_cutoff  # G-395: kullanıcı sınırı taşıyabilir
        development, final = split_holdout(prices, years=2, cutoff=cutoff)
        period_prices = development if body.period == "gelistirme" else final
        if period_prices.empty:
            raise HTTPException(400, f"{body.symbol} için {PERIOD_NAMES[body.period]} döneminde veri yok.")
        try:  # G-395: seçilen aralık; strateji yine dönemin bütün geçmişini görür (göstergeler ısınsın)
            period_prices, range_note = chosen_range(period_prices, body.period, cutoff, final, body.start, body.end)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        try:
            result = run_strategy_code(body.code, development if body.period == "gelistirme" else prices,
                                       params=body.params)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

        prices = period_prices
        try:  # G-111: ölçüm serileri (USD çevrimi, açılış fiyatı); strateji yukarıda yerel fiyatı gördü
            # USD ölçümünde dönem kurun ilk gününden başlar (strateji bütün veriyi gördü: göstergeler ısınır).
            prices, window_note = usd_window(prices, body.symbol, body.assumptions, read_daily)
            close, options, risk_free, notes = measured(prices, body.symbol, body.assumptions, read_daily)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        positions = result["positions"].loc[prices.index]
        if window_note:
            notes.insert(0, window_note)
        if range_note:
            notes.insert(0, range_note)
        default_final = default_cutoff or (body.cutoff and period_boundary(None, split_holdout(prices_all, years=2)[1]))
        boundary_note = moved_boundary_note(body.cutoff, default_final, body.period)
        if boundary_note:
            notes.insert(0, boundary_note)
        # 07.12: piyasaya göre koşullar (seçiliyse): BIST hissesinde açığa satış yok, maliyet piyasanın profili.
        # Açığa satış kısıtı risk kurallarından önce: önce izin verilen yön, sonra boyut.
        positions, short_note = allowed_positions(positions, body.symbol, body.assumptions)
        # G-310: hacme göre kayma bütün yerel geçmişten (dönemin ilk günleri de geçmişi görsün; her gün sadece öncesi)
        cost_bps = effective_cost(body.symbol, body.cost_bps, body.assumptions,
                                  development if body.period == "gelistirme" else prices_all, read_daily)
        notes += [text for text in (cost_note([body.symbol], body.assumptions, {body.symbol: cost_bps}), short_note)
                  if text]
        # Risk kuralları (engine/risk.py): zarar kes ve boyut stratejinin gördüğü yerel mumlarla (ATR ısınsın).
        raw_positions = positions
        positions, risk_info = sized_positions(development if body.period == "gelistirme" else prices_all,
                                               positions, body.risk)
        # G-169: tavan/taban (seçiliyse) risk kurallarından sonra: zarar kes satışı da tabanda dolmaz.
        local_prices = development if body.period == "gelistirme" else prices_all
        positions, limit_note = limited_positions(positions, local_prices, body.symbol, body.assumptions)
        raw_positions = limited_positions(raw_positions, local_prices, body.symbol, body.assumptions)[0]
        if limit_note:
            notes.append(limit_note)

        def backtest_equity(series: pd.Series) -> pd.Series:
            # G-122: nakit faizi seçiliyse boştaki para faiz kazanır (options) ve Sharpe faize göre ölçülür.
            return run_backtest(close, series, cost_bps=cost_bps, **options)["equity"]

        positions, equity, halted = limit_drawdown(positions, backtest_equity, body.risk)
        if halted:  # G-169: durdurma satışı da tabanda kilitli günde olmaz; ertesi güne kalır
            relimited, _ = limited_positions(positions, local_prices, body.symbol, body.assumptions)
            if not relimited.equals(positions):
                positions, equity = relimited, backtest_equity(relimited)
        notes += risk_notes(body.risk, risk_info, halted)
        # G-341: karşılaştırma al-tut, piyasanın endeksi ya da mevduat faizi (seçime göre).
        benchmark, benchmark_label, benchmark_note = benchmark_equity(close, body.symbol, body.assumptions, body.benchmark,
                                                                      cost_bps, options, read_daily)
        if benchmark_note:
            notes.append(benchmark_note)
        metrics = {**equity_metrics(equity, risk_free), "trades": trade_count(positions),
                   "hit_rate": hit_rate(close, positions)}
        deposit = benchmark_label == CASH_LABEL
        bench = equity_metrics(benchmark, risk_free)
        if deposit:  # risksiz getirinin kendi faizine göre Sharpe'ı 0 (ham hâli neredeyse sıfır oynaklıkla 15–20 çıkar)
            bench["sharpe"] = 0.0
        trades = trade_list(prices, positions)

        log_trial(results_db, {
            "ticker": body.symbol, "strategy": f"python:{result['name']}", "params": result["params"],
            "start": prices.index[0].date().isoformat(), "end": prices.index[-1].date().isoformat(),
            "period": body.period, "source": "ekran",
        })
        # G-118: reel getiri, ölçüm para biriminin enflasyonuyla (USD ölçümünde ABD TÜFE, yoksa varlığın parası).
        real, real_note = real_summary(equity, benchmark, measure_currency(body.symbol, body.assumptions))
        if real_note:
            notes.append(real_note)
        clean_metrics = {key: (int(value) if key == "trades" else finite_or_none(value)) for key, value in metrics.items()}
        clean_benchmark = {key: finite_or_none(bench[key]) for key in ("total_return", "sharpe", "max_drawdown")}
        without = None
        if body.risk.active:  # karşılaştırma: aynı test risk kuralları olmadan
            plain = equity_metrics(backtest_equity(raw_positions), risk_free)
            without = {key: finite_or_none(plain[key]) for key in ("total_return", "sharpe", "max_drawdown")}
        # G-122: reel getiri metriklerde de durur (geçmişe yazılır); hesaplanamadıysa None.
        clean_metrics["real_total_return"] = real["total_return"] if real else None
        clean_benchmark["real_total_return"] = real["benchmark_total_return"] if real else None
        stored = stored_assumptions(body.assumptions, body.risk)
        if benchmark_label != HOLD_LABEL:  # geçmişte neye karşı test edildiği (al-tut eski kayıtlar gibi yazılmaz)
            stored["benchmark_label"] = benchmark_label
        if body.cutoff:  # G-395: kullanıcının seçtiği final sınırı geçmişte görünsün
            stored["final_boundary"] = body.cutoff.isoformat()
        history_id = remember(  # G-117: sonuç geçmişe yazılır (ekrandan gidince kaybolmasın)
            results_db, kind="tek", strategy=result["name"], target=body.symbol, period=body.period,
            cost_bps=shown_cost(cost_bps), assumptions=stored,
            params=result["params"], metrics=clean_metrics, benchmark=clean_benchmark, start=prices.index[0].date().isoformat(),
            end=prices.index[-1].date().isoformat(), code=body.code, equity=equity, risk_free=risk_free)
        return {
            "name": result["name"],
            "params": result["params"],
            "direction": result["direction"],
            "warning": warning,
            "metrics": clean_metrics,
            "benchmark": clean_benchmark,
            "benchmark_label": benchmark_label,  # G-341: "Al-tut", endeksin adı ya da "Mevduat (politika faizi)"
            "equity": series_to_points(equity),
            "benchmark_equity": series_to_points(benchmark),
            "trades": [trade_to_json(row) for row in trades.to_dict("records")],
            "lookahead": [pd.Timestamp(day).date().isoformat() for day in result["lookahead"]],
            "trials": count_trials(results_db, body.period, source="ekran"),
            "period": body.period,
            "cutoff": period_boundary(cutoff, final),
            "range": {"start": body.start.isoformat() if body.start else None,  # G-395: kullanıcının seçtiği aralık
                      "end": body.end.isoformat() if body.end else None},
            "sharpe_test": sharpe_summary(equity, benchmark, deposit),
            "assumptions": body.assumptions.model_dump(),
            "cost_bps": shown_cost(cost_bps),  # kullanılan maliyet (hacme göreyse dönemin ortalaması); (piyasaya göre seçiliyse profilin değeri)
            "notes": notes,
            "history_id": history_id,
            # Güvenilirlik denetimi 3 (07.12): karşılaştırma sayfasındaki deflated Sharpe, tek test için.
            **single_deflated_sharpe(results_db, history_id),
            "real": real,
            "risk": risk_summary(body.risk, risk_info, halted, without),
            # 07.12: piyasa rejimine göre sonuç (yükseliş / düşüş / yatay; yerel kapanışlardan, geleceğe bakmadan).
            "regimes": strategy_regimes(prices_all["close"], equity, benchmark, positions),
            # G-137: Monte Carlo (işlem sırası karıştırma ve yeniden örnekleme; sabit tohum).
            "monte_carlo": monte_carlo(equity, positions),
        }

    def read_daily(symbol: str) -> pd.DataFrame:
        """Araştırma için günlük mumlar: grafiğin gördüğü mumlar, saat dilimsiz tarih (G-099)."""
        df, _ = read_or_download(symbol, "1d")
        prices = clean_candles(df) if not df.empty else df
        if not prices.empty:
            prices.index = prices.index.tz_localize(None)
        prices.attrs["veri_uyarilari"] = list(df.attrs.get("veri_uyarilari", []))
        return prices

    register_research_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                             proposer_factory=research_proposer, runner=research_runner)
    register_scan_routes(app, refresh_daily=lambda symbol: read_or_download(symbol, "1d", read=False),
                         store_root=store_root,
                         enrich=with_fundamentals,
                         prefetch=prefetch_daily,
                         index_loader=lambda ticker, tf: clean_candles(read_or_download(ticker, tf)[0]),
                         ask_factory=scan_ask)
    register_strategy_routes(app, check_own_page=check_own_page)
    register_compare_routes(app, check_own_page=check_own_page,  # 07.12: tek sembolde strateji karşılaştırması
                            run_single=lambda request, payload: strategy_test(request, StrategyTest(**payload)))
    register_batch_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                          runner=research_runner, prefetch=prefetch_daily)
    register_sweep_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page)
    register_portfolio_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                              runner=research_runner, prefetch=prefetch_daily)  # 07.12: portföy testi ve korelasyon
    register_factor_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                           prefetch=prefetch_daily)  # G-390: finansal orana göre sıralanan hisse portföyü
    register_history_routes(app, results_db=results_db, check_own_page=check_own_page)
    register_quote_routes(app, read_daily=read_daily, prefetch=prefetch_daily)
    register_market_routes(app, read_daily=read_daily, prefetch=prefetch_daily)  # 06.12: piyasa özeti
    register_forward_routes(app, fetch=forward_fetch)  # 06.12: ileri test günlüğü
    register_paper_routes(app, read_daily=read_daily, check_own_page=check_own_page,  # 07.12: kağıt işlem
                          runner=research_runner, clock=paper_clock)
    register_calendar_routes(app, fetch=calendar_fetch)  # 07.12: Haberler → ekonomik takvim
    register_regime_routes(app, read_daily=read_daily)  # 07.12: piyasa rejimi bölgeleri
    register_builder_routes(app)  # G-129: hazır stratejiler, kural kurucu
    register_guide_routes(app, check_own_page=check_own_page)  # G-275: rehber görüldü bilgisi dosyada
    register_ui_settings_routes(app, check_own_page=check_own_page)  # G-276: vela.* ayarları dosyada da
    register_alarm_routes(app, read_daily=read_daily, check_own_page=check_own_page,  # 06.12: alarmlar
                          prefetch=prefetch_daily)
    register_custom_indicator_routes(app, check_own_page=check_own_page, read_candles=read_clean_candles,
                                     valid_timeframes=VALID_TIMEFRAMES)  # 06.12: kendi göstergeleri
    register_status_routes(app, read_daily=read_daily, check_own_page=check_own_page,  # G-130: bugünkü durum
                           runner=research_runner, prefetch=prefetch_daily)
    def refresh_daily_error(symbol: str) -> str | None:
        """Veri sağlığı için (G-136): sembolü kilitle günceller; döner: indirme hatası ya da None."""
        try:
            _, warning = read_or_download(symbol, "1d", read=False)
        except HTTPException as exc:
            return str(exc.detail)
        return warning if warning and warning.startswith("Veri güncellenemedi") else None

    register_health_routes(app, store_root=store_root, clock=lambda: today(),  # G-136: veri sağlığı
                           prefetch=prefetch_daily, refresh_one=refresh_daily_error)

    def force_download(symbol: str) -> str | None:
        """Ayarlar → Veri → Şimdi güncelle (10.12): taze olsa da indirir; aynı sembolün başka indirmesini bekler."""
        lock = symbol_lock(symbol)
        if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
            return "Başka bir istek bu sembolü indiriyor; atlandı."
        try:
            forget_latest_day(symbol)  # yoksa aynı gün önbellek yeterli sayılır, kaynağa gidilmez
            return download(symbol)
        finally:
            lock.release()

    register_data_refresh_routes(app, store_root=store_root, refresh_one=force_download,
                                 check_own_page=check_own_page)
    register_backup_routes(app, check_own_page=check_own_page, results_db=results_db)  # G-186: Ayarlar → Yedekleme
    # G-146: Strateji atölyesi → Nedensellik (tablo bu bilgisayarda kurulur)
    causal_work = default_workspace(read_daily=read_daily, prefetch=prefetch_daily)
    register_causal_routes(app, work=causal_work,
                           check_own_page=check_own_page, ask_factory=causal_ask, news_fetch=news_fetch,
                           news_refresh=news_refresh, search_factory=causal_search)
    register_scorecard_routes(app, chain_rows=workspace_chain_rows(causal_work))  # G-171: ileri test karnesi
    # 11.12: Haberler → Başlıklar ve grafikte şirket bildirimi işaretleri (aynı başlık arşivi)
    register_news_routes(app, check_own_page=check_own_page, news_fetch=news_fetch, news_refresh=news_refresh)

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    return app
