"""G-1297 (7. hız turu, 17. parça): Sortino oranı ve yıllık getiriler tablo adımı olmadan hesaplanır.

Ölçüm (25.12.2026, 6.500 günlük eğri): `metrics.sortino` çağrı başına 0,27 ms (nakitsiz) ya da 0,51 ms (nakitle)
sürüyordu: günlük getiri, boş günleri atma, nakit getirisini günlere etiketle hizalama ve iki ortalama, her biri
yeni bir pandas serisiyle. Atölyede bir aday dört kez ölçülür (strateji ve al-tut, iki nakit varsayımı). Raporun
"yıllara göre getiri" tablosu (`research.evaluate.yearly_returns`) iki eğriden bir tablo kurup yıllara göre
grupluyordu: çağrı başına 1,2 ms. İkisi birlikte tek sembollü bir değerlendirmenin (28 ms) onda biriydi.

Yeni yol: değerleri ondalık sayı olan, günleri sıralı ve tekrarsız eğride aynı sayılar doğrudan diziden hesaplanır;
bu kurala uymayan her girdi eskisi gibi tablo adımlarıyla ölçülür. Eski kod aşağıdaki `reference_*` işlevleridir
(G-1296 sonrası `vela/metrics/basic.py` ve `vela/research/evaluate.py`, olduğu gibi).

Ölçülenler:

1. Sortino eski kodla bit bit aynı: 300 rastgele eğri (3–6.300 gün; nakitsiz, aynı günlü ve eşit günlü nakitle),
   kayıpsız ve nakitle aynı giden eğriler; olağan dışı girdilerde aynı sonuç ya da aynı hata, aynı uyarılar.
2. Yıllık getiriler eski kodla bit bit aynı: 300 rastgele eğri çifti (1–6.500 gün; iş günleri ve her gün, dört saat
   dilimi, üç zaman birimi, gece yarısına denk gelmeyen saatler); olağan dışı girdilerde aynı sonuç ya da hata,
   aynı uyarılar.
3. Temiz eğride hiçbir tablo adımı çalışmaz; kurala uymayan eğride eski adımlar çalışır.
4. Verilen seriler değişmez.
5. Değerlendirmenin, atölyenin ve toplu testin cevabı eski kodu kullanan yolla bit bit aynı; değerlendirmenin
   ürettiği eğriler kısa yoldan ölçülür.
"""

import math
import sys
import warnings
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from tests import test_orders_api
from tests.test_hiz_g1086_olculer import (bits, cash_for, curve, odd_cases, outcome, pandas_steps, random_case, warnings_of,
                                          with_values)
from tests.test_hiz_g1290_bolumler import OPENING, batch, exact, index_client, layer_client, order_client, workshop  # noqa: F401
from tests.test_hiz_g1294 import CASES, COMPARISON_SKIPS
from tests.test_layers_api import PLAIN
from vela import metrics
from vela.metrics import finite_or_none, sortino
from vela.metrics import basic
from vela.metrics.year import days_per_year
from vela.research import evaluate
from vela.research.evaluate import evaluate_candidate, yearly_returns


# ---------- eski kod (G-1296 sonrası; değiştirilmeden) ----------

def reference_sortino(equity: pd.Series, cash_returns: pd.Series | None = None) -> float:
    """Eski hesap ve G-1753'ün kuralı: zirvesinin %1'inin altından bir günde iki katını aşan sermayede oran tanımsızdır."""
    ratio, peak, before = reference_ratio(equity, cash_returns), -math.inf, math.nan
    if math.isfinite(ratio):
        for value in equity.tolist():
            if before < 0.01 * peak and value > 2 * before:
                return math.nan
            peak, before = max(peak, value), value
    return ratio


def reference_ratio(equity: pd.Series, cash_returns: pd.Series | None = None) -> float:
    excess = equity.pct_change().dropna()
    if cash_returns is not None:
        excess = excess - cash_returns.reindex(excess.index)
        if excess.isna().any():
            raise ValueError("cash_returns sermaye eğrisinin bütün günlerini kapsamalı ve NaN içermemelidir.")
    if len(excess) < 2:
        return np.nan
    downside = np.sqrt((np.minimum(excess, 0.0) ** 2).mean())
    if not downside > 1e-12:  # hep nakitte duran eğride fark sadece yuvarlama gürültüsüdür
        return np.nan
    return float(excess.mean() / downside * np.sqrt(days_per_year(equity.index)))


def reference_yearly_returns(strategy: pd.Series, benchmark: pd.Series) -> list[dict]:
    rows = []
    previous = (float(strategy.iloc[0]), float(benchmark.iloc[0]))
    for year, ends in pd.DataFrame({"s": strategy, "b": benchmark}).groupby(strategy.index.year).last().iterrows():
        rows.append({"year": int(year), "strategy": finite_or_none(ends["s"] / previous[0] - 1) if previous[0] else None,
                     "benchmark": finite_or_none(ends["b"] / previous[1] - 1)})
        previous = (float(ends["s"]), float(ends["b"]))
    return rows


def same_number(new, old) -> bool:
    """İki sonuç da aynı türde ve bit bit aynı (ikisi de tanımsızsa aynı sayılır)."""
    if type(new) is not float or type(old) is not float:
        return False
    return (math.isnan(new) and math.isnan(old)) or bits(new) == bits(old)


def quiet(measure, first, second) -> tuple:
    """`outcome`, uyarıları göstermeden (uyarılar ayrı testte karşılaştırılır)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return outcome(measure, first, second)


def same_outcome(new: tuple, old: tuple, same) -> bool:
    """`outcome` çıktıları: ikisi de sonuçsa `same` ile, ikisi de hataysa hatanın türü ve metniyle karşılaştırılır."""
    if new[0] != old[0]:
        return False
    return new[1:] == old[1:] if old[0] == "hata" else same(new[1], old[1])


def same_rows(new, old) -> bool:
    return exact(new) == exact(old)


# ---------- 1. Sortino bit bit aynı ----------

@pytest.mark.parametrize("seed", range(300))
def test_random_curves_get_a_bit_identical_sortino(seed):
    equity, cash = random_case(seed)
    assert same_number(sortino(equity, cash), reference_sortino(equity, cash))


def test_random_curves_cover_defined_and_undefined_ratios_with_and_without_cash():
    found = Counter()
    for seed in range(300):
        equity, cash = random_case(seed)
        found[cash is None, math.isnan(reference_sortino(equity, cash))] += 1
    assert found[True, False] >= 100 and found[False, False] >= 100  # tanımlı oran: nakitsiz ve nakitle
    assert found[True, True] + found[False, True] >= 1  # kayıplı günü olmayan kısa eğri: tanımsız


def sortino_cases() -> dict[str, tuple]:
    """G-1086'nın olağan dışı eğrileri ve Sortino'ya özgü olanlar (kayıp yok, tek kayıp, nakitle aynı giden eğri)."""
    base = curve(400)
    cash = cash_for(base)
    rising = pd.Series(100.0 * np.cumprod(np.full(400, 1.001)), index=base.index)
    one_loss = with_values(rising, 200, float(rising.iloc[199]) * 0.9)
    like_cash = pd.Series(100.0 * np.cumprod(1.0 + cash.to_numpy()), index=base.index)
    holed = pd.DatetimeIndex(base.index.to_series().reset_index(drop=True).where(np.arange(400) != 150))  # 150. günün tarihi yok
    return {
        **odd_cases(),
        "hep yukselen egri": (rising, None),
        "hep yukselen egri nakitle": (rising, cash),
        "tek kayipli gun": (one_loss, None),
        "tek kayipli gun nakitle": (one_loss, cash),
        "nakitle ayni giden egri": (like_cash, cash),
        "nakitte duran egri sabit faizle": (pd.Series(100.0 * 1.0002 ** np.arange(400), index=base.index),
                                            pd.Series(0.0002, index=base.index)),
        "nakitte yalniz ilk gun bos": (base, with_values(cash, 0, np.nan)),  # ilk günün nakit getirisi kullanılmaz
        "nakitte son gun bos": (base, with_values(cash, -1, np.nan)),
        "nakitte ikinci gun bos": (base, with_values(cash, 1, np.nan)),
        "nakit cok buyuk": (base, with_values(cash, 100, 1e308)),
        "nakit eksi sonsuz": (base, with_values(cash, 100, -np.inf)),
        "dort gun": (base.iloc[:4], cash.iloc[:4]),
        "uc gun nakitsiz": (base.iloc[:3], None),
        "haftalik egri": (base.iloc[::5], cash.iloc[::5]),
        "her gun acik piyasa": (pd.Series(base.to_numpy(), index=pd.date_range("2020-01-01", periods=400, tz="UTC")), None),
        "saat dilimsiz saniye birimli": (pd.Series(base.to_numpy(), index=base.index.tz_localize(None).as_unit("s")), None),
        "eksi degerli temiz egri": (-base, None),
        "sifirdan gecen egri": (base - float(base.iloc[200]), cash),
        "iki gun dusen": (pd.Series([100.0, 90.0], index=base.index[:2]), None),
        "uc gun dusen": (pd.Series([100.0, 90.0, 80.0], index=base.index[:3]), cash.iloc[:3]),
        "uc gun tek kayip": (pd.Series([100.0, 90.0, 95.0], index=base.index[:3]), None),
        "tasan toplam": (pd.Series([1e-305, 1e3, 9e2, 1e-305, 1e3, 5e2], index=base.index[:6]), None),
        "tasan kayip karesi": (pd.Series([1.0, 2.0, 1.0, 2.0], index=base.index[:4]),
                               pd.Series([0.0, 1e200, 1e200, 0.0], index=base.index[:4])),
        "tasan kayip toplami": (pd.Series([1.0, 2.0, 1.0, 2.0, 1.0, 2.0], index=base.index[:6]),  # kareler sonlu, toplamı değil
                                pd.Series([0.0, 1.2e154, 1.2e154, 1.2e154, 0.0, 0.0], index=base.index[:6])),
        "gunu eksik dizin nakitli": (pd.Series(base.to_numpy(), index=holed), pd.Series(cash.to_numpy(), index=holed.copy())),
        "nakit bos deger tutabilen tip": (base, cash.astype("Float64")),
        "nakit bos deger tutabilen tipte bos gun": (base, cash.astype("Float64").mask(np.arange(400) == 100)),
        "nakit tam sayi bir": (base, pd.Series(1, index=base.index)),
        "nakit mantiksal": (base, pd.Series(np.arange(400) % 7 == 0, index=base.index)),
    }


@pytest.mark.parametrize("name", list(sortino_cases()))
def test_odd_inputs_give_the_same_sortino_or_the_same_error(name):
    equity, cash = sortino_cases()[name]
    new, old = quiet(sortino, equity, cash), quiet(reference_sortino, equity, cash)
    assert same_outcome(new, old, same_number), (new, old)


@pytest.mark.parametrize("name", list(sortino_cases()))
def test_odd_inputs_raise_the_same_sortino_warnings(name):
    equity, cash = sortino_cases()[name]
    assert warnings_of(sortino, equity, cash) == warnings_of(reference_sortino, equity, cash)


def test_odd_sortino_inputs_cover_results_undefined_ratios_and_errors():
    kinds = Counter()
    for equity, cash in sortino_cases().values():
        found = quiet(reference_sortino, equity, cash)
        kinds["hata" if found[0] == "hata" else "tanımsız" if isinstance(found[1], float) and math.isnan(found[1]) else "sayı"] += 1
    assert kinds["hata"] >= 8 and kinds["tanımsız"] >= 8 and kinds["sayı"] >= 20, kinds


def test_a_cash_series_that_misses_a_day_is_still_refused():
    equity = curve(300)
    for cash in (cash_for(equity).iloc[:-1], with_values(cash_for(equity), 100, np.nan), cash_for(equity).iloc[::2]):
        with pytest.raises(ValueError, match="bütün günlerini kapsamalı"):
            sortino(equity, cash)


# ---------- 2. Yıllık getiriler bit bit aynı ----------

ZONES = [None, "UTC", "Europe/Istanbul", "America/New_York"]


def random_pair(seed: int) -> tuple[pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    count = int(rng.choice([1, 2, 3, 5, 30, 200, 260, 261, 262, 700, 2520, 6500]))
    start = pd.Timestamp("1999-12-20") + pd.Timedelta(days=int(rng.integers(0, 400)))
    if seed % 5 == 3:  # gün damgası gece yarısı değil: yıl, eğrinin kendi saat dilimindeki yıldır
        start += pd.Timedelta(hours=int(rng.integers(1, 24)))
    zone = ZONES[seed % 4]
    days = pd.date_range(start, periods=count, freq="D" if seed % 3 == 0 else "B", tz="UTC" if zone else None)
    days = (days.tz_convert(zone) if zone else days).as_unit(["us", "ns", "s"][seed % 7 % 3])
    strategy = pd.Series(100 * np.cumprod(1 + rng.normal(0.0004, float(rng.choice([0.0005, 0.012, 0.04])), count)), index=days)
    values = 100 * np.cumprod(1 + rng.normal(0.0003, 0.011, count))
    if seed % 6 == 0:  # arada işlem yok: eğri yıl sonunu da kapsayacak kadar yerinde sayar
        flat = strategy.to_numpy().copy()
        first = int(rng.integers(0, count))
        flat[first:first + count // 2 + 1] = flat[first]
        strategy = pd.Series(flat, index=days)
    return strategy, pd.Series(values, index=days if seed % 2 else days.copy())


@pytest.mark.parametrize("seed", range(300))
def test_random_pairs_get_bit_identical_yearly_returns(seed):
    strategy, benchmark = random_pair(seed)
    new, old = yearly_returns(strategy, benchmark), reference_yearly_returns(strategy, benchmark)
    assert same_rows(new, old), (new, old)


def test_random_pairs_cover_short_and_long_curves_every_zone_and_years_that_differ_by_zone():
    years, zones, shifted = Counter(), set(), 0
    for seed in range(300):
        strategy, benchmark = random_pair(seed)
        rows = reference_yearly_returns(strategy, benchmark)
        years[min(len(rows), 3)] += 1
        zones.add(str(strategy.index.tz))
        if strategy.index.tz is not None:
            shifted += list(strategy.index.year) != list(strategy.index.tz_convert("UTC").year)
        assert all(type(row["strategy"]) is float and type(row["benchmark"]) is float for row in rows)
    assert years[1] >= 30 and years[2] >= 30 and years[3] >= 60 and len(zones) == 4
    assert shifted >= 10  # yılı UTC'ye göre değil, kendi saat dilimine göre sayılan eğriler


def year_end(days: pd.DatetimeIndex, year: int) -> int:
    return int(np.flatnonzero(np.asarray(days.year) == year)[-1])


def odd_pairs() -> dict[str, tuple]:
    base = curve(700)  # 2000-01-03'ten 700 iş günü: 2000, 2001 ve 2002'nin bir kısmı
    other = pd.Series(curve(700, seed=9).to_numpy(), index=base.index)
    days = base.index
    end_2000, end_2001 = year_end(days, 2000), year_end(days, 2001)
    all_2001 = np.asarray(days.year) == 2001
    shuffled = np.random.default_rng(5).permutation(len(base))
    repeated = days[:350].append(days[:350])
    holed = days.to_series().reset_index(drop=True).where(np.arange(700) != 300)  # 300. günün tarihi yok
    apart = lambda series, index: pd.Series(series.to_numpy(), index=index)  # noqa: E731
    return {
        "bos": (base.iloc[:0], other.iloc[:0]),
        "tek gun": (base.iloc[:1], other.iloc[:1]),
        "iki gun": (base.iloc[:2], other.iloc[:2]),
        "tek yil": (base.iloc[:200], other.iloc[:200]),
        "yilin son gunu biter": (base.iloc[:end_2000 + 1], other.iloc[:end_2000 + 1]),
        "yilin ilk gunu biter": (base.iloc[:end_2000 + 2], other.iloc[:end_2000 + 2]),
        "strateji ortada bos": (with_values(base, 300, np.nan), other),
        "strateji yil sonunda bos": (with_values(base, end_2000, np.nan), other),
        "strateji bir yil boyunca bos": (with_values(base, all_2001, np.nan), other),
        "strateji ilk gun bos": (with_values(base, 0, np.nan), other),
        "strateji son gun bos": (with_values(base, -1, np.nan), other),
        "karsilastirma yil sonunda bos": (base, with_values(other, end_2001, np.nan)),
        "karsilastirma ilk gun bos": (base, with_values(other, 0, np.nan)),
        "ikisi de hep bos": (with_values(base, slice(None), np.nan), with_values(other, slice(None), np.nan)),
        "strateji sifirdan baslar": (with_values(base, 0, 0.0), other),
        "karsilastirma sifirdan baslar": (base, with_values(other, 0, 0.0)),
        "strateji yil sonunda sifir": (with_values(base, end_2000, 0.0), other),
        "karsilastirma yil sonunda sifir": (base, with_values(other, end_2000, 0.0)),
        "karsilastirma iki yil sonunda sifir": (base, with_values(with_values(other, end_2000, 0.0), end_2001, 0.0)),
        "strateji sifirda biter": (with_values(base, slice(400, None), 0.0), other),
        "eksi degerler": (-base, -other),
        "strateji yil sonunda sonsuz": (with_values(base, end_2000, np.inf), other),
        "karsilastirma ilk gun sonsuz": (base, with_values(other, 0, np.inf)),
        "tasan oran": (with_values(with_values(base, 0, 1e-300), end_2000, 1e300), other),
        "cok kucuk degerler": (base * 1e-300, other * 1e-300),
        "strateji tam sayi": (pd.Series(np.arange(100, 800), index=days), other),
        "karsilastirma tam sayi": (base, pd.Series(np.arange(100, 800), index=days)),
        "strateji float32": (base.astype("float32"), other),
        "karsilastirma float32": (base, other.astype("float32")),
        "strateji nesne tipli": (base.astype(object), other),
        "karsilastirma bos deger tutabilen tip": (base, other.astype("Float64")),
        "karsilastirma bir gun kisa": (base, other.iloc[:-1]),
        "karsilastirma ilk gunu eksik": (base, other.iloc[1:]),
        "strateji bir gun kisa": (base.iloc[:-1], other),
        "karsilastirma seyrek": (base, other.iloc[::2]),
        "karsilastirma baska gunlerde": (base, apart(other, days + pd.Timedelta(days=1))),
        "karsilastirma baska sirada": (base, other.iloc[shuffled]),
        "ikisi de sirasiz": (base.iloc[shuffled], other.iloc[shuffled]),
        "azalan gunler": (base.iloc[::-1], other.iloc[::-1]),
        "tekrarli gunler": (apart(base, repeated), apart(other, repeated)),
        "ayni gun iki kez art arda": (apart(base, days[:1].append(days[:-1])), apart(other, days[:1].append(days[:-1]))),
        "sira numarali gunler": (base.reset_index(drop=True), other.reset_index(drop=True)),
        "gunu eksik dizin": (apart(base, pd.DatetimeIndex(holed)), apart(other, pd.DatetimeIndex(holed))),
        "metin gunler": (apart(base, days.strftime("%Y-%m-%d")), apart(other, days.strftime("%Y-%m-%d"))),
        "saat dilimsiz": (apart(base, days.tz_localize(None)), apart(other, days.tz_localize(None))),
        "saat dilimsiz gunu eksik": (apart(base, pd.DatetimeIndex(holed).tz_localize(None)),
                                     apart(other, pd.DatetimeIndex(holed).tz_localize(None))),
        "karsilastirma saat dilimsiz": (base, apart(other, days.tz_localize(None))),
        "karsilastirma baska saat diliminde": (base, apart(other, days.tz_convert("Europe/Istanbul"))),
        "strateji baska saat diliminde": (apart(base, days.tz_convert("America/New_York")), other),
        "karsilastirma saniye birimli": (base, apart(other, days.as_unit("s"))),
        "adli seriler": (base.rename("strateji"), other.rename("al-tut")),
        "donem dizinli": (apart(base, days.tz_localize(None).to_period("D")), apart(other, days.tz_localize(None).to_period("D"))),
        "karsilastirma ayri ama esit gunlerde": (base, apart(other, days.copy())),
        "liste": (base.tolist(), other.tolist()),
        "dizi": (base.to_numpy(), other.to_numpy()),
        "karsilastirma dizi": (base, other.to_numpy()),
        "karsilastirma liste": (base, other.tolist()),
        "karsilastirma sayi": (base, 100.0),
        "tablo": (base.to_frame("s"), other.to_frame("b")),
    }


@pytest.mark.parametrize("name", list(odd_pairs()))
def test_odd_pairs_give_the_same_yearly_returns_or_the_same_error(name):
    strategy, benchmark = odd_pairs()[name]
    new, old = quiet(yearly_returns, strategy, benchmark), quiet(reference_yearly_returns, strategy, benchmark)
    assert same_outcome(new, old, same_rows), (new, old)


@pytest.mark.parametrize("name", list(odd_pairs()))
def test_odd_pairs_raise_the_same_warnings(name):
    strategy, benchmark = odd_pairs()[name]
    assert warnings_of(yearly_returns, strategy, benchmark) == warnings_of(reference_yearly_returns, strategy, benchmark)


def test_odd_pairs_cover_errors_missing_values_and_warnings():
    errors = blanks = warned = 0
    for strategy, benchmark in odd_pairs().values():
        found = quiet(reference_yearly_returns, strategy, benchmark)
        errors += found[0] == "hata"
        blanks += found[0] == "sonuc" and any(row["strategy"] is None or row["benchmark"] is None for row in found[1])
        warned += bool(warnings_of(reference_yearly_returns, strategy, benchmark))
    assert errors >= 8 and blanks >= 10 and warned >= 3, (errors, blanks, warned)


def test_first_year_starts_from_the_first_value_and_later_years_from_the_previous_year_end():
    days = pd.DatetimeIndex(["2020-06-01", "2020-12-31", "2021-01-04", "2021-12-31", "2022-03-01"])
    strategy, benchmark = pd.Series([100.0, 110.0, 99.0, 121.0, 60.5], index=days), pd.Series([50.0, 100.0, 80.0, 50.0, 75.0], index=days)
    assert yearly_returns(strategy, benchmark) == [
        {"year": 2020, "strategy": pytest.approx(0.10), "benchmark": 1.0},
        {"year": 2021, "strategy": pytest.approx(0.10), "benchmark": -0.5},
        {"year": 2022, "strategy": -0.5, "benchmark": 0.5}]


def test_years_that_go_back_are_still_grouped_by_the_table(monkeypatch):
    """Sıralı günlerde yıl geri gitmez; gitseydi (sıra dışı bir takvim) aynı yılın günleri yine tek satırda toplanırdı."""
    strategy, benchmark = odd_pairs()["saat dilimsiz"]
    years = np.asarray(strategy.index.year).copy()
    years[100:200] += 5  # 2000, 2005, 2000, 2001, 2002
    monkeypatch.setattr(pd.DatetimeIndex, "year", property(lambda self: pd.Index(years[:len(self)])))
    new, old = yearly_returns(strategy, benchmark), reference_yearly_returns(strategy, benchmark)
    assert same_rows(new, old) and [row["year"] for row in new] == [2000, 2001, 2002, 2005]


# ---------- 3. Yapılan iş ----------

@pytest.mark.parametrize("how", ["nakitsiz", "ayni", "esit"])
def test_clean_curve_gets_its_sortino_without_a_pandas_step(how):
    equity = curve(6300)
    cash = None if how == "nakitsiz" else cash_for(equity, how=how)
    new = pandas_steps(lambda: sortino(equity, cash))
    old = pandas_steps(lambda: reference_sortino(equity, cash))
    assert sum(new.values()) == 0, new
    assert old["pct_change"] == 1 and old["dropna"] == 1 and old["mean"] == 2 and old["reindex"] == (cash is not None), old


def test_a_three_day_curve_already_takes_the_short_path():
    equity, cash = sortino_cases()["uc gun dusen"]
    assert sum(pandas_steps(lambda: sortino(equity, cash)).values()) == 0 and not math.isnan(sortino(equity, cash))


@pytest.mark.parametrize("name", ["ortada bos", "nakit baska sirada", "float32 egri", "tekrarli gunler nakitli", "nakit float32"])
def test_curve_outside_the_rule_still_takes_the_old_careful_steps(name):
    equity, cash = odd_cases()[name]
    steps = pandas_steps(lambda: quiet(sortino, equity, cash))
    assert steps["pct_change"] == 1 and steps["dropna"] == 1, steps


def table_steps(run) -> Counter:
    """`run` çalışırken iki eğriden kaç tablo kuruldu, kaç gruplama ve satır gezme yapıldı."""
    seen: Counter = Counter()
    with pytest.MonkeyPatch.context() as patch:
        for name in ("__init__", "groupby", "iterrows"):
            real = getattr(pd.DataFrame, name)

            def counting(self, *args, _real=real, _name=name, **kwargs):
                seen[_name] += 1
                return _real(self, *args, **kwargs)

            patch.setattr(pd.DataFrame, name, counting)
        run()
    return seen


LONG_PAIRS = [seed for seed in range(60) if len(random_pair(seed)[0]) >= 200][:12]


@pytest.mark.parametrize("seed", LONG_PAIRS)
def test_clean_pair_gets_its_yearly_returns_without_building_a_table(seed):
    strategy, benchmark = random_pair(seed)
    new = table_steps(lambda: yearly_returns(strategy, benchmark))
    old = table_steps(lambda: reference_yearly_returns(strategy, benchmark))
    assert sum(new.values()) == 0, new
    assert old == {"__init__": 1, "groupby": 1, "iterrows": 1}, old


def test_long_pairs_cover_every_zone_unit_and_day_kind():
    pairs = [random_pair(seed)[0].index for seed in LONG_PAIRS]
    assert {str(days.tz) for days in pairs} == {str(zone) for zone in ZONES} and {days.unit for days in pairs} == {"us", "ns", "s"}
    assert {seed % 3 == 0 for seed in LONG_PAIRS} == {True, False}  # her gün açık piyasa ve iş günleri


@pytest.mark.parametrize("name", ["strateji ortada bos", "karsilastirma yil sonunda bos", "karsilastirma baska sirada",
                                  "strateji float32", "tekrarli gunler", "azalan gunler", "karsilastirma tam sayi",
                                  "karsilastirma bir gun kisa", "ikisi de sirasiz", "saat dilimsiz gunu eksik", "donem dizinli"])
def test_pair_outside_the_rule_still_goes_through_the_table(name):
    strategy, benchmark = odd_pairs()[name]
    assert table_steps(lambda: quiet(yearly_returns, strategy, benchmark))["groupby"] == 1


# ---------- 4. Girdiler değişmez ----------

@pytest.mark.parametrize("name", ["temiz", "ortada bos", "nakit baska sirada", "sifirdan gecen egri"])
def test_sortino_leaves_the_given_series_untouched(name):
    equity, cash = (curve(400), cash_for(curve(400))) if name == "temiz" else sortino_cases()[name]
    before = equity.copy(deep=True), cash.copy(deep=True)
    quiet(sortino, equity, cash)
    pd.testing.assert_series_equal(equity, before[0], check_exact=True)
    pd.testing.assert_series_equal(cash, before[1], check_exact=True)


@pytest.mark.parametrize("name", ["temiz", "strateji yil sonunda bos", "karsilastirma baska sirada", "karsilastirma yil sonunda sifir"])
def test_yearly_returns_leave_the_given_series_untouched(name):
    strategy, benchmark = random_pair(11) if name == "temiz" else odd_pairs()[name]
    before = strategy.copy(deep=True), benchmark.copy(deep=True)
    quiet(yearly_returns, strategy, benchmark)
    pd.testing.assert_series_equal(strategy, before[0], check_exact=True)
    pd.testing.assert_series_equal(benchmark, before[1], check_exact=True)


# ---------- 5. Değerlendirme, atölye ve toplu test ----------

def use_old_code(monkeypatch) -> Counter:
    """Uygulamanın bütün yolları eski iki işlevi kullansın (ad, onu alan her modülde değişir); çağrıları sayar."""
    calls: Counter = Counter()

    def counting(name, function):
        def run(*args, **kwargs):
            calls[name] += 1
            return function(*args, **kwargs)
        return run

    olds = {"sortino": (basic.sortino, counting("sortino", reference_sortino)),
            "yearly_returns": (evaluate.yearly_returns, counting("yearly_returns", reference_yearly_returns))}
    for module_name, module in list(sys.modules.items()):
        if module_name.startswith("vela."):
            for name, (current, old) in olds.items():
                if getattr(module, name, None) is current:
                    monkeypatch.setattr(module, name, old)
    return calls


def test_the_switch_to_the_old_code_reaches_every_module(monkeypatch):
    use_old_code(monkeypatch)
    holders = [name for name, module in sys.modules.items() if name.startswith("vela.")
               and (getattr(module, "sortino", None) is sortino or getattr(module, "yearly_returns", None) is yearly_returns)]
    assert holders == [] and metrics.sortino is not sortino, holders


@pytest.mark.parametrize("cash_first", [True, False])
@pytest.mark.parametrize("name", CASES)
def test_evaluation_equals_the_one_with_the_old_code(monkeypatch, name, cash_first):
    """Atölyedeki gibi iki ölçüm: asıl ölçüm (bütün bölümler) ve öteki nakit varsayımıyla karşılaştırma."""
    args, options, cash = CASES[name]
    extras = [{"cash_returns": cash}, {}] if cash_first else [{}, {"cash_returns": cash}]
    runs = list(zip(extras, ((), COMPARISON_SKIPS)))
    new = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    calls = use_old_code(monkeypatch)
    old = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    assert calls == {"sortino": 4, "yearly_returns": 1}  # strateji ve al-tut, iki ölçümde; yıllık tablo yalnız asıl ölçümde
    assert exact(new) == exact(old)
    assert new[0]["metrics"]["sortino"] is not None and len(new[0]["details"]["yearly"]) >= 2


@pytest.mark.parametrize("name", CASES)
def test_curves_of_an_evaluation_take_the_short_path(monkeypatch, name):
    """Değerlendirmenin kendi ürettiği eğriler kuralın içindedir: eski adımlar hiç çalışmaz."""
    args, options, cash = CASES[name]

    def steps() -> tuple[Counter, Counter]:
        tables: list[Counter] = []
        series = pandas_steps(lambda: tables.append(table_steps(lambda: evaluate_candidate(*args, **options, cash_returns=cash))))
        return series, tables[0]

    new_series, new_tables = steps()
    use_old_code(monkeypatch)
    old_series, old_tables = steps()
    assert old_series["pct_change"] - new_series["pct_change"] == 2 and old_series["dropna"] - new_series["dropna"] == 2
    assert old_series["reindex"] - new_series["reindex"] >= 2 and old_series["isna"] - new_series["isna"] == 2  # nakit günlere hizalanmaz
    assert old_tables["groupby"] - new_tables["groupby"] == 1 and old_tables["iterrows"] - new_tables["iterrows"] == 1


@pytest.mark.parametrize("cash", ["rate", "none"])
@pytest.mark.parametrize("code,symbols", [(PLAIN, ["^NDX", "AAPL"]), (OPENING, ["^NDX", "AAPL"]), (PLAIN, ["THYAO.IS", "AAPL"]),
                                          (None, ["^NDX", "AAPL"])])  # kod verilmezse: katmanlı strateji
def test_workshop_answer_equals_the_one_with_the_old_code(monkeypatch, layer_client, code, symbols, cash):  # noqa: F811
    body = {"symbols": symbols, "assumptions": {"cash": cash}, **({} if code is None else {"code": code})}
    new = workshop(layer_client, **body)
    calls = use_old_code(monkeypatch)
    old = workshop(layer_client, **body)
    assert calls == {"sortino": 2 if code is None else 4, "yearly_returns": 1} and exact(new) == exact(old)  # katmanlıda karşılaştırma yok
    assert new["benchmark"]["sortino"] is not None and len(new["details"]["yearly"]) >= 2


def test_workshop_answer_with_orders_in_code_equals_the_one_with_the_old_code(monkeypatch, order_client):  # noqa: F811
    def result() -> dict:
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]
        return candidate["result"]

    new = result()
    calls = use_old_code(monkeypatch)
    assert exact(new) == exact(result()) and calls == {"sortino": 4, "yearly_returns": 1}


@pytest.mark.parametrize("body", [{}, {"assumptions": {"execution": "next_open", "cash": "none"}}, {"cross": True}])
def test_batch_answer_equals_the_one_with_the_old_code(monkeypatch, index_client, body):  # noqa: F811
    new = batch(index_client, **body)
    calls = use_old_code(monkeypatch)
    old = batch(index_client, **body)
    assert calls["sortino"] >= 2 * len(new["rows"]) >= 4 and exact(new) == exact(old)  # her sembolde strateji ve al-tut
    assert new["summary"]["portfolio"]["sortino"] is not None and any(row.get("sortino") is not None for row in new["rows"])
