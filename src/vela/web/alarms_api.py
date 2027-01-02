"""Alarmlar API'si (06.12; kayıt ve tetiklenme `vela.ui.alarms`, G-133).

- `GET /api/alarms`: alarmlar (id sırasıyla, `text` açıklamasıyla) ve okunmamış olay sayısı (`unseen`).
- `POST /api/alarms`: yeni alarm (`fiyat`: op + level, çevrilmiş grafikte `currency`; `kosul`: formula; `strateji`: kayıtlı strateji dosyası).
- `POST /api/alarms/{id}/active` `{"active": bool}`, `DELETE /api/alarms/{id}`.
- `POST /api/alarms/check`: açık alarmların sembollerinin günlük verisi okunur, yeni tetiklenen günler olay olur.
  Ekran sayfa açıkken birkaç dakikada bir çağırır. Veri gün sonu (Yahoo, gecikmeli): alarm kapanışa göredir;
  piyasa kapanmadan o günün fiyatına bakılmaz (G-1066). Stratejide `emir(...)` varsa olay metni ne olduğunu ve konacak
  seviyeleri yazar (G-1452, `alarms.order_events`); gün içinde çalışan emir de kapanıştan sonra haber verilir.
- `GET /api/alarms/events`, `POST /api/alarms/events/seen`.
Değiştiren istekler sadece kendi sayfamızdan (`check_own_page`). Alarmlar
`veri/alarmlar.json`da durur (depo herkese açık olduğu için .gitignore'da); girişli hesapla eşitlenir (G-982).
"""

from datetime import UTC, date, datetime, timedelta
from typing import Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from vela.data import chart_currency, market_close
from vela.data.loader import unfinished_days
from vela.data.symbols import get_symbol
from vela.engine.market_rules import restrict_shorts
from vela.indicators import relative
from vela.indicators.companions import AlarmLoader
from vela.web.candles import known_symbol
from vela.research import bars
from vela.strategies.sandbox import LAYERS_REFUSED, companion_options, run_strategy_code
from vela.ui import alarms, saved_strategies
import vela.data.fundamentals_pit as fundamentals_pit


class AlarmSpec(BaseModel):
    symbol: str = Field(min_length=1, max_length=40)
    kind: Literal["fiyat", "kosul", "strateji"]
    op: Literal["ustune", "altina"] | None = None
    level: float | None = None
    currency: Literal["TRY", "USD", "EUR"] | None = None  # düzeyin parası (G-2258); boşsa sembolün kendi parası
    formula: str | None = Field(default=None, max_length=500)
    strategy: str | None = Field(default=None, max_length=120)
    note: str = Field(default="", max_length=200)
    repeat: Literal["her_sefer", "bir_kez"] = "her_sefer"
    created: date | None = None  # alarm bu günden SONRAKİ kapanışlara bakar; verilmezse kesinleşmiş son kapanıştan sonrakilere


class Active(BaseModel):
    active: bool


def now() -> datetime:
    return datetime.now(UTC)


def _with_text(alarm: dict) -> dict:
    return {**alarm, "text": alarms.rule_text(alarm)}


def _finished(prices: pd.DataFrame) -> pd.DataFrame:
    """Kapanışı kesinleşmiş günler (G-1066): gün ortası fiyatı alarm çaldırmaz, o gün kontrol edilmiş de sayılmaz."""
    waiting = unfinished_days(prices)
    return prices[prices.index < min(waiting)] if waiting else prices


def _in_currency(prices: pd.DataFrame, symbol: str, currency: str, read_daily: Callable[[str], pd.DataFrame]) -> pd.DataFrame:
    """Kesinleşmiş günler grafikteki gibi `currency`ye çevrilmiş (G-2258). Kurun kapanışı da kesinleşmiş olmalıdır: hisse kurdan
    önce kapanır, gün ortası kurla bakılan gün bir daha bakılmazdı. Kur `STALE_DAYS`ten eskiyse ValueError."""
    ends = []

    def finished_fx(fx_symbol: str) -> pd.DataFrame:
        rates = _finished(read_daily(fx_symbol))
        ends.extend(rates.index[-1:])
        return rates

    converted, _ = chart_currency.convert(prices, get_symbol(symbol), currency, finished_fx)
    if not ends or converted.empty:
        return converted
    if converted.index[-1] - min(ends) > pd.Timedelta(days=chart_currency.STALE_DAYS):
        raise ValueError(f"{currency} kuru güncel değil (son gün {min(ends):%Y-%m-%d})")
    return converted[converted.index <= min(ends)]


def register_alarm_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                          prefetch: Callable[[list[str]], None] = lambda symbols: None,
                          check_own_page: Callable[[Request], None],
                          today: Callable[[], date] = date.today) -> None:
    def finished_daily(symbol: str) -> pd.DataFrame:
        return _finished(read_daily(symbol))

    @app.get("/api/alarms")
    def alarm_list() -> dict:
        return {"alarms": [_with_text(a) for a in alarms.list_alarms()], "unseen": alarms.unseen_count()}

    @app.post("/api/alarms")
    def alarm_add(request: Request, body: AlarmSpec) -> dict:
        check_own_page(request)
        known_symbol(body.symbol)
        spec = body.model_dump(exclude={"created"}, exclude_none=True)
        if "currency" in spec:
            info = get_symbol(body.symbol)
            if body.kind != "fiyat" or (info["currency"] == body.currency and chart_currency.price_scale(info) == 1):
                del spec["currency"]  # kendi parası: eski sürümler de okuyabilsin
            else:
                try:
                    chart_currency.check_target(info, body.currency)
                except ValueError as exc:
                    raise HTTPException(400, str(exc)) from None
        if body.kind == "strateji":
            try:
                saved = saved_strategies.load_strategy(body.strategy or "")
            except (KeyError, OSError, ValueError):
                raise HTTPException(404, f"Kayıtlı strateji bulunamadı: {body.strategy}") from None
            # G-1283: bu stratejileri alarm kontrolü çalıştıramaz; alarm kurulsa hiç çalmazdı.
            if saved_strategies.strategy_timing(saved["code"]) != "kapanis":
                raise HTTPException(400, "Alarm yalnız kapanışta işlem yapan stratejilerle çalışır; bu strateji açılışta, gün "
                                         "içinde ya da gecelik işlem yapıyor.")
            if saved_strategies.uses_layers(saved["code"]):
                raise HTTPException(400, LAYERS_REFUSED)
            try:  # G-1773: strateji kendi mumunda izlenir
                weekly = bars.daily_or_weekly(None, saved["code"]) == bars.WEEKLY
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            if weekly and saved_strategies.uses_orders(saved["code"]):
                raise HTTPException(400, bars.refusal("kapanis", False, True))
            spec["strategy_name"] = saved["name"]
        created = pd.Timestamp(body.created).to_pydatetime() if body.created else None

        def watch_after() -> str | None:
            """Piyasa bugün henüz kapanmadıysa dün (G-1203): alarm bugünün kapanışını da izler. Kapandıysa None: kuruluş
            gününden sonrasına bakar. Saate göre karar verilir; veriye göre verilseydi tatil sonrası ilk gün ile eski
            veri ayırt edilemezdi (G-1285)."""
            day = today()
            return None if market_close.has_closed(body.symbol, day, now()) else (day - timedelta(days=1)).isoformat()

        try:
            if alarms.has_same(spec):
                raise HTTPException(409, "Aynı alarm zaten kurulu ve açık.")
            alarm = alarms.add_alarm(spec, now=created, watch_after=None if created else watch_after)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return _with_text(alarm)

    @app.post("/api/alarms/check")
    def alarm_check(request: Request) -> dict:  # async değil: veri okuma sunucuyu bekletmesin
        check_own_page(request)
        active = [a for a in alarms.list_alarms() if a.get("active")]
        frames: dict[tuple[str, bool], pd.DataFrame] = {}
        errors: dict[str, str] = {}
        new_events = 0
        prefetch([a["symbol"] for a in active])  # eskimiş semboller aynı anda indirilir (08.12)
        for alarm in active:
            symbol = alarm["symbol"]
            try:
                try:
                    code = saved_strategies.load_strategy(alarm["strategy"])["code"] if alarm["kind"] == "strateji" else None
                except (KeyError, FileNotFoundError):  # silinmiş ya da başka bilgisayarda kayıtlı (G-982)
                    raise ValueError(f"strateji bu bilgisayarda yok: {alarm.get('strategy_name') or alarm['strategy']}") from None
                # G-285: koşulda ya da stratejide fk() gibi oran varsa bu alarmın sembolü için finansal veri iner
                # (bayrak sadece bu okumanın bağlamında; fiyat alarmları indirme yapmaz).
                need = fundamentals_pit.mentions(alarm.get("formula"), code)
                if (symbol, need) not in frames:
                    frames[(symbol, need)] = fundamentals_pit.run_with(need, read_daily, symbol)
                prices = _finished(frames[(symbol, need)])
                # G-1394: bölünme bugünse bütün geçmiş şimdiden yeni ölçekte; bu, bugünün bitmemiş satırından anlaşılır
                level = alarms.current_level(alarm, frames[(symbol, need)]) if alarm["kind"] == "fiyat" else None
                if alarm.get("currency"):
                    prices = _in_currency(prices, symbol, alarm["currency"], read_daily)
                if prices.empty:
                    raise ValueError("veri yok")
                positions = events = None
                if code is not None:
                    weekly = bars.daily_or_weekly(None, code) == bars.WEEKLY
                    run_code = bars.weekly_single(run_strategy_code, live=True) if weekly else run_strategy_code
                    result = run_code(code, prices, live=True, orders=True,
                                      **companion_options(code, symbol, finished_daily))
                    positions = result["positions"]
                    if result["orders"] is not None:  # G-1452: stop, kâr al, limit
                        # Açığa satılamayan hissede kısa sinyal nakittir (sanal portföydeki gibi)
                        positions, _ = restrict_shorts(positions, symbol)
                        events = alarms.strategy_events(prices, positions, result["orders"], result["fresh"], symbol)
                if alarm["kind"] == "kosul":  # G-1500: vix(), genislik(), goreli_guc() başka sembolleri okur
                    prices = prices.copy(deep=False)
                    prices.attrs.update(symbol=symbol, timeframe="1d")
                with relative.use_loader(AlarmLoader(finished_daily)):
                    found = alarms.trigger_dates(alarm, prices, positions, level, events)
                triggers = alarms.new_dates(alarm, found, level, events)
            except Exception as exc:  # bir sembolün hatası ötekileri durdurmaz
                errors[symbol] = f"{getattr(exc, 'detail', None) or exc}"
                continue
            try:
                alarms.record_check(alarm["id"], prices.index[-1].date().isoformat(), triggers, level, events)
            except KeyError:  # kontrol sürerken silinmiş alarm
                continue
            new_events += len(triggers)
        return {"checked": len(active) - len(errors), "new_events": new_events, "errors": errors,
                "unseen": alarms.unseen_count()}

    @app.get("/api/alarms/events")
    def alarm_events(limit: int = 50) -> list[dict]:
        return alarms.list_events(limit=max(1, min(limit, 200)))

    @app.post("/api/alarms/events/seen")
    def alarm_events_seen(request: Request) -> dict:
        check_own_page(request)
        alarms.mark_events_seen()
        return {"unseen": alarms.unseen_count()}

    @app.post("/api/alarms/{alarm_id}/active")
    def alarm_active(request: Request, alarm_id: int, body: Active) -> dict:
        check_own_page(request)
        try:
            return _with_text(alarms.set_active(alarm_id, body.active))
        except KeyError:
            raise HTTPException(404, f"Alarm bulunamadı: {alarm_id}") from None

    @app.delete("/api/alarms/{alarm_id}")
    def alarm_delete(request: Request, alarm_id: int) -> dict:
        check_own_page(request)
        try:
            alarms.delete_alarm(alarm_id)
        except KeyError:
            raise HTTPException(404, f"Alarm bulunamadı: {alarm_id}") from None
        return {"deleted": alarm_id}
