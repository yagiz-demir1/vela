"""Portföy ölçümü (G-123): toplu testin portföy özeti ve yapay zeka araştırması aynı varsayımlarla aynı hesabı kullanır.

Portföy motoru (`run_portfolio`) kapanış fiyatıyla çalışır; bu yüzden:
- "ertesi gün açılışı" seçiliyse pozisyonlar bir gün geciktirilir (işlem ertesi günün kapanışında sayılır); tek sembollük
  araştırmada tekli testteki gibi açılış fiyatı kullanılır (G-2275);
- ödünç maliyeti portföy özetine girmez;
- boştaki nakit para biriminin faizini kazanır; para birimleri karışıksa her sembolün payı kendi parasınınkini (G-1400).
"""

from collections import Counter
from typing import Callable

import numpy as np
import pandas as pd

from vela.data.cash import cash_series
from vela.data.symbols import earns_short_interest
from vela.engine.layers import Leg
from vela.engine.mixed_cash import MixedCash, earned
from vela.engine.orders import Orders, add_summaries
from vela.engine.sessions import next_open_steps, spread_cash
from vela.metrics import equity_metrics, finite_or_none, sortino
from vela.research.bars import hour_steps
from vela.research.evaluate import NO_INTEREST_NOTE, Member, evaluate_candidate, shared_closes
from vela.research.layered import Account, LayeredBook
from vela.web.assumptions import (Assumptions, allowed_positions, cost_free_note, cost_note, effective_cost, half_day_steps,
                                  limited_positions, measure_currency, measure_per_unit, measured, portfolio_cost,
                                  short_interest_notes, symbol_currency, symbol_notes, timing_notes, usd_window)
from vela.web.layered_measure import account_for, layer_notes, layered_assumptions
from vela.web.order_measure import NO_ORDERS, order_notes, order_steps, used_orders
from vela.web.real_returns import inflation_between, real_return

ALT_KEYS = ("metrics", "benchmark", "stats", "windows", "cost")  # karşılaştırma hesabından saklananlar (eğriler hariç)
METRIC_KEYS = ("total_return", "annual_return", "annual_volatility", "sharpe", "max_drawdown")


def summary_metrics(equity: pd.Series, sharpe_base: pd.Series | None) -> dict:
    """Portföy ve faktör testinin özet ölçüleri (JSON'a yazılabilir: NaN/sonsuz → None). Sharpe ve
    Sortino (G-1460) `sharpe_base`'in üstü."""
    return {**{key: finite_or_none(value) for key, value in equity_metrics(equity, cash_returns=sharpe_base).items()
               if key in METRIC_KEYS}, "sortino": finite_or_none(sortino(equity, sharpe_base))}


def lag_for_execution(positions: dict[str, pd.Series], assumptions: Assumptions) -> tuple[dict[str, pd.Series], list[str]]:
    """Ertesi gün açılışı seçiliyse pozisyonları bir gün geciktirir: (pozisyonlar, notlar)."""
    if assumptions.execution != "next_open":
        return positions, []
    lagged = {symbol: series.shift(1).fillna(0) for symbol, series in positions.items()}
    return lagged, ["Portföy özeti: işlemler ertesi günün kapanışında varsayıldı (portföy hesabında açılış fiyatı yok)."]


MIXED_NOTE = ("Portföy özeti: her sembol kendi parasıyla ölçüldü; toplam getiri para birimlerini karıştırır. "
              "Tek ölçü için USD, EUR ya da TRY seç.")


def portfolio_currencies(measured_frames: dict[str, pd.DataFrame], assumptions: Assumptions,
                         first_listed: bool = False) -> tuple[str, str, str]:
    """(çoğunluk para birimi, ölçüm para birimi, çoğunluk para biriminden örnek sembol). Eşitlikte harf sırası, çünkü liste
    sırası sonucu değiştirmesin; `first_listed`: listede ilk gelen (G-1400'den önceki hesap)."""
    counts = Counter(symbol_currency(symbol) for symbol in measured_frames)
    majority = counts.most_common(1)[0][0] if first_listed else min(counts, key=lambda currency: (-counts[currency], currency))
    sample = next(symbol for symbol in measured_frames if symbol_currency(symbol) == majority)
    return majority, measure_currency(sample, assumptions), sample


def portfolio_cash(measured_frames: dict[str, pd.DataFrame], assumptions: Assumptions,
                   read_daily: Callable[[str], pd.DataFrame], history: bool = True,
                   starts: dict[str, pd.Timestamp] | None = None, shared: dict | None = None):
    """Portföyde boştaki nakdin getirisi ve Sharpe'ın ölçüleceği risksiz getiri: (cash_returns, risk_free, notlar).

    `cash="none"` ise ikisi de None. Seriler hizalanmış kapanışların (`align_closes`) tarihlerindedir.
    `history`: `cash_series`'teki gibi; kapalıyken (G-1031'den önceki adaylar) karışık listede de çoğunluğun faizi, o
    günkü hesap gibi. Para birimleri karışıksa seri yerine `MixedCash` döner (paylar `with_slots` ile verilir); risksiz
    getiri tek ölçüm parasında tek seridir. `starts`: sembollerin gerçek ilk günü (veriler döneme kesildiyse).
    `shared` (G-1294): `evaluate_candidate`'e de verilen sözlük; hizalanmış kapanışlar ikisi arasında bir kez kurulur.
    """
    mixed = len({symbol_currency(symbol) for symbol in measured_frames}) > 1
    if assumptions.cash != "rate":
        # G-1092: faiz kapalıyken de söylenir; yerel para ölçümünde özet dolar ve lira getirisini uyarısız ortalıyordu.
        return None, None, [MIXED_NOTE] if mixed and assumptions.currency == "local" else []
    if mixed and history:
        return _mixed_cash(measured_frames, assumptions, read_daily,
                           starts or {symbol: frame.index[0] for symbol, frame in measured_frames.items()}, shared)
    notes: list[str] = []
    aligned = shared_closes(measured_frames, shared).index
    majority, currency, sample = portfolio_currencies(measured_frames, assumptions, first_listed=not history)
    cash_returns = risk_free = None
    try:
        rate = measure_per_unit(sample, aligned, currency, read_daily) if currency != majority else None
        cash = cash_series(aligned, majority, currency, usd_per_unit=rate, history=history)
        cash_returns, risk_free = cash["idle"], cash["risk_free"]
        notes += cash["notes"]
    except ValueError as exc:
        notes.append(f"{NO_INTEREST_NOTE}: {exc}")
    if mixed:
        notes.append(f"Portföy özeti: semboller farklı para birimlerinde; nakit faizi {majority} üzerinden hesaplandı.")
        if assumptions.currency == "local":
            notes.append(MIXED_NOTE)
    return cash_returns, risk_free, notes


def _mixed_cash(measured_frames: dict[str, pd.DataFrame], assumptions: Assumptions,
                read_daily: Callable[[str], pd.DataFrame], starts: dict[str, pd.Timestamp], shared: dict | None = None):
    """Karışık para birimli portföyün nakdi (G-1400): her sembolün sütununda kendi parasının faizi, ölçüm parasında."""
    notes: list[str] = []
    aligned = shared_closes(measured_frames, shared).index
    groups: dict[str, list[str]] = {}
    for symbol in measured_frames:
        groups.setdefault(symbol_currency(symbol), []).append(symbol)
    idle, risk_free = {}, {}
    try:
        for local, symbols in sorted(groups.items()):
            target = measure_currency(symbols[0], assumptions)
            # Para biriminin ilk fiyatından önceki günlerde payı da yoktur; kuru o günlerde bulunmayabilir.
            days = aligned[aligned >= min(starts[symbol] for symbol in symbols)]
            rate = measure_per_unit(symbols[0], days, target, read_daily) if target != local else None
            cash = cash_series(days, local, target, usd_per_unit=rate)
            notes += [note for note in cash["notes"] if note not in notes]
            idle.update(dict.fromkeys(symbols, cash["idle"].reindex(aligned).fillna(0.0)))
            risk_free.update(dict.fromkeys(symbols, cash["risk_free"].reindex(aligned).fillna(0.0)))
    except ValueError as exc:
        return None, None, [f"{NO_INTEREST_NOTE}: {exc}", *([MIXED_NOTE] if assumptions.currency == "local" else [])]
    notes.append("Portföy özeti: semboller farklı para birimlerinde; her sembolün boştaki parası kendi para biriminin "
                 f"faizini kazandı ({', '.join(sorted(groups))}).")
    order = list(measured_frames)
    if assumptions.currency == "local":
        notes.append(MIXED_NOTE)
        base = MixedCash(pd.DataFrame(risk_free)[order])
    else:  # ölçüm parasının faizi; en erken başlayan para birimininki bütün günleri kapsar
        base = risk_free[min(order, key=lambda symbol: starts[symbol])]
    return MixedCash(pd.DataFrame(idle)[order]), base, notes


def short_interest_symbols(symbols) -> set[str]:
    """Açığa satışta teminatı ve satış tutarı da faiz kazanan semboller (G-1038; `run_portfolio`)."""
    return {symbol for symbol in symbols if earns_short_interest(symbol)}


def collateral_fx(measured_frames: dict[str, pd.DataFrame], local: dict[str, pd.DataFrame], assumptions: Assumptions, cash_returns) -> dict[str, pd.Series] | None:
    """Çevrilen sembollerin günlük kuru (`evaluate_candidate`'in `fx`'i); faiz yoksa (kapalı ya da okunamadı) ya da çevrim yoksa None (G-2279)."""
    if cash_returns is None or assumptions.currency == "local":
        return None
    return {symbol: frame["close"] / local[symbol]["close"].reindex(frame.index) for symbol, frame in measured_frames.items()
            if measure_currency(symbol, assumptions) != symbol_currency(symbol)} or None


def measured_frame(frame: pd.DataFrame, symbol: str, assumptions: Assumptions,
                   read_daily: Callable[[str], pd.DataFrame]) -> pd.DataFrame:
    """Sembolün mumları, kapanış ölçüm para biriminde (USD ölçümünde kurun başladığı günden). Ölçülemezse ValueError."""
    window, _ = usd_window(frame, symbol, assumptions, read_daily)
    return window.assign(close=measured(window, symbol, assumptions, read_daily).close)


def period_cash(measured_frames: dict[str, pd.DataFrame], index: pd.DatetimeIndex, assumptions: Assumptions,
                read_daily: Callable[[str], pd.DataFrame]):
    """Testin dönemindeki (index) nakit getirisi: (cash_returns, risk_free, notlar, dönemdeki veriler).

    Seriler `index` günlerine hizalanır (boş gün 0); faiz seçilmemişse ikisi de None.
    """
    frames = {symbol: frame.loc[index[0]:index[-1]] for symbol, frame in measured_frames.items()}
    frames = {symbol: frame for symbol, frame in frames.items() if not frame.empty}
    # Dönem bir borsanın tatilinde başlayabilir: payı ilk günden vardır, faizi de ilk günden sayılır
    starts = {symbol: measured_frames[symbol].index[0] for symbol in frames}
    cash_returns, risk_free, notes = portfolio_cash(frames, assumptions, read_daily, starts=starts)
    cash_returns, risk_free = spread_cash(cash_returns, index), spread_cash(risk_free, index)
    return cash_returns, risk_free, notes, frames


def period_inflation(index: pd.DatetimeIndex, frames: dict[str, pd.DataFrame], assumptions: Assumptions):
    """Dönemin enflasyonu ölçüm para biriminde: (bilgi, not) — `inflation_between` gibi."""
    return inflation_between(index[0], index[-1], portfolio_currencies(frames, assumptions)[1])

def evaluate_universe(frames: dict[str, pd.DataFrame], positions: dict[str, pd.Series], cost_bps: float,
                      assumptions: Assumptions, read_daily: Callable[[str], pd.DataFrame],
                      compare_cash: bool = False, timing: str = "kapanis",
                      history: dict[str, pd.DataFrame] | None = None, member: Member | None = None,
                      legs: dict[str, list[Leg]] | None = None, orders: dict[str, Orders] | None = None,
                      fresh: dict[str, pd.Series] | None = None,
                      hours: dict[str, tuple[pd.DataFrame, pd.Series]] | None = None) -> dict:
    """Adayın evrendeki sonucu, verilen varsayımlarla (`evaluate_candidate` çıktısı + ek alanlar).

    Ek alanlar: `assumptions`, `notes`, `conversion_errors` (USD'ye çevrilemeyen semboller; hesaba girmez),
    `real` (dönem enflasyonu; veri yoksa None) ve `metrics` / `benchmark` içinde `real_total_return`.
    `compare_cash` ise `alt`: aynı adayın öteki nakit varsayımıyla (faizli ↔ faizsiz) sonucu (`cash` + ALT_KEYS).
    Ölçülebilen sembol kalmazsa ValueError. `timing` (G-970): açılışla işlem yapan stratejinin zamanı; `positions` o zaman
    sinyal pozisyonlarıdır, adımlara burada çevrilir ve varsayımlardaki işlem zamanı kullanılmaz. `history`: `frames` final dönemine
    kesilmişse kesilmemiş mumlar (açılışların güvenilirliği bütün çeyrekten anlaşılır). `member` (G-1032): endeks
    listesinde üyelik; sembol üye olmadığı günlerde pozisyon almaz, al-tut'ta da sayılmaz. `legs` (G-1220): katmanlı
    stratejinin katmanları; sonuçta `layers` (katman raporu) olur, `alt` olmaz (`vela.web.layered_measure`). `orders`
    (G-1411): sembolün gün içi emirleri, `fresh` giriş koşulunun yenilendiği günler; sonuçta `orders` (sayılar) olur.
    `hours` (G-1711): saatlik mumda çalışan stratejinin mumları ve kararları; işlem sonraki mumun açılışındadır,
    varsayımlardaki işlem zamanı kullanılmaz (`vela.research.bars.hour_steps`).
    """
    notes: list[str] = []
    if legs is not None:
        assumptions, notes = layered_assumptions(assumptions, positions)
        compare_cash = False
    # G-2275: tek sembolde portföy yoktur; tekli testteki gibi ertesi günün açılışından
    at_open = (assumptions.execution == "next_open" and timing == "kapanis" and len(positions) == 1 and member is None
               and orders is None and hours is None and legs is None)
    steps: dict[str, pd.DataFrame] | None = None if timing == "kapanis" and orders is None and hours is None and not at_open else {}
    daily: dict[str, pd.Series] | None = None if orders is None else {}
    held_bars: dict[str, pd.Series] | None = None if hours is None else {}
    counts: list[dict] = []
    skipped: dict[str, float] = {}
    errors: dict[str, str] = {}
    measured_frames, kept = {}, {}
    accounts: dict[str, Account] = {}
    blocked = 0  # açığa satışı kapalı piyasada kısa pozisyonu 0'a çekilen semboller (07.12)
    locked = 0  # tavan/taban yüzünden işlemi ertesi güne kalan semboller (G-169)
    late = 0  # USD ölçümünde dönemi kurun başladığı güne kısalan semboller
    per_symbol = assumptions.model_copy(update={"cash": "none"})  # sembol başına nakit serisi gerekmez (portföyde hesaplanır)
    for symbol, series in positions.items():
        try:
            frame, window_note = usd_window(frames[symbol], symbol, per_symbol, read_daily)
            measure = measured(frame, symbol, per_symbol, read_daily)
        except ValueError as exc:
            errors[symbol] = str(exc)
            continue
        if legs is not None:
            if symbol not in legs:
                errors[symbol] = "Strateji bu sembolde katman döndürmedi."
                continue
            try:
                inside = None if member is None else np.asarray(member(symbol, frame.index), dtype=bool)
                local = (history or frames)[symbol]
                accounts[symbol] = account_for(symbol, frame, legs[symbol], effective_cost(symbol, cost_bps, assumptions, local, read_daily),
                                               assumptions, read_daily, measure.close, local, inside)
            except ValueError as exc:
                errors[symbol] = str(exc)
                continue
        if window_note:
            late += 1
        measured_frames[symbol] = frame.assign(close=measure.close)
        series = series.loc[frame.index]
        if member is not None:
            series = series.where(np.asarray(member(symbol, series.index), dtype=bool), 0.0)
        if legs is not None:
            kept[symbol] = series
            continue
        kept[symbol], short_note = allowed_positions(series, symbol, assumptions)
        if short_note:
            blocked += 1
        if hours is not None:
            price, kept[symbol], held_bars[symbol] = hour_steps(*hours[symbol], frame.index)
            rate = (measure.close / frame["close"]).reindex(price.index.normalize()).to_numpy(dtype=float)
            steps[symbol] = price.mul(rate, axis=0)
            continue
        if orders is not None:
            if symbol not in orders:
                errors[symbol] = NO_ORDERS
                del measured_frames[symbol], kept[symbol]
                continue
            stepped = order_steps(frame, measure.close, kept[symbol], symbol, orders[symbol], (fresh or {}).get(symbol),
                                  timing, assumptions, (history or frames)[symbol])
            steps[symbol], kept[symbol], daily[symbol] = stepped.measured, stepped.positions, stepped.daily
            skipped[symbol] = stepped.skipped
            counts.append(stepped.run.summary())
            locked += bool(stepped.run.postponed)
            continue
        if at_open:
            kept[symbol], limit_note = limited_positions(kept[symbol], frames[symbol], symbol, assumptions)
            steps[symbol], kept[symbol] = next_open_steps(measure.close, measure.options["open_prices"], kept[symbol].loc[frame.index])
            notes += [text for text in measure.notes if "açılış fiyatı yoktu" in text]
            locked += bool(limit_note)
            continue
        if steps is not None:
            halves = half_day_steps(frame, measure.close, kept[symbol], symbol, timing, assumptions,
                                    (history or frames)[symbol])
            steps[symbol], kept[symbol], skipped[symbol] = halves.measured, halves.positions, halves.skipped
            locked += bool(halves.note)
            continue
        kept[symbol], limit_note = limited_positions(kept[symbol], frames[symbol], symbol, assumptions,
                                                     portfolio=True)  # G-169
        if limit_note:
            locked += 1
    if not measured_frames:
        first, *others = dict.fromkeys(errors.values())
        raise ValueError(f"Hiçbir sembol ölçülemedi: {first}" + (f" (ve {len(others)} hata daha)" if others else ""))
    if blocked:
        notes.append(f"BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı: {blocked} sembolde kısa "
                     "pozisyon nakitte beklendi.")
    if locked:
        notes.append(f"Tavan/taban kuralı: {locked} sembolde kilitli günde alım ya da satım yapılamadı; işlem ertesi "
                     "güne kaldı.")
    cost_bps = portfolio_cost(measured_frames, cost_bps, assumptions, read_daily, frames)
    if (text := cost_note(measured_frames, assumptions, cost_bps if isinstance(cost_bps, dict) else None)):
        notes.append(text)
    if late:
        notes.append(f"{assumptions.currency} ölçümü {late} sembolde kurun başladığı günden başladı; önceki günler "
                     "çevrilemez.")
    if legs is not None:
        portfolio_positions, lag_notes = kept, []  # gecikme hesapların katmanlarında
    elif hours is not None:
        portfolio_positions, lag_notes = kept, []  # nota mumu bilen çağıran yazar
    elif at_open:
        portfolio_positions, lag_notes = kept, []
    elif steps is None:
        portfolio_positions, lag_notes = lag_for_execution(kept, assumptions)
    elif orders is not None:
        totals = add_summaries(counts)
        portfolio_positions = kept
        lag_notes = [] if timing == "kapanis" else timing_notes(timing, assumptions, {})
        lag_notes += order_notes(totals, set().union(*(used_orders(orders[symbol]) for symbol in kept)), symbols=len(kept),
                                 bad_opens=max(skipped.values()))
    else:
        portfolio_positions, lag_notes = kept, timing_notes(timing, assumptions, skipped)
    notes += lag_notes
    if assumptions.currency != "local":
        notes.append(f"Sonuçlar {assumptions.currency} bazında; sinyaller yerel fiyattan hesaplandı.")
    if assumptions.borrow_bps and legs is None:
        notes.append("Portföy özeti ödünç maliyetini içermez.")

    shared: dict = {}  # G-1294: nakde bağlı olmayan hazırlık (hizalanmış fiyatlar, ağırlıklar …) bir kez yapılır
    cash_returns, risk_free, cash_notes = portfolio_cash(measured_frames, assumptions, read_daily, shared=shared)
    notes += cash_notes
    if cash_returns is not None and legs is None:
        notes += short_interest_notes(portfolio_positions, assumptions)
    notes += symbol_notes(measured_frames, fx_note=legs is None)
    futures = short_interest_symbols(measured_frames)
    result = evaluate_candidate(measured_frames, portfolio_positions, cost_bps, cash_returns=cash_returns,
                                risk_free=risk_free, steps=steps, member=member, short_interest=futures,
                                book=None if legs is None else LayeredBook(accounts, earned(cash_returns)), daily=daily,
                                shared=shared, held_bars=held_bars, fx=collateral_fx(measured_frames, frames, assumptions, cash_returns))
    if orders is not None:
        result["orders"] = totals
    if legs is not None:
        notes += layer_notes(accounts, result["layers"], assumptions)
    if timing != "kapanis" or hours is not None:
        free, paid = result["cost"]["free_return"], result["metrics"]["total_return"]
        if free is not None and paid is not None:
            notes.append(cost_free_note(free, paid))
    # Reel getiri (portföy döneminin enflasyonu, ölçüm para biriminde); veri yoksa None ve not.
    real_info, real_note = inflation_between(result["first_date"], result["last_date"],
                                             portfolio_currencies(measured_frames, assumptions)[1])
    inflation = real_info["inflation"] if real_info else None
    for key in ("metrics", "benchmark"):
        result[key]["real_total_return"] = real_return(result[key].get("total_return"), inflation)
    if real_info is None:
        notes.append(real_note)
    result.update({"assumptions": assumptions.model_dump(), "notes": notes, "conversion_errors": errors,
                   "real": real_info})
    if compare_cash:
        other = assumptions.model_copy(update={"cash": "none" if assumptions.cash == "rate" else "rate"})
        other_cash, other_risk_free, _ = portfolio_cash(measured_frames, other, read_daily, shared=shared)
        alt = evaluate_candidate(measured_frames, portfolio_positions, cost_bps, cash_returns=other_cash,
                                 risk_free=other_risk_free, steps=steps, member=member, short_interest=futures,
                                 daily=daily, skip=("details", "curves", "without_best"),  # G-1290: ALT_KEYS dışı okunmaz
                                 shared=shared, fx=collateral_fx(measured_frames, frames, other, other_cash))
        for key in ("metrics", "benchmark"):
            alt[key]["real_total_return"] = real_return(alt[key].get("total_return"), inflation)
        result["alt"] = {"cash": other.cash, **{key: alt[key] for key in ALT_KEYS}}
    return result
