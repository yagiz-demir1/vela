"""Toplu test API'si (G-108). `create_app` bu yolu bağlar.

`POST /api/strategy/batch` `{"code", "universe", "cost_bps"}`: Python stratejisini bir izleme listesinin bütün
sembollerinde çalıştırır; sembol başına sonucu al-tut'la yan yana döndürür.

- Sadece kendi sayfamızdan kabul edilir (kod çalıştırır).
- Sadece geliştirme dönemi: kod sabit final sınırından (G-045) sonraki veriyi görmez. Final testi tek sembolde,
  uyarıyla yapılır (`/api/strategy/test`); otuz sembolde birden final açmak o veriyi tek seferde tüketirdi.
- Her sembol bir deneme sayılır (kaynak "ekran"): deflated Sharpe eşiği denenen her şeyi görsün.
"""

import statistics
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.ui.watchlists as watchlists
from vela.data import membership
from vela.data.symbols import display_name, get_symbol
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.metrics import equity_metrics, finite_or_none, trade_count
from vela.engine.portfolio import align_closes, run_portfolio
from vela.research.evaluate import evaluate_candidate, portfolio_weights
from vela.results.db import count_trials, log_trials
from vela.strategies.sandbox import check_code, run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, effective_cost,
                                  limited_positions, measure_currency, measured, portfolio_cost, usd_window)
from vela.web.history_api import remember
from vela.web.portfolio_measure import lag_for_execution, portfolio_cash, portfolio_currencies
from vela.web.real_returns import inflation_between, real_return
from vela.web.research_api import final_boundary
from vela.web.risk_settings import RiskSettings, limit_drawdown, risk_notes, risk_summary, sized_positions, stored_assumptions
import vela.data.fundamentals_pit as fundamentals_pit
from vela.validation.cross_symbol import summarize as cross_summary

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
    discovery: list[str] = Field(default_factory=list, max_length=MAX_SYMBOLS)  # G-540: fikrin bulunduğu semboller



def symbol_row(symbol: str, close: pd.Series, positions: pd.Series, cost_bps: float, options: dict | None = None,
               risk_free: pd.Series | None = None, inflation: float | None = None,
               excess: dict[str, pd.Series] | None = None) -> dict:
    """Bir sembolün satırı: strateji ve al-tut metrikleri (tek sembol testiyle aynı hesap).

    close ölçüm para birimindedir; options `run_backtest`'in varsayım seçenekleridir (G-111; nakit faizi dahil).
    risk_free verilirse Sharpe faize göre ölçülür; inflation (dönem enflasyonu) verilirse reel getiriler dolar (G-122).
    excess verilirse sembolün günlük fazla getirisi (strateji − al-tut) oraya yazılır (G-540 çapraz test).
    """
    options = options or {}
    positions = positions.loc[close.index]
    strategy_equity = run_backtest(close, positions, cost_bps=cost_bps, **options)["equity"]
    bench_equity = run_buy_and_hold(close, cost_bps=cost_bps, **options)["equity"]
    if excess is not None:
        excess[symbol] = (strategy_equity.pct_change() - bench_equity.pct_change()).iloc[1:]
    strategy = equity_metrics(strategy_equity, risk_free)
    benchmark = equity_metrics(bench_equity, risk_free)
    sharpe, bench_sharpe = finite_or_none(strategy["sharpe"]), finite_or_none(benchmark["sharpe"])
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
        "beat": sharpe is not None and bench_sharpe is not None and sharpe > bench_sharpe,
    }


def register_batch_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                          prefetch: Callable[[list[str]], None] = lambda symbols: None,
                          check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Toplu test yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu evrende çalıştıran fonksiyon."""
    run_code = runner or run_strategy_code_many

    @app.post("/api/strategy/batch")
    def strategy_batch(request: Request, body: StrategyBatch) -> dict:  # async değil: test sunucuyu bekletmesin
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        try:
            check_code(body.code)  # izin verilmeyen kod veri indirilmeden reddedilir
            fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        lists = watchlists.load_watchlists()
        symbols = lists.get(body.universe)
        if not symbols:
            raise HTTPException(400, f"Bilinmeyen ya da boş liste: {body.universe}")
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Toplu test en fazla {MAX_SYMBOLS} sembolle yapılır ({body.universe}: {len(symbols)}).")
        # Hayatta kalma yanılgısı (07.12): endeks listesinde eski üyeler de teste girer; herkes sadece üye olduğu
        # günlerde pozisyon alır (`vela.data.membership`). Katalogda olmayan eski üye test edilemez.
        point_in_time = body.universe in membership.INDEX_TAGS
        events = membership.load_events() if point_in_time else None
        current_members = set(symbols)
        former = []
        if point_in_time:
            for symbol in membership.former_members(body.universe, events=events):
                try:
                    get_symbol(symbol)
                except KeyError:
                    continue
                if symbol not in current_members:
                    former.append(symbol)
            symbols = list(symbols) + former

        frames, failed, failed_reasons, data_warnings = {}, [], {}, {}
        prefetch(list(symbols))  # eskimiş semboller aynı anda indirilir (08.12)
        for symbol in symbols:
            try:
                frame = read_daily(symbol)
                if frame.attrs.get("veri_uyarilari"):  # veri temizliğinin notları (data.quality)
                    data_warnings[symbol] = list(frame.attrs["veri_uyarilari"])
                reason = "Veri yüklenemedi."
            except Exception as exc:  # indirilemeyen sembol atlanır; cevapta nedeniyle listelenir
                frame = pd.DataFrame()
                reason = f"Veri yüklenemedi: {getattr(exc, 'detail', None) or exc}"
            if frame.empty:
                failed.append(symbol)
                failed_reasons[symbol] = reason
            else:
                frames[symbol] = frame
        if not frames:
            raise HTTPException(502, f"{body.universe} listesindeki hiçbir sembolün verisi yüklenemedi.")

        boundary = final_boundary(frames)
        development = {}
        for symbol, frame in frames.items():
            part = frame[frame.index < boundary]
            if part.empty:
                failed.append(symbol)  # sembolün bütün verisi final döneminde (ör. yeni halka arz)
                failed_reasons[symbol] = (f"Verisi {frame.index[0].date().isoformat()} tarihinde başlıyor; geliştirme "
                                          f"dönemi {boundary.date().isoformat()} tarihinde bitti.")
            else:
                development[symbol] = part
        if not development:
            raise HTTPException(400, f"{body.universe} listesinde geliştirme döneminde veri yok.")

        try:
            result = run_code(body.code, development, params=body.params)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        positions = result["positions"]
        if not positions:
            raise HTTPException(400, "Strateji hiçbir sembolde çalışmadı.")
        if point_in_time:
            for symbol, series in list(positions.items()):
                mask = membership.member_mask(body.universe, symbol, series.index, current=symbol in current_members,
                                              events=events)
                positions[symbol] = series.where(mask.to_numpy(), 0.0)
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

        # G-111: her sembol kendi ölçüm serisiyle (USD çevrimi, açılış fiyatı). Çevrilemeyen sembol hata listesine girer.
        errors = dict(result.get("errors") or {})
        notes: list[str] = []
        survivorship = None  # G-360: hayatta kalma uyarısı sayfada ayrı kutuda gösterilir
        rows, measured_frames = [], {}
        excess: dict[str, pd.Series] | None = {} if body.cross else None  # G-540
        row_costs: dict = {}  # sembol → kullanılan maliyet (hacme göreyse günlük seri, G-310)
        inflations: dict[tuple, tuple] = {}  # (para birimi, ilk gün, son gün) → (bilgi, not): dosya bir kez okunur
        real_missing: list[tuple[str, str]] = []
        blocked: list[str] = []  # açığa satışı kapalı piyasada kısa pozisyonu 0'a çekilen semboller (07.12)
        locked: list[str] = []  # tavan/taban yüzünden işlemi ertesi güne kalan semboller (G-169)
        late_fx: list[tuple[str, pd.Timestamp]] = []  # USD ölçümünde dönemi kurun başladığı güne kısalan semboller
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
                row_costs[symbol] = effective_cost(symbol, body.cost_bps, body.assumptions, development[symbol],
                                                   read_daily)  # G-310: yerel, kırpılmamış geçmiş
                row = symbol_row(symbol, close, series, row_costs[symbol], options, risk_free, None, excess)
            except ValueError as exc:  # sembolün verisi ölçülemiyor (ör. sıfır/negatif fiyat): diğerleri sürer
                errors[symbol] = str(exc)
                del positions[symbol]
                continue
            key = (measure_currency(symbol, body.assumptions), close.index[0], close.index[-1])
            if key not in inflations:
                inflations[key] = inflation_between(key[1], key[2], key[0])
            info, real_note = inflations[key]
            if info is None:
                real_missing.append((symbol, real_note))
            else:
                row["real_total_return"] = real_return(row["total_return"], info["inflation"])
                row["bench_real_total_return"] = real_return(row["bench_total_return"], info["inflation"])
            rows.append(row)
            positions[symbol] = summary_series  # portföy özeti de kısıtlı pozisyonlarla
            if short_note:
                blocked.append(symbol)
            if limit_note:
                locked.append(symbol)
            if window_note:
                late_fx.append((window.attrs["kur_sembolu"], window.index[0]))
                development[symbol], positions[symbol] = window, summary_series.loc[window.index]
            measured_frames[symbol] = development[symbol].assign(close=close)
            notes += [f"{symbol}: {text}" for text in symbol_notes if "açılış fiyatı yoktu" in text]
            notes += [text for text in symbol_notes if "faiz verisi" in text and text not in notes]  # para başına bir kez
        if not rows:
            raise HTTPException(400, "Hiçbir sembol test edilemedi: " + "; ".join(errors.values()))
        if late_fx:
            fx_names = ", ".join(sorted({name for name, _ in late_fx}))
            latest = max(day for _, day in late_fx).date().isoformat()
            notes.append(f"{body.assumptions.currency} ölçümü {len(late_fx)} sembolde kurun başladığı günden başladı "
                         f"({fx_names}; en geç {latest}); önceki günler çevrilemez.")
        if point_in_time:
            tested_former = [row["symbol"] for row in rows if row["symbol"] in former]
            if tested_former:
                notes.append(f"{len(tested_former)} eski üye teste girdi; sadece endekste oldukları günlerde pozisyon "
                             f"alabildiler ({', '.join(tested_former[:5])}{'…' if len(tested_former) > 5 else ''}).")
            first_day = min(frame.index[0] for frame in development.values())
            if (text := membership.survivorship_note(body.universe, first_day)):
                notes.append(text)
                survivorship = text
            else:  # G-362: geçmişi olan listede fiyatı bulunamayan eski üyeler
                missing = [s for s in membership.former_members(body.universe, events=events, since=first_day)
                           if s not in development and s not in current_members]  # katalogda yok ya da yüklenemedi
                if (text := membership.missing_former_note(body.universe, missing)):
                    notes.append(text)
                    survivorship = text
        if blocked:
            notes.append(f"BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı: {len(blocked)} sembolde "
                         "kısa pozisyon nakitte beklendi.")
        if locked:
            notes.append(f"Tavan/taban kuralı: {len(locked)} sembolde kilitli günde alım ya da satım yapılamadı; "
                         "işlem ertesi güne kaldı.")
        if (text := cost_note([row["symbol"] for row in rows], body.assumptions, row_costs)):
            notes.append(text)
        if real_missing and len(real_missing) == len(rows):
            notes.append(real_missing[0][1])
        elif real_missing:
            symbol, reason = real_missing[0]
            notes.append(f"Reel getiri {len(real_missing)} sembolde hesaplanmadı (ör. {symbol}: "
                         f"{reason.removeprefix('Reel getiri hesaplanmadı: ')})")
        rows.sort(key=lambda row: (row["sharpe"] is None, -(row["sharpe"] or 0.0), row["symbol"]))
        log_trials(results_db, [{  # her sembol bir deneme; tek işlemde yazılır (08.12)
            "ticker": row["symbol"], "strategy": f"python:{result['name']}", "params": result["params"],
            "start": development[row["symbol"]].index[0].date().isoformat(),
            "end": development[row["symbol"]].index[-1].date().isoformat(),
            "period": "gelistirme", "source": "ekran",
        } for row in rows])

        # Portföy özeti (G-123: araştırmayla ortak hesap, `portfolio_measure`): kapanış fiyatıyla; ertesi gün açılışı
        # seçiliyse pozisyonlar bir gün geciktirilir; boştaki para faiz kazanır, Sharpe ölçüm parasının faizine göre.
        portfolio_positions, lag_notes = lag_for_execution(positions, body.assumptions)
        notes += lag_notes
        if body.assumptions.currency != "local":
            notes.append(f"Sonuçlar {body.assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
        if body.assumptions.borrow_bps:
            notes.append("Portföy özeti ödünç maliyetini içermez; sembol satırları içerir.")
        portfolio_currency = portfolio_currencies(measured_frames, body.assumptions)[1]
        cash_returns, risk_free, cash_notes = portfolio_cash(measured_frames, body.assumptions, read_daily)
        notes += [text for text in cash_notes if text not in notes]  # faiz verisi notu satırlardan gelmiş olabilir
        portfolio_costs = portfolio_cost(measured_frames, body.cost_bps, body.assumptions, read_daily,
                                         development)  # 07.12

        def portfolio_result(chosen: dict[str, pd.Series]) -> dict:
            return evaluate_candidate(measured_frames, chosen, portfolio_costs, cash_returns=cash_returns,
                                      risk_free=risk_free)

        portfolio = portfolio_result(portfolio_positions)
        halted, without = None, None
        if body.risk.active:
            # Azami düşüş sınırı portföyün sermayesine bakar: aşıldığı günden sonra bütün semboller nakitte.
            closes = align_closes(measured_frames)

            def portfolio_equity(weights: pd.DataFrame) -> pd.Series:
                return run_portfolio(closes, weights, cost_bps=portfolio_costs, cash_returns=cash_returns)["equity"]

            weights = portfolio_weights(closes, portfolio_positions)
            limited, _, halted = limit_drawdown(weights, portfolio_equity, body.risk)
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
        portfolio_info, portfolio_real_note = inflation_between(portfolio["first_date"], portfolio["last_date"],
                                                                portfolio_currency)
        if portfolio_info is None and not real_missing:
            notes.append(portfolio_real_note)
        sharpes = [row["sharpe"] for row in rows if row["sharpe"] is not None]
        bench_sharpes = [row["bench_sharpe"] for row in rows if row["bench_sharpe"] is not None]
        lookahead = result.get("lookahead") or {}
        looked = lookahead.values() if isinstance(lookahead, dict) else [lookahead]
        start = min(frame.index[0] for frame in development.values()).date().isoformat()
        end = max(frame.index[-1] for frame in development.values()).date().isoformat()
        portfolio_metrics = {key: finite_or_none(portfolio["metrics"][key]) for key in SUMMARY_KEYS}
        portfolio_benchmark = {key: finite_or_none(portfolio["benchmark"][key]) for key in SUMMARY_KEYS}
        portfolio_inflation = portfolio_info["inflation"] if portfolio_info else None
        portfolio_metrics["real_total_return"] = real_return(portfolio_metrics["total_return"], portfolio_inflation)
        portfolio_benchmark["real_total_return"] = real_return(portfolio_benchmark["total_return"], portfolio_inflation)
        history_id = remember(  # G-117: toplu testin portföy özeti geçmişe yazılır
            results_db, kind="toplu", strategy=result["name"], target=body.universe, period="gelistirme",
            cost_bps=body.cost_bps, assumptions=stored_assumptions(body.assumptions, body.risk), params=result["params"],
            metrics={**portfolio_metrics, "trades": sum(row["trades"] for row in rows)}, benchmark=portfolio_benchmark,
            start=start, end=end, code=body.code)
        return {
            "name": result["name"],
            "params": result["params"],
            "direction": result["direction"],
            "universe": body.universe,
            "period": "gelistirme",
            "cutoff": boundary.date().isoformat(),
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
            "failed": failed,
            "failed_reasons": failed_reasons,
            "data_warnings": data_warnings,  # sembol → veri uyarıları (düzeltilen birim kırılması, şüpheli günler …)  # sembol → neden (indirilemedi, geliştirme döneminden sonra başlıyor)
            "lookahead": any(len(days) > 0 for days in looked),
            "trials": count_trials(results_db, "gelistirme", source="ekran"),
            # G-540: başka sembollerde al-tut'u yenme oranı; keşif sembolleri sayılmaz, benzerlikle düzeltilmiş şans
            "cross": cross_summary(rows, pd.DataFrame(excess), set(body.discovery)) if excess is not None else None,
        }
