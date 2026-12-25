"""Atölye (Workshop) fonksiyonları: işlem listesi (G-070) ve işlem içindeki en kötü / en iyi nokta (G-1420)."""

import numpy as np
import pandas as pd

COLUMNS = ["giris_tarihi", "giris_fiyati", "cikis_tarihi", "cikis_fiyati", "yon", "getiri", "gun"]


def next_open_fill(opens: pd.Series, close: pd.Series) -> pd.Series:
    """Ertesi gün açılışında işlemde her günün sinyalinin gördüğü fiyat; son gün kapanış. Açılışı olmayan günde
    motordaki gibi önceki kapanış."""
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
    """
    if positions.empty:
        return pd.DataFrame(columns=COLUMNS)

    # Gün gün döngü yok (G-240): yön (işaret) değişen günler işlemin açıldığı ve kapandığı günlerdir.
    sign = np.sign(positions.fillna(0.0).to_numpy(dtype=float))
    previous = np.concatenate([[0.0], sign[:-1]])
    changed = sign != previous
    entries = np.flatnonzero(changed & (sign != 0))
    exits = np.flatnonzero(changed & (previous != 0))
    if not len(entries):
        return pd.DataFrame(columns=COLUMNS)

    close = prices["close"].to_numpy(dtype=float)
    last = len(sign) - 1
    closed = len(exits)  # açık kalan en fazla bir işlem vardır ve sondadır
    ends = np.concatenate([exits, np.full(len(entries) - closed, last)])
    fill, bought, sold = close, entries, ends
    if execution == "next_open":
        fill = next_open_fill(prices["open"], prices["close"]).to_numpy(dtype=float)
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
    lowest = np.fmin(np.fmin(price, end), _between(np.fmin, low, first, last))
    highest = np.fmax(np.fmax(price, end), _between(np.fmax, high, first, last))
    long = trades["yon"].to_numpy() == "uzun"
    down, up = lowest / price - 1.0, highest / price - 1.0
    return trades.assign(en_kotu=np.where(long, down, -up) + 0.0, en_iyi=np.where(long, up, -down) + 0.0)


def _between(pick: np.ufunc, values: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Her işlemin `first`…`last` günlerindeki (iki uç dahil) en küçük / en büyük değer; günü olmayan işlemde NaN."""
    out = np.full(len(first), np.nan)
    inside = first <= last
    if inside.any():
        edges = np.column_stack([first[inside], last[inside] + 1]).ravel()
        out[inside] = pick.reduceat(np.append(values, np.nan), edges)[::2]
    return out
