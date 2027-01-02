"""Toplu test API'si (G-108). `create_app` bu yolu bağlar.

`POST /api/strategy/batch` `{"code", "universe", "cost_bps"}`: Python stratejisini bir izleme listesinin bütün
sembollerinde çalıştırır; sembol başına sonucu al-tut'la yan yana döndürür.

- Sadece kendi sayfamızdan kabul edilir (kod çalıştırır).
- Sadece geliştirme dönemi: kod sabit final sınırından (G-045) sonraki veriyi görmez. Final testi tek sembolde,
  uyarıyla yapılır (`/api/strategy/test`); otuz sembolde birden final açmak o veriyi tek seferde tüketirdi.
- Katmanlı strateji (spot, vadeli, opsiyon) her sembolde tek sembol testinin hesabıyla ölçülür (G-1701); gereken verisi
  (opsiyonda oynaklık, vadelide faiz) olmayan sembol tahminle doldurulmaz, `errors`'a yazılır.
- Her sembol bir deneme sayılır (kaynak "ekran"): deflated Sharpe eşiği denenen her şeyi görsün.
"""

import statistics
from dataclasses import dataclass, field
from functools import partial
from typing import Callable, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, PrivateAttr

from vela.data.symbols import display_name
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.metrics import equity_metrics, finite_or_none, hit_rate, sortino, trade_count
from vela.engine.layers import Leg
from vela.engine.mixed_cash import earned, fx_table, spread_fx, with_slots
from vela.engine.orders import Orders, add_summaries
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.engine.risk import halt_on_drawdown
from vela.engine.sessions import daily_result, spread_cash
from vela.indicators.coverage import flat_notes, late_notes, roll_notes
from vela.research import bars
from vela.research.chance import cash_curve, screen_chance
from vela.research.evaluate import SKIPPABLE, Member, evaluate_candidate, members_only, portfolio_weights, weekly_points
from vela.research.layered import LayeredBook
from vela.results.db import log_screen_trials, screen_trials
from vela.strategies.sandbox import run_strategy_code_many
from vela.ui.saved_strategies import MAX_CODE
from vela.ui.workshop import excursion_values, filled_fx, measured_bars, next_open_fill
from vela.web.assumptions import (Assumptions, allowed_positions, cost_note, effective_cost,
                                  limited_positions, measure_currency, measured, portfolio_cost, short_interest_notes, symbol_notes,
                                  usd_window)
from vela.web.history_api import ORIGIN_PATTERN, remember, seen_along, seen_with
from vela.web.layered_measure import (LAYERED_EXECUTIONS, RISK_WITH_LAYERS, account_for, layer_notes, layered_assumptions,
                                      layered_trades)
from vela.web.order_measure import (IN_CODE_AND_WINDOW, NO_ORDERS, OrderSteps, order_notes, order_steps, step_result,
                                    used_orders)
from vela.web.portfolio_measure import collateral_fx, lag_for_execution, portfolio_cash, portfolio_currencies, short_interest_symbols
from vela.web.real_returns import inflation_between, real_return
from vela.web.trade_measures import measure_summary, paid_returns, trade_summary
from vela.web.universe import Universe, load_development, lookahead_found, member_notes, universe
from vela.web.risk_settings import RiskSettings, risk_notes, risk_summary, sized_positions, stored_assumptions
from vela.web.strategy_support import check_supported
from vela.web.version import made_with
import vela.data.fundamentals_pit as fundamentals_pit
from vela.validation.cross_symbol import beats, summarize as cross_summary
from vela.validation.luck import MIN_WEEKS, WEEK_SECONDS, Timing, annual_edge, timing_returns

MAX_SYMBOLS = 900  # en büyük hazır liste: S&P 500 ve fiyatı olan eski üyeleri (G-361, 11.12)
SUMMARY_KEYS = ("total_return", "sharpe", "max_drawdown")
MEASURED_KEYS = (*SUMMARY_KEYS, "sortino")  # portföy özetinde ayrıca (G-1460); "kurallarsız" karşılaştırmada yok


class StrategyBatch(BaseModel):
    """Toplu test isteği (G-108)."""
    code: str = Field(min_length=1, max_length=MAX_CODE)
    universe: str
    cost_bps: float = Field(default=10.0, ge=0, le=500)
    params: dict | None = None
    assumptions: Assumptions = Assumptions()  # test varsayımları (G-111)
    risk: RiskSettings = RiskSettings()  # zarar kes ve boyut her sembolde; azami düşüş portföy özetinde
    cross: bool = False  # G-540: çapraz test özeti de dönsün
    discovery: list[str] = Field(default_factory=list, max_length=5000)  # G-540: fikrin bulunduğu semboller
    origin: str | None = Field(default=None, pattern=ORIGIN_PATTERN)  # G-1262: gönderildiği geçmiş kaydı
    timeframe: Literal["1h", "2h", "4h", "1d", "1w"] | None = None  # G-1772: boşsa kodun kendi mumu; saatlik reddedilir
    _timings: dict[str, Timing] | None = PrivateAttr(default=None)  # G-2020: sunucu içi; çapraz testin haftalık getirileri buraya



def _edge(symbol: str, strategy: pd.Series, benchmark: pd.Series, cash: pd.Series | None, timings: dict[str, Timing]) -> float | None:
    """Sembolün aynı riskteki al-tut'a göre yıllık farkı; al-tut'tan ayrışmıyorsa 0, geçmişi kısaysa ya da al-tut ölçülemiyorsa None."""
    weekly, hold = weekly_points(strategy), weekly_points(benchmark)
    if len(weekly) <= MIN_WEEKS or min(point["value"] for point in hold) <= 0:
        return None
    idle = cash_curve(cash)
    if weekly[0]["value"] <= 0:  # ilk hafta bitmeden battı: kaybın kendi haftasında sayılması için başlangıç günü eklenir (G-2241)
        before = int(weekly[0]["time"]) - WEEK_SECONDS
        weekly = [{"time": before, "value": float(strategy.iloc[0]) or 1.0}, *weekly]
        hold = [{"time": before, "value": float(benchmark.iloc[0])}, *hold]
        idle = idle and [{"time": before, "value": 1.0}, *idle]
    timing = timing_returns(_until_ruin(weekly), hold, idle)
    if timing is None:  # al-tut'un aynısı: haftaları ortak getiriye sıfırla girer
        weeks = np.array([int(point["time"]) // WEEK_SECONDS for point in weekly[1:]])
        values = np.full(weeks[-1] - weeks[0] + 1, np.nan, dtype=np.float32)
        values[weeks - weeks[0]] = 0.0
        timings[symbol] = int(weeks[0]), values
        return 0.0
    timings[symbol] = timing
    return annual_edge(timing)


def _until_ruin(weekly: list[dict]) -> list[dict]:
    """Sermayesi biten strateji o hafta neredeyse hepsini kaybetmiş, sonra işlem yapmamış sayılır: kaybı sayımdan düşmez."""
    ruin = next((number for number, point in enumerate(weekly) if point["value"] <= 0), None)
    if not ruin:
        return weekly
    left = weekly[ruin - 1]["value"] * 1e-6
    return [*weekly[:ruin], *({**point, "value": left} for point in weekly[ruin:])]


def symbol_row(symbol: str, close: pd.Series, positions: pd.Series, cost_bps: float, options: dict | None = None,
               risk_free: pd.Series | None = None, inflation: float | None = None,
               timings: dict[str, Timing] | None = None, hold: pd.Series | None = None,
               stepped: OrderSteps | None = None, prices: pd.DataFrame | None = None, book: LayeredBook | None = None) -> dict:
    """Bir sembolün satırı: strateji ve al-tut metrikleri (tek sembol testiyle aynı hesap).

    close ölçüm para birimindedir; options `run_backtest`'in varsayım seçenekleridir (G-111; nakit faizi dahil).
    risk_free verilirse Sharpe faize göre ölçülür; inflation (dönem enflasyonu) verilirse reel getiriler dolar (G-122).
    timings verilirse (çapraz test, G-2141) sembolün aynı riskteki al-tut'un üstünde kalan haftalık getirisi oraya yazılır ve
    satıra yıllık farkı (`edge`) girer.
    hold verilirse al-tut o pozisyonlarla ölçülür (G-1160: endeks listesinde sadece üyelik günleri 1); yoksa hep 1.
    stepped (G-1412): gün içi emirli stratejinin adımları; verilirse strateji onlardan ölçülür.
    book (G-1701): katmanlı stratejinin bu sembollük hesabı; getiri ve işlemler ondan okunur.
    prices: aynı günlerin yerel mumları; verilirse kâr faktörü ile ortalama en kötü / en iyi nokta da ölçülür (G-1460).
    """
    options = options or {}
    positions = positions.loc[close.index]
    if book is not None:
        strategy_equity = book.portfolio(pd.DataFrame({symbol: True}, index=close.index))["equity"]
    elif stepped is None:
        strategy_equity = run_backtest(close, positions, cost_bps=cost_bps, **options)["equity"]
    else:
        positions = stepped.positions
        strategy_equity = daily_result(step_result(stepped, cost_bps, options))["equity"]
    if hold is None:
        bench_equity = run_buy_and_hold(close, cost_bps=cost_bps, **options)["equity"]
    else:
        bench_equity = run_backtest(close, hold.loc[close.index], cost_bps=cost_bps, **options)["equity"]
    edge = None if timings is None else {"edge": _edge(symbol, strategy_equity, bench_equity, options.get("cash_returns"), timings)}
    strategy = equity_metrics(strategy_equity, risk_free)
    benchmark = equity_metrics(bench_equity, risk_free)
    sharpe, bench_sharpe = finite_or_none(strategy["sharpe"]), finite_or_none(benchmark["sharpe"])
    ratio, bench_ratio = finite_or_none(sortino(strategy_equity, risk_free)), finite_or_none(sortino(bench_equity, risk_free))
    if hold is not None and not hold.loc[close.index].iloc[:-1].any():  # dönemde hiç üye değildi: ikisi de sadece nakit
        sharpe = bench_sharpe = ratio = bench_ratio = None
    total, bench_total = finite_or_none(strategy["total_return"]), finite_or_none(benchmark["total_return"])
    return {
        "symbol": symbol,
        "name": display_name(symbol),
        "total_return": total,
        "real_total_return": real_return(total, inflation),
        "bench_real_total_return": real_return(bench_total, inflation),
        "sharpe": sharpe,
        "sortino": ratio,
        "max_drawdown": finite_or_none(strategy["max_drawdown"]),
        "trades": int(trade_count(positions)) if book is None else book.trade_count(),
        "bench_total_return": bench_total,
        "bench_sharpe": bench_sharpe,
        "bench_sortino": bench_ratio,
        "beat": beats(sharpe, bench_sharpe),
        **(edge or {}),
        **(_layer_measures(symbol, book) if book is not None else
           _trade_measures(prices if stepped is not None else measured_bars(prices, close, options.get("open_prices"), options.get("fx")), close, positions,
                           cost_bps, options, stepped)
           if prices is not None else {}),
    }


def _layer_measures(symbol: str, book: LayeredBook) -> dict:
    """Katmanlı stratejide sembolün işlem ölçüleri: tek testteki işlem listesinden."""
    return {**trade_summary(layered_trades(book.accounts[symbol], book.symbol_runs()[symbol])),
            "hit_rate": finite_or_none(book.win_rate())}


def _trade_measures(prices: pd.DataFrame, close: pd.Series, positions: pd.Series, cost_bps, options: dict,
                    stepped: OrderSteps | None) -> dict:
    """G-1460: sembolün işlem ölçüleri, tek testteki işlem listesiyle aynı kurallarla (`strategy_test_api`). `prices`: ölçüm
    parasındaki mumlar (G-2259); emirli adımlar kendisi çevirir, yerel mumları alır."""
    execution = "close" if stepped is not None else options.get("execution", "close")
    borrow_bps, next_open = options.get("borrow_bps", 0.0), execution == "next_open"
    if stepped is not None:
        filled, trades = stepped.measured["close"], stepped.trades(prices, options.get("fx"))
        fx = spread_fx(options.get("fx"), filled.index)
        trades["net_getiri"] = paid_returns(filled, positions, cost_bps, borrow_bps, next_open, fx)
        summary = trade_summary(trades)
    else:  # G-1299: satırda işlem tablosu gösterilmez; en kötü / en iyi nokta tablo kurmadan
        filled = next_open_fill(options["open_prices"], close) if next_open else close
        fx = None if options.get("fx") is None else filled_fx(options["fx"], execution)
        worst, best = excursion_values(prices, positions, execution)
        summary = measure_summary(paid_returns(filled, positions, cost_bps, borrow_bps, next_open, fx), worst, best)
    return {**summary, "hit_rate": finite_or_none(hit_rate(filled, positions, fx))}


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
    stepped: dict[str, OrderSteps] = field(default_factory=dict)  # G-1412: gün içi emirlerin adımları
    plain_stepped: dict[str, OrderSteps] = field(default_factory=dict)  # aynı adımlarda, Risk penceresi olmadan
    books: dict[str, LayeredBook] = field(default_factory=dict)  # G-1701: katmanlı stratejide sembolün hesabı

    def book(self, cash: pd.Series | None) -> LayeredBook | None:
        """Bütün sembollerin hesapları tek kitapta (yeniden hesaplanmaz); katmanlı strateji değilse None."""
        if not self.books:
            return None
        runs = {symbol: own.symbol_runs()[symbol] for symbol, own in self.books.items()}
        return LayeredBook({symbol: own.accounts[symbol] for symbol, own in self.books.items()}, cash, {1.0: runs})


@dataclass
class _Ordered:
    """G-1412: her sembolün gün içi emirleri (koddan ya da Risk penceresinden) ve kesilmemiş mumları."""
    orders: dict[str, Orders]
    fresh: dict[str, pd.Series]
    history: dict[str, pd.DataFrame]
    in_code: bool

    def steps(self, body: StrategyBatch, window: pd.DataFrame, close: pd.Series, signal: pd.Series, symbol: str,
              plain: bool = False) -> OrderSteps:
        """`plain`: Risk penceresindeki kurallar olmadan; koddaki emirler stratejinin parçasıdır, kalır."""
        if symbol not in self.orders:
            raise ValueError(NO_ORDERS)
        orders = Orders() if plain and not self.in_code else self.orders[symbol]
        return order_steps(window, close, signal.loc[window.index], symbol, orders, self.fresh.get(symbol), "kapanis",
                           body.assumptions, self.history[symbol], RiskSettings() if plain else body.risk)


@dataclass
class _Layered:
    """G-1701: her sembolün katmanları ve kesilmemiş mumları. `assumptions`: kullanıcının işlem zamanı burada durur;
    `body.assumptions` "kapanış"tır, çünkü gecikme katmanların içindedir (tek sembol testindeki gibi)."""
    legs: dict[str, list[Leg]]
    history: dict[str, pd.DataFrame]
    assumptions: Assumptions
    texts: list[str]  # varsayımların katmanlı stratejide değişen kısmı

    def book(self, symbol: str, window: pd.DataFrame, close: pd.Series, cost_bps, cash: pd.Series | None,
             read_daily: Callable[[str], pd.DataFrame], member: Member | None) -> LayeredBook:
        if symbol not in self.legs:
            raise ValueError("Strateji bu sembolde katman döndürmedi.")
        inside = None if member is None else member(symbol, window.index).to_numpy(dtype=bool)
        account = account_for(symbol, window, self.legs[symbol], cost_bps, self.assumptions, read_daily, close,
                              self.history[symbol], inside)
        return LayeredBook({symbol: account}, cash)


def measure_symbols(body: StrategyBatch, development: dict[str, pd.DataFrame], positions: dict[str, pd.Series],
                    raw_positions: dict[str, pd.Series], errors: dict[str, str],
                    read_daily: Callable[[str], pd.DataFrame], timings: dict | None,
                    member: Member | None = None, ordered: _Ordered | None = None,
                    layered: _Layered | None = None) -> _Measured:
    """G-111: her sembol kendi ölçüm serisiyle (USD çevrimi, açılış fiyatı); sembol satırları ve portföy özetinin girdisi.

    `positions` portföy özetinin pozisyonlarıyla, `raw_positions` risk kuralsız (ama piyasa kurallı) pozisyonlarla,
    `development` USD ölçümünde kısalan dönemle güncellenir. Ölçülemeyen sembol `errors`'a yazılır ve çıkarılır.
    `member` (endeks listesinde): satırın al-tut'u da sadece üyelik günlerinde alımdadır ve stratejiyle aynı
    kurallarla girer çıkar (tavan/taban, maliyet, boştaki paranın faizi; G-1160). `ordered` (G-1412): gün içi emirler.
    `layered` (G-1701): katmanlı strateji; açığa satış kısıtı ona uygulanmaz (vadeliyle yapılır).
    """
    out = _Measured()
    rules = body.assumptions if layered is None else body.assumptions.model_copy(update={"shorts": "allow"})
    inflations: dict[tuple, tuple] = {}  # (para birimi, ilk gün, son gün) → (bilgi, not): dosya bir kez okunur
    for symbol, series in list(positions.items()):
        try:
            # USD ölçümünde sembolün dönemi kurun ilk gününden başlar (gerçek veri 06.12: BIST 2000, USDTRY 2005).
            window, window_note = usd_window(development[symbol], symbol, body.assumptions, read_daily)
            close, options, risk_free, symbol_notes = measured(window, symbol, body.assumptions, read_daily)
            # 07.12: piyasaya göre koşullar (seçiliyse): açığa satış kısıtı ve sembolün maliyeti.
            series, short_note = allowed_positions(series, symbol, rules)
            raw_positions[symbol] = allowed_positions(raw_positions[symbol], symbol, rules)[0]
            # G-169: tavan/taban (seçiliyse) yerel fiyatla; risk kurallarından sonra. Portföy özeti "ertesi gün
            # açılışı"nda ertesi kapanıştan dolar: kilidi ayrı ölçülür (sembol satırı açılıştan).
            locks: dict = {}  # G-1290: aşağıdaki çağrılar aynı fiyatlara bakar; kilitli günler bir kez hesaplanır
            summary_series = limited_positions(series, development[symbol], symbol, body.assumptions,
                                               portfolio=True, locks=locks)[0]
            raw_positions[symbol] = limited_positions(raw_positions[symbol], development[symbol], symbol,
                                                      body.assumptions, portfolio=True, locks=locks)[0]
            stepped = plain_stepped = None
            if ordered is None:
                series, limit_note = limited_positions(series, development[symbol], symbol, body.assumptions,
                                                       locks=locks)
            else:
                stepped = ordered.steps(body, window, close, series, symbol)
                limit_note = stepped.run.postponed > 0
                if body.risk.active:
                    plain_stepped = ordered.steps(body, window, close, series, symbol, plain=True)
            out.costs[symbol] = effective_cost(symbol, body.cost_bps, body.assumptions,
                                               development[symbol] if layered is None else layered.history[symbol],
                                               read_daily)  # G-310: yerel, kırpılmamış geçmiş
            book = None if layered is None else layered.book(symbol, window, close, out.costs[symbol],
                                                             options.get("cash_returns"), read_daily, member)
            hold = None
            if member is not None:
                inside = member(symbol, development[symbol].index).astype(float)
                hold = limited_positions(inside, development[symbol], symbol, body.assumptions, locks=locks)[0]
            row = symbol_row(symbol, close, series, out.costs[symbol], options, risk_free, None, timings, hold,
                             stepped, window, book)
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
        if book is not None:
            out.books[symbol] = book
        if stepped is not None:
            out.stepped[symbol] = stepped
        if plain_stepped is not None:
            out.plain_stepped[symbol] = plain_stepped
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
    stepped = done.stepped  # G-1412: gün içi emirler; işlemler kendi fiyatlarında dolar, gecikme gerekmez
    if stepped:
        portfolio_positions = {symbol: item.positions for symbol, item in stepped.items()}
    elif done.books:
        portfolio_positions = positions  # G-1701: gecikme katmanların içinde
    else:
        portfolio_positions, lag_notes = lag_for_execution(positions, body.assumptions)
        notes += lag_notes
    if body.assumptions.currency != "local":
        notes.append(f"Sonuçlar {body.assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
    if body.assumptions.borrow_bps:
        notes.append("Portföy özeti ödünç maliyetini içermez; sembol satırları içerir.")
    cash_returns, risk_free, cash_notes = portfolio_cash(done.frames, body.assumptions, read_daily)
    notes += [text for text in cash_notes if text not in notes]  # faiz verisi notu satırlardan gelmiş olabilir
    book = done.book(earned(cash_returns))
    if book is None:
        notes += short_interest_notes(portfolio_positions, body.assumptions)
    notes += symbol_notes(done.frames, fx_note=book is None)
    futures, fx = short_interest_symbols(done.frames), collateral_fx(done.frames, development, body.assumptions, cash_returns)
    costs = portfolio_cost(done.frames, body.cost_bps, body.assumptions, read_daily, development)  # 07.12

    def portfolio_result(chosen: dict[str, pd.Series], stepped: dict[str, OrderSteps] | None = None,
                         only_metrics: bool = False) -> dict:
        ordered = {} if not stepped else {"steps": {symbol: item.measured for symbol, item in stepped.items()},
                                          "daily": {symbol: item.daily for symbol, item in stepped.items()}}
        # G-1290: toplu test pencereleri, iki kat maliyeti ve fazla getiri ölçülerini okumaz; risk kuralsız
        # karşılaştırmadan sadece ölçüler okunur. Okunmayan bölüm hesaplanmaz.
        unread = SKIPPABLE if only_metrics else ("stats", "windows", "cost")
        return evaluate_candidate(done.frames, chosen, costs, cash_returns=cash_returns, risk_free=risk_free,
                                  member=member, short_interest=futures, skip=unread, book=book, fx=fx, **ordered)

    halted, without = None, None
    if body.risk.active:
        # Azami düşüş sınırı portföyün sermayesine bakar: aşıldığı günden sonra bütün semboller nakitte.
        closes = align_closes({symbol: item.measured for symbol, item in stepped.items()} if stepped else done.frames, fx if stepped else None)

        idle_cash = with_slots(spread_cash(cash_returns, closes.index) if stepped else cash_returns, equal_weight(members_only(closes, member, portfolio_positions)))

        def portfolio_equity(weights: pd.DataFrame) -> pd.Series:
            result = run_portfolio(closes, weights, cost_bps=costs, cash_returns=idle_cash, short_interest=futures,
                                   fx=fx_table(fx, closes))
            return (daily_result(result) if stepped else result)["equity"]

        weights = portfolio_weights(members_only(closes, member, portfolio_positions), portfolio_positions)
        halted = halt_on_drawdown(weights, portfolio_equity(weights), body.risk.max_drawdown_pct)[1]
        if halted is not None and stepped:
            stepped = {symbol: item.halted(halted) for symbol, item in stepped.items()}
            portfolio_positions = {symbol: item.positions for symbol, item in stepped.items()}
        elif halted is not None:
            portfolio_positions = {symbol: series.where(series.index < halted, 0.0)
                                   for symbol, series in portfolio_positions.items()}
        if done.plain_stepped:
            plain = portfolio_result({symbol: item.positions for symbol, item in done.plain_stepped.items()},
                                     done.plain_stepped, only_metrics=True)["metrics"]
        else:
            plain_positions, _ = lag_for_execution({symbol: raw_positions[symbol] for symbol in portfolio_positions},
                                                   body.assumptions)
            plain = portfolio_result(plain_positions, only_metrics=True)["metrics"]
        without = {key: finite_or_none(plain[key]) for key in SUMMARY_KEYS}
        notes += risk_notes(body.risk, None, None)
        if body.risk.max_drawdown_pct is not None:
            notes.append(f"Azami düşüş sınırı portföy özetine uygulanır (%{body.risk.max_drawdown_pct:g}); "
                         "sembol satırlarında sadece zarar kes ve boyut var."
                         + (f" Sınır {halted.date().isoformat()} tarihinde aşıldı; sonrasında işlem yapılmadı."
                            if halted is not None else ""))
    # G-1290: portföy bir kez, son pozisyonlarla değerlendirilir (sınır aşıldıysa önceki hesap atılıyordu).
    return portfolio_result(portfolio_positions, stepped), halted, without


def chosen_orders(body: StrategyBatch, result: dict, development: dict[str, pd.DataFrame], symbols: list[str]) -> _Ordered | None:
    """G-1412: koddaki emir(...) ya da Risk penceresindeki gün içi emirler; ikisi de yoksa None."""
    if result.get("orders"):
        if body.risk.has_exits:
            raise HTTPException(400, IN_CODE_AND_WINDOW)
        return _Ordered(result["orders"], result["fresh"], development, in_code=True)
    if body.risk.intraday:
        return _Ordered({symbol: body.risk.orders(development[symbol]) for symbol in symbols},
                        result.get("fresh") or {}, development, in_code=False)
    return None


def sized_by_symbol(risk: RiskSettings, development: dict[str, pd.DataFrame], positions: dict[str, pd.Series],
                    risk_info: dict) -> dict[str, pd.Series]:
    """Risk kuralları: zarar kes ve işlem başına risk her sembolde kendi yerel mumlarıyla (engine/risk.py).
    İşlem, zarar kes ve boyutlar `risk_info`'ya eklenir."""
    sized = {}
    for symbol, series in positions.items():
        sized[symbol], info = sized_positions(development[symbol], series, risk)
        risk_info["trades"] += info["trades"] or 0
        risk_info["stops"] += info["stops"]
        if info["avg_size"] is not None:
            risk_info["sizes"] += [info["avg_size"]] * (info["trades"] or 0)
    return sized


def order_totals(stepped: dict[str, OrderSteps], ordered: _Ordered | None, risk_info: dict, notes: list[str]) -> dict | None:
    """Gün içi emirlerin bütün sembollerdeki sayıları (emir yoksa None); `risk_info` ve `notes` tamamlanır."""
    if not stepped:
        return None
    for item in stepped.values():
        info = item.run.risk_info()
        risk_info["trades"] += info["trades"]
        risk_info["stops"] += info["stops"]
        risk_info["sizes"] += info["entry_sizes"]
    summary = add_summaries([item.run.summary() for item in stepped.values()])
    notes += order_notes(summary, set().union(*(used_orders(ordered.orders[symbol]) for symbol in stepped)),
                         symbols=len(stepped), bad_opens=max(item.skipped for item in stepped.values()))
    return summary


def layered_setup(body: StrategyBatch, legs: dict[str, list[Leg]] | None, development: dict[str, pd.DataFrame],
                  positions: dict[str, pd.Series]) -> tuple[StrategyBatch, _Layered | None, dict]:
    """(istek, katmanlar, geçmişe yazılan varsayımlar). G-1701: tek sembol testiyle aynı kurallar (`strategy_test_api`);
    katmansız stratejide istek değişmez, katmanlar None'dır."""
    if not legs:
        return body, None, stored_assumptions(body.assumptions, body.risk)
    if body.risk.active:
        raise HTTPException(400, RISK_WITH_LAYERS)
    chosen, texts = layered_assumptions(body.assumptions, positions)
    stored = {**chosen.model_dump(), "execution_label": LAYERED_EXECUTIONS[chosen.execution]}
    body = body.model_copy(update={"assumptions": chosen.model_copy(update={"execution": "close"})})
    return body, _Layered(legs, development, chosen, texts), stored


def all_failed(errors: dict[str, str]) -> str:
    """Hiçbir sembol ölçülemediğinde tek cümle: ilk neden ve başka kaç neden olduğu (G-1701: 500 sembolde 500 cümle değil)."""
    reasons = list(dict.fromkeys(errors.values()))
    rest = f" (ve {len(reasons) - 1} hata daha)" if len(reasons) > 1 else ""
    return f"Hiçbir sembol test edilemedi: {reasons[0]}" + rest


def portfolio_measures(portfolio: dict, inflation: float | None) -> tuple[dict, dict]:
    """Portföyün ve al-tut'unun ölçüleri, reel getirileriyle."""
    metrics = {**{key: finite_or_none(portfolio["metrics"][key]) for key in MEASURED_KEYS},  # G-1460
               "profit_factor": portfolio["metrics"]["profit_factor"], "hit_rate": portfolio["details"]["win_rate"]}
    benchmark = {key: finite_or_none(portfolio["benchmark"][key]) for key in MEASURED_KEYS}
    for part in (metrics, benchmark):
        part["real_total_return"] = real_return(part["total_return"], inflation)
    return metrics, benchmark


def list_chance(results_db: str, body: StrategyBatch, params: dict, symbols: list[str], timeframe: str, stored: dict,
                curves: dict) -> dict | None:
    """G-960: liste testi şans hesabında tek denemedir (eşit paylı portföy). `stored`: geçmişe yazılan varsayımlar."""
    identity = {"code": body.code, "params": params, "symbols": sorted(symbols), "timeframe": timeframe,
                "cost_bps": body.cost_bps, "assumptions": stored, "risk": body.risk.model_dump()}
    return screen_chance(results_db, identity, curves["equity"], curves["benchmark_equity"], curves.get("cash_equity"))


def _discovery(results_db: str, body: "StrategyBatch") -> list[str]:
    """Fikrin daha önce denendiği semboller: istekte verilenler, kaynak zinciri (G-1264) ve çapraz testte aynı kodun bütün eski
    denemeleri (G-2248)."""
    tried = seen_with(results_db, body.code) if body.cross else set()
    return sorted(set(body.discovery) | seen_along(results_db, body.origin) | tried)


def register_batch_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame], results_db: str,
                          prefetch: Callable[[list[str]], None] = lambda symbols: None,
                          check_own_page: Callable[[Request], None], runner: Callable | None = None) -> Callable:
    """Toplu test yolunu ekler ve döndürür. read_daily(sembol): günlük mumlar; runner: kodu evrende çalıştıran fonksiyon."""
    run_code = runner or partial(run_strategy_code_many, read_daily=read_daily, orders=True, layers=True)

    @app.post("/api/strategy/batch")
    def strategy_batch(request: Request, body: StrategyBatch) -> dict:  # async değil: test sunucuyu bekletmesin
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        try:
            check_supported(body.code, "capraz" if body.cross else "toplu", body.risk, body.timeframe)  # izin verilmeyen kod veri indirilmeden reddedilir
            fundamentals_pit.want(body.code)  # fk() gibi oran varsa finansal veri indirilir (G-285)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        timeframe, made = bars.chosen(body.timeframe, body.code), made_with()  # sürüm fiyatlardan önce alınır (G-2123)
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
            result = bars.batch_runner(run_code, timeframe)(body.code, development, params=body.params)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        positions = result["positions"]
        if not positions:
            raise HTTPException(400, "Strateji hiçbir sembolde çalışmadı.")
        body, layered, stored = layered_setup(body, result.get("legs"), development, positions)
        stored.update(bars.tag("timeframe", timeframe))
        if members.member is not None:
            for symbol, series in list(positions.items()):
                positions[symbol] = series.where(members.member(symbol, series.index).to_numpy(), 0.0)
        measured_days = development
        if loaded.start is not None:  # G-1162: kod eski yılları gördü (ısındı), ölçüm bu günden başlar
            measured_days = {s: df[df.index >= loaded.start] for s, df in development.items() if df.index[-1] >= loaded.start}
            positions = {s: series.loc[measured_days[s].index] for s, series in positions.items() if s in measured_days}
        ordered = chosen_orders(body, result, development, list(positions))
        raw_positions = dict(positions)
        risk_info = {"trades": 0, "stops": 0, "sizes": []}
        if body.risk.active and ordered is None:
            positions = sized_by_symbol(body.risk, development, positions, risk_info)
        history = development
        development = measured_days  # risk kuralları yukarıda bütün geçmişi gördü (oynaklık ısınsın)
        errors = dict(result.get("errors") or {})
        timings = body._timings if body._timings is not None else {} if body.cross else None  # G-540, G-2020
        done = measure_symbols(body, development, positions, raw_positions, errors, read_daily, timings, members.member,
                               ordered, layered)
        rows = done.rows
        if not rows:
            raise HTTPException(400, all_failed(errors))
        extra_notes, survivorship = row_notes(body, done, members, development)
        first_day = min(frame.index[0] for frame in done.frames.values())
        flat = flat_notes({row["symbol"]: history[row["symbol"]] for row in rows}, first_day)  # G-1240
        notes = (bars.notes(timeframe) + late_notes(result.get("late_series"), first_day) + flat + roll_notes(row["symbol"] for row in rows)
                 + done.notes + extra_notes)  # G-1161, G-1520
        order_summary = order_totals(done.stepped, ordered, risk_info, notes)
        if loaded.start is not None:
            notes.insert(0, loaded.start_note)
        rows.sort(key=lambda row: (row["sharpe"] is None, -(row["sharpe"] or 0.0), row["symbol"]))
        notes += log_screen_trials(results_db, [{  # her sembol bir deneme; tek işlemde yazılır (08.12)
            "ticker": row["symbol"], "strategy": f"python:{result['name']}", "params": {**result["params"], **bars.tag("mum", timeframe)},
            "start": development[row["symbol"]].index[0].date().isoformat(),
            "end": development[row["symbol"]].index[-1].date().isoformat(),
            "period": "gelistirme", "source": "ekran",
        } for row in rows])

        portfolio, halted, without = portfolio_summary(body, done, positions, raw_positions, development, read_daily,
                                                       notes, members.member)
        if layered is not None:
            notes += layered.texts + layer_notes(done.book(None).accounts, portfolio["layers"], layered.assumptions)
        currency = portfolio_currencies(done.frames, body.assumptions)[1]
        portfolio_info, portfolio_real_note = inflation_between(portfolio["first_date"], portfolio["last_date"], currency)
        if portfolio_info is None and not done.real_missing:
            notes.append(portfolio_real_note)
        sharpes = [row["sharpe"] for row in rows if row["sharpe"] is not None]
        bench_sharpes = [row["bench_sharpe"] for row in rows if row["bench_sharpe"] is not None]
        start = min(frame.index[0] for frame in development.values()).date().isoformat()
        end = max(frame.index[-1] for frame in development.values()).date().isoformat()
        portfolio_metrics, portfolio_benchmark = portfolio_measures(portfolio, portfolio_info["inflation"] if portfolio_info else None)
        # G-540, G-2141: başka sembollerdeki ortak getiri ve yaygınlığı; keşif sembolleri sayılmaz
        discovery = _discovery(results_db, body)
        cross = cross_summary(rows, timings, set(discovery)) if timings is not None else None
        chance = list_chance(results_db, body, result["params"], members.symbols, timeframe, stored, portfolio["curves"])
        history_id = remember(  # G-117: toplu testin portföy özeti geçmişe yazılır
            results_db, kind="capraz" if body.cross else "toplu", strategy=result["name"], target=body.universe, period="gelistirme",
            cost_bps=body.cost_bps, assumptions=stored, params=result["params"],
            metrics={**portfolio_metrics, "trades": sum(row["trades"] for row in rows)}, benchmark=portfolio_benchmark,
            start=start, end=end, made=made, code=body.code, origin=body.origin, cross=cross,
            detail={"curves": {key: portfolio["curves"][key] for key in ("equity", "benchmark_equity")}, "lookahead": lookahead_found(result), "discovery": discovery,
                    "without_best": portfolio["without_best"], "notes": notes, "rows": rows, "chance": chance, **{key: portfolio["details"][key] for key in ("yearly", "monthly", "drawdowns", "trade_list")}})
        return {
            "name": result["name"], "params": result["params"],
            "direction": result["direction"],
            "universe": body.universe,
            "timeframe": timeframe,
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
            "assumptions": {key: value for key, value in stored.items() if key != "risk"},
            "layers": portfolio.get("layers"),  # G-1701: katman raporu, sembollerin ortalaması; katmansız stratejide None
            "notes": notes,
            "survivorship": survivorship,
            "history_id": history_id,
            "risk": risk_summary(body.risk, {"trades": risk_info["trades"], "stops": risk_info["stops"],
                                             "avg_size": statistics.mean(risk_info["sizes"]) if risk_info["sizes"] else None},
                                 halted, without),
            "orders": order_summary,  # G-1412: gün içi emirlerin bütün sembollerdeki sayıları; emir yoksa None
            "failed": list(failed_reasons),
            "failed_reasons": failed_reasons,
            "data_warnings": loaded.warnings,  # sembol → veri uyarıları (düzeltilen birim kırılması, şüpheli günler …)
            "lookahead": lookahead_found(result),
            "trials": screen_trials(results_db, "gelistirme"),
            "chance": chance,
            "cross": cross,
            "discovery": discovery,
        }

    return strategy_batch
