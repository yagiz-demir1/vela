"""Toplu test API'si (G-108). `create_app` bu yolu bağlar.

`POST /api/strategy/batch` `{"code", "universe", "cost_bps"}`: Python stratejisini bir izleme listesinin bütün
sembollerinde çalıştırır; sembol başına sonucu al-tut'la yan yana döndürür.

- Sadece kendi sayfamızdan kabul edilir (kod çalıştırır).
- Sadece geliştirme dönemi: kod sabit final sınırından (G-045) sonraki veriyi görmez. Final testi tek sembolde,
  uyarıyla yapılır (`/api/strategy/test`); otuz sembolde birden final açmak o veriyi tek seferde tüketirdi.
- Her sembol bir deneme sayılır (kaynak "ekran"): deflated Sharpe eşiği denenen her şeyi görsün.
"""

import statistics
from dataclasses import dataclass, field
from functools import partial
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from vela.data.symbols import display_name
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.metrics import equity_metrics, finite_or_none, trade_count
from vela.engine.mixed_cash import with_slots
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.data.history import DEFAULT_START_NOTE
from vela.indicators.coverage import flat_notes, late_notes
from vela.research.evaluate import Member, evaluate_candidate, members_only, portfolio_weights
from vela.results.db import log_screen_trials, screen_trials
from vela.strategies.sandbox import check_code, run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, effective_cost,
                                  limited_positions, measure_currency, measured, portfolio_cost, short_interest_notes, usd_window)
from vela.web.history_api import ORIGIN_PATTERN, remember, seen_along
from vela.web.portfolio_measure import lag_for_execution, portfolio_cash, portfolio_currencies, short_interest_symbols
from vela.web.real_returns import inflation_between, real_return
from vela.web.universe import Universe, load_development, lookahead_found, member_notes, universe
from vela.web.risk_settings import RiskSettings, limit_drawdown, risk_notes, risk_summary, sized_positions, stored_assumptions
import vela.data.fundamentals_pit as fundamentals_pit
from vela.validation.cross_symbol import beats, summarize as cross_summary

MAX_SYMBOLS = 900  # en büyük hazır liste: S&P 500 ve fiyatı olan eski üyeleri (G-361, 11.12)
SUMMARY_KEYS = ("total_return", "sharpe", "max_drawdown")


class StrategyBatch(BaseModel):
    """Toplu test isteği (G-108)."""
    code: str = Field(min_length=1, max_length=MAX_CODE)
    universe: str
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    params: dict | None = None
    assumptions: Assumptions = Assumptions()  # test varsayımları (G-111)
    risk: RiskSettings = RiskSettings()  # zarar kes ve boyut her sembolde; azami düşüş portföy özetinde
    cross: bool = False  # G-540: çapraz test özeti de dönsün (benzerlik düzeltmeli şans hesabı)
    discovery: list[str] = Field(default_factory=list, max_length=5000)  # G-540: fikrin bulunduğu semboller
    origin: str | None = Field(default=None, pattern=ORIGIN_PATTERN)  # G-1262: gönderildiği geçmiş kaydı



def symbol_row(symbol: str, close: pd.Series, positions: pd.Series, cost_bps: float, options: dict | None = None,
               risk_free: pd.Series | None = None, inflation: float | None = None,
               excess: dict[str, pd.Series] | None = None, hold: pd.Series | None = None) -> dict:
    """Bir sembolün satırı: strateji ve al-tut metrikleri (tek sembol testiyle aynı hesap).

    close ölçüm para birimindedir; options `run_backtest`'in varsayım seçenekleridir (G-111; nakit faizi dahil).
    risk_free verilirse Sharpe faize göre ölçülür; inflation (dönem enflasyonu) verilirse reel getiriler dolar (G-122).
    excess verilirse sembolün günlük fazla getirisi (strateji − al-tut) oraya yazılır (G-540 çapraz test).
    hold verilirse al-tut o pozisyonlarla ölçülür (G-1160: endeks listesinde sadece üyelik günleri 1); yoksa hep 1.
    """
    options = options or {}
    positions = positions.loc[close.index]
    strategy_equity = run_backtest(close, positions, cost_bps=cost_bps, **options)["equity"]
    if hold is None:
        bench_equity = run_buy_and_hold(close, cost_bps=cost_bps, **options)["equity"]
    else:
        bench_equity = run_backtest(close, hold.loc[close.index], cost_bps=cost_bps, **options)["equity"]
    if excess is not None:
        excess[symbol] = (strategy_equity.pct_change().fillna(0.0) - bench_equity.pct_change()).iloc[1:]
    strategy = equity_metrics(strategy_equity, risk_free)
    benchmark = equity_metrics(bench_equity, risk_free)
    sharpe, bench_sharpe = finite_or_none(strategy["sharpe"]), finite_or_none(benchmark["sharpe"])
    if hold is not None and not hold.loc[close.index].iloc[:-1].any():  # dönemde hiç üye değildi: ikisi de sadece nakit
        sharpe = bench_sharpe = None
    total, bench_total = finite_or_none(strategy["total_return"]), finite_or_none(benchmark["total_return"])
    return {
        "symbol": symbol,
        "name": display_name(symbol),
        "total_return": total,
        "real_total_return": real_return(total, inflation),
        "bench_real_total_return": real_return(bench_total, inflation),
        "sharpe": sharpe,
        "max_drawdown": finite_or_none(strategy["max_drawdown"]),
        "trades": int(trade_count(positions)),
        "bench_total_return": bench_total,
        "bench_sharpe": bench_sharpe,
        "beat": beats(sharpe, bench_sharpe),
    }


@dataclass
class _Measured:
    """Sembol satırlarının ölçümü (G-716: `strategy_batch`'ten ayrıldı)."""
    rows: list[dict] = field(default_factory=list)
    frames: dict[str, pd.DataFrame] = field(default_factory=dict)  # ölçüm parasındaki mumlar (portföy özeti için)
    costs: dict = field(default_factory=dict)  # sembol → kullanılan maliyet (hacme göreyse günlük seri, G-310)
    notes: list[str] = field(default_factory=list)
    real_missing: list[tuple[str, str]] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)  # açığa satışı kapalı piyasada kısa pozisyonu 0'a çekilenler
    locked: list[str] = field(default_factory=list)  # tavan/taban yüzünden işlemi ertesi güne kalanlar (G-169)
    late_fx: list[tuple[str, pd.Timestamp]] = field(default_factory=list)  # USD ölçümünde dönemi kısalanlar


def measure_symbols(body: StrategyBatch, development: dict[str, pd.DataFrame], positions: dict[str, pd.Series],
                    raw_positions: dict[str, pd.Series], errors: dict[str, str],
                    read_daily: Callable[[str], pd.DataFrame], excess: dict | None,
                    member: Member | None = None) -> _Measured:
    """G-111: her sembol kendi ölçüm serisiyle (USD çevrimi, açılış fiyatı); sembol satırları ve portföy özetinin girdisi.

    `positions` portföy özetinin pozisyonlarıyla, `raw_positions` risk kuralsız (ama piyasa kurallı) pozisyonlarla,
    `development` USD ölçümünde kısalan dönemle güncellenir. Ölçülemeyen sembol `errors`'a yazılır ve çıkarılır.
    `member` (endeks listesinde): satırın al-tut'u da sadece üyelik günlerinde alımdadır ve stratejiyle aynı
    kurallarla girer çıkar (tavan/taban, maliyet, boştaki paranın faizi; G-1160).
    """
    out = _Measured()
    inflations: dict[tuple, tuple] = {}  # (para birimi, ilk gün, son gün) → (bilgi, not): dosya bir kez okunur
    for symbol, series in list(positions.items()):
        try:
            # USD ölçümünde sembolün dönemi kurun ilk gününden başlar (gerçek veri 06.12: BIST 2000, USDTRY 2005).
            window, window_note = usd_window(development[symbol], symbol, body.assumptions, read_daily)
            close, options, risk_free, symbol_notes = measured(window, symbol, body.assumptions, read_daily)
            # 07.12: piyasaya göre koşullar (seçiliyse): açığa satış kısıtı ve sembolün maliyeti.
            series, short_note = allowed_positions(series, symbol, body.assumptions)
            raw_positions[symbol] = allowed_positions(raw_positions[symbol], symbol, body.assumptions)[0]
            # G-169: tavan/taban (seçiliyse) yerel fiyatla; risk kurallarından sonra. Portföy özeti "ertesi gün
            # açılışı"nda ertesi kapanıştan dolar: kilidi ayrı ölçülür (sembol satırı açılıştan).
            summary_series = limited_positions(series, development[symbol], symbol, body.assumptions,
                                               portfolio=True)[0]
            raw_positions[symbol] = limited_positions(raw_positions[symbol], development[symbol], symbol,
                                                      body.assumptions, portfolio=True)[0]
            series, limit_note = limited_positions(series, development[symbol], symbol, body.assumptions)
            out.costs[symbol] = effective_cost(symbol, body.cost_bps, body.assumptions, development[symbol],
                                               read_daily)  # G-310: yerel, kırpılmamış geçmiş
            hold = None
            if member is not None:
                inside = member(symbol, development[symbol].index).astype(float)
                hold = limited_positions(inside, development[symbol], symbol, body.assumptions)[0]
            row = symbol_row(symbol, close, series, out.costs[symbol], options, risk_free, None, excess, hold)
        except ValueError as exc:  # sembolün verisi ölçülemiyor (ör. sıfır/negatif fiyat): diğerleri sürer
            errors[symbol] = str(exc)
            del positions[symbol]
            continue
        key = (measure_currency(symbol, body.assumptions), close.index[0], close.index[-1])
        if key not in inflations:
            inflations[key] = inflation_between(key[1], key[2], key[0])
        info, real_note = inflations[key]
        if info is None:
            out.real_missing.append((symbol, real_note))
        else:
            row["real_total_return"] = real_return(row["total_return"], info["inflation"])
            row["bench_real_total_return"] = real_return(row["bench_total_return"], info["inflation"])
        out.rows.append(row)
        positions[symbol] = summary_series  # portföy özeti de kısıtlı pozisyonlarla
        if short_note:
            out.blocked.append(symbol)
        if limit_note:
            out.locked.append(symbol)
        if window_note:
            out.late_fx.append((window.attrs["kur_sembolu"], window.index[0]))
            development[symbol], positions[symbol] = window, summary_series.loc[window.index]
        out.frames[symbol] = development[symbol].assign(close=close)
        out.notes += [f"{symbol}: {text}" for text in symbol_notes if "açılış fiyatı yoktu" in text]
        out.notes += [text for text in symbol_notes if "faiz verisi" in text and text not in out.notes]  # para başına bir kez
    return out


def row_notes(body: StrategyBatch, done: _Measured, members: Universe, development: dict[str, pd.DataFrame]
              ) -> tuple[list[str], str | None]:
    """Sembol satırlarının notları ve hayatta kalma uyarısı (G-360: sayfada ayrı kutuda gösterilir)."""
    notes = []
    if done.late_fx:
        fx_names = ", ".join(sorted({name for name, _ in done.late_fx}))
        latest = max(day for _, day in done.late_fx).date().isoformat()
        notes.append(f"{body.assumptions.currency} ölçümü {len(done.late_fx)} sembolde kurun başladığı günden başladı "
                     f"({fx_names}; en geç {latest}); önceki günler çevrilemez.")
    found, survivorship = member_notes(members, [row["symbol"] for row in done.rows], development)
    if members.member is not None:
        notes.append("Endeks listesinde al-tut da sadece hissenin endekste olduğu günlerde ölçülür.")
    notes += found
    if done.blocked:
        notes.append(f"BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı: {len(done.blocked)} sembolde "
                     "kısa pozisyon nakitte beklendi.")
    if done.locked:
        notes.append(f"Tavan/taban kuralı: {len(done.locked)} sembolde kilitli günde alım ya da satım yapılamadı; "
                     "işlem ertesi güne kaldı.")
    if (text := cost_note([row["symbol"] for row in done.rows], body.assumptions, done.costs)):
        notes.append(text)
    if done.real_missing and len(done.real_missing) == len(done.rows):
        notes.append(done.real_missing[0][1])
    elif done.real_missing:
        symbol, reason = done.real_missing[0]
        notes.append(f"Reel getiri {len(done.real_missing)} sembolde hesaplanmadı (ör. {symbol}: "
                     f"{reason.removeprefix('Reel getiri hesaplanmadı: ')})")
    return notes, survivorship


def portfolio_summary(body: StrategyBatch, done: _Measured, positions: dict[str, pd.Series],
                      raw_positions: dict[str, pd.Series], development: dict[str, pd.DataFrame],
                      read_daily: Callable[[str], pd.DataFrame], notes: list[str], member: Member | None = None):
    """Eşit ağırlıklı portföy özeti (G-123: araştırmayla ortak hesap, `portfolio_measure`): (sonuç, durma günü,
    sınırsız sonuç). Kapanış fiyatıyla; ertesi gün açılışı seçiliyse pozisyonlar bir gün geciktirilir; boştaki para
    faiz kazanır, Sharpe ölçüm parasının faizine göre. `member` (G-1032): endeks listesinde pay da al-tut da sadece o
    günün üyelerine dağıtılır. Notlar `notes`'a eklenir."""
    portfolio_positions, lag_notes = lag_for_execution(positions, body.assumptions)
    notes += lag_notes
    if body.assumptions.currency != "local":
        notes.append(f"Sonuçlar {body.assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
    if body.assumptions.borrow_bps:
        notes.append("Portföy özeti ödünç maliyetini içermez; sembol satırları içerir.")
    cash_returns, risk_free, cash_notes = portfolio_cash(done.frames, body.assumptions, read_daily)
    notes += [text for text in cash_notes if text not in notes]  # faiz verisi notu satırlardan gelmiş olabilir
    notes += short_interest_notes(portfolio_positions, body.assumptions)
    futures = short_interest_symbols(done.frames)
    costs = portfolio_cost(done.frames, body.cost_bps, body.assumptions, read_daily, development)  # 07.12

    def portfolio_result(chosen: dict[str, pd.Series]) -> dict:
        return evaluate_candidate(done.frames, chosen, costs, cash_returns=cash_returns, risk_free=risk_free,
                                  member=member, short_interest=futures)

    portfolio = portfolio_result(portfolio_positions)
    halted, without = None, None
    if body.risk.active:
        # Azami düşüş sınırı portföyün sermayesine bakar: aşıldığı günden sonra bütün semboller nakitte.
        closes = align_closes(done.frames)

        idle_cash = with_slots(cash_returns, equal_weight(members_only(closes, member, portfolio_positions)))

        def portfolio_equity(weights: pd.DataFrame) -> pd.Series:
            return run_portfolio(closes, weights, cost_bps=costs, cash_returns=idle_cash, short_interest=futures)["equity"]

        weights = portfolio_weights(members_only(closes, member, portfolio_positions), portfolio_positions)
        _, _, halted = limit_drawdown(weights, portfolio_equity, body.risk)
        if halted is not None:
            portfolio_positions = {symbol: series.where(series.index < halted, 0.0)
                                   for symbol, series in portfolio_positions.items()}
            portfolio = portfolio_result(portfolio_positions)
        plain_positions, _ = lag_for_execution({symbol: raw_positions[symbol] for symbol in portfolio_positions},
                                               body.assumptions)
        plain = portfolio_result(plain_positions)["metrics"]
        without = {key: finite_or_none(plain[key]) for key in SUMMARY_KEYS}
        notes += risk_notes(body.risk, None, None)
        if body.risk.max_drawdown_pct is not None:
            notes.append(f"Azami düşüş sınırı portföy özetine uygulanır (%{body.risk.max_drawdown_pct:g}); "
                         "sembol satırlarında sadece zarar kes ve boyut var."
                         + (f" Sınır {halted.date().isoformat()} tarihinde aşıldı; sonrasında işlem yapılmadı."
                            if halted is not None else ""))
    return portfolio, halted, without


def register_batch_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                          prefetch: Callable[[list[str]], None] = lambda symbols: None,
                          check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Toplu test yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu evrende çalıştıran fonksiyon."""
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily)

    @app.post("/api/strategy/batch")
    def strategy_batch(request: Request, body: StrategyBatch) -> dict:  # async değil: test sunucuyu bekletmesin
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        try:
            check_code(body.code)  # izin verilmeyen kod veri indirilmeden reddedilir
            fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        # Endeks listesinde eski üyeler de teste girer (hayatta kalma yanılgısı, 07.12; `web.universe`).
        members = universe(body.universe)
        listed = len(members.symbols) - len(members.former)
        if listed > MAX_SYMBOLS:
            raise HTTPException(400, f"Toplu test en fazla {MAX_SYMBOLS} sembolle yapılır ({body.universe}: {listed}).")
        loaded = load_development(read_daily, members.symbols, prefetch,
                                  f"{body.universe} listesindeki hiçbir sembolün verisi yüklenemedi.",
                                  currency=body.assumptions.currency)
        failed_reasons = {**loaded.failed, **loaded.late}  # sembol → neden (indirilemedi, final döneminde başlıyor)
        development = loaded.development
        if not development:
            raise HTTPException(400, f"{body.universe} listesinde geliştirme döneminde veri yok.")

        try:
            result = run_code(body.code, development, params=body.params)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        positions = result["positions"]
        if not positions:
            raise HTTPException(400, "Strateji hiçbir sembolde çalışmadı.")
        if members.member is not None:
            for symbol, series in list(positions.items()):
                positions[symbol] = series.where(members.member(symbol, series.index).to_numpy(), 0.0)
        measured_days = development
        if loaded.start is not None:  # G-1162: kod eski yılları gördü (ısındı), ölçüm 1995'ten başlar
            measured_days = {s: df[df.index >= loaded.start] for s, df in development.items() if df.index[-1] >= loaded.start}
            positions = {s: series.loc[measured_days[s].index] for s, series in positions.items() if s in measured_days}
        # Risk kuralları: zarar kes ve işlem başına risk her sembolde kendi yerel mumlarıyla (engine/risk.py).
        raw_positions = dict(positions)
        risk_info = {"trades": 0, "stops": 0, "sizes": []}
        if body.risk.active:
            for symbol, series in list(positions.items()):
                positions[symbol], info = sized_positions(development[symbol], series, body.risk)
                risk_info["trades"] += info["trades"] or 0
                risk_info["stops"] += info["stops"]
                if info["avg_size"] is not None:
                    risk_info["sizes"] += [info["avg_size"]] * (info["trades"] or 0)

        history = development
        development = measured_days  # risk kuralları yukarıda bütün geçmişi gördü (oynaklık ısınsın)
        errors = dict(result.get("errors") or {})
        excess: dict[str, pd.Series] | None = {} if body.cross else None  # G-540
        done = measure_symbols(body, development, positions, raw_positions, errors, read_daily, excess, members.member)
        rows = done.rows
        if not rows:
            raise HTTPException(400, "Hiçbir sembol test edilemedi: " + "; ".join(errors.values()))
        extra_notes, survivorship = row_notes(body, done, members, development)
        first_day = min(frame.index[0] for frame in done.frames.values())
        flat = flat_notes({row["symbol"]: history[row["symbol"]] for row in rows}, first_day)  # G-1240
        notes = late_notes(result.get("late_series"), first_day) + flat + done.notes + extra_notes  # G-1161
        if loaded.start is not None:
            notes.insert(0, DEFAULT_START_NOTE)
        rows.sort(key=lambda row: (row["sharpe"] is None, -(row["sharpe"] or 0.0), row["symbol"]))
        notes += log_screen_trials(results_db, [{  # her sembol bir deneme; tek işlemde yazılır (08.12)
            "ticker": row["symbol"], "strategy": f"python:{result['name']}", "params": result["params"],
            "start": development[row["symbol"]].index[0].date().isoformat(),
            "end": development[row["symbol"]].index[-1].date().isoformat(),
            "period": "gelistirme", "source": "ekran",
        } for row in rows])

        portfolio, halted, without = portfolio_summary(body, done, positions, raw_positions, development, read_daily,
                                                       notes, members.member)
        portfolio_currency = portfolio_currencies(done.frames, body.assumptions)[1]
        portfolio_info, portfolio_real_note = inflation_between(portfolio["first_date"], portfolio["last_date"],
                                                                portfolio_currency)
        if portfolio_info is None and not done.real_missing:
            notes.append(portfolio_real_note)
        sharpes = [row["sharpe"] for row in rows if row["sharpe"] is not None]
        bench_sharpes = [row["bench_sharpe"] for row in rows if row["bench_sharpe"] is not None]
        start = min(frame.index[0] for frame in development.values()).date().isoformat()
        end = max(frame.index[-1] for frame in development.values()).date().isoformat()
        portfolio_metrics = {key: finite_or_none(portfolio["metrics"][key]) for key in SUMMARY_KEYS}
        portfolio_benchmark = {key: finite_or_none(portfolio["benchmark"][key]) for key in SUMMARY_KEYS}
        portfolio_inflation = portfolio_info["inflation"] if portfolio_info else None
        portfolio_metrics["real_total_return"] = real_return(portfolio_metrics["total_return"], portfolio_inflation)
        portfolio_benchmark["real_total_return"] = real_return(portfolio_benchmark["total_return"], portfolio_inflation)
        # G-540: başka sembollerde al-tut'u yenme oranı; keşif sembolleri sayılmaz, benzerlikle düzeltilmiş şans
        discovery = sorted(set(body.discovery) | seen_along(results_db, body.origin))  # G-1264: kaynak zincirinin sembolleri de
        cross = cross_summary(rows, pd.DataFrame(excess), set(discovery)) if excess is not None else None
        history_id = remember(  # G-117: toplu testin portföy özeti geçmişe yazılır
            results_db, kind="capraz" if body.cross else "toplu", strategy=result["name"], target=body.universe, period="gelistirme",
            cost_bps=body.cost_bps, assumptions=stored_assumptions(body.assumptions, body.risk), params=result["params"],
            metrics={**portfolio_metrics, "trades": sum(row["trades"] for row in rows)}, benchmark=portfolio_benchmark,
            start=start, end=end, code=body.code, origin=body.origin, cross=cross,
            detail={"curves": {key: portfolio["curves"][key] for key in ("equity", "benchmark_equity")}, "lookahead": lookahead_found(result), "discovery": discovery,
                    "without_best": portfolio["without_best"], "notes": notes, "rows": rows})
        return {
            "name": result["name"],
            "params": result["params"],
            "direction": result["direction"],
            "universe": body.universe,
            "period": "gelistirme",
            "cutoff": loaded.boundary.date().isoformat(),
            "start": start,
            "end": end,
            "rows": rows,
            "summary": {
                "tested": len(rows),
                "beat": sum(row["beat"] for row in rows),
                "median_sharpe": statistics.median(sharpes) if sharpes else None,
                "median_bench_sharpe": statistics.median(bench_sharpes) if bench_sharpes else None,
                # Eşit ağırlıklı portföy: her gün pozisyonda olan sembollere eşit pay (araştırma ajanıyla aynı hesap).
                "portfolio": portfolio_metrics,
                "benchmark": portfolio_benchmark,
            },
            "real": portfolio_info,  # portföy döneminin enflasyonu ve serisi; hesaplanamadıysa None
            "errors": errors,
            "assumptions": body.assumptions.model_dump(),
            "notes": notes,
            "survivorship": survivorship,
            "history_id": history_id,
            "risk": risk_summary(body.risk, {"trades": risk_info["trades"], "stops": risk_info["stops"],
                                             "avg_size": statistics.mean(risk_info["sizes"]) if risk_info["sizes"] else None},
                                 halted, without),
            "failed": list(failed_reasons),
            "failed_reasons": failed_reasons,
            "data_warnings": loaded.warnings,  # sembol → veri uyarıları (düzeltilen birim kırılması, şüpheli günler …)
            "lookahead": lookahead_found(result),
            "trials": screen_trials(results_db, "gelistirme"),
            "cross": cross,
            "discovery": discovery,
        }
