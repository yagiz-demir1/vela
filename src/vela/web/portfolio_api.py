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

from typing import Callable

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

import vela.ui.watchlists as watchlists
from vela.data import membership
from vela.engine.multi_strategy import (HIGH_CORRELATION, combine_weights, normalize_allocation, return_correlation,
                                        similar_pairs, sleeve_weights)
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.metrics import finite_or_none, trade_count
from vela.research.evaluate import weekly_points
from vela.results.db import count_trials, log_trial
from vela.strategies import sandbox
from vela.strategies.sandbox import check_code, run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, limited_positions, measured,
                                  portfolio_cost, usd_window)
from vela.web.portfolio_measure import lag_for_execution, portfolio_cash, portfolio_currencies, summary_metrics
from vela.web.real_returns import inflation_between, real_return
from vela.web.research_api import final_boundary
from vela.web.universe import read_frame, universe
from vela.web.risk_settings import RiskSettings, limit_drawdown, risk_notes, risk_summary, sized_positions
import vela.data.fundamentals_pit as fundamentals_pit

MAX_SLEEVES = 8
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


def register_portfolio_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                              prefetch: Callable[[list[str]], None] = lambda symbols: None,
                              check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Portföy testi yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu sembollerde çalıştıran fonksiyon."""
    run_code = runner or run_strategy_code_many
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
                check_code(sleeve.code)
                fundamentals_pit.want(sleeve.code)  # G-285
            except ValueError as exc:
                raise HTTPException(400, f"{number}. strateji: {exc}") from None
        try:
            allocation = normalize_allocation({index: sleeve.weight for index, sleeve in enumerate(body.sleeves)})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

        # 1) Kolların sembolleri (endeks listesinde eski üyeler de; toplu testteki gibi).
        lists = watchlists.load_watchlists()
        events = None
        targets: list[dict] = []
        for sleeve in body.sleeves:
            if sleeve.symbol is not None:
                targets.append({"symbols": [sleeve.symbol], "current": {sleeve.symbol}, "index": None})
                continue
            members = universe(sleeve.universe, lists, events)  # üyelik değişiklikleri bir kez okunur
            events = members.events if members.index else events
            targets.append({"symbols": members.symbols, "current": members.current, "index": members.index})
        unique = list(dict.fromkeys(symbol for target in targets for symbol in target["symbols"]))
        if len(unique) > MAX_SYMBOLS:
            raise HTTPException(400, f"Karma testi en fazla {MAX_SYMBOLS} farklı sembolle yapılır ({len(unique)}).")

        # 2) Veri: her sembol bir kez okunur; sadece geliştirme dönemi.
        frames, failed = {}, {}
        prefetch(unique)  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in unique:
            frame, error = read_frame(read_daily, symbol)
            if error:
                failed[symbol] = error
            else:
                frames[symbol] = frame
        if not frames:
            raise HTTPException(502, "Hiçbir sembolün verisi yüklenemedi.")
        boundary = final_boundary(frames)
        development = {symbol: frame[frame.index < boundary] for symbol, frame in frames.items()}
        development = {symbol: frame for symbol, frame in development.items() if not frame.empty}

        # 3) Her kolun pozisyonları (kod kendi sembollerinde çalışır), üyelik, risk kuralları, açığa satış kısıtı.
        notes: list[str] = []
        errors: dict[str, str] = {}
        names: list[str] = []
        sleeve_positions: list[dict[str, pd.Series]] = []
        measured_frames: dict[str, pd.DataFrame] = {}
        per_symbol = body.assumptions.model_copy(update={"cash": "none"})  # faiz portföy düzeyinde hesaplanır
        lookahead = False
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
            looked = result.get("lookahead") or {}
            lookahead = lookahead or any(len(days) > 0 for days in (looked.values() if isinstance(looked, dict) else [looked]))
            positions = {}
            for symbol, series in result["positions"].items():
                if target["index"]:
                    mask = membership.member_mask(target["index"], symbol, series.index,
                                                  current=symbol in target["current"], events=events)
                    series = series.where(mask.to_numpy(), 0.0)
                if body.risk.active:
                    series, _ = sized_positions(own[symbol], series, body.risk)
                try:
                    if symbol not in measured_frames:
                        window, _ = usd_window(own[symbol], symbol, per_symbol, read_daily)
                        measured_frames[symbol] = window.assign(close=measured(window, symbol, per_symbol, read_daily).close)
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
        closes = closes.loc[start:end]
        if len(closes) < 2:
            raise HTTPException(400, "Stratejilerin ortak dönemi yok: listelerin verileri aynı yıllarda değil.")
        if len(set(starts)) > 1:
            notes.append(f"Dönem bütün stratejilerin verisi olan {start.date().isoformat()} tarihinde başladı.")

        costs = portfolio_cost(measured_frames, body.cost_bps, body.assumptions, read_daily, development)
        cash_frames = {symbol: frame.loc[start:end] for symbol, frame in measured_frames.items()}
        cash_frames = {symbol: frame for symbol, frame in cash_frames.items() if not frame.empty}
        cash_returns, risk_free, cash_notes = portfolio_cash(cash_frames, body.assumptions, read_daily)
        if cash_returns is not None:
            cash_returns = cash_returns.reindex(closes.index).fillna(0.0)
            risk_free = risk_free.reindex(closes.index).fillna(0.0) if risk_free is not None else None
        notes += cash_notes
        sharpe_base = risk_free if risk_free is not None else cash_returns

        def run(weights: pd.DataFrame) -> pd.DataFrame:
            return run_portfolio(closes, weights, cost_bps=costs, cash_returns=cash_returns)

        # 5) Her kol tek başına (bütün sermaye) ve hesap (paylarla birlikte).
        weights, benchmarks, sleeves_out, returns = {}, {}, [], {}
        for index, positions in enumerate(sleeve_positions):
            clipped = {symbol: series.loc[start:end] for symbol, series in positions.items()}
            weights[index] = sleeve_weights(closes, clipped)
            own = [symbol for symbol in closes.columns if symbol in positions]
            benchmarks[index] = equal_weight(closes[own]).reindex(columns=closes.columns, fill_value=0.0)
            alone = run(weights[index])
            bench = run(benchmarks[index])
            returns[index] = alone["returns"] - (cash_returns if cash_returns is not None else 0.0)
            sleeves_out.append({
                "name": names[index],
                "target": body.sleeves[index].target,
                "weight": allocation[index],
                "symbols": len(positions),
                "metrics": {**summary_metrics(alone["equity"], sharpe_base),
                            "trades": int(sum(trade_count(series) for series in clipped.values()))},
                "benchmark": summary_metrics(bench["equity"], sharpe_base),
                "curve": weekly_points(alone["equity"]),
            })

        combined = combine_weights(weights, allocation)
        halted, without = None, None
        if body.risk.active and body.risk.max_drawdown_pct is not None:
            plain = run(combined)["equity"]
            without = {key: value for key, value in summary_metrics(plain, sharpe_base).items()
                       if key in ("total_return", "sharpe", "max_drawdown")}
            combined, _, halted = limit_drawdown(combined, lambda w: run(w)["equity"], body.risk)
        account = run(combined)
        account_bench = run(combine_weights(benchmarks, allocation))
        portfolio = {**summary_metrics(account["equity"], sharpe_base),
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
        sharpes = [sleeve["metrics"]["sharpe"] for sleeve in sleeves_out if sleeve["metrics"]["sharpe"] is not None]
        drawdowns = [sleeve["metrics"]["max_drawdown"] for sleeve in sleeves_out
                     if sleeve["metrics"]["max_drawdown"] is not None]
        diversification = {
            "average_sharpe": float(np.mean(sharpes)) if sharpes else None,
            "best_sharpe": max(sharpes) if sharpes else None,
            "average_drawdown": float(np.mean(drawdowns)) if drawdowns else None,
            "worst_drawdown": min(drawdowns) if drawdowns else None,
            "average_correlation": finite_or_none(np.nanmean([pair_value for i, row in enumerate(matrix)
                                                              for j, pair_value in enumerate(row)
                                                              if j > i and pair_value is not None] or [np.nan])),
        }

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
            text = membership.survivorship_note(target["index"], start)
            if text is None:  # G-362: geçmişi olan listede fiyatı bulunamayan (ya da yüklenemeyen) eski üyeler
                missing = [s for s in membership.former_members(target["index"], events=events, since=start)
                           if s not in frames and s not in target["current"]]
                text = membership.missing_former_note(target["index"], missing)
            if text and text not in notes:
                notes.append(text)
                survivorship = survivorship or text
        notes.append("Paylar her gün korunur (günlük yeniden dengeleme). İki strateji aynı sembolde ters işlem "
                     "yaparsa hesapta netleşir; işlem ve maliyet olmaz.")
        real_info, real_note = inflation_between(closes.index[0], closes.index[-1],
                                                 portfolio_currencies(cash_frames or measured_frames,
                                                                      body.assumptions)[1])
        inflation = real_info["inflation"] if real_info else None
        portfolio["real_total_return"] = real_return(portfolio["total_return"], inflation)
        benchmark["real_total_return"] = real_return(benchmark["total_return"], inflation)
        if real_info is None:
            notes.append(real_note)
        first_day, last_day = closes.index[0].date().isoformat(), closes.index[-1].date().isoformat()
        for name, sleeve in zip(names, body.sleeves):
            log_trial(results_db, {"ticker": sleeve.target, "strategy": f"python:{name}", "params": {},
                                   "start": first_day, "end": last_day, "period": "gelistirme", "source": "ekran"})

        return {
            "sleeves": sleeves_out,
            "portfolio": portfolio,
            "benchmark": benchmark,
            "correlation": {"names": names, "matrix": matrix},
            "similar": [{**pair, "a": int(pair["a"]), "b": int(pair["b"])} for pair in similar],
            "diversification": diversification,
            "curves": {"portfolio": weekly_points(account["equity"]), "benchmark": weekly_points(account_bench["equity"]),
                       "sleeves": [sleeve.pop("curve") for sleeve in sleeves_out]},
            "period": "gelistirme",
            "cutoff": boundary.date().isoformat(),
            "start": first_day,
            "end": last_day,
            "cost_bps": body.cost_bps,
            "assumptions": body.assumptions.model_dump(),
            "risk": risk_summary(body.risk, None, halted, without),
            "notes": notes,
            "survivorship": survivorship,
            "errors": errors,
            "failed": failed,
            "lookahead": lookahead,
            "trials": count_trials(results_db, "gelistirme", source="ekran"),
        }
