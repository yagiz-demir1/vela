"""G-1292 (7. hız turu, 12. parça): tek varlık ve portföy motorunda tablo işlemleri sayı dizileriyle yapılır.

`run_backtest` ve `run_portfolio`'nun hesabı zaten sayı dizileriyleydi; sürenin çoğu girdi kontrollerinde (boş değer,
sınır, toplam ağırlık: her biri ayrı tablo işlemi) ve sonuç tablosunun kurulmasında (seri + günlük değişim + boş
doldurma) geçiyordu. Ölçüm (25.12.2026, 6.500 gün): atölyede bir adayın değerlendirmesi (bu parça ve G-1291 birlikte) tek
sembolde 106 → 33 ms, 5 sembolde 151 → 51 ms, 90 sembolde 568 → 433 ms; toplu test (BIST30 listesi) 1,95 → 1,80 sn.

Düz ondalık girdide kontroller ve günlük değişim sayı dizisiyle yapılır; başka türde girdi (nesne, boş değerli tür,
float32 …) eski tablo yolundan gider. Toplam ağırlık sınırına (1 + 1e-12) toplama sırasının sonucu değiştirebileceği
kadar yakın satır varsa karar eski tablo toplamıyla verilir. Ödünç maliyeti yokken takvim günleri hesaplanmaz.

Eski kod (ana dalın 190653c kodu) bu dosyada `reference_run_backtest` ve `reference_run_portfolio` olarak durur.
Çok varlıklı portföyde günlük dengelemenin maliyeti (G-2129) referansa aynı yalın biçimde eklendi: eski kod onu saymıyordu.
Ertesi açılışta nakdin getirisi referansta da geceye taşındı (G-2278): eski kod işlem günündeki kur farkını iki kez ya da hiç saymıyordu.
Ölçülenler:

1. Sonuç tablosu eskisiyle bit bit aynı (değerler, sütunlar, türler, günler): rastgele fiyat ve pozisyonlar; alım,
   açığa satış, kesirli; kapanışta ve ertesi açılışta işlem; tek ve günlük maliyet; nakit faizi; ödünç maliyeti; tek ve
   çok varlık, geç başlayan varlıklar, varlık başına maliyet, karışık para birimli nakit, farklı tablo yerleşimleri.
2. Olağan dışı girdide (boş ya da sınır dışı pozisyon, fiyatsız varlığa ağırlık, uyumsuz günler, nesne türü, gün
   olmayan dizin, sıfır ya da boş fiyat …) sonuç ya da hata eskisiyle aynı, uyarılar da; birden çok kural bozulduğunda
   aynı hata verilir. Toplam ağırlık sınırının hemen çevresindeki satırlarda karar eskisiyle aynı.
3. İş sayısı: düz girdide tablo kontrolü ve günlük değişim işlemi yapılmaz; takvim günleri sadece ödünç maliyeti
   varken hesaplanır.
"""

import struct
import warnings
from typing import Collection

import numpy as np
import pandas as pd
import pytest

from vela.engine import backtest, portfolio
from vela.engine.backtest import run_backtest
from vela.engine.mixed_cash import MixedCash, earned
from vela.engine.portfolio import cost_rates, equal_weight, run_portfolio
from vela.engine.shorting import carried_weights, price_factors


# ---------- eski kod (ana dalın 190653c kodu) ----------

@np.errstate(all="ignore")  # uyarıları motorun kendi işlemleri verir
def reference_drift(targets: np.ndarray, moves: np.ndarray, growth: np.ndarray, before: np.ndarray, trades_at: np.ndarray) -> np.ndarray:
    """G-2249: kısmi alım pozisyonunun işlemden önceki payı, nokta nokta. `trades_at`: kaymanın geri çekildiği noktalar."""
    before, owed, paid = before.copy(), 0.0, 0.0
    for i in range(1, len(targets)):
        held = targets[i - 1]
        drifted = held * (1.0 + moves[i - 1]) / growth[i - 1] if growth[i - 1] > 0 else held
        owed += drifted - held
        trades = trades_at[i] or targets[i] != held
        if 0 < held < 1 and before[i] != 0:
            before[i] = drifted if trades_at.all() else held + owed - paid if trades else targets[i]
        if trades:
            paid = owed
    return before


def reference_day_ends(index: pd.Index) -> np.ndarray:
    if not isinstance(index, pd.DatetimeIndex):
        return np.ones(len(index), dtype=bool)
    days = index.normalize()
    return np.array([index.is_normalized or i + 1 == len(days) or days[i + 1] != days[i] for i in range(len(days))])


def reference_run_backtest(
    close: pd.Series,
    positions: pd.Series,
    cost_bps: "float | pd.Series" = 0.0,
    cash_returns: pd.Series | None = None,
    open_prices: pd.Series | None = None,
    execution: str = "close",
    borrow_bps: float = 0.0,
    short_interest: bool = False,
) -> pd.DataFrame:
    if isinstance(cost_bps, pd.Series):
        aligned = cost_bps.reindex(close.index)
        if aligned.isna().any():
            raise ValueError("cost_bps serisi close'un bütün tarihlerini kapsamalıdır.")
        cost_bps = aligned.to_numpy(dtype=float)
        if (cost_bps < 0).any():
            raise ValueError("cost_bps değeri 0'dan küçük olamaz.")
    elif cost_bps < 0:
        raise ValueError("cost_bps değeri 0'dan küçük olamaz.")
    if borrow_bps < 0:
        raise ValueError("borrow_bps değeri 0'dan küçük olamaz.")

    if len(close) != len(positions) or (cash_returns is not None and len(cash_returns) != len(close)):
        raise ValueError("close, positions ve cash_returns uzunlukları aynı olmalıdır.")

    if cash_returns is not None:
        # Nakit getirisi konumla (sırayla) kullanılır; tarihleri farklı bir seri sessizce kaymasın.
        if not cash_returns.index.equals(close.index):
            raise ValueError("cash_returns ile close aynı tarihlere sahip olmalıdır.")
        if cash_returns.isna().any():
            raise ValueError("cash_returns NaN içermemelidir.")

    if not positions.between(-1, 1).all() or positions.isna().any():
        raise ValueError("Pozisyonlar -1 ile 1 arasında olmalı ve NaN içermemelidir.")

    # G-057: gün i ile önceki işlem günü arasındaki takvim günü (ödünç maliyeti için).
    calendar_days = np.diff(close.index.to_numpy().astype("datetime64[D]")).astype(float)
    borrow_rate = borrow_bps / 10000.0 / 365.0

    if execution == "close":
        n = len(close)
        close_v = close.to_numpy(dtype=float)
        pos_v = positions.to_numpy(dtype=float)
        cost_rate = cost_bps / 10000.0

        # Her gün iki çarpan: (1) önceki günün pozisyonuyla bugünkü fiyat ve nakit getirisi, (2) bugünkü
        # pozisyon değişiminin maliyeti. Çarpanlar sırayla dizilip np.cumprod ile soldan sağa çarpılır; eski
        # gün gün döngüyle aynı işlemler aynı sırada yapılır (sonuç bit bit aynı, ~100 kat hızlı).
        factors = np.empty(2 * n - 1)
        first_rate = cost_rate[0] if np.ndim(cost_rate) else cost_rate
        rest_rate = cost_rate[1:] if np.ndim(cost_rate) else cost_rate
        factors[0] = 1.0 - first_rate * abs(pos_v[0])  # 0. gün: nakitten ilk pozisyona geçiş maliyeti
        price_ret = close_v[1:] / close_v[:-1] - 1.0
        before_all, held, after = np.concatenate(([0.0], pos_v[:-1])), pos_v[:-1], pos_v[1:]
        if (pos_v < 0).any():
            before_all, held_all = carried_weights(close_v, pos_v)
            held, after = held_all[:-1], held_all[1:]
            growth = price_factors(held, price_ret)
            idle = 0.0 if cash_returns is None else (
                1.0 - (held if short_interest else np.abs(pos_v[:-1]))) * cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = np.where(growth > 0, growth + idle, 0.0)
        elif cash_returns is None:
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret
        else:
            cash_v = cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret + (1.0 - np.abs(pos_v[:-1])) * cash_v
        before = reference_drift(pos_v, price_ret, factors[1::2], before_all, reference_day_ends(close.index))[1:]
        if borrow_bps > 0:  # 0'da çarpan eklenmez: sonuç eskisiyle bit bit aynı kalır
            factors[1::2] *= 1.0 - np.maximum(-held, 0.0) * borrow_rate * calendar_days
        factors[2::2] = 1.0 - rest_rate * np.abs(after - before)
        if (pos_v < 0).any():  # sermayesi bitmek üzere olan açık pozisyonda maliyet sermayeyi aşabilir
            factors = np.maximum(factors, 0.0)
        equity_values = np.cumprod(factors)[0::2]

    elif execution == "next_open":
        if open_prices is None:
            raise ValueError("execution='next_open' için open_prices verilmelidir.")
        if not open_prices.index.equals(close.index):
            raise ValueError("open_prices ile close aynı tarihlere sahip olmalıdır.")
        if open_prices.isna().any():
            raise ValueError("open_prices NaN içermemelidir.")
        if (open_prices <= 0).any():
            raise ValueError("open_prices değerleri pozitif olmalıdır.")

        n = len(close)
        close_v = close.to_numpy(dtype=float)
        open_v = open_prices.to_numpy(dtype=float)
        pos_v = positions.to_numpy(dtype=float)
        cost_rate = cost_bps / 10000.0
        nakit_v = cash_returns.to_numpy(dtype=float) if cash_returns is not None else np.zeros(n)

        day_factors = np.ones(n)
        if n > 1:
            # j=1..n-1 için prev_pos=s_{j-1}, pprev_pos=s_{j-2}
            # s_{-1} = 0 varsayıldığı için ilk günlerin pozisyonları 0 ile beslenir.
            prev_pos = np.concatenate(([0.0], pos_v[:-1]))
            pprev_pos = np.concatenate(([0.0, 0.0], pos_v[:-2]))

            ov_ret = open_v[1:] / close_v[:-1] - 1.0
            id_ret = close_v[1:] / open_v[1:] - 1.0

            # G-2278: nakdin getirisi gecede, eski pozisyonla
            overnight = 1.0 + pprev_pos[1:] * ov_ret + (1.0 - np.abs(pprev_pos[1:])) * nakit_v[1:]
            day_rate = cost_rate[1:] if np.ndim(cost_rate) else cost_rate  # açılıştaki işlem o günün değeri
            before = pprev_pos[1:]
            intraday = 1.0 + prev_pos[1:] * id_ret
            held = prev_pos[1:]
            if (pos_v < 0).any():  # fiyat noktaları: c0, o1, c1, o2, c2 …; işlem sadece açılışta
                points = np.concatenate((close_v[:1], np.column_stack((open_v[1:], close_v[1:])).ravel()))
                targets = np.concatenate(([0.0], np.repeat(prev_pos[1:], 2)))
                before, after = carried_weights(points, targets)
                before, held = before[1::2], after[1::2]
                growth = price_factors(after[:-1:2], ov_ret)
                idle = 1.0 - (after[:-1:2] if short_interest else np.abs(pprev_pos[1:]))
                overnight = np.where(growth > 0, growth + idle * nakit_v[1:], 0.0)
                intraday = price_factors(held, id_ret)

            def steps(first, at_open, at_close):  # G-2249: hedef açılışta değişir, kısmi alımın kayması kapanışta geri çekilir
                return np.concatenate((first, np.column_stack((at_open, at_close)).ravel()))

            ends = reference_day_ends(close.index)[1:]
            drifted = reference_drift(steps([0.0], prev_pos[1:], prev_pos[1:]), steps([], ov_ret, id_ret), steps([], overnight, intraday),
                                      steps([0.0], before, prev_pos[1:]), steps([True], np.zeros(n - 1, dtype=bool), ends))
            partial = (prev_pos[1:] > 0) & (prev_pos[1:] < 1)
            cost = np.maximum(1.0 - day_rate * np.abs(held - drifted[1::2]), 0.0) * np.maximum(
                1.0 - day_rate * np.where(partial, np.abs(prev_pos[1:] - drifted[2::2]), 0.0), 0.0)
            day_factors[1:] = overnight * cost * intraday
            if borrow_bps > 0:  # gün içi taşınan pozisyon s_{i-1}
                day_factors[1:] *= np.maximum(1.0 - np.maximum(-held, 0.0) * borrow_rate * calendar_days, 0.0)

        equity_values = np.cumprod(day_factors)

    else:
        raise ValueError(f"Bilinmeyen execution yöntemi: {execution}")

    equity = pd.Series(equity_values, index=close.index)
    strategy_returns = equity.pct_change().fillna(0.0)

    return pd.DataFrame({
        "returns": strategy_returns,
        "equity": equity
    }, index=close.index)


def reference_run_portfolio(
    closes: pd.DataFrame, weights: pd.DataFrame, cost_bps: "float | dict[str, float]" = 0.0,
    cash_returns: "pd.Series | MixedCash | None" = None, short_interest: Collection[str] = ()
) -> pd.DataFrame:
    if not closes.index.equals(weights.index) or not closes.columns.equals(weights.columns):
        raise ValueError("closes ve weights indeks ve sütunları aynı olmalıdır.")

    if weights.isna().any().any():
        raise ValueError("Ağırlıklar NaN içeremez.")

    # Toplam mutlak ağırlık kontrolü (floating point toleransı ile)
    if (weights.abs().sum(axis=1) > 1.0 + 1e-12).any():
        raise ValueError("Toplam mutlak ağırlık 1'den büyük olamaz.")

    # Tekil ağırlık sınırları
    if not ((weights >= -1.0) & (weights <= 1.0)).all().all():
        raise ValueError("Ağırlıklar -1 ile 1 arasında olmalıdır.")

    # Fiyatı olmayan (NaN) varlığa ağırlık verilmiş mi?
    if ((weights != 0) & closes.isna()).any().any():
        raise ValueError("Fiyatı olmayan (NaN) varlığa ağırlık verilemez.")

    cash_returns = earned(cash_returns, weights, short_interest)
    if cash_returns is not None:
        if not cash_returns.index.equals(closes.index):
            raise ValueError("cash_returns ile closes aynı tarihlere sahip olmalıdır.")
        if cash_returns.isna().any():
            raise ValueError("cash_returns NaN içermemelidir.")

    n = len(closes)
    if n == 0:
        return pd.DataFrame(index=closes.index, columns=["returns", "equity"])

    c_v = closes.to_numpy(dtype=float)
    w_v = weights.to_numpy(dtype=float)
    cost_rate = cost_rates(cost_bps, closes)

    # Günlük varlık getirileri (NaN olan başlangıç günleri 0 getiri verir)
    price_returns = np.nan_to_num(c_v[1:] / c_v[:-1] - 1.0)
    # Portföy getirisi: dünkü ağırlıklar * bugünkü varlık getirileri
    fixed_short = w_v.shape[1] == 1 and (w_v < 0).any()
    prev_w = np.vstack([np.zeros(w_v.shape[1]), w_v[:-1]])
    new_w = w_v
    if fixed_short:
        before, held = carried_weights(c_v[:, 0], w_v[:, 0])
        prev_w, new_w = before[:, None], held[:, None]
        port_returns = price_factors(held[:-1], price_returns[:, 0]) - 1.0
    else:
        port_returns = np.sum(w_v[:-1] * price_returns, axis=1)

    # Sermaye hesaplama (backtest.py logic: faktörlerin kümülatif çarpımı)
    # 1.0'dan başlar. Her gün: (1 - Ci) maliyeti ve (1 + Ri) getirisi.
    factors = np.empty(2 * n - 1)
    if n > 1:
        if cash_returns is not None:
            cash_v = cash_returns.to_numpy(dtype=float)
            used = np.abs(w_v[:-1])
            futures = closes.columns.isin(list(short_interest))
            used[:, futures] = new_w[:-1][:, futures]
            idle_v = 1.0 - np.sum(used, axis=1)
            factors[1::2] = 1.0 + port_returns + idle_v * cash_v[1:]
        else:
            factors[1::2] = 1.0 + port_returns
        if fixed_short:  # zarar sermayeyi bitirdiyse faiz geri getirmez
            factors[1::2][port_returns <= -1.0] = 0.0

    # Payların işlemden önceki hâli: fiyatla kaymış pay (portföyde G-2129, tek varlıkta kısmi alım G-2249)
    portfolio_drifts = w_v.shape[1] != 1
    if portfolio_drifts:
        prev_w = np.ascontiguousarray(prev_w)  # toplama sırası (son bit) tablonun yerleşimine bağlı olmasın
        for day in range(1, n):
            if factors[2 * day - 1] > 0:
                prev_w[day] = w_v[day - 1] * (1.0 + price_returns[day - 1]) / factors[2 * day - 1]
    elif n > 1:
        prev_w = reference_drift(w_v[:, 0], price_returns[:, 0], factors[1::2], prev_w[:, 0], reference_day_ends(closes.index))[:, None]
    # Ağırlık değişim maliyetleri
    # 0. gün maliyeti: nakitten (0) ilk ağırlıklara geçiş
    if np.ndim(cost_rate):  # varlık başına maliyet
        costs = np.sum(cost_rate * np.abs(new_w - prev_w), axis=1)
    else:  # tek oran: eski hesap (sonuç bit bit aynı)
        costs = cost_rate * np.sum(np.abs(new_w - prev_w), axis=1)
    factors[0] = 1.0 - costs[0]
    factors[2::2] = np.maximum(1.0 - costs[1:], 0.0) if fixed_short or portfolio_drifts else 1.0 - costs[1:]

    equity_values = np.cumprod(factors)[0::2]
    equity = pd.Series(equity_values, index=closes.index)
    returns = equity.pct_change().fillna(0.0)

    return pd.DataFrame({"returns": returns, "equity": equity}, index=closes.index)


# ---------- karşılaştırma araçları ----------

def exact(frame: pd.DataFrame, days: pd.Index):
    """Sonuç tablosunun karşılaştırılacak hâli: sütunlar, türler, günler ve değerlerin bitleri."""
    return (type(frame).__name__, list(frame.columns), [str(dtype) for dtype in frame.dtypes], frame.shape,
            type(frame.index).__name__, str(frame.index.dtype), frame.index.equals(days), frame.index is days,
            [frame[column].to_numpy().tobytes() if frame[column].dtype == np.float64 else frame[column].tolist()
             for column in frame.columns])


def outcome(function, first: "pd.Series | pd.DataFrame", *args, **kwargs):
    """Sonuç ya da hata (türü ve metni) ve verilen uyarılar."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = ("sonuç", exact(function(first, *args, **kwargs), first.index))
        except Exception as error:  # noqa: BLE001 (eski ve yeni kodun hatası karşılaştırılır)
            result = ("hata", type(error).__name__, str(error))
    return result, sorted((warning.category.__name__, str(warning.message)) for warning in caught)


def counted(monkeypatch, owner, name):
    """`owner.name` çağrılarını sayar (asıl işlev yine çalışır)."""
    original = getattr(owner, name)
    calls = []

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(owner, name, spy)
    return calls


# ---------- tek varlık: run_backtest ----------

def backtest_case(seed: int):
    rng = np.random.default_rng(seed)
    n = int(rng.choice([1, 2, 3, 40, 700]))
    days = pd.bdate_range("2012-01-02", periods=n, name="date")
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, n))), index=days)
    kind = seed % 6
    if kind == 0:
        held = (rng.random(n) > 0.5).astype(float)
    elif kind == 1:
        held = rng.uniform(0, 1, n).round(2)
    elif kind == 2:
        held = rng.choice([-1.0, 0.0, 1.0], n)
    elif kind == 3:
        held = rng.uniform(-1, 1, n).round(2)
    elif kind == 4:
        held = rng.integers(0, 2, n)
    else:
        held = rng.random(n) > 0.5
    options: dict = {"cost_bps": float(rng.choice([0.0, 5.0, 12.5]))}
    if seed % 3 == 0:
        options["cost_bps"] = pd.Series(rng.uniform(0, 30, n), index=days)
    if seed % 2:
        options["cash_returns"] = pd.Series(rng.uniform(0, 0.0005, n), index=days)
    if seed % 4 >= 2:
        options.update(execution="next_open", open_prices=close.shift(1).fillna(close.iloc[0]) * (1 + rng.normal(0, 0.003, n)))
    if seed % 5 == 0:
        options["borrow_bps"] = 250.0
    if seed % 7 == 0:
        options["short_interest"] = True
    return close, pd.Series(held, index=days), options


@pytest.mark.parametrize("block", range(8))
def test_backtest_result_equals_the_old_code(block):
    for seed in range(block * 60, block * 60 + 60):
        close, positions, options = backtest_case(seed)
        assert outcome(run_backtest, close, positions, **options) == outcome(reference_run_backtest, close, positions, **options), seed
        assert outcome(run_backtest, close, positions, **options)[0][0] == "sonuç"


def unusual_backtests() -> dict[str, tuple]:
    days = pd.bdate_range("2020-01-01", periods=30, name="date")
    rng = np.random.default_rng(4)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 30))), index=days)
    held = pd.Series((rng.random(30) > 0.4).astype(float), index=days)
    short = pd.Series(rng.choice([-1.0, 0.0, 1.0], 30), index=days)
    cash = pd.Series(0.0003, index=days)
    opens = close * 1.001

    def at(series, index):
        return pd.Series(series.to_numpy(), index=index)

    def changed(series, place, value):
        values = series.to_numpy().astype(type(value) if isinstance(value, float) else object)
        values[place] = value
        return pd.Series(values, index=series.index)

    def typed(series, place, value, kind):
        values = series.to_numpy().astype(kind)
        values[place] = value
        return pd.Series(values, index=series.index)

    cases = {
        "boş pozisyon": (close, changed(held, 7, np.nan), {}),
        "pozisyon 1'den büyük": (close, changed(held, 7, 1.5), {}),
        "pozisyon -1'den küçük": (close, changed(short, 7, -1.0000001), {}),
        "pozisyon tam sınırda": (close, changed(changed(short, 7, -1.0), 8, 1.0), {"borrow_bps": 80.0}),
        "sonsuz pozisyon": (close, changed(held, 7, np.inf), {}),
        "nesne türü pozisyon": (close, held.astype(object), {"cost_bps": 5.0}),
        "boş değerli nesne türü pozisyon": (close, changed(held.astype(object), 3, None), {}),
        "metin pozisyon": (close, changed(held.astype(object), 3, "al"), {}),
        "Float64 pozisyon": (close, held.astype("Float64"), {"cost_bps": 5.0}),
        "boş değerli Float64 pozisyon": (close, held.astype("Float64").mask(held.index == days[4]), {}),
        "Int64 pozisyon": (close, held.astype("Int64"), {}),
        "float32 pozisyon": (close, held.astype(np.float32), {"cost_bps": 5.0}),
        "karmaşık sayı pozisyon": (close, held.astype(complex), {}),
        "işaretsiz tam sayı pozisyon": (close, held.astype(np.uint8), {"cost_bps": 5.0}),
        "tam sayı pozisyon, sınır dışı": (close, changed(held.astype(np.int64).astype(object), 7, 2).astype(np.int64), {}),
        "float32 pozisyon, sınır dışı": (close, changed(held, 7, 1.5).astype(np.float32), {}),
        "float32 pozisyon, boş": (close, changed(held, 7, np.nan).astype(np.float32), {}),
        "metin günler": (at(close, days.strftime("%Y-%m-%d")), at(held, days.strftime("%Y-%m-%d")), {"cost_bps": 5.0}),
        "gün olmayan metin dizin": (at(close, [f"g{i}" for i in range(30)]), at(held, [f"g{i}" for i in range(30)]), {}),
        "sıra numaralı dizin": (at(close, range(30)), at(held, range(30)), {"cost_bps": 5.0}),
        "sıra numaralı dizin, ödünç maliyetli": (at(close, range(30)), at(short, range(30)), {"borrow_bps": 80.0}),
        "saat dilimli günler": (at(close, days.tz_localize("Europe/Istanbul")), at(held, days.tz_localize("Europe/Istanbul")), {}),
        "saat dilimli günler, ödünç maliyetli": (at(close, days.tz_localize("UTC")), at(short, days.tz_localize("UTC")), {"borrow_bps": 80.0}),
        "günü eksik": (at(close, days.insert(3, pd.NaT)[:30]), at(held, days.insert(3, pd.NaT)[:30]), {"cost_bps": 5.0}),
        "günü eksik, ödünç maliyetli": (at(close, days.insert(3, pd.NaT)[:30]), at(short, days.insert(3, pd.NaT)[:30]), {"borrow_bps": 80.0}),
        "sırasız günler, ödünç maliyetli": (close.iloc[::-1], short.iloc[::-1], {"borrow_bps": 80.0}),
        "yinelenen günler": (at(close, days[:15].repeat(2)), at(short, days[:15].repeat(2)), {"borrow_bps": 80.0, "cash_returns": at(cash, days[:15].repeat(2))}),
        "dönem dizini": (at(close, pd.period_range("2020-01", periods=30, freq="M")), at(held, pd.period_range("2020-01", periods=30, freq="M")), {}),
        "eksi maliyet": (close, held, {"cost_bps": -1.0}),
        "boş maliyet": (close, held, {"cost_bps": np.nan}),
        "günleri eksik maliyet serisi": (close, held, {"cost_bps": pd.Series(5.0, index=days[:20])}),
        "eksi değerli maliyet serisi": (close, held, {"cost_bps": pd.Series(np.where(np.arange(30) == 9, -1.0, 5.0), index=days)}),
        "fazla günlü maliyet serisi": (close, held, {"cost_bps": pd.Series(np.linspace(1, 9, 60), index=pd.bdate_range("2019-12-02", periods=60))}),
        "eksi ödünç maliyeti": (close, short, {"borrow_bps": -5.0}),
        "boş ödünç maliyeti": (close, short, {"borrow_bps": np.nan}),
        "uzunluk farklı": (close, held.iloc[:-1], {}),
        "nakit uzunluğu farklı": (close, held, {"cash_returns": cash.iloc[:-1]}),
        "nakit günleri farklı": (close, held, {"cash_returns": at(cash, days + pd.Timedelta(days=1))}),
        "boş değerli nakit": (close, held, {"cash_returns": changed(cash, 5, np.nan)}),
        "nesne türü nakit": (close, held, {"cash_returns": cash.astype(object)}),
        "boş değerli nesne türü nakit": (close, held, {"cash_returns": changed(cash.astype(object), 5, None)}),
        "bilinmeyen işlem zamanı": (close, held, {"execution": "ogle"}),
        "açılışsız ertesi açılış": (close, held, {"execution": "next_open"}),
        "boş değerli açılış": (close, held, {"execution": "next_open", "open_prices": changed(opens, 5, np.nan)}),
        "sıfır açılış": (close, held, {"execution": "next_open", "open_prices": changed(opens, 5, 0.0)}),
        "eksi açılış": (close, held, {"execution": "next_open", "open_prices": changed(opens, 5, -3.0)}),
        "günleri farklı açılış": (close, held, {"execution": "next_open", "open_prices": at(opens, days + pd.Timedelta(days=1))}),
        "nesne türü açılış": (close, short, {"execution": "next_open", "open_prices": opens.astype(object), "borrow_bps": 80.0}),
        "boş değerli nesne türü açılış": (close, held, {"execution": "next_open", "open_prices": changed(opens.astype(object), 5, None)}),
        "float32 açılış": (close, held, {"execution": "next_open", "open_prices": opens.astype(np.float32)}),
        "sıfır float32 açılış": (close, held, {"execution": "next_open", "open_prices": typed(opens, 5, 0.0, np.float32)}),
        "sıfır nesne türü açılış": (close, held, {"execution": "next_open", "open_prices": typed(opens, 5, 0.0, object)}),
        "eksi tam sayı açılış": (close, held, {"execution": "next_open", "open_prices": typed(opens.round(), 5, -3, np.int64)}),
        "hiç gün yok": (close.iloc[:0], held.iloc[:0], {}),
        "hiç gün yok, ertesi açılış": (close.iloc[:0], held.iloc[:0], {"execution": "next_open", "open_prices": opens.iloc[:0]}),
        "sıfır fiyat": (changed(close, 10, 0.0), held, {"cost_bps": 5.0}),
        "sıfır fiyat, açığa satış": (changed(close, 10, 0.0), short, {"cost_bps": 5.0, "cash_returns": cash}),
        "art arda sıfır fiyat": (changed(changed(close, 10, 0.0), 11, 0.0), pd.Series(1.0, index=days), {}),
        "boş fiyat": (changed(close, 10, np.nan), pd.Series(1.0, index=days), {"cost_bps": 5.0}),
        "sonsuz fiyat": (changed(close, 10, np.inf), pd.Series(1.0, index=days), {}),
        "eksi fiyat": (changed(close, 10, -5.0), short, {"cost_bps": 5.0}),
        "nesne türü fiyat": (close.astype(object), held, {"cost_bps": 5.0}),
        "sermayeyi bitiren açığa satış": (close * np.where(np.arange(30) > 12, 4.0, 1.0), pd.Series(-1.0, index=days), {"cash_returns": cash, "borrow_bps": 80.0}),
        "sermayeyi bitiren açığa satış, ertesi açılış": (close * np.where(np.arange(30) > 12, 4.0, 1.0), pd.Series(-1.0, index=days),
                                                        {"execution": "next_open", "open_prices": opens * np.where(np.arange(30) > 12, 4.0, 1.0)}),
    }
    return cases


@pytest.mark.parametrize("name", list(unusual_backtests()))
def test_backtest_with_unusual_input_equals_the_old_outcome(name):
    close, positions, options = unusual_backtests()[name]
    assert outcome(run_backtest, close, positions, **options) == outcome(reference_run_backtest, close, positions, **options)


def test_unusual_backtests_cover_both_results_and_errors():
    kinds = [outcome(reference_run_backtest, close, positions, **options)[0] for close, positions, options in unusual_backtests().values()]
    assert sum(kind[0] == "sonuç" for kind in kinds) >= 15 and sum(kind[0] == "hata" for kind in kinds) >= 20
    assert {kind[1] for kind in kinds if kind[0] == "hata"} >= {"ValueError", "TypeError"}


TABLE_STEPS = ((pd.Series, "between"), (pd.Series, "isna"), (pd.Series, "pct_change"), (pd.Series, "fillna"),
               (pd.DataFrame, "isna"), (pd.DataFrame, "abs"), (pd.DataFrame, "all"), (pd.DataFrame, "any"))


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_plain_backtest_does_no_table_checks(execution, monkeypatch):
    days = pd.bdate_range("2015-01-01", periods=1_500, name="date")
    rng = np.random.default_rng(8)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, len(days)))), index=days)
    positions = pd.Series(rng.choice([-1.0, 0.0, 1.0], len(days)), index=days)
    options = {"cost_bps": 10.0, "cash_returns": pd.Series(0.0002, index=days), "execution": execution, "open_prices": close * 1.001}
    expected = outcome(reference_run_backtest, close, positions, **options)
    steps = {f"{owner.__name__}.{name}": counted(monkeypatch, owner, name) for owner, name in TABLE_STEPS}
    calendar = counted(monkeypatch, backtest, "_calendar_days")
    assert outcome(run_backtest, close, positions, **options) == expected
    assert {name: len(calls) for name, calls in steps.items() if calls} == {}  # eskisi: aralık, boş değer, günlük değişim, doldurma
    assert calendar == []  # ödünç maliyeti yok: takvim günleri gerekmez
    run_backtest(close, positions, borrow_bps=40.0, **options)
    assert len(calendar) == 1


def test_backtest_with_other_types_still_uses_the_table_checks(monkeypatch):
    close, positions, _ = unusual_backtests()["nesne türü pozisyon"]
    between = counted(monkeypatch, pd.Series, "between")
    run_backtest(close, positions)
    assert len(between) == 1


def test_backtest_with_a_text_index_still_reads_the_days(monkeypatch):
    """Gün dizini olmayan girdide takvim günleri eskisi gibi baştan hesaplanır (çevrilemeyen dizinde aynı hata)."""
    close, positions, _ = unusual_backtests()["metin günler"]
    calendar = counted(monkeypatch, backtest, "_calendar_days")
    run_backtest(close, positions)
    assert len(calendar) == 1


# ---------- çok varlık: run_portfolio ----------

def table(values: np.ndarray, days, names, layout: int) -> pd.DataFrame:
    """Aynı değerler, farklı bellek yerleşimi: tek blok, sütun sütun eklenmiş, sütun sıralı dizi."""
    if layout == 1:
        return pd.concat([pd.DataFrame(values[:, [place]], index=days, columns=[name]) for place, name in enumerate(names)], axis=1)
    return pd.DataFrame(np.asfortranarray(values) if layout == 2 else values.copy(), index=days, columns=names)


def portfolio_case(seed: int):
    rng = np.random.default_rng(seed)
    n, k = int(rng.choice([1, 2, 60, 500])), int(rng.choice([1, 2, 5, 40]))
    days = pd.bdate_range("2012-01-02", periods=n, name="date")
    names = [f"S{number}" for number in range(k)]
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (n, k)), axis=0))
    for place in np.flatnonzero(rng.random(k) < 0.4):  # geç başlayan varlıklar
        prices[:int(rng.integers(0, n // 2 + 1)), place] = np.nan
    closes = table(prices, days, names, seed % 3)
    priced = ~np.isnan(prices)
    count = np.maximum(priced.sum(axis=1, keepdims=True), 1)
    kind = seed % 5
    if kind == 0:
        held = priced / count * (rng.random((n, k)) > 0.4)
    elif kind == 1:
        held = priced / count
    elif kind == 2:
        held = rng.uniform(-1, 1, (n, k)).round(3) * priced
        held = held / np.maximum(np.abs(held).sum(axis=1, keepdims=True), 1.0)
    elif kind == 3:
        held = np.zeros((n, k))
    else:
        held = np.zeros((n, k))
        held[:, 0] = rng.choice([-1.0, 0.0, 1.0], n) * priced[:, 0]
    weights = table(held, days, names, (seed // 3) % 3)
    options: dict = {"cost_bps": float(rng.choice([0.0, 10.0]))}
    if seed % 4 == 1:
        options["cost_bps"] = {name: float(rng.uniform(0, 30)) for name in names}
    elif seed % 4 == 2:
        options["cost_bps"] = {name: pd.Series(rng.uniform(0, 30, n), index=days) if place % 2 else 7.5 for place, name in enumerate(names)}
    if seed % 7 in (1, 2):
        options["cash_returns"] = pd.Series(rng.uniform(0, 0.0005, n), index=days)
    elif seed % 7 in (3, 4):
        mixed = MixedCash(pd.DataFrame(rng.uniform(0, 0.0005, (n, k)), index=days, columns=names))
        options["cash_returns"] = mixed.with_slots(equal_weight(closes)) if seed % 7 == 4 else mixed
    if seed % 2:
        options["short_interest"] = names[::2]
    return closes, weights, options


@pytest.mark.parametrize("block", range(8))
def test_portfolio_result_equals_the_old_code(block):
    for seed in range(block * 60, block * 60 + 60):
        closes, weights, options = portfolio_case(seed)
        assert outcome(run_portfolio, closes, weights, **options) == outcome(reference_run_portfolio, closes, weights, **options), seed
        assert outcome(run_portfolio, closes, weights, **options)[0][0] == "sonuç"


def unusual_portfolios() -> dict[str, tuple]:
    days = pd.bdate_range("2020-01-01", periods=30, name="date")
    names = ["A", "B", "C"]
    rng = np.random.default_rng(6)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (30, 3)), axis=0))
    prices[:8, 2] = np.nan
    closes = pd.DataFrame(prices, index=days, columns=names)
    even = equal_weight(closes)
    cash = pd.Series(0.0003, index=days)

    def changed(frame, row, column, value):
        copy = frame.copy()
        copy.iloc[row, column] = value
        return copy

    one = closes[["A"]]
    return {
        "boş ağırlık": (closes, changed(even, 12, 1, np.nan), {}),
        "boş ağırlık, toplamı da büyük": (closes, changed(changed(even, 12, 1, np.nan), 13, 0, 0.9), {}),
        "toplam ağırlık 1'den büyük": (closes, changed(even, 12, 1, 0.6), {}),
        "toplam büyük, fiyatsız varlıkta ağırlık da var": (closes, changed(changed(even, 12, 1, 0.6), 2, 2, 0.1), {}),
        "tek ağırlık 1'den büyük": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, 1.5, 1.0)}, index=days), {}),
        "tek ağırlık -1'den küçük": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, -1.2, -1.0)}, index=days), {}),
        "tek ağırlık sınırın bir adım üstünde": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, np.nextafter(1.0, 2.0), 1.0)}, index=days), {}),
        "sonsuz ağırlık": (closes, changed(even * 0.5, 12, 1, np.inf), {}),
        "fiyatsız varlığa ağırlık": (closes, changed(even * 0.5, 2, 2, 0.1), {}),
        "fiyatı sonradan boşalan varlığa ağırlık": (changed(closes, 20, 0, np.nan), even, {}),
        "günler farklı": (closes, even.set_axis(days + pd.Timedelta(days=1)), {}),
        "sütun sırası farklı": (closes, even[["B", "A", "C"]], {}),
        "boş değerli nakit": (closes, even * 0.5, {"cash_returns": cash.where(cash.index != days[5])}),
        "günleri farklı nakit": (closes, even * 0.5, {"cash_returns": cash.set_axis(days + pd.Timedelta(days=1))}),
        "nesne türü nakit": (closes, even * 0.5, {"cash_returns": cash.astype(object)}),
        "nesne türü ağırlık": (closes, even.astype(object), {"cost_bps": 10.0}),
        "boş değerli nesne türü ağırlık": (closes, changed(even.astype(object), 12, 1, None), {}),
        "metin ağırlık": (closes, changed(even.astype(object), 12, 1, "çok"), {}),
        "nesne türü fiyat": (closes.astype(object), even, {"cost_bps": 10.0}),
        "float32 ağırlık": (closes, (even * 0.5).astype(np.float32), {"cost_bps": 10.0}),
        "float32 fiyat": (closes.astype(np.float32), even * 0.5, {"cost_bps": 10.0}),
        "float32 ağırlık, boş": (closes, changed(even, 12, 1, np.nan).astype(np.float32), {}),
        "float32 ağırlık, toplamı büyük": (closes, changed(even, 12, 1, 0.6).astype(np.float32), {}),
        "float32 ağırlık, fiyatsız varlıkta": (closes, changed(even * 0.5, 2, 2, 0.1).astype(np.float32), {}),
        "nesne türü ağırlık, toplamı büyük": (closes, changed(even, 12, 1, 0.6).astype(object), {}),
        "tam sayı ağırlık, sınır dışı": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, 2, 1)}, index=days), {}),
        "nesne türü tek ağırlık sınırın bir adım üstünde": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, np.nextafter(1.0, 2.0), 1.0)},
                                                                             index=days).astype(object), {}),
        "float32 tek ağırlık sınırın bir adım üstünde": (one, pd.DataFrame({"A": np.where(np.arange(30) == 4, np.nextafter(np.float32(1.0), np.float32(2.0)), np.float32(1.0))},
                                                                          index=days).astype(np.float32), {}),
        "mantıksal ağırlık": (one, pd.DataFrame({"A": np.arange(30) % 3 == 0}, index=days), {"cost_bps": 10.0}),
        "tam sayı ağırlık": (one, pd.DataFrame({"A": np.arange(30) % 3 - 1}, index=days), {"cost_bps": 10.0}),
        "tam sayı ve ondalık sütunlar": (closes, pd.DataFrame({"A": np.arange(30) % 2, "B": 0.0, "C": 0.0}, index=days), {"cost_bps": 10.0}),
        "tam sayı fiyat": (closes.fillna(1.0).round().astype(int), even * 0.5, {"cost_bps": 10.0}),
        "Float64 ağırlık": (closes, (even * 0.5).astype("Float64"), {"cost_bps": 10.0}),
        "boş değerli Float64 ağırlık": (closes, changed((even * 0.5).astype("Float64"), 12, 1, pd.NA), {}),
        "hiç gün yok": (closes.iloc[:0], even.iloc[:0], {}),
        "hiç varlık yok": (closes[[]], even[[]], {"cost_bps": 10.0}),
        "tek gün": (closes.iloc[20:21], even.iloc[20:21], {"cost_bps": 10.0, "cash_returns": cash.iloc[20:21]}),
        "aynı adlı sütunlar": (closes.set_axis(["A", "A", "C"], axis=1), (even * 0.5).set_axis(["A", "A", "C"], axis=1), {"cost_bps": 10.0}),
        "yinelenen günler": (closes.set_axis(days[:15].repeat(2)), (even * 0.5).set_axis(days[:15].repeat(2)), {"cost_bps": 10.0}),
        "sıra numaralı dizin": (closes.set_axis(range(30)), even.set_axis(range(30)), {"cost_bps": 10.0}),
        "maliyeti eksik varlık": (closes, even, {"cost_bps": {"A": 5.0, "B": 5.0}}),
        "sıfır fiyat": (changed(closes, 20, 0, 0.0), even, {"cost_bps": 10.0}),
        "sonsuz fiyat": (changed(closes, 20, 0, np.inf), even, {"cost_bps": 10.0}),
        "sıfır fiyat, tek varlıkta açığa satış": (changed(one, 20, 0, 0.0), pd.DataFrame({"A": -1.0}, index=days), {"cost_bps": 10.0, "cash_returns": cash}),
        "sermayeyi bitiren açığa satış": (one * np.where(np.arange(30) > 12, 4.0, 1.0)[:, None], pd.DataFrame({"A": -1.0}, index=days), {"cash_returns": cash}),
    }


@pytest.mark.parametrize("name", list(unusual_portfolios()))
def test_portfolio_with_unusual_input_equals_the_old_outcome(name):
    closes, weights, options = unusual_portfolios()[name]
    assert outcome(run_portfolio, closes, weights, **options) == outcome(reference_run_portfolio, closes, weights, **options)


def test_unusual_portfolios_cover_both_results_and_every_rule():
    results = [outcome(reference_run_portfolio, closes, weights, **options)[0] for closes, weights, options in unusual_portfolios().values()]
    assert sum(result[0] == "sonuç" for result in results) >= 10
    messages = {result[2] for result in results if result[0] == "hata"}
    assert messages >= {"closes ve weights indeks ve sütunları aynı olmalıdır.", "Ağırlıklar NaN içeremez.",
                        "Toplam mutlak ağırlık 1'den büyük olamaz.", "Ağırlıklar -1 ile 1 arasında olmalıdır.",
                        "Fiyatı olmayan (NaN) varlığa ağırlık verilemez.", "cash_returns ile closes aynı tarihlere sahip olmalıdır.",
                        "cash_returns NaN içermemelidir.", "Maliyeti verilmemiş varlık: C"}


@pytest.mark.parametrize("k", [1, 2, 7, 33, 120, 1_500])
def test_total_weight_near_the_limit_is_judged_like_the_old_code(k):
    """Toplam, sınırın (1 + 1e-12) birkaç bit çevresinde: toplama sırası sonucu değiştirebilir; karar eskisiyle aynı olmalı."""
    days = pd.bdate_range("2021-01-01", periods=2, name="date")
    names = [f"S{number}" for number in range(k)]
    seen = set()
    for seed in range(120 if k < 100 else 45 if k < 1_000 else 12):
        rng = np.random.default_rng(1_000 * k + seed)
        parts = rng.uniform(0.2, 1.0, (2, k))
        target = np.array([[0.5], [(1.0 + 1e-12) * (1.0 + rng.integers(-6, 7) * 2.0**-52)]])  # ikinci gün sınırda
        held = parts / parts.sum(axis=1, keepdims=True) * target
        if seed % 4 == 0:
            held[:, ::2] *= -1.0
        closes = table(np.full((2, k), 50.0), days, names, seed % 3)
        weights = table(held, days, names, (seed // 3) % 3)
        ours, theirs = outcome(run_portfolio, closes, weights), outcome(reference_run_portfolio, closes, weights)
        assert ours == theirs, seed
        seen.add(theirs[0][-1] if theirs[0][0] == "hata" else "sonuç")
    # sınırın iki yanı da denendi (tek varlıkta sınırı geçmeyen ağırlık bu kez tek ağırlık kuralına takılır)
    assert seen == {"Toplam mutlak ağırlık 1'den büyük olamaz.", "Ağırlıklar -1 ile 1 arasında olmalıdır." if k == 1 else "sonuç"}


@pytest.mark.parametrize("k", [1, 30])
def test_plain_portfolio_does_no_table_checks(k, monkeypatch):
    closes, weights, _ = portfolio_case(next(seed for seed in range(1_000) if seed % 5 == 0
                                              and portfolio_case(seed)[0].shape == (500, 1 if k == 1 else 40)))
    options = {"cost_bps": 10.0, "cash_returns": pd.Series(0.0002, index=closes.index)}
    expected = outcome(reference_run_portfolio, closes, weights, **options)
    steps = {f"{owner.__name__}.{name}": counted(monkeypatch, owner, name) for owner, name in TABLE_STEPS}
    assert outcome(run_portfolio, closes, weights, **options) == expected
    assert {name: len(calls) for name, calls in steps.items() if calls} == {}  # eskisi: dört tablo kontrolü + günlük değişim


def test_portfolio_with_other_types_still_uses_the_table_checks(monkeypatch):
    closes, weights, _ = unusual_portfolios()["float32 ağırlık"]
    absolute = counted(monkeypatch, pd.DataFrame, "abs")
    run_portfolio(closes, weights)
    assert len(absolute) == 1


def test_total_weight_at_the_limit_is_decided_by_the_table_sum(monkeypatch):
    """Toplamın son bitleri toplama sırasına bağlıdır: sınırın birkaç bit çevresindeki satırda karar eski tablo
    toplamıyla verilir (bugün iki toplam aynı çıksa da kabul/ret kararı tablo kütüphanesinin sürümüne bağlı kalmasın).
    Sınırdan uzak tabloda tablo toplamı hiç hesaplanmaz."""
    days = pd.bdate_range("2021-01-01", periods=2, name="date")
    names = ["A", "B", "C"]
    closes = pd.DataFrame(50.0, index=days, columns=names)
    absolute = counted(monkeypatch, pd.DataFrame, "abs")
    for nudge, calls in ((0, 1), (3, 1), (-3, 1), (1_000_000, 0), (-1_000_000, 0)):
        total = (1.0 + 1e-12) * (1.0 + nudge * 2.0**-52)
        weights = pd.DataFrame([[0.2, 0.2, 0.1], [0.5 * total, 0.25 * total, 0.25 * total]], index=days, columns=names)
        absolute.clear()
        ours = outcome(run_portfolio, closes, weights)
        assert len(absolute) == calls, nudge
        assert ours == outcome(reference_run_portfolio, closes, weights), nudge
