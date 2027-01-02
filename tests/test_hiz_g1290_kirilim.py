"""G-1290 (7. hız turu, 10. parça, 2. bölüm): sembol kırılımı ve üyelikli al-tut getirisi sayı dizileriyle hesaplanır.

Kırılım her liste testinde (toplu test, atölye testi, portföy testi) çalışır. Sembol başına tablo işlemleri yapıyordu:
üyelikli al-tut getirisi (kaydırma, günlük değişim, seçme: beş işlem), günlük değişim, pozisyonları günlere yayma,
açığa satış oranları (açığa satış yokken de), boşta nakdin faizini sembolün günlerine yayma ve aynı karşılaştırmanın
üç kez yapılması. Ölçüm (25.12.2026, atölyenin liste değerlendirmesi, 6.500 gün): 90 sembolde 898 → 540 ms, 300
sembolde 2,98 → 1,85 sn (üyelikle; bölümlerin atlanmasıyla birlikte).

Eski hesap (ana dalın 1c5216e kodu, boşta nakit dahil) bu dosyada `reference_symbol_breakdown` ve
`reference_buy_hold_return` olarak durur. Ölçülenler:

1. Sonuç eskisiyle bit bit aynı: geç başlayan, arası boş, fiyatı sıfır olan semboller; günleri eksik, boşluklu,
   açığa satışlı, kesirli, mantıksal ya da tam sayı pozisyonlar; üyelikli ve üyeliksiz; boşta nakitsiz, tek faiz
   serisiyle ve sembol başına faiz tablosuyla; açık faizi sayılan sembollerle.
2. Olağan dışı girdilerde (nesne türü sütun, yinelenen gün, sırasız gün, yanlış uzunlukta üyelik ya da faiz serisi …)
   sonuç ya da hata eskisiyle aynı, uyarılar da.
3. İş sayısı: temiz girdide sembol başına tablo işlemi (günlük değişim, kaydırma, seçme, ileri doldurma, günlere
   yayma) yapılmaz; açığa satış oranı sadece açığa satış varsa hesaplanır.
4. Uygulama üzerinden: atölyede yazılan stratejinin endeks listesindeki test sonucu (kırılım dahil) eski yolla aynı.
"""

import struct
import time
import warnings

import numpy as np
import pandas as pd
import pytest

from tests.test_membership import OWN, client  # noqa: F401 (client: pytest fixture)
from vela.engine.mixed_cash import MixedCash, per_asset
from vela.engine.shorting import carried_weights, price_factors
from vela.metrics import finite_or_none, hit_rate, trade_count
from vela.research import evaluate
from vela.research.evaluate import buy_hold_return, symbol_breakdown
from vela.research.report_parts import Held


def reference_buy_hold_return(close, inside=None):
    if inside is None:
        return finite_or_none(float(close.iloc[-1] / close.iloc[0] - 1.0))
    before = pd.Series(inside, index=close.index).shift(1, fill_value=False)
    return finite_or_none(float((1.0 + close.pct_change().fillna(0.0).where(before, 0.0)).prod() - 1.0))


def reference_symbol_breakdown(closes, positions, member=None, cash=None, short_interest=(), held_out=None, fx=None):
    assert fx is None  # eski hesap kuru bilmez (G-2279)
    rows = []
    for symbol in closes.columns:
        close = closes[symbol].dropna()
        if close.empty:
            continue
        held = positions.get(symbol, pd.Series(0.0, index=close.index))
        held = held.reindex(close.index).ffill().fillna(0.0)
        trades = trade_count(held)
        _, carried = carried_weights(close.to_numpy(dtype=float), held.to_numpy(dtype=float))
        growth = price_factors(carried[:-1], close.pct_change().to_numpy()[1:])
        if held_out is not None:  # G-1820: işlem listesinin pozisyonları
            held_out.append(Held(symbol, close.index, held.to_numpy(dtype=float), growth))
        inside = None if member is None else np.asarray(member(symbol, close.index), dtype=bool)
        if cash is not None:
            idle = 1.0 - (carried if symbol in short_interest else np.abs(held.to_numpy(dtype=float)))
            if inside is not None:
                idle = np.where(inside | (held != 0).to_numpy(), idle, 0.0)
            rates = pd.Series(per_asset(cash, [symbol])[:, 0], index=closes.index).reindex(close.index).to_numpy()
            growth = np.where(growth > 0, growth + idle[:-1] * rates[1:], growth)
        open_days = len(close) if inside is None else int((inside | (held != 0).to_numpy()).sum())
        rows.append({"symbol": symbol, "trades": trades,
                     "win_rate": finite_or_none(hit_rate(close, held)) if trades else None,
                     "strategy": finite_or_none(float(growth.prod() - 1.0)),
                     "buy_hold": reference_buy_hold_return(close, inside),
                     "exposure": float((held != 0).sum() / open_days) if open_days else 0.0,
                     "days_held": int((held != 0).sum())})
    return rows


def exact(value):
    """Karşılaştırılacak hâl: ondalık sayı bitleriyle (0.1 + 0.2 ile 0.3 ayrı), türüyle birlikte."""
    if isinstance(value, float):
        return ("float", struct.pack("<d", value))
    if isinstance(value, (list, tuple)):
        return [exact(item) for item in value]
    if isinstance(value, dict):
        return {key: exact(item) for key, item in value.items()}
    return (type(value).__name__, value)


def outcome(run):
    """Sonuç ya da hatanın türü ve metni; uyarılarla birlikte."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = ("sonuc", exact(run()))
        except Exception as error:  # noqa: BLE001 (her hata eskisiyle karşılaştırılır)
            result = ("hata", type(error).__name__, str(error))
    return result, sorted((warning.category.__name__, str(warning.message)) for warning in caught)


DAYS = pd.bdate_range("2019-01-01", periods=700)


def price_table(seed: int, columns: int = 8, days: pd.DatetimeIndex = DAYS) -> pd.DataFrame:
    """Rastgele fiyatlar: bazı semboller geç başlar, bazısının arası boş, biri erken biter, biri hep boş."""
    rng = np.random.default_rng(seed)
    table = pd.DataFrame({f"S{number}.IS": 50 * np.exp(np.cumsum(rng.normal(0.0004, 0.02, len(days))))
                          for number in range(columns)}, index=days)
    if columns >= 6 and len(days) > 200:
        table.iloc[:rng.integers(30, 150), 1] = np.nan                       # geç başlar
        table.iloc[rng.integers(200, 300):rng.integers(300, 350), 2] = np.nan  # arası boş
        table.iloc[-rng.integers(40, 120):, 3] = np.nan                      # erken biter
        table.iloc[:, 4] = np.nan                                            # hiç fiyatı yok
        table.iloc[rng.integers(0, len(days), 30), 5] = np.nan               # dağınık boş günler
    return table


def position_kinds(table: pd.DataFrame, seed: int) -> dict[str, dict[str, pd.Series]]:
    """Aynı fiyatlar için ayrı pozisyon türleri (ad → sembol → pozisyonlar)."""
    rng = np.random.default_rng(seed + 1000)
    days, names = table.index, list(table.columns)

    def blocks(low: float, high: float, index: pd.DatetimeIndex = days) -> pd.Series:
        """Birkaç gün süren pozisyonlar (her gün değişmez): -1…1 arası `low`…`high` aralığından."""
        values = np.repeat(rng.choice([low, 0.0, high, high / 2], size=len(index) // 7 + 1), 7)[:len(index)]
        return pd.Series(values, index=index)

    def own_days(symbol: str) -> pd.DatetimeIndex:
        return table[symbol].dropna().index if table[symbol].notna().any() else days

    kinds = {
        "ayni gunler alim": {s: blocks(0.0, 1.0) for s in names},
        "kendi gunleri alim": {s: blocks(0.0, 1.0, own_days(s)) for s in names},
        "aciga satis": {s: blocks(-1.0, 1.0, own_days(s)) for s in names},
        "sadece aciga satis": {s: blocks(-1.0, -0.5, own_days(s)) for s in names},
        "hep sifir": {s: pd.Series(0.0, index=days) for s in names},
        "hep alimda": {s: pd.Series(1.0, index=days) for s in names},
        "mantiksal": {s: blocks(0.0, 1.0) > 0.4 for s in names},
        "tam sayi": {s: (blocks(-1.0, 1.0) * 1.9).astype(int).clip(-1, 1) for s in names},
        "seyrek gunler": {s: blocks(0.0, 1.0, days[::3]) for s in names},
        "gec baslayan pozisyon": {s: blocks(0.0, 1.0, days[120:]) for s in names},
        "erken biten pozisyon": {s: blocks(-1.0, 1.0, days[:400]) for s in names},
        "fazla gunler": {s: blocks(0.0, 1.0, pd.bdate_range(days[0] - pd.Timedelta(days=90), days[-1] + pd.Timedelta(days=90)))
                         for s in names},
        "bosluklu": {s: blocks(-1.0, 1.0).where(rng.random(len(days)) > 0.1) for s in names},
        "bazi semboller yok": {s: blocks(0.0, 1.0) for s in names[::2]},
        "bos seri": {s: pd.Series(dtype=float) for s in names},
        "son gun baslayan": {s: pd.Series(np.r_[np.zeros(len(days) - 1), 1.0], index=days) for s in names},
    }
    return kinds


KINDS = list(position_kinds(price_table(0), 0))


def member_function(table: pd.DataFrame, seed: int, kind: str):
    rng = np.random.default_rng(seed + 2000)
    days = table.index
    masks = {}
    for symbol in table.columns:
        mask = np.ones(len(days), dtype=bool)
        if kind == "donemli":
            first, last = sorted(rng.integers(0, len(days), 2))
            mask[:first] = False
            mask[last:] = rng.random() > 0.5
        elif kind == "hic":
            mask[:] = False
        masks[symbol] = pd.Series(mask, index=days)
    return lambda symbol, dates: masks[symbol].reindex(dates, fill_value=False)


def cash_kinds(table: pd.DataFrame, seed: int) -> dict[str, tuple]:
    """Boşta nakit türleri (ad → (nakit getirisi, açık faizi sayılan semboller)): yok, tek seri, sembol başına tablo."""
    rng = np.random.default_rng(seed + 3000)
    days, names = table.index, list(table.columns)
    single = pd.Series(rng.uniform(0.0, 0.0015, len(days)), index=days)
    mixed = MixedCash(pd.DataFrame(rng.uniform(-0.0002, 0.002, (len(days), len(names))), index=days, columns=names))
    return {"yok": (None, ()), "tek seri": (single, ()), "tek seri acik faizli": (single, set(names[::2])),
            "sembol basina": (mixed, ()), "sembol basina acik faizli": (mixed, set(names[1::2]))}


CASH = list(cash_kinds(price_table(0), 0))


# ---------- 1. Sonuç bit bit aynı ----------

@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("membership", [None, "donemli", "hep", "hic"])
def test_breakdown_rows_are_bit_identical(kind, membership):
    for seed in range(4):
        table = price_table(seed)
        positions = position_kinds(table, seed)[kind]
        member = None if membership is None else member_function(table, seed, membership)
        new = symbol_breakdown(table, positions, member)
        old = reference_symbol_breakdown(table, positions, member)
        assert exact(new) == exact(old)
        assert [row["symbol"] for row in new] == [s for s in table.columns if table[s].notna().any()]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("membership", [None, "donemli"])
@pytest.mark.parametrize("cash_kind", CASH[1:])
def test_breakdown_rows_with_idle_cash_are_bit_identical(kind, membership, cash_kind):
    """Boşta nakit (G-1403): tek faiz serisi ya da sembol başına tablo; açık faizi sayılan sembollerle ve onlarsız."""
    for seed in range(3):
        table = price_table(seed)
        positions = position_kinds(table, seed)[kind]
        member = None if membership is None else member_function(table, seed, membership)
        cash, short_interest = cash_kinds(table, seed)[cash_kind]
        new = symbol_breakdown(table, positions, member, cash, short_interest)
        old = reference_symbol_breakdown(table, positions, member, cash, short_interest)
        assert exact(new) == exact(old)
        assert exact(new) != exact(reference_symbol_breakdown(table, positions, member)) or kind in ("hep alimda", "bos seri")


def test_idle_cash_changes_the_strategy_return_of_a_waiting_symbol():
    """Karşılaştırmanın boş geçmediği: hep nakitte bekleyen sembolün getirisi faizin birikimidir (0 değil)."""
    table = price_table(2, columns=2, days=DAYS[:50])
    waiting = {symbol: pd.Series(0.0, index=table.index) for symbol in table.columns}
    cash = pd.Series(0.001, index=table.index)
    rows = symbol_breakdown(table, waiting, None, cash)
    assert [round(row["strategy"], 6) for row in rows] == [round(1.001 ** 49 - 1.0, 6)] * 2
    assert exact(rows) == exact(reference_symbol_breakdown(table, waiting, None, cash))


@pytest.mark.parametrize("membership", [None, "donemli"])
def test_breakdown_of_short_tables_is_the_same(membership):
    for length in (1, 2, 3):
        table = price_table(5, columns=3, days=DAYS[:length])
        for kind, positions in position_kinds(table, 5).items():
            member = None if membership is None else member_function(table, 5, membership)
            for cash, short_interest in cash_kinds(table, 5).values():
                assert outcome(lambda: symbol_breakdown(table, positions, member, cash, short_interest)) == outcome(
                    lambda: reference_symbol_breakdown(table, positions, member, cash, short_interest)), (length, kind)


def test_breakdown_with_zero_and_constant_prices_is_the_same():
    table = price_table(7, columns=3)
    table.iloc[100, 0] = 0.0          # sıfır fiyat: sonsuz ve tanımsız günlük değişim
    table.iloc[200:260, 1] = 0.0      # art arda sıfır: 0/0
    table.iloc[:, 2] = 12.5           # hiç değişmeyen fiyat
    for kind, positions in position_kinds(table, 7).items():
        for member in (None, member_function(table, 7, "donemli")):
            for cash, short_interest in cash_kinds(table, 7).values():
                assert outcome(lambda: symbol_breakdown(table, positions, member, cash, short_interest)) == outcome(
                    lambda: reference_symbol_breakdown(table, positions, member, cash, short_interest)), kind


def test_buy_hold_return_is_bit_identical():
    rng = np.random.default_rng(11)
    for seed in range(60):
        close = price_table(seed, columns=1)["S0.IS"].iloc[:int(rng.integers(1, 700))]
        inside = rng.random(len(close)) > rng.random()
        assert exact(buy_hold_return(close)) == exact(reference_buy_hold_return(close))
        assert exact(buy_hold_return(close, inside)) == exact(reference_buy_hold_return(close, inside))
        for constant in (True, False):
            mask = np.full(len(close), constant)
            assert exact(buy_hold_return(close, mask)) == exact(reference_buy_hold_return(close, mask))


def test_inputs_are_not_changed():
    table = price_table(3)
    positions = position_kinds(table, 3)["bosluklu"]
    member = member_function(table, 3, "donemli")
    table_before, positions_before = table.copy(deep=True), {s: p.copy(deep=True) for s, p in positions.items()}
    symbol_breakdown(table, positions, member)
    close, inside = table["S0.IS"], np.asarray(member("S0.IS", table.index), dtype=bool)
    inside_before = inside.copy()
    buy_hold_return(close, inside)
    pd.testing.assert_frame_equal(table, table_before)
    for symbol, series in positions.items():
        pd.testing.assert_series_equal(series, positions_before[symbol])
    assert (inside == inside_before).all()


def test_idle_cash_does_not_bring_back_lost_capital():
    """Açığa satışta fiyat ikiye katlanınca sermaye biter (çarpan ≤ 0): o güne faiz eklenmez, sonuç eskisiyle aynı."""
    days = DAYS[:6]
    table = pd.DataFrame({"A.IS": [100.0, 250.0, 240.0, 250.0, 245.0, 250.0], "B.IS": [100.0, 200.0, 190.0, 200.0, 195.0, 200.0],
                          "C.IS": [100.0, 101.0, 99.0, 100.0, 102.0, 101.0]}, index=days)
    shorts = {symbol: pd.Series(-1.0, index=days) for symbol in table.columns}
    cash = pd.Series(0.01, index=days)
    for short_interest in ((), {"A.IS", "B.IS", "C.IS"}):
        new = symbol_breakdown(table, shorts, None, cash, short_interest)
        assert exact(new) == exact(reference_symbol_breakdown(table, shorts, None, cash, short_interest))
        assert [row["strategy"] for row in new[:2]] == [-1.0, -1.0]  # biten sermayeyi faiz geri getirmez (çarpan 0 da)
    plain = symbol_breakdown(table, shorts)[2]["strategy"]
    assert symbol_breakdown(table, shorts, None, cash)[2]["strategy"] == plain  # açık faizi sayılmayan sembolde boşta pay 0
    assert symbol_breakdown(table, shorts, None, cash, {"C.IS"})[2]["strategy"] > plain  # sayılanda satış geliri faiz kazanır


# ---------- 2. Olağan dışı girdiler ----------

def odd_breakdowns() -> dict:
    table = price_table(21, columns=3, days=DAYS[:300])
    days = table.index
    base = position_kinds(table, 21)["aciga satis"]
    member = member_function(table, 21, "donemli")
    twice = table.iloc[np.r_[0:150, 100:300]]                  # yinelenen günler
    mixed = table.iloc[np.random.default_rng(1).permutation(300)]  # sırasız günler
    numbered = table.reset_index(drop=True)
    return {
        "nesne turu sutun": (table.astype(object), base, member),
        "tam sayi fiyat": ((table * 10).round().fillna(0).astype(int), base, member),
        "yinelenen gunler": (twice, base, None),
        "yinelenen gunler ayni pozisyon gunleri": (twice, {s: pd.Series(1.0, index=twice.index) for s in twice.columns}, None),
        "yinelenen gunler ayni nesne": (twice, {s: pd.Series(0.5, index=twice[s].dropna().index) for s in twice.columns}, None),
        "sirasiz gunler": (mixed, base, member),
        "sirasiz gunler ayni pozisyon gunleri": (mixed, {s: pd.Series(1.0, index=mixed.index) for s in mixed.columns}, member),
        "numarali satirlar": (numbered, {s: pd.Series(1.0, index=numbered.index) for s in numbered.columns}, None),
        "saat dilimli pozisyon": (table, {s: p.tz_localize("Europe/Istanbul") for s, p in base.items()}, None),
        "nesne turu pozisyon": (table, {s: p.astype(object) for s, p in base.items()}, member),
        "nesne turu bos degerli pozisyon": (table, {s: p.astype(object).where(p != 0, None) for s, p in base.items()}, None),
        "metin pozisyon": (table, {s: pd.Series("1", index=days) for s in table.columns}, None),
        "sinir disi pozisyon": (table, {s: p * 3 for s, p in base.items()}, member),
        "sonsuz pozisyon": (table, {s: p.replace(1.0, np.inf) for s, p in base.items()}, None),
        "uyelik yanlis uzunlukta": (table, base, lambda symbol, dates: np.ones(len(dates) - 1, dtype=bool)),
        "uyelik sayi": (table, base, lambda symbol, dates: np.arange(len(dates)) % 3),
        "uyelik bos degerli": (table, base, lambda symbol, dates: pd.Series(np.where(np.arange(len(dates)) % 5, 1.0, np.nan))),
        "uyelik liste": (table, base, lambda symbol, dates: [True] * len(dates)),
        "uyelik iki boyutlu": (table, base, lambda symbol, dates: np.ones((len(dates), 1), dtype=bool)),
        "sutunsuz tablo": (table.iloc[:, :0], base, member),
        "satirsiz tablo": (table.iloc[:0], base, member),
        "pozisyon sozlugu bos": (table, {}, member),
        "ayni adli iki sutun": (pd.concat([table.iloc[:, :1], table.iloc[:, :1]], axis=1), base, None),
        "ayni adli iki sutun sadece alim": (pd.concat([table.iloc[:, :1], table.iloc[:, :1]], axis=1),
                                            {s: pd.Series(1.0, index=days) for s in table.columns}, None),
        "nesne turu NA degerli pozisyon": (table, {s: p.astype(object).where(p != 0, pd.NA) for s, p in base.items()}, None),
        "nesne turu NA degerli pozisyon kendi gunleri": (
            table, {s: pd.Series(1.0, index=table[s].dropna().index).astype(object).where(
                np.arange(table[s].notna().sum()) % 4 > 0, pd.NA) for s in table.columns}, member),
        "float32 fiyat": (table.astype("float32"), base, member),
        "float32 pozisyon": (table, {s: p.astype("float32") for s, p in base.items()}, member),
        "eksi fiyat": (-table, base, member),
        "sonsuz fiyat": (table.replace(table.iloc[5, 0], np.inf), base, None),
    }


@pytest.mark.parametrize("name", list(odd_breakdowns()))
def test_odd_breakdown_inputs_give_the_same_rows_or_the_same_error(name):
    table, positions, member = odd_breakdowns()[name]
    assert outcome(lambda: symbol_breakdown(table, positions, member)) == outcome(
        lambda: reference_symbol_breakdown(table, positions, member))
    cash = pd.Series(0.0004, index=table.index)  # boşta nakitle de (yinelenen ya da sırasız günlerde de)
    assert outcome(lambda: symbol_breakdown(table, positions, member, cash, set(table.columns[:1]))) == outcome(
        lambda: reference_symbol_breakdown(table, positions, member, cash, set(table.columns[:1])))


def odd_cash() -> dict:
    table = price_table(31, columns=6, days=DAYS[:300])  # sütun 1, 2, 3, 5'te boş günler var; 4'ün fiyatı yok
    days, names = table.index, list(table.columns)
    rng = np.random.default_rng(31)
    rates = pd.Series(rng.uniform(0.0, 0.001, len(days)), index=days)
    each = pd.DataFrame(rng.uniform(0.0, 0.001, (len(days), len(names))), index=days, columns=names)
    full = table.ffill().bfill().fillna(50.0)  # hiçbir sembolde boş gün yok: faiz günlere yayılmadan kullanılır
    twice = full.iloc[np.r_[0:150, 100:300]]
    return {
        "kisa seri": (table, rates.iloc[:-1]),
        "kisa seri bos gunsuz fiyat": (full, rates.iloc[:-1]),
        "uzun seri": (full, pd.concat([rates, rates.iloc[:5]])),
        "baska gunlerde seri": (table, pd.Series(rates.to_numpy(), index=days + pd.Timedelta(days=3))),
        "bos degerli seri": (full, rates.where(rng.random(len(days)) > 0.2)),
        "sonsuz degerli seri": (full, rates.replace(rates.iloc[7], np.inf)),
        "tam sayi seri": (full, pd.Series(0, index=days)),
        "nesne turu seri": (full, rates.astype(object)),
        "eksi faiz": (table, -rates),
        "tabloda eksik sembol": (full, MixedCash(each.iloc[:, :3])),
        "tabloda fazla sembol ve baska sira": (table, MixedCash(each.iloc[:, ::-1].assign(BASKA=0.001))),
        "tablo kisa": (full, MixedCash(each.iloc[:-2])),
        "tablo bos degerli": (full, MixedCash(each.where(rng.random(each.shape) > 0.2))),
        "yinelenen gunler": (twice, pd.Series(0.0005, index=twice.index)),
        "yinelenen gunler tablo": (twice, MixedCash(pd.DataFrame(0.0005, index=twice.index, columns=names))),
        "yinelenen gunler bos gunlu fiyat": (table.iloc[np.r_[0:150, 100:300]], pd.Series(0.0005, index=twice.index)),
        # her sembolün ilk günü boş: faiz serisi fiyat günleri kadar ama tablonun günlerinden kısa (eskisi gibi reddedilir)
        "kisa seri her sembolde bir bos gun": (full.mask(np.arange(len(days))[:, None] * np.ones(len(names), dtype=int) == 0),
                                               rates.iloc[1:]),
    }


@pytest.mark.parametrize("name", list(odd_cash()))
@pytest.mark.parametrize("kind", ["kendi gunleri alim", "aciga satis", "bosluklu", "hep sifir"])
def test_odd_idle_cash_inputs_give_the_same_rows_or_the_same_error(name, kind):
    table, cash = odd_cash()[name]
    for member in (None, member_function(table, 31, "donemli") if table.index.is_unique else None):
        positions = position_kinds(table, 31)[kind] if table.index.is_unique else {
            s: pd.Series(0.5, index=table[s].dropna().index) for s in table.columns}
        for short_interest in ((), set(table.columns[::2])):
            assert outcome(lambda: symbol_breakdown(table, positions, member, cash, short_interest)) == outcome(
                lambda: reference_symbol_breakdown(table, positions, member, cash, short_interest))


def odd_returns() -> dict:
    close = price_table(31, columns=1)["S0.IS"].iloc[:200]
    inside = np.arange(200) % 7 > 1
    holes = close.copy()
    holes.iloc[[0, 50, 51, 199]] = np.nan
    zeros = close.copy()
    zeros.iloc[[10, 11, 80]] = 0.0
    return {
        "bos fiyat serisi": (close.iloc[:0], inside[:0]),
        "bos fiyat serisi uyeliksiz": (close.iloc[:0], None),
        "tek gun": (close.iloc[:1], inside[:1]),
        "bos degerli fiyat": (holes, inside),
        "bos degerli fiyat uyeliksiz": (holes, None),
        "sifir fiyat": (zeros, inside),
        "sifir fiyat uyeliksiz": (zeros, None),
        "ilk fiyat sifir": (zeros.iloc[10:], None),
        "uyelik liste": (close, inside.tolist()),
        "uyelik seri": (close, pd.Series(inside, index=close.index)),
        "uyelik baska gunlu seri": (close, pd.Series(inside, index=close.index[::-1])),
        "uyelik sayi": (close, inside.astype(int)),
        "uyelik ondalik bos degerli": (close, np.where(inside, 1.0, np.nan)),
        "uyelik kisa": (close, inside[:-1]),
        "uyelik uzun": (close, np.r_[inside, True]),
        "uyelik tek deger": (close, True),
        "nesne turu fiyat": (close.astype(object), inside),
        "tam sayi fiyat": ((close * 10).round().astype(int), inside),
        "float32 fiyat": (close.astype("float32"), inside),
        "yinelenen gunler": (close.iloc[np.r_[0:100, 50:200]], np.r_[inside[:100], inside[50:]]),
        "sirasiz gunler": (close.iloc[::-1], inside),
        "numarali satirlar": (close.reset_index(drop=True), inside),
        "sonsuz fiyat": (close.replace(close.iloc[7], np.inf), inside),
        "cok buyuk fiyat": (close * 1e306, inside),
    }


@pytest.mark.parametrize("name", list(odd_returns()))
def test_odd_buy_hold_inputs_give_the_same_return_or_the_same_error(name):
    close, inside = odd_returns()[name]
    assert outcome(lambda: buy_hold_return(close, inside)) == outcome(lambda: reference_buy_hold_return(close, inside))


# ---------- 3. İş sayısı ----------

TABLE_STEPS = ("pct_change", "shift", "where", "ffill", "fillna", "reindex", "dropna", "__ne__", "prod")


def table_steps(run) -> dict[str, int]:
    """`run` çalışırken seri üzerinde yapılan tablo işlemleri (ad → kaç kez)."""
    seen = dict.fromkeys(TABLE_STEPS, 0)
    with pytest.MonkeyPatch.context() as patch:
        for name in TABLE_STEPS:
            real = getattr(pd.Series, name)

            def counting(self, *args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(self, *args, **kwargs)

            patch.setattr(pd.Series, name, counting)
        run()
    return seen


def weight_runs(run) -> int:
    """`run` çalışırken açığa satış oranı kaç kez hesaplandı (kırılımın kendi çağrıları)."""
    seen = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(evaluate, "carried_weights", lambda *args, **kwargs: seen.append(1) or carried_weights(*args, **kwargs))
        run()
    return len(seen)


def clean_case(seed: int = 2):
    table = price_table(seed, columns=5, days=DAYS[:400])  # beş sütunda boş gün yok
    positions = position_kinds(table, seed)["kendi gunleri alim"]
    return table, positions, member_function(table, seed, "donemli")


def test_clean_breakdown_does_no_table_work_per_day_series():
    table, positions, member = clean_case()
    masks = {s: np.asarray(member(s, table.index), dtype=bool) for s in table.columns}
    plain = lambda symbol, dates: masks[symbol]  # noqa: E731 (üyelik işlevinin kendi işi sayılmasın)
    new = table_steps(lambda: symbol_breakdown(table, positions, plain))
    old = table_steps(lambda: reference_symbol_breakdown(table, positions, plain))
    symbols = len(table.columns)
    assert {name: new[name] for name in ("pct_change", "shift", "where", "ffill", "fillna", "reindex", "__ne__", "prod")} == dict.fromkeys(
        ("pct_change", "shift", "where", "ffill", "fillna", "reindex", "__ne__", "prod"), 0)
    assert old["pct_change"] == 2 * symbols and old["shift"] >= symbols and old["__ne__"] == 3 * symbols
    assert sum(new.values()) <= symbols and sum(old.values()) >= 12 * symbols  # yenide sadece boş günleri atma kalır


def test_clean_breakdown_with_idle_cash_does_no_table_work_per_day_series():
    """Boşta nakit: sembolün fiyatı her gün varsa faiz günlere yeniden yayılmaz (önce sembol başına seri kurulup yayılırdı)."""
    table, positions, member = clean_case()
    names = list(table.columns)
    for cash in (pd.Series(0.0005, index=table.index), MixedCash(pd.DataFrame(0.0005, index=table.index, columns=names))):
        new = table_steps(lambda: symbol_breakdown(table, positions, None, cash, set(names[:2])))
        old = table_steps(lambda: reference_symbol_breakdown(table, positions, None, cash, set(names[:2])))
        assert new["reindex"] == 0 and old["reindex"] == 2 * len(names)
        assert sum(new.values()) <= len(names)  # sadece boş günleri atma
    late = table.copy()
    late.iloc[:40, 1] = np.nan  # geç başlayan sembolde faiz onun günlerine yayılır
    own = {s: pd.Series(1.0, index=late[s].dropna().index) for s in names}
    assert table_steps(lambda: symbol_breakdown(late, own, None, pd.Series(0.0005, index=late.index)))["reindex"] == 1


def test_buy_hold_return_with_membership_does_no_table_work():
    table, _, member = clean_case()
    close, inside = table["S0.IS"], np.asarray(member("S0.IS", table.index), dtype=bool)
    assert sum(table_steps(lambda: buy_hold_return(close, inside)).values()) == 0
    assert sum(table_steps(lambda: reference_buy_hold_return(close, inside)).values()) >= 5


def test_short_weights_are_computed_only_for_symbols_with_shorts():
    table, positions, member = clean_case()
    assert weight_runs(lambda: symbol_breakdown(table, positions, member)) == 0
    shorts = dict(positions)
    shorts["S1.IS"] = -positions["S1.IS"]
    assert weight_runs(lambda: symbol_breakdown(table, shorts, member)) == 1
    assert exact(symbol_breakdown(table, shorts, member)) == exact(reference_symbol_breakdown(table, shorts, member))


# ---------- 4. Uygulama üzerinden ----------

TREND = ('@strateji(ad="Ortalamanın üstü", parametreler={"gun": 20})\ndef t(f, g, p):\n'
         '    ortalama = f.close.rolling(p.gun).mean()\n    return f.close > ortalama, f.close < ortalama\n')


def workshop(app, **body) -> dict:
    """Atölyede yazılan stratejinin endeks listesindeki testi (kırılım sonuçta `details.symbols`)."""
    started = app.post("/api/research/start", headers=OWN, json={
        "universe": "BIST30", "source": "kendi", "request": "", "code": TREND, "budget": 1, "cost_bps": 10, **body})
    assert started.status_code == 200, started.text
    for _ in range(900):
        data = app.get(f"/api/research/{started.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            assert data["session"]["status"] == "bitti", data["session"]["message"]
            return data["candidates"][0]["result"]
        time.sleep(0.05)
    raise AssertionError("Atölye testi bitmedi")


@pytest.mark.parametrize("assumptions", [{}, {"cash": "rate"}, {"execution": "next_open"},
                                         {"shorts": "market", "limits": "market", "costs": "market"}])
def test_workshop_result_on_an_index_list_is_the_same_as_with_the_old_path(client, monkeypatch, assumptions):  # noqa: F811
    new = workshop(client, assumptions=assumptions)
    monkeypatch.setattr(evaluate, "symbol_breakdown", reference_symbol_breakdown)
    monkeypatch.setattr(evaluate, "buy_hold_return", reference_buy_hold_return)
    old = workshop(client, assumptions=assumptions)
    rows = {row["symbol"]: row for row in new["details"]["symbols"]}
    assert len(rows) >= 3 and all(row["trades"] > 5 for row in rows.values())
    assert rows["BINHO.IS"]["exposure"] > 0 and rows["BINHO.IS"]["buy_hold"] != rows["GARAN.IS"]["buy_hold"]  # üyelik işliyor
    assert exact(new) == exact(old)
