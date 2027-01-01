"""Strateji araması API'si (G-099). `create_app` bu yolları bağlar.

- `GET /api/research/universes`: evren seçenekleri (izleme listeleri); `index`: listenin endeksi (yoksa None, G-805);
  `stocks`: liste hisselerden mi oluşuyor (bugünkü üyeler → iyimser sonuç uyarısı, G-806).
- `GET /api/research/asset-types`: varlık türüne göre sabit sepetler (endeksler, emtialar, vadeliler; G-806).
- `POST /api/research/params` `{code}`: koddaki sayı parametreleri (G-830; kod çalıştırılmaz).
- `POST /api/research/start`: araştırmayı arka planda başlatır (aynı anda bir tane); sadece kendi sayfamızdan.
  `source`: "kendi" (varsayılan, G-828: `code` alanındaki kullanıcı kodu tek aday olarak), "sablon" (G-809: hazır şablon
  taraması), "parametre" (G-829: `code`'un sayı parametreleri `ranges` aralıklarıyla; her kombinasyon bir aday, en çok
  `param_grid.MAX_COMBOS`) ya da "yapay" (G-1781: bağlı yapay zekânın yazdığı kodlar, `codes`). Velmast dil modeli çağırmaz.
  `timeframe`: koşulların hesaplandığı mum (G-1710: "1w"; G-1711: "1h", "2h", "4h", yalnız kripto).
- `GET /api/research/param-limits`: parametre aramanın sınırları ve süre tahmininin payları (G-906).
- `POST /api/research/param-steps` `{ranges}`: sınırlara sığan en küçük adımlar (G-904).
- `GET /api/research/active`: süren oturumun ilerlemesi ve kalan süresi; yoksa null (G-906).
- `GET /api/research/sessions`, `GET /api/research/{id}`: oturumlar ve özet (G-097); çok adaylı oturumda sonuçlar
  kısadır, tamı `GET /api/research/candidates/{id}` ile (G-906).
- `POST /api/research/{id}/stop`, `POST /api/research/candidates/{id}/final`: sadece kendi sayfamızdan.

Döngü sadece geliştirme verisini görür (sabit final sınırı; yoksa evrenin son tarihinden 2 yıl önce).
"""

import threading
from dataclasses import dataclass
from functools import partial
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.ui.watchlists as watchlists
from vela.data import fundamentals_pit, pack_sync, yahoo_errors
from vela.data.binance import is_crypto
from vela.data.history import (DEFAULT_START, EARLY_STARTS, LATE_DAYS, default_test_start, lacks_early_years, shared_history,
                               without_early_years)
from vela.data.membership import ESTIMATED_UNTIL, HISTORY_START, load_events
from vela.data.symbols import ADDED_INDEXES, NOT_STOCK_INDEX, load_symbols
from vela.engine.sessions import TIMINGS
from vela.research import bars, param_grid, store
from vela.research.chance import chances, family_size, use_old_cash
from vela.research.own_code import AiIdeasProposer, ExamProposer, OwnCodeProposer, checked_code, checked_ideas
from vela.research.param_grid import ParamGridProposer, code_params, describe, grid_codes, oner_adim
from vela.research.param_map import average_settings, mark_few_trades, param_map
from vela.research.template_scan import TemplateProposer
from vela.research.session import final_test, run_session, session_summary
from vela.research.evaluate import evaluate_candidate, weekly_points
from vela.results import validity
from vela.strategies.sandbox import run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.validation.holdout import holdout_start
from vela.web.assumptions import Assumptions, measure_currency, native_currency, symbol_currency, usd_window
from vela.web.benchmarks import LIST_INDEX
from vela.web.history_api import ORIGIN_PATTERN
from vela.web.portfolio_measure import evaluate_universe, portfolio_cash
from vela.web.universe import LIMIT_WAIT_SECONDS, final_boundary, member_notes, session_universe, universe
from vela.web.version import made_with

ABANDONED_AFTER = timedelta(minutes=15)  # G-906: bu süredir ilerlemeyen ve burada çalışmayan oturum yarım kalmıştır
MAX_PICKED = 50  # G-570: elle seçilen en fazla sembol
MAX_IDEAS = 40  # G-1781: bağlı yapay zekânın tek aramada gönderebildiği strateji (eski deneme sayısı varsayılanı)
# G-806 (Yağız 18.12): varlık türüne göre sabit sepet. Bugünkü endeks üyeleri geçmişe taşınınca sonradan yükselen
# şirketler (ör. NVDA) baştan sepette olur; bu sepetler sabittir, o yanılgı yoktur. Her biri (anahtar, ad, seçici).
# Endeks sepetine girmeyenler: VIX (oynaklık ölçüsü, alınıp tutulamaz), dolar endeksi (döviz sepeti), endeks
# vadelileri (aynı endeksin kopyası; Vadeliler sepetinde), sonradan eklenen endeksler (G-1510: sepet değişmesin).
ASSET_TYPES = (
    ("endeksler", "Endeksler", lambda row: row.asset_class == "endeks" and not row.symbol.endswith("=F")
     and row.symbol not in NOT_STOCK_INDEX | ADDED_INDEXES),
    ("emtialar", "Emtialar", lambda row: row.asset_class == "emtia"),
    ("vadeliler", "Vadeliler", lambda row: row.symbol.endswith("=F")),
)


def same_conditions(assumptions: Assumptions, cost_bps: float, stored: dict | None, stored_cost: float) -> bool:
    """Kayıtlı oturum aynı varsayım ve maliyetle mi ölçüldü (G-1404)? Yazılan maliyet yalnız sabit maliyette kullanılır."""
    if stored is None or {**Assumptions().model_dump(), **stored} != assumptions.model_dump():
        return False
    return assumptions.costs != "fixed" or float(stored_cost) == float(cost_bps)


def asset_type_baskets() -> list[dict]:
    """Varlık türü sepetleri, `semboller.csv` sırasıyla: `{key, name, count, symbols}`."""
    rows = list(load_symbols().itertuples(index=False))
    result = []
    for key, name, keep in ASSET_TYPES:
        symbols = [row.symbol for row in rows if keep(row)]
        result.append({"key": key, "name": name, "count": len(symbols), "symbols": symbols})
    return result


class ParamRange(BaseModel):
    """Bir parametrenin denenecek aralığı (G-829)."""
    start: float
    stop: float
    step: float


class CodeBody(BaseModel):
    """Parametreleri okunacak kod (G-830)."""
    code: str = Field(max_length=MAX_CODE)


class RangesBody(BaseModel):
    """Adım önerisi istenen aralıklar (G-904)."""
    ranges: dict[str, ParamRange] = Field(min_length=1, max_length=20)


class ResearchStart(BaseModel):
    """Araştırma isteği (G-099)."""
    request: str = Field(default="", max_length=2000)  # yapay zekâ fikirlerinde boş olamaz; şablon taramasında kullanılmaz
    # G-809: aday kaynağı: "sablon" (hazır şablon taraması); G-1781: "yapay" (bağlı yapay zekânın yazdığı kodlar, `codes`)
    # G-828: "kendi" (kullanıcının yazdığı kod, `code`)
    source: Literal["yapay", "sablon", "kendi", "parametre"] = "kendi"
    code: str = Field(default="", max_length=MAX_CODE)
    codes: list[Annotated[str, Field(max_length=MAX_CODE)]] = Field(default_factory=list, max_length=MAX_IDEAS)
    # G-829: parametre arama aralıkları: {"ad": {"start", "stop", "step"}} (bitiş dahil)
    ranges: dict[str, ParamRange] = Field(default_factory=dict, max_length=20)  # kombinasyon sınırı asıl sınırdır
    universe: str = ""
    # G-570: elle seçilen semboller (tek hisse ya da birkaç hisse); verilirse liste adı (`universe`) yok sayılır.
    symbols: list[str] = Field(default_factory=list, max_length=MAX_PICKED)
    # G-805: listenin hisseleri yerine endeksinin kendisinde test (tek sembol).
    on_index: bool = False
    # G-806: varlık türü sepeti (`ASSET_TYPES` anahtarı); verilirse liste adı yok sayılır.
    asset_type: str = ""
    budget: int = Field(default=40, ge=1, le=100)
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    # G-1037: ölçümün başladığı gün; boşsa verinin ilk günü. Önceki veri sadece göstergeleri ısıtır.
    start: date | None = None
    origin: str | None = Field(default=None, pattern=ORIGIN_PATTERN)  # G-1262: gönderildiği geçmiş kaydı
    # G-123: ekrandaki testlerle aynı varsayımlar; verilmezse eski hesap (kapanışta işlem, faizsiz).
    assumptions: Assumptions = Field(default_factory=Assumptions)
    # G-1710, G-1711: koşulların hesaplandığı mum; boşsa kodun kendi mumu, o da yoksa günlük (G-1770)
    timeframe: Literal["1h", "2h", "4h", "1d", "1w"] | None = None


def refuse_hours(symbols: list[str], codes: list[str], assumptions: Assumptions) -> None:
    """G-1711: saatlik mumda ölçülemeyen istek nedeniyle 400."""
    if others := [symbol for symbol in symbols if not is_crypto(symbol)]:
        raise HTTPException(400, f"Saatlik mum yalnız kriptoda var ({', '.join(others[:3])} değil): öteki piyasalarda 29.11.2024 "
                                 "öncesi saatlik veri yok. Günlük ya da haftalık seç.")
    if any(measure_currency(symbol, assumptions) != symbol_currency(symbol) for symbol in symbols):
        raise HTTPException(400, "Saatlik mumda test çiftin kendi parasıyla (dolar) ölçülür; Varsayımlar'da para birimini \"yerel\" seç.")
    try:
        for code in codes:
            bars.refuse_hourly_code(code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@dataclass
class ResearchEngine:
    """Strateji testinin (G-2020, `exam_api`) kullandığı ölçüm; atölye aramasıyla aynı hesap ve aynı sıra."""
    measure: Callable[[int, list[str], threading.Event], None]  # (oturum, kodlar, durdur): biten kod yeniden çalışmaz
    chance: Callable[[int], dict]  # aday → {p, edge, trials}, bütün denemelerle
    open_final: Callable[[int], dict]  # aday → final sonucu; aday başına bir kez


def register_research_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                             check_own_page: Callable[[Request], None],
                             runner: Callable | None = None,
                             read_hours: Callable[[str, str], pd.DataFrame] | None = None,
                             prefetch: Callable[[list[str]], None] = lambda symbols: None) -> ResearchEngine:
    """Araştırma yollarını uygulamaya ekler ve strateji testinin kullandığı ölçümü döndürür.

    read_daily(sembol): grafiğin gördüğü günlük mumlar (saat dilimsiz tarih indeksi); hata → istisna.
    read_hours(sembol, mum): saatlik mumlar (UTC). runner: kodu evrende çalıştıran fonksiyon.
    """
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily)
    # G-970, G-1220, G-1411: kullanıcının kendi kodu açılışta, gün içinde ya da gecelik işlem yapabilir, vadeli ve
    # opsiyon katmanları ya da gün içi emirler döndürebilir; hazır kalıplar yalnız kapanışta.
    run_own_code = runner or partial(run_strategy_code_many, timings=TIMINGS, read_daily=read_daily, layers=True, orders=True)

    def runner_for(session: dict, hours: dict[str, pd.DataFrame] | None = None) -> Callable:
        run = run_own_code if session.get("source") in ("kendi", "parametre", "yapay", "sinav") else run_code
        timeframe = session.get("timeframe") or bars.DAILY
        if timeframe == bars.WEEKLY:
            return bars.weekly_runner(run)
        return bars.hourly_runner(run, hours, timeframe) if timeframe in bars.HOURLY else run

    active: dict = {"session": None, "stop": None, "thread": None}
    proposers: dict[int, object] = {}
    guard = threading.Lock()

    def picked_symbols(symbols: list[str]) -> tuple[list[str], str]:
        """G-570: elle seçilen semboller (sırası korunur, tekrarlar atılır) ve oturumda görünen adı."""
        unique = list(dict.fromkeys(s.strip() for s in symbols if s.strip()))
        if not unique:
            raise HTTPException(400, "En az bir sembol seç.")
        known = set(load_symbols()["symbol"])
        unknown = [s for s in unique if s not in known]
        if unknown:
            raise HTTPException(400, f"Bilinmeyen sembol: {', '.join(unknown)}")
        name = ", ".join(unique[:3]) + (f" +{len(unique) - 3}" if len(unique) > 3 else "")
        return unique, name

    def tested_from(symbols: list[str], assumptions: Assumptions) -> str | None:
        """G-1033: 2000 öncesi de ölçülecekse en geç başlaması gereken gün; o yıllar eklenmeden önceki deneme sayılmaz.
        Başka para biriminde ölçüm kurun ilk gününden (2000) başladığı için eski deneme aynıdır."""
        if not all(symbol in EARLY_STARTS for symbol in symbols) or not native_currency(symbols, assumptions.currency):
            return None
        first = min(pd.Timestamp(EARLY_STARTS[symbol]) for symbol in symbols)
        return (first + pd.Timedelta(days=LATE_DAYS)).date().isoformat()

    def load_frames(symbols: list[str], currency: str = "local", session_id: int | None = None,
                    hours: dict[str, pd.DataFrame] | None = None, timeframe: str = bars.DAILY) -> tuple[dict, list[str]]:
        """(günlük mumlar, yüklenemeyenler). `hours` verilirse saatlik mumlar okunup oraya yazılır, günler onlardan kurulur."""
        def read(symbol: str) -> pd.DataFrame:
            if hours is None:
                return read_daily(symbol)
            table = read_hours(symbol, timeframe)
            if table.empty:
                return table
            hours[symbol] = table.set_axis(table.index.tz_convert("UTC").tz_localize(None)) if table.index.tz is not None else table
            return bars.day_candles(hours[symbol])

        frames, failed = {}, []
        with yahoo_errors.patient(LIMIT_WAIT_SECONDS):  # G-1032: sınıra takılan eski üyeler sessizce düşmesin
            if hours is None:
                prefetch(list(symbols))
        for number, symbol in enumerate(symbols, 1):
            if session_id is not None:
                store.update_session(results_db, session_id, "calisiyor", f"Veri yükleniyor ({number}/{len(symbols)})")
            try:
                frame = read(symbol)
            except Exception:  # indirilemeyen sembol atlanır; mesajda yazılır
                failed.append(symbol)
                continue
            if frame.empty:
                failed.append(symbol)
            else:
                frames[symbol] = frame
        return shared_history(frames, native_currency(frames, currency)), failed

    def evaluator_for(session: dict) -> Callable:
        """Oturumun varsayımlarıyla aday hesabı; her aday ayrıca öteki nakit varsayımıyla da ölçülür (karşılaştırma).

        Varsayımı kayıtlı olmayan eski oturumlarda eski hesap (`evaluate_candidate`) kullanılır.
        """
        if not session.get("assumptions"):
            return evaluate_candidate
        assumptions = Assumptions(**session["assumptions"])
        members = session_universe(session)
        bar_notes = bars.notes(session.get("timeframe"))

        def evaluator(frames, positions, cost_bps, **timing) -> dict:
            result = evaluate_universe(frames, positions, cost_bps, assumptions, read_daily, compare_cash=True,
                                       member=members.member, **timing)
            result["notes"] = bar_notes + result["notes"] + member_notes(members, positions, frames)[0]  # G-1032
            return result

        return evaluator

    def old_cash(session: dict, first: int, last: int) -> list[dict] | None:
        """G-885: eski oturumun boştaki parasının haftalık eğrisi (o zaman saklanmıyordu), kayıtlı varsayımlarıyla."""
        assumptions = Assumptions(**(session.get("assumptions") or {"cash": "none"}))
        if assumptions.cash != "rate":
            return None
        week = pd.Timedelta(days=7)
        days = pd.bdate_range(pd.Timestamp(first, unit="s") - week, pd.Timestamp(last, unit="s"))
        frames = {}
        try:
            for symbol in session["universe"]:
                try:  # çevrilen ölçüm kurun ilk gününden başlar; çevrilemeyen sembol asıl hesapta da yoktu
                    frames[symbol] = usd_window(pd.DataFrame({"close": 1.0}, index=days), symbol, assumptions, read_daily)[0]
                except ValueError:
                    continue
            # O adayların eğrisi eski kararlar (G-1031) yokken çizildi: aynı faiz çıkarılır
            cash, _, notes = portfolio_cash(frames, assumptions, read_daily, history=False)
        except Exception as exc:  # kur indirilemedi: sayfa yine açılsın, adaylar sonraki açılışta ölçülür
            raise ValueError(str(exc)) from None
        if cash is None:
            raise ValueError("; ".join(notes))
        return weekly_points((1.0 + cash).cumprod())

    use_old_cash(results_db, old_cash)  # G-960

    def background(session_id: int, symbols: list[str], proposer, stop: threading.Event, codes: list[str]) -> None:
        try:
            fundamentals_pit.want(*codes)  # G-1553: g.fk() gibi oran varsa finansal veri indirilir (G-285)
            session = store.get_session(results_db, session_id)
            timeframe = session["timeframe"] or bars.DAILY
            hours = {} if timeframe in bars.HOURLY else None
            frames, failed = load_frames(symbols, session_currency(session), session_id, hours, timeframe)
            if not frames:
                store.update_session(results_db, session_id, "hata", "Evrendeki hiçbir sembolün verisi yüklenemedi.")
                return
            boundary = final_boundary(frames)
            development = {s: df[df.index < boundary] for s, df in frames.items() if (df.index < boundary).any()}
            note = f"Yüklenemeyen semboller: {', '.join(failed)}. " if failed else ""
            store.update_session(results_db, session_id, "calisiyor", f"{note}Adaylar isteniyor…")
            day = session["start_date"]
            if day and not any((df.index >= day).any() for df in development.values()):
                store.update_session(results_db, session_id, "hata", f"Başlangıç gününden ({day}) sonra geliştirme döneminde fiyat yok.")
                return
            run_session(results_db, session_id, proposer, development, stop=stop, runner=runner_for(session, hours),
                        evaluator=evaluator_for(session))
        except Exception as exc:  # beklenmeyen hata da oturumda görünsün
            store.update_session(results_db, session_id, "hata", str(exc))
        finally:
            try:
                store.note_data(results_db, session_id, pack_sync.data_version())
            finally:
                with guard:
                    if active["session"] == session_id:
                        active.update(session=None, stop=None, thread=None)

    def measure(session_id: int, codes: list[str], stop: threading.Event) -> None:
        """G-2020: kodları çağıranın iş parçacığında ölçer; süren bir arama varsa bitmesini bekler."""
        symbols = session_universe(store.get_session(results_db, session_id)).symbols  # sıra alınmadan: hata sırayı kilitlemesin
        while True:
            with guard:
                if active["session"] is None:
                    active.update(session=session_id, stop=stop, thread=threading.current_thread())
                    break
            if stop.wait(0.5):
                store.update_session(results_db, session_id, "durduruldu", "Kullanıcı durdurdu.")
                return
        background(session_id, symbols, ExamProposer(codes), stop, codes)

    def chance(candidate_id: int) -> dict:
        found = chances(results_db, old_cash).get(candidate_id, {"p": None, "edge": None})
        return {**found, "trials": family_size(results_db)}

    def close_abandoned(session_id: int) -> None:
        """G-906: uygulama arama sürerken kapandıysa kayıt "çalışıyor" kalır; "durduruldu" yazılır. Aynı veritabanını
        kullanan başka bir pencerede sürüyor olabileceği için yeni ilerlemiş oturuma dokunulmaz."""
        if store.get_session(results_db, session_id)["status"] != "calisiyor":
            return
        with guard:
            if active["session"] == session_id:
                return
        if datetime.now(timezone.utc) - store.last_activity(results_db, session_id) > ABANDONED_AFTER:
            store.update_session(results_db, session_id, "durduruldu",
                                 "Uygulama kapandığı için yarım kaldı; o ana kadarki sonuçlar duruyor.")

    def session_currency(session: dict) -> str:
        return (session.get("assumptions") or {}).get("currency", "local")

    def period_info(session: dict, candidates: list[dict]) -> dict | None:
        try:
            frames = {s: read_daily(s) for s in session["universe"][:3]}
        except Exception:
            return None
        frames = {s: df for s, df in frames.items() if not df.empty}
        if not frames:
            return None
        early = all(s in EARLY_STARTS for s in session["universe"]) and native_currency(frames, session_currency(session))
        if not early:
            frames = without_early_years(frames)  # G-1033: test de 2000'de başladı
        boundary = final_boundary(frames)
        first = min(df.index.min() for df in frames.values()).date().isoformat()
        chosen = session["start_date"]  # G-1037; eski yıllar eksik miydi sorusunun cevabı ısınma verisinin ilk günündedir
        loaded = min((c["result"]["warm_from"] for c in candidates if (c.get("result") or {}).get("warm_from")), default=first)
        first = max(first, chosen or first)
        first = min((c["result"]["first_date"] for c in candidates if (c.get("result") or {}).get("first_date")), default=first)
        missing = {note for c in candidates for note in (c.get("result") or {}).get("missing", ())}
        last_dev = max(df[df.index < boundary].index.max() for df in frames.values() if (df.index < boundary).any())
        return {"cutoff": boundary.date().isoformat(), "start": first,
                "end": last_dev.date().isoformat(),
                "missing": sorted(missing),  # G-1161: dönemden geç başlayan endeks ya da makro seri
                # G-1035: ya bir sembolün dosyası eksik ya da ölçüm eski yıllar gelmeden yapılmış
                "early_missing": early and (chosen or "") < DEFAULT_START and any(lacks_early_years(s, day) for s, df in frames.items()
                                               for day in (df.index.min(), pd.Timestamp(loaded if chosen else first)))}

    @app.get("/api/research/universes")
    def research_universes() -> list[dict]:
        table = load_symbols()
        names = dict(zip(table["symbol"], table["name"]))
        stock = set(table.loc[table["asset_class"] == "hisse", "symbol"])
        result, lists, events = [], watchlists.load_watchlists(), load_events()
        for name, symbols in lists.items():
            index = LIST_INDEX.get(name) if LIST_INDEX.get(name) in names else None
            result.append({"name": name, "count": len(symbols), "index": index,
                           "index_name": names.get(index) if index else None,
                           "stocks": bool(symbols) and all(s in stock for s in symbols),
                           "crypto": bool(symbols) and all(is_crypto(s) for s in symbols),  # G-1711: saatlik mum açılır
                           "history_since": HISTORY_START.get(name),  # G-1032: o günkü üyelerle ölçülebilen liste
                           "history_estimated_until": ESTIMATED_UNTIL.get(name),  # G-995: öncesi tahmin
                           "tested": len(universe(name, lists, events).symbols) if symbols else 0})  # eski üyelerle
        return result

    @app.post("/api/research/params")
    def research_params(body: CodeBody) -> dict:
        """G-830: koddaki sayı parametreleri (kod çalıştırılmaz; arama motoruyla aynı okuma). Bozuk kod → 400."""
        try:
            return {"params": code_params(body.code)}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/api/research/param-limits")
    def research_param_limits() -> dict:
        """G-906: sayfanın sınırları ve süre tahmini sunucudakiyle aynı yerden."""
        return {"max_values": param_grid.MAX_VALUES, "max_combos": param_grid.MAX_COMBOS,
                **param_grid.estimate_rates(store.last_pace(results_db, param_grid.SOURCE))}

    @app.post("/api/research/param-steps")
    def research_param_steps(body: RangesBody) -> dict:
        """G-904: sınırı aşan aralıklar için sığan en küçük adımlar. Geçersiz aralık → 400."""
        try:
            return {"steps": oner_adim({key: value.model_dump() for key, value in body.ranges.items()})}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/api/research/active")
    def research_active() -> dict | None:
        with guard:
            session_id = active["session"]
        if session_id is None:
            return None
        session = store.get_session(results_db, session_id)
        return {"session_id": session_id, "source": session["source"], **store.progress(results_db, session_id)}

    @app.get("/api/research/candidates/{candidate_id}")
    def research_candidate(candidate_id: int) -> dict:
        """G-906: tek adayın tam sonucu (eğriler, yıllar, denetimler)."""
        try:
            return store.get_candidate(results_db, candidate_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from None

    @app.get("/api/research/asset-types")
    def research_asset_types() -> list[dict]:
        return asset_type_baskets()

    @app.post("/api/research/start")
    def research_start(request: Request, body: ResearchStart) -> dict:
        check_own_page(request)
        text = body.request.strip() or ("Hazır şablonlar" if body.source == "sablon" else "")
        budget, codes = body.budget, []
        if body.source in ("kendi", "parametre"):
            try:
                code, name = checked_code(body.code)
                ranges = {key: value.model_dump() for key, value in body.ranges.items()}
                codes = grid_codes(code, ranges) if body.source == "parametre" else [code]
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            text = text or (f"Parametre arama: {name} ({describe(ranges)})" if body.source == "parametre"
                            else f"Kendi stratejim: {name}")
            budget = len(codes)
        elif body.source == "yapay":
            try:
                codes = checked_ideas(body.codes)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            budget = len(codes)
        if not text:
            raise HTTPException(400, "Araştırma isteği boş olamaz.")
        cutoff, day = holdout_start(), body.start.isoformat() if body.start else None
        if day and cutoff and day >= cutoff:
            raise HTTPException(400, f"Başlangıç günü final döneminden ({cutoff}) önce olmalı.")
        former = None  # endeks listesinin eski üyeleri (G-1032); listede olmayan seçimlerde yok
        if body.asset_type:
            basket = next((b for b in asset_type_baskets() if b["key"] == body.asset_type), None)
            if basket is None or not basket["symbols"]:
                raise HTTPException(400, f"Bilinmeyen varlık türü: {body.asset_type}")
            symbols, universe_name = basket["symbols"], f"{basket['name']} ({basket['count']} sembol)"
        elif body.symbols or not body.universe:
            symbols, universe_name = picked_symbols(body.symbols)
        elif body.on_index:
            index = LIST_INDEX.get(body.universe)
            if index is None or index not in set(load_symbols()["symbol"]):
                raise HTTPException(400, f"{body.universe} listesinin endeksi tanımlı değil.")
            symbols, universe_name = [index], f"{body.universe} endeksi ({index})"
        else:
            members = universe(body.universe)
            symbols, universe_name = [s for s in members.symbols if s not in members.former], body.universe
            former = members.former if members.index else None
        written = {bars.bar_of(code) or bars.DAILY for code in codes}
        if len(written) > 1 and not body.timeframe:
            raise HTTPException(400, "Fikirler farklı mumlarla yazılmış: hepsini aynı mumla yaz ya da mum boyunu ayrıca seç.")
        bar = bars.chosen(body.timeframe, codes[0] if codes else "")
        hourly, timeframe = bar in bars.HOURLY, None if bar == bars.DAILY else bar
        if hourly:
            refuse_hours(symbols + (former or []), codes, body.assumptions)
        if day is None:  # G-1162: oturuma yazılır; günü boş eski oturumlar verinin ilk gününden kalır
            day = default_test_start(symbols + (former or []), native_currency(symbols, body.assumptions.currency))
            day = None if cutoff and day and day >= cutoff else day
        if body.source == "sablon":
            converted = not native_currency(symbols, body.assumptions.currency)
            # G-2124: düzeltilmiş veriyle yeniden ölçülecek denemeler; kur paketi henüz eskiyse yeniden ölçüm de aynı yanlış kuru okur
            # G-2129: dengeleme maliyeti denenmiş fikri yeniden ölçmek için yeterli neden değildir (fark küçük, her ölçüm bir denemedir)
            waiting = {validity.REBALANCING} | ({validity.FX} if validity.old_pack(pack_sync.data_version()) else set())
            proposer = TemplateProposer(store.tried_codes(
                results_db, symbols, "sablon", former, tested_from(symbols, body.assumptions), day,
                lambda cost, stored: same_conditions(body.assumptions, body.cost_bps, stored, cost),
                own_interest=body.assumptions.cash == "rate" and len({symbol_currency(symbol) for symbol in symbols}) > 1,
                timeframe=timeframe, corrected=lambda row: bool(set((validity.label(
                    row, symbols + (former or []), converted, validity.uses_macro(row["code"])) or {}).get("reasons", ())) - waiting)))
        else:
            proposer = {"parametre": ParamGridProposer, "kendi": OwnCodeProposer, "yapay": AiIdeasProposer}[body.source](codes)
        with guard:
            if active["session"] is not None:
                raise HTTPException(409, "Bir araştırma zaten çalışıyor; önce durdur ya da bitmesini bekle.")
            session_id = store.create_session(results_db, text, symbols, universe_name, budget, body.cost_bps,
                                              assumptions=body.assumptions.model_dump(), source=body.source, former=former,
                                              start_date=day, origin=body.origin, timeframe=timeframe, **made_with())
            stop = threading.Event()
            thread = threading.Thread(target=background, args=(session_id, symbols + (former or []), proposer, stop, codes), daemon=True)
            active.update(session=session_id, stop=stop, thread=thread)
            proposers[session_id] = proposer
            thread.start()
        return {"session_id": session_id}

    @app.get("/api/research/sessions")
    def research_sessions() -> list[dict]:
        return store.list_sessions(results_db)

    @app.get("/api/research/{session_id}")
    def research_session(session_id: int) -> dict:
        try:
            close_abandoned(session_id)
            summary = session_summary(results_db, session_id, old_cash)
        except KeyError:
            raise HTTPException(404, f"Araştırma oturumu yok: {session_id}") from None
        proposer = proposers.get(session_id)
        summary["model"] = getattr(proposer, "model", None)
        summary["period"] = period_info(summary["session"], summary["candidates"])
        if summary["session"].get("source") == "parametre":  # G-830: her kombinasyonun değerleri (hatalı olanın da)
            for candidate in summary["candidates"]:
                candidate["code_params"] = code_params(candidate["code"])
            mark_few_trades(summary["candidates"])  # G-844: işlemsiz kombinasyon en iyi sayılmaz
            summary["param_map"] = param_map(summary["candidates"])  # G-844: sağlamlık haritası (eski Tarama sekmesi)
            summary["param_average"] = average_settings(summary["candidates"])  # G-1011
        return summary

    @app.post("/api/research/{session_id}/stop")
    def research_stop(request: Request, session_id: int) -> dict:
        check_own_page(request)
        with guard:
            if active["session"] == session_id and active["stop"] is not None:
                active["stop"].set()
                return {"status": "durduruluyor"}
        try:
            store.get_session(results_db, session_id)
        except KeyError:
            raise HTTPException(404, f"Araştırma oturumu yok: {session_id}") from None
        return {"status": "calismiyor"}

    def open_final(candidate_id: int) -> dict:
        """Adayın final sonucu; açılmışsa, saatlikse ya da ölçülemiyorsa HTTPException."""
        candidate = store.get_candidate(results_db, candidate_id)
        session = store.get_session(results_db, candidate["session_id"])
        if candidate["final"] is not None:
            raise HTTPException(400, "Final dönemi bu aday için zaten açıldı; her aday için bir kez açılır.")
        if session["timeframe"] in bars.HOURLY:
            raise HTTPException(400, "Saatlik mumda final dönemi kapalı.")
        frames, _ = load_frames(session_universe(session).symbols, session_currency(session))
        result = candidate["result"] or {}
        if result.get("warm_from", result.get("first_date", "")) >= DEFAULT_START:  # G-1033: aday 2000'den ölçülmüştü; final
            frames = without_early_years(frames)  # aynı geçmişle hesaplanır (bütün geçmişe bakan gösterge değişmesin)
        if not frames:
            raise HTTPException(502, "Evrendeki sembollerin verisi yüklenemedi.")
        boundary = final_boundary(frames).date().isoformat()
        try:
            return final_test(results_db, candidate_id, frames, boundary, runner=runner_for(session),
                              evaluator=evaluator_for(session))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    return ResearchEngine(measure, chance, open_final)
