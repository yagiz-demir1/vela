"""Faktör portföy testi API'si (G-390, Yağız 11.12): bir listenin hisselerini finansal orana göre sırala, en iyi ve en
kötü N hisseyi eşit ağırlıkla tut, dönem başında yeniden dengele; listenin eşit ağırlıklısı ve piyasa endeksiyle karşılaştır.

`GET /api/factor/ratios`: sıralanabilecek oranlar (`fundamentals_pit.RATIOS`; yeni oran eklenince burada da görünür).
`POST /api/strategy/factor` `{"universe", "factor", "direction"?, "n", "every", "cost_bps", "assumptions"}`.

- Oranlar nokta-zamanlıdır (açıklanma gününden sonra; G-284). Sıralama günü dönemin ilk işlem günüdür; işlem o günün
  kapanışında ("ertesi gün" varsayımında bir gün sonra). Zarar eden şirketin F/K'sı, FD/FAVÖK'ü yoktur: sıralamaya girmez.
- Endeks listesinde eski üyeler de okunur ve her hisse sadece üye olduğu günlerde sıralanır (`membership.py`). Üyelik
  geçmişi olmayan dönem ya da endeks olmayan liste için hayatta kalma uyarısı döner (`survivorship`).
- Sadece geliştirme dönemi (final dönemi açılmaz); her test bir deneme sayılır (kaynak "ekran").
- Maliyet (sabit, piyasaya göre, hacme göre), ölçüm para birimi ve nakit faizi varsayımları portföy hesabındaki
  yardımcılarla; açığa satış, ödünç ve tavan/taban kuralı yok (sadece alım, ayda bir işlem).
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

import vela.data.fundamentals_pit as fundamentals_pit
from vela.data import membership
from vela.engine.factor import binomial_chance, equal_targets, rebalance_days, run_rebalanced, selections
from vela.engine.portfolio import align_closes
from vela.metrics import finite_or_none
from vela.research.evaluate import weekly_points
from vela.results.db import count_trials, log_trial
from vela.web.assumptions import Assumptions, cost_note, measured, portfolio_cost, usd_window
from vela.web.benchmarks import market_index
from vela.web.portfolio_measure import portfolio_cash, portfolio_currencies, summary_metrics
from vela.web.real_returns import inflation_between, real_return
from vela.web.research_api import final_boundary
from vela.web.universe import read_frame, universe

MAX_SYMBOLS = 700  # S&P 500 ve eski üyeleri sığsın
MAX_N = 50
READ_WORKERS = 8  # finansal tablolar sembol başına ayrı istek: aynı anda okunur
LOWER_IS_BETTER = {"fk", "pddd", "fd_favok", "borc_ozk"}  # ucuzluk ve borç: küçük olan iyi sayılır
LOSS_EMPTY = {"fk", "fd_favok"}  # zarar (ya da negatif FAVÖK) varken oran yok
FEW_PERIODS = 24


class FactorTest(BaseModel):
    """Faktör portföy testi isteği."""
    universe: str = Field(min_length=1, max_length=80)
    factor: str = Field(min_length=1, max_length=40)
    direction: Literal["dusuk", "yuksek"] | None = None  # boşsa oranın varsayılanı
    n: int = Field(default=10, ge=1, le=MAX_N)
    every: Literal["ay", "ceyrek", "yil"] = "ay"
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    assumptions: Assumptions = Assumptions()


def _day(value) -> str:
    return pd.Timestamp(value).date().isoformat()


def register_factor_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                           check_own_page: Callable[[Request], None],
                           prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    """Faktör testi yollarını ekler. read_daily(sembol): günlük mumlar (finansal veri istenmişse `fin_*` sütunlarıyla)."""

    @app.get("/api/factor/ratios")
    def factor_ratios() -> list[dict]:
        return [{"key": key, "title": title, "unit": unit, "lower_better": key in LOWER_IS_BETTER}
                for key, (title, unit) in fundamentals_pit.RATIOS.items()]

    @app.post("/api/strategy/factor")
    def strategy_factor(request: Request, body: FactorTest) -> dict:  # async değil: test sunucuyu bekletmesin
        check_own_page(request)
        if body.factor not in fundamentals_pit.RATIOS:
            raise HTTPException(400, f"Bilinmeyen finansal oran: {body.factor}")
        column = fundamentals_pit.COLUMN_PREFIX + body.factor
        direction = body.direction or ("dusuk" if body.factor in LOWER_IS_BETTER else "yuksek")
        lower_better = direction == "dusuk"

        # 1) Semboller: endeks listesinde eski üyeler de (toplu test ve karmadaki gibi).
        members = universe(body.universe)
        symbols, current, index, events = members.symbols, members.current, members.index, members.events
        if len(symbols) > MAX_SYMBOLS:
            raise HTTPException(400, f"Faktör testi en fazla {MAX_SYMBOLS} sembolle yapılır ({len(symbols)}).")

        # 2) Veri: fiyatlar ve nokta-zamanlı finansal oranlar, aynı anda; sadece geliştirme dönemi.
        prefetch(symbols)

        def read(symbol: str):
            return symbol, *read_frame(lambda s: fundamentals_pit.run_with(True, read_daily, s), symbol)

        frames, failed = {}, {}
        with ThreadPoolExecutor(max_workers=READ_WORKERS) as pool:
            for symbol, frame, error in pool.map(read, symbols):
                if error:
                    failed[symbol] = error
                else:
                    frames[symbol] = frame
        if not frames:
            raise HTTPException(502, "Hiçbir sembolün verisi yüklenemedi.")
        boundary = final_boundary(frames)
        development = {s: f[f.index < boundary] for s, f in frames.items()}
        development = {s: f for s, f in development.items() if not f.empty}
        no_ratio = sorted(s for s, f in development.items() if column not in f or f[column].isna().all())

        # 3) Ölçüm para birimindeki kapanışlar.
        notes: list[str] = []
        errors: dict[str, str] = {}
        measured_frames: dict[str, pd.DataFrame] = {}
        for symbol, frame in development.items():
            try:
                window, _ = usd_window(frame, symbol, body.assumptions, read_daily)
                measured_frames[symbol] = window.assign(
                    close=measured(window, symbol, body.assumptions, read_daily).close)
            except ValueError as exc:
                errors[symbol] = str(exc)
        if not measured_frames:
            raise HTTPException(400, "Hiçbir sembol seçilen para biriminde ölçülemedi.")
        closes = align_closes(measured_frames)

        # 4) Sıralama günleri, o gün üye ve hayatta olanlar, o gün bilinen oranlar.
        days = rebalance_days(closes.index, body.every)
        if body.assumptions.execution == "next_open":  # işlem bir gün sonra (portföy hesabı kapanışla çalışır)
            position = closes.index.get_indexer(days) + 1
            keep = position < len(closes.index)
            days, trade_days = days[keep], closes.index[position[keep]]
            notes.append("İşlemler sıralama gününden bir gün sonraki kapanışta varsayıldı.")
        else:
            trade_days = days
        # Sıralama günü verisi başlamış, işlem günü verisi bitmemiş olmalı (borsadan çıktıktan sonra alınmaz).
        alive = pd.DataFrame({s: (days >= f.index[0]) & (trade_days <= f.index[-1])
                              for s, f in measured_frames.items()}, index=days)[closes.columns]
        if index:
            members = pd.DataFrame({s: membership.member_mask(index, s, days, current=s in current,
                                                              events=events).to_numpy() for s in closes.columns},
                                   index=days)
        else:
            members = pd.DataFrame(True, index=days, columns=closes.columns)
        members &= alive
        values = pd.DataFrame(index=days, columns=closes.columns, dtype=float)
        for symbol in closes.columns:
            frame = development[symbol]
            if column in frame:
                series = frame[column].astype(float)
                # Son işlem gününün değeri (o gün boşsa boş kalır: zarar eden şirketin eski F/K'sı taşınmaz).
                values[symbol] = series.sort_index().reindex(days, method="ffill").to_numpy()
        picks = selections(values, members, body.n, lower_better)
        ready = picks.index[picks["eligible"] >= body.n]
        if ready.empty:
            most = int(picks["eligible"].max()) if len(picks) else 0
            raise HTTPException(400, f"Hiçbir dengeleme gününde {body.n} hissenin oranı yok (en çok {most}). "
                                     "N'yi küçült ya da finansal verisi olan bir liste seç.")
        trade_days = trade_days[days.get_loc(ready[0]):]
        picks = picks.loc[ready[0]:]
        if len(picks) < 2:
            raise HTTPException(400, "En az iki dengeleme günü gerekiyor: dönem çok kısa.")
        start = trade_days[0]
        window = closes.loc[start:]
        everyone = {day: [s for s in members.columns if members.at[rank, s] and not np.isnan(window.at[day, s])]
                    for rank, day in zip(picks.index, trade_days)}
        targets = {
            "best": equal_targets(dict(zip(trade_days, picks["best"])), window.columns),
            "worst": equal_targets(dict(zip(trade_days, picks["worst"])), window.columns),
            "all": equal_targets(everyone, window.columns),
        }

        # 5) Maliyet, nakit, hesap.
        costs = portfolio_cost(list(window.columns), body.cost_bps, body.assumptions, read_daily,
                               {s: development[s] for s in window.columns})
        cash_frames = {s: f.loc[start:] for s, f in measured_frames.items()}
        cash_frames = {s: f for s, f in cash_frames.items() if not f.empty}
        cash_returns, risk_free, cash_notes = portfolio_cash(cash_frames, body.assumptions, read_daily)
        if cash_returns is not None:
            cash_returns = cash_returns.reindex(window.index).fillna(0.0)
            risk_free = risk_free.reindex(window.index).fillna(0.0) if risk_free is not None else None
        notes += cash_notes
        sharpe_base = risk_free if risk_free is not None else cash_returns
        runs = {key: run_rebalanced(window, weights, cost_bps=costs, cash_returns=cash_returns)
                for key, weights in targets.items()}
        parts = {}
        for key, result in runs.items():
            turnover = result.attrs["turnover"][1:]  # ilk alım ciro sayılmaz
            parts[key] = {"metrics": summary_metrics(result["equity"], sharpe_base),
                          "turnover": float(np.mean(turnover)) / 2 if turnover else 0.0,  # tek yön, dengeleme başına
                          "curve": weekly_points(result["equity"])}
        bench = _index_curve(window, measured_frames, body.assumptions, read_daily, sharpe_base, notes)
        if bench is not None:
            parts["index"] = bench

        # 6) Dönem dönem: en iyi N eşit ağırlıklıyı geçti mi (şans testi: yazı-tura).
        # Dönem getirisi: bir dengelemenin sonrasından sonraki dengelemenin maliyetinden öncesine. Eşit sonuç (iki
        # portföy aynıysa) sayılmaz.
        edges = list(trade_days) + [window.index[-1]]
        wins = total = ties = 0
        for a, b in zip(edges[:-1], edges[1:]):
            if b <= a:
                continue
            best = runs["best"]["before_trade"][b] / runs["best"]["equity"][a]
            plain = runs["all"]["before_trade"][b] / runs["all"]["equity"][a]
            if np.isclose(best, plain, rtol=0, atol=1e-12):
                ties += 1
                continue
            total += 1
            wins += int(best > plain)
        periods = {"count": total, "best_wins": wins, "ties": ties, "chance": binomial_chance(wins, total)}

        # 7) Notlar ve uyarılar.
        survivorship = membership.survivorship_note(index, start) if index else (
            f"{body.universe} bir endeks listesi değil: üyelik geçmişi yok, bütün dönemde bugünkü liste kullanıldı. "
            "Sonradan eklenen başarılı şirketler baştan beri listede olduğu için sonuç yukarı sapabilir "
            "(hayatta kalma yanılgısı).")
        coverage = [int(count) for count in picks["eligible"]]
        notes.append(f"Finansal veri {_day(start)} gününden itibaren yeterli ({body.n} hisse); test bu günde başladı. "
                     f"Sıralanan hisse sayısı dengeleme başına {min(coverage)}–{max(coverage)}.")
        if no_ratio:
            notes.append(f"{len(no_ratio)} hissede bu oran hiç yok (finansal veri bulunamadı ya da hisse değil); "
                         "sıralamaya girmedi.")
        if body.factor in LOSS_EMPTY:
            notes.append("Zarar eden (ya da FAVÖK'ü negatif) şirketlerin bu oranı yok: o dönemde sıralamaya girmedi.")
        if any(count < 2 * body.n for count in coverage):
            notes.append(f"Bazı dengelemelerde hisse sayısı 2×{body.n}'den az: en iyi ve en kötü listeler kesişti.")
        if ties:
            notes.append(f"{ties} dönemde en iyi {body.n} ile listenin eşit ağırlıklısı aynı sonucu verdi (aynı hisseler); "
                         "kazanma sayısına katılmadı.")
        if total < FEW_PERIODS:
            notes.append(f"Sadece {total} dönem var: farkın şans olup olmadığını söylemek için az (en az {FEW_PERIODS} "
                         "önerilir). Finansal geçmiş çoğu hissede 4–5 yıl.")
        if (text := cost_note(list(window.columns), body.assumptions, costs if isinstance(costs, dict) else None)):
            notes.append(text)
        if body.assumptions.currency != "local":
            notes.append(f"Sonuçlar {body.assumptions.currency} bazında; oranlar yerel tablolardan.")
        notes.append("Pozisyonlar iki dengeleme arasında kendi fiyatıyla büyür; borsadan çıkan hisse son fiyatında "
                     "bekler ve sonraki dengelemede satılır. Açığa satış ve tavan/taban kuralı yok.")
        real_info, real_note = inflation_between(window.index[0], window.index[-1],
                                                 portfolio_currencies(cash_frames or measured_frames,
                                                                      body.assumptions)[1])
        inflation = real_info["inflation"] if real_info else None
        for part in parts.values():
            part["metrics"]["real_total_return"] = real_return(part["metrics"]["total_return"], inflation)
        if real_info is None:
            notes.append(real_note)

        first_day, last_day = _day(window.index[0]), _day(window.index[-1])
        log_trial(results_db, {"ticker": body.universe, "strategy": f"faktor:{body.factor}",
                               "params": {"yon": direction, "n": body.n, "siklik": body.every},
                               "start": first_day, "end": last_day, "period": "gelistirme", "source": "ekran"})
        last = picks.index[-1]
        latest_names = sorted(set(picks.at[last, "best"]) | set(picks.at[last, "worst"]))
        history = [{"day": _day(day), "best": row["best"], "worst": row["worst"], "eligible": int(row["eligible"])}
                   for day, row in picks.iterrows()]
        return {
            **parts,
            "factor": body.factor, "title": fundamentals_pit.RATIOS[body.factor][0], "direction": direction,
            "n": body.n, "every": body.every, "universe": body.universe,
            "symbols": len(closes.columns), "rebalances": len(picks), "periods": periods,
            "latest": {"day": _day(last), "best": picks.at[last, "best"], "worst": picks.at[last, "worst"],
                       "values": {s: finite_or_none(values.at[last, s]) for s in latest_names}},
            "history": history,
            "survivorship": survivorship,
            "period": "gelistirme", "cutoff": _day(boundary), "start": first_day, "end": last_day,
            "cost_bps": body.cost_bps, "assumptions": body.assumptions.model_dump(),
            "notes": notes, "errors": errors, "failed": failed,
            "trials": count_trials(results_db, "gelistirme", source="ekran"),
        }


def _index_curve(window: pd.DataFrame, measured_frames: dict, assumptions: Assumptions,
                 read_daily: Callable[[str], pd.DataFrame], sharpe_base, notes: list[str]) -> dict | None:
    """Listenin piyasasının ana endeksi (al-tut, maliyetsiz), aynı günlerde ve aynı ölçüm parasında; yoksa None."""
    sample = portfolio_currencies(measured_frames, assumptions)[2]
    symbol = market_index(sample)
    if symbol is None:
        return None
    try:
        frame = read_daily(symbol)
        frame = frame[frame.index <= window.index[-1]]
        close = measured(frame, symbol, assumptions, read_daily).close
    except Exception as exc:
        notes.append(f"Endeks ({symbol}) karşılaştırması yapılamadı: {getattr(exc, 'detail', None) or exc}")
        return None
    close = close.reindex(close.index.union(window.index)).ffill().reindex(window.index)
    if close.isna().iloc[0]:
        notes.append(f"Endeks ({symbol}) verisi test başlangıcını kapsamıyor; karşılaştırılmadı.")
        return None
    equity = close / close.iloc[0]
    return {"symbol": symbol, "metrics": summary_metrics(equity, sharpe_base), "curve": weekly_points(equity)}
