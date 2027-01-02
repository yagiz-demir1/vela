"""Web uygulamasının arka ucu (G-074, G-078, G-082, G-087, G-083).

Yeni arayüz (tarayıcıda çalışan sayfa, `static/`) veriyi buradan JSON olarak alır:
- `GET /api/symbols`: sembol listesi (`veri/semboller.csv`).
- `GET /api/candles?symbol=…&timeframe=…[&currency=TRY|USD|EUR]`: depodaki mumlar (G-340: istenen para biriminde). Sembol depoda yoksa önce indirilir; depodaki
  veri eskiyse yenilenir (günlük 6 saat, saatlik 1 saat eskiyse; yenileme başarısız olursa eski veri uyarıyla verilir).
- `GET /api/indicators`, `GET /api/indicator`: göstergeler ve hesaplanmış değerleri (`indicator_api.py`).
- `GET /api/financials`, `/api/financials/peers`, `/api/events`: finansal tablolar, sektör karşılaştırması, grafikteki
  temettü/bölünme/bilanço işaretleri (`company_api.py`).
- `GET /api/explorer`: sektör gezgini; ülkeler, endeksler, sektörler ve şirketler (G-380, `index_api.py`).
- `GET /api/heatmap`: ısı haritası; hisselerin dönem değişimi ve piyasa değeri (G-1110).
- `/api/baskets...`: Uzun Vade sepetleri (`baskets_api.py`, G-2310).
- `/api/holdings`, `/api/trades...`: Uzun Vade → Takip, elle yazılan gerçek alımlar (`holdings_api.py`, G-2321).
- `/api/watchlists...`, `/api/drawings`: izleme listeleri ve grafikteki çizimler (`chart_data_api.py`).
- `/api/research/...`: yapay zeka araştırması (G-099, `research_api.py`).
- `GET /api/scan`: formül koşuluyla evren taraması (G-101, `scan_api.py`).
- `/api/strategies...`: kayıtlı Python stratejileri (G-103, `strategies_api.py`).
- `POST /api/strategy/batch`: Python stratejisini bir listenin bütün sembollerinde test eder (G-108, `batch_api.py`).
- `POST /api/strategy/compare`: birkaç strateji ve al-tut seçili sembolde yan yana (07.12, `compare_api.py`).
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
- `POST /api/strategy/test`, `GET /api/strategy/periods`: ekranda yazılan Python stratejisinin testi (G-094,
  `strategy_test_api.py`). Kod çalıştıran istek sadece kendi sayfamızdan kabul edilir (`check_own_page`).
- `POST /mcp`, `/api/yapay-zeka-baglantisi`: yapay zekâ bağlantısı (G-1550, `vela/ai_link`); varsayılan kapalı.
- `GET /`: ön yüz.

Çekirdek (veri, göstergeler, motor) burada tekrar yazılmaz; sadece çağrılır.
"""

import mimetypes
import os
import math
import threading
import time
from functools import partial
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import vela.data.chart_currency as chart_currency
import vela.data.fundamentals_pit as fundamentals_pit
import vela.data.intraday as intraday
import vela.indicators.builtin  # noqa: F401  (yerleşik göstergeler kayıt sistemine eklenir)
from vela.indicators.coverage import roll_short_note
from vela import site_mode
from vela.ai_link import server as ai_link
from vela.data.corporate_actions import get_corporate_actions
from vela.data.history import DEFAULT_START, EARLY_MISSING, EARLY_STARTS, EarlyYears, history_start, lacks_early_years
from vela.data.loader import forget_latest_day, needs_final_close
from vela.data.quality import clean_prices
from vela.data.store import read_prices, resample_prices, store_path, update_store
from vela.data.symbols import get_symbol, is_delisted, load_symbols
from vela.data.turn import acquire_patiently, in_turn, taking_turns
from vela.data.user_file import FileBusy
from vela.data import closing, yahoo_errors
from vela.data.yahoo_errors import failure_text
from vela.indicators.fundamental_ratios import with_daily_percentiles
from vela.web import error_log
from vela.web import version as version_module
from vela.web.alarms_api import register_alarm_routes
from vela.web.backup import register_backup_routes
from vela.web.batch_api import register_batch_routes
from vela.web.builder_api import register_builder_routes
from vela.web.calendar_api import register_calendar_routes
# 13.12 (G-711): mum yardımcıları ayrı modülde; testler ve eski çağıranlar için buradan da verilir.
from vela.web.candles import (DAILY_TIMEFRAMES, HOURLY_TIMEFRAMES, VALID_TIMEFRAMES,  # noqa: F401
                              candles_to_json, check_timeframe, clean_candles, known_symbol, series_to_points,
                              unix_seconds)
from vela.web.causality_api import register_causality_routes
from vela.web.chart_data_api import register_chart_data_routes
from vela.web.company_api import register_company_routes
from vela.web.compare_api import register_compare_routes
from vela.web.custom_indicators_api import register_custom_indicator_routes
from vela.web.data_refresh_api import register_data_refresh_routes
from vela.web.factor_api import register_factor_routes
from vela.web.score_api import register_score_routes
from vela.web.forward_api import register_forward_routes
from vela.web.account_api import register_account_routes
from vela.web.guide_api import register_guide_routes
from vela.web.health_api import register_health_routes
from vela.web.forecasts_api import register_forecast_routes
from vela.web.heatmap_api import register_heatmap_routes
from vela.web.exam_api import register_exam_routes
from vela.web.history_api import register_history_routes
from vela.web.holdings_api import register_holdings_routes
from vela.web.index_api import register_index_routes
from vela.web.indicator_api import register_indicator_routes
from vela.web.market_api import country_of, register_market_routes
from vela.web.news_api import register_news_routes
from vela.web.news_candidates_api import register_news_candidate_routes
from vela.web.news_sources_api import register_news_source_routes
from vela.web.paper_api import register_paper_routes
from vela.web.portfolio_api import register_portfolio_routes
from vela.web.questions_api import register_question_routes
from vela.web.quotes_api import register_quote_routes
from vela.web.research_api import register_research_routes
from vela.web.scan_api import register_scan_routes
from vela.web.scorecard_api import register_scorecard_routes
from vela.web.strategies_api import register_strategy_routes
from vela.web.strategy_support import register_support_routes
from vela.web.strategy_test_api import StrategyTest, register_strategy_test_routes
from vela.web.ui_settings_api import register_ui_settings_routes
from vela.web.world_events_api import register_world_event_routes
from vela import VERSION_NAME
from vela.web.version import installed_version

STATIC_DIR = Path(__file__).resolve().parent / "static"

# Depodaki veri bundan eskiyse istenince yenilenir (önbellek sadece eksik günleri indirir).
# Not: gün içinde açılan mum, o günün ilk indirmesindeki hâliyle kalır; ertesi günkü yenilemede düzelir.
FX_ERROR_SECONDS = 30  # indirilemeyen kur bu kadar süre yeniden denenmez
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

# Kod çalıştıran istekleri kabul eden adlar (sadece bu bilgisayar; KARARLAR 29.11). Site kipinde bunların yerine
# sadece sitenin adresi geçer (`vela.site_mode`).
OWN_HOSTS = ("127.0.0.1", "localhost")
# Deneme kaydı (aşırı uyum koruması, G-039): ekrandan yapılan her strateji testi bir deneme.
DEFAULT_RESULTS_DB = "results/sonuclar.sqlite"

# Windows'ta kayıt defteri .js dosyalarını "text/plain" yapabiliyor; tarayıcı o zaman JavaScript
# modüllerini yüklemez ve sayfa boş kalır. Türü burada sabitliyoruz.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")


def today() -> date:
    """Bugünün tarihi (UTC). Testler değiştirebilsin diye ayrı fonksiyon."""
    return datetime.now(UTC).date()


def _catalog_currency(symbol: str) -> str | None:
    try:
        return get_symbol(symbol).get("currency")
    except KeyError:
        return None


def _with_hourly_ratios(read_stored: Callable[..., tuple], with_fundamentals: Callable) -> Callable[..., tuple]:
    """`read_stored`, istenen finansal oranları saatlik mumlara da ekleyerek (G-2265). Ham kapanış ve dönem sonu fiyatı günlük
    tablodadır; o önce tazelenir, çünkü saatlik mumlar okunurken onun düzeltmesine getirilir."""
    def read_or_download(symbol: str, timeframe: str, read: bool = True) -> tuple[pd.DataFrame | None, str | None]:
        if timeframe not in HOURLY_TIMEFRAMES or not fundamentals_pit.wanted():
            return read_stored(symbol, timeframe, read)
        try:
            daily, daily_warning = read_stored(symbol, "1d")
        except HTTPException as exc:
            daily, daily_warning = None, str(exc.detail)  # günlük veri yok: fiyat istemeyen oranlar (marjlar) yine hesaplanır
        hourly, warning = read_stored(symbol, timeframe)
        if hourly.empty:
            return hourly, warning
        if daily is not None and not intraday.same_scale(hourly, daily, get_symbol(symbol)):
            daily = None  # bölünmeden eski günlük dosya: F/K 10 kat yanlış çıkardı, boş kalsın
        table, note = with_fundamentals(symbol, hourly if daily is None else daily, hourly)
        if daily is not None:
            table = with_daily_percentiles(table, daily)
        notes = [warning, daily_warning, note if daily is None else None]  # günlük tablonun notu kapsamı zaten yazar
        return table, " ".join(dict.fromkeys(filter(None, notes))) or None
    return read_or_download


def _fx_readers(read_or_download: Callable[[str, str], tuple], stored_daily: Callable[[str], tuple]) -> tuple:
    """Kur mumlarını okuyan işlevler (G-1242), okunamazsa ValueError: (gerekirse indiren, oranlar için).

    Oranlar için olan, oran istenmediyse (`fundamentals_pit.wanted`) depodaki kuru yenilemeden okur: düz grafik kuru beklemez.
    İndirilemeyen kur `FX_ERROR_SECONDS` boyunca yeniden denenmez: listedeki her yabancı şirket aynı kuru ister."""
    failed: dict[str, tuple[float, str]] = {}

    def read_fx(fx_symbol: str) -> pd.DataFrame:
        try:
            return clean_candles(read_or_download(fx_symbol, "1d")[0])
        except HTTPException as exc:
            failed[fx_symbol] = (time.monotonic(), f"{fx_symbol} okunamadı: {exc.detail}")
            raise ValueError(failed[fx_symbol][1]) from exc

    def ratio_fx(fx_symbol: str) -> pd.DataFrame:
        if not fundamentals_pit.wanted():
            try:
                return clean_candles(stored_daily(fx_symbol)[0])
            except (OSError, ValueError, KeyError):
                pass  # depoda hiç yok: bir kez indirilir
        when, text = failed.get(fx_symbol, (-math.inf, ""))
        if time.monotonic() - when < FX_ERROR_SECONDS:
            raise ValueError(text)
        return read_fx(fx_symbol)
    return read_fx, ratio_fx


def check_own_page(request: Request) -> None:
    """Kod çalıştıran istek sadece kendi sayfamızdan gelebilir; değilse 403 (KARARLAR 29.11).

    - Host adı 127.0.0.1 ya da localhost olmalı: başka bir ad bu bilgisayarı gösterse bile (DNS yeniden bağlama)
      kabul edilmez.
    - Origin varsa aynı bilgisayar ve aynı port (http) olmalı; "null" ya da başka site reddedilir. Origin
      yoksa (komut satırı) kabul edilir: tarayıcılar POST isteğinde Origin'i her zaman gönderir.
    - Site kipinde (G-1300) bilgisayarın adları değil, sadece sitenin adresi kabul edilir.
    """
    site = site_mode.address()
    if site is not None:
        if not site_mode.is_own_page(site, request.headers.get("host"), request.headers.get("origin")):
            raise HTTPException(403, "Bu istek sadece sitenin kendi sayfasından kabul edilir.")
        return
    host, port = request.url.hostname, request.url.port
    if host not in OWN_HOSTS:
        raise HTTPException(403, "Bu istek sadece bu bilgisayardaki sayfadan kabul edilir.")
    origin = request.headers.get("origin")
    if origin is not None:
        allowed = {f"http://{name}" + (f":{port}" if port else "") for name in OWN_HOSTS}
        if origin not in allowed:
            raise HTTPException(403, "Kod çalıştıran istek sadece kendi sayfamızdan kabul edilir.")


ALWAYS_CHECK = {"Cache-Control": "no-cache"}


class CheckedStaticFiles(StaticFiles):
    """Sayfa dosyaları her açılışta sunucuya sorulur (değişmediyse 304). Başlık olmayınca pencere eski sürümün
    dosyalarını bir süre kendi önbelleğinden gösterebiliyordu (G-1271)."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(ALWAYS_CHECK)
        return response


def main_page() -> Response:
    if site_mode.address() is not None:
        return HTMLResponse(site_mode.site_page(STATIC_DIR / "index.html"), headers=ALWAYS_CHECK)
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html", headers=ALWAYS_CHECK)


def create_app(source=None, store_root=None, hourly_source=None, financials_source=None,
               results_db=None, research_runner=None, forward_fetch=None, paper_clock=None,
               calendar_fetch=None, events_source=None, news_fetch=None,
               news_refresh=None, fundamentals_pit_source=None,
               index_weights_fetch=None) -> FastAPI:
    """Uygulamayı kurar.

    source: fiyat kaynağı (`load_prices` biçiminde); testler sahte kaynak verir, yoksa yfinance.
    store_root: veri deposu klasörü; yoksa `VELA_DEPO_DIR` ya da `.cache/depo`.
    hourly_source: saatlik fiyat kaynağı (`load_hourly` biçiminde); testlerde sahte kaynak verilir.
    financials_source: finansal tablo kaynağı (`get_financials` biçiminde); testlerde sahte kaynak verilir.
    results_db: deneme veritabanı (G-094); yoksa `VELA_SONUC_DB` ya da `results/sonuclar.sqlite`.
    research_runner: strateji aramasının kod çalıştırıcısı (G-099); testlerde sahte, yoksa ayrı süreç.
    forward_fetch: ileri test günlüğünü indiren fonksiyon (06.12); testlerde sahte, yoksa GitHub.
    paper_clock: kağıt işlem kaydının şimdiki anı (07.12); testlerde sabit, yoksa saat.
    events_source: temettü, bölünme ve bilanço kaynağı (`get_corporate_actions` biçiminde); testlerde sahte.
    calendar_fetch: ekonomik takvimi indiren fonksiyon (07.12); testlerde sahte, yoksa GitHub.
    news_fetch: başlık akışı okuyucu; testlerde sahte, yoksa internet. news_refresh: "Başlıkları güncelle"
    (G-167: gizli arşiv + KAP/NSM); testlerde sahte, yoksa `news_sync.refresh`.
    fundamentals_pit_source: nokta-zamanlı finansal kaynak (G-285, `fundamentals_pit.load` biçiminde); testlerde sahte.
    index_weights_fetch: endeks ağırlığı indiricisi (G-1621).
    """
    results_db = str(results_db or os.environ.get("VELA_SONUC_DB", DEFAULT_RESULTS_DB))
    app = FastAPI(title="Vela", docs_url=None, redoc_url=None, openapi_url=None)
    # G-185: beklenmeyen sunucu ve arayüz hataları bu bilgisayardaki hata kaydına (Ayarlar → Hata kaydı)
    error_log.install_hooks()
    error_log.register_error_log_routes(app, check_own_page=check_own_page)
    site_mode.install(app)  # G-1300; en son eklenen ara katman en dıştadır: hata cevapları da içinden geçer

    @app.exception_handler(FileBusy)  # G-1063: kilitli dosyanın üzerine yazılmaz, sayfa nedenini gösterir
    def file_busy(request: Request, error: FileBusy) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    # Aynı sembol için aynı anda gelen istekler (ör. iki tıklama) birlikte indirmesin: sembol başına kilit.
    locks: dict[str, threading.Lock] = {}
    locks_guard = threading.Lock()

    def symbol_lock(symbol: str) -> threading.Lock:
        with locks_guard:
            return locks.setdefault(symbol, threading.Lock())

    # Nokta-zamanlı finansal kayıtlar Finansallar sekmesinin önbelleğiyle aynı yerde (G-285).
    fundamentals_cache = Path(store_root) / "finansallar" if store_root is not None else None

    early_years = EarlyYears(lambda symbol: cleaned_daily(symbol)[0])  # G-1035

    def is_fresh(symbol: str) -> bool:
        path = store_path(symbol, "1d", root=store_root)
        if not path.is_file() or time.time() - path.stat().st_mtime >= REFRESH_AFTER.total_seconds():
            return False
        # G-1061: gün içinde inen mum piyasa kapanınca yenilenir; G-1035: 2000 öncesi eksik dosya taze değildir
        return not needs_final_close(symbol) and not early_years.due(symbol)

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
        early_years.trying(symbol)
        result = update_store([symbol], history_start(symbol), end, source=source, root=store_root)
        if symbol in result["hatalar"] and symbol in EARLY_STARTS:  # G-1033: eski yıllar alınamadıysa 2000'den (paket yeter)
            result = update_store([symbol], DEFAULT_START, end, source=source, root=store_root)
        return result["hatalar"].get(symbol)

    def read_stored(symbol: str, timeframe: str, read: bool = True) -> tuple[pd.DataFrame | None, str | None]:
        """Depodaki mumlar ve varsa uyarı. Depoda yoksa indirir; eskiyse yeniler.

        `read=False`: sadece depo tazelenir, tablo kurulmaz (None döner). Tarama dosyayı kendi okur (G-670: her
        sembolde temizlik ve finansal oran hesabı boşuna yapılıyordu).

        Aynı sembolün indirmesi başka bir istekte sürüyorsa en fazla LOCK_WAIT_SECONDS beklenir: takılan bir
        indirme (gerçek veri denemesi, 06.12) bütün listeyi kilitlemesin. Süre dolunca kayıtlı veri varsa o
        gösterilir, yoksa 503.
        """
        lock = symbol_lock(symbol)
        if not acquire_patiently(lock, LOCK_WAIT_SECONDS):  # toplu okumada beklerken hesap sırası bırakılır (G-1082)
            hourly = timeframe in HOURLY_TIMEFRAMES
            if store_path(symbol, "1h" if hourly else "1d", root=store_root).is_file():
                busy = "Veri şu an başka bir istekte güncelleniyor; son kaydedilen veri gösteriliyor."
                if hourly:
                    return intraday.read_hourly(symbol, timeframe, store_root, cleaned_daily), busy
                return checked_daily(symbol, timeframe, busy) if read else (None, busy)
            raise HTTPException(503, f"{symbol} verisi şu an başka bir istekte indiriliyor; biraz sonra tekrar deneyin.")
        try:
            return _read_or_download_locked(symbol, timeframe, read)
        finally:
            lock.release()

    read_or_download = _with_hourly_ratios(read_stored, lambda *tables: with_fundamentals(*tables))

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
        limit_deadline = yahoo_errors.deadline()  # toplu testse işçiler de Yahoo sınırında bekler (G-915)

        def fetch(symbol: str) -> None:
            lock = symbol_lock(symbol)
            if closing.begun() or not acquire_patiently(lock, LOCK_WAIT_SECONDS):  # G-1393: program kapanıyor
                return  # başka istek indiriyor; döngü onu bekler
            try:
                if is_fresh(symbol):
                    return
                try:
                    with yahoo_errors.patient(until=limit_deadline):
                        error = download(symbol)
                except Exception as exc:  # beklenmeyen hata da sadece bu sembolü etkiler
                    error = str(exc)
                if error is not None:
                    with prefetch_guard:
                        prefetch_errors[symbol] = (time.monotonic(), error)
            finally:
                lock.release()

        with ThreadPoolExecutor(max_workers=min(PREFETCH_WORKERS, len(stale))) as pool:
            list(pool.map(taking_turns(fetch), stale))  # G-1082: Yahoo birlikte beklenir, inen veri sırayla işlenir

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
            return intraday.read_hourly(symbol, timeframe, store_root, cleaned_daily), warning
        else:
            if not is_fresh(symbol):
                error = download(symbol)
                if error is not None:
                    if not store_path(symbol, "1d", root=store_root).is_file():
                        raise HTTPException(502, failure_text(symbol, error))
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

    read_fx, ratio_fx = _fx_readers(read_or_download, cleaned_daily)

    def with_fundamentals(symbol: str, daily: pd.DataFrame, hourly: pd.DataFrame | None = None) -> tuple[pd.DataFrame, str | None]:
        """Hisselerde nokta-zamanlı finansal oranlar (G-285, `fin_*` sütunları). İstekte fk() gibi bir ad geçtiyse
        (`fundamentals_pit.want`) veri indirilir ve kapsam notu döner; geçmediyse önbellek eklenir. `hourly`: sütunlar ona yazılır."""
        try:
            info = get_symbol(symbol)
        except KeyError:
            info = {}
        return fundamentals_pit.attach(symbol, daily, info.get("asset_class") == "hisse", cache_dir=fundamentals_cache,
                                       source=fundamentals_pit_source, currency=info.get("currency"), read_fx=ratio_fx, hourly=hourly)

    def checked_daily(symbol: str, timeframe: str, warning: str | None) -> tuple[pd.DataFrame, str | None]:
        """Günlük veri temizlenir (`data.quality`); haftalık ve aylık mumlar temizlenmiş günlükten üretilir.

        Notlar uyarıya "Veri uyarısı:" diye eklenir ve `attrs["veri_uyarilari"]`da durur (toplu test sembolüyle gösterir).
        """
        daily, notes = cleaned_daily(symbol)
        if not daily.empty and lacks_early_years(symbol, daily.index[0]):
            notes = [*notes, EARLY_MISSING]  # G-1035: test sessizce 2000'den başlamasın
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
        """Kurulu sürüm (06.12): ekranın altında gösterilir. Site kipinde `kip: "web"`."""
        return {**installed_version(), "name": VERSION_NAME}

    @app.get("/api/guncelleme")
    def update_check() -> dict:
        """Ayarlar → Hakkında (10.12): GitHub'da yeni Vela.exe sürümü var mı. Site sunucuda güncellenir."""
        return version_module.update_status()

    @app.get("/api/symbols")
    def symbols() -> list[dict]:
        records = load_symbols().to_dict("records")
        rows = [{field: row[field] for field in SYMBOL_FIELDS} for row in records]
        for row, record in zip(rows, records):
            if country := country_of(record):  # G-1840: endeks ve tahvilin bayrağı
                row["country"] = country
            if is_delisted(record["symbol"]):
                row["delisted"] = True
        return rows

    @app.get("/api/candles")
    def candles(symbol: str = Query(...), timeframe: str = Query("1d"), currency: str | None = Query(None)) -> dict:
        info = known_symbol(symbol)
        check_timeframe(timeframe)
        df, warning = read_in_currency(symbol, timeframe, currency)  # G-340: TL / USD / EUR
        return {
            "symbol": symbol,
            "name": info["name"],
            "currency": info["currency"],
            "display_currency": currency or info["currency"],
            "timeframe": timeframe,
            "candles": candles_to_json(df),
            "warning": warning,
            "roll_note": roll_short_note(symbol),  # G-1520
        }

    register_indicator_routes(app, read_in_currency=read_in_currency, read_or_download=read_or_download, check_own_page=check_own_page)
    register_company_routes(app, store_root=store_root, financials_source=financials_source,
                            events_source=events_source, pit_source=fundamentals_pit_source,
                            read_daily=lambda symbol: read_or_download(symbol, "1d")[0], read_fx=read_fx)
    register_chart_data_routes(app, check_own_page=check_own_page)  # izleme listeleri ve çizimler

    def read_daily(symbol: str) -> pd.DataFrame:
        """Araştırma için günlük mumlar: grafiğin gördüğü mumlar, saat dilimsiz tarih (G-099)."""
        df, _ = read_or_download(symbol, "1d")
        prices = clean_candles(df) if not df.empty else df
        if not prices.empty:
            prices.index = prices.index.tz_localize(None)
        prices.attrs["veri_uyarilari"] = list(df.attrs.get("veri_uyarilari", []))
        return prices

    engine = register_research_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                                      runner=research_runner, prefetch=prefetch_daily,
                                      read_hours=lambda symbol, timeframe: clean_candles(read_or_download(symbol, timeframe)[0]))
    refresh_stored = partial(read_or_download, timeframe="1d", read=False)  # sadece depo tazelenir
    register_scan_routes(app, refresh_daily=refresh_stored,
                         store_root=store_root,
                         enrich=with_fundamentals,
                         prefetch=prefetch_daily,
                         index_loader=lambda ticker, tf: clean_candles(read_or_download(ticker, tf)[0]))
    strategy_test = register_strategy_test_routes(app, read_or_download=read_or_download, read_daily=read_daily,
                                                  results_db=results_db, check_own_page=check_own_page)
    register_strategy_routes(app, check_own_page=check_own_page)
    register_support_routes(app)
    register_compare_routes(app, check_own_page=check_own_page, results_db=results_db,  # 07.12: tek sembolde strateji karşılaştırması
                            run_single=lambda request, payload: strategy_test(request, StrategyTest(**payload)))
    batch_test = register_batch_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                                       runner=research_runner, prefetch=prefetch_daily)
    register_exam_routes(app, results_db=results_db, engine=engine, batch=batch_test, check_own_page=check_own_page)  # G-2020
    register_portfolio_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                              runner=research_runner, prefetch=prefetch_daily)  # 07.12: portföy testi ve korelasyon
    register_holdings_routes(app, read_daily=read_daily, check_own_page=check_own_page, prefetch=prefetch_daily,
                             events_of=lambda symbol: get_corporate_actions(
                                 symbol, source=events_source, cache_dir=Path(store_root) / "olaylar" if store_root is not None else None)["events"])
    register_factor_routes(app, read_daily=read_daily, results_db=results_db, check_own_page=check_own_page,
                           prefetch=prefetch_daily,
                           last_period=lambda symbol, day: fundamentals_pit.last_period(symbol, day, fundamentals_cache),
                           ratio_inputs=lambda symbol, frame, ratio: fundamentals_pit.ratio_inputs(  # G-871
                               symbol, frame, ratio, fundamentals_cache, _catalog_currency(symbol), read_fx))  # G-390: finansal orana göre sıralanan hisse portföyü
    register_score_routes(app, read_daily=read_daily, check_own_page=check_own_page,
                          prefetch=prefetch_daily)  # G-931: teknik temel puanlama
    register_history_routes(app, results_db=results_db, check_own_page=check_own_page)
    register_quote_routes(app, read_daily=read_daily, prefetch=prefetch_daily)
    register_market_routes(app, read_daily=read_daily, prefetch=prefetch_daily)  # 06.12: piyasa özeti
    register_world_event_routes(app, read_daily=read_daily, prefetch=prefetch_daily)  # G-1600: olayların piyasa etkisi
    register_news_candidate_routes(app, read_daily=read_daily, prefetch=prefetch_daily)  # G-1611: günün kısa haber listesi
    outcomes = register_causality_routes(app, read_daily=read_daily, prefetch=prefetch_daily, events_source=events_source,  # G-1615: Nedensellik
                                         store_root=store_root)
    outcomes["ask"] = register_question_routes(app, read_daily=read_daily, prefetch=prefetch_daily)  # G-1616: Soru sor
    register_forecast_routes(app, outcomes, check_own_page=check_own_page)  # G-2149: Nedensellik'in tahmin kaydı
    register_heatmap_routes(app, store_root=store_root, read_daily=read_daily, prefetch=prefetch_daily,  # G-1110: ısı haritası
                            refresh_daily=refresh_stored, read_record=lambda symbol: fundamentals_pit.on_hand(
                                symbol, fundamentals_cache, fundamentals_pit_source))
    register_index_routes(app, store_root=store_root, fetch=index_weights_fetch, refresh_daily=refresh_stored)  # G-1620: endeks
    register_forward_routes(app, fetch=forward_fetch)  # 06.12: ileri test günlüğü
    register_paper_routes(app, read_daily=read_daily, check_own_page=check_own_page,  # 07.12: kağıt işlem
                          runner=research_runner, clock=paper_clock)
    register_calendar_routes(app, fetch=calendar_fetch)  # 07.12: Haberler → ekonomik takvim
    register_builder_routes(app)  # G-129: hazır stratejiler, kural kurucu
    register_guide_routes(app, check_own_page=check_own_page)  # G-275: rehber görüldü bilgisi dosyada
    register_account_routes(app, check_own_page=check_own_page, results_db=results_db)  # G-942: Ayarlar → Hesap
    register_ui_settings_routes(app, check_own_page=check_own_page)  # G-276: vela.* ayarları dosyada da
    register_alarm_routes(app, read_daily=read_daily, check_own_page=check_own_page,  # 06.12: alarmlar
                          prefetch=prefetch_daily, today=lambda: today())
    register_custom_indicator_routes(app, check_own_page=check_own_page, read_candles=read_clean_candles,
                                     valid_timeframes=VALID_TIMEFRAMES)  # 06.12: kendi göstergeleri
    def refresh_daily_error(symbol: str) -> str | None:
        """Veri sağlığı için (G-136): sembolü kilitle günceller; döner: indirme hatası ya da None."""
        try:
            _, warning = read_or_download(symbol, "1d", read=False)
        except HTTPException as exc:
            return str(exc.detail)
        return warning if warning and warning.startswith("Veri güncellenemedi") else None

    register_health_routes(app, store_root=store_root, clock=lambda: today(),  # G-136: veri sağlığı
                           prefetch=prefetch_daily, refresh_one=refresh_daily_error)

    refresh_turn = threading.Lock()

    def force_download(symbol: str) -> str | None:
        """Ayarlar → Veri → Şimdi güncelle (10.12): taze olsa da indirir; aynı sembolün başka indirmesini bekler."""
        lock = symbol_lock(symbol)
        if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
            return "Başka bir istek bu sembolü indiriyor; atlandı."
        try:
            with in_turn(refresh_turn):  # G-1081: hesap sırayla, Yahoo beklemesi birlikte
                forget_latest_day(symbol)  # yoksa aynı gün önbellek yeterli sayılır, kaynağa gidilmez
                return download(symbol)
        finally:
            lock.release()

    register_data_refresh_routes(app, store_root=store_root, refresh_one=force_download,
                                 check_own_page=check_own_page)
    register_backup_routes(app, check_own_page=check_own_page, results_db=results_db)  # G-186: Ayarlar → Yedekleme
    register_scorecard_routes(app)  # G-171: ileri test karnesi
    # 11.12: Haberler → Başlıklar ve grafikte şirket bildirimi işaretleri (aynı başlık arşivi)
    register_news_routes(app, check_own_page=check_own_page, news_fetch=news_fetch, news_refresh=news_refresh)
    register_news_source_routes(app)  # G-1990: haber kaynaklarının durumu
    ai_link.install(app, check_own_page=check_own_page, own_hosts=OWN_HOSTS)  # G-1550: yapay zekâ bağlantısı (MCP)
    if STATIC_DIR.is_dir():
        app.mount("/static", CheckedStaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return main_page()

    return app
