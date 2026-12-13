"""Parametre taraması API'si (G-112). `create_app` bu yolu bağlar.

`POST /api/strategy/sweep` `{"code", "symbol", "grid", "cost_bps", "assumptions"}`: Python stratejisini seçili
sembolde, parametre ızgarasının her kombinasyonuyla dener.

- Sadece kendi sayfamızdan kabul edilir (kod çalıştırır).
- Sadece geliştirme dönemi: kod sabit final sınırından (G-045) sonraki veriyi görmez. Tarama, doğası gereği çok
  deneme demektir; final verisinde yapılırsa o veri bir daha "görülmemiş" sayılamaz.
- Her çalışan kombinasyon bir deneme sayılır (kaynak "ekran").
- Hesap (`vela.validation.code_sweep.sweep_report`): kombinasyon tablosu, en iyinin deflated Sharpe'ı ve
  kayan pencere (eğitimde seç, sonraki yılda ölç). G-241: eğitim/test süresi ve genişleyen pencere seçilir;
  birleşik test eğrisi, verim oranı ve olasılıklar (`vela.validation.walkforward.walk_forward_report`).
- G-138: sağlamlık haritası (`vela.validation.robustness`): en iyinin komşu değerlerde de çalışıp çalışmadığı.
"""

import itertools
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from vela.web.candles import known_symbol
from vela.results.db import count_trials, log_trials
from vela.strategies.sandbox import check_code, run_strategy_code_grid
from vela.ui.saved_strategies import MAX_CODE
from vela.validation.code_sweep import sweep_report
from vela.validation.robustness import robustness_map
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, effective_cost, limited_positions, shown_cost,
                                  measure_currency, measured, usd_window)
from vela.web.history_api import remember
from vela.web.real_returns import inflation_between, real_return
from vela.web.research_api import final_boundary
import vela.data.fundamentals_pit as fundamentals_pit

MAX_PARAMS = 4
MAX_VALUES = 20
MAX_COMBOS = 200


class StrategySweep(BaseModel):
    """Parametre taraması isteği (G-112)."""
    code: str = Field(min_length=1, max_length=MAX_CODE)
    symbol: str
    grid: dict[str, list[int | float]]
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    assumptions: Assumptions = Assumptions()
    train_years: int = Field(default=3, ge=1, le=10)  # G-241: walk-forward eğitim süresi (yıl)
    test_years: int = Field(default=1, ge=1, le=3)  # test dilimi (yıl); pencere bu kadar kayar
    anchored: bool = False  # genişleyen pencere: eğitim hep ilk yıldan başlar


def grid_combos(grid: dict[str, list]) -> list[dict]:
    """Izgaranın bütün kombinasyonları (parametreler yazıldığı sırada). Sınır aşılırsa ya da boşsa ValueError."""
    if not grid:
        raise ValueError("Izgara boş: en az bir parametre ve değerleri gerekli.")
    if len(grid) > MAX_PARAMS:
        raise ValueError(f"Bir taramada en fazla {MAX_PARAMS} parametre değiştirilebilir ({len(grid)} verildi).")
    for name, values in grid.items():
        if not values:
            raise ValueError(f"{name}: en az bir değer gerekli.")
        if len(values) > MAX_VALUES:
            raise ValueError(f"{name}: en fazla {MAX_VALUES} değer verilebilir ({len(values)} verildi).")
    total = 1
    for values in grid.values():
        total *= len(dict.fromkeys(values))
    if total > MAX_COMBOS:
        raise ValueError(f"Tarama en fazla {MAX_COMBOS} kombinasyonla yapılır ({total} çıktı); ızgarayı küçült.")
    names = list(grid)
    return [dict(zip(names, combo)) for combo in itertools.product(*(list(dict.fromkeys(grid[n])) for n in names))]


def register_sweep_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                          check_own_page: Callable[[Request], None], runner: Callable | None = None) -> None:
    """Tarama yolunu ekler. read_daily(sembol): günlük mumlar; runner: kodu ızgarada çalıştıran fonksiyon."""
    run_grid = runner or run_strategy_code_grid

    @app.post("/api/strategy/sweep")
    def strategy_sweep(request: Request, body: StrategySweep) -> dict:  # async değil: tarama sunucuyu bekletmesin
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        known_symbol(body.symbol)
        try:
            check_code(body.code)  # izin verilmeyen kod veri indirilmeden reddedilir
            fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
            combos = grid_combos(body.grid)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        try:
            prices = read_daily(body.symbol)
        except Exception as exc:
            raise HTTPException(502, f"{body.symbol} için veri alınamadı: {exc}") from None
        if prices.empty:
            raise HTTPException(502, f"{body.symbol} için veri yok.")
        boundary = final_boundary({body.symbol: prices})
        development = prices[prices.index < boundary]  # kod final dönemini hiç görmez
        if development.empty:
            raise HTTPException(400, f"{body.symbol} için geliştirme döneminde veri yok.")

        try:
            # USD ölçümünde dönem kurun ilk gününden başlar (gerçek veri 06.12); tarama bu dönemde yapılır.
            local_development = development  # tavan/taban kilidi kırpılmamış yerel fiyatla (ilk günün önceki kapanışı)
            development, window_note = usd_window(development, body.symbol, body.assumptions, read_daily)
            result = run_grid(body.code, development, combos)
            close, options, risk_free, notes = measured(development, body.symbol, body.assumptions, read_daily)
            if window_note:
                notes.insert(0, window_note)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        # G-122: nakit faizi seçiliyse boştaki para faiz kazanır (options) ve Sharpe'lar faize göre ölçülür.
        # 07.12: piyasaya göre koşullar (seçiliyse): açığa satış kısıtı ve sembolün maliyeti.
        cost_bps = effective_cost(body.symbol, body.cost_bps, body.assumptions, local_development,
                                  read_daily)  # G-310: yerel ve kırpılmamış geçmiş
        short_notes = []
        locked = 0  # tavan/taban yüzünden işlemi ertesi güne kalan kombinasyonlar (G-169)
        for combo in result["results"]:
            if combo.get("positions") is not None:
                combo["positions"], short_note = allowed_positions(combo["positions"], body.symbol, body.assumptions)
                if short_note and not short_notes:
                    short_notes.append(short_note)
                combo["positions"], limit_note = limited_positions(combo["positions"], local_development, body.symbol,
                                                                   body.assumptions)  # G-169: tavan/taban
                if limit_note:
                    locked += 1
        notes += [text for text in (cost_note([body.symbol], body.assumptions, {body.symbol: cost_bps}), *short_notes) if text]
        if locked:
            notes.append(f"Tavan/taban kuralı: {locked} kombinasyonda kilitli günde alım ya da satım yapılamadı; "
                         "işlem ertesi güne kaldı.")
        report = sweep_report(result["results"], close, cost_bps=cost_bps, options=options, risk_free=risk_free,
                              train_years=body.train_years, test_years=body.test_years, anchored=body.anchored)
        robustness = robustness_map(report["combos"], {name: list(dict.fromkeys(values)) for name, values in body.grid.items()},
                                    benchmark_sharpe=report["benchmark"]["sharpe"])
        info, real_note = inflation_between(close.index[0], close.index[-1], measure_currency(body.symbol, body.assumptions))
        real = None
        if info is None:
            notes.append(real_note)
        else:
            real = {**info, "best_total_return": real_return(report["best"]["total_return"], info["inflation"]),
                    "benchmark_total_return": real_return(report["benchmark"]["total_return"], info["inflation"])}

        start, end = development.index[0].date().isoformat(), development.index[-1].date().isoformat()
        log_trials(results_db, [{  # her kombinasyon bir deneme; tek işlemde yazılır (08.12)
            "ticker": body.symbol, "strategy": f"python:{result['name']}", "params": combo["params"],
            "start": start, "end": end, "period": "gelistirme", "source": "ekran",
        } for combo in report["combos"] if not combo.get("error")])
        if report["walk_forward"] is None:
            notes.append(f"Kayan pencere hesaplanamadı: en az {body.train_years + body.test_years} yıllık geliştirme verisi "
                         f"gerekir ({body.train_years} yıl eğitim + {body.test_years} yıl test).")
        history_id = remember(  # G-117: taramanın en iyi kombinasyonu geçmişe yazılır
            results_db, kind="tarama", strategy=result["name"], target=body.symbol, period="gelistirme",
            cost_bps=shown_cost(cost_bps), assumptions=body.assumptions.model_dump(), params=report["best"]["params"],
            metrics={**report["best"], "real_total_return": real["best_total_return"] if real else None},
            benchmark={**report["benchmark"], "real_total_return": real["benchmark_total_return"] if real else None},
            start=start, end=end, code=body.code)
        return {
            "name": result["name"],
            "direction": result["direction"],
            "defaults": result["params"],
            "symbol": body.symbol,
            "period": "gelistirme",
            "cutoff": boundary.date().isoformat(),
            "start": start,
            "end": end,
            "grid": body.grid,
            "assumptions": body.assumptions.model_dump(),
            "notes": notes,
            "real": real,
            **report,
            "robustness": robustness,
            "lookahead": len(result["lookahead"]) > 0,
            "trials": count_trials(results_db, "gelistirme", source="ekran"),
            "history_id": history_id,
        }
