"""Strateji testi (G-094): ekranda yazılan Python stratejisi seçili sembolün günlük verisinde.

- `GET /api/strategy/periods`: sembolün varsayılan geliştirme ve final dönemleri (G-395).
- `GET /api/strategy/final-looks`: final dönemine kaç kez bakıldığı (G-912).
- `POST /api/strategy/test`: test; kod çalıştıran istek sadece kendi sayfamızdan (`check_own_page`, KARARLAR 29.11).
  Test sabit final sınırına uyar: varsayılan geliştirme dönemi, istenirse final dönemi (G-095).

13.12 (G-711): `app.py`'deki `create_app`'ten ayrıldı; davranış aynı.
"""

import sqlite3
from datetime import date
from typing import Any, Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

import vela.data.fundamentals_pit as fundamentals_pit
from vela.data.history import DEFAULT_START_NOTE, default_test_start
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.engine.layers import active_days
from vela.engine.mixed_cash import spread_fx
from vela.engine.orders import DECISION_OF
from vela.engine.risk import halt_on_drawdown
from vela.engine.sessions import TIMING_TEXTS, TIMINGS, daily_result, day_trades, held_days, spread_cash
from vela.indicators.coverage import flat_notes, late_notes, roll_notes
from vela.metrics import equity_metrics, finite_or_none, hit_rate, sharpe, sortino, trade_count
from vela.metrics.trades import best_trades_report
from vela.research import bars
from vela.research.chance import latest_chances, screen_chance
from vela.research.layered import LayeredBook
from vela.research.evaluate import weekly_points, yearly_returns
from vela.research.report_parts import equity_parts, listed_trades
from vela.results import history as results_history
from vela.results.db import count_trials, log_screen_trials, screen_trials
from vela.strategies.sandbox import companion_options, run_strategy_code
from vela.ui.workshop import add_excursions, filled_cash, filled_fx, measured_bars, next_open_fill, trade_list, with_local_prices
from vela.validation.holdout import holdout_start, split_holdout
from vela.validation.monte_carlo import monte_carlo
from vela.validation.sharpe_test import sharpe_diff_test, sharpe_excess_test
from vela.web.assumptions import (
    Assumptions,
    allowed_positions,
    cost_free_note,
    cost_note,
    effective_cost,
    half_day_steps,
    limited_positions,
    measure_currency,
    measured,
    native_currency,
    price_unit,
    short_interest_notes,
    shown_cost,
    symbol_notes,
    timing_notes,
    usd_window,
)
from vela.web.benchmarks import CASH_LABEL, HOLD_LABEL, benchmark_equity
from vela.web.candles import clean_candles, known_symbol, series_to_points
from vela.web.history_api import remember
from vela.web.hourly_test import hourly_test
from vela.web.layered_measure import LAYERED_EXECUTIONS, RISK_WITH_LAYERS, account_for, layer_notes, layered_assumptions, layered_trades
from vela.web.order_measure import IN_CODE_AND_WINDOW, NO_OVERNIGHT, order_notes, order_steps, step_result, used_orders, with_fx
from vela.web.real_returns import real_summary
from vela.web.regime_api import strategy_regimes
from vela.web.tax_settings import TaxSettings, after_costs, tax_note
from vela.web.trade_measures import cost_table, paid_returns, trade_summary
from vela.web.version import made_with
from vela.web.risk_settings import (
    RiskSettings,
    limit_drawdown,
    risk_notes,
    risk_summary,
    sized_positions,
    stored_assumptions,
)


class StrategyTest(BaseModel):
    """Strateji testi isteği (G-094). JSON olmalı: başka sitenin formu JSON gönderemez."""
    code: str
    symbol: str
    timeframe: str | None = None  # "1d", "1w" (G-1771), kriptoda "1h", "2h", "4h"; boşsa kodun kendi mumu (`bars.chosen`)
    params: dict[str, Any] = {}
    cost_bps: float = 10.0
    period: str = "gelistirme"  # "final" yalnız açık pozisyon isteğinde (`/api/strategy/today`) geçerlidir (G-2292)
    assumptions: Assumptions = Assumptions()  # test varsayımları (G-111); verilmezse kapanış, 0, yerel
    risk: RiskSettings = RiskSettings()  # zarar kes, işlem başına risk, azami düşüş; verilmezse kapalı
    tax: TaxSettings = TaxSettings()  # G-1100: vergi ve yıllık fon gideri; verilmezse kapalı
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
# G-912: final dönemine en az bu kadar bakıldıysa (ekran, toplu test ve araştırma birlikte) test öncesi uyarı güçlenir.
# Ayrılmış veri ancak az bakılırsa "görülmemiş" sayılır; 10, tek tek bakışların gözle izlenebildiği bir sınır.
FINAL_LOOK_LIMIT = 10


FINAL_CLOSED = 'Burada saklanan (final) dönem kapalı; onu yalnız rapordaki "Stratejiyi test et" açar.'  # karar G-2021

NOISE = 1e-9  # günlük getiride bundan küçük fark hesap gürültüsüdür


def sharpe_summary(equity: pd.Series, benchmark: pd.Series, deposit: bool = False,
                   cash_returns: pd.Series | None = None) -> dict | None:
    """Strateji ve karşılaştırma günlük getirilerinin Sharpe farkı testi (G-061); 30 günden kısa veride None.

    `deposit`: karşılaştırma mevduat faizi. Onun Sharpe'ı tanım gereği 0'dır (kendi faizine göre); test stratejinin
    faizin üstündeki getirisinin Sharpe'ının 0'dan farkıdır (ham faiz serisinin Sharpe'ı 15–20 çıkar, inceleme 11.12).

    `cash_returns` (G-1095): ekrandaki Sharpe faize göre hesaplanıyorsa test de faizin üstündeki getirilerle yapılır ve
    fark ekrandaki iki Sharpe'ın farkıdır. Ham getiriyle yapılınca TL'de işaret bile ters çıkıyordu (XU100: strateji
    0,225 < al-tut 0,250, kart +0,143).
    """
    strategy_returns = equity.pct_change().iloc[1:].fillna(0.0)  # sermaye bittiyse (0 / 0) getiri 0
    benchmark_returns = benchmark.pct_change().dropna()
    if len(strategy_returns) < 30:
        return None
    if deposit:
        test = sharpe_excess_test(strategy_returns, benchmark_returns)
    elif cash_returns is None:
        test = sharpe_diff_test(strategy_returns, benchmark_returns)
    else:
        cash = cash_returns.reindex(strategy_returns.index).fillna(0.0)
        test = sharpe_diff_test(strategy_returns - cash, benchmark_returns - cash.reindex(benchmark_returns.index).fillna(0.0))
        test = {**test, "diff": sharpe(equity, cash_returns=cash_returns) - sharpe(benchmark, cash_returns=cash_returns)}
        # Hiç pozisyona girmeyen strateji nakit eğrisinin kendisidir: fazla getirisi yuvarlama gürültüsüdür, sınanamaz.
        if min((strategy_returns - cash).abs().max(), strategy_returns.std(), benchmark_returns.std()) < NOISE:
            test["p_value"] = float("nan")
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
                    "Sonrası yalnız rapordaki strateji testinde açılır.")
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


def default_first_day(prices: pd.DataFrame, symbol: str, assumptions: Assumptions, end: date | None = None) -> date | None:
    """G-1162: gün seçilmeyen geliştirme testinin ilk günü. Veri zaten sonra başlıyorsa ya da test ondan önce bitiyorsa None."""
    first = default_test_start([symbol], native_currency([symbol], assumptions.currency))
    if first is None or not prices.index[0] < pd.Timestamp(first) <= min(prices.index[-1], pd.Timestamp(end or prices.index[-1])):
        return None
    return date.fromisoformat(first)


def moved_boundary_note(chosen: date | None, default: str | None, period: str) -> str | None:
    """G-395: sınır varsayılandan sonraya alınıp geliştirmede test edilirse saklanan veri kullanılmış olur: uyarı."""
    if chosen is None or default is None or period != "gelistirme":
        return None
    if chosen <= date.fromisoformat(pd.Timestamp(default).date().isoformat()):
        return None
    return (f"Final sınırı varsayılandan ({pd.Timestamp(default).date().isoformat()}) sonraya alındı: geliştirme dönemi "
            f"saklanan verinin {chosen.isoformat()} öncesine kadarki kısmını içeriyor. Bu veriye göre ayar yapmak "
            "aşırı uyum riskini artırır; sonucu ileride tutacak diye okuma.")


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


TODAY_FAILED = "Kod son güne kadar çalıştırılamadı."  # ayrıntısı testin kendisinde


def register_strategy_test_routes(app: FastAPI, *, read_or_download: Callable, read_daily: Callable, results_db: str,
                                  check_own_page: Callable) -> Callable:
    """Yolları ekler; döner: `strategy_test(request, body)` (strateji karşılaştırması aynı testi çağırır)."""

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
        first_day = prices.index[0].date().isoformat()
        if not development.empty and (day := default_first_day(development, symbol, Assumptions())):  # G-1162
            development = development[development.index >= pd.Timestamp(day)]

        def span(part: pd.DataFrame) -> dict | None:
            return ({"start": part.index[0].date().isoformat(), "end": part.index[-1].date().isoformat()}
                    if not part.empty else None)

        return {"symbol": symbol, "development": span(development), "final": span(final),
                "cutoff": period_boundary(cutoff, final), "first_day": first_day}

    @app.get("/api/strategy/final-looks")
    def final_looks() -> dict:
        """G-912: final dönemine şimdiye kadar kaç kez bakıldı (bütün kaynaklar) ve uyarı sınırı."""
        return {"count": count_trials(results_db, "final"), "limit": FINAL_LOOK_LIMIT}

    def run_test(request: Request, body: StrategyTest, today: bool = False) -> dict:
        """`today` (G-1705): aynı test son veri gününe kadar sürdürülür; sadece açık pozisyon döner, hiçbir şey yazılmaz."""
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        known_symbol(body.symbol)
        timeframe = bars.chosen(body.timeframe, body.code)
        if timeframe in bars.HOURLY:  # G-1472, G-1771
            body = body.model_copy(update={"timeframe": timeframe})
            if today:  # saatlik testte "bugün" satırı yok
                return {"as_of": None, "trades": []}
            return hourly_test(body, read_or_download=read_or_download, read_daily=read_daily, results_db=results_db)
        if timeframe not in bars.TIMEFRAMES:
            raise HTTPException(400, f"Bilinmeyen mum: {timeframe!r}; seçenekler: {', '.join(bars.TIMEFRAMES)}.")
        weekly = timeframe == bars.WEEKLY
        if body.period not in PERIODS:
            raise HTTPException(400, f"Bilinmeyen dönem: {body.period!r}; seçenekler: {', '.join(PERIODS)}.")

        fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        made = made_with()  # fiyatlardan önce (G-2123)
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
        if today:  # ilk gün testinkiyle aynı, son gün verinin sonu
            if body.period == "gelistirme":
                first = body.start or default_first_day(development, body.symbol, body.assumptions, body.end)
            else:  # testte sınırdan önceki başlangıç sınıra çekilir (`chosen_range`)
                first = max(pd.Timestamp(body.start or final.index[0]), final.index[0])
            body = body.model_copy(update={"period": "final", "start": first, "end": None, "cutoff": None})
            period_prices = prices if first is None else prices[prices.index >= pd.Timestamp(first)]
        default_day = None
        if body.start is None and body.period == "gelistirme":
            default_day = default_first_day(period_prices, body.symbol, body.assumptions, body.end)
        try:  # G-395: seçilen aralık; strateji yine dönemin bütün geçmişini görür (göstergeler ısınsın)
            period_prices, range_note = ((period_prices, None) if today else
                                         chosen_range(period_prices, body.period, cutoff, final, body.start or default_day, body.end))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        try:
            run_code = bars.weekly_single(run_strategy_code) if weekly else run_strategy_code
            result = run_code(body.code, development if body.period == "gelistirme" else prices,
                              params=body.params, timings=TIMINGS, layers=True, orders=True,
                              **companion_options(body.code, body.symbol, read_daily))
        except ValueError as exc:
            raise HTTPException(400, TODAY_FAILED if today else str(exc)) from None
        if today and result["lookahead"]:  # G-1751: testi de geçersizdir; satır gösterilmez
            return {"as_of": prices.index[-1].date().isoformat(), "trades": []}
        timing = result["timing"]  # G-970: açılışta, gün içinde ya da gecelik işlem yapan kod
        by_steps = timing != "kapanis"
        layered = result.get("legs") is not None  # G-1220: spot, vadeli ve opsiyon katmanları
        chosen_assumptions = body.assumptions  # geçmişe ve ekrana yazılan; aşağıda hesap için değişen `body.assumptions` değil
        execution_label = TIMING_TEXTS.get(timing)  # G-1365: işlem zamanı seçimden farklıysa ekranda yazan metin
        orders = result.get("orders")  # G-1411: koddaki emir(...); yoksa Risk penceresindeki gün içi emirler (G-1412)
        if orders is not None and body.risk.has_exits:
            raise HTTPException(400, IN_CODE_AND_WINDOW)
        if orders is None and body.risk.intraday and not layered:
            if timing == "gecelik":
                raise HTTPException(400, NO_OVERNIGHT)
            orders = body.risk.orders(development if body.period == "gelistirme" else prices_all, at_open=timing in DECISION_OF)
        by_orders = orders is not None
        if by_steps and not by_orders and body.risk.active:
            raise HTTPException(400, "Risk kuralları açılışta, gün içi ya da gecelik stratejide kullanılamaz; "
                                     "zarar kesi \"gün içinde\" seç ya da Risk penceresinden kapat.")
        if layered and body.risk.active:
            raise HTTPException(400, RISK_WITH_LAYERS)
        layered_notes: list[str] = []
        if layered:
            chosen_assumptions, layered_notes = layered_assumptions(body.assumptions, [body.symbol])
            execution_label = LAYERED_EXECUTIONS[chosen_assumptions.execution]
            body.assumptions = chosen_assumptions.model_copy(update={"execution": "close"})  # gecikme katmanların içinde
        if by_steps or by_orders:  # işlem zamanı koddan ya da emirlerin adımlarından
            body.assumptions = body.assumptions.model_copy(update={"execution": "close"})

        prices = period_prices
        try:  # G-111: ölçüm serileri (USD çevrimi, açılış fiyatı); strateji yukarıda yerel fiyatı gördü
            # USD ölçümünde dönem kurun ilk gününden başlar (strateji bütün veriyi gördü: göstergeler ısınır).
            prices, window_note = usd_window(prices, body.symbol, body.assumptions, read_daily)
            close, options, risk_free, notes = measured(prices, body.symbol, body.assumptions, read_daily)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        positions = result["positions"].loc[prices.index]
        notes += late_notes(result.get("late_series"), prices.index[0])  # G-1161
        notes += flat_notes({body.symbol: prices_all.loc[:prices.index[-1]]}, prices.index[0])  # G-1240
        notes += roll_notes([body.symbol])  # G-1520
        notes = bars.notes(timeframe) + notes
        if window_note:
            notes.insert(0, window_note)
        if range_note:
            notes.insert(0, range_note)
        if default_day:
            notes.insert(0, DEFAULT_START_NOTE)
        default_final = default_cutoff or (body.cutoff and period_boundary(None, split_holdout(prices_all, years=2)[1]))
        boundary_note = moved_boundary_note(body.cutoff, default_final, body.period)
        if boundary_note:
            notes.insert(0, boundary_note)
        # 07.12: piyasaya göre koşullar (seçiliyse): BIST hissesinde açığa satış yok, maliyet piyasanın profili.
        # Açığa satış kısıtı risk kurallarından önce: önce izin verilen yön, sonra boyut.
        # Katmanlı stratejide açığa satış vadeliyle yapılır, kısıt uygulanmaz.
        positions, short_note = (positions, None) if layered else allowed_positions(positions, body.symbol, body.assumptions)
        # G-310: hacme göre kayma bütün yerel geçmişten (dönemin ilk günleri de geçmişi görsün; her gün sadece öncesi)
        cost_bps = effective_cost(body.symbol, body.cost_bps, body.assumptions,
                                  development if body.period == "gelistirme" else prices_all, read_daily)
        notes += [text for text in (cost_note([body.symbol], body.assumptions, {body.symbol: cost_bps}), short_note)
                  if text]
        # Risk kuralları (engine/risk.py): zarar kes ve boyut stratejinin gördüğü yerel mumlarla (ATR ısınsın).
        raw_positions = positions
        positions, risk_info = (positions, {}) if by_orders else sized_positions(
            development if body.period == "gelistirme" else prices_all, positions, body.risk)
        # G-169: tavan/taban (seçiliyse) risk kurallarından sonra: zarar kes satışı da tabanda dolmaz.
        local_prices = development if body.period == "gelistirme" else prices_all
        locks: dict = {}  # G-1290: `local_prices`in kilitli günleri işlem anı başına bir kez hesaplanır
        if by_orders:
            halves = order_steps(prices, close, positions, body.symbol, orders, result.get("fresh"), timing, chosen_assumptions,
                                 local_prices, body.risk)
            limit_note = (f"{body.symbol}: tavan/taban kuralı: {halves.run.postponed} işlem kilitli açılışta ya da kapanışta "
                          "yapılamadı; bir sonraki fırsata kaldı.") if halves.run.postponed else None
            if by_steps:
                notes += timing_notes(timing, chosen_assumptions, {})
            positions = halves.daily
            if body.risk.active:
                risk_info = halves.run.risk_info()
        elif by_steps:
            halves = half_day_steps(prices, close, positions, body.symbol, timing, body.assumptions, local_prices)
            limit_note = halves.note
            notes += timing_notes(timing, chosen_assumptions, {body.symbol: halves.skipped})
            positions = held_days(halves.positions)
        else:
            positions, limit_note = limited_positions(positions, local_prices, body.symbol, body.assumptions, locks=locks)
            raw_positions = limited_positions(raw_positions, local_prices, body.symbol, body.assumptions, locks=locks)[0]
        if limit_note:
            notes.append(limit_note)
        book = None
        if layered:
            try:
                account = account_for(body.symbol, prices, result["legs"], cost_bps, chosen_assumptions, read_daily, close, local_prices)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            book = LayeredBook({body.symbol: account}, options["cash_returns"])
            every_day = pd.DataFrame({body.symbol: True}, index=prices.index)

        def plain_equity() -> pd.Series:
            """Risk penceresindeki kurallar olmadan aynı test (işlem zamanı varsayımlardan ya da koddan)."""
            if result.get("orders") is not None:  # koddaki emirler stratejinin parçasıdır, kalır
                plain = order_steps(prices, close, raw_positions, body.symbol, orders, result.get("fresh"), timing,
                                    chosen_assumptions, local_prices)
                return daily_result(step_result(plain, cost_bps, options))["equity"]
            if by_steps:
                plain = half_day_steps(prices, close, raw_positions, body.symbol, timing, body.assumptions, local_prices)
                return daily_result(step_result(plain, cost_bps, options))["equity"]
            _, own, _, _ = measured(prices, body.symbol, chosen_assumptions, read_daily)
            series = limited_positions(raw_positions, local_prices, body.symbol, chosen_assumptions)[0]
            return run_backtest(close, series, cost_bps=cost_bps, **own)["equity"]

        def backtest_equity(series: pd.Series) -> pd.Series:
            if book is not None:
                return book.portfolio(every_day)["equity"]
            if by_steps or by_orders:
                return daily_result(step_result(halves, cost_bps, options))["equity"]
            # G-122: nakit faizi seçiliyse boştaki para faiz kazanır (options) ve Sharpe faize göre ölçülür.
            return run_backtest(close, series, cost_bps=cost_bps, **options)["equity"]

        if by_orders:
            equity = backtest_equity(positions)
            halted = halt_on_drawdown(positions, equity, body.risk.max_drawdown_pct)[1]
            if halted is not None:
                halves = halves.halted(halted)
                positions, equity = halves.daily, backtest_equity(positions)
        else:
            positions, equity, halted = limit_drawdown(positions, backtest_equity, body.risk)
        if halted and not by_orders:  # G-169: durdurma satışı da tabanda kilitli günde olmaz; ertesi güne kalır
            relimited, _ = limited_positions(positions, local_prices, body.symbol, body.assumptions, locks=locks)
            if not relimited.equals(positions):
                positions, equity = relimited, backtest_equity(relimited)
        notes += risk_notes(body.risk, risk_info, halted)
        # G-341: karşılaştırma al-tut, piyasanın endeksi ya da mevduat faizi (seçime göre).
        benchmark, benchmark_label, benchmark_note = benchmark_equity(close, body.symbol, body.assumptions, body.benchmark,
                                                                      cost_bps, options, read_daily)
        if benchmark_note:
            notes.append(benchmark_note)
        traded, trade_positions = (halves.measured["close"], halves.positions) if by_steps or by_orders else (close, positions)
        # Motorun gerçekten kazandığı fiyat: ertesi gün açılışında gün i'nin pozisyonu i+1'in açılışında başlar.
        filled = next_open_fill(options["open_prices"], close) if options.get("execution") == "next_open" else traded
        fx = None if options.get("fx") is None else filled_fx(spread_fx(options["fx"], traded.index), options.get("execution", "close"))  # G-2279
        if book is None:
            notes += short_interest_notes({body.symbol: trade_positions}, body.assumptions) + symbol_notes([body.symbol])
            counted = {"trades": trade_count(trade_positions), "hit_rate": hit_rate(filled, trade_positions, fx)}
        else:
            counted = {"trades": book.trade_count(), "hit_rate": book.win_rate()}
            notes += layered_notes + layer_notes(book.accounts, book.report(), chosen_assumptions) + symbol_notes(
                [body.symbol], fx_note=False)
        metrics = {**equity_metrics(equity, risk_free), **counted}

        def measure_trades(held: pd.DataFrame) -> dict[str, float]:
            """G-1012: aynı motor, işlemlerin bir kısmı nakde çevrilmiş pozisyonlarla."""
            left = held["close"]
            return equity_metrics(daily_result(step_result(halves, cost_bps, options, left))["equity"] if by_steps or by_orders
                                  else backtest_equity(left))

        metrics["sortino"] = sortino(equity, risk_free)  # G-1420

        without_best = book.without_best(every_day) if book is not None else best_trades_report(
            filled.to_frame("close"), trade_positions.to_frame("close"), measure_trades,
            cost_rate=cost_table(cost_bps, filled.index) / 10000,
            cash=filled_cash(spread_cash(options.get("cash_returns"), filled.index), options.get("execution", "close")), borrow_bps=options["borrow_bps"],
            short_interest={"close"} if options.get("short_interest") else (), fx=None if fx is None else fx.to_frame("close"))
        if by_steps:
            free = equity_metrics(daily_result(step_result(halves, 0.0, options))["equity"])["total_return"]
            notes.append(cost_free_note(free, metrics["total_return"]))
        order_summary = None
        if by_orders:
            order_summary = {**halves.run.summary(), "best_return": None}
            if halves.best is not None:
                lucky = halves.best_steps()
                order_summary["best_return"] = finite_or_none(
                    equity_metrics(daily_result(step_result(lucky, cost_bps, options))["equity"])["total_return"])
            band = None if order_summary["best_return"] is None else (metrics["total_return"], order_summary["best_return"])
            notes += order_notes(order_summary, used_orders(orders), band, bad_opens=halves.skipped)
        deposit = benchmark_label == CASH_LABEL
        bench = equity_metrics(benchmark, risk_free)
        if deposit:  # risksiz getirinin kendi faizine göre Sharpe'ı 0 (ham hâli neredeyse sıfır oynaklıkla 15–20 çıkar)
            bench["sharpe"] = 0.0
        bench["sortino"] = None if deposit else sortino(benchmark, risk_free)  # mevduatın kendine göre fazla getirisi yok
        # G-1100: vergi ve fon gideri sonrası getiri ana sonucun yanına yazılır (kapalıysa None).
        at_open = not by_steps and options.get("execution") == "next_open"
        if by_orders:
            tax_curve = step_result(halves, cost_bps, options)["equity"], halves.positions
        elif by_steps:  # her adım ayrı: aynı gün alınıp satılan pozisyonun kazancı o gün gerçekleşir; ilk kapanıştan başlar
            tax_curve = step_result(halves, cost_bps, options)["equity"].iloc[1:], halves.positions.iloc[1:]
        else:  # "ertesi gün açılışı"nda gün i'nin pozisyonu i+1'in açılışında başlar
            tax_curve = equity, positions.shift(1, fill_value=0.0) if at_open else positions
        if layered and body.tax.active:
            notes.append("Vergi ve fon gideri katmanlı stratejide hesaplanmadı: vadeli ve opsiyon kazancı ayrı vergilenir.")
        net = None if layered else after_costs(body.tax, *tax_curve, benchmark, benchmark_invested=not deposit, opens=at_open)
        if net:
            notes.append(tax_note(net, metrics["annual_return"], bench["annual_return"]))
        if layered:
            trades = layered_trades(account, book.symbol_runs()[body.symbol])
        else:  # G-2259: getiri, uçlar ve net getiri ölçüm parasında; giriş ve çıkış fiyatı grafikteki gibi yerel
            bars_held = measured_bars(prices, close, options.get("open_prices"), options.get("fx"))
            if by_orders:
                trades = halves.trades(prices, options.get("fx"))
            elif by_steps:
                trades = add_excursions(trade_list(with_fx(halves.measured, options.get("fx")), halves.positions), bars_held, halves.positions, "steps")
                trades = day_trades(with_local_prices(trades, halves.local, halves.positions), prices.index)
            else:
                execution = body.assumptions.execution
                trades = add_excursions(trade_list(bars_held, positions, execution), bars_held, positions, execution)
                trades = with_local_prices(trades, prices, positions, execution)
            trades["net_getiri"] = paid_returns(filled, trade_positions, cost_bps, options["borrow_bps"],
                                                next_open=not (by_steps or by_orders) and execution == "next_open", fx=fx)
        if today:
            # ayrılmış dönemi de kapsar: sadece pozisyon ve girişten beri getiri; uçlar, süre ve net getiri dönmez
            still_open = trades[trades["cikis_tarihi"].isna()].assign(en_kotu=None, en_iyi=None, net_getiri=None, gun=None)
            return {"as_of": prices.index[-1].date().isoformat(),
                    "trades": [trade_to_json(row) for row in still_open.to_dict("records")]}
        metrics.update(trade_summary(trades))  # G-1420, G-1460

        try:
            notes += log_screen_trials(results_db, [{
                "ticker": body.symbol, "strategy": f"python:{result['name']}",
                "params": {**result["params"], **({"mum": timeframe} if weekly else {})},
                "start": prices.index[0].date().isoformat(), "end": prices.index[-1].date().isoformat(),
                "period": body.period, "source": "ekran",
            }])
        except (sqlite3.Error, OSError):
            raise HTTPException(503, "Final dönemi sonucu gösterilmedi: bakış sayılamadı, sonuç dosyası meşgul ya da "
                                     "yazılamıyor. Biraz sonra yeniden dene.") from None
        chance = None
        # G-960: araştırma adaylarıyla aynı şans testi; hep sembolün kendi al-tut'una göre. Sınırı ileri alınmış test girmez.
        if body.period == "gelistirme" and not boundary_note:
            hold = benchmark if benchmark_label == HOLD_LABEL else run_buy_and_hold(close, cost_bps=cost_bps, **options)["equity"]
            identity = {"code": body.code, "params": result["params"], "symbol": body.symbol, "timeframe": timeframe,
                        "start": body.start, "end": body.end, "cutoff": body.cutoff, "cost_bps": body.cost_bps,
                        "assumptions": chosen_assumptions.model_dump(), "risk": body.risk.model_dump()}
            chance = screen_chance(results_db, identity, weekly_points(equity), weekly_points(hold), options.get("cash_returns"))
        # G-118: reel getiri, ölçüm para biriminin enflasyonuyla (USD ölçümünde ABD TÜFE, yoksa varlığın parası).
        real, real_note = real_summary(equity, benchmark, measure_currency(body.symbol, body.assumptions))
        if real_note:
            notes.append(real_note)
        clean_metrics = {key: (int(value) if key == "trades" else finite_or_none(value)) for key, value in metrics.items()}
        clean_benchmark = {key: finite_or_none(bench[key]) for key in ("total_return", "sharpe", "sortino", "max_drawdown")}
        without = None
        if body.risk.active:  # karşılaştırma: aynı test risk kuralları olmadan
            plain = equity_metrics(plain_equity() if by_orders else backtest_equity(raw_positions), risk_free)
            without = {key: finite_or_none(plain[key]) for key in ("total_return", "sharpe", "max_drawdown")}
        # G-122: reel getiri metriklerde de durur (geçmişe yazılır); hesaplanamadıysa None.
        clean_metrics["real_total_return"] = real["total_return"] if real else None
        clean_benchmark["real_total_return"] = real["benchmark_total_return"] if real else None
        # Katmanlı stratejide pozisyon sadece spot ve vadelidir; opsiyonun tutulduğu gün de piyasada sayılır.
        in_market = positions if book is None else pd.Series(active_days(account.legs).astype(float), index=positions.index)
        # G-1284: Monte Carlo blokları katman işlemlerinden; aynı gün başlayanlar (yenilenen iki opsiyon) tek bloktur.
        layer_starts = None if book is None else sorted({start for _, start, _ in book.symbol_runs()[body.symbol].trades})
        shown_execution = {"execution_label": execution_label} if execution_label else {}
        stored = {**stored_assumptions(chosen_assumptions, body.risk), **shown_execution, **({"timeframe": timeframe} if weekly else {})}
        if net:
            stored["tax"] = net["settings"]
        if benchmark_label != HOLD_LABEL:  # geçmişte neye karşı test edildiği (al-tut eski kayıtlar gibi yazılmaz)
            stored["benchmark_label"] = benchmark_label
        if body.cutoff:  # G-395: kullanıcının seçtiği final sınırı geçmişte görünsün
            stored["final_boundary"] = body.cutoff.isoformat()
        history_id = remember(  # G-117: sonuç geçmişe yazılır (ekrandan gidince kaybolmasın)
            results_db, kind="tek", strategy=result["name"], target=body.symbol, period=body.period,
            cost_bps=shown_cost(cost_bps), assumptions=stored,
            params=result["params"], metrics=clean_metrics, benchmark=clean_benchmark, start=prices.index[0].date().isoformat(),
            end=prices.index[-1].date().isoformat(), made=made, code=body.code, equity=equity, risk_free=risk_free,
            detail={"curves": {"equity": weekly_points(equity), "benchmark_equity": weekly_points(benchmark)},
                    "lookahead": [pd.Timestamp(day).date().isoformat() for day in result["lookahead"]],
                    "without_best": without_best, "notes": notes, "benchmark_label": benchmark_label, "chance": chance,
                    "yearly": yearly_returns(equity, benchmark), **equity_parts(equity),
                    "trade_list": listed_trades(body.symbol, trades, prices.index)})
        return {
            "name": result["name"],
            "params": result["params"],
            "direction": result["direction"],
            "timing": timing,
            "timeframe": timeframe,
            "warning": warning,
            "metrics": clean_metrics,
            "benchmark": clean_benchmark,
            # G-1372: tabloda gösterilir, geçmişe yazılmaz (orada stratejinin yıllık değerleri de yok).
            "benchmark_annual": {key: finite_or_none(bench[key]) for key in ("annual_return", "annual_volatility")},
            "without_best": without_best,  # G-1012: en iyi 5 işlem olmasaydı getiri
            "benchmark_label": benchmark_label,  # G-341: "Al-tut", endeksin adı ya da "Mevduat (politika faizi)"
            "equity": series_to_points(equity),
            "benchmark_equity": series_to_points(benchmark),
            "trades": [trade_to_json(row) for row in trades.to_dict("records")],
            # G-2259: fiyatlar ve getiriler farklı paradaysa hangisi hangisi; aynıysa None
            "trade_currency": None if layered or close.equals(prices["close"]) else {
                "price": price_unit(body.symbol), "result": measure_currency(body.symbol, body.assumptions)},
            "lookahead": [pd.Timestamp(day).date().isoformat() for day in result["lookahead"]],
            "trials": screen_trials(results_db, body.period),
            "chance": chance,
            "period": body.period,
            "cutoff": period_boundary(cutoff, final),
            "range": {"start": body.start.isoformat() if body.start else None,  # G-395: kullanıcının seçtiği aralık
                      "end": body.end.isoformat() if body.end else None},
            "sharpe_test": sharpe_summary(equity, benchmark, deposit, risk_free),
            "assumptions": {**chosen_assumptions.model_dump(), **shown_execution},
            "cost_bps": shown_cost(cost_bps),  # kullanılan maliyet (hacme göreyse dönemin ortalaması); (piyasaya göre seçiliyse profilin değeri)
            "notes": notes,
            "history_id": history_id,
            # Güvenilirlik denetimi 3 (07.12): karşılaştırma sayfasındaki deflated Sharpe, tek test için.
            **single_deflated_sharpe(results_db, history_id),
            "real": real,
            "after_costs": net,  # G-1100
            "layers": book.report() if layered else None,  # G-1220: katman başına katkı, maliyet, prim, teminat çağrıları
            "risk": risk_summary(body.risk, risk_info, halted, without),
            "orders": order_summary,  # G-1411: emirlerin sayıları; emir yoksa None
            # 07.12: piyasa rejimine göre sonuç (yükseliş / düşüş / yatay; yerel kapanışlardan, geleceğe bakmadan).
            "regimes": strategy_regimes(prices_all["close"], equity, benchmark, in_market),
            # G-137: Monte Carlo (işlem sırası karıştırma ve yeniden örnekleme; sabit tohum).
            # G-970: yarım günlük adımlarda, art arda günlerin işlemleri ayrı sayılsın.
            "monte_carlo": (monte_carlo(step_result(halves, cost_bps, options)["equity"], halves.positions)
                            if by_steps or by_orders else monte_carlo(equity, in_market, starts=layer_starts)),
        }

    @app.post("/api/strategy/test")
    def strategy_test(request: Request, body: StrategyTest) -> dict:  # async değil: test sunucuyu bekletmesin
        """Python stratejisini seçili sembolün günlük verisinde test eder; her test bir deneme sayılır (G-094)."""
        if body.period == "final":  # G-2292: karşılaştırma da buradan geçer
            raise HTTPException(400, FINAL_CLOSED)
        return run_test(request, body)

    @app.get("/api/strategy/chances")
    def strategy_chances(ids: list[int] = Query()) -> dict[int, dict]:
        """G-960: önceki testlerin şans olasılığı, bugüne kadarki bütün denemelerle; `ids`: `chance.id` değerleri."""
        return latest_chances(results_db, ids)

    @app.post("/api/strategy/today")
    def strategy_today(request: Request, body: StrategyTest) -> dict:
        """G-1705: seçili sembolde strateji şu an pozisyondaysa o işlem (yoksa boş liste); deneme ve bakış sayılmaz."""
        return run_test(request, body, today=True)

    return strategy_test
