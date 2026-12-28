"""Bir hissenin günlük hareketi nereden geldi (G-1612): borsa, ABD faizi, petrol, altın, kur, sektörün kendi payı, şirketin kendi payı.

İki halka vardır, ikisi de o günden önceki `WINDOW` günle ölçülür (günün kendisi ve sonrası hesaba girmez):

1. Nedenler → sektör. Sektör, aynı ülkedeki benzer şirketlerin o günkü ortalamasıdır; ölçülen hissenin kendisi girmez (`peers`).
   Nedenler birlikte oynadığı için pay, nedenlerin her sıralamasının ortalamasıdır (Shapley): sıra sonucu değiştirmez. Nedenlerin
   açıklamadığı kısım `rest`tir.
2. Sektör → hisse. Hissenin sektöre duyarlılığı (`beta`) kadarı sektörden, kalanı (`own`) şirketten sayılır.

Paylar yüzde puandır; toplamları günün hareketidir. `<neden>_known`: o nedenin bağı önceki günlerde şanstan ayrılıyor mu
(|t| > `KNOWN`). Aynı gün oynamak neden olduğunu kanıtlamaz; ekran bunu yazar. Hesap geçmişi açıklar, gelecek için sayı üretmez.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

import numpy as np
import pandas as pd

from vela.data import symbols
from vela.data.heatmap import OTHER, SHARE_CLASSES, sector_group

WINDOW = 250
MIN_DAYS = 200  # pencerede ölçülebilen en az gün
MIN_PEERS = 6  # hissenin kendisi hariç
MIN_FINE = 8  # ülkede bu kadar şirketi olmayan ince sektör ("Lastik") geniş gruba katılır
LATE = 5  # üyelerin fiyatı bu kadar güne dek gecikmiş olabilir
MIN_TRADED = 5  # sektör ortalaması o gün en az bu kadar üyeyle
KNOWN = 2.6
WILD = 3  # olağan oynaklığı üyelerin ortancasının bu katından çok olan üye (iflas etmiş, kuruşluk pay) o gün sektöre girmez
CAUSES = ("market", "rate", "oil", "gold", "currency")
# Bağ ölçülürken tek günlük hareket bunlarla sınırlanır: bir çöküş günü sonraki 250 günün bağını belirlemesin. Günün kendi hareketi
# sınırlanmaz.
JUMP, SECTOR_JUMP = 20.0, 10.0
CAUSE_JUMP = (5.0, 25.0, 12.0, 5.0, 3.0)
RATE, OIL, GOLD = "^TNX", "BZ=F", "GC=F"
COUNTRY = {"NYSE": "us", "NASDAQ": "us", "BIST": "tr", "XETRA": "de", "LSE": "uk", "TSE": "jp"}
MARKET = {"us": "^GSPC", "tr": "XU100.IS", "de": "^GDAXI", "uk": "^FTSE", "jp": "^N225"}
CURRENCY = {"us": "DX-Y.NYB", "tr": "USDTRY=X", "de": "EURUSD=X", "uk": "GBPUSD=X", "jp": "JPY=X"}
# Kendi ülkesinde yeterli benzeri olmayan ince sektör ikisinin ortak sepetiyle ölçülür: 2022–2026'da ince sepet böyle 76 hissenin oynaklığının
# ortalama %39'unu açıkladı, ülkenin geniş grubu %37'sini; bankalarda %50'ye karşı %42.
SHARED = ("de", "uk")
SIBLINGS = (*SHARE_CLASSES, ("UA", "UAA"), ("VOW3.DE", "VOW.DE"))  # aynı şirketin iki pay türü
_SUBSETS = [subset for size in range(len(CAUSES) + 1) for subset in combinations(range(len(CAUSES)), size)]


def _without(symbol: str, members: tuple[str, ...]) -> tuple[str, ...]:
    same = {symbol, *(other for pair in SIBLINGS if symbol in pair for other in pair)}
    return tuple(member for member in members if member not in same)


@dataclass(frozen=True)
class Peers:
    name: str
    members: tuple[str, ...]
    shared: bool  # üyeler iki ülkeden
    stand_ins: tuple[str, ...] = ()  # öbür ülkenin tatilinde sayılan, kendi ülkesinin geniş grubu

    def others(self, symbol: str) -> tuple[str, ...]:
        """Ölçülen hisse ve aynı şirketin öbür payı olmadan."""
        return _without(symbol, self.members)


@dataclass(frozen=True)
class Influence:
    days: pd.DataFrame  # move, sector, own, beta, `CAUSES`, rest, <neden>_known, by_sector
    peers: Peers | None  # None: sektör ölçülemiyor, bütün günler borsayla ölçüldü
    factors: pd.DataFrame  # nedenlerin kendi hareketi (`causes`)


@lru_cache(maxsize=1)
def _stocks() -> pd.DataFrame:
    table = symbols.load_symbols()
    table = table[(table["asset_class"] == "hisse") & table["exchange"].isin(COUNTRY) & ~table["symbol"].map(symbols.is_delisted)]
    table = table.assign(country=table["exchange"].map(COUNTRY), group=table["sector"].map(sector_group)).set_index("symbol")
    fine = table.groupby(["country", "sector"])["sector"].transform("size") >= MIN_FINE
    return table.assign(field=table["sector"].where(fine, table["group"]))


def country(symbol: str) -> str:
    stocks = _stocks()
    if symbol not in stocks.index:
        raise ValueError(f"Yalnız listedeki hisseler ölçülür: {symbol}")
    return stocks.at[symbol, "country"]


def peers(symbol: str) -> Peers | None:
    """Hissenin sektörü ve üyeleri (kendisi de içinde); yeterli benzeri yoksa None."""
    stocks, home = _stocks(), country(symbol)
    row = stocks.loc[symbol]
    if row["group"] == OTHER:
        return None
    level = "group" if row["field"] == row["group"] else "sector"
    own = Peers(row["field"], tuple(stocks.index[(stocks["country"] == home) & (stocks[level] == row["field"])]), False)
    choices = [own]
    if home in SHARED:
        abroad = stocks[stocks["country"].isin(SHARED)]
        near = tuple(stocks.index[(stocks["country"] == home) & (stocks["group"] == row["group"])])
        fine, both = (Peers(row[column], tuple(abroad.index[abroad[column] == row[column]]), True, near) for column in ("sector", "group"))
        choices = [own, fine, both] if level == "sector" else [fine, own, both]
    return next((found for found in choices if len(found.others(symbol)) >= MIN_PEERS), None)


@lru_cache(maxsize=1)
def sectors() -> dict[tuple[str, str], tuple[str, ...]]:
    """Ölçülebilen sektörler: (ülke, sektörün adı) → sektörü o olan hisseler."""
    found: dict[tuple[str, str], list[str]] = {}
    for symbol, home in _stocks()["country"].items():
        if group := peers(symbol):
            found.setdefault((home, group.name), []).append(symbol)
    return {key: tuple(members) for key, members in found.items()}


def symbols_needed(symbol: str) -> list[str]:
    home, group = country(symbol), peers(symbol)
    return list(dict.fromkeys((symbol, MARKET[home], RATE, OIL, GOLD, CURRENCY[home], *((*group.members, *group.stand_ins) if group else ()))))


def real_closes(close: pd.Series) -> pd.Series:
    return close[close > 0]


def _change(calendar: pd.DatetimeIndex, close: pd.Series, points: bool = False) -> tuple[pd.Series, pd.Series]:
    """(iki gerçek kapanış arasındaki değişim, son kapanışın takvimdeki sırası). Yeni kapanışı olmayan gün NaN'dır."""
    close = real_closes(close)
    seen = pd.Series(close.index.searchsorted(calendar, side="right"), calendar)  # o güne kadarki kapanış sayısı
    level = pd.Series(np.concatenate([[np.nan], close.to_numpy(dtype=float)])[seen.to_numpy()], calendar)
    before = level.shift(1)
    change = (level - before) * 100 if points else (level / before - 1) * 100
    return change.where(seen > seen.shift(1)), seen


def moves(calendar: pd.DatetimeIndex, close: pd.Series) -> pd.Series:
    """Yüzde değişim, borsanın günlerinde. Kapanışı olmayan gün boştur; aradaki bütün hareket ilk kapanışa düşer."""
    return _change(calendar, close)[0]


def causes(home: str, closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Beş nedenin günlük hareketi: yüzde; faizde baz puan. Yabancı tatilde 0; serinin başından önce ve sonundan sonra boş.

    ABD kapanışı Tokyo'ya ertesi gün yazılır; Avrupa ve Türkiye'de aynı gün, çünkü günün çoğu ortaktır (ölçüm iş notunda)."""
    calendar = real_closes(closes[MARKET[home]]).index
    late = pd.Timedelta(days=int(home == "jp"))
    table = {}
    for name, symbol in zip(CAUSES, (MARKET[home], RATE, OIL, GOLD, CURRENCY[home]), strict=True):
        close = real_closes(closes[symbol])
        close = close.set_axis(close.index + late) if name in ("rate", "oil", "gold") else close
        change, seen = _change(calendar, close, points=name == "rate")
        table[name] = change.mask(change.isna() & (seen > 0) & (seen < len(close)), 0.0)
    return pd.DataFrame(table)


def basket(calendar: pd.DatetimeIndex, closes: dict[str, pd.Series], members: tuple[str, ...]) -> pd.Series:
    """Üyelerin o günkü ortalaması; uçtaki onda birler sınıra çekilir ki tek hisse sektörü oynatmasın. Yalnız hem o gün hem bir
    önceki gün kapanışı olan üye sayılır: kapalı borsanın iki günlük hareketi tek güne yazılmasın. `WILD` üye de sayılmaz."""
    table = {}
    for symbol in members:
        if symbol in closes:
            change = moves(calendar, closes[symbol])
            table[symbol] = change.where(change.shift(1).notna())
    table = pd.DataFrame(table, index=calendar)
    if table.empty:
        return pd.Series(np.nan, calendar)
    usual = table.clip(-JUMP, JUMP).rolling(WINDOW, min_periods=60).std().shift(1)  # tek bir bilanço sıçraması üyeyi bir yıl dışarıda bırakmasın
    table = table.mask(usual.gt(WILD * usual.median(axis=1), axis=0))
    ordered = np.sort(table.to_numpy(), axis=1)  # pandas'ın satır satır `quantile`ı bir ekranı 14 sn bekletiyordu
    clipped = table.clip(_quantile(ordered, 0.1), _quantile(ordered, 0.9), axis=0)
    return clipped.mean(axis=1).where(table.count(axis=1) >= MIN_TRADED)


def _quantile(ordered: np.ndarray, part: float) -> np.ndarray:
    """Satır satır sıralı tabloda (boşlar sonda) yüzdelik; `DataFrame.quantile` ile aynı sayı."""
    place = part * np.maximum(np.isfinite(ordered).sum(axis=1) - 1, 0)
    low = np.floor(place).astype(int)
    rows = np.arange(len(ordered))
    below, above = ordered[rows, low], ordered[rows, np.ceil(place).astype(int)]
    return below + (above - below) * (place - low)


def split(y: np.ndarray, x: np.ndarray, rows, at: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """`rows` satırlarının her biri için, önceki `WINDOW` satırdan: (nedenlerin payı, bağın t değeri). Az veride NaN.
    `at`: payı istenen nedenlerin hareketi; verilmezse o satırların kendisi."""
    at = x[rows] if at is None else at
    rows = np.asarray(rows)
    known = np.isfinite(y) & np.isfinite(x).all(axis=1)
    tame = np.column_stack([np.ones(len(y)), np.clip(x, -np.array(CAUSE_JUMP), CAUSE_JUMP), np.clip(y, -SECTOR_JUMP, SECTOR_JUMP)])
    table = np.where(known[:, None], tame, 0.0)
    sums = np.concatenate([np.zeros((1, table.shape[1], table.shape[1])), np.cumsum(table[:, :, None] * table[:, None, :], axis=0)])
    first = np.maximum(rows - WINDOW, 0)
    window = sums[rows] - sums[first]
    count = window[:, 0, 0]
    enough = (count >= MIN_DAYS) & (rows >= WINDOW)
    size = np.where(enough, count, 1.0)
    mean = window[:, 0, 1:] / size[:, None]
    spread = window[:, 1:, 1:] / size[:, None, None] - mean[:, :, None] * mean[:, None, :]
    wide = x.shape[1]
    among = np.where(enough[:, None, None], spread[:, :wide, :wide], 0.0) + np.eye(wide) * 1e-9  # hiç oynamayan neden sıfır pay alır
    with_y = np.where(enough[:, None], spread[:, :wide, wide], 0.0)

    explained = {}
    for subset in _SUBSETS:
        pick = list(subset)
        slopes = np.linalg.solve(among[:, pick][:, :, pick], with_y[:, pick, None])[:, :, 0] if pick else np.zeros((len(rows), 0))
        explained[subset] = (slopes * at[:, pick]).sum(axis=1)
    shares = np.zeros((len(rows), wide))
    for subset in _SUBSETS:
        weight = math.factorial(len(subset)) * math.factorial(wide - len(subset) - 1) / math.factorial(wide) if len(subset) < wide else 0
        for name in set(range(wide)) - set(subset):
            shares[:, name] += weight * (explained[tuple(sorted((*subset, name)))] - explained[subset])

    slopes = np.linalg.solve(among, with_y[:, :, None])[:, :, 0]
    left = np.maximum(spread[:, wide, wide] - (slopes * with_y).sum(axis=1), 1e-12) * size / np.maximum(size - wide - 1, 1)
    error = np.sqrt(np.diagonal(np.linalg.inv(among), axis1=1, axis2=2) * (left / size)[:, None])
    return np.where(enough[:, None], shares, np.nan), np.where(enough[:, None], slopes / error, np.nan)


def _until_close(table: pd.DataFrame, trades: pd.Series) -> pd.DataFrame:
    """Hissenin işlem görmediği günlerin hareketi sonraki kapanış gününe eklenir: hissenin o günkü hareketi de hepsini taşır."""
    points = [name for name in table if name == "rate"]
    growth = table.copy()
    growth[[name for name in table if name not in points]] = np.log1p(table.drop(columns=points) / 100)
    total = growth.fillna(0.0).cumsum()[trades].diff().where(table.isna().cumsum()[trades].diff() == 0)
    total[[name for name in total if name not in points]] = np.expm1(total.drop(columns=points)) * 100
    return total.reindex(table.index)


def _against_market(move: pd.Series, market: pd.Series) -> pd.DataFrame:
    beta, strong = sensitivity(move, market)
    table = pd.DataFrame({"move": move, "sector": beta * market, "own": move - beta * market, "beta": beta})
    return table.assign(**{name: table["sector"] if name == "market" else 0.0 for name in CAUSES}, rest=0.0,
                        **{f"{name}_known": strong if name == "market" else False for name in CAUSES}, by_sector=False)


def _against_sector(move: pd.Series, field: pd.Series, factors: pd.DataFrame, day: pd.DataFrame) -> pd.DataFrame:
    """`day`: sektörün ve nedenlerin, hissenin kapanışları arasındaki hareketi (`_until_close`)."""
    beta = sensitivity(move, day["field"])[0]
    table = pd.DataFrame({"move": move, "sector": beta * day["field"], "own": move - beta * day["field"], "beta": beta})
    shares, strength = split(field.to_numpy(), factors.to_numpy(), np.arange(len(table)), day[list(CAUSES)].to_numpy())
    table[list(CAUSES)] = shares * table["beta"].to_numpy()[:, None]
    table["rest"] = table["sector"] - table[list(CAUSES)].sum(axis=1, skipna=False)
    table[[f"{name}_known" for name in CAUSES]] = np.abs(strength) > KNOWN
    return table.assign(by_sector=True)


def measure(symbol: str, closes: dict[str, pd.Series], since: str) -> Influence:
    """`closes`: `symbols_needed` serileri (temettüye göre düzeltilmiş kapanış); eksik üye atlanır. `since`: ilk gün "YYYY-AA-GG".

    `by_sector`: gün sektörle ölçüldü mü. O güne kadar sektör ortalaması yeterince birikmemişse gün borsayla ölçülür. Ölçülemeyen
    gün (geçmişi kısa hisse, kapanışı ya da nedenlerin fiyatı olmayan gün) tabloda yoktur."""
    home, group = country(symbol), peers(symbol)
    factors = causes(home, closes)
    calendar = factors.index
    move = moves(calendar, closes[symbol]) if symbol in closes else pd.Series(np.nan, calendar)
    field = pd.Series(np.nan, calendar)
    if group:
        field = basket(calendar, closes, group.others(symbol)).fillna(basket(calendar, closes, _without(symbol, group.stand_ins)))
    day = _until_close(factors.assign(field=field), move.notna() | (_first(calendar, closes.get(symbol)) == calendar))
    days = _against_market(move, day["market"])[day[list(CAUSES)].notna().all(axis=1)]
    last = field.last_valid_index()
    if last is not None:
        by_sector = _against_sector(move, field, factors, day).dropna()
        days = pd.concat([by_sector, days.drop(by_sector.index)]).sort_index()
        fresh = calendar[calendar > last][:LATE]  # üyelerin fiyatı daha gelmedi: gün borsayla ölçülüp sonra değişmesin; nedeni de eksikse zaten yoktur
        days = days.drop(fresh, errors="ignore") if len(calendar[calendar > last]) <= LATE else days
    return Influence(days.loc[since:].dropna(), group, factors)


def _first(calendar: pd.DatetimeIndex, close: pd.Series | None) -> pd.Timestamp | None:
    """Hissenin takvimdeki ilk kapanış günü: ilk hareketi oradan sayılır."""
    close = real_closes(close) if close is not None else ()
    row = calendar.searchsorted(close.index[0]) if len(close) else len(calendar)
    return calendar[row] if row < len(calendar) else None


def measure_sector(symbol: str, closes: dict[str, pd.Series], since: str) -> Influence:
    """`symbol` hissesinin sektörünün kendisi (hisse de içinde): şirket payı yoktur."""
    group = peers(symbol)
    if group is None:
        raise ValueError(f"Sektörü ölçülemiyor: {symbol}")
    factors = causes(country(symbol), closes)
    field = basket(factors.index, closes, group.members).fillna(basket(factors.index, closes, group.stand_ins))
    days = _against_sector(field, field, factors, factors.assign(field=field)).assign(sector=field, own=0.0)
    days[["beta", *CAUSES]] = days[["beta", *CAUSES]].div(days["beta"], axis=0)
    return Influence(days.assign(rest=field - days[list(CAUSES)].sum(axis=1, skipna=False)).loc[since:].dropna(), group, factors)


def sensitivity(move: pd.Series, base: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Önceki günlerden: (duyarlılık, bağ şanstan ayrılıyor mu)."""
    y, x = move.clip(-JUMP, JUMP), base.clip(-SECTOR_JUMP, SECTOR_JUMP)
    y, x = y.where(x.notna()), x.where(y.notna())
    past = {"window": WINDOW, "min_periods": MIN_DAYS}
    both, spread = y.rolling(**past).cov(x), x.rolling(**past).var()
    fit = (both**2 / (spread * y.rolling(**past).var())).clip(upper=1 - 1e-9)
    strength = np.sqrt(fit * (y.rolling(**past).count() - 2) / (1 - fit))
    return (both / spread).shift(1), (strength > KNOWN).shift(1, fill_value=False)
