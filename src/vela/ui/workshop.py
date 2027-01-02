"""Atölye (Workshop) fonksiyonları: işlem listesi (G-070) ve işlem içindeki en kötü / en iyi nokta (G-1420)."""

from typing import NamedTuple

import numpy as np
import pandas as pd

COLUMNS = ["giris_tarihi", "giris_fiyati", "cikis_tarihi", "cikis_fiyati", "yon", "getiri", "gun"]


def next_open_fill(opens: pd.Series, close: pd.Series) -> pd.Series:
    """Ertesi gün açılışında işlemde her günün sinyalinin gördüğü fiyat; son gün kapanış. Açılışı olmayan günde
    motordaki gibi önceki kapanış."""
    if (type(opens) is pd.Series and type(close) is pd.Series and opens.dtype == np.float64 and close.dtype == np.float64
            and len(opens) and opens.index.equals(close.index)):
        # G-1299: aynı günlerdeki iki düz seride aynı adımlar dizilerle (altı seri adımı yerine; 25 yıllık veride
        # 0,4 ms yerine 0,05 ms). Kurala uymayan seriler aşağıdaki adımlardan geçer (günlere göre hizalama, tür çevirme).
        price, later = opens.to_numpy(), close.to_numpy()
        fill = np.where(price > 0, price, np.nan)
        fill = np.where(np.isnan(fill), np.concatenate([[np.nan], later[:-1]]), fill)
        fill = np.where(np.isnan(fill), later, fill)
        ahead = np.concatenate([fill[1:], [np.nan]])
        return pd.Series(np.where(np.isnan(ahead), later, ahead), index=opens.index, name=opens.name)
    return opens.where(opens > 0).fillna(close.shift(1)).fillna(close).shift(-1).fillna(close)


def trade_list(prices: pd.DataFrame, positions: pd.Series, execution: str = "close") -> pd.DataFrame:
    """Pozisyon serisinden işlem listesi üretir.

    Her işlem bir satırdır. Sütunlar: giris_tarihi, giris_fiyati, cikis_tarihi,
    cikis_fiyati, yon (uzun/kisa), getiri, gun.

    İşlem, pozisyonun 0'dan çıktığı günün kapanışında açılır; 0'a döndüğü
    ya da yön değiştirdiği günün kapanışında kapanır. Sonda açık kalan işlemin
    çıkışı boştur; getiri ve gün sayısı son kapanışa göredir.

    `execution="next_open"` (G-1065): tarih ve fiyat, motorun işlemi yaptığı ertesi günün açılışıdır. Son günün
    sinyali henüz işlem görmemiştir: giriş son kapanışla ve 0 getiriyle yazılır, çıkışta işlem açık kalır.
    `prices`'ta `fx` sütunu varsa (`measured_bars`) açığa satış yerel getirisi × kurdur (G-2279).
    """
    if positions.empty:
        return pd.DataFrame(columns=COLUMNS)
    found = _trades(np.sign(positions.fillna(0.0).to_numpy(dtype=float)), prices, execution)
    if found is None:
        return pd.DataFrame(columns=COLUMNS)
    entry_price = found.fill[found.entries]
    ratio = found.fill[found.ends] / entry_price
    fx = np.ones(len(prices)) if "fx" not in prices else filled_fx(prices["fx"], execution).to_numpy(dtype=float)
    exit_dates = positions.index[found.sold].to_series(index=range(len(found.ends)))
    exit_price = found.fill[found.ends].copy()
    exit_dates.iloc[found.closed:] = pd.NaT
    exit_price[found.closed:] = np.nan
    return pd.DataFrame({
        "giris_tarihi": positions.index[found.bought],
        "giris_fiyati": entry_price,
        "cikis_tarihi": exit_dates.to_numpy(),
        "cikis_fiyati": exit_price,
        "yon": np.where(found.long, "uzun", "kisa"),
        "getiri": np.where(found.long, ratio - 1.0, _short_return(ratio, fx[found.ends] / fx[found.entries])),
        "gun": found.sold - found.bought,
    }, columns=COLUMNS)


def filled_fx(fx: pd.Series, execution: str = "close") -> pd.Series:
    """İşlem fiyatlarının (`next_open_fill`) kuru: ertesi açılışta işlemde ertesi günün kuru."""
    return fx.shift(-1).fillna(fx) if execution == "next_open" else fx


def filled_cash(cash: pd.Series | None, execution: str = "close") -> pd.Series | None:
    """Boştaki paranın getirisi işlem fiyatlarının aralıklarında: ertesi açılışta işlemde iki açılış arası sonraki gecenin faizidir;
    son açılıştan kapanışa faiz yoktur."""
    return cash.shift(-1, fill_value=0.0) if execution == "next_open" and cash is not None else cash


def _short_return(ratio, moved):
    """Açığa satışın getirisi ölçüm parasında: (1 + yerel getiri) × kur − 1. `ratio`: ölçüm parasındaki fiyat oranı, `moved`: kurun oranı
    (1 ise düz 1 − oran)."""
    return (1.0 - ratio) + 2.0 * (moved - 1.0)


class _Trades(NamedTuple):
    """Pozisyon işaretlerinden işlemler, gün sıra numaralarıyla (`trade_list` ve `excursion_values` ortak kullanır)."""
    entries: np.ndarray  # işlemi açan sinyalin günü
    ends: np.ndarray  # kapatan sinyalin günü; açık kalan işlemde son gün
    bought: np.ndarray  # işlemin yapıldığı gün (ertesi açılışta bir gün sonra)
    sold: np.ndarray
    closed: int  # kapanmış işlem sayısı: açık kalan en fazla bir işlem vardır ve sondadır
    fill: np.ndarray  # her günün sinyalinin gördüğü işlem fiyatı
    long: np.ndarray


def _trades(sign: np.ndarray, prices: pd.DataFrame, execution: str) -> _Trades | None:
    """Gün gün döngü yok (G-240): yön (işaret) değişen günler işlemin açıldığı ve kapandığı günlerdir. İşlem yoksa None."""
    previous = np.concatenate([[0.0], sign[:-1]])
    changed = sign != previous
    entries = np.flatnonzero(changed & (sign != 0))
    exits = np.flatnonzero(changed & (previous != 0))
    if not len(entries):
        return None
    last = len(sign) - 1
    closed = len(exits)
    ends = np.concatenate([exits, np.full(len(entries) - closed, last)])
    fill, bought, sold = prices["close"].to_numpy(dtype=float), entries, ends
    if execution == "next_open":
        fill = next_open_fill(prices["open"], prices["close"]).to_numpy(dtype=float)
        closed = int(np.count_nonzero(exits < last))
        bought, sold = np.minimum(entries + 1, last), np.minimum(ends + 1, last)
    return _Trades(entries, ends, bought, sold, closed, fill, sign[entries] > 0)


def _untraded(sign: np.ndarray) -> bool:
    """Ertesi gün açılışında işlemde son günün sinyali henüz işlem görmedi mi (son gün açılan işlem)."""
    return bool(sign[-1] != 0 and (len(sign) == 1 or sign[-1] != sign[-2]))


def add_excursions(trades: pd.DataFrame, prices: pd.DataFrame, positions: pd.Series, execution: str = "close") -> pd.DataFrame:
    """İşlem listesine işlem içindeki en kötü ve en iyi noktayı ekler (G-1420; MAE / MFE): `en_kotu` (≤ 0), `en_iyi` (≥ 0).

    İkisi de giriş fiyatına oranla, işlemin yönünde ve maliyetsiz getiridir (`getiri` gibi). Pozisyonun bütün gün
    taşındığı günlerin en düşüğü ve en yükseği ile çıkış fiyatına bakılır: kapanışta girilen gün sayılmaz, açılışta
    çıkılan gün sayılmaz. Eksik ya da 0 en düşük / en yüksek atlanır.
    `execution`: `trade_list`'e verilen değer; "steps": `trades` yarım günlük adımlardandır (`sessions.half_days`,
    00:00 açılış, 12:00 kapanış) ya da emirlerin adımlarından (`engine.orders`), `prices` günlük kalır; gün içinde girilen
    ve çıkılan gün burada sayılmaz (`web.order_measure` bilinen kısmını ekler).
    """
    entry_open = np.full(len(trades), execution == "next_open")
    exit_open = entry_open.copy()
    if execution == "next_open" and len(trades):  # son günün sinyali henüz işlem görmedi: sayılacak günü yok
        entry_open[-1] = not _untraded(np.sign(positions.to_numpy(dtype=float)))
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
    long = trades["yon"].to_numpy() == "uzun"
    worst, best = _extremes(price, end, long, first, last, low, high)
    if "fx" in prices:
        _short_extremes(worst, best, price, end, ~long, first, last, low, high, prices["fx"].to_numpy(dtype=float), prices.index.get_indexer(entry),
                        np.where(closed, prices.index.get_indexer(leave), prices.index.get_indexer(entry)))
    return trades.assign(en_kotu=worst, en_iyi=best)


def measured_bars(prices: pd.DataFrame, close: pd.Series, opens: pd.Series | None = None, fx: pd.Series | None = None) -> pd.DataFrame:
    """Yerel mumlar ölçülen kapanışın (`close`) parasında: bütün fiyatlar o mumun kuruyla (G-2259). Aynı paradaysa `prices`.
    `opens`: ertesi açılışta işlemde motorun kullandığı açılışlar (eksik açılış o günün kuruyla önceki kapanıştır).
    `fx`: açığa satışın teminatı da yerel paradaysa kur (`measured` seçeneklerinden, G-2279); `fx` sütununa yazılır."""
    if close.equals(prices["close"]):
        return prices
    rate = close / prices["close"]
    bars = prices.assign(**{name: prices[name] * rate for name in ("open", "high", "low")}, close=close)
    bars = bars if opens is None else bars.assign(open=opens)
    return bars if fx is None else bars.assign(fx=fx)


def with_local_prices(trades: pd.DataFrame, local: pd.DataFrame, positions: pd.Series, execution: str = "close") -> pd.DataFrame:
    """Ölçüm parasındaki işlem listesi; giriş ve çıkış fiyatları grafikteki gibi yerel (`local`) kalır (G-2259)."""
    shown = trade_list(local, positions, execution)
    return trades.assign(giris_fiyati=shown["giris_fiyati"], cikis_fiyati=shown["cikis_fiyati"])


def excursion_values(prices: pd.DataFrame, positions: pd.Series, execution: str = "close") -> tuple[np.ndarray, np.ndarray]:
    """`add_excursions(trade_list(...))`'in `en_kotu` ve `en_iyi` sütunları, işlem tablosu kurmadan (G-1299).

    Toplu testin sembol satırı tabloyu göstermez, yalnız bu iki sütunun ortalamasını kullanır: tabloyu kurmak ve
    tarihleri tablodan geri okuyup günlerin sırasını aramak sembol başına 3 ms sürüyordu. Kısa yolun kuralı
    (`_plain`) dışındaki her girdide tablo kurulur: sonuç ve hata aynı kalır.
    """
    if not _plain(prices, positions, execution):
        table = add_excursions(trade_list(prices, positions, execution), prices, positions, execution)
        return table["en_kotu"].to_numpy(dtype=float), table["en_iyi"].to_numpy(dtype=float)
    sign = np.sign(positions.to_numpy(dtype=float))
    found = _trades(sign, prices, execution)
    if found is None:
        return np.empty(0), np.empty(0)
    count = len(found.entries)
    exit_open = np.full(count, execution == "next_open")
    entry_open = exit_open.copy()
    if execution == "next_open":
        entry_open[-1] = not _untraded(sign)
    closed = np.arange(count) < found.closed
    first = found.bought + ~entry_open  # günler tekrarsız: tablodaki tarihin sırası, günün kendi sıra numarasıdır
    last = np.where(closed, found.sold - exit_open, len(sign) - 1)
    low, high = (np.where(values > 0, values, np.nan) for values in (prices[key].to_numpy() for key in ("low", "high")))
    price = found.fill[found.entries]
    end = np.where(closed, found.fill[found.ends], price)
    worst, best = _extremes(price, end, found.long, first, last, low, high)
    if "fx" in prices:
        _short_extremes(worst, best, price, end, ~found.long, first, last, low, high, prices["fx"].to_numpy(dtype=float), found.bought,
                        np.where(closed, found.sold, found.bought))
    return worst, best


def _plain(prices: pd.DataFrame, positions: pd.Series, execution: str) -> bool:
    """Kısa yolun kuralı: işlem kapanışta ya da ertesi açılışta; kapanış, en düşük ve en yüksek düz float64 sütun;
    pozisyonlar boş değersiz sayı; günler fiyatlarla aynı, artan sırada ve tekrarsız tarihler (tablodaki tarih günün
    sırasını verir). Açılış sütunu iki yolda da aynı işlevden (`next_open_fill`) geçer: kurala girmez."""
    if execution not in ("close", "next_open") or type(prices) is not pd.DataFrame or type(positions) is not pd.Series:
        return False
    days = positions.index
    columns = [prices.get(key) for key in ("close", "low", "high")]
    if not (all(isinstance(column, pd.Series) and column.dtype == np.float64 for column in columns)
            and isinstance(positions.dtype, np.dtype) and positions.dtype.kind in "fiub"
            and isinstance(days, pd.DatetimeIndex) and days.equals(prices.index)):
        return False
    stamps = days.asi8  # tarihsiz gün en küçük değerdir: artan sırada yalnız ilk gün olabilir, orada tablo yolu da aynı günü bulur
    return bool((stamps[1:] > stamps[:-1]).all()) and not np.isnan(positions.to_numpy(dtype=float)).any()


def _extremes(price: np.ndarray, end: np.ndarray, long: np.ndarray, first: np.ndarray, last: np.ndarray,
              low: np.ndarray, high: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(en kötü, en iyi): giriş ve çıkış fiyatı ile `first`…`last` günlerinin en düşüğü / en yükseği, işlemin yönünde."""
    lowest = np.fmin(np.fmin(price, end), _between(np.fmin, low, first, last))
    highest = np.fmax(np.fmax(price, end), _between(np.fmax, high, first, last))
    down, up = lowest / price - 1.0, highest / price - 1.0
    return np.where(long, down, -up) + 0.0, np.where(long, up, -down) + 0.0


def _short_extremes(worst: np.ndarray, best: np.ndarray, price: np.ndarray, end: np.ndarray, short: np.ndarray, first: np.ndarray,
                    last: np.ndarray, low: np.ndarray, high: np.ndarray, fx: np.ndarray, bought: np.ndarray, sold: np.ndarray) -> None:
    """Açığa satışların uçları kurla (G-2279; `_short_return`), `worst` ve `best`'in içine yazılır. Kur da değiştiği için en yüksek
    fiyatın günü en kötü gün olmayabilir: işlemin günleri tek tek çevrilir."""
    for i in np.flatnonzero(short):
        days = slice(first[i], last[i] + 1)
        moved = fx[days] / fx[bought[i]]
        known = np.array([0.0, _short_return(end[i] / price[i], fx[sold[i]] / fx[bought[i]])])
        worst[i] = np.fmin.reduce(np.concatenate((known, _short_return(high[days] / price[i], moved))))
        best[i] = np.fmax.reduce(np.concatenate((known, _short_return(low[days] / price[i], moved))))


def _between(pick: np.ufunc, values: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Her işlemin `first`…`last` günlerindeki (iki uç dahil) en küçük / en büyük değer; günü olmayan işlemde NaN."""
    out = np.full(len(first), np.nan)
    inside = first <= last
    if inside.any():
        edges = np.column_stack([first[inside], last[inside] + 1]).ravel()
        out[inside] = pick.reduceat(np.append(values, np.nan), edges)[::2]
    return out
