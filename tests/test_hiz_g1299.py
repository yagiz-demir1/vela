"""G-1299 (7. hız turu, 19. parça): toplu testte sembolün işlem ölçüleri işlem tablosu kurmadan hesaplanır.

Ölçüm (25.12.2026, kayıtlı 90 sembollü toplu test isteği, 1,75 sn): sembol satırının işlem ölçüleri
(`web.batch_api._trade_measures`: kâr faktörü, isabet oranı, ortalama en kötü / en iyi nokta; G-1460) isteğin %22'siydi
(384 ms, sembol başına 4,3 ms). Bunun dörtte üçü işlem tablosuydu: `trade_list` tabloyu kuruyor, `add_excursions`
tarihleri tablodan geri okuyup günlerin sırasını arıyor, sonuç tabloya sütun olarak ekleniyordu. Satırda tablonun
kendisi gösterilmez; yalnız iki ortalaması ve kâr faktörü kullanılır.

Yeni yol: fiyatları ondalık sayı, günleri artan sırada ve tekrarsız olan sembolde işlemlerin en kötü ve en iyi
noktası doğrudan dizilerden hesaplanır (`ui.workshop.excursion_values`), özet tablosuz çıkar
(`web.trade_measures.measure_summary`). Kurala uymayan her girdi eskisi gibi işlem tablosundan geçer. `trade_list` ve
`add_excursions` aynı çekirdeği paylaşır; kendi sonuçları değişmez. Eski kod aşağıdaki `reference_*` işlevleridir
(G-1298 sonrası `vela/ui/workshop.py`, `vela/web/trade_measures.py` ve `vela/web/batch_api.py`, olduğu gibi).

Ölçülenler:

1. İşlem ölçüleri eski kodla bit bit aynı: 200 rastgele sembol × iki işlem zamanı (kapanış, ertesi açılış); olağan
   dışı girdilerde aynı sonuç ya da aynı hata, aynı uyarılar.
2. Temiz sembolde işlem tablosu kurulmaz; kurala uymayan sembolde eski tablo yolu çalışır.
3. `excursion_values` işlem tablosunun sütunlarıyla, `measure_summary` tablonun özetiyle aynıdır.
4. `trade_list` ve `add_excursions` (ortak çekirdekle) eski kodla bit bit aynı tabloyu verir: günlük ve yarım günlük
   adımlarda.
5. Verilen fiyatlar, pozisyonlar ve seçenekler değişmez.
6. Sembol satırının, toplu testin ve tek testin cevabı eski kodu kullanan yolla bit bit aynı.
7. Ertesi gün açılışında işlemin fiyatları (`next_open_fill`; ertesi açılışta sembol başına iki kez hesaplanır) temiz
   seride seri adımı olmadan çıkar: eski kodla bit bit aynı, olağan dışı girdide aynı sonuç ya da hata.
"""

import sys
import warnings
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from tests import test_batch_api, test_sessions_api
from tests.test_hiz_g1290_bolumler import ORDERS, batch, exact, index_client, order_client  # noqa: F401
from tests.test_sessions import NIGHT, OPEN
from vela.engine.sessions import half_days
from vela.metrics import finite_or_none
from vela.metrics.trades import hit_rate, profit_factor
from vela.ui import workshop
from vela.ui.workshop import COLUMNS, add_excursions, next_open_fill, trade_list
from vela.web import batch_api, trade_measures
from vela.web.trade_measures import paid_returns, trade_summary

EXECUTIONS = ("close", "next_open")


# ---------- eski kod (G-1298 sonrası; değiştirilmeden) ----------

def reference_next_open_fill(opens: pd.Series, close: pd.Series) -> pd.Series:
    return opens.where(opens > 0).fillna(close.shift(1)).fillna(close).shift(-1).fillna(close)


def reference_trade_list(prices: pd.DataFrame, positions: pd.Series, execution: str = "close") -> pd.DataFrame:
    if positions.empty:
        return pd.DataFrame(columns=COLUMNS)

    sign = np.sign(positions.fillna(0.0).to_numpy(dtype=float))
    previous = np.concatenate([[0.0], sign[:-1]])
    changed = sign != previous
    entries = np.flatnonzero(changed & (sign != 0))
    exits = np.flatnonzero(changed & (previous != 0))
    if not len(entries):
        return pd.DataFrame(columns=COLUMNS)

    close = prices["close"].to_numpy(dtype=float)
    last = len(sign) - 1
    closed = len(exits)
    ends = np.concatenate([exits, np.full(len(entries) - closed, last)])
    fill, bought, sold = close, entries, ends
    if execution == "next_open":
        fill = reference_next_open_fill(prices["open"], prices["close"]).to_numpy(dtype=float)
        closed = int(np.count_nonzero(exits < last))
        bought, sold = np.minimum(entries + 1, last), np.minimum(ends + 1, last)
    entry_price = fill[entries]
    ratio = fill[ends] / entry_price
    long = sign[entries] > 0
    exit_dates = positions.index[sold].to_series(index=range(len(ends)))
    exit_price = fill[ends].copy()
    exit_dates.iloc[closed:] = pd.NaT
    exit_price[closed:] = np.nan
    return pd.DataFrame({
        "giris_tarihi": positions.index[bought],
        "giris_fiyati": entry_price,
        "cikis_tarihi": exit_dates.to_numpy(),
        "cikis_fiyati": exit_price,
        "yon": np.where(long, "uzun", "kisa"),
        "getiri": np.where(long, ratio - 1.0, 1.0 - ratio),
        "gun": sold - bought,
    }, columns=COLUMNS)


def reference_add_excursions(trades: pd.DataFrame, prices: pd.DataFrame, positions: pd.Series,
                             execution: str = "close") -> pd.DataFrame:
    entry_open = np.full(len(trades), execution == "next_open")
    exit_open = entry_open.copy()
    if execution == "next_open" and len(trades):
        sign = np.sign(positions.to_numpy(dtype=float))
        entry_open[-1] = not (sign[-1] != 0 and (len(sign) == 1 or sign[-1] != sign[-2]))
    entry, leave = pd.to_datetime(trades["giris_tarihi"]), pd.to_datetime(trades["cikis_tarihi"])
    if execution == "steps":
        entry_open, exit_open = (entry.dt.hour == 0).to_numpy(), (leave.dt.hour < 12).to_numpy()
    closed = leave.notna().to_numpy()
    if execution == "steps":
        entry, leave = entry.dt.normalize(), leave.dt.normalize()
    first = prices.index.get_indexer(entry) + ~entry_open
    last = np.where(closed, prices.index.get_indexer(leave) - exit_open, len(prices) - 1)
    low, high = (prices[key].where(prices[key] > 0).to_numpy(dtype=float) for key in ("low", "high"))
    price = trades["giris_fiyati"].to_numpy(dtype=float)
    end = np.where(closed, trades["cikis_fiyati"].to_numpy(dtype=float), price)
    lowest = np.fmin(np.fmin(price, end), reference_between(np.fmin, low, first, last))
    highest = np.fmax(np.fmax(price, end), reference_between(np.fmax, high, first, last))
    long = trades["yon"].to_numpy() == "uzun"
    down, up = lowest / price - 1.0, highest / price - 1.0
    return trades.assign(en_kotu=np.where(long, down, -up) + 0.0, en_iyi=np.where(long, up, -down) + 0.0)


def reference_between(pick: np.ufunc, values: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    out = np.full(len(first), np.nan)
    inside = first <= last
    if inside.any():
        edges = np.column_stack([first[inside], last[inside] + 1]).ravel()
        out[inside] = pick.reduceat(np.append(values, np.nan), edges)[::2]
    return out


def reference_trade_summary(trades: pd.DataFrame) -> dict:
    return {"profit_factor": profit_factor(trades["net_getiri"]),
            "avg_worst": float(trades["en_kotu"].mean()) if len(trades) else None,
            "avg_best": float(trades["en_iyi"].mean()) if len(trades) else None}


def reference_trade_measures(prices, close, positions, cost_bps, options, stepped) -> dict:
    execution = "close" if stepped is not None else options.get("execution", "close")
    if stepped is not None:
        filled, trades = stepped.measured["close"], stepped.trades(prices)
    else:
        filled = reference_next_open_fill(options["open_prices"], close) if execution == "next_open" else close
        trades = reference_add_excursions(reference_trade_list(prices, positions, execution), prices, positions, execution)
    trades["net_getiri"] = paid_returns(filled, positions, cost_bps, options.get("borrow_bps", 0.0), execution == "next_open")
    return {**reference_trade_summary(trades), "hit_rate": finite_or_none(hit_rate(filled, positions))}


# ---------- yardımcılar ----------

def outcome(run, *args) -> tuple:
    """Sonuç ya da hata (türü ve metni): eski yol hangisini verdiyse yeni yol da onu vermeli."""
    try:
        return "sonuc", run(*args)
    except Exception as error:  # noqa: BLE001
        return "hata", type(error), str(error)


def quiet(run, *args) -> tuple:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return outcome(run, *args)


def warnings_of(run, *args) -> list[tuple]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        outcome(run, *args)
    return sorted({(item.category.__name__, str(item.message)) for item in caught})


def column_key(values) -> tuple:
    """Bir sütunun (ya da dizinin) türü ve değerleri; sayılar ve tarihler bit bit."""
    array = np.asarray(values) if not hasattr(values, "to_numpy") else values.to_numpy()
    dtype = str(getattr(values, "dtype", array.dtype))
    if array.dtype.kind in "fiubMm":
        return dtype, array.shape, array.tobytes()
    return dtype, array.shape, [(type(item).__name__, str(item)) for item in array.tolist()]


def table_key(table: pd.DataFrame) -> tuple:
    return (type(table).__name__, list(table.columns), type(table.index).__name__, column_key(table.index),
            [column_key(table[name]) for name in table.columns])


def same_outcome(new: tuple, old: tuple, key=exact) -> bool:
    if new[0] != old[0]:
        return False
    return new[1:] == old[1:] if old[0] == "hata" else key(new[1]) == key(old[1])


def pair_key(pair) -> tuple:
    worst, best = pair
    return type(worst).__name__, column_key(worst), type(best).__name__, column_key(best)


def table_steps(run) -> Counter:
    """`run` çalışırken kaç tablo kuruldu, tabloya kaç sütun eklendi, kaç kez tarih çevrildi ve gün sırası arandı."""
    seen: Counter = Counter()
    with pytest.MonkeyPatch.context() as patch:
        targets = [(pd.DataFrame, "__init__"), (pd.DataFrame, "assign"), (pd.DataFrame, "__setitem__"),
                   (pd.Index, "get_indexer"), (pd, "to_datetime")]
        for owner, name in targets:
            real = getattr(owner, name)

            def counting(*args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(*args, **kwargs)

            patch.setattr(owner, name, counting)
        run()
    return seen


def rest(prices, close, positions, cost_bps, options, stepped=None) -> None:
    """İşlem ölçülerinin işlem tablosu dışında kalan adımları: işlem fiyatları, net getiriler ve isabet oranı."""
    next_open = options.get("execution", "close") == "next_open"
    filled = next_open_fill(options["open_prices"], close) if next_open else close
    if next_open:
        next_open_fill(prices["open"], prices["close"])
    paid_returns(filled, positions, cost_bps, options.get("borrow_bps", 0.0), next_open)
    hit_rate(filled, positions)


# ---------- rastgele semboller ----------

LEVELS = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
LENGTHS = [1, 2, 3, 5, 12, 40, 120, 400, 900]


def held(rng: np.random.Generator, n: int, seed: int) -> np.ndarray:
    """Parça parça sabit pozisyonlar: uzun, kısa, nakit; yön değişimi, tek günlük işlem, sonda açık kalan işlem."""
    weights = [0.0, 0.0, 0.45, 0.2, 0.35] if seed % 3 == 0 else [0.2, 0.1, 0.35, 0.1, 0.25]
    out = np.zeros(n)
    at = 0
    while at < n:
        span = int(rng.choice([1, 1, 2, 3, 8, 20, 60]))
        out[at:at + span] = rng.choice(LEVELS, p=weights)
        at += span
    kind = seed % 13
    if kind == 1:
        out[:] = 0.0  # hiç işlem yok
    elif kind == 2:
        out[:] = 1.0  # hep alımda: tek işlem, açık kalır
    elif kind == 3:
        out[-1] = 0.0 if n == 1 else (1.0 if out[-2] <= 0 else -1.0)  # son gün yeni işlem (ertesi açılışta henüz işlem görmedi)
    elif kind == 4:
        out[-1] = 0.0  # son gün çıkış
    elif kind == 5:
        out[0] = 0.0
    return out


def symbol(seed: int) -> tuple:
    """(yerel mumlar, ölçülen kapanış, pozisyonlar, maliyet, seçenekler): `_trade_measures` girdileri."""
    rng = np.random.default_rng(seed)
    n = LENGTHS[seed % len(LENGTHS)]
    index = pd.bdate_range("2015-01-05", periods=n, name="date")
    close = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, n)))
    opens = close * (1 + rng.normal(0, 0.008, n))
    spread = np.abs(rng.normal(0, 0.01, n))
    high, low = np.maximum(opens, close) * (1 + spread), np.minimum(opens, close) * (1 - spread)
    if seed % 4 == 1:  # eksik ya da 0 en düşük / en yüksek atlanır
        low[rng.random(n) < 0.15] = 0.0
        high[rng.random(n) < 0.1] = np.nan
        low[rng.random(n) < 0.05] = np.nan
    if seed % 5 == 2:  # açılışı olmayan gün: önceki kapanış
        opens[rng.random(n) < 0.15] = np.nan
        opens[rng.random(n) < 0.05] = 0.0
    if seed % 17 == 7:
        close[rng.random(n) < 0.1] = np.nan  # kapanışı boş gün: o günün işlemleri boş ölçülür
    prices = pd.DataFrame({"open": opens, "high": high, "low": low, "close": close, "volume": 1000.0}, index=index)
    positions = pd.Series(held(rng, n, seed), index=index)
    rate = np.exp(np.cumsum(rng.normal(0, 0.005, n))) * 0.03 if seed % 5 == 3 else 1.0  # başka para biriminde ölçüm
    measured = (prices["close"] * rate).rename("close")
    cost = 10.0
    if seed % 3 == 1:  # hacme göre günlük maliyet (G-310)
        cost = pd.Series(rng.uniform(5, 40, n), index=index)
    elif seed % 9 == 5:
        cost = pd.Series(rng.uniform(5, 40, n), index=index).iloc[::3]  # seyrek: günlere yayılır
    options = {"borrow_bps": 250.0 if seed % 4 == 2 else 0.0, "open_prices": prices["open"] * rate, "cost_bps": 10.0}
    return prices, measured, positions, cost, options


def measures_of(run, case: tuple, execution: str) -> tuple:
    prices, close, positions, cost, options = case
    return quiet(run, prices, close, positions, cost, {**options, "execution": execution}, None)


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", range(200))
def test_random_symbols_get_bit_identical_trade_measures(seed, execution):
    case = symbol(seed)
    new, old = measures_of(batch_api._trade_measures, case, execution), measures_of(reference_trade_measures, case, execution)
    assert old[0] == "sonuc" and same_outcome(new, old), (new, old)


def test_random_symbols_cover_shorts_open_trades_gaps_in_the_candles_and_symbols_without_trades():
    seen: Counter = Counter()
    for seed in range(200):
        prices, close, positions, cost, options = symbol(seed)
        table = reference_add_excursions(reference_trade_list(prices, positions, "next_open"), prices, positions, "next_open")
        result = measures_of(reference_trade_measures, symbol(seed), "close")[1]
        seen["islemsiz"] += not len(table)
        seen["acik kalan"] += bool(len(table)) and bool(table["cikis_tarihi"].isna().iloc[-1])
        seen["kisa"] += bool((table["yon"] == "kisa").any()) if len(table) else False
        seen["tek islem"] += len(table) == 1
        seen["cok islem"] += len(table) >= 20
        seen["son gun sinyali"] += bool(len(table)) and int(table["gun"].iloc[-1]) == 0 and len(prices) > 1
        seen["bos en dusuk"] += bool(prices["low"].isna().any() or (prices["low"] == 0).any())
        seen["acilissiz gun"] += bool(prices["open"].isna().any())
        at_close = reference_add_excursions(reference_trade_list(prices, positions, "close"), prices, positions, "close")
        seen["bos olcu"] += bool(len(at_close)) and bool(at_close["en_kotu"].isna().any())
        seen["gunluk maliyet"] += isinstance(cost, pd.Series)
        seen["odunc"] += options["borrow_bps"] > 0
        seen["baska para"] += not close.equals(prices["close"])
        seen["kar faktoru yok"] += result["profit_factor"] is None
        seen["kar faktoru var"] += result["profit_factor"] is not None
        seen["isabet yok"] += result["hit_rate"] is None
    assert min(seen[name] for name in ("islemsiz", "acik kalan", "kisa", "tek islem", "cok islem", "son gun sinyali", "bos en dusuk",
                                       "acilissiz gun", "gunluk maliyet", "odunc", "baska para", "kar faktoru yok",
                                       "kar faktoru var", "isabet yok")) >= 8 and seen["bos olcu"] >= 3, seen


# ---------- olağan dışı girdiler ----------

class TaggedFrame(pd.DataFrame):
    @property
    def _constructor(self):
        return TaggedFrame


class TaggedSeries(pd.Series):
    @property
    def _constructor(self):
        return TaggedSeries


def odd_symbols() -> dict[str, tuple]:
    """Kısa yolun kuralına uymayan (ya da kenarında duran) girdiler: aynı sonuç ya da aynı hata beklenir."""
    prices, close, positions, cost, options = symbol(439)  # 400 gün, uzun ve kısa işlemler
    n = len(prices)
    index = prices.index

    def case(**changed) -> tuple:
        given = {"prices": prices, "close": close, "positions": positions, "cost": cost, "options": options, **changed}
        return given["prices"], given["close"], given["positions"], given["cost"], given["options"]

    def reindexed(new_index) -> tuple:
        frame = prices.set_axis(new_index)
        return case(prices=frame, close=close.set_axis(new_index), positions=positions.set_axis(new_index),
                    cost=cost.set_axis(new_index), options={**options, "open_prices": options["open_prices"].set_axis(new_index)})

    def with_column(name, values) -> pd.DataFrame:
        return prices.assign(**{name: values})

    gaps = positions.copy()
    gaps.iloc[[5, 60, 61, 200]] = np.nan
    first_gap = positions.copy()
    first_gap.iloc[0] = np.nan
    last_gap = positions.copy()
    last_gap.iloc[-1] = np.nan
    shuffled = np.random.default_rng(3).permutation(n)
    repeated = index.to_numpy().copy()
    repeated[100] = repeated[99]
    undated = index.to_numpy().copy()
    undated[40] = np.datetime64("NaT", "ns")
    doubled = pd.concat([prices, prices[["low"]]], axis=1)
    return {
        "bos pozisyon": case(positions=gaps),
        "ilk gun bos pozisyon": case(positions=first_gap),
        "son gun bos pozisyon": case(positions=last_gap),
        "tumu bos pozisyon": case(positions=positions * np.nan),
        "bos seriler": case(prices=prices.iloc[:0], close=close.iloc[:0], positions=positions.iloc[:0],
                            options={**options, "open_prices": options["open_prices"].iloc[:0]}),
        "tam sayi pozisyon": case(positions=positions.round().astype("int64")),
        "mantiksal pozisyon": case(positions=positions > 0),
        "float32 pozisyon": case(positions=positions.astype("float32")),
        "nesne pozisyon": case(positions=positions.astype(object)),
        "maskeli pozisyon": case(positions=positions.astype("Float64")),
        "maskeli bos pozisyon": case(positions=gaps.astype("Float64")),
        "kesirli pozisyon": case(positions=positions * 0.37),
        "sonsuz pozisyon": case(positions=positions.where(positions <= 0, np.inf)),
        "tam sayi fiyat": case(prices=prices.round().astype("int64")),
        "float32 fiyat": case(prices=prices.astype("float32")),
        "float32 en dusuk": case(prices=with_column("low", prices["low"].astype("float32"))),
        "nesne en yuksek": case(prices=with_column("high", prices["high"].astype(object))),
        "maskeli en dusuk": case(prices=with_column("low", prices["low"].astype("Float64"))),
        "maskeli kapanis": case(prices=with_column("close", prices["close"].astype("Float64"))),
        "nesne acilis": case(prices=with_column("open", prices["open"].astype(object))),
        "float32 acilis": case(prices=with_column("open", prices["open"].astype("float32"))),
        "en dusuk yok": case(prices=prices.drop(columns="low")),
        "en yuksek yok": case(prices=prices.drop(columns="high")),
        "acilis yok": case(prices=prices.drop(columns="open")),
        "kapanis yok": case(prices=prices.drop(columns="close")),
        "cift en dusuk": case(prices=doubled),
        "fazla sutun": case(prices=prices.assign(ek=1.0)),
        "tekrarli gun": reindexed(pd.DatetimeIndex(repeated, name="date")),
        "sirasiz gun": case(prices=prices.iloc[shuffled], close=close.iloc[shuffled], positions=positions.iloc[shuffled],
                            options={**options, "open_prices": options["open_prices"].iloc[shuffled]}),
        "ters sira": case(prices=prices.iloc[::-1], close=close.iloc[::-1], positions=positions.iloc[::-1],
                          options={**options, "open_prices": options["open_prices"].iloc[::-1]}),
        "tarihsiz gun": reindexed(pd.DatetimeIndex(undated, name="date")),
        "ilk gun tarihsiz": reindexed(pd.DatetimeIndex([pd.NaT, *index[1:]], name="date")),
        "ilk gun tarihsiz, ilk gun alim": tuple(
            item if at != 2 else item.where(np.arange(n) >= 3, 1.0).where((np.arange(n) < 3) | (np.arange(n) >= 6), 0.0)
            for at, item in enumerate(reindexed(pd.DatetimeIndex([pd.NaT, *index[1:]], name="date")))),
        "son gun tarihsiz, son gun satim": tuple(
            item if at != 2 else item.where(np.arange(n) < n - 3, 1.0).where(np.arange(n) < n - 1, 0.0)
            for at, item in enumerate(reindexed(pd.DatetimeIndex([*index[:-1], pd.NaT], name="date")))),
        "saat dilimli": reindexed(index.tz_localize("Europe/Istanbul")),
        "saniye birimli": reindexed(index.as_unit("s")),
        "saatli gunler": reindexed(index + pd.Timedelta(hours=17, minutes=30)),
        "adsiz dizin": reindexed(index.rename(None)),
        "sayi dizinli": reindexed(pd.RangeIndex(n)),
        "donem dizinli": reindexed(index.to_period("D")),
        "metin dizinli": reindexed(pd.Index(index.strftime("%Y-%m-%d"))),
        "ayni gunler ayri nesne": case(positions=positions.set_axis(index.copy())),
        "pozisyon baska birimde": case(positions=positions.set_axis(index.as_unit("s"))),
        "fiyat daha uzun": case(positions=positions.iloc[:-30], close=close.iloc[:-30],
                                options={**options, "open_prices": options["open_prices"].iloc[:-30]}),
        "fiyat daha kisa": case(prices=prices.iloc[:-30]),
        "pozisyon baska gunlerde": case(positions=positions.set_axis(index + pd.Timedelta(days=7))),
        "pozisyon bir gun kaymis": case(positions=positions.set_axis(index.insert(0, index[0] - pd.Timedelta(days=3))[:-1])),
        "olculen kapanis daha kisa": case(close=close.iloc[:-1]),
        "sonsuz fiyat": case(prices=with_column("high", prices["high"].where(np.arange(n) % 50 != 7, np.inf))),
        "sifir kapanis": case(prices=with_column("close", prices["close"].where(np.arange(n) % 40 != 3, 0.0))),
        "eksi en dusuk": case(prices=with_column("low", -prices["low"])),
        "tumu bos en dusuk": case(prices=with_column("low", np.nan)),
        "tumu sifir en yuksek": case(prices=with_column("high", 0.0)),
        "alt sinif tablo": case(prices=TaggedFrame(prices)),
        "alt sinif pozisyon": case(positions=TaggedSeries(positions)),
        "liste pozisyon": case(positions=positions.tolist()),
        "dizi fiyat": case(prices=prices.to_numpy()),
        "maliyet baska gunlerde": case(cost=pd.Series(12.0, index=index + pd.Timedelta(days=500))),
        "tek gun alimda": case(prices=prices.iloc[:1], close=close.iloc[:1], positions=positions.iloc[:1] * 0 + 1.0,
                               options={**options, "open_prices": options["open_prices"].iloc[:1]}),
        "iki gun, son gun alim": case(prices=prices.iloc[:2], close=close.iloc[:2],
                                      positions=pd.Series([0.0, 1.0], index=index[:2]),
                                      options={**options, "open_prices": options["open_prices"].iloc[:2]}),
    }


ODD = [(name, execution) for name in odd_symbols() for execution in (*EXECUTIONS, "steps", "baska")]


@pytest.mark.parametrize("name,execution", ODD)
def test_odd_symbols_give_the_same_trade_measures_or_the_same_error(name, execution):
    case = odd_symbols()[name]
    new, old = measures_of(batch_api._trade_measures, case, execution), measures_of(reference_trade_measures, case, execution)
    assert same_outcome(new, old), (new, old)


@pytest.mark.parametrize("name,execution", ODD)
def test_odd_symbols_raise_the_same_warnings(name, execution):
    prices, close, positions, cost, options = odd_symbols()[name]
    args = (prices, close, positions, cost, {**options, "execution": execution}, None)
    assert warnings_of(batch_api._trade_measures, *args) == warnings_of(reference_trade_measures, *args)


def test_odd_symbols_cover_results_errors_and_a_trade_count_that_does_not_fit():
    seen: Counter = Counter()
    for name, execution in ODD:
        old = measures_of(reference_trade_measures, odd_symbols()[name], execution)
        seen[old[0]] += 1
        if old[0] == "hata":
            seen[old[1].__name__] += 1
            seen["islem sayisi tutmuyor"] += "does not match length of index" in old[2]
    assert seen["sonuc"] >= 60 and seen["hata"] >= 30 and seen["KeyError"] >= 4 and seen["ValueError"] >= 4, seen
    assert seen["islem sayisi tutmuyor"] >= 2, seen


# ---------- 2. Temiz sembolde işlem tablosu kurulmaz ----------

CLEAN = [seed for seed in range(200) if seed % 4 != 1 and seed % 5 != 2 and seed % 17 != 7 and len(symbol(seed)[0]) >= 40][:24]


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", CLEAN)
def test_clean_symbol_gets_its_trade_measures_without_building_a_trade_table(seed, execution):
    prices, close, positions, cost, options = symbol(seed)
    args = (prices, close, positions, cost, {**options, "execution": execution}, None)
    assert table_steps(lambda: batch_api._trade_measures(*args)) == table_steps(lambda: rest(*args))


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", [1, 2, 5, 7, 13, 21, 41, 57, 92, 109])
def test_gaps_in_the_candles_and_symbols_without_trades_also_take_the_short_path(seed, execution):
    """Eksik ya da 0 en düşük / en yüksek, açılışsız gün, boş kapanış, hiç işlem yok: kuralın içinde."""
    prices, close, positions, cost, options = symbol(seed)
    args = (prices, close, positions, cost, {**options, "execution": execution}, None)
    assert table_steps(lambda: batch_api._trade_measures(*args)) == table_steps(lambda: rest(*args))


INSIDE = ["tam sayi pozisyon", "mantiksal pozisyon", "float32 pozisyon", "kesirli pozisyon", "sonsuz pozisyon", "fazla sutun",
          "saat dilimli", "saniye birimli", "saatli gunler", "adsiz dizin", "ayni gunler ayri nesne", "pozisyon baska birimde",
          "sonsuz fiyat", "sifir kapanis", "eksi en dusuk", "tumu bos en dusuk", "tumu sifir en yuksek", "tek gun alimda",
          "iki gun, son gun alim", "maliyet baska gunlerde"]
OUTSIDE = ["bos pozisyon", "nesne pozisyon", "maskeli pozisyon", "tam sayi fiyat", "float32 fiyat", "float32 en dusuk",
           "nesne en yuksek", "maskeli en dusuk", "maskeli kapanis", "sirasiz gun", "ters sira", "alt sinif tablo",
           "alt sinif pozisyon", "tarihsiz gun", "son gun tarihsiz, son gun satim"]


@pytest.mark.parametrize("name", INSIDE)
def test_symbols_inside_the_rule_take_the_short_path(name):
    prices, close, positions, cost, options = odd_symbols()[name]
    args = (prices, close, positions, cost, {**options, "execution": "close"}, None)
    assert quiet(batch_api._trade_measures, *args)[0] == "sonuc"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert table_steps(lambda: batch_api._trade_measures(*args)) == table_steps(lambda: rest(*args))


@pytest.mark.parametrize("name", OUTSIDE)
def test_symbols_outside_the_rule_still_go_through_the_trade_table(name):
    prices, close, positions, cost, options = odd_symbols()[name]
    args = (prices, close, positions, cost, {**options, "execution": "close"}, None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        steps = table_steps(lambda: outcome(batch_api._trade_measures, *args))
    assert steps["assign"] == 1 and steps["to_datetime"] == 2, steps


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("name", ["acilis yok", "nesne acilis", "float32 acilis", "ilk gun tarihsiz", "ilk gun tarihsiz, ilk gun alim"])
def test_the_open_column_and_a_missing_first_date_do_not_need_the_trade_table(name, execution):
    """Açılış sütunu iki yolda da aynı işlevden geçer (yoksa aynı hata); tarihsiz ilk günü tablo yolu da sırasıyla bulur."""
    prices, close, positions, cost, options = odd_symbols()[name]
    args = (prices, close, positions, cost, {**options, "execution": execution}, None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        steps = table_steps(lambda: outcome(batch_api._trade_measures, *args))
    assert steps["assign"] == 0 and steps["to_datetime"] == 0, steps
    assert same_outcome(quiet(batch_api._trade_measures, *args), quiet(reference_trade_measures, *args))


# ---------- 3. Tablosuz parçalar ----------

def table_columns(prices, positions, execution) -> tuple:
    table = reference_add_excursions(reference_trade_list(prices, positions, execution), prices, positions, execution)
    return table["en_kotu"].to_numpy(dtype=float), table["en_iyi"].to_numpy(dtype=float)


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", range(0, 200, 2))
def test_excursion_values_equal_the_columns_of_the_trade_table(seed, execution):
    prices, _, positions, _, _ = symbol(seed)
    new, old = quiet(workshop.excursion_values, prices, positions, execution), quiet(table_columns, prices, positions, execution)
    assert old[0] == "sonuc" and same_outcome(new, old, pair_key), (new, old)


@pytest.mark.parametrize("name,execution", ODD)
def test_excursion_values_of_odd_symbols_equal_the_table_or_give_the_same_error(name, execution):
    prices, _, positions, _, _ = odd_symbols()[name]
    new, old = quiet(workshop.excursion_values, prices, positions, execution), quiet(table_columns, prices, positions, execution)
    assert same_outcome(new, old, pair_key), (new, old)


def test_excursion_values_are_new_arrays_that_the_caller_may_change():
    prices, _, positions, _, _ = symbol(439)
    worst, best = workshop.excursion_values(prices, positions)
    expected = pair_key(table_columns(prices, positions, "close"))
    worst[:], best[:] = 9.0, 9.0
    assert pair_key(workshop.excursion_values(prices, positions)) == expected


def summary_table(net, worst, best) -> dict:
    """Eski yol: iki sütunlu tabloya net getiri eklenir (sayılar tutmuyorsa pandas reddeder), özet tablodan çıkar."""
    table = pd.DataFrame({"en_kotu": worst, "en_iyi": best})
    table["net_getiri"] = net
    return reference_trade_summary(table)


def summary_inputs() -> dict[str, tuple]:
    rng = np.random.default_rng(5)
    cases = {}
    for count in (0, 1, 2, 7, 40, 300):
        net, worst, best = rng.normal(0, 0.03, count), -np.abs(rng.normal(0, 0.05, count)), np.abs(rng.normal(0, 0.05, count))
        cases[f"{count} islem"] = (net, worst, best)
        if count >= 2:
            holes = worst.copy()
            holes[::2] = np.nan
            cases[f"{count} islem, bos olculer"] = (net, holes, best * np.nan)
            cases[f"{count} islem, hep kazanc"] = (np.abs(net), worst, best)
            cases[f"{count} islem, hep kayip"] = (-np.abs(net), worst, best)
            cases[f"{count} islem, sayi tutmuyor"] = (net[:-1], worst, best)
            cases[f"{count} islem, fazla getiri"] = (np.append(net, 0.01), worst, best)
    cases["getiri var, olcu yok"] = (np.array([0.01]), np.empty(0), np.empty(0))
    cases["sonsuz olcu"] = (np.array([0.01, -0.02]), np.array([-np.inf, -0.1]), np.array([np.inf, 0.2]))
    return cases


@pytest.mark.parametrize("name", list(summary_inputs()))
def test_measure_summary_equals_the_summary_of_the_trade_table_or_gives_the_same_error(name):
    net, worst, best = summary_inputs()[name]
    new, old = quiet(trade_measures.measure_summary, net, worst, best), quiet(summary_table, net, worst, best)
    assert same_outcome(new, old), (new, old)
    assert (old[0] == "hata") == ("tutmuyor" in name or "fazla" in name), old  # boş tabloya pandas satır ekler: hata yok
    if name == "getiri var, olcu yok":
        assert old[1]["avg_worst"] != old[1]["avg_worst"] and new[1]["avg_worst"] != new[1]["avg_worst"]  # boş ölçü (NaN)


@pytest.mark.parametrize("name", [name for name in summary_inputs() if "tutmuyor" not in name and "fazla" not in name
                                  and "olcu yok" not in name])
def test_trade_summary_of_a_table_is_unchanged(name):
    net, worst, best = summary_inputs()[name]
    table = pd.DataFrame({"en_kotu": worst, "en_iyi": best, "net_getiri": net})
    assert exact(trade_summary(table)) == exact(reference_trade_summary(table))


def test_measure_summary_builds_no_table_when_the_counts_fit():
    net, worst, best = summary_inputs()["40 islem"]
    steps = table_steps(lambda: trade_measures.measure_summary(net, worst, best))
    assert steps["__init__"] == 0 and steps["__setitem__"] == 0, steps


# ---------- 4. İşlem listesi ve en kötü / en iyi nokta: tablo aynı ----------

@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", range(0, 200, 2))
def test_random_trade_lists_and_their_excursions_are_bit_identical(seed, execution):
    prices, _, positions, _, _ = symbol(seed)
    old_list = reference_trade_list(prices, positions, execution)
    assert table_key(trade_list(prices, positions, execution)) == table_key(old_list)
    new = quiet(add_excursions, old_list, prices, positions, execution)
    old = quiet(reference_add_excursions, old_list, prices, positions, execution)
    assert old[0] == "sonuc" and same_outcome(new, old, table_key), (new, old)


def listed(make_list, make_excursions, prices, positions, execution) -> pd.DataFrame:
    return make_excursions(make_list(prices, positions, execution), prices, positions, execution)


@pytest.mark.parametrize("name,execution", ODD)
def test_odd_symbols_give_the_same_trade_table_or_the_same_error(name, execution):
    prices, _, positions, _, _ = odd_symbols()[name]
    new = quiet(listed, trade_list, add_excursions, prices, positions, execution)
    old = quiet(listed, reference_trade_list, reference_add_excursions, prices, positions, execution)
    assert same_outcome(new, old, table_key), (new, old)


def stepped_trades(make_list, make_excursions, seed: int, timing: str) -> pd.DataFrame:
    """Yarım günlük adımlardan işlem tablosu (tek testin `zaman=` yolu): adımlar 00:00 açılış, 12:00 kapanış."""
    prices, _, positions, _, _ = symbol(seed)
    steps, held_steps, _ = half_days(prices, np.sign(positions), timing)
    return make_excursions(make_list(steps, held_steps), prices, held_steps, "steps")


@pytest.mark.parametrize("timing", ["gun_ici", "gecelik", "acilis"])
@pytest.mark.parametrize("seed", [seed for seed in range(120) if seed % 17 != 7][:60])
def test_trade_tables_of_half_day_steps_are_bit_identical(seed, timing):
    new = quiet(stepped_trades, trade_list, add_excursions, seed, timing)
    old = quiet(stepped_trades, reference_trade_list, reference_add_excursions, seed, timing)
    assert old[0] == "sonuc" and same_outcome(new, old, table_key), (new, old)


def test_trade_tables_of_half_day_steps_cover_entries_and_exits_at_the_open_and_at_the_close():
    seen: Counter = Counter()
    for seed in [seed for seed in range(120) if seed % 17 != 7][:60]:
        for timing in ("gun_ici", "gecelik", "acilis"):
            table = stepped_trades(reference_trade_list, reference_add_excursions, seed, timing)
            entry, leave = pd.to_datetime(table["giris_tarihi"]), pd.to_datetime(table["cikis_tarihi"])
            seen["acilista giris"] += int((entry.dt.hour == 0).sum())
            seen["kapanista giris"] += int((entry.dt.hour == 12).sum())
            seen["acilista cikis"] += int((leave.dt.hour == 0).sum())
            seen["kapanista cikis"] += int((leave.dt.hour == 12).sum())
            seen["acik kalan"] += int(leave.isna().sum())
    assert min(seen.values()) >= 30 and len(seen) == 5, seen


# ---------- 5. Girdiler değişmez ----------

@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("name", [None, "bos pozisyon", "tam sayi pozisyon", "saat dilimli", "sirasiz gun", "tekrarli gun"])
def test_trade_measures_leave_their_inputs_untouched(name, execution):
    prices, close, positions, cost, options = symbol(439) if name is None else odd_symbols()[name]
    options = {**options, "execution": execution}
    before = (prices.copy(deep=True), close.copy(deep=True), positions.copy(deep=True), dict(options),
              options["open_prices"].copy(deep=True))
    quiet(batch_api._trade_measures, prices, close, positions, cost, options, None)
    assert table_key(prices) == table_key(before[0]) and column_key(close) == column_key(before[1])
    assert column_key(positions) == column_key(before[2]) and column_key(positions.index) == column_key(before[2].index)
    assert list(options) == list(before[3]) and all(options[key] is before[3][key] for key in options)
    assert column_key(options["open_prices"]) == column_key(before[4])


# ---------- 6. Sembol satırı, toplu test, tek test ----------

def use_old_code(monkeypatch) -> Counter:
    """Uygulamanın bütün yolları eski işlevleri kullansın (ad, onu alan her modülde değişir); çağrıları sayar."""
    calls: Counter = Counter()

    def counting(name, function):
        def run(*args, **kwargs):
            calls[name] += 1
            return function(*args, **kwargs)
        return run

    olds = {"next_open_fill": (workshop.next_open_fill, counting("next_open_fill", reference_next_open_fill)),
            "trade_list": (workshop.trade_list, counting("trade_list", reference_trade_list)),
            "add_excursions": (workshop.add_excursions, counting("add_excursions", reference_add_excursions)),
            "trade_summary": (trade_measures.trade_summary, counting("trade_summary", reference_trade_summary)),
            "_trade_measures": (batch_api._trade_measures, counting("_trade_measures", reference_trade_measures))}
    for module_name, module in list(sys.modules.items()):
        if module_name.startswith("vela."):
            for name, (current, old) in olds.items():
                if getattr(module, name, None) is current:
                    monkeypatch.setattr(module, name, old)
    return calls


def test_the_switch_to_the_old_code_reaches_every_module(monkeypatch):
    current = (next_open_fill, trade_list, add_excursions, trade_summary, batch_api._trade_measures)
    use_old_code(monkeypatch)
    holders = [name for name, module in sys.modules.items() if name.startswith("vela.")
               and any(getattr(module, function.__name__, None) is function for function in current)]
    assert holders == [], holders


def row_of(case: tuple, execution: str) -> dict:
    prices, close, positions, cost, options = case
    run_options = {"execution": execution, "borrow_bps": options["borrow_bps"], "open_prices": options["open_prices"]}
    return batch_api.symbol_row("GARAN.IS", close, positions, cost, run_options, prices=prices)


@pytest.mark.parametrize("execution", EXECUTIONS)
@pytest.mark.parametrize("seed", [3, 6, 13, 25, 33, 43, 51, 60, 69, 78, 88, 96])
def test_symbol_row_equals_the_one_with_the_old_code(monkeypatch, seed, execution):
    new = quiet(row_of, symbol(seed), execution)
    calls = use_old_code(monkeypatch)
    old = quiet(row_of, symbol(seed), execution)
    assert old[0] == "sonuc" and same_outcome(new, old) and calls["_trade_measures"] == 1, (new, old)
    assert set(old[1]) >= {"profit_factor", "hit_rate", "avg_worst", "avg_best"}


@pytest.mark.parametrize("body", [{}, {"assumptions": {"execution": "next_open", "cash": "none"}}, {"cross": True},
                                  {"assumptions": {"currency": "USD"}}, {"risk": {"stop_pct": 8}}])
def test_batch_answer_equals_the_one_with_the_old_code(monkeypatch, index_client, body):  # noqa: F811
    new = batch(index_client, **body)
    calls = use_old_code(monkeypatch)
    old = batch(index_client, **body)
    assert exact(new) == exact(old) and calls["_trade_measures"] >= len(new["rows"]) >= 2
    assert all(row["avg_worst"] is not None and row["avg_best"] is not None for row in new["rows"] if row["trades"])
    assert any(row["profit_factor"] is not None for row in new["rows"])


def test_batch_answer_with_orders_in_code_equals_the_one_with_the_old_code(monkeypatch, order_client):  # noqa: F811
    new = batch(order_client, code=ORDERS, universe="İkili")
    calls = use_old_code(monkeypatch)
    old = batch(order_client, code=ORDERS, universe="İkili")
    assert exact(new) == exact(old) and calls["_trade_measures"] == len(new["rows"]) == 2
    assert calls["trade_list"] >= 2 and calls["add_excursions"] >= 2  # emirli adımların işlem tablosu


@pytest.fixture
def batch_client(tmp_path, monkeypatch):
    """Toplu test ve tek test çalıştıran uygulama: `tests.test_batch_api`nin kurulumu (üç banka hissesi)."""
    return test_batch_api.make.__wrapped__(tmp_path, monkeypatch)()[0]


def single(client, **body) -> dict:
    answer = client.post("/api/strategy/test", headers=test_batch_api.OWN, json={
        "code": test_batch_api.MA, "symbol": "GARAN.IS", "start": "2016-01-01", "end": "2023-12-29", "cost_bps": 10, **body})
    assert answer.status_code == 200, answer.text[:300]
    return {key: value for key, value in answer.json().items() if key not in ("history_id", "trials", "dsr_trials", "deflated_sharpe")}


@pytest.mark.parametrize("body", [{}, {"assumptions": {"execution": "next_open"}}, {"assumptions": {"currency": "USD"}}])
def test_single_test_shows_the_same_trades_and_measures_as_with_the_old_code(monkeypatch, batch_client, body):
    new = single(batch_client, **body)
    calls = use_old_code(monkeypatch)
    old = single(batch_client, **body)
    assert exact(new) == exact(old) and calls["trade_list"] >= 1 and calls["add_excursions"] >= 1 and calls["trade_summary"] == 1
    assert len(new["trades"]) >= 5 and all("en_kotu" in trade and "en_iyi" in trade for trade in new["trades"])


@pytest.fixture
def session_client(tmp_path, monkeypatch):
    """Açılışla işlem yapan stratejileri ölçen uygulama: `tests.test_sessions_api`nin kurulumu."""
    return test_sessions_api.client.__wrapped__(tmp_path, monkeypatch)


@pytest.mark.parametrize("code", [test_sessions_api.GAP, NIGHT, OPEN])
def test_single_test_in_half_day_steps_shows_the_same_trades_as_with_the_old_code(monkeypatch, session_client, code):
    new = test_sessions_api.single(session_client, code=code).json()
    calls = use_old_code(monkeypatch)
    old = test_sessions_api.single(session_client, code=code).json()
    drop = ("history_id", "trials", "dsr_trials", "deflated_sharpe")
    assert exact({k: v for k, v in new.items() if k not in drop}) == exact({k: v for k, v in old.items() if k not in drop})
    assert calls["trade_list"] >= 1 and calls["add_excursions"] >= 1 and len(new["trades"]) >= 5


def test_batch_rows_run_the_trade_measures_once_per_symbol_without_a_trade_table(monkeypatch, index_client):  # noqa: F811
    """Uçtan uca: toplu testin sembol satırları işlem tablosu kurmaz (işlem listesi yalnız tek testte gösterilir)."""
    calls: Counter = Counter()
    for name in ("trade_list", "add_excursions"):
        real = getattr(workshop, name)

        def counting(*args, _real=real, _name=name, **kwargs):
            calls[_name] += 1
            return _real(*args, **kwargs)

        for module_name, module in list(sys.modules.items()):
            if module_name.startswith("vela.") and getattr(module, name, None) is real:
                monkeypatch.setattr(module, name, counting)
    answer = batch(index_client)
    assert len(answer["rows"]) >= 2 and any(row["trades"] for row in answer["rows"]) and calls == {}, calls


# ---------- 7. Ertesi gün açılışında işlemin fiyatları ----------

def series_key(series) -> tuple:
    return (type(series).__name__, series.name, column_key(series), type(series.index).__name__, series.index.name,
            column_key(series.index))


def series_steps(run) -> Counter:
    """`run` çalışırken kaç seri adımı (süzme, doldurma, kaydırma) çalıştı."""
    seen: Counter = Counter()
    with pytest.MonkeyPatch.context() as patch:
        for name in ("where", "fillna", "shift"):
            real = getattr(pd.Series, name)

            def counting(self, *args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(self, *args, **kwargs)

            patch.setattr(pd.Series, name, counting)
        run()
    return seen


def fills(seed: int) -> tuple[pd.Series, pd.Series]:
    """Ölçülen açılışlar ve kapanışlar (eksik ve 0 açılışlı, boş kapanışlı semboller dahil)."""
    prices, close, _, _, options = symbol(seed)
    return options["open_prices"], close


@pytest.mark.parametrize("seed", range(200))
def test_random_next_open_fills_are_bit_identical(seed):
    opens, close = fills(seed)
    new, old = quiet(next_open_fill, opens, close), quiet(reference_next_open_fill, opens, close)
    assert old[0] == "sonuc" and same_outcome(new, old, series_key), (new, old)
    prices = symbol(seed)[0]  # işlem listesinin kullandığı yerel sütunlar
    assert series_key(next_open_fill(prices["open"], prices["close"])) == series_key(
        reference_next_open_fill(prices["open"], prices["close"]))


def test_random_fills_cover_missing_opens_at_the_start_in_the_middle_and_on_the_last_day():
    seen: Counter = Counter()
    for seed in range(200):
        opens, close = fills(seed)
        missing = ~(opens > 0).to_numpy()
        seen["eksik acilis"] += bool(missing.any())
        seen["ilk gun eksik"] += bool(missing[0])
        seen["son gun eksik"] += bool(missing[-1])
        seen["art arda eksik"] += bool((missing[1:] & missing[:-1]).any())
        seen["sifir acilis"] += bool((opens == 0).any())
        seen["bos kapanis"] += bool(close.isna().any())
        seen["tek gun"] += len(opens) == 1
        seen["bos sonuc"] += bool(reference_next_open_fill(opens, close).isna().any())
    assert min(seen[name] for name in ("eksik acilis", "ilk gun eksik", "son gun eksik", "art arda eksik", "sifir acilis",
                                       "bos kapanis", "tek gun", "bos sonuc")) >= 3, seen


def odd_fills() -> dict[str, tuple]:
    opens, close = fills(52)  # 400 gün, eksik ve 0 açılışlar
    index = opens.index
    n = len(opens)
    repeated = index.to_numpy().copy()
    repeated[100] = repeated[99]
    twice = pd.DatetimeIndex(repeated, name="date")
    order = np.random.default_rng(9).permutation(n)
    return {
        "tam sayi acilis": (opens.fillna(0).round().astype("int64"), close),
        "tam sayi kapanis": (opens, close.round().astype("int64")),
        "float32 acilis": (opens.astype("float32"), close),
        "float32 kapanis": (opens, close.astype("float32")),
        "nesne acilis": (opens.astype(object), close),
        "nesne kapanis": (opens, close.astype(object)),
        "maskeli acilis": (opens.astype("Float64"), close),
        "maskeli kapanis": (opens, close.astype("Float64")),
        "bos seriler": (opens.iloc[:0], close.iloc[:0]),
        "tek gun": (opens.iloc[:1], close.iloc[:1]),
        "tek gun, acilis yok": (opens.iloc[:1] * np.nan, close.iloc[:1]),
        "iki gun": (opens.iloc[:2], close.iloc[:2]),
        "kapanis baska gunlerde": (opens, close.set_axis(index + pd.Timedelta(days=1))),
        "kapanis daha kisa": (opens, close.iloc[:-5]),
        "kapanis daha uzun": (opens.iloc[:-5], close),
        "kapanis baska sirada": (opens, close.iloc[order]),
        "ikisi de karisik sirada": (opens.iloc[order], close.iloc[order]),
        "ters sira": (opens.iloc[::-1], close.iloc[::-1]),
        "tekrarli gun, ayni dizin": (opens.set_axis(twice), close.set_axis(twice)),
        "tekrarli gun, ayri dizin": (opens.set_axis(twice), close.set_axis(twice.copy())),
        "tekrarli gun, adi baska dizin": (opens.set_axis(twice), close.set_axis(twice.rename("gun"))),
        "ayni gunler ayri dizin": (opens, close.set_axis(index.copy())),
        "ayni gunler, adi baska dizin": (opens, close.set_axis(index.rename("gun"))),
        "ayni gunler, baska birim": (opens, close.set_axis(index.as_unit("s"))),
        "saat dilimli": (opens.set_axis(index.tz_localize("UTC")), close.set_axis(index.tz_localize("UTC"))),
        "yalniz biri saat dilimli": (opens.set_axis(index.tz_localize("UTC")), close),
        "sayi dizinli": (opens.reset_index(drop=True), close.reset_index(drop=True)),
        "adlari baska": (opens.rename("acilis"), close.rename("kapanis")),
        "adsiz": (opens.rename(None), close.rename(None)),
        "alt sinif acilis": (TaggedSeries(opens), close),
        "alt sinif kapanis": (opens, TaggedSeries(close)),
        "liste acilis": (opens.tolist(), close),
        "dizi kapanis": (opens, close.to_numpy()),
        "sayi kapanis": (opens, 5.0),
        "tablo kapanis": (opens, close.to_frame()),
        "tumu bos acilis": (opens * np.nan, close),
        "tumu sifir acilis": (opens * 0.0, close),
        "eksi acilis": (-opens, close),
        "sonsuz acilis": (opens.where(np.arange(n) % 50 != 3, np.inf), close),
        "eksi sonsuz acilis": (opens.where(np.arange(n) % 50 != 3, -np.inf), close),
        "bos kapanis": (opens, close.where(np.arange(n) % 9 != 4)),
        "tumu bos kapanis": (opens, close * np.nan),
        "son gun bos kapanis": (opens, close.where(np.arange(n) != n - 1)),
    }


@pytest.mark.parametrize("name", list(odd_fills()))
def test_odd_series_give_the_same_next_open_fill_or_the_same_error(name):
    opens, close = odd_fills()[name]
    new, old = quiet(next_open_fill, opens, close), quiet(reference_next_open_fill, opens, close)
    assert same_outcome(new, old, series_key), (new, old)


@pytest.mark.parametrize("name", list(odd_fills()))
def test_odd_series_raise_the_same_next_open_fill_warnings(name):
    opens, close = odd_fills()[name]
    assert warnings_of(next_open_fill, opens, close) == warnings_of(reference_next_open_fill, opens, close)


def test_odd_fills_cover_results_and_errors():
    kinds = Counter(quiet(reference_next_open_fill, *case)[0] for case in odd_fills().values())
    assert kinds["sonuc"] >= 25 and kinds["hata"] >= 4, kinds


@pytest.mark.parametrize("seed", [0, 2, 7, 12, 24, 47, 57, 100, 143, 199])
def test_clean_series_get_their_next_open_fill_without_a_series_step(seed):
    opens, close = fills(seed)
    assert series_steps(lambda: next_open_fill(opens, close)) == {}
    prices = symbol(seed)[0]
    assert series_steps(lambda: next_open_fill(prices["open"], prices["close"])) == {}


FILLS_INSIDE = ["tek gun", "tek gun, acilis yok", "iki gun", "tekrarli gun, ayni dizin", "tekrarli gun, ayri dizin",
                "tekrarli gun, adi baska dizin", "ayni gunler ayri dizin", "ayni gunler, adi baska dizin",
                "ayni gunler, baska birim", "ters sira", "ikisi de karisik sirada",
                "saat dilimli", "sayi dizinli", "adlari baska", "adsiz", "tumu bos acilis", "tumu sifir acilis", "eksi acilis",
                "sonsuz acilis", "eksi sonsuz acilis", "bos kapanis", "tumu bos kapanis", "son gun bos kapanis"]
FILLS_OUTSIDE = ["tam sayi acilis", "tam sayi kapanis", "float32 acilis", "float32 kapanis", "maskeli acilis", "maskeli kapanis",
                 "bos seriler", "kapanis baska gunlerde", "kapanis baska sirada", "alt sinif acilis", "alt sinif kapanis"]


@pytest.mark.parametrize("name", FILLS_INSIDE)
def test_series_inside_the_rule_take_the_short_path(name):
    opens, close = odd_fills()[name]
    assert series_steps(lambda: next_open_fill(opens, close)) == {}


@pytest.mark.parametrize("name", FILLS_OUTSIDE)
def test_series_outside_the_rule_still_take_the_old_steps(name):
    opens, close = odd_fills()[name]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        steps = series_steps(lambda: next_open_fill(opens, close))
    assert steps["where"] == 1 and steps["shift"] == 2 and steps["fillna"] >= 3, steps  # pandas bir doldurmayı içeride de çağırır


@pytest.mark.parametrize("name", [None, "tekrarli gun, ayni dizin", "float32 acilis", "kapanis baska sirada"])
def test_next_open_fill_leaves_its_inputs_untouched_and_hands_out_a_new_series(name):
    opens, close = fills(52) if name is None else odd_fills()[name]
    before = (opens.copy(deep=True), close.copy(deep=True))
    filled = next_open_fill(opens, close)
    expected = series_key(reference_next_open_fill(*before))
    filled.iloc[:] = -1.0
    assert series_key(opens) == series_key(before[0]) and series_key(close) == series_key(before[1])
    assert series_key(next_open_fill(opens, close)) == expected
