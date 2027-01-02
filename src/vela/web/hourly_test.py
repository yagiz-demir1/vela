"""Saatlik strateji testi, en küçük hâli (G-1472; 2 ve 4 saat G-1771): kendi kodun, tek kripto çifti, sadece geliştirme dönemi.

- Karar mumun kapanışında verilir, işlem sonraki mumun açılışında yapılır; her işlem maliyetini öder.
- Motor saatlik adımla çalışır; ölçüler (yıllık getiri, Sharpe, düşüş…) ve grafik gün sonu sermayesinden hesaplanır.
  Böylece günlük testle aynı ölçekte kalır: günde bir karar veren strateji iki testte aynı sonucu verir.
- Gün UTC günüdür. İlk gün ölçünün başlangıcıdır (sermaye 1); ilk karar o günün son saatinde verilir, al-tut da öyle.

Kapalı olan her seçenek sessizce yok sayılmaz, nedeniyle reddedilir. Yanıt günlük testin yanıtıyla aynı biçimdedir.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Callable

import numpy as np
import pandas as pd
from fastapi import HTTPException

from vela.data.binance import is_crypto
from vela.engine.backtest import run_backtest
from vela.engine.sessions import TIMINGS, spread_cash
from vela.indicators.external_series import external_names_in
from vela.metrics import equity_metrics, finite_or_none, hit_rate, sortino, trade_count
from vela.metrics.trades import best_trades_report
from vela.research.evaluate import weekly_points, yearly_returns
from vela.research.report_parts import equity_parts, listed_trades
from vela.results.db import log_screen_trials, screen_trials
from vela.strategies.sandbox import run_strategy_code
from vela.ui.workshop import add_excursions, filled_cash, next_open_fill, trade_list
from vela.validation.holdout import holdout_start, split_holdout
from vela.validation.monte_carlo import monte_carlo
from vela.web.assumptions import cost_note, effective_cost, measure_currency, measured, symbol_currency
from vela.web.benchmarks import HOLD_LABEL
from vela.web.candles import clean_candles, series_to_points
from vela.web.history_api import remember
from vela.web.real_returns import real_summary
from vela.web.regime_api import strategy_regimes
from vela.web.trade_measures import paid_returns, trade_summary
from vela.web.version import made_with

if TYPE_CHECKING:
    from vela.web.strategy_test_api import StrategyTest

EXECUTION = {"1h": "sonraki saatin açılışı", "2h": "sonraki mumun açılışı", "4h": "sonraki mumun açılışı"}
TIMEOUT = 60.0  # yedi yıllık saatlik veri 64 bin mum: geleceğe bakma denetimi kodu onlarca kez çalıştırır
HOURLY_NOTE = ("Saatlik test: karar saat kapanışında, işlem sonraki açılışta. Kâğıt işlem, alarm ve toplu test "
               "saatlik mumla çalışmaz.")


def refuse_unsupported(body: StrategyTest) -> None:
    """Saatlik testte henüz olmayan seçenek varsa nedeniyle 400."""
    reason = None
    if not is_crypto(body.symbol):
        reason = ("Saatlik test şimdilik sadece kripto çiftlerinde var: öteki piyasalarda 29.11.2024 öncesi saatlik veri yok."
                  " Bu sembolü günlük mumla test et.")
    elif body.period != "gelistirme":
        reason = "Saatlik testte saklanan (final) dönem kapalı; dönemi Geliştirme seç."
    elif body.risk.active:
        reason = "Risk kuralları saatlik testte henüz yok; Risk penceresinden kapat."
    elif body.tax.active:
        reason = "Vergi ve fon gideri saatlik testte henüz yok; Varsayımlar penceresinden kapat."
    elif body.benchmark != "hold":
        reason = "Saatlik test şimdilik sadece al-tut ile karşılaştırır; Varsayımlar penceresinden al-tut seç."
    elif measure_currency(body.symbol, body.assumptions) != symbol_currency(body.symbol):
        reason = "Saatlik test çiftin kendi parasıyla (dolar) ölçülür; Varsayımlar'da para birimini \"yerel\" seç."
    elif used := external_names_in(body.code):
        reason = (f"{', '.join(used)} saatlik testte kullanılamaz: günde bir değeri var ve günün ilk saatinde henüz bilinmiyor; "
                  "test geleceğe bakardı.")
    if reason:
        raise HTTPException(400, reason)


def refuse_unmeasured(result: dict) -> None:
    """Kodun döndürdüğü, saatlikte ölçülemeyen şeyler için 400."""
    reason = None
    if result["timing"] != "kapanis":
        reason = f'zaman="{result["timing"]}" saatlik testte kullanılamaz: karar hep saatin kapanışındadır; zaman=... kısmını sil.'
    elif result.get("legs") is not None:
        reason = "Katman (spot, vadeli, opsiyon) döndüren strateji saatlik testte henüz ölçülemiyor."
    elif result.get("orders") is not None:
        reason = "emir(...) saatlik testte henüz yok; çıkışı koşulla yaz."
    if reason:
        raise HTTPException(400, reason)


def day_end(values: pd.Series) -> pd.Series:
    """Saatlik seriden her günün son değeri (indeks: gün)."""
    return values.groupby(values.index.normalize()).last()


def daily_candles(hourly: pd.DataFrame) -> pd.DataFrame:
    return hourly.groupby(hourly.index.normalize()).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})


def development_hours(hourly: pd.DataFrame, body: StrategyTest) -> tuple[pd.DataFrame, pd.DataFrame, str | None, str | None]:
    """(stratejinin gördüğü saatler, ölçülen saatler, final sınırı, aralık notu). Final dönemi hiçbirinde yoktur."""
    from vela.web.strategy_test_api import chosen_range, period_boundary

    days = daily_candles(hourly)
    default = period_boundary(holdout_start(), split_holdout(days, years=2, cutoff=holdout_start())[1])
    if body.cutoff and default and body.cutoff > date.fromisoformat(default):
        raise HTTPException(400, f"Saatlik testte saklanan dönem kapalı: final başlangıcı {default} gününden sonraya alınamaz.")
    boundary = body.cutoff.isoformat() if body.cutoff else default
    development, final = split_holdout(days, years=2, cutoff=boundary)
    if development.empty:
        raise HTTPException(400, f"{body.symbol} için geliştirme döneminde veri yok.")
    try:
        chosen, note = chosen_range(development, "gelistirme", boundary, final, body.start, body.end)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    day = hourly.index.normalize()
    return (hourly[day <= development.index[-1]], hourly[(day >= chosen.index[0]) & (day <= chosen.index[-1])], boundary, note)


def hour_trades(trades: pd.DataFrame, last_hour: pd.Timestamp) -> list[dict]:
    """İşlem listesi → JSON: tarihler saatiyle (UTC), süre saat ve tam gün."""
    lasted = (trades["cikis_tarihi"].fillna(last_hour) - trades["giris_tarihi"]) // pd.Timedelta(hours=1)
    trades = trades.assign(saat=lasted, gun=lasted // 24)
    out = []
    for row in trades.to_dict("records"):
        for key, value in row.items():
            if key in ("giris_tarihi", "cikis_tarihi"):
                row[key] = None if pd.isna(value) else f"{value:%Y-%m-%d %H:%M}"
            elif key in ("saat", "gun"):
                row[key] = int(value)
            elif not isinstance(value, str):
                row[key] = finite_or_none(value)
        out.append(row)
    return out


def hourly_test(body: StrategyTest, *, read_or_download: Callable, read_daily: Callable, results_db: str) -> dict:
    """Saatlik test; yanıt günlük testin alanlarıyla (`strategy_test`), ayrıca `timeframe`."""
    from vela.web.strategy_test_api import sharpe_summary, single_deflated_sharpe

    refuse_unsupported(body)
    made = made_with()  # fiyatlardan önce (G-2123)
    table, warning = read_or_download(body.symbol, body.timeframe)
    hourly = clean_candles(table) if not table.empty else table
    if hourly.empty:
        raise HTTPException(502, f"{body.symbol} için veri yok.")
    if hourly.index.tz is not None:
        hourly.index = hourly.index.tz_convert("UTC").tz_localize(None)
    seen, prices, boundary, range_note = development_hours(hourly, body)
    try:
        result = run_strategy_code(body.code, seen, params=body.params, timeout=TIMEOUT, timings=TIMINGS, layers=True, orders=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    refuse_unmeasured(result)

    first_day = prices.index.normalize() == prices.index[0].normalize()
    first_day[np.flatnonzero(first_day)[-1]] = False
    positions = result["positions"].loc[prices.index].astype(float).mask(first_day, 0.0)
    if len(positions) > 1:  # son mumun kararı uygulanacak açılış yok: işlem sayılmaz (G-2291, aramadaki gibi)
        positions.iloc[-1] = positions.iloc[-2]
    assumptions = body.assumptions.model_copy(update={"execution": "next_open"})
    try:
        close, options, _, notes = measured(prices, body.symbol, assumptions.model_copy(update={"cash": "none"}), read_daily)
        _, daily_options, risk_free, cash_notes = measured(daily_candles(prices), body.symbol, assumptions, read_daily)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    if "cash_returns" in daily_options:  # günün faizi günün ilk saatinde, gün başında boşta duran paraya
        options["cash_returns"] = spread_cash(daily_options["cash_returns"], prices.index)
        options["short_interest"] = daily_options["short_interest"]
        notes += cash_notes
    cost_bps = float(effective_cost(body.symbol, body.cost_bps, assumptions))
    notes = [text for text in (HOURLY_NOTE, range_note, cost_note([body.symbol], assumptions)) if text] + notes

    def hourly_equity(series: pd.Series) -> pd.Series:
        return run_backtest(close, series, cost_bps=cost_bps, **options)["equity"]

    steps = hourly_equity(positions)
    equity = day_end(steps)
    benchmark = day_end(hourly_equity(pd.Series(1.0, index=close.index).mask(first_day, 0.0)))
    filled = next_open_fill(options["open_prices"], close)
    metrics = {**equity_metrics(equity, risk_free), "sortino": sortino(equity, risk_free), "trades": trade_count(positions),
               "hit_rate": hit_rate(filled, positions)}
    bench = {**equity_metrics(benchmark, risk_free), "sortino": sortino(benchmark, risk_free)}
    without_best = best_trades_report(
        filled.to_frame("close"), positions.to_frame("close"), lambda held: equity_metrics(day_end(hourly_equity(held["close"]))),
        cost_rate=cost_bps / 10000, cash=filled_cash(options.get("cash_returns"), "next_open"), borrow_bps=options["borrow_bps"],
        short_interest={"close"} if options.get("short_interest") else ())
    trades = add_excursions(trade_list(prices, positions, "next_open"), prices, positions, "next_open")
    trades["net_getiri"] = paid_returns(filled, positions, cost_bps, options["borrow_bps"], next_open=True)
    metrics.update(trade_summary(trades))

    start, end = (day.date().isoformat() for day in (equity.index[0], equity.index[-1]))
    notes += log_screen_trials(results_db, [{
        "ticker": body.symbol, "strategy": f"python:{result['name']}", "params": {**result["params"], "mum": body.timeframe},
        "start": start, "end": end, "period": body.period, "source": "ekran"}])
    real, real_note = real_summary(equity, benchmark, symbol_currency(body.symbol))
    if real_note:
        notes.append(real_note)
    clean_metrics = {key: (int(value) if key == "trades" else finite_or_none(value)) for key, value in metrics.items()}
    clean_metrics["real_total_return"] = real["total_return"] if real else None
    clean_benchmark = {key: finite_or_none(bench[key]) for key in ("total_return", "sharpe", "sortino", "max_drawdown")}
    clean_benchmark["real_total_return"] = real["benchmark_total_return"] if real else None
    shown = {**assumptions.model_dump(), "execution_label": EXECUTION[body.timeframe]}
    lookahead = sorted({pd.Timestamp(day).date().isoformat() for day in result["lookahead"]})
    history_id = remember(
        results_db, kind="tek", strategy=result["name"], target=body.symbol, period=body.period, cost_bps=cost_bps,
        assumptions={**shown, "timeframe": body.timeframe, **({"final_boundary": boundary} if body.cutoff else {})}, params=result["params"],
        metrics=clean_metrics, benchmark=clean_benchmark, start=start, end=end, made=made, code=body.code, equity=equity, risk_free=risk_free,
        detail={"curves": {"equity": weekly_points(equity), "benchmark_equity": weekly_points(benchmark)}, "lookahead": lookahead,
                "without_best": without_best, "notes": notes, "benchmark_label": HOLD_LABEL,
                "yearly": yearly_returns(equity, benchmark), **equity_parts(equity),
                "trade_list": listed_trades(body.symbol, trades, prices.index)})
    # Rejim tablosu bir günün getirisini önceki günün pozisyonuna yazar: gün içinde elde tutulan, bir gün geri yazılır.
    held = positions.abs().shift(1, fill_value=0.0)
    held = held.groupby(held.index.normalize()).max().shift(-1, fill_value=0.0)
    return {
        "name": result["name"], "params": result["params"], "direction": result["direction"], "timing": result["timing"],
        "timeframe": body.timeframe, "warning": warning, "metrics": clean_metrics, "benchmark": clean_benchmark,
        "benchmark_annual": {key: finite_or_none(bench[key]) for key in ("annual_return", "annual_volatility")},
        "without_best": without_best, "benchmark_label": HOLD_LABEL,
        "equity": series_to_points(equity), "benchmark_equity": series_to_points(benchmark),
        "trades": hour_trades(trades, prices.index[-1]), "lookahead": lookahead,
        "trials": screen_trials(results_db, body.period), "period": body.period, "cutoff": boundary,
        "range": {"start": body.start.isoformat() if body.start else None, "end": body.end.isoformat() if body.end else None},
        "sharpe_test": sharpe_summary(equity, benchmark, False, risk_free),
        "assumptions": shown, "cost_bps": cost_bps, "notes": notes, "history_id": history_id,
        **single_deflated_sharpe(results_db, history_id),
        "real": real, "after_costs": None, "layers": None, "risk": None, "orders": None,
        "regimes": strategy_regimes(day_end(seen["close"]), equity, benchmark, held),
        "monte_carlo": monte_carlo(steps, positions),
    }
