"""Bir hisse (ya da sektörü) hangi verilere bağlı ve verinin son değişimi fiyatına yansıdı mı (G-1619).

Bağ haftalıktır, son beş yılda ve borsanın etkisi çıkarılarak ölçülür: `hisse = borsa × beta + veri × bağ`. Şanstan ayrılmayan bağ
(|t| ≤ `KNOWN`) seçenek olarak çıkmaz; bir hissede dokuz kadar veri denendiği için sınır alışılmış 1,96'dan yüksektir. Hissenin kendi bağı
ölçülemiyorsa sektörününki, hissenin sektöre duyarlılığı kadar alınır.

Beklenen = verinin değişimi × bağ, gerçekleşen = hissenin borsadan farkı. İkisi, hissenin o sürede kendiliğinden oynadığı kadarla
karşılaştırılır; ondan küçük fark "yansıdı" ya da "yansımadı" diye okunmaz. Aynı haftanın ilişkisidir. "Tam yansımamış" ise kalanın geleceğini
söyler: tahmin sayılır, kaydedilir ve puanlanır (`forecasts`, `after`; G-2149).
1 hafta ve 1 ay her bağda, 3 ve 6 ay yalnız etkinin o kadar sürdüğü ölçülebiliyorsa verilir (`lasts`, G-1946).

Hesap logaritmik değişimle (×100) yapılır: haftalar toplanır, inip çıkan veri fazladan etki göstermez. Cevaptaki `beta` ve `error` bu
ölçektedir (faizde bir baz puan başına), öteki sayılar yüzdedir.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from vela.causal import five_years, weekly
from vela.causal.forecasts import FORECAST, RELATION
from vela.causal.influence import CURRENCY, MARKET, MIN_TRADED, country, peers

DATA = {"oil": "BZ=F", "gas": "NG=F", "copper": "HG=F", "gold": "GC=F", "iron": "TIO=F"}
RATE = "^TNX"
YIELDS = {"de": ("getiri_eur_10", "getiri_eur_2")}  # euro bölgesi; öteki ülkelerde ABD faizi: ^TNX ve bu seri
US_SHORT = "getiri_usd_2"
RATES = ("rate10", "rate2")  # ikisi birlikte oynar, bağı güçlü olan gösterilir
KNOWN = 3.0
SAME = 1.65  # önceki dönemde bağın yönü bu kadar belirginse o dönem sayılır
MIN_WEEKS = 100
FOLLOWS = 0.3  # hisse sektörünün en az bu kadarını izliyorsa sektörün bağı onun için de geçerlidir
USUAL = 1.28  # %80 aralık
SHORT = {"1w": 1, "1m": 4}  # hafta
LONG = {"3m": 13, "6m": 26}
SHOWN = 104  # hafta


@dataclass(frozen=True)
class Link:
    beta: float
    error: float
    steady: bool
    from_sector: bool = False

    @property
    def strength(self) -> float:
        return abs(self.beta / self.error)


def yields_of(home: str) -> tuple[str, ...]:
    """`data.daily_series` adları."""
    return YIELDS.get(home, (US_SHORT,))


def symbols_of(home: str) -> list[str]:
    return [MARKET[home], CURRENCY[home], *DATA.values(), *(() if home in YIELDS else (RATE,))]


def _steps(close: pd.Series) -> pd.Series:
    return 100 * np.log1p(weekly.change(close[close > 0]) / 100)


def _later(close: pd.Series, late: pd.Timedelta) -> pd.Series:
    return close.set_axis(close.index + late)


def _calm(steps: pd.Series) -> pd.Series:
    """Sert hafta bağı ölçerken sayılmaz (tek başına bağ kurar); gerçekleşen harekette kalır."""
    return steps.where(np.expm1(steps / 100).abs() * 100 < weekly.WILD)


def table(home: str, closes: Mapping[str, pd.Series], yields: Mapping[str, pd.Series], policy: pd.Series | None, last: pd.Timestamp) -> pd.DataFrame:
    """Hafta × (market ve veriler): logaritmik değişim ×100, faizlerde baz puan. Fiyatı olmayan verinin sütunu yoktur.

    New York kapanışı Tokyo'ya ertesi gün yazılır (`influence.causes` gibi)."""
    late = pd.Timedelta(days=int(home == "jp"))
    long, short = YIELDS.get(home, (RATE, US_SHORT))
    found = {"market": _steps(closes[MARKET[home]])}
    found |= {name: _steps(_later(closes[symbol], late)) for name, symbol in DATA.items() if symbol in closes}
    levels = {**closes, **yields}
    found |= {name: weekly.change(_later(levels[key], late), "bp") for name, key in zip(RATES, (long, short), strict=True) if key in levels and len(levels[key])}
    if CURRENCY[home] in closes:
        found["currency"] = _steps(closes[CURRENCY[home]])
    if home == "tr" and policy is not None and len(policy):
        found["tcmb"] = weekly.policy_rate(policy)
    weeks = pd.DataFrame(found)
    weeks = weeks[weeks.index <= last]
    if "tcmb" in weeks and (first := weeks["tcmb"].first_valid_index()) is not None:
        weeks.loc[first:, "tcmb"] = weeks.loc[first:, "tcmb"].fillna(0.0)
    return weeks[weeks["market"].notna()]


def sector_weeks(closes: Mapping[str, pd.Series], members: tuple[str, ...], index: pd.DatetimeIndex) -> pd.Series:
    """Üyelerin haftalık ortalaması."""
    found = pd.DataFrame({symbol: _calm(_steps(closes[symbol])).reindex(index) for symbol in members if symbol in closes})
    return found.mean(axis=1).where(found.notna().sum(axis=1) >= MIN_TRADED) if len(found.columns) else pd.Series(np.nan, index)


def _fit(value: np.ndarray, *causes: np.ndarray, overlap: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """(katsayılar, belirsizlikleri, kalanlar); belirsizlik, oynaklığı haftadan haftaya değişen seride de geçerlidir (HC1).

    `overlap` haftalık toplamlarda komşu satırlar aynı haftaları paylaşır; belirsizlik buna göre büyütülür (Newey-West)."""
    sides = np.column_stack([np.ones(len(value)), *causes])
    known = np.isfinite(value) & np.isfinite(sides).all(axis=1)
    value, sides = value[known], sides[known]
    if len(value) < MIN_WEEKS or (sides[:, 1:].std(axis=0) == 0).any():
        return None
    inverse = np.linalg.pinv(sides.T @ sides)
    slopes = inverse @ sides.T @ value
    rest = value - sides @ slopes
    middle = sides * rest[:, None]
    spread = middle.T @ middle
    for gap in range(1, overlap):
        shared = middle[gap:].T @ middle[:-gap]
        spread += (1 - gap / overlap) * (shared + shared.T)
    errors = np.sqrt(np.diag(inverse @ spread @ inverse) * len(value) / (len(value) - sides.shape[1]))
    return slopes, errors, rest


def _measurable(weeks: pd.DataFrame) -> pd.DataFrame:
    return weeks.apply(lambda column: column if column.name in (*RATES, "tcmb") else _calm(column))


def _periods(index: pd.DatetimeIndex, since: pd.Timestamp) -> list[np.ndarray]:
    """Son dönem ve ondan önceki iki beş yıl; sonuncusu şimdiki."""
    edges = [since - pd.DateOffset(years=10), since - pd.DateOffset(years=5), since, index[-1] + pd.Timedelta(days=1)]
    return [np.asarray((index >= a) & (index < b)) for a, b in zip(edges, edges[1:])]


def _link(value: pd.Series, weeks: pd.DataFrame, name: str, since: pd.Timestamp) -> Link | None:
    """Son dönemde ölçülebilen bağ; şanstan ayrılmıyorsa None."""
    y, market, data = value.to_numpy(), weeks["market"].to_numpy(), weeks[name].to_numpy()
    *before, now = (_fit(y[part], market[part], data[part]) for part in _periods(weeks.index, since))
    if now is None or not now[1][2] or abs(now[0][2] / now[1][2]) <= KNOWN:
        return None
    old = [found[0][2] / found[1][2] for found in before if found is not None and found[1][2]]
    return Link(float(now[0][2]), float(now[1][2]), len(old) == 2 and all(t * now[0][2] > 0 and abs(t) > SAME for t in old))


def _market_beta(value: pd.Series, weeks: pd.DataFrame, recent: np.ndarray) -> float | None:
    found = _fit(_calm(value).to_numpy()[recent], _calm(weeks["market"]).to_numpy()[recent])
    return None if found is None else float(found[0][1])


def _less_market(value: pd.Series, weeks: pd.DataFrame, recent: np.ndarray) -> np.ndarray | None:
    """Borsanın etkisi çıkarılmış haftalık hareket; sert haftalar da içindedir."""
    beta = _market_beta(value, weeks, recent)
    return None if beta is None else value.to_numpy() - beta * weeks["market"].to_numpy()


def links(stock: pd.Series, sector: pd.Series | None, weeks: pd.DataFrame, since: pd.Timestamp) -> dict[str, Link]:
    """Veri → bağ, güçlüden zayıfa. İki faizden yalnız güçlüsü."""
    recent = _periods(weeks.index, since)[-1]
    known, stock = _measurable(weeks), _calm(stock)
    follows = None
    if sector is not None and (own := _less_market(stock, weeks, recent)) is not None and (field := _less_market(sector, weeks, recent)) is not None:
        fitted = _fit(own[recent], field[recent])
        follows = fitted and fitted[0][1]
    found = {}
    for name in weeks.columns.drop("market"):
        link = _link(stock, known, name, since)
        if link is None and follows is not None and follows > FOLLOWS and (shared := _link(sector, known, name, since)):
            link = Link(float(shared.beta * follows), float(shared.error * follows), shared.steady, True)
        if link:
            found[name] = link
    if len(rates := [name for name in RATES if name in found]) == 2:
        del found[min(rates, key=lambda name: found[name].strength)]
    return dict(sorted(found.items(), key=lambda item: -item[1].strength))


def lasts(value: pd.Series, weeks: pd.DataFrame, name: str, beta: float, count: int) -> bool:
    """Verinin `count` haftalık değişimi, hissenin aynı `count` haftasında hâlâ bağın yönünde ve şanstan ayrılıyor mu."""
    sums = (series.rolling(count).sum().to_numpy() for series in (value, weeks["market"], weeks[name]))
    found = _fit(*sums, overlap=count)
    return found is not None and bool(found[1][2]) and found[0][2] / found[1][2] * np.sign(beta) > KNOWN


def _durations(link: Link, value: pd.Series, weeks: pd.DataFrame, name: str) -> dict[str, int]:
    """Gösterilecek süreler, kısadan uzuna; etkinin sürmediği ilk sürede biter."""
    found = dict(SHORT)
    for span, count in LONG.items():
        if not lasts(value, weeks, name, link.beta, count):
            break
        found[span] = count
    return found


def verdict(expected: float, actual: float, usual: float) -> str:
    """unclear: ayırt edilemiyor, other: başka nedenler baskın, reflected: yansımış, more: beklenenden fazla, less: tam yansımamış.

    Yansımış denmesi için hissenin kendisi de o yönde olağandan çok oynamış olmalı."""
    near = abs(actual - expected) < usual
    if abs(expected) < usual:
        return "unclear" if near else "other"
    if near:
        return "reflected" if actual * expected > 0 and abs(actual) >= usual else "unclear"
    return "more" if (actual - expected) * expected > 0 else "less"


def _percent(steps: np.ndarray | float) -> np.ndarray | float:
    return np.expm1(np.asarray(steps) / 100) * 100


def _spans(spans: Mapping[str, int], link: Link, data: np.ndarray, actual: np.ndarray, usual: float, rate: bool) -> dict:
    found = {}
    for span, count in spans.items():
        moved, happened, room = float(np.nansum(data[-count:])), float(np.nansum(actual[-count:])), usual * count**0.5
        said = verdict(link.beta * moved, happened, room)
        found[span] = {"moved": moved if rate else float(_percent(moved)), "expected": float(_percent(link.beta * moved)),
                       "actual": float(_percent(happened)), "usual": float(_percent(room)), "verdict": said, "kind": FORECAST if said == "less" else RELATION}
    return found


def _measured(symbol: str, closes: Mapping[str, pd.Series], weeks: pd.DataFrame, sector: bool) -> tuple[pd.Series, pd.Series]:
    """(ölçülen haftalık hareket, sektörünki)."""
    group = peers(symbol)
    members = group.members if sector and group else group.others(symbol) if group else ()
    field = sector_weeks(closes, members, weeks.index)
    return field if sector else _steps(closes[symbol]).reindex(weeks.index), field


def answer(symbol: str, closes: Mapping[str, pd.Series], yields: Mapping[str, pd.Series], policy: pd.Series | None, last: pd.Timestamp, *,
           sector: bool = False) -> dict:
    """Bağlar ve her sürede beklenen / gerçekleşen hareket. Hissenin geçmişi iki yıldan kısaysa `five_years.TooShort`."""
    home, group = country(symbol), peers(symbol)
    weeks = table(home, closes, yields, policy, last)
    measured, field = _measured(symbol, closes, weeks, sector)
    since = pd.Timestamp(five_years.begins(last))
    recent = _periods(weeks.index, since)[-1]
    actual = _less_market(measured, weeks, recent)
    if actual is None:
        raise five_years.TooShort(symbol)
    known = _measurable(weeks)
    found, rows = links(measured, None if sector else field, weeks, since), []
    for name, link in found.items():
        data = weeks[name]
        fitted = _fit(*(column.to_numpy()[recent] for column in (_calm(measured), known["market"], known[name])))
        usual = USUAL * float(np.nanstd(actual[recent] if fitted is None else fitted[2]))
        ends = weeks.index.get_loc(data.last_valid_index()) + 1  # gecikmiş veri "değişmedi" diye okunmasın: süre onun son haftasında biter
        spans = _durations(link, _calm(field if link.from_sector else measured)[recent], known[recent], name)
        rows.append({"name": name, "beta": link.beta, "error": link.error, "steady": link.steady, "from_sector": link.from_sector,
                     "until": str(weeks.index[ends - 1].date()),
                     "spans": _spans(spans, link, data.to_numpy()[:ends], actual[:ends], usual, name in (*RATES, "tcmb")),
                     "path": _path(link.beta * data.to_numpy()[-SHOWN:ends])})
    hidden = set(RATES) if set(RATES) & set(found) else set()  # öbür faiz ölçülebiliyordur, yalnız zayıf olduğu için gösterilmez
    return {"country": home, "sector": group and {"name": group.name, "shared": group.shared}, "links": rows,
            "unlinked": [name for name in weeks.columns.drop("market") if name not in {*found, *hidden}],
            "weeks": [str(day.date()) for day in weeks.index[-SHOWN:]], "actual": _path(actual[-SHOWN:]), "market_beta": _market_beta(measured, weeks, recent),
            "until": str(measured.last_valid_index().date())}


def _since(symbol: str, closes: Mapping[str, pd.Series], last: pd.Timestamp, beta: float, sector: bool) -> float | None:
    """`last` haftasından son kapanışa kadar borsadan fark, logaritmik ×100; yeni kapanış yoksa 0; fark ölçülemiyorsa (biri
    ötekinden eski; sektörde borsa eski) None."""
    market = MARKET[country(symbol)]
    until = closes[market].index[-1]
    if not sector and closes[symbol].index[-1] != until and max(closes[symbol].index[-1], until) > last:
        return None
    group = peers(symbol)
    if sector and group and max((closes[name].index[-1] for name in group.members if name in closes and len(closes[name])), default=until) > max(until, last):
        return None  # sektörün borsadan yeni hareketi biliniyor ama düşülemiyor
    if until <= last:
        return 0.0
    weeks = table(country(symbol), {name: close[:until] for name, close in closes.items()}, {}, None, last + pd.Timedelta(weeks=1))
    measured, _ = _measured(symbol, {name: close[:until] for name, close in closes.items()}, weeks, sector)
    rest = float((measured - beta * weeks["market"])[weeks.index > last].sum(skipna=False))
    return rest if np.isfinite(rest) else None


def forecasts(symbol: str, found: dict, last: pd.Timestamp, closes: Mapping[str, pd.Series], made: str, *, sector: bool) -> list[dict]:
    """`answer`ın kaydedilecek tahminleri: "Tam yansımamış" denen her bağ ve süre. Hissenin ya da verinin son haftası eksikse tahmin yoktur.

    Güçlü bağ ve kısa süre önce gelir: aynı haftalara bakanlardan isabette ilki sayılır. 1 haftanın kalanı sonraki 1 haftada, ötekilerinki sonraki 4 haftada aranır.

    Beklenen, kalandır: `last`tan yazılırken bilinen son kapanışa (`seen`) kadarki hareket düşülür; kalan olağan oynamadan küçükse tahmin
    yazılmaz (G-2254). `after` da `seen`den sonrasını ölçer: kapanıştan önce yazılan tahminde o gün sonuca girer (G-2274)."""
    base, rows = str(last.date()), []
    seen = max(last, closes[MARKET[country(symbol)]][:made].index[-1])
    if found["until"] != base or (happened := _since(symbol, {name: close[:made] for name, close in closes.items()}, last, found["market_beta"], sector)) is None:
        return rows
    for link in found["links"]:
        for span, one in link["spans"].items():
            if one["verdict"] != "less" or link["until"] != base:
                continue
            expected, actual, usual = (100 * np.log1p(one[name] / 100) for name in ("expected", "actual", "usual"))
            if verdict(expected, actual + happened, usual) != "less":
                continue
            rest, count = float(_percent(expected - actual - happened)), SHORT.get(span, SHORT["1m"])
            rows.append({"source": "linked", "symbol": symbol, "sector": sector, "about": {"link": link["name"], "span": span, "weeks": count}, "base": base,
                         "seen": str(seen.date()), "due": str((last + pd.Timedelta(weeks=count)).date()), "expected": rest, "direction": int(np.sign(rest)), "low": None, "high": None,
                         "usual": 0.0, "unit": "%", "claims": True, "market_beta": found["market_beta"]})
    return rows


def after(one: dict, closes: Mapping[str, pd.Series], last: pd.Timestamp) -> tuple[str, str, float] | None:
    """Tahminin sonucu: sonraki haftalarda borsadan fark, yüzde; borsanın etkisi tahmin günündeki duyarlılıkla çıkarılır.

    Hafta ortasında yazılan tahmin yazılırken bilinen son kapanıştan (`seen`) ölçülür; `seen`i olmayan eski kayıt (G-2274'ten önce) yazıldığı
    günün kapanışından. Sonuç bir kez yazılır: son haftası
    yarım inmiş olabilecek (ondan sonra kapanışı olmayan) ya da o hafta kapanışı olmayan fiyat kullanılmaz; eksik haftanın yerine sonraki hafta sayılmaz."""
    home, base, due = country(one["symbol"]), pd.Timestamp(one["base"]), pd.Timestamp(one["due"])
    written = max(base, pd.Timestamp(one.get("seen") or one["made"][:10]))
    final = max(written, due - pd.Timedelta(weeks=1)) + pd.Timedelta(days=1)
    closes = {name: pd.concat([close[close.index < base], pd.Series(close[:written].iloc[-1:].to_numpy(), [base][:len(close[:written])]), close[close.index > written]])
              for name, close in closes.items() if len(close) and close.index[-1] > due and len(close[final:due])}
    if MARKET[home] not in closes or not (one["sector"] or one["symbol"] in closes):
        return None
    weeks = table(home, closes, {}, None, last)
    measured, _ = _measured(one["symbol"], closes, weeks, one["sector"])
    rest = (measured - one["market_beta"] * weeks["market"])[(weeks.index > one["base"]) & (weeks.index <= due)]
    if len(rest) < one["about"]["weeks"] or rest.isna().any():
        return None
    return one["base"], str(rest.index[-1].date()), float(_percent(rest.sum()))


def _path(steps: np.ndarray) -> list[float]:
    return np.round(_percent(np.cumsum(np.nan_to_num(steps))), 2).tolist()
