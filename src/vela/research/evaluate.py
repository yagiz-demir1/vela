"""Aday stratejinin bir varlık evrenindeki değerlendirmesi (G-097, G-121).

Strateji her varlıkta pozisyon üretir. Portföyde ağırlık = pozisyon / o gün fiyatı olan varlık sayısı. Al-tut,
aynı varlıklarda eşit ağırlıklı portföydür; böylece her gün tam pozisyonda olan strateji al-tut'la aynıdır.
Motor `run_portfolio` (ağırlık t kapanışında belirlenir, t+1 getirisine uygulanır).
G-121: `cash_returns` verilirse boşta kalan pay faiz kazanır; Sharpe `risk_free`'ye (yoksa `cash_returns`'e) göre ölçülür.
"""

from typing import Callable, Collection

import numpy as np
import pandas as pd

from vela.engine.mixed_cash import MixedCash, earned, fx_table, per_asset, with_slots
from vela.engine.sessions import daily_result, spread_cash
from vela.engine.shared import once, same_inputs
from vela.engine.portfolio import align_closes, cost_rates, equal_weight, run_portfolio
from vela.engine.shorting import carried_weights, collateral_gain, fx_moves, price_factors
from vela.metrics import equity_metrics, finite_or_none, hit_rate, sortino, trade_count
from vela.metrics.trades import best_trades_report, net_trade_returns, profit_factor
from vela.research.layered import LayeredBook
from vela.research.report_parts import Held, equity_parts, trade_rows
from vela.validation.cross_symbol import beats
from vela.validation.walkforward import walk_forward_splits

TRAIN_YEARS = 3
TEST_YEARS = 1
COST_MULTIPLIER = 2
# `evaluate_candidate` sonucunda çağıranın istemeyebileceği bölümler (G-1290): her biri ayrı hesaptır
SKIPPABLE = ("stats", "windows", "cost", "curves", "details", "without_best")


# G-1032: sembol o günlerde listenin üyesi miydi (endeks listelerinde): (sembol, tarihler) → günlük mantıksal değerler
Member = Callable[[str, pd.DatetimeIndex], pd.Series]


def members_only(closes: pd.DataFrame, member: Member | None,
                 positions: dict[str, pd.Series] | None = None) -> pd.DataFrame:
    """Ağırlıkların dağıtılacağı fiyatlar: üye olmadığı günlerde sembol yok sayılır (ne payda ne al-tut'ta).

    `positions` (üyeliğe göre kesilmiş, sonra tavan/taban ve gecikme uygulanmış): endeksten çıktığı gün satılamayan
    sembol satılana kadar sayılır; yoksa kilitli günde satılmış gibi görünürdü. Al-tut'ta verilmez."""
    if member is None:
        return closes
    counted = {}
    for symbol in closes.columns:
        inside = np.asarray(member(symbol, closes.index), dtype=bool)
        held = (positions or {}).get(symbol)
        if held is not None and len(held):  # fiyatı biten sembolün son pozisyonu ileri taşınmaz
            waiting = held.reindex(closes.index).ffill().fillna(0.0).to_numpy() != 0
            inside = inside | (waiting & (closes.index <= held.index[-1]))
        counted[symbol] = inside
    return closes.where(pd.DataFrame(counted, index=closes.index))


def _floats(series: pd.Series) -> np.ndarray | None:
    """Serinin değerleri, düz ondalık sayı dizisiyse; değilse None (çağıran tablo işlemleriyle hesaplar)."""
    return series.to_numpy() if isinstance(series, pd.Series) and series.dtype == np.float64 else None


def _daily_changes(prices: np.ndarray) -> np.ndarray:
    """İkinci günden başlayarak günlük değişimler; `Series.pct_change` ile aynı işlem, aynı sonuç (ilk gün hariç)."""
    with np.errstate(all="ignore"):  # sıfıra bölme uyarı vermez (tablo işlemi de vermez)
        return prices[1:] / prices[:-1] - 1.0


def buy_hold_return(close: pd.Series, inside: np.ndarray | None = None) -> float | None:
    """Tek sembolde al-tut getirisi; `inside` (üyelik günleri) verilirse sadece üye olduğu günlerin getirisi (G-1032)."""
    if inside is None:
        return finite_or_none(float(close.iloc[-1] / close.iloc[0] - 1.0))
    prices = _floats(close)
    if prices is not None and isinstance(inside, np.ndarray) and inside.dtype == bool and inside.shape == prices.shape:
        # G-1290: aynı hesap sayı dizileriyle (beş tablo işlemi yerine): gün i'nin getirisi, i-1'de üyeyse sayılır;
        # tanımsız değişim (0/0) 0 sayılır. Kırılımda sembol başına bir kez çağrılır.
        change = _daily_changes(prices)
        return finite_or_none(float(np.prod(1.0 + np.where(inside[:-1] & ~np.isnan(change), change, 0.0)) - 1.0))
    before = pd.Series(inside, index=close.index).shift(1, fill_value=False)
    return finite_or_none(float((1.0 + close.pct_change().fillna(0.0).where(before, 0.0)).prod() - 1.0))


def portfolio_weights(closes: pd.DataFrame, positions: dict[str, pd.Series]) -> pd.DataFrame:
    """Pozisyonlar → portföy ağırlıkları (pozisyon / o gün fiyatı olan varlık sayısı)."""
    available = closes.notna()
    frame = pd.DataFrame({symbol: series for symbol, series in positions.items()})
    frame = frame.reindex(index=closes.index, columns=closes.columns).ffill().fillna(0.0).where(available, 0.0)
    count = available.sum(axis=1).replace(0, np.nan)
    return frame.div(count, axis=0).fillna(0.0)


# Faiz ya da kur verisi yokken portföy faizsiz hesaplanır; nota bu yazılır (şans testi de nakdi faizsiz sayar, G-885).
NO_INTEREST_NOTE = "Portföy özeti nakit faizi olmadan hesaplandı"


# Bir günün uzunluğu, gün dizisinin zaman biriminde.
_DAY_LENGTHS = {"s": 86_400, "ms": 86_400_000, "us": 86_400_000_000, "ns": 86_400_000_000_000}


def weekly_points(equity: pd.Series) -> list[dict]:
    """Haftanın son değeri → [{time (UNIX saniyesi), value}] (grafik için)."""
    index = equity.index
    if (type(index) is pd.DatetimeIndex and index.tz is None and equity.dtype == np.float64
            and index.is_monotonic_increasing):  # günü eksik (NaT) dizin sıralı sayılmaz
        # G-1291: sıralı, saat dilimsiz eğride hafta tam sayıyla bulunur (tablo gruplamasıyla aynı sonuç, ~60 kat hızlı).
        values = equity.to_numpy()
        filled = ~np.isnan(values)  # haftanın son dolu değeri alınır; hiç değeri olmayan hafta yazılmaz
        if not filled.any():
            return []
        days = index.asi8[filled] // _DAY_LENGTHS[index.unit]
        sundays = days + 6 - (days + 3) % 7  # hafta pazar günü biter; 1970-01-01 perşembedir
        last = np.flatnonzero(np.append(sundays[1:] != sundays[:-1], True))
        return [{"time": time, "value": value}
                for time, value in zip((sundays[last] * 86_400).tolist(), values[filled][last].tolist())]
    weekly = equity.resample("W").last().dropna()
    times = pd.DatetimeIndex(weekly.index)
    times = times.tz_localize("UTC") if times.tz is None else times.tz_convert("UTC")
    return [{"time": int(t.timestamp()), "value": float(v)} for t, v in zip(times, weekly.to_numpy())]


def yearly_returns(strategy: pd.Series, benchmark: pd.Series) -> list[dict]:
    """Takvim yıllarının getirisi: her yıl önceki yılın son değerinden (ilk yıl eğrinin ilk değerinden) o yılın sonuna."""
    rows = []
    previous = (float(strategy.iloc[0]), float(benchmark.iloc[0]))
    ends = _year_ends(strategy, benchmark)
    if ends is None:  # kurala uymayan girdi: tablo yolu (günleri hizalar, yılın son dolu değerini alır)
        table = pd.DataFrame({"s": strategy, "b": benchmark}).groupby(strategy.index.year).last()
        ends = ((year, row["s"], row["b"]) for year, row in table.iterrows())
    for year, strategy_end, benchmark_end in ends:
        rows.append({"year": int(year), "strategy": finite_or_none(strategy_end / previous[0] - 1) if previous[0] else None,
                     "benchmark": finite_or_none(benchmark_end / previous[1] - 1)})
        previous = (float(strategy_end), float(benchmark_end))
    return rows


def _year_ends(strategy, benchmark):
    """Her takvim yılının son değerleri (yıl, strateji, al-tut), tablo kurmadan (G-1297); kurala uymayan girdide None.

    Kural: iki eğri de ondalık sayı, boş değersiz ve aynı sıralı günlerde; yıllar geri gitmiyor."""
    days = strategy.index
    if not (strategy.dtype == np.float64 and benchmark.dtype == np.float64 and type(days) is pd.DatetimeIndex
            and benchmark.index.equals(days) and days.is_monotonic_increasing):
        return None  # günü eksik (NaT) dizin sıralı sayılmaz
    ours, theirs = strategy.to_numpy(), benchmark.to_numpy()
    if np.isnan(ours).any() or np.isnan(theirs).any():
        return None  # tablo yolu boş değeri atlar: yılın son dolu değeri
    years = np.asarray(days.year)  # eğrinin kendi saat dilimindeki yıl
    if (years[1:] < years[:-1]).any():
        return None  # tablo yolu aynı yılın günlerini tek satırda toplar
    last = np.flatnonzero(np.append(years[1:] != years[:-1], True))
    return zip(years[last].tolist(), ours[last], theirs[last])


def drawdown_episode(equity: pd.Series) -> dict | None:
    """En büyük düşüşün tepe ve dip günü, toparlandığı gün (yoksa None), süresi (işlem günü); düşüş yoksa None."""
    drawdown = equity / equity.cummax() - 1.0
    depth = float(drawdown.min())
    if not depth < 0:
        return None
    trough = drawdown.idxmin()
    peak = equity.loc[:trough].idxmax()
    after = equity.loc[trough:]
    recovered = after[after >= equity.loc[peak]]
    return {"depth": depth, "peak": peak.date().isoformat(), "trough": trough.date().isoformat(),
            "recovered": recovered.index[0].date().isoformat() if len(recovered) else None,
            "days": int(equity.index.get_loc(trough) - equity.index.get_loc(peak))}


def symbol_breakdown(closes: pd.DataFrame, positions: dict[str, pd.Series], member: Member | None = None,
                     cash=None, short_interest: Collection[str] = (), held_out: list[Held] | None = None,
                     fx: pd.DataFrame | None = None) -> list[dict]:
    """Sembol başına sonuç (tek başına, maliyet hariç; `cash` verilirse boştaki paranın getirisi dahil, G-1403): strateji ve al-tut getirisi, işlem, isabet, piyasada
    kalma oranı ve pozisyonlu gün sayısı. `member`: al-tut ve kalma oranı sembolün endekste olduğu günlerde ölçülür.
    `fx`: `run_portfolio`'daki gibi (G-2279). `held_out`: verilirse sembollerin pozisyonları oraya da eklenir (işlem listesi, G-1820)."""
    rows = []
    for symbol in closes.columns:
        close = closes[symbol].dropna()
        if close.empty:
            continue
        held = positions.get(symbol, pd.Series(0.0, index=close.index))
        prices, amounts = _floats(close), _clean_positions(held, close.index)
        if prices is None or amounts is None:  # olağan dışı girdi: tablo işlemleriyle (G-1290 öncesi yol)
            held = held.reindex(close.index).ffill().fillna(0.0)
            trades = trade_count(held)
            amounts = held.to_numpy(dtype=float)
            _, carried = carried_weights(close.to_numpy(dtype=float), amounts)  # G-1070: açığa satış
            growth = price_factors(carried[:-1], close.pct_change().to_numpy()[1:])
            in_position = (held != 0).to_numpy()
        else:
            # G-1290: pozisyonlar zaten fiyat günlerinde ve boşluksuz: günlere yayma, ileri doldurma ve günlük değişim
            # tablo işlemi olmadan; açığa satış oranı sadece açığa satış varsa (yoksa taşınan oran hedefin kendisidir).
            trades = trade_count(held)
            carried = carried_weights(prices, amounts)[1] if (amounts < 0).any() else amounts
            growth = price_factors(carried[:-1], _daily_changes(prices))
            in_position = amounts != 0
        rate = None if fx is None or not (amounts < 0).any() else fx[symbol].reindex(close.index)
        collateral = 0.0  # açığa satış teminatının kur kazancı; oran yerel fiyattan izlenir
        if rate is not None:
            local, moves = (close / rate).to_numpy(dtype=float), fx_moves(rate.to_numpy(dtype=float))
            carried = carried_weights(local, amounts)[1]
            collateral = collateral_gain(amounts, carried, moves)
            # batma yerel fiyatla anlaşılır (motordaki gibi); çarpan boştaki para eklenmeden eksi olabilir
            alive = price_factors(carried[:-1], local[1:] / local[:-1] - 1.0) > 0
            growth = np.where(alive, 1.0 + carried[:-1] * close.pct_change().to_numpy()[1:] + collateral, 0.0)
        if held_out is not None:
            held_out.append(Held(symbol, close.index, amounts, _alone(close, amounts, np.maximum(growth, 0.0), rate)))
        inside = None if member is None else np.asarray(member(symbol, close.index), dtype=bool)
        if cash is not None:  # al-tut gibi sadece sembolün sayıldığı günlerde
            idle = 1.0 - (carried if symbol in short_interest else np.abs(amounts))
            if inside is not None:
                idle = np.where(inside | in_position, idle, 0.0)
            rates = per_asset(cash, [symbol])[:, 0]
            if not len(close) == len(rates) == len(closes.index):  # sembolün fiyatı her gün varsa günler zaten aynıdır
                rates = pd.Series(rates, index=closes.index).reindex(close.index).to_numpy()
            paid = collateral if symbol in short_interest else 0.0  # vadeliyle satışta kur farkı faizin içindedir
            earned_cash = np.where(growth > 0 if rate is None else alive, idle[:-1] * rates[1:] - paid, 0.0)  # biten sermayeyi faiz geri getirmez
            growth = growth + earned_cash
            if rate is not None:
                growth = np.maximum(growth, 0.0)
        open_days = len(close) if inside is None else int((inside | in_position).sum())
        days_held = int(np.count_nonzero(in_position))
        rows.append({"symbol": symbol, "trades": trades,
                     "win_rate": finite_or_none(hit_rate(close, held, rate)) if trades else None,
                     "strategy": finite_or_none(float(growth.prod() - 1.0)),
                     "buy_hold": buy_hold_return(close, inside),
                     "exposure": float(days_held / open_days) if open_days else 0.0, "days_held": days_held})
    return rows


def _alone(close: pd.Series, amounts: np.ndarray, growth: np.ndarray, rate: pd.Series | None = None) -> np.ndarray:
    """Günlük çarpanlar, her işlem tek başına ölçülerek (`hit_rate` gibi): sermayeyi bitiren açığa satıştan sonraki
    işlemler de kendi getirisini gösterir."""
    if (growth > 0).all():
        return growth
    changes = close.pct_change().to_numpy()[1:]
    if rate is not None:
        carried = carried_weights((close / rate).to_numpy(dtype=float), amounts, stop_at_zero=False)[1]
        return np.maximum(1.0 + carried[:-1] * changes + collateral_gain(amounts, carried, fx_moves(rate.to_numpy(dtype=float))), 0.0)
    carried = carried_weights(close.to_numpy(dtype=float), amounts, stop_at_zero=False)[1]
    return price_factors(carried[:-1], changes)


def _clean_positions(held: pd.Series, days: pd.Index) -> np.ndarray | None:
    """Pozisyonlar tam bu günlerdeyse ve boş değeri yoksa sayı dizisi olarak; değilse None (günlere yayılması gerekir)."""
    if not (isinstance(held, pd.Series) and isinstance(held.dtype, np.dtype) and held.dtype.kind in "fiub"
            and held.index.equals(days)):
        return None
    amounts = held.to_numpy(dtype=float)
    return None if np.isnan(amounts).any() else amounts


def report_details(closes: pd.DataFrame, weights: pd.DataFrame, positions: dict[str, pd.Series],
                   strategy: pd.Series, benchmark: pd.Series, member: Member | None = None,
                   cash=None, short_interest: Collection[str] = (), fx: pd.DataFrame | None = None) -> dict:
    """Raporun ayrıntıları (G-770): yıllara göre getiri, en büyük düşüş, piyasada kalma, kazanan işlem oranı, semboller;
    aylar, en büyük beş düşüş ve işlem listesi (G-1820)."""
    held: list[Held] = []
    symbols = symbol_breakdown(closes, positions, member, cash, short_interest, held, fx)
    trades = sum(row["trades"] for row in symbols)
    wins = sum(row["win_rate"] * row["trades"] for row in symbols if row["win_rate"] is not None)
    return {
        "yearly": yearly_returns(strategy, benchmark),
        "drawdown": drawdown_episode(strategy),
        "exposure": float((weights.abs().sum(axis=1) > 0).mean()),  # en az bir pozisyon olan günlerin payı
        "win_rate": wins / trades if trades else None,
        "avg_hold_days": sum(row["days_held"] for row in symbols) / trades if trades else None,
        "symbols": symbols,
        "symbols_cash": cash is not None,  # G-1403: sembol satırlarında boştaki paranın getirisi var (eski kayıtlarda yok)
        **equity_parts(strategy),
        "trade_list": trade_rows(held, strategy.index),
    }


def daily_details(details: dict, closes: pd.DataFrame, member: Member | None = None) -> dict:
    """G-970: yarım günlük adımlarda çıkan ayrıntılar güne çevrilir; al-tut ilk kapanıştan sayılır."""
    symbols = []
    for row in details["symbols"]:
        close = closes[row["symbol"]].dropna()
        symbols.append({**row, "days_held": row["days_held"] / 2,
                        "buy_hold": buy_hold_return(close, None if member is None else np.asarray(
                            member(row["symbol"], close.index), dtype=bool))})
    hold = details["avg_hold_days"]
    return {**details, "symbols": symbols, "avg_hold_days": hold / 2 if hold is not None else None}


def order_details(details: dict, closes: pd.DataFrame, daily: dict[str, pd.Series], member: Member | None = None) -> dict:
    """G-1411: emirli stratejide adımların arası eşit değildir; süreler günlük pozisyondan (`daily`) sayılır."""
    symbols, any_day = [], pd.Series(False, index=closes.index)
    for row in details["symbols"]:
        close = closes[row["symbol"]].dropna()
        held = daily[row["symbol"]].reindex(close.index).ffill().fillna(0.0) != 0
        inside = None if member is None else np.asarray(member(row["symbol"], close.index), dtype=bool)
        open_days = len(close) if inside is None else int((inside | held.to_numpy()).sum())
        any_day |= held.reindex(closes.index, fill_value=False)
        symbols.append({**row, "days_held": int(held.sum()), "exposure": float(held.sum() / open_days) if open_days else 0.0,
                        "buy_hold": buy_hold_return(close, inside)})
    trades = sum(row["trades"] for row in symbols)
    return {**details, "symbols": symbols, "exposure": float(any_day.mean()),
            "avg_hold_days": sum(row["days_held"] for row in symbols) / trades if trades else None}


def hour_details(details: dict, closes: pd.DataFrame, held: dict[str, pd.Series]) -> dict:
    """G-1711: saatlik mumda süreler pozisyonda geçen mumlardan (`held`) sayılır; al-tut ilk kapanıştan."""
    symbols = []
    for row in details["symbols"]:
        bars = held[row["symbol"]]
        days = bars.groupby(bars.index.normalize()).mean()
        symbols.append({**row, "days_held": float(days.sum()), "exposure": float(bars.mean()),
                        "buy_hold": buy_hold_return(closes[row["symbol"]].dropna())})
    trades = sum(row["trades"] for row in symbols)
    any_bar = pd.concat(held, axis=1).eq(True).any(axis=1)
    return {**details, "symbols": symbols, "exposure": float(any_bar.mean()),
            "avg_hold_days": sum(row["days_held"] for row in symbols) / trades if trades else None}


def shared_closes(frames: dict[str, pd.DataFrame], shared: dict | None = None) -> pd.DataFrame:
    """Hizalanmış kapanışlar (`align_closes`); `shared` verilmişse aynı adayın ölçümleri arasında bir kez kurulur."""
    same_inputs(shared, "frames", (frames,))
    return once(shared, "closes", lambda: align_closes({symbol: frames[symbol] for symbol in frames}))


def _period_return(equity: pd.Series, dates: pd.DatetimeIndex) -> float:
    """Test penceresinin getirisi: pencereden önceki son değerden pencerenin son değerine."""
    index = equity.index
    if equity.dtype == np.float64 and index.is_unique:  # boş eğride gün bulunamaz: tablo yoluna düşer
        try:  # G-1291: günlerin yeri doğrudan sorulur (tablo yolu her pencerede tek günlük bir dizin kurup arar)
            position, last = index.get_loc(dates[0]), index.get_loc(dates[-1])
        except KeyError:
            pass  # günlerden biri eğride yok: tablo yolu
        else:
            values = equity.to_numpy()
            start = values[position - 1] if position > 0 else values[0]
            return 0.0 if start == 0 else float(values[last] / start - 1)
    position = index.get_indexer([dates[0]])[0]
    start = equity.iloc[position - 1] if position > 0 else equity.iloc[0]
    if start == 0:  # sermaye daha önce bitti (açığa satış): kazanç da kayıp da yok
        return 0.0
    return float(equity.loc[dates[-1]] / start - 1)


def evaluate_candidate(
    frames: dict[str, pd.DataFrame], positions: dict[str, pd.Series], cost_bps: "float | dict[str, float]",
    cash_returns: pd.Series | None = None, risk_free: pd.Series | None = None,
    steps: "dict[str, pd.DataFrame] | None" = None, member: Member | None = None,
    short_interest: Collection[str] = (), book: LayeredBook | None = None,
    daily: dict[str, pd.Series] | None = None, skip: Collection[str] = (), shared: dict | None = None,
    held_bars: dict[str, pd.Series] | None = None, fx: dict[str, pd.Series] | None = None
) -> dict:
    """Adayın evrendeki sonucu (JSON'a hazır).

    Döner: `metrics` (beş sermaye metriği, `sortino`, `profit_factor` ve `trades`), `benchmark`, `stats` (al-tut'a göre fazla günlük
    getirinin Sharpe'ı, çarpıklığı, basıklığı, gün sayısı), `windows` (3/1 yıl kayan pencerenin test yılları),
    `cost` (iki kat maliyette fark), `curves` (haftalık sermaye eğrileri; `cash_equity`:
    boştaki paranınki, faiz varsa, G-885), `details` (G-770, `report_details`), `without_best` (G-1012: en iyi 5 işlem
    olmasaydı getiri).
    `steps` (G-970): günü iki adıma bölünmüş fiyatlar (`sessions.half_days`); verilirse `positions` bu adımlardadır,
    strateji adımlarda ölçülür ve günlüğe indirilir, al-tut günlük kapanışlarda kalır. `cost` ayrıca maliyetsiz
    getiriyi taşır (`free_return`).
    `member` (G-1032): endeks listesinde üyelik; ağırlık ve al-tut her gün sadece o günün üyelerine dağıtılır. `positions`
    üyeliğe göre kesilmiş olmalıdır: üye değilken görülen pozisyon, kilitli günde satılamamış sayılır (`members_only`).
    `short_interest` (G-1038): açığa satışta teminatı ve satış tutarı da faiz kazanan semboller (`run_portfolio`).
    `daily` (G-1411): adımlar gün içi emirlerden geliyorsa sembol başına günlük pozisyon (süreler ondan sayılır).
    `held_bars` (G-1711): adımlar saatlik mumlardan geliyorsa sembol başına mumda pozisyon olup olmadığı.
    `fx` (G-2279): faizli ve çevrilen ölçümde sembolün günlük kuru; açığa satışın teminatı da sembolün parasında durur.
    `book` (G-1220): katmanlı stratejinin hesapları; stratejinin getirisi, işlemleri ve ayrıntıları ondan okunur, sonuca
    `layers` (katman raporu) eklenir. `positions` o zaman spot ve vadelilerin toplam hedefidir.
    `skip` (G-1290): çağıranın okumayacağı bölümler (`SKIPPABLE`'dan); hesaplanmaz ve sonuçta yer almaz. Öteki bölümler
    aynı kalır.
    `shared` (G-1294): aynı aday birden çok kez ölçülürken (ör. iki nakit varsayımıyla) çağrılar arasında verilen
    sözlük. Nakde bağlı olmayan hazırlık (hizalanmış fiyatlar, ağırlıklar, al-tut ağırlıkları, işlem sayısı ve
    getirileri; portföy hesabının ve işlem kazançlarının ortak kısmı, G-1295 ve G-1296) ilk çağrıda oraya yazılır,
    sonrakiler yeniden hesaplamaz. `frames`, `positions`, `cost_bps`, `steps` ve `member` her çağrıda aynı nesneler
    olmalıdır; değilse ValueError.
    """
    if unknown := sorted(set(skip) - set(SKIPPABLE)):
        raise ValueError(f"Atlanamayan bölüm: {', '.join(map(repr, unknown))} (atlanabilenler: {', '.join(SKIPPABLE)}).")
    closes = shared_closes(frames, shared)
    same_inputs(shared, "candidate", (positions, cost_bps, steps, member))
    moved = "_fx" if steps is not None and fx else ""  # adımların boş fiyatları kurla dolar: faizsiz ölçümünkinden başkadır
    traded = closes if steps is None else once(shared, f"traded{moved}", lambda: align_closes(steps, fx))
    weights = once(shared, f"weights{moved}", lambda: portfolio_weights(members_only(traded, member, positions), positions))
    held = once(shared, "held", lambda: equal_weight(members_only(closes, member)))  # al-tut

    slots = equal_weight(members_only(traded, member, positions)) if isinstance(cash_returns, MixedCash) else None
    idle_cash = cash_returns if steps is None else spread_cash(cash_returns, traded.index)
    idle_cash = with_slots(idle_cash, slots)
    counted = None if book is None else members_only(closes, member).notna()

    # G-1295: portföy hesabının maliyet ve nakitten bağımsız kısmı, aynı tablolarla yapılan çağrılar arasında bir kez
    # (asıl ölçüm, iki kat maliyet, öteki nakit varsayımı); `shared` verilmemişse bu ölçümün kendi çağrıları arasında.
    kept = {} if shared is None else shared
    rates = fx_table(fx, traded) if book is None and (weights.to_numpy() < 0).any() else None
    own = moved if rates is None else "_fx"  # kurlu ölçümün hazırlığı faizsiz ölçümünkinden başkadır
    rates = rates if rates is None else once(kept, "rates", lambda: rates)
    strategy_tables, benchmark_tables = kept.setdefault(f"strategy_portfolio{own}", {}), kept.setdefault("benchmark_portfolio", {})
    # G-1296: işlem kazançlarının nakde bağlı olmayan kısmı, kâr faktörü ile "en iyi işlemler olmadan" arasında bir kez.
    trade_tables = kept.setdefault(f"trade_gains{own}", {})

    def trade_cost():  # iki hesap aynı maliyet nesnesini alır (`shared` kimlikle karşılaştırır)
        return once(kept, "trade_cost", lambda: cost_rates(cost_bps, traded))

    def strategy_run(cost, held: pd.DataFrame = weights, multiple: float = 1.0) -> pd.DataFrame:
        if book is not None:  # maliyet hesapların içindedir
            return book.portfolio(counted, multiple)
        result = run_portfolio(traded, held, cost_bps=cost, cash_returns=idle_cash, short_interest=short_interest,
                               shared=strategy_tables if held is weights else None, fx=rates)
        return result if steps is None else daily_result(result)

    sr_base = earned(with_slots(risk_free if risk_free is not None else cash_returns, held))
    strategy = strategy_run(cost_bps)
    held_cash = with_slots(cash_returns, held)
    benchmark = run_portfolio(closes, held, cost_bps=cost_bps, cash_returns=held_cash, shared=benchmark_tables)

    metrics = {key: finite_or_none(value) for key, value in equity_metrics(strategy["equity"], cash_returns=sr_base).items()}
    metrics["trades"] = (once(shared, "trades", lambda: int(sum(trade_count(series) for series in positions.values())))
                         if book is None else book.trade_count())
    bench = {key: finite_or_none(value) for key, value in equity_metrics(benchmark["equity"], cash_returns=sr_base).items()}
    metrics["sortino"] = finite_or_none(sortino(strategy["equity"], sr_base))  # G-1420
    bench["sortino"] = finite_or_none(sortino(benchmark["equity"], sr_base))
    metrics["profit_factor"] = profit_factor(
        once(shared, f"trade_returns{own}", lambda: net_trade_returns(traded, weights, trade_cost(), shared=trade_tables, fx=rates))
        if book is None else book.trade_returns(counted))

    def stats_part() -> dict:
        excess = (strategy["returns"] - benchmark["returns"]).iloc[1:]
        std = float(excess.std())
        return {
            "ex_sr_daily": float(excess.mean() / std) if std > 1e-12 else 0.0,
            "ex_skew": float(excess.skew()) if std > 1e-12 else 0.0,
            "ex_kurt": float(excess.kurt() + 3.0) if std > 1e-12 else 3.0,
            "n_days": int(len(excess)),
        }

    def windows_part() -> list[dict]:
        windows = []
        for _, test in walk_forward_splits(closes.index, train_years=TRAIN_YEARS, test_years=TEST_YEARS):
            if len(test) == 0:
                continue
            strategy_return = _period_return(strategy["equity"], test)
            benchmark_return = _period_return(benchmark["equity"], test)
            windows.append({"start": test[0].date().isoformat(), "end": test[-1].date().isoformat(),
                            "strategy": strategy_return, "benchmark": benchmark_return,
                            "beat": beats(strategy_return, benchmark_return)})
        return windows

    def cost_part() -> dict:
        # Piyasaya göre maliyette (sembol başına sözlük) iki kat her sembolde; raporda ortalama yazılır.
        if isinstance(cost_bps, dict):
            double = {symbol: COST_MULTIPLIER * value for symbol, value in cost_bps.items()}
            # hacme göre maliyette (G-310) değer günlük seri: sembolün dönem ortalaması
            shown = float(np.mean([value.mean() if isinstance(value, pd.Series) else value for value in cost_bps.values()]))
            shown_double = COST_MULTIPLIER * shown
        else:
            double, shown, shown_double = COST_MULTIPLIER * cost_bps, cost_bps, COST_MULTIPLIER * cost_bps
        strategy_double = equity_metrics(strategy_run(double, multiple=COST_MULTIPLIER)["equity"], cash_returns=sr_base)["total_return"]
        benchmark_double = equity_metrics(run_portfolio(closes, held, cost_bps=double, cash_returns=held_cash,
                                                        shared=benchmark_tables)["equity"], cash_returns=sr_base)["total_return"]
        return {"cost_bps": shown, "double_cost_bps": shown_double,
                "excess": finite_or_none(metrics["total_return"] - bench["total_return"]),
                "excess_at_double": finite_or_none(strategy_double - benchmark_double)}

    def details_part() -> dict:
        if book is None:
            return report_details(traded, weights, positions, strategy["equity"], benchmark["equity"], member,
                                  idle_cash, short_interest, rates)
        return {"yearly": yearly_returns(strategy["equity"], benchmark["equity"]), "drawdown": drawdown_episode(strategy["equity"]),
                **equity_parts(strategy["equity"]), "trade_list": book.trade_list(counted),
                **book.details(closes, lambda symbol, close: buy_hold_return(
                    close, None if member is None else np.asarray(member(symbol, close.index), dtype=bool)), counted)}

    def curves_part() -> dict:
        curves = {"equity": weekly_points(strategy["equity"]), "benchmark_equity": weekly_points(benchmark["equity"])}
        if cash_returns is not None:  # ilk günün faizi motorda sayılmaz (işlem o günün kapanışında başlar)
            waiting = earned(held_cash)
            curves["cash_equity"] = weekly_points((1.0 + waiting).cumprod() / (1.0 + waiting.iloc[0]))
        return curves

    def without_best_part() -> dict:
        return book.without_best(counted) if book is not None else best_trades_report(traded, weights, lambda held: {
            key: finite_or_none(value) for key, value in equity_metrics(strategy_run(cost_bps, held)["equity"]).items()},
            cost_rate=trade_cost(), cash=idle_cash, short_interest=short_interest, shared=trade_tables, fx=rates)

    # Bölümler eski sırasıyla hesaplanır; `skip`teki bölüm hesaplanmaz (G-1290).
    parts = {name: part() for name, part in (("stats", stats_part), ("windows", windows_part), ("cost", cost_part),
                                             ("details", details_part)) if name not in skip}
    if steps is not None:
        if "cost" in parts:
            free = {symbol: 0.0 for symbol in closes.columns}
            parts["cost"]["free_return"] = finite_or_none(equity_metrics(strategy_run(free)["equity"])["total_return"])
        if "details" in parts and held_bars is not None:
            parts["details"] = hour_details(parts["details"], closes, held_bars)
        elif "details" in parts:
            parts["details"] = (daily_details(parts["details"], closes, member) if daily is None
                                else order_details(parts["details"], closes, daily, member))
    parts.update({name: part() for name, part in (("curves", curves_part), ("without_best", without_best_part))
                  if name not in skip})
    result = {
        **({} if book is None else {"layers": book.report(counted)}),
        "metrics": metrics,
        "without_best": None,
        "benchmark": bench,
        "stats": None,
        "windows": None,
        "cost": None,
        "curves": None,
        "details": None,
        "first_date": closes.index[0].date().isoformat(),
        "last_date": closes.index[-1].date().isoformat(),
    }
    return {name: parts.get(name, value) for name, value in result.items() if name not in skip}
