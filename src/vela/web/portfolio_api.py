"""Portföy testi API'si (07.12, Yağız isteği): birden çok strateji aynı hesapta, ortak sermayeyle.

`POST /api/strategy/portfolio` `{"sleeves": [{"code", "universe" | "symbol", "weight"?}, …], "cost_bps",
"assumptions", "risk"}`: her strateji ("kol") kendi listesinde ya da sembolünde çalışır, sermayenin kendi payını
kullanır (`vela.engine.multi_strategy`). Yanıt: hesabın sonucu, her kolun tek başına sonucu (aynı dönem, aynı
varsayımlar), kolların günlük getiri korelasyonu ve birbirine çok benzeyen çiftler.

- Toplu test gibi: sadece kendi sayfamızdan, sadece geliştirme dönemi, endeks listesinde eski üyeler üye oldukları
  günlerle, varsayımlar (maliyet, açığa satış, USD, faiz, ertesi gün açılışı) ve risk kuralları aynı yardımcılarla.
  Zarar kes ve boyut her sembolde; azami düşüş sınırı bütün hesapta.
- Gün içi emirler (G-1450): kodda `emir(...)` ya da Risk penceresinde. Emirli kol ortak dönemin ilk gününden, tek testteki
  gibi yürütülür ve hesap o zaman günün adımlarında hesaplanır (`vela.web.portfolio_steps`); emirsiz karma eskisi gibi.
- Dönem bütün kolların ortak dönemidir (en geç başlayan kolun ilk gününden); kollar aynı günlerde karşılaştırılır.
- Her kol bir deneme sayılır (kaynak "ekran").
- Geçmiş sayfasına yazılmaz (geçmiş tek strateji kayıtları tutar).
"""

import sqlite3
from functools import partial
from typing import Callable

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

import vela.ui.watchlists as watchlists
from vela.engine.multi_strategy import (HIGH_CORRELATION, combine_weights, normalize_allocation, return_correlation,
                                        similar_pairs, sleeve_weights)
from vela.engine.mixed_cash import earned, fx_table, with_slots
from vela.engine.shorting import collateral_gain, fx_moves
from vela.engine.orders import add_summaries
from vela.engine.risk import halt_on_drawdown
from vela.engine.portfolio import align_closes, cost_rates, equal_weight, run_portfolio
from vela.indicators.coverage import flat_notes, late_notes, roll_notes
from vela.metrics import finite_or_none, hit_rate, trade_count
from vela.metrics.trades import net_trade_returns, profit_factor
from vela.research import bars
from vela.research.chance import screen_chance
from vela.research.evaluate import members_only, weekly_points
from vela.results.db import UNCOUNTED_NOTE, log_screen_trials, save_sleeve_symbols, screen_trials
from vela.strategies import sandbox
from vela.strategies.sandbox import run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, limited_positions, portfolio_cost,
                                  short_interest_notes, symbol_notes)
from vela.web.baskets_api import register_basket_routes
from vela.web.order_measure import IN_CODE_AND_WINDOW, NO_ORDERS, OrderSteps, order_notes, order_steps, used_orders
from vela.web.portfolio_steps import DayGrid, StepGrid
from vela.web.portfolio_measure import (collateral_fx, lag_for_execution, measured_frame, period_cash, period_inflation,
                                        short_interest_symbols, summary_metrics)
from vela.web.real_returns import real_return
from vela.web.universe import load_development, lookahead_found, survivorship_text, universe
from vela.web.risk_settings import RiskSettings, risk_notes, risk_summary, sized_positions
from vela.web.strategy_support import check_supported
import vela.data.fundamentals_pit as fundamentals_pit

MAX_SLEEVES = 8
MIXED_FILLS = "Emirli stratejilerde işlem ertesi günün açılışından yapıldı; emirsizlerde ertesi günün kapanışından."
MAX_SYMBOLS = 900  # bütün kollardaki farklı sembol sayısı (toplu testle aynı sınır)


class Sleeve(BaseModel):
    """Portföydeki bir strateji: kodu, nerede çalışacağı (izleme listesi ya da tek sembol) ve isteğe bağlı payı."""
    code: str = Field(min_length=1, max_length=MAX_CODE)
    universe: str | None = None
    symbol: str | None = Field(default=None, max_length=40)
    weight: float | None = Field(default=None, gt=0, le=100)

    @model_validator(mode="after")
    def _one_target(self):
        if (self.universe is None) == (self.symbol is None):
            raise ValueError("Her strateji için ya bir liste ya da bir sembol seçilmeli.")
        return self

    @property
    def target(self) -> str:
        return self.universe if self.universe is not None else self.symbol


class PortfolioTest(BaseModel):
    """Portföy testi isteği."""
    sleeves: list[Sleeve] = Field(min_length=2, max_length=MAX_SLEEVES)
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    assumptions: Assumptions = Assumptions()
    risk: RiskSettings = RiskSettings()


def diversification(sleeves: list[dict], matrix: list[list[float | None]]) -> dict:
    """Kolların tek başına ortalama/en iyi Sharpe'ı, düşüşleri ve ortalama korelasyonu (hesapla karşılaştırmak için)."""
    sharpes = [sleeve["metrics"]["sharpe"] for sleeve in sleeves if sleeve["metrics"]["sharpe"] is not None]
    drawdowns = [sleeve["metrics"]["max_drawdown"] for sleeve in sleeves if sleeve["metrics"]["max_drawdown"] is not None]
    pairs = [value for i, row in enumerate(matrix) for j, value in enumerate(row) if j > i and value is not None]
    return {
        "average_sharpe": float(np.mean(sharpes)) if sharpes else None,
        "best_sharpe": max(sharpes) if sharpes else None,
        "average_drawdown": float(np.mean(drawdowns)) if drawdowns else None,
        "worst_drawdown": min(drawdowns) if drawdowns else None,
        "average_correlation": finite_or_none(np.nanmean(pairs or [np.nan])),
    }


def sleeve_targets(sleeves: list[Sleeve]) -> tuple[list[dict], pd.DataFrame | None]:
    """Her kolun sembolleri, bugünkü üyeleri, endeksi ve üyelik kuralı; bir de okunan üyelik değişiklikleri."""
    lists = watchlists.load_watchlists()
    events = None
    targets: list[dict] = []
    for sleeve in sleeves:
        if sleeve.symbol is not None:
            targets.append({"symbols": [sleeve.symbol], "current": {sleeve.symbol}, "index": None, "member": None})
            continue
        members = universe(sleeve.universe, lists, events)  # üyelik değişiklikleri bir kez okunur
        events = members.events if members.index else events
        targets.append({"symbols": members.symbols, "current": members.current, "index": members.index,
                        "member": members.member})
    return targets, events


def refusal(sentence: str, reasons: dict[str, str], keys: list[str]) -> HTTPException:
    """G-1532: 400 cevabı; cümle ve `keys`teki ilk neden (başka farklı neden varsa sayısı); neden yoksa sadece cümle."""
    found = list(dict.fromkeys(reasons[key] for key in keys if key in reasons))
    if not found:
        return HTTPException(400, f"{sentence}.")
    return HTTPException(400, f"{sentence}: {found[0]}" + (f" (ve {len(found) - 1} hata daha)" if len(found) > 1 else ""))


def run_sleeve(number: int, sleeve: Sleeve, own: dict[str, pd.DataFrame], run_code: Callable) -> tuple[dict, str]:
    """Kolun kodunu kendi mumunda çalıştırır (G-1772): (sonuç, mum); çalışmazsa 400."""
    try:
        timeframe = bars.daily_or_weekly(None, sleeve.code)
        return bars.batch_runner(run_code, timeframe)(sleeve.code, own), timeframe
    except ValueError as exc:
        raise HTTPException(400, f"{number}. strateji: {exc}") from None


def sleeve_notes(number: int, timeframe: str) -> list[str]:
    if timeframe == bars.DAILY:
        return []
    return [f"{number}. strateji haftalık mumla çalıştı: karar haftanın son işlem gününün kapanışında verilir."]


def common_period(frames: dict[str, pd.DataFrame], sleeve_positions: list[dict], default_start: pd.Timestamp | None,
                  start_note: str | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Ortak dönemin kapanışları (en geç başlayan kolun ilk gününden en erken biten kolun son gününe) ve notları."""
    closes, notes = align_closes(frames), []
    starts, ends = [], []
    for positions in sleeve_positions:
        has_data = closes[list(positions)].notna().any(axis=1)
        starts.append(has_data.idxmax())
        ends.append(max(frames[symbol].index[-1] for symbol in positions))
    start, end = max(starts), min(ends)
    if default_start is not None and start < default_start <= end:  # G-1162
        start = default_start
        notes.append(start_note)
    closes = closes.loc[start:end]
    if len(closes) < 2:
        raise HTTPException(400, "Stratejilerin ortak dönemi yok: listelerin verileri aynı yıllarda değil.")
    if len(set(starts)) > 1 and start == max(starts):
        notes.append(f"Dönem bütün stratejilerin verisi olan {start.date().isoformat()} tarihinde başladı.")
    return closes, notes


def run_sleeve_orders(sleeve_orders: list[dict], sleeve_positions: list[dict], frames: dict[str, pd.DataFrame],
                      development: dict[str, pd.DataFrame], start: pd.Timestamp, end: pd.Timestamp,
                      body: PortfolioTest) -> list[dict[str, OrderSteps]]:
    """Kol başına sembol → emirlerin dönemdeki sonucu (G-1450); emirsiz kolda boş."""
    stepped = []
    for orders, positions in zip(sleeve_orders, sleeve_positions):
        done = {}
        for symbol, (order, fresh) in orders.items():
            close = frames[symbol]["close"].loc[start:end]
            if len(close):
                done[symbol] = order_steps(development[symbol].loc[close.index], close, positions[symbol].loc[close.index], symbol,
                                           order, fresh, "kapanis", body.assumptions, development[symbol], body.risk)
        stepped.append(done)
    return stepped


def order_report(stepped: list[dict[str, OrderSteps]], sleeve_orders: list[dict], halted: pd.Timestamp | None,
                 assumptions: Assumptions) -> tuple[dict | None, list[str]]:
    """Bütün kolların emir sayıları ve notları; `halted`: hesap durdurulduysa sayım o güne kadardır."""
    ordered = [item if halted is None else item.halted(halted) for done in stepped for item in done.values()]
    if not ordered:
        return None, []
    summary = add_summaries([item.run.summary() for item in ordered])
    used = set().union(*(used_orders(order) for orders in sleeve_orders for order, _ in orders.values()))
    mixed = [MIXED_FILLS] if assumptions.execution == "next_open" and not all(stepped) else []
    return summary, mixed + order_notes(summary, used, symbols=len(ordered), bad_opens=max(item.skipped for item in ordered))


def correlations(returns: dict[int, pd.Series]) -> tuple[list[list[float | None]], list[dict], list[str]]:
    """Kolların günlük getiri korelasyonu, birbirine benzeyen çiftler ve notu."""
    corr = return_correlation(pd.DataFrame(returns).iloc[1:])
    similar = [{**pair, "a": int(pair["a"]), "b": int(pair["b"])} for pair in similar_pairs(corr)]
    high = sum(pair["level"] == "yuksek" for pair in similar)
    notes = [f"{high} strateji çifti çok benzer (korelasyon ≥ {HIGH_CORRELATION:g}): aynı günlerde "
             "birlikte kazanıp kaybediyorlar; birlikte tutmak riski azaltmaz."] if high else []
    return [[finite_or_none(value) for value in row] for row in corr.to_numpy()], similar, notes


def rule_notes(body: PortfolioTest, locked: set, blocked: set, halted: pd.Timestamp | None, costs: str | None) -> list[str]:
    """Piyasa kuralları, maliyet, para birimi ve risk kurallarının notları."""
    notes = []
    if locked:
        notes.append(f"Tavan/taban kuralı: {len(locked)} sembolde kilitli günde alım ya da satım yapılamadı; "
                     "işlem ertesi güne kaldı.")
    if blocked:
        notes.append(f"BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı: {len(blocked)} sembolde "
                     "kısa pozisyon nakitte beklendi.")
    if costs:
        notes.append(costs)
    if body.assumptions.currency != "local":
        notes.append(f"Sonuçlar {body.assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
    if body.assumptions.borrow_bps:
        notes.append("Karma testi ödünç maliyetini içermez.")
    return notes + (risk_notes(body.risk, None, halted) if body.risk.active else [])


def pooled_profit_factor(closes: pd.DataFrame, weights: list[pd.DataFrame], costs, fx: pd.DataFrame | None = None) -> float | None:
    """G-1460: kâr faktörü, toplu testin portföy özetindeki gibi (net getiri sermayeye katkıdır). Birden çok tablo
    verilirse işlemler ayrı sayılır (hesapta: her stratejinin payına düşen ağırlıklar; "İşlem" sayısıyla aynı işlemler)."""
    rate, prices = cost_rates(costs, closes), closes.to_numpy(dtype=float)
    account = sum(table.to_numpy(dtype=float) for table in weights)
    growth = 1.0 + np.sum(account[:-1] * np.nan_to_num(prices[1:] / prices[:-1] - 1.0), axis=1)
    if fx is not None:  # açığa satışın teminatı (G-2279), motordaki gibi payların kaymasına da girer
        growth += collateral_gain(account, account, fx_moves(fx.to_numpy(dtype=float))).sum(axis=1)
    return profit_factor(np.concatenate([net_trade_returns(closes, table, rate, growth=growth, fx=fx) for table in weights]))


def pooled_hit_rate(closes: pd.DataFrame, sleeves: list[dict[str, pd.Series]], fx: pd.DataFrame | None = None) -> float | None:
    """G-1460: kolların bütün işlemlerinde maliyetsiz isabet oranı; işlem yoksa None."""
    wins = trades = 0
    for positions in sleeves:
        for symbol, series in positions.items():
            close = closes[symbol].dropna()
            held = series.reindex(close.index).ffill().fillna(0.0)
            if count := trade_count(held):
                wins, trades = wins + hit_rate(close, held, None if fx is None else fx[symbol].reindex(close.index)) * count, trades + count
    return wins / trades if trades else None


def pooled_ratios(closes: pd.DataFrame, weights: list[pd.DataFrame], sleeves: list[dict[str, pd.Series]], costs,
                  fx: pd.DataFrame | None = None) -> dict:
    """G-1460: kâr faktörü ve isabet oranı, fiyatların günlerinde ya da adımlarında. `trades`: kolların işlem sayısı."""
    return {"profit_factor": pooled_profit_factor(closes, weights, costs, fx), "hit_rate": pooled_hit_rate(closes, sleeves, fx),
            "trades": int(sum(trade_count(series) for positions in sleeves for series in positions.values()))}


def log_sleeves(results_db: str, names: list[str], sleeves: list[Sleeve], symbols: list[list[str]], first_day: str, last_day: str) -> list[str]:
    """Her kol bir deneme sayılır, `symbols`: ölçüldüğü semboller (G-2256); yazılamazsa sonuca eklenecek not döner."""
    try:
        save_sleeve_symbols(results_db, [(sleeve.code, own) for sleeve, own in zip(sleeves, symbols)])
    except (sqlite3.Error, OSError):
        return [UNCOUNTED_NOTE]
    return log_screen_trials(results_db, [
        {"ticker": sleeve.target, "strategy": f"python:{name}", "params": {},
         "start": first_day, "end": last_day, "period": "gelistirme", "source": "ekran"}
        for name, sleeve in zip(names, sleeves)])


def mix_chance(results_db: str, body: PortfolioTest, targets: list[dict], sleeves: list[dict], equity: pd.Series,
               benchmark: pd.Series, idle: pd.Series | None) -> dict | None:
    """G-960: karmanın şans olasılığı. Hesap ve tek başına her kol ayrı denemedir; kolların `hold`u (al-tut eğrisi, boştaki
    paranın getirisi) burada alınır, cevaba girmez."""
    common = {"cost_bps": body.cost_bps, "assumptions": body.assumptions.model_dump(), "risk": body.risk.model_dump()}
    own = [{"code": sleeve.code, "symbols": sorted(target["symbols"]), **common} for sleeve, target in zip(body.sleeves, targets)]
    account = {"sleeves": own, "weights": [sleeve["weight"] for sleeve in sleeves]}
    return screen_chance(results_db, account, weekly_points(equity), weekly_points(benchmark), idle,
                         others=[(key, sleeve["curve"], *sleeve.pop("hold")) for key, sleeve in zip(own, sleeves)])


def register_portfolio_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                              prefetch: Callable[[list[str]], None] = lambda symbols: None,
                              check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Portföy testi yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu sembollerde çalıştıran fonksiyon."""
    register_basket_routes(app, read_daily=read_daily, prefetch=prefetch, check_own_page=check_own_page)  # Uzun Vade sepetleri
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily, orders=True)
    warm = runner is None  # gerçek çalıştırıcı: her kol ayrı süreçte; kalan kolların süreçleri önceden açılır (G-246)

    @app.post("/api/strategy/portfolio")
    def strategy_portfolio(request: Request, body: PortfolioTest) -> dict:  # async değil: test sunucuyu bekletmesin
        try:
            return portfolio_test(request, body)
        finally:
            if warm:
                sandbox.release_extra()  # yarıda kesilen istekte kullanılmayan süreçler kapanır

    def portfolio_test(request: Request, body: PortfolioTest) -> dict:
        check_own_page(request)
        for number, sleeve in enumerate(body.sleeves, start=1):
            try:
                check_supported(sleeve.code, "karma")
                fundamentals_pit.want(sleeve.code)  # G-285
            except ValueError as exc:
                raise HTTPException(400, f"{number}. strateji: {exc}") from None
        try:
            allocation = normalize_allocation({index: sleeve.weight for index, sleeve in enumerate(body.sleeves)})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

        # 1) Kolların sembolleri (endeks listesinde eski üyeler de; toplu testteki gibi).
        targets, events = sleeve_targets(body.sleeves)
        unique = list(dict.fromkeys(symbol for target in targets for symbol in target["symbols"]))
        if len(unique) > MAX_SYMBOLS:
            raise HTTPException(400, f"Karma testi en fazla {MAX_SYMBOLS} farklı sembolle yapılır ({len(unique)}).")

        # 2) Veri: her sembol bir kez okunur; sadece geliştirme dönemi.
        loaded = load_development(read_daily, unique, prefetch, "Hiçbir sembolün verisi yüklenemedi.",
                                  currency=body.assumptions.currency)
        development = loaded.development

        # 3) Her kolun pozisyonları (kod kendi sembollerinde çalışır), üyelik, risk kuralları, açığa satış kısıtı.
        notes: list[str] = []
        errors: dict[str, str] = {}
        names: list[str] = []
        sleeve_positions: list[dict[str, pd.Series]] = []
        sleeve_orders: list[dict] = []  # G-1450: kolun sembol → (emirler, giriş koşulunun yenilendiği günler); emirsiz kolda boş
        measured_frames: dict[str, pd.DataFrame] = {}
        timeframes: list[str] = []
        per_symbol = body.assumptions.model_copy(update={"cash": "none"})  # faiz portföy düzeyinde hesaplanır
        lookahead = False
        late_series: list[dict] = []  # G-1161
        blocked = set()
        locked = set()  # tavan/taban yüzünden işlemi ertesi güne kalan semboller (G-169)
        for number, (sleeve, target) in enumerate(zip(body.sleeves, targets), start=1):
            own = {symbol: development[symbol] for symbol in target["symbols"] if symbol in development}
            if not own:
                raise refusal(f"{number}. strateji ({sleeve.target}): geliştirme döneminde veri yok", {**loaded.failed, **loaded.late}, target["symbols"])
            if warm:
                sandbox.prewarm(len(body.sleeves) - number + 1)
            result, timeframe = run_sleeve(number, sleeve, own, run_code)
            names.append(str(result["name"]))
            timeframes.append(timeframe)
            notes += sleeve_notes(number, timeframe)
            for symbol, text in (result.get("errors") or {}).items():
                errors[f"{number}. {symbol}"] = text
            lookahead = lookahead or lookahead_found(result)
            late_series.append(result.get("late_series") or {})
            in_code = result.get("orders")
            if in_code and body.risk.has_exits:
                raise HTTPException(400, f"{number}. strateji: {IN_CODE_AND_WINDOW}")
            by_orders, orders = bool(in_code) or body.risk.intraday, {}
            positions = {}
            for symbol, series in result["positions"].items():
                if in_code and symbol not in in_code:
                    errors[f"{number}. {symbol}"] = NO_ORDERS
                    continue
                if target["member"]:
                    series = series.where(target["member"](symbol, series.index).to_numpy(), 0.0)
                if body.risk.active and not by_orders:  # emirli kolda boyut da emirlerle birlikte uygulanır
                    series, _ = sized_positions(own[symbol], series, body.risk)
                try:
                    if symbol not in measured_frames:
                        measured_frames[symbol] = measured_frame(own[symbol], symbol, per_symbol, read_daily)
                except ValueError as exc:
                    errors[f"{number}. {symbol}"] = str(exc)
                    continue
                series, short_note = allowed_positions(series.loc[measured_frames[symbol].index], symbol,
                                                       body.assumptions)
                if short_note:
                    blocked.add(symbol)
                if by_orders:  # G-1450: ortak dönem belli olunca yürütülür; tavan/taban orada
                    orders[symbol] = (in_code[symbol] if in_code else body.risk.orders(own[symbol]),
                                      (result.get("fresh") or {}).get(symbol))
                    positions[symbol] = series
                    continue
                series, limit_note = limited_positions(series, own[symbol], symbol, body.assumptions,
                                                       portfolio=True)  # G-169
                if limit_note:
                    locked.add(symbol)
                positions[symbol] = series
            if not positions:
                raise refusal(f"{number}. strateji ({sleeve.target}) hiçbir sembolde çalışmadı", errors, [f"{number}. {s}" for s in target["symbols"]])
            sleeve_orders.append(orders)
            lagged, lag_notes = (positions, []) if by_orders else lag_for_execution(positions, body.assumptions)
            notes += [text for text in lag_notes if text not in notes]
            sleeve_positions.append(lagged)

        # 4) Ortak dönem; emirli kollar tek testteki gibi onun ilk gününden başlar: ilk alım o günün kapanışında.
        closes, period_notes = common_period(measured_frames, sleeve_positions, loaded.start, loaded.start_note)
        start, end = closes.index[0], closes.index[-1]
        notes[:0] = period_notes
        stepped = run_sleeve_orders(sleeve_orders, sleeve_positions, measured_frames, development, start, end, body)
        locked |= {symbol for done in stepped for symbol, item in done.items() if item.run.postponed}
        flat = flat_notes({s: frame.loc[:end] for s, frame in measured_frames.items()}, start) + roll_notes(measured_frames)
        notes[:0] = dict.fromkeys([note for late in late_series for note in late_notes(late, start)] + flat)
        costs = portfolio_cost(measured_frames, body.cost_bps, body.assumptions, read_daily, development)
        cash_returns, risk_free, cash_notes, cash_frames = period_cash(measured_frames, closes.index, body.assumptions,
                                                                       read_daily)
        notes += cash_notes + symbol_notes(closes.columns)
        futures, fx = short_interest_symbols(closes.columns), collateral_fx(measured_frames, development, body.assumptions, cash_returns)
        for positions in sleeve_positions:
            notes += [text for text in short_interest_notes(positions, body.assumptions) if text not in notes]

        base = risk_free if risk_free is not None else cash_returns

        def benchmark_run(weights: pd.DataFrame) -> pd.DataFrame:
            return run_portfolio(closes, weights, cost_bps=costs, cash_returns=with_slots(cash_returns, weights),
                                 short_interest=futures)

        # 5) Her kol tek başına (bütün sermaye) ve hesap (paylarla birlikte). Emir varsa günün adımlarında (G-1450).
        grid = StepGrid(closes, stepped, fx) if any(stepped) else DayGrid(closes)
        daily_positions = [{symbol: series.loc[start:end] for symbol, series in positions.items()}
                           for positions in sleeve_positions]

        def run(prices: pd.DataFrame, weights: pd.DataFrame, slots: pd.DataFrame) -> pd.DataFrame:
            return grid.daily(run_portfolio(prices, weights, cost_bps=costs,
                                            cash_returns=with_slots(grid.cash(cash_returns, prices.index), slots),
                                            short_interest=futures, fx=fx_table(fx, prices)))

        def held_by_sleeve(index: int, halted: pd.Timestamp | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
            """Kolun hesaptaki ağırlıkları, payları (boştaki para, G-1400) ve pozisyonları, hesabın günlerinde ya da
            adımlarında. `halted`: azami düşüş sınırının aşıldığı gün; o kapanışta çıkılır, sonrası nakittir."""
            chosen = grid.account_positions(index, daily_positions[index], halted)
            # G-1032: pay da al-tut da kolun o günkü üyelerine dağıtılır
            counted = members_only(grid.account[list(chosen)], targets[index]["member"], chosen)
            return (sleeve_weights(counted.reindex(columns=closes.columns), chosen),
                    equal_weight(counted).reindex(columns=closes.columns, fill_value=0.0), chosen)

        weights, slots, held_in, benchmarks, sleeves_out, returns = {}, {}, {}, {}, [], {}
        for index in range(len(sleeve_positions)):
            own = [symbol for symbol in closes.columns if symbol in daily_positions[index]]
            member = targets[index]["member"]
            weights[index], slots[index], held_in[index] = held_by_sleeve(index)
            benchmarks[index] = equal_weight(members_only(closes[own], member).reindex(columns=closes.columns))
            prices, chosen = grid.sleeve(index, daily_positions[index], own)
            counted = members_only(prices, member, chosen)
            own_slots = equal_weight(counted).reindex(columns=closes.columns, fill_value=0.0)
            own_weights = sleeve_weights(counted, chosen)
            alone = run(prices, own_weights, own_slots)
            bench = benchmark_run(benchmarks[index])
            sleeve_base = earned(with_slots(base, benchmarks[index]))
            idle = earned(with_slots(cash_returns, grid.at_close(own_slots)))
            returns[index] = alone["returns"] - (idle if cash_returns is not None else 0.0)
            sleeves_out.append({
                "name": names[index],
                "target": body.sleeves[index].target, "timeframe": timeframes[index],
                "weight": allocation[index], "symbols": len(sleeve_positions[index]),
                "metrics": {**summary_metrics(alone["equity"], sleeve_base),
                            **pooled_ratios(prices, [own_weights[own]], [chosen], costs, fx_table(fx, prices))},
                "benchmark": summary_metrics(bench["equity"], sleeve_base),
                "curve": weekly_points(alone["equity"]),
                "hold": (weekly_points(bench["equity"]), earned(with_slots(cash_returns, benchmarks[index]))),  # `mix_chance` alır
            })

        shared, held = combine_weights(slots, allocation), combine_weights(benchmarks, allocation)
        sharpe_base = earned(with_slots(base, held))
        account = run(grid.account, combine_weights(weights, allocation), shared)
        halted, without = None, None
        if body.risk.active and body.risk.max_drawdown_pct is not None:
            without = {key: value for key, value in summary_metrics(account["equity"], sharpe_base).items()
                       if key in ("total_return", "sharpe", "max_drawdown")}
            halted = halt_on_drawdown(account["equity"], account["equity"], body.risk.max_drawdown_pct)[1]
            if halted is not None:
                for index in weights:
                    weights[index], _, held_in[index] = held_by_sleeve(index, halted)
                account = run(grid.account, combine_weights(weights, allocation), shared)
        account_bench = benchmark_run(held)
        portfolio = {**summary_metrics(account["equity"], sharpe_base),
                     **pooled_ratios(grid.account, [weights[i] * allocation[i] for i in weights], list(held_in.values()), costs, fx_table(fx, grid.account)),
                     "trades": sum(sleeve["metrics"]["trades"] for sleeve in sleeves_out)}
        benchmark = summary_metrics(account_bench["equity"], sharpe_base)
        order_summary, order_texts = order_report(stepped, sleeve_orders, halted, body.assumptions)
        notes += order_texts

        # 6) Korelasyon ve benzer çiftler (getiri faizin üstündeki kısım; boştaki nakit ortak faiz kazanmasın).
        matrix, similar, similar_notes = correlations(returns)
        notes += similar_notes

        # 7) Notlar, reel getiri, denemeler.
        notes += rule_notes(body, locked, blocked, halted,
                            cost_note(list(measured_frames), body.assumptions, costs if isinstance(costs, dict) else None))
        survivors = [survivorship_text(target["index"], start, events, loaded.frames, target["current"])
                     for target in targets if target["index"]]
        notes += (survivors := list(dict.fromkeys(filter(None, survivors))))
        notes.append("Paylar her gün eşitlenir, bunun maliyeti düşülür. İki strateji aynı sembolde ters işlem "
                     "yaparsa hesapta netleşir; işlem ve maliyet olmaz.")
        real_info, real_note = period_inflation(closes.index, cash_frames or measured_frames, body.assumptions)
        inflation = real_info["inflation"] if real_info else None
        portfolio["real_total_return"] = real_return(portfolio["total_return"], inflation)
        benchmark["real_total_return"] = real_return(benchmark["total_return"], inflation)
        if real_info is None:
            notes.append(real_note)
        first_day, last_day = closes.index[0].date().isoformat(), closes.index[-1].date().isoformat()
        notes += log_sleeves(results_db, names, body.sleeves, [list(positions) for positions in sleeve_positions], first_day, last_day)

        return {
            "chance": mix_chance(results_db, body, targets, sleeves_out, account["equity"], account_bench["equity"],
                                 earned(with_slots(cash_returns, held))),
            "sleeves": sleeves_out,
            "portfolio": portfolio,
            "benchmark": benchmark,
            "correlation": {"names": names, "matrix": matrix},
            "similar": similar,
            "diversification": diversification(sleeves_out, matrix),
            "curves": {"portfolio": weekly_points(account["equity"]), "benchmark": weekly_points(account_bench["equity"]),
                       "sleeves": [sleeve.pop("curve") for sleeve in sleeves_out]},
            "period": "gelistirme",
            "cutoff": loaded.boundary.date().isoformat(),
            "start": first_day,
            "end": last_day,
            "cost_bps": body.cost_bps,
            "assumptions": body.assumptions.model_dump(),
            "risk": risk_summary(body.risk, None, halted, without),
            "orders": order_summary,  # G-1450: bütün kolların emir sayıları; emir yoksa None
            "notes": notes,
            "survivorship": survivors[0] if survivors else None,  # G-360: sayfada ayrı uyarı kutusunda
            "errors": errors,
            "failed": loaded.failed,
            "lookahead": lookahead,
            "trials": screen_trials(results_db, "gelistirme"),
        }
