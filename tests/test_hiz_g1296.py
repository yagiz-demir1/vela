"""G-1296 (7. hız turu, 16. parça): işlem kazançlarının nakde bağlı olmayan kısmı bir kez hesaplanır.

Bir adayın değerlendirmesi işlem kazançlarını (`vela.metrics.trades`) aynı fiyat, ağırlık ve maliyetle iki kez
hesaplar: kâr faktörü için (nakitsiz) ve "en iyi 5 işlem olmasaydı" ölçümü için (boştaki paranın faiziyle). İkisi
arasında değişen yalnız nakittir; işlem maliyetleri, günlük fiyat katkısı ve işlemlerin ilk ve son günleri aynıdır ama
her seferinde yeniden hesaplanıyordu. `net_trade_returns(shared=…)` ve `without_best_trades(shared=…)` bu kısmı verilen
sözlükte saklar; nakit ve ödünç maliyeti yoksa kazançların kendisi de saklanır (faizsiz ölçümde ikinci hesap yapılmaz).

Eski kod aşağıdaki `reference_*` işlevleridir (G-1295 sonrası `vela/metrics/trades.py`, olduğu gibi; yalnız çok varlıkta
dengeleme maliyeti, G-2129, aynı yalın biçimde eklendi). Ölçülenler:

1. Paylaşılan hazırlıkla her sonuç eski kodla bit bit aynı: 480 rastgele portföy, her biri art arda değişen nakit,
   ödünç maliyeti ve vadeli semboller (iki sırayla); olağan dışı girdilerde sonuç ya da hata, ilk çağrıda uyarılar da.
2. Hata veren çağrı hazırlığı bozmaz: aynı sözlükle sonraki çağrılar eski kodla aynı sonucu ya da hatayı verir.
3. İş sayısı: aynı sözlükle art arda çağrılarda ortak kısım ve işlem günleri bir kez hesaplanır, nakitsiz kazanç bir
   kez; bir adayın değerlendirmesinde ve atölyede de öyle (eskisi: aday başına iki tam hesap).
4. Saklanan diziler ve girdi tabloları sonraki çağrılarla değişmez.
5. `shared` başka fiyat, ağırlık ya da maliyet nesnesiyle kullanılırsa reddedilir.
6. Değerlendirmenin ve atölyenin cevabı, işlem kazançlarını eski kodla hesaplayan yolla bit bit aynı.
"""

import warnings
from typing import Callable, Collection

import numpy as np
import pandas as pd
import pytest

from tests import test_orders_api
from tests.test_hiz_g1290_bolumler import OPENING, layer_client, order_client, workshop  # noqa: F401 (kurulumlar)
from tests.test_hiz_g1292 import counted, portfolio_case, unusual_portfolios
from tests.test_hiz_g1294 import CASES, COMPARISON_SKIPS
from tests.test_hiz_g1294 import exact as exact_answer
from tests.test_hiz_g1295 import count, plain_case
from tests.test_layers_api import PLAIN
from vela.engine.mixed_cash import MixedCash, per_asset
from vela.engine.portfolio import cost_rates
from vela.engine.shorting import carried_weights
from vela.metrics import trades
from vela.metrics.trades import BEST_TRADES, best_trades_report, net_trade_returns, without_best_trades
from vela.research import evaluate
from vela.research.evaluate import evaluate_candidate


# ---------- eski kod (G-1295 sonrası vela/metrics/trades.py; G-2129 ve G-2249 eklenmiş) ----------

def reference_drifted(moves: np.ndarray, held: np.ndarray, days: pd.Index) -> np.ndarray:
    """İşlemden önceki paylar, satır satır (G-2129); gün içi adımlarda kayma günün son adımına birikir."""
    before, owed = np.zeros(held.shape), np.zeros(held.shape[1])
    daily = not isinstance(days, pd.DatetimeIndex) or days.is_normalized
    growth = 1.0 + np.sum(held[:-1] * moves, axis=1)
    for row in range(1, len(held)):
        grown = growth[row - 1]
        drifted = held[row - 1] * (1.0 + moves[row - 1]) / grown if grown > 0 else held[row - 1]
        if daily:
            before[row] = drifted
            continue
        owed = owed + (drifted - held[row - 1])
        last = row == len(held) - 1 or days[row + 1].normalize() != days[row].normalize()
        trades_now = last | (held[row] != held[row - 1])
        before[row] = np.where(trades_now, held[row - 1] + owed, held[row])
        owed = np.where(trades_now, 0.0, owed)
    return before


def reference_net_gains(prices: np.ndarray, held: np.ndarray, days: pd.DatetimeIndex, cost_rate, cash,
                        borrow_bps: float, futures: np.ndarray, columns) -> np.ndarray:
    size = np.abs(held)
    signs = np.sign(held)
    moves = np.nan_to_num(prices[1:] / prices[:-1] - 1.0)
    before = np.vstack([np.zeros((1, held.shape[1])), held[:-1]])
    kept = np.sign(before) == signs  # aynı işlem sürüyor: sadece büyüklük değişiminin maliyeti
    carried = held
    if held.shape[1] == 1 and (held < 0).any():
        before_one, carried_one = carried_weights(prices[:, 0], held[:, 0])
        before, carried = before_one[:, None], carried_one[:, None]
    if held.shape[1] > 1:
        before = reference_drifted(moves, held, days)
    elif held.shape[1] == 1 and len(held) > 1:  # G-2249: tek varlıkta yalnız kısmi alım kayar
        partial = (before != 0) & (np.vstack([[0.0], held[:-1]]) > 0) & (np.vstack([[0.0], held[:-1]]) < 1)
        before = np.where(partial, reference_drifted(moves, held, days), before)
    rate = np.broadcast_to(np.asarray(cost_rate, dtype=float), held.shape)
    cost = rate * np.where(kept, np.abs(carried - before), size)
    closing = signs[1:] != signs[:-1]
    cost[:-1] += np.where(closing, rate[1:] * np.abs(before[1:]), 0.0)  # çıkış maliyeti işlemin son gününe yazılır
    daily = carried[:-1] * moves
    if cash is not None:
        daily = daily - np.where(futures, carried, size)[:-1] * per_asset(cash, columns)[1:]
    if borrow_bps > 0:
        nights = np.diff(days.to_numpy().astype("datetime64[D]")).astype(float)
        daily = daily - np.maximum(-carried[:-1], 0.0) * borrow_bps / 10000.0 / 365.0 * nights[:, None]
    gains = -cost
    gains[:-1] += np.log1p(np.maximum(daily, -1.0 + 1e-12))  # sermayeyi bitiren gün: log tanımsız kalmasın
    return gains


def reference_trade_gains(closes: pd.DataFrame, weights: pd.DataFrame, cost_rate, cash, borrow_bps: float,
                          short_interest: Collection[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    days, assets = weights.shape
    gains = np.zeros((days + 1, assets))  # son satır boş: varlıklar art arda dizilince işlemler birbirine karışmaz
    gains[:-1] = reference_net_gains(closes.to_numpy(dtype=float), weights.to_numpy(dtype=float), closes.index, cost_rate, cash,
                                     borrow_bps, closes.columns.isin(list(short_interest)), closes.columns)
    signs = np.vstack([np.sign(weights.to_numpy(dtype=float)), np.zeros((1, assets))]).ravel(order="F")
    changes = np.flatnonzero(np.diff(signs, prepend=0.0))  # işaretin değiştiği günler: işlemin ilk günü ya da sonrası
    starts = np.flatnonzero(signs[changes] != 0)
    total = np.concatenate(([0.0], np.cumsum(gains.ravel(order="F"))))
    first, end = changes[starts], changes[starts + 1]  # her işlemin bitişi vardır: son satırda işaret 0
    return first, end, total[end] - total[first]


def reference_net_trade_returns(closes: pd.DataFrame, weights: pd.DataFrame, cost_rate=0.0, borrow_bps: float = 0.0, fx=None) -> np.ndarray:
    assert fx is None  # eski hesap kuru bilmez (G-2279); bu testlerde açığa satış başka paraya çevrilmez
    return np.expm1(reference_trade_gains(closes, weights, cost_rate, None, borrow_bps, ())[2])


def reference_without_best_trades(closes: pd.DataFrame, weights: pd.DataFrame, count: int, cost_rate=0.0,
                                  cash: pd.Series | None = None, borrow_bps: float = 0.0,
                                  short_interest: Collection[str] = (), fx=None) -> tuple[pd.DataFrame, int]:
    assert fx is None
    held = weights.to_numpy(dtype=float)
    days = len(held)
    first, end, gain = reference_trade_gains(closes, weights, cost_rate, cash, borrow_bps, short_interest)
    left = held.copy()
    for trade in np.argsort(-gain, kind="stable")[:count]:
        if gain[trade] > 0:
            asset, day = divmod(int(first[trade]), days + 1)
            left[day:day + int(end[trade] - first[trade]), asset] = 0.0
    return pd.DataFrame(left, index=weights.index, columns=weights.columns), len(first)


def reference_best_trades_report(closes: pd.DataFrame, weights: pd.DataFrame,
                                 measure: Callable[[pd.DataFrame], dict[str, float]], **costs) -> dict:
    left, trades_made = reference_without_best_trades(closes, weights, BEST_TRADES, **costs)
    metrics = measure(left) if trades_made > BEST_TRADES else {}
    return {"count": BEST_TRADES, "trades": trades_made, "total_return": metrics.get("total_return"),
            "annual_return": metrics.get("annual_return")}


# ---------- karşılaştırma araçları ----------

def frozen(value):
    """Sonucun karşılaştırılacak hâli: dizilerde tür, biçim ve bitler; tabloda sütunlar, günler ve bitler."""
    if isinstance(value, np.ndarray):
        return ("dizi", value.dtype.str, value.shape, value.tobytes())
    if isinstance(value, pd.DataFrame):
        return ("tablo", list(value.columns), [str(kind) for kind in value.dtypes], value.shape, str(value.index.dtype),
                value.index.tolist(), value.to_numpy().tobytes())
    if isinstance(value, tuple):
        return tuple(frozen(item) for item in value)
    return (type(value).__name__, value)


def result_of(function, *args, **kwargs):
    """Sonuç ya da hata (türü ve metni) ve verilen uyarılar."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = ("sonuç", frozen(function(*args, **kwargs)))
        except Exception as error:  # noqa: BLE001 (eski ve yeni kodun hatası karşılaştırılır)
            result = ("hata", type(error).__name__, str(error))
    return result, sorted((warning.category.__name__, str(warning.message)) for warning in caught)


def new_gains(closes, weights, rate, cash=None, borrow_bps=0.0, short_interest=(), shared=None):
    return trades._trade_gains(closes, weights, rate, cash, borrow_bps, short_interest, shared)


def old_gains(closes, weights, rate, cash=None, borrow_bps=0.0, short_interest=()):
    return reference_trade_gains(closes, weights, rate, cash, borrow_bps, short_interest)


NEW = {"getiriler": net_trade_returns, "kalan": without_best_trades, "kazanç": new_gains}
OLD = {"getiriler": reference_net_trade_returns, "kalan": reference_without_best_trades, "kazanç": old_gains}


def call(functions: dict, kind: str, closes, weights, rate, extra: dict, **shared):
    """`kind`: "getiriler" (işlem başına net getiri), "kalan" (en iyi işlemler çıkarılmış ağırlıklar) ya da "kazanç"
    (her işlemin ilk günü, bitişi ve log kazancı: "kalan" yalnız en iyi işlemlerin sırasına bakar, bu hepsine)."""
    extra = dict(extra)
    if kind != "kalan":
        return result_of(functions[kind], closes, weights, rate, **extra, **shared)
    return result_of(functions[kind], closes, weights, extra.pop("count", BEST_TRADES), cost_rate=rate, **extra, **shared)


def rate_of(closes: pd.DataFrame, options: dict):
    try:
        return cost_rates(options.get("cost_bps", 0.0), closes)
    except ValueError:  # maliyeti eksik varlık: oran kurulamaz
        return 0.001


def sequence(closes: pd.DataFrame, options: dict, seed: int) -> list[tuple[str, dict]]:
    """Aynı tablolarla art arda yapılan çağrılar: değerlendirmedeki gibi önce nakitsiz getiriler, sonra nakitle en iyi
    işlemler; ayrıca başka nakit, ödünç maliyeti, vadeli semboller ve çıkarılan işlem sayısı."""
    rng = np.random.default_rng(20_000 + seed)
    cash, futures = options.get("cash_returns"), options.get("short_interest", ())
    other = pd.Series(rng.uniform(0, 0.0004, len(closes)), index=closes.index)
    found = [("getiriler", {}), ("kalan", {"cash": cash, "short_interest": futures}), ("kalan", {}),
             ("getiriler", {"borrow_bps": 35.0}), ("kalan", {"cash": other, "short_interest": list(closes.columns[1::2])}),
             ("kalan", {"cash": cash, "borrow_bps": 80.0}), ("kalan", {"cash": other, "count": 2}), ("getiriler", {}),
             ("kalan", {"count": 1, "short_interest": futures}), ("kazanç", {"cash": cash, "short_interest": futures}),
             ("kazanç", {"cash": other, "borrow_bps": 60.0, "short_interest": list(closes.columns[::2])}), ("kazanç", {}),
             ("kazanç", {"cash": other})]
    return found if seed % 2 else found[::-1]


# ---------- 1. Sonuç eski kodla bit bit aynı ----------

@pytest.mark.parametrize("block", range(8))
def test_trade_gains_with_shared_preparation_equal_the_old_code(block):
    for seed in range(block * 60, block * 60 + 60):
        closes, weights, options = portfolio_case(seed)
        rate = rate_of(closes, options)
        shared: dict = {}
        for number, (kind, extra) in enumerate(sequence(closes, options, seed)):
            old = call(OLD, kind, closes, weights, rate, extra)
            assert call(NEW, kind, closes, weights, rate, extra) == old, (seed, number)  # sözlüksüz: uyarılar da aynı
            new, warned = call(NEW, kind, closes, weights, rate, extra, shared=shared)
            assert new == old[0] and set(warned) <= set(old[1]), (seed, number)


def test_random_cases_cover_removed_trades_short_selling_and_every_cost_shape():
    removed = shorts = 0
    shapes = set()
    for seed in range(480):
        closes, weights, options = portfolio_case(seed)
        rate = rate_of(closes, options)
        shapes.add(np.ndim(rate))
        left, made = reference_without_best_trades(closes, weights, BEST_TRADES, cost_rate=rate)
        removed += made > 0 and not left.equals(weights)
        shorts += closes.shape[1] == 1 and bool((weights.to_numpy(dtype=float) < 0).any())
    assert removed > 100 and shorts > 20 and shapes == {0, 1, 2}


@pytest.mark.parametrize("name", list(unusual_portfolios()))
def test_unusual_input_with_shared_preparation_equals_the_old_outcome(name):
    """İlk çağrı eski kodla aynı (uyarılar dahil). Yinelenen çağrıda sonuç ya da hata aynı kalır; hazırlık yeniden
    hesaplanmadığı için onun uyarısı (ör. sıfır fiyatta bölme) yeniden verilmez."""
    closes, weights, options = unusual_portfolios()[name]
    rate = rate_of(closes, options)
    for order in (1, 0):
        shared: dict = {}
        steps = sequence(closes, options, order)
        kind, extra = steps[0]
        assert call(NEW, kind, closes, weights, rate, extra, shared=shared) == call(OLD, kind, closes, weights, rate, extra)
        for kind, extra in steps + steps:
            old = call(OLD, kind, closes, weights, rate, extra)
            new, warned = call(NEW, kind, closes, weights, rate, extra, shared=shared)
            assert new == old[0] and set(warned) <= set(old[1]), (kind, extra)
            assert call(NEW, kind, closes, weights, rate, extra) == old


def test_unusual_inputs_cover_both_results_and_errors():
    kinds = set()
    for closes, weights, options in unusual_portfolios().values():
        kinds.add(call(OLD, "kalan", closes, weights, rate_of(closes, options), {})[0][0])
    assert kinds == {"sonuç", "hata"}


# ---------- 2. Hata veren çağrı hazırlığı bozmaz ----------

def test_a_failed_call_does_not_spoil_the_shared_preparation():
    closes, weights, cash = plain_case()
    late = cash.iloc[3:]  # günleri eksik nakit: kazanç hesabı ortak kısımdan sonra hata verir
    bad_steps = [("kalan", {"cash": late}), ("kalan", {"cash": "faiz"}), ("getiriler", {"borrow_bps": "çok"})]
    for bad in bad_steps:
        assert call(OLD, bad[0], closes, weights, 0.001, bad[1])[0][0] == "hata"
        shared: dict = {}
        for kind, extra in (bad, ("getiriler", {}), bad, ("kalan", {"cash": cash}), ("kalan", {}), bad, ("getiriler", {"borrow_bps": 20.0})):
            assert (call(NEW, kind, closes, weights, 0.001, extra, shared=shared)[0]
                    == call(OLD, kind, closes, weights, 0.001, extra)[0]), (bad, kind, extra)


def test_a_cost_table_of_the_wrong_shape_is_refused_on_every_call():
    closes, weights, cash = plain_case()
    rate = np.full(closes.shape[1] + 1, 0.001)
    expected = call(OLD, "getiriler", closes, weights, rate, {})
    assert expected[0][0] == "hata"
    shared: dict = {}
    for kind, extra in (("getiriler", {}), ("kalan", {"cash": cash}), ("getiriler", {})):
        assert call(NEW, kind, closes, weights, rate, extra, shared=shared)[0] == call(OLD, kind, closes, weights, rate, extra)[0]


# ---------- 3. İş sayısı ----------

def computed_steps(monkeypatch) -> list[str]:
    """İşlem kazançlarında gerçekten hesaplanan adımların adları (saklanan adım yeniden sayılmaz)."""
    done: list[str] = []
    original = trades.once

    def spy(shared, name, compute):
        def run():
            done.append(name)
            return compute()
        return original(shared, name, run)

    monkeypatch.setattr(trades, "once", spy)
    return done


def work(monkeypatch) -> dict[str, list]:
    """Ortak kısım, işlem günleri ve çağrıya özgü kazanç hesabı kaç kez yapıldı."""
    return {name: counted(monkeypatch, trades, name) for name in ("_gain_parts", "_trade_spans", "_net_gains")}


def done_of(calls: dict[str, list]) -> tuple[int, ...]:
    found = tuple(len(made) for made in calls.values())
    for made in calls.values():
        del made[:]
    return found


def test_calls_with_one_shared_dict_prepare_once(monkeypatch):
    closes, weights, cash = plain_case()
    steps = [("getiriler", {}), ("kalan", {"cash": cash}), ("kalan", {}), ("getiriler", {"borrow_bps": 35.0}),
             ("kalan", {"cash": cash, "short_interest": list(closes.columns[:3])}), ("getiriler", {})]
    done, calls = computed_steps(monkeypatch), work(monkeypatch)
    shared: dict = {}
    for kind, extra in steps:
        assert call(NEW, kind, closes, weights, 0.001, extra, shared=shared)[0][0] == "sonuç"
    # nakitsiz ve ödünçsüz üç çağrı tek kazanç hesabını paylaşır; nakitli ve ödünçlü üç çağrı kendi hesabını yapar
    assert count(done) == {"gain": 1, "parts": 1, "spans": 1} and done_of(calls) == (1, 1, 4)
    del done[:]
    for kind, extra in steps:  # sözlük verilmezse her çağrı baştan hesaplar (eski davranış)
        call(NEW, kind, closes, weights, 0.001, extra)
    assert count(done) == {"gain": 3, "parts": 6, "spans": 6} and done_of(calls) == (6, 6, 6)


def test_best_trades_report_passes_the_shared_dict_on(monkeypatch):
    closes, weights, cash = plain_case()
    rate = 0.001

    def measure(held: pd.DataFrame) -> dict[str, float]:
        return {"total_return": float(held.to_numpy().sum()), "annual_return": float(len(held))}

    calls = work(monkeypatch)
    shared: dict = {}
    net_trade_returns(closes, weights, rate, shared=shared)
    report = best_trades_report(closes, weights, measure, cost_rate=rate, cash=cash, shared=shared)
    assert done_of(calls) == (1, 1, 2)
    assert report == reference_best_trades_report(closes, weights, measure, cost_rate=rate, cash=cash)
    assert report == best_trades_report(closes, weights, measure, cost_rate=rate, cash=cash) and report["trades"] > BEST_TRADES


def test_single_asset_short_is_carried_once(monkeypatch):
    """Tek varlıkta açığa satış sabit adetle ölçülür (G-1070); taşınan ağırlıklar ortak kısmın parçasıdır."""
    days = pd.bdate_range("2019-01-01", periods=300, name="date")
    rng = np.random.default_rng(3)
    closes = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 300)))}, index=days)
    weights = pd.DataFrame({"A": rng.choice([-1.0, -0.5, 0.0, 1.0], 300)}, index=days)
    cash = pd.Series(0.0003, index=days)
    carried = counted(monkeypatch, trades, "carried_weights")
    shared: dict = {}
    for kind, extra in (("getiriler", {}), ("kalan", {"cash": cash}), ("kalan", {"cash": cash, "short_interest": ["A"]}),
                        ("getiriler", {"borrow_bps": 50.0}), ("kalan", {}), ("kazanç", {"cash": cash}),
                        ("kazanç", {"cash": cash, "short_interest": ["A"], "borrow_bps": 50.0})):
        assert call(NEW, kind, closes, weights, 0.002, extra, shared=shared)[0] == call(OLD, kind, closes, weights, 0.002, extra)[0]
    assert len(carried) == 1


# ---------- 4. Saklananlar ve girdiler değişmez ----------

def stored(shared: dict) -> dict:
    return {name: frozen(value) for name, value in shared.items() if name != "tables"}


def test_later_calls_change_neither_the_stored_arrays_nor_the_tables():
    for seed in (0, 2, 31, 64, 4, 44, 3, 17, 122):  # çok varlık, tek varlıkta açığa satış, karışık nakit, vadeli semboller
        closes, weights, options = portfolio_case(seed)
        rate = rate_of(closes, options)
        tables = closes.copy(), weights.copy(), np.array(rate, copy=True)
        shared: dict = {}
        steps = sequence(closes, options, seed)
        for kind, extra in steps:
            call(NEW, kind, closes, weights, rate, extra, shared=shared)
        before = stored(shared)
        assert set(before) == {"parts", "spans", "gain"}
        for kind, extra in steps + steps[::-1]:
            call(NEW, kind, closes, weights, rate, extra, shared=shared)
        assert stored(shared) == before
        pd.testing.assert_frame_equal(closes, tables[0])
        pd.testing.assert_frame_equal(weights, tables[1])
        assert np.array_equal(np.asarray(rate), tables[2])


def test_returned_arrays_do_not_share_memory_with_the_stored_ones():
    """Çağıran, dönen getirileri ve ağırlıkları değiştirebilir; saklanan hazırlık bundan etkilenmez."""
    closes, weights, cash = plain_case()
    shared: dict = {}
    returns = net_trade_returns(closes, weights, 0.001, shared=shared)
    left, _ = without_best_trades(closes, weights, 5, cost_rate=0.001, cash=cash, shared=shared)
    before, expected = stored(shared), frozen(returns)
    returns[:] = 7.0
    left.iloc[:, :] = 7.0
    assert stored(shared) == before
    assert frozen(net_trade_returns(closes, weights, 0.001, shared=shared)) == expected


# ---------- 5. Başka girdilerle kullanılamaz ----------

def test_shared_preparation_is_refused_for_other_tables_or_costs():
    closes, weights, cash = plain_case()
    rate = np.full(closes.shape[1], 0.001)
    for other in ((closes.copy(), weights, rate), (closes, weights.copy(), rate), (closes, weights, rate.copy())):
        shared: dict = {}
        net_trade_returns(closes, weights, rate, shared=shared)
        with pytest.raises(ValueError, match="shared"):
            net_trade_returns(*other, shared=shared)
        with pytest.raises(ValueError, match="shared"):
            without_best_trades(other[0], other[1], 5, cost_rate=other[2], cash=cash, shared=shared)
        without_best_trades(closes, weights, 5, cost_rate=rate, cash=cash, shared=shared)  # aynı girdilerle kullanılabilir


# ---------- 6. Değerlendirme ve atölye ----------

class OldTradeGains:
    """Değerlendirmenin işlem kazancı çağrılarını eski koda yönlendirir (`shared` yok sayılır)."""

    def __init__(self, monkeypatch):
        self.calls = 0
        monkeypatch.setattr(evaluate, "net_trade_returns", self.counting(reference_net_trade_returns))
        monkeypatch.setattr(evaluate, "best_trades_report", self.counting(reference_best_trades_report))

    def counting(self, function):
        def run(*args, **kwargs):
            self.calls += 1
            kwargs.pop("shared", None)
            return function(*args, **kwargs)
        return run


@pytest.mark.parametrize("cash_first", [True, False])
@pytest.mark.parametrize("name", CASES)
def test_evaluation_equals_the_one_with_the_old_trade_gains(monkeypatch, name, cash_first):
    """Atölyedeki gibi iki ölçüm: asıl ölçüm (bütün bölümler) ve karşılaştırma. `cash_first` değilse asıl ölçüm
    faizsizdir: kâr faktörü ile "en iyi işlemler olmadan" aynı kazançları kullanır."""
    args, options, cash = CASES[name]
    extras = [{"cash_returns": cash}, {}] if cash_first else [{}, {"cash_returns": cash}]
    runs = list(zip(extras, ((), COMPARISON_SKIPS)))
    alone = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    shared: dict = {}
    together = [evaluate_candidate(*args, **options, **extra, skip=skip, shared=shared) for extra, skip in runs]
    old_path = OldTradeGains(monkeypatch)
    old = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    assert old_path.calls == 3  # asıl ölçümde getiriler ve en iyi işlemler, karşılaştırmada getiriler
    assert exact_answer(alone) == exact_answer(old) and exact_answer(together) == exact_answer(old)
    assert alone[0]["without_best"]["trades"] > 0


def test_trade_costs_follow_the_steps_the_strategy_trades_on(monkeypatch):
    """Yarım günlük adımlarda günlük maliyet serisi (hacme göre kayma, G-310) adımlara yayılır: işlem kazançlarının
    maliyeti stratejinin işlem gördüğü tablodan kurulur, günlük tablodan değil."""
    (frames, positions, _), options, cash = CASES["yarım günlük adımlar"]
    days = evaluate.align_closes(frames).index
    rng = np.random.default_rng(5)
    costs = {symbol: pd.Series(rng.uniform(5.0, 25.0, len(days)), index=days) for symbol in frames}
    new = [evaluate_candidate(frames, positions, costs, **options, **extra) for extra in ({"cash_returns": cash}, {})]
    old_path = OldTradeGains(monkeypatch)
    old = [evaluate_candidate(frames, positions, costs, **options, **extra) for extra in ({"cash_returns": cash}, {})]
    assert old_path.calls == 4 and exact_answer(new) == exact_answer(old)
    assert new[0]["without_best"]["trades"] > 0 and len(evaluate.align_closes(options["steps"])) > len(days)


@pytest.mark.parametrize("name", ["düz 3", "üyelikli 8", "sembol başına maliyet 8", "yarım günlük adımlar", "karışık para birimi"])
def test_an_evaluation_prepares_the_trade_gains_once(monkeypatch, name):
    """Eskisi: kâr faktörü ve "en iyi işlemler olmadan" için iki tam hesap. Faizli ölçümde ikinci hesap yalnız nakde
    bağlı kısmı yapar; faizsiz ölçümde hiç hesap yapmaz. Atölyedeki ikinci ölçüm (karşılaştırma) getirileri saklı bulur."""
    args, options, cash = CASES[name]
    calls = work(monkeypatch)
    evaluate_candidate(*args, **options, cash_returns=cash)
    assert done_of(calls) == (1, 1, 2)
    evaluate_candidate(*args, **options)
    assert done_of(calls) == (1, 1, 1)
    shared: dict = {}
    evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)
    evaluate_candidate(*args, **options, skip=COMPARISON_SKIPS, shared=shared)
    assert done_of(calls) == (1, 1, 2)
    shared = {}
    evaluate_candidate(*args, **options, shared=shared)
    evaluate_candidate(*args, **options, cash_returns=cash, skip=COMPARISON_SKIPS, shared=shared)
    assert done_of(calls) == (1, 1, 1)
    shared = {}
    for _ in range(2):  # iki tam ölçüm: ikincisi yalnız nakde bağlı kısmı yeniden hesaplar
        evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)
    assert done_of(calls) == (1, 1, 3)


def test_each_preparation_of_an_evaluation_has_its_own_dict():
    """İşlem kazançlarının hazırlığı portföy hesabınınkinden ayrı sözlükte durur ve stratejinin tablolarına aittir."""
    args, options, cash = CASES["düz 3"]
    shared: dict = {}
    evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)
    assert set(shared["trade_gains"]) == {"tables", "parts", "spans", "gain"}
    assert set(shared["strategy_portfolio"]) == {"tables", "checked", "moves"}
    closes, weights, rate, fx = shared["trade_gains"]["tables"]
    assert fx is None
    assert closes is shared["closes"] and weights is shared["weights"] and rate is shared["trade_cost"]


@pytest.mark.parametrize("cash,finishes", [("rate", 2), ("none", 1)])
@pytest.mark.parametrize("code", [PLAIN, OPENING])
def test_workshop_prepares_the_trade_gains_of_a_candidate_once(monkeypatch, layer_client, code, cash, finishes):
    calls = work(monkeypatch)
    result = workshop(layer_client, code=code, symbols=["^NDX", "AAPL"], assumptions={"cash": cash})
    assert result["alt"]["cash"] == {"rate": "none", "none": "rate"}[cash]
    assert done_of(calls) == (1, 1, finishes)


def test_workshop_with_mixed_currencies_prepares_the_trade_gains_once(monkeypatch, layer_client):
    calls = work(monkeypatch)
    result = workshop(layer_client, code=PLAIN, symbols=["THYAO.IS", "AAPL"])
    assert result["without_best"]["trades"] > 0 and done_of(calls) == (1, 1, 2)


def test_workshop_with_orders_in_code_prepares_the_trade_gains_once(monkeypatch, order_client):
    calls = work(monkeypatch)
    candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
    assert candidate["error"] is None, candidate["error"]
    assert done_of(calls)[:2] == (1, 1)


def test_layered_candidate_does_not_compute_trade_gains(monkeypatch, layer_client):
    """Katmanlı stratejide (kaldıraç, opsiyon) işlemler hesaplardan okunur."""
    calls = work(monkeypatch)
    assert "layers" in workshop(layer_client, symbols=["^NDX", "AAPL"]) and done_of(calls) == (0, 0, 0)


@pytest.mark.parametrize("cash", ["rate", "none"])
@pytest.mark.parametrize("code,symbols", [(PLAIN, ["^NDX", "AAPL"]), (OPENING, ["^NDX", "AAPL"]), (PLAIN, ["THYAO.IS", "AAPL"])])
def test_workshop_answer_equals_the_one_with_the_old_trade_gains(monkeypatch, layer_client, code, symbols, cash):
    new = workshop(layer_client, code=code, symbols=symbols, assumptions={"cash": cash})
    old_path = OldTradeGains(monkeypatch)
    old = workshop(layer_client, code=code, symbols=symbols, assumptions={"cash": cash})
    assert old_path.calls == 2 and exact_answer(new) == exact_answer(old)


def test_workshop_answer_with_orders_in_code_equals_the_one_with_the_old_trade_gains(monkeypatch, order_client):
    def result() -> dict:
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]
        return candidate["result"]

    new = result()
    old_path = OldTradeGains(monkeypatch)
    assert exact_answer(new) == exact_answer(result()) and old_path.calls == 2


def test_mixed_cash_calls_share_the_preparation():
    """Karışık para biriminde nakit sembol başınadır; ortak kısım nakde bağlı olmadığı için yine paylaşılır."""
    closes, weights, _ = plain_case(5)
    table = pd.DataFrame(np.random.default_rng(1).uniform(0, 0.0005, closes.shape), index=closes.index, columns=closes.columns)
    shared: dict = {}
    for cash in (MixedCash(table), None, MixedCash(table * 0.5), pd.Series(0.0001, index=closes.index)):
        extra = {"cash": cash, "short_interest": [closes.columns[0]]}
        assert (call(NEW, "kalan", closes, weights, 0.001, extra, shared=shared)[0]
                == call(OLD, "kalan", closes, weights, 0.001, extra)[0])
