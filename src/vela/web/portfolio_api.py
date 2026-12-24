"""Portföy testi API'si (07.12, Yağız isteği): birden çok strateji aynı hesapta, ortak sermayeyle.

`POST /api/strategy/portfolio` `{"sleeves": [{"code", "universe" | "symbol", "weight"?}, …], "cost_bps",
"assumptions", "risk"}`: her strateji ("kol") kendi listesinde ya da sembolünde çalışır, sermayenin kendi payını
kullanır (`vela.engine.multi_strategy`). Yanıt: hesabın sonucu, her kolun tek başına sonucu (aynı dönem, aynı
varsayımlar), kolların günlük getiri korelasyonu ve birbirine çok benzeyen çiftler.

- Toplu test gibi: sadece kendi sayfamızdan, sadece geliştirme dönemi, endeks listesinde eski üyeler üye oldukları
  günlerle, varsayımlar (maliyet, açığa satış, USD, faiz, ertesi gün açılışı) ve risk kuralları aynı yardımcılarla.
  Zarar kes ve boyut her sembolde; azami düşüş sınırı bütün hesapta.
- Dönem bütün kolların ortak dönemidir (en geç başlayan kolun ilk gününden); kollar aynı günlerde karşılaştırılır.
- Her kol bir deneme sayılır (kaynak "ekran").
- Geçmiş sayfasına yazılmaz (geçmiş tek strateji kayıtları tutar).
"""

from functools import partial
from typing import Callable

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

import vela.ui.watchlists as watchlists
from vela.engine.multi_strategy import (HIGH_CORRELATION, combine_weights, normalize_allocation, return_correlation,
                                        similar_pairs, sleeve_weights)
from vela.engine.mixed_cash import earned, with_slots
from vela.engine.portfolio import align_closes, cost_rates, equal_weight, run_portfolio
from vela.data.history import DEFAULT_START_NOTE
from vela.indicators.coverage import flat_notes, late_notes
from vela.metrics import finite_or_none, hit_rate, trade_count
from vela.metrics.trades import net_trade_returns, profit_factor
from vela.research.evaluate import members_only, weekly_points
from vela.results.db import log_screen_trials, screen_trials
from vela.strategies import sandbox
from vela.strategies.sandbox import check_code, run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, limited_positions, portfolio_cost,
                                  short_interest_notes)
from vela.web.portfolio_measure import (lag_for_execution, measured_frame, period_cash, period_inflation,
                                        short_interest_symbols, summary_metrics)
from vela.web.real_returns import real_return
from vela.web.universe import load_development, lookahead_found, survivorship_text, universe
from vela.web.risk_settings import RiskSettings, limit_drawdown, risk_notes, risk_summary, sized_positions
import vela.data.fundamentals_pit as fundamentals_pit

MAX_SLEEVES = 8
MAX_SYMBOLS = 900  # bütün kollardaki farklı sembol sayısı (toplu testle aynı sınır)
NO_INTRADAY = ("Karma testinde gün içinde gerçekleşen emirler henüz ölçülmüyor. Risk penceresinde zarar kesi "
               "\"günlük kapanışta\" yap; kâr al, takip eden stop ve limitli girişi boşalt.")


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



def pooled_profit_factor(closes: pd.DataFrame, weights: list[pd.DataFrame], costs) -> float | None:
    """G-1460: kâr faktörü, toplu testin portföy özetindeki gibi (net getiri sermayeye katkıdır). Birden çok tablo
    verilirse işlemler ayrı sayılır (hesapta: her stratejinin payına düşen ağırlıklar; "İşlem" sayısıyla aynı işlemler)."""
    rate = cost_rates(costs, closes)
    return profit_factor(np.concatenate([net_trade_returns(closes, table, rate) for table in weights]))


def pooled_hit_rate(closes: pd.DataFrame, sleeves: list[dict[str, pd.Series]]) -> float | None:
    """G-1460: kolların bütün işlemlerinde maliyetsiz isabet oranı; işlem yoksa None."""
    wins = trades = 0
    for positions in sleeves:
        for symbol, series in positions.items():
            close = closes[symbol].dropna()
            held = series.reindex(close.index).ffill().fillna(0.0)
            if count := trade_count(held):
                wins, trades = wins + hit_rate(close, held) * count, trades + count
    return wins / trades if trades else None


def pooled_ratios(closes: pd.DataFrame, weights: list[pd.DataFrame], sleeves: list[dict[str, pd.Series]], costs,
                  halted: pd.Timestamp | None = None) -> dict:
    """G-1460: kâr faktörü ve isabet oranı; azami düşüş sınırı aşıldıysa (`halted`) sonraki işlemler sayılmaz.
    `trades`: kolların işlem sayısı."""
    if halted is not None:
        weights = [table[table.index < halted].reindex(table.index, fill_value=0.0) for table in weights]
        sleeves = [{symbol: series.where(series.index < halted, 0.0) for symbol, series in positions.items()}
                   for positions in sleeves]
    return {"profit_factor": pooled_profit_factor(closes, weights, costs), "hit_rate": pooled_hit_rate(closes, sleeves),
            "trades": int(sum(trade_count(series) for positions in sleeves for series in positions.values()))}


def register_portfolio_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                              prefetch: Callable[[list[str]], None] = lambda symbols: None,
                              check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Portföy testi yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu sembollerde çalıştıran fonksiyon."""
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily)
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
        if body.risk.intraday:
            raise HTTPException(400, NO_INTRADAY)
        for number, sleeve in enumerate(body.sleeves, start=1):
            try:
                check_code(sleeve.code)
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
        measured_frames: dict[str, pd.DataFrame] = {}
        per_symbol = body.assumptions.model_copy(update={"cash": "none"})  # faiz portföy düzeyinde hesaplanır
        lookahead = False
        late_series: list[dict] = []  # G-1161
        blocked = set()
        locked = set()  # tavan/taban yüzünden işlemi ertesi güne kalan semboller (G-169)
        for number, (sleeve, target) in enumerate(zip(body.sleeves, targets), start=1):
            own = {symbol: development[symbol] for symbol in target["symbols"] if symbol in development}
            if not own:
                raise HTTPException(400, f"{number}. strateji ({sleeve.target}): geliştirme döneminde veri yok.")
            if warm:
                sandbox.prewarm(len(body.sleeves) - number + 1)
            try:
                result = run_code(sleeve.code, own)
            except ValueError as exc:
                raise HTTPException(400, f"{number}. strateji: {exc}") from None
            names.append(str(result["name"]))
            for symbol, text in (result.get("errors") or {}).items():
                errors[f"{number}. {symbol}"] = text
            lookahead = lookahead or lookahead_found(result)
            late_series.append(result.get("late_series") or {})
            positions = {}
            for symbol, series in result["positions"].items():
                if target["member"]:
                    series = series.where(target["member"](symbol, series.index).to_numpy(), 0.0)
                if body.risk.active:
                    series, _ = sized_positions(own[symbol], series, body.risk)
                try:
                    if symbol not in measured_frames:
                        measured_frames[symbol] = measured_frame(own[symbol], symbol, per_symbol, read_daily)
                except ValueError as exc:
                    errors[f"{number}. {symbol}"] = str(exc)
                    continue
                series, short_note = allowed_positions(series.loc[measured_frames[symbol].index], symbol,
                                                       body.assumptions)
                series, limit_note = limited_positions(series, own[symbol], symbol, body.assumptions,
                                                       portfolio=True)  # G-169
                if short_note:
                    blocked.add(symbol)
                if limit_note:
                    locked.add(symbol)
                positions[symbol] = series
            if not positions:
                raise HTTPException(400, f"{number}. strateji ({sleeve.target}) hiçbir sembolde çalışmadı.")
            lagged, lag_notes = lag_for_execution(positions, body.assumptions)
            notes += [text for text in lag_notes if text not in notes]
            sleeve_positions.append(lagged)

        # 4) Ortak dönem: en geç başlayan kolun ilk gününden en erken biten kolun son gününe.
        closes = align_closes(measured_frames)
        starts, ends = [], []
        for positions in sleeve_positions:
            own_closes = closes[list(positions)]
            has_data = own_closes.notna().any(axis=1)
            starts.append(has_data.idxmax())
            ends.append(max(measured_frames[symbol].index[-1] for symbol in positions))
        start, end = max(starts), min(ends)
        if loaded.start is not None and start < loaded.start <= end:  # G-1162
            start = loaded.start
            notes.insert(0, DEFAULT_START_NOTE)
        closes = closes.loc[start:end]
        if len(closes) < 2:
            raise HTTPException(400, "Stratejilerin ortak dönemi yok: listelerin verileri aynı yıllarda değil.")
        if len(set(starts)) > 1 and start == max(starts):
            notes.append(f"Dönem bütün stratejilerin verisi olan {start.date().isoformat()} tarihinde başladı.")

        notes[:0] = dict.fromkeys([note for late in late_series for note in late_notes(late, start)]
                                  + flat_notes({s: frame.loc[:end] for s, frame in measured_frames.items()}, start))
        costs = portfolio_cost(measured_frames, body.cost_bps, body.assumptions, read_daily, development)
        cash_returns, risk_free, cash_notes, cash_frames = period_cash(measured_frames, closes.index, body.assumptions,
                                                                       read_daily)
        notes += cash_notes
        futures = short_interest_symbols(closes.columns)
        for positions in sleeve_positions:
            notes += [text for text in short_interest_notes(positions, body.assumptions) if text not in notes]

        base = risk_free if risk_free is not None else cash_returns

        def run(weights: pd.DataFrame, slots: pd.DataFrame) -> pd.DataFrame:
            return run_portfolio(closes, weights, cost_bps=costs, cash_returns=with_slots(cash_returns, slots),
                                 short_interest=futures)

        # 5) Her kol tek başına (bütün sermaye) ve hesap (paylarla birlikte).
        weights, slots, benchmarks, sleeves_out, returns = {}, {}, {}, [], {}
        held_in = [{symbol: series.loc[start:end] for symbol, series in positions.items()} for positions in sleeve_positions]
        for index, clipped in enumerate(held_in):
            own = [symbol for symbol in closes.columns if symbol in clipped]
            # G-1032: pay da al-tut da kolun o günkü üyelerine dağıtılır
            member = targets[index]["member"]
            counted = members_only(closes[own], member, clipped)
            weights[index] = sleeve_weights(counted.reindex(columns=closes.columns), clipped)
            slots[index] = equal_weight(counted).reindex(columns=closes.columns, fill_value=0.0)  # boştaki para (G-1400)
            benchmarks[index] = equal_weight(members_only(closes[own], member).reindex(columns=closes.columns))
            own_cash = with_slots(cash_returns, slots[index])
            alone = run_portfolio(closes[own], weights[index][own], cost_bps=costs, cash_returns=own_cash,
                                  short_interest=futures)
            bench = run(benchmarks[index], benchmarks[index])
            sleeve_base = earned(with_slots(base, benchmarks[index]))
            returns[index] = alone["returns"] - (earned(own_cash) if cash_returns is not None else 0.0)
            sleeves_out.append({
                "name": names[index],
                "target": body.sleeves[index].target,
                "weight": allocation[index],
                "symbols": len(clipped),
                "metrics": {**summary_metrics(alone["equity"], sleeve_base),
                            **pooled_ratios(closes[own], [weights[index][own]], [clipped], costs)},
                "benchmark": summary_metrics(bench["equity"], sleeve_base),
                "curve": weekly_points(alone["equity"]),
            })

        combined = combine_weights(weights, allocation)
        shared, held = combine_weights(slots, allocation), combine_weights(benchmarks, allocation)
        sharpe_base = earned(with_slots(base, held))
        halted, without = None, None
        if body.risk.active and body.risk.max_drawdown_pct is not None:
            plain = run(combined, shared)["equity"]
            without = {key: value for key, value in summary_metrics(plain, sharpe_base).items()
                       if key in ("total_return", "sharpe", "max_drawdown")}
            combined, _, halted = limit_drawdown(combined, lambda w: run(w, shared)["equity"], body.risk)
        account = run(combined, shared)
        account_bench = run(held, held)
        portfolio = {**summary_metrics(account["equity"], sharpe_base),
                     **pooled_ratios(closes, [weights[i] * allocation[i] for i in weights], held_in, costs, halted),
                     "trades": sum(sleeve["metrics"]["trades"] for sleeve in sleeves_out)}
        benchmark = summary_metrics(account_bench["equity"], sharpe_base)

        # 6) Korelasyon ve benzer çiftler (getiri faizin üstündeki kısım; boştaki nakit ortak faiz kazanmasın).
        corr = return_correlation(pd.DataFrame(returns).iloc[1:])
        similar = similar_pairs(corr)
        matrix = [[finite_or_none(corr.iloc[i, j]) for j in range(len(names))] for i in range(len(names))]
        high = [pair for pair in similar if pair["level"] == "yuksek"]
        if high:
            notes.append(f"{len(high)} strateji çifti çok benzer (korelasyon ≥ {HIGH_CORRELATION:g}): aynı günlerde "
                         "birlikte kazanıp kaybediyorlar; birlikte tutmak riski azaltmaz.")

        # 7) Notlar, reel getiri, denemeler.
        if locked:
            notes.append(f"Tavan/taban kuralı: {len(locked)} sembolde kilitli günde alım ya da satım yapılamadı; "
                         "işlem ertesi güne kaldı.")
        if blocked:
            notes.append(f"BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı: {len(blocked)} sembolde "
                         "kısa pozisyon nakitte beklendi.")
        if (text := cost_note(list(measured_frames), body.assumptions, costs if isinstance(costs, dict) else None)):
            notes.append(text)
        if body.assumptions.currency != "local":
            notes.append(f"Sonuçlar {body.assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
        if body.assumptions.borrow_bps:
            notes.append("Karma testi ödünç maliyetini içermez.")
        if body.risk.active:
            notes += risk_notes(body.risk, None, halted)
        survivorship = None  # G-360: sayfada ayrı uyarı kutusunda
        for target in targets:
            if not target["index"]:
                continue
            text = survivorship_text(target["index"], start, events, loaded.frames, target["current"])
            if text and text not in notes:
                notes.append(text)
                survivorship = survivorship or text
        notes.append("Paylar her gün korunur (günlük yeniden dengeleme). İki strateji aynı sembolde ters işlem "
                     "yaparsa hesapta netleşir; işlem ve maliyet olmaz.")
        real_info, real_note = period_inflation(closes.index, cash_frames or measured_frames, body.assumptions)
        inflation = real_info["inflation"] if real_info else None
        portfolio["real_total_return"] = real_return(portfolio["total_return"], inflation)
        benchmark["real_total_return"] = real_return(benchmark["total_return"], inflation)
        if real_info is None:
            notes.append(real_note)
        first_day, last_day = closes.index[0].date().isoformat(), closes.index[-1].date().isoformat()
        notes += log_screen_trials(results_db, [
            {"ticker": sleeve.target, "strategy": f"python:{name}", "params": {},
             "start": first_day, "end": last_day, "period": "gelistirme", "source": "ekran"}
            for name, sleeve in zip(names, body.sleeves)])

        return {
            "sleeves": sleeves_out,
            "portfolio": portfolio,
            "benchmark": benchmark,
            "correlation": {"names": names, "matrix": matrix},
            "similar": [{**pair, "a": int(pair["a"]), "b": int(pair["b"])} for pair in similar],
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
            "notes": notes,
            "survivorship": survivorship,
            "errors": errors,
            "failed": loaded.failed,
            "lookahead": lookahead,
            "trials": screen_trials(results_db, "gelistirme"),
        }
