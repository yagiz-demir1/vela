"""G-1291 (7. hız turu, 11. parça): aday değerlendirmesinin her seferinde yinelenen üç sabit işi.

Atölye araması her adayı ayrı değerlendirir; tek sembolde bir değerlendirmenin yarısı strateji hesabı değil, her
adayda aynı kalan işlerdi (ölçüm 25.12.2026, 6.500 gün, tek sembol, değerlendirme başına):

- Haftalık eğri (`weekly_points`, üç eğri): tablo gruplaması ve hafta başına bir tarih nesnesi. Sıralı, saat dilimsiz
  günlerde hafta (pazar günü biter) tam sayıyla bulunur.
- Kayan pencereler: `walk_forward_splits` yılları pencere başına dört kez yeniden çıkarıyordu; pencerenin getirisi
  için her seferinde tek günlük bir dizin kurulup aranıyordu. Yıllar bir kez çıkarılır, günün yeri doğrudan sorulur.
- Dönem enflasyonu (`inflation_between`): her adayda kataloğu ve 20 seri dosyasının hepsini yeniden okuyordu. Aynı
  günler ve değişmemiş dosyalar için sonuç bellekten gelir.

Eski hesaplar bu dosyada `reference_*` olarak durur. Ölçülenler:

1. Sonuç eskisiyle bit bit aynı (rastgele eğriler, günlük ve saatlik, dört zaman birimi, boş değerli, 1970 öncesi).
2. Olağan dışı girdide (sırasız, saat dilimli, günü eksik, başka türde eğri; yinelenen ya da eksik günlü eğri; bozuk
   ya da eksik dosya) sonuç ya da hata eskisiyle aynı, uyarılar da.
3. İş sayısı: temiz eğride tablo gruplaması yapılmaz; yıllar bir kez çıkarılır; pencere getirisi için dizin kurulmaz;
   aynı dönemin enflasyonu ikinci kez sorulunca dosya okunmaz, dosya değişince yeniden okunur.
"""

import os
import struct
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import macro
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.metrics import finite_or_none
from vela.research import evaluate
from vela.research.evaluate import TEST_YEARS, TRAIN_YEARS, beats, evaluate_candidate, portfolio_weights, weekly_points
from vela.validation.walkforward import walk_forward_splits
from vela.web import real_returns
from vela.web.real_returns import MAX_STALE_DAYS, SERIES_BY_CURRENCY, inflation_between


# ---------- eski hesaplar (ana dalın 190653c kodu) ----------

def reference_weekly_points(equity):
    weekly = equity.resample("W").last().dropna()
    times = pd.DatetimeIndex(weekly.index)
    times = times.tz_localize("UTC") if times.tz is None else times.tz_convert("UTC")
    return [{"time": int(t.timestamp()), "value": float(v)} for t, v in zip(times, weekly.to_numpy())]


def reference_walk_forward_splits(index, train_years=3, test_years=1, step_years=1, anchored=False):
    if index.empty:
        return []
    splits = []
    min_year = index.min().year
    max_year = index.max().year
    start_year = min_year
    train_end_year = min_year + train_years - 1
    while True:
        test_end_year = train_end_year + test_years
        if test_end_year > max_year:
            break
        train_idx = index[(index.year >= start_year) & (index.year <= train_end_year)]
        test_idx = index[(index.year > train_end_year) & (index.year <= test_end_year)]
        if not train_idx.empty and not test_idx.empty:
            splits.append((train_idx, test_idx))
        train_end_year += step_years
        if not anchored:
            start_year += step_years
    return splits


def reference_period_return(equity, dates):
    position = equity.index.get_indexer([dates[0]])[0]
    start = equity.iloc[position - 1] if position > 0 else equity.iloc[0]
    if start == 0:
        return 0.0
    return float(equity.loc[dates[-1]] / start - 1)


def reference_windows(index, strategy, benchmark):
    windows = []
    for _, test in reference_walk_forward_splits(index, train_years=TRAIN_YEARS, test_years=TEST_YEARS):
        if len(test) == 0:
            continue
        strategy_return = reference_period_return(strategy, test)
        benchmark_return = reference_period_return(benchmark, test)
        windows.append({"start": test[0].date().isoformat(), "end": test[-1].date().isoformat(),
                        "strategy": strategy_return, "benchmark": benchmark_return,
                        "beat": beats(strategy_return, benchmark_return)})
    return windows


def reference_inflation_between(start, end, currency):
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    name = SERIES_BY_CURRENCY.get(currency)
    if name is None:
        return None, f"Reel getiri hesaplanmadı: {currency} için enflasyon serisi tanımlı değil."
    try:
        frame = macro.load_series(name)
    except KeyError:
        return None, "Reel getiri hesaplanmadı: enflasyon verisi henüz indirilmedi."
    except ValueError as exc:
        return None, f"Reel getiri hesaplanmadı: enflasyon dosyası okunamadı ({exc})."
    if frame.empty:
        return None, "Reel getiri hesaplanmadı: enflasyon verisi boş."
    first_published, last_published = frame["published"].min(), frame["published"].max()
    last_period = frame["period"].iloc[-1].date().isoformat()
    if start < first_published:
        return None, (f"Reel getiri hesaplanmadı: enflasyon verisi {first_published.date().isoformat()} tarihinde "
                      "başlıyor; test daha erken başlıyor.")
    if end > last_published + pd.Timedelta(days=MAX_STALE_DAYS):
        return None, (f"Reel getiri hesaplanmadı: enflasyon verisi {last_period} döneminde bitiyor; test "
                      f"{end.date().isoformat()} tarihine kadar sürüyor.")
    prices = macro.as_of(frame, pd.DatetimeIndex([start, end]))
    titles = {item["name"]: item["title"] for item in macro.list_series()}
    return {"series": name, "title": titles.get(name, name), "last_period": last_period,
            "inflation": finite_or_none(prices.iloc[1] / prices.iloc[0] - 1)}, None


# ---------- karşılaştırma araçları ----------

def exact(value):
    """Karşılaştırılacak hâl: ondalık sayı bitleriyle (0.1 + 0.2 ile 0.3 ayrı), her değer türüyle birlikte."""
    if isinstance(value, float):
        return type(value).__name__, struct.pack("<d", value)
    if isinstance(value, dict):
        return "dict", [(key, exact(item)) for key, item in value.items()]
    if isinstance(value, (list, tuple)):
        return type(value).__name__, [exact(item) for item in value]
    return type(value).__name__, value


def outcome(function, *args, **kwargs):
    """Sonuç ya da hata (türü ve metni) ve verilen uyarılar."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = ("sonuç", exact(function(*args, **kwargs)))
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


# ---------- 1. haftalık eğri ----------

CURVE_KINDS = ("iş günleri", "saatlik", "yinelenen günler", "rastgele saniyeler", "seyrek")


def curve(kind: str, seed: int, unit: str, missing: float) -> pd.Series:
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 400))
    if kind == "iş günleri":
        index = pd.bdate_range(pd.Timestamp("1960-01-01") + pd.Timedelta(days=int(rng.integers(0, 40_000))), periods=n)
    elif kind == "saatlik":
        first = pd.Timestamp("1969-12-20") + pd.Timedelta(hours=int(rng.integers(0, 400_000)))
        index = pd.date_range(first, periods=n, freq=f"{int(rng.integers(1, 30))}h")
    elif kind == "yinelenen günler":
        index = pd.DatetimeIndex(pd.to_datetime(np.sort(rng.integers(-3_000, 30_000, n)), unit="D"))
    elif kind == "rastgele saniyeler":
        index = pd.DatetimeIndex(pd.to_datetime(np.sort(rng.integers(-10**9, 2 * 10**9, n)), unit="s"))
    else:
        index = pd.date_range("1999-01-01", periods=n, freq=("W", "ME", "3D", "W-FRI")[seed % 4])
    values = np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    values[rng.random(n) < missing] = np.nan
    return pd.Series(values, index=index.as_unit(unit))


@pytest.mark.parametrize("unit", ["ns", "us", "ms", "s"])
@pytest.mark.parametrize("kind", CURVE_KINDS)
def test_weekly_points_equal_the_table_version(kind, unit, monkeypatch):
    curves = [curve(kind, seed, unit, missing) for seed in range(12) for missing in (0.0, 0.1, 0.5, 0.95)]
    expected = [exact(reference_weekly_points(equity)) for equity in curves]
    monkeypatch.setattr(pd.Series, "resample", None)  # hızlı yol: tablo gruplaması çağrılırsa hata verir
    assert [exact(weekly_points(equity)) for equity in curves] == expected


def test_weekly_points_of_25_years_end_on_sundays():
    days = pd.bdate_range("2000-01-03", periods=6_500)
    equity = pd.Series(np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, len(days)))), index=days)
    points = weekly_points(equity)
    assert exact(points) == exact(reference_weekly_points(equity))
    assert len(points) == 1_300
    assert all(pd.Timestamp(point["time"], unit="s").dayofweek == 6 for point in points)
    assert points[0] == {"time": int(pd.Timestamp("2000-01-09", tz="UTC").timestamp()), "value": float(equity.iloc[4])}


def unusual_curves() -> dict[str, pd.Series]:
    days = pd.bdate_range("2021-03-01", periods=60)
    values = np.linspace(1.0, 2.0, 60)
    plain = pd.Series(values, index=days)
    hours = pd.date_range("2024-03-01", periods=300, freq="h", tz="America/New_York")
    return {
        "sırasız": plain.iloc[::-1],
        "karışık sıra": plain.sample(frac=1.0, random_state=3),
        "saat dilimli (UTC)": plain.tz_localize("UTC"),
        "saat dilimli (İstanbul)": plain.tz_localize("Europe/Istanbul"),
        "saat dilimli, saatlik": pd.Series(np.arange(300.0), index=hours),
        "günü eksik, ortada": pd.Series(values[:4], index=pd.DatetimeIndex(["2024-01-05", pd.NaT, "2024-01-09", "2024-01-17"])),
        "günü eksik, sonda": pd.Series(values[:2], index=pd.DatetimeIndex(["2024-01-05", pd.NaT])),
        "günü eksik, başta": pd.Series(values[:2], index=pd.DatetimeIndex([pd.NaT, "2024-01-05"])),
        "boş": pd.Series([], dtype=float, index=pd.DatetimeIndex([])),
        "tek gün": plain.iloc[:1],
        "hepsi boş değer": pd.Series(np.nan, index=days),
        "sonsuz değerli": plain.where(plain < 1.5, np.inf),
        "float32": plain.astype(np.float32),
        "tam sayı": pd.Series(np.arange(60), index=days),
        "mantıksal": pd.Series(np.arange(60) % 2 == 0, index=days),
        "nesne türü": plain.astype(object),
        "boş değerli nesne türü": pd.Series([1.0, None, 3.0], index=days[:3], dtype=object),
        "boş değerli Float64": pd.Series([1.0, None, 3.0], index=days[:3], dtype="Float64"),
        "gün dizini değil": pd.Series(values, index=np.arange(60)),
        "dönem dizini": pd.Series(values[:5], index=pd.period_range("2020-01", periods=5, freq="M")),
        "metin günler": pd.Series(values[:3], index=["2024-01-01", "2024-01-02", "2024-01-03"]),
        "en geç günler": pd.Series(values[:3], index=pd.DatetimeIndex(["2262-04-08", "2262-04-09", "2262-04-10"])),
        "en erken günler": pd.Series(values[:2], index=pd.DatetimeIndex(["1677-09-22", "1677-09-23"])),
    }


@pytest.mark.parametrize("name", list(unusual_curves()))
def test_weekly_points_of_unusual_curves_equal_the_old_outcome(name):
    equity = unusual_curves()[name]
    assert outcome(weekly_points, equity) == outcome(reference_weekly_points, equity)


def test_weekly_points_of_a_clean_curve_do_no_table_grouping(monkeypatch):
    calls = counted(monkeypatch, pd.Series, "resample")
    days = pd.bdate_range("2015-01-01", periods=2_000)
    weekly_points(pd.Series(np.linspace(1.0, 3.0, len(days)), index=days))
    assert calls == []
    weekly_points(pd.Series(np.linspace(1.0, 3.0, len(days)), index=days.tz_localize("Europe/Istanbul")))
    assert len(calls) == 1  # saat dilimli eğri eski yoldan gider


# ---------- 2. kayan pencereler ----------

def split_indexes() -> dict[str, pd.DatetimeIndex]:
    days = pd.bdate_range("1999-06-15", "2025-03-20", name="date")
    rng = np.random.default_rng(11)
    return {
        "26 yıl": days,
        "bir yılı eksik": days[days.year != 2008],
        "karışık sıra": days[rng.permutation(len(days))],
        "yinelenen günler": days.append(days[::50]).sort_values(),
        "günü eksik": days[:3_000].insert(100, pd.NaT),
        "saat dilimli": days.tz_localize("Europe/Istanbul"),
        "haftalık": pd.date_range("2001-01-05", "2024-12-27", freq="W-FRI"),
        "iki yıl": pd.bdate_range("2022-02-01", "2023-11-30"),
        "tek gün": pd.DatetimeIndex(["2020-05-05"]),
        "boş": pd.DatetimeIndex([]),
        "saniye birimli": days.as_unit("s"),
        "nanosaniye birimli": days.as_unit("ns"),
    }


SPLIT_SETTINGS = ({}, {"anchored": True}, {"train_years": 2, "test_years": 2}, {"train_years": 1, "step_years": 2},
                  {"train_years": 5, "step_years": 3, "anchored": True}, {"train_years": 40})


@pytest.mark.parametrize("name", list(split_indexes()))
def test_walk_forward_splits_equal_the_old_ones(name):
    index = split_indexes()[name]
    for settings in SPLIT_SETTINGS:
        ours, theirs = walk_forward_splits(index, **settings), reference_walk_forward_splits(index, **settings)
        assert len(ours) == len(theirs)
        for pair, old_pair in zip(ours, theirs):
            for mine, old in zip(pair, old_pair):
                assert type(mine) is type(old) and mine.dtype == old.dtype and mine.equals(old)
                assert mine.freq == old.freq and mine.name == old.name


def test_walk_forward_reads_the_years_once(monkeypatch):
    original = pd.DatetimeIndex.year
    reads = []

    def year(self):
        reads.append(1)
        return original.__get__(self, type(self))

    monkeypatch.setattr(pd.DatetimeIndex, "year", property(year))
    assert len(walk_forward_splits(pd.bdate_range("2000-01-03", periods=6_500))) == 22
    assert len(reads) == 1  # eskisi pencere başına dört kez çıkarıyordu


def curves_and_tests(seed: int, values=None):
    days = pd.bdate_range("2004-03-01", periods=2_600, name="date")
    rng = np.random.default_rng(seed)
    data = np.exp(np.cumsum(rng.normal(0, 0.02, len(days)))) if values is None else values(rng, len(days))
    equity = pd.Series(data, index=days)
    return equity, [test for _, test in reference_walk_forward_splits(days, train_years=TRAIN_YEARS, test_years=TEST_YEARS)]


def test_period_return_equals_the_table_lookup():
    for seed in range(40):
        equity, tests = curves_and_tests(seed)
        assert len(tests) >= 6
        assert (exact([evaluate._period_return(equity, test) for test in tests])
                == exact([reference_period_return(equity, test) for test in tests]))


def lost_capital(rng, n):
    values = np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    values[int(rng.integers(200, n - 200)):] = 0.0  # sermaye bitti (açığa satış)
    return values


def broken_values(rng, n):
    values = np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    values[rng.integers(0, n, 300)] = rng.choice([np.nan, np.inf, -np.inf, 0.0], 300)
    return values


@pytest.mark.parametrize("values", [lost_capital, broken_values,
                                    lambda rng, n: rng.integers(0, 5, n),  # tam sayı eğri
                                    lambda rng, n: rng.integers(1, 9, n).astype(object)])
def test_period_return_of_unusual_curves_equals_the_old_outcome(values):
    for seed in range(15):
        equity, tests = curves_and_tests(seed, values)
        for test in tests:
            assert outcome(evaluate._period_return, equity, test) == outcome(reference_period_return, equity, test)


def test_period_return_of_unusual_days_equals_the_old_outcome():
    equity, tests = curves_and_tests(1)
    lost = equity.where(equity.index > tests[1][-1], 0.0)  # sermaye üçüncü pencereden önce bitmiş
    curves = {
        "eğri pencerelerden sonra başlıyor": equity.iloc[1_500:],
        "yinelenen günler": pd.concat([equity, equity.iloc[500:502]]).sort_index(),
        "pencerenin son günü eksik": equity.drop(tests[2][-1]),
        "pencerenin ilk günü eksik": equity.drop(tests[2][0]),
        "sermaye bitmiş, pencerenin son günü de eksik": lost.drop(tests[1][-1]),
        "sırasız": equity.iloc[::-1],
        "boş eğri": equity.iloc[:0],
        "tek günlük eğri": equity.iloc[:1],
        "saat dilimli eğri": equity.tz_localize("UTC"),
        "gün dizini olmayan eğri": equity.set_axis(range(len(equity))),
        "metin günlü eğri": equity.set_axis(equity.index.strftime("%Y-%m-%d")),
    }
    seen = set()
    for name, curve_ in curves.items():
        for test in (*tests, tests[0][:0], pd.DatetimeIndex([pd.NaT]), pd.DatetimeIndex(["2001-01-01", "2030-01-01"])):
            ours, theirs = outcome(evaluate._period_return, curve_, test), outcome(reference_period_return, curve_, test)
            assert ours == theirs, name
            seen.add(theirs[0][1] if theirs[0][0] == "hata" else "sonuç")
    assert seen >= {"sonuç", "KeyError", "IndexError", "InvalidIndexError"}


@pytest.mark.parametrize("kind", ["Float64", "float64[pyarrow]", "float32", "int64", "object"])
def test_period_return_of_other_number_kinds_equals_the_old_outcome(kind):
    """Eksik değeri "yok" diye tutan tablo türlerinde eski kod hata verir; sayı dizisinde aynı boşluk NaN olur.
    Bu yüzden hızlı yol sadece düz ondalık (float64) eğride kullanılır."""
    equity, tests = curves_and_tests(2)
    curve_ = (equity.round() if kind == "int64" else equity).astype(kind)
    seen = set()
    for hole in (False, True):
        if hole:
            if kind in ("float32", "int64"):
                continue  # bu türlerde "yok" değeri tutulamaz
            curve_ = curve_.copy()
            curve_.iloc[equity.index.get_loc(tests[1][0]) - 1] = None  # ikinci pencereden önceki günün değeri yok
        for test in tests:
            ours, theirs = outcome(evaluate._period_return, curve_, test), outcome(reference_period_return, curve_, test)
            assert ours == theirs, (kind, hole)
            seen.add(theirs[0][1] if theirs[0][0] == "hata" else "sonuç")
    if kind in ("Float64", "float64[pyarrow]"):
        assert "TypeError" in seen  # "yok" değeri sıfırla karşılaştırılamaz: eski kod burada durur


def universe(seed: int, count: int, years: int = 12):
    days = pd.bdate_range("2010-01-04", periods=years * 261, name="date")
    rng = np.random.default_rng(seed)
    frames, positions = {}, {}
    for number in range(count):
        close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, len(days))))
        frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6},
                             index=days).iloc[number * 400:]
        frames[f"S{number}"] = frame
        positions[f"S{number}"] = (frame["close"].rolling(20).mean() > frame["close"].rolling(80).mean()).astype(float)
    return frames, positions


@pytest.mark.parametrize("count", [1, 3])
def test_candidate_windows_equal_the_old_ones(count):
    frames, positions = universe(count, count)
    closes = align_closes(frames)
    strategy = run_portfolio(closes, portfolio_weights(closes, positions), cost_bps=10.0)["equity"]
    benchmark = run_portfolio(closes, equal_weight(closes), cost_bps=10.0)["equity"]
    windows = evaluate_candidate(frames, positions, 10.0, skip=("stats", "cost", "details", "curves", "without_best"))["windows"]
    assert len(windows) == 10
    assert exact(windows) == exact(reference_windows(closes.index, strategy, benchmark))


def test_period_return_builds_no_one_day_index(monkeypatch):
    equity, tests = curves_and_tests(3)
    expected = [reference_period_return(equity, test) for test in tests]
    holed = equity.drop(tests[0][0])
    lookups = counted(monkeypatch, pd.DatetimeIndex, "get_indexer")
    labels = counted(monkeypatch, pd.Series, "__getitem__")
    assert [evaluate._period_return(equity, test) for test in tests] == expected
    assert lookups == [] and labels == []  # eskisi: pencere başına bir dizin araması
    evaluate._period_return(holed, tests[0])  # günü eksik eğri tablo yolundan gider
    assert len(lookups) == 1


def test_candidate_windows_need_few_index_lookups(monkeypatch):
    frames, positions = universe(7, 2)
    lookups = counted(monkeypatch, pd.DatetimeIndex, "get_indexer")
    result = evaluate_candidate(frames, positions, 10.0, skip=("stats", "cost", "details", "curves", "without_best"))
    assert len(result["windows"]) == 10
    assert len(lookups) <= 4  # eskisi: pencere başına iki arama daha (20)


# ---------- 3. dönem enflasyonu ----------

CATALOG = "name,title,unit,frequency,source\ntufe_tr,Türkiye TÜFE,endeks,aylik,OECD\ncpi_us,ABD TÜFE,endeks,aylik,BLS\n"


def macro_folder() -> Path:
    folder = Path(os.environ["VELA_MAKRO_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_series(name: str, first: str, last: str, monthly: float, catalog: str | None = CATALOG) -> None:
    """Aylık endeks: her ay `monthly` kadar artar; dönemden 45 gün sonra yayımlanır."""
    folder = macro_folder()
    if catalog is not None:
        (folder / "seriler.csv").write_text(catalog, encoding="utf-8")
    periods = pd.date_range(first, last, freq="MS")
    lines = ["period,value,published"] + [
        f"{p.date()},{100 * (1 + monthly) ** i!r},{(p + pd.Timedelta(days=45)).date()}" for i, p in enumerate(periods)]
    (folder / f"{name}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


QUESTIONS = [(start, end, currency)
             for start, end in (("2020-03-02", "2023-06-30"), ("2019-01-01", "2023-06-30"), ("2020-03-02", "2024-06-28"),
                                ("2020-03-02", "2024-03-10"), ("2021-01-04", "2021-01-04"), ("2023-06-30", "2020-03-02"),
                                (pd.Timestamp("2020-06-15 13:45"), pd.Timestamp("2022-11-30 09:00")),
                                (pd.Timestamp("2020-06-15").date(), np.datetime64("2022-11-30")),
                                (None, "2023-06-30"), ("2020-03-02", pd.NaT))
             for currency in ("TRY", "USD", "EUR", "GBP", "JPY", "", None)]


def test_inflation_between_equals_the_old_answer():
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    write_series("cpi_us", "2015-01-01", "2023-10-01", 0.002)
    for _ in range(2):  # ikincisi bellekten
        for question in QUESTIONS:
            assert outcome(inflation_between, *question) == outcome(reference_inflation_between, *question)


@pytest.mark.parametrize("start, end", [(pd.Timestamp("2020-03-02", tz="UTC"), pd.Timestamp("2023-06-30", tz="UTC")),
                                        (pd.Timestamp("2020-03-02"), pd.Timestamp("2023-06-30", tz="Europe/Istanbul")),
                                        (pd.Timestamp("2018-03-02", tz="Asia/Tokyo"), pd.Timestamp("2023-06-30")),
                                        ("yarın", "2023-06-30")])
def test_inflation_between_unusual_days_equal_the_old_outcome(start, end):
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    for currency in ("TRY", "USD", "JPY"):
        for _ in range(2):
            assert outcome(inflation_between, start, end, currency) == outcome(reference_inflation_between, start, end, currency)


def test_inflation_between_with_missing_or_broken_files_equals_the_old_outcome():
    question = ("2020-03-02", "2023-06-30", "TRY")
    folder = macro_folder()

    def same():
        for _ in range(2):
            assert outcome(inflation_between, *question) == outcome(reference_inflation_between, *question)
        return outcome(inflation_between, *question)[0]

    assert same() == ("sonuç", exact((None, "Reel getiri hesaplanmadı: enflasyon verisi henüz indirilmedi.")))
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03, catalog=None)  # katalog yok: başlık seri adıdır
    assert dict(same()[1][1][0][1])["title"] == ("str", "tufe_tr")
    (folder / "seriler.csv").write_text(CATALOG.replace("tufe_tr,Türkiye TÜFE", "baska,Başka seri"), encoding="utf-8")
    assert dict(same()[1][1][0][1])["title"] == ("str", "tufe_tr")  # katalogda bu seri yok
    (folder / "seriler.csv").write_text("name,unit\ntufe_tr,endeks\n", encoding="utf-8")  # başlık sütunu yok: hata
    assert same()[:2] == ("hata", "ValueError")
    (folder / "seriler.csv").write_text(CATALOG, encoding="utf-8")
    assert dict(same()[1][1][0][1])["title"] == ("str", "Türkiye TÜFE")
    (folder / "tufe_tr.csv").write_text("period,value,published\n", encoding="utf-8")
    assert same() == ("sonuç", exact((None, "Reel getiri hesaplanmadı: enflasyon verisi boş.")))
    (folder / "tufe_tr.csv").write_text("donem,deger\n2020-01-01,5\n", encoding="utf-8")
    assert "okunamadı" in same()[1][1][1][1]
    (folder / "tufe_tr.csv").unlink()
    assert same() == ("sonuç", exact((None, "Reel getiri hesaplanmadı: enflasyon verisi henüz indirilmedi.")))


def test_repeated_inflation_question_reads_no_file(monkeypatch):
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    question = ("2020-03-02", "2023-06-30", "TRY")
    first = inflation_between(*question)
    reads = [counted(monkeypatch, macro, name) for name in ("load_series", "as_of", "list_series")]
    for _ in range(5):
        assert exact(inflation_between(*question)) == exact(first)
    assert reads == [[], [], []]  # eskisi her soruda üçünü de çağırıyordu
    assert inflation_between("2020-04-20", "2023-06-30", "TRY")[0]["inflation"] != first[0]["inflation"]  # başka dönem: okunur
    assert all(len(calls) >= 1 for calls in reads)


def test_changed_files_change_the_inflation_answer():
    question = ("2020-03-02", "2023-06-30", "TRY")
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    low = inflation_between(*question)
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.0425)
    high = inflation_between(*question)
    assert high[0]["inflation"] > low[0]["inflation"]
    assert exact(high) == exact(reference_inflation_between(*question))
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.0425, catalog=CATALOG.replace("Türkiye TÜFE", "Tüketici fiyatları (TR)"))
    assert inflation_between(*question)[0]["title"] == "Tüketici fiyatları (TR)"
    write_series("tufe_tr", "2019-11-01", "2021-12-01", 0.0425)  # seri kısaldı: dönemi kapsamıyor
    assert outcome(inflation_between, *question) == outcome(reference_inflation_between, *question)
    assert inflation_between(*question)[0] is None


def test_another_macro_folder_gives_its_own_answer(tmp_path, monkeypatch):
    question = ("2020-03-02", "2023-06-30", "TRY")
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    here = inflation_between(*question)
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path / "baska-makro"))
    assert inflation_between(*question) == (None, "Reel getiri hesaplanmadı: enflasyon verisi henüz indirilmedi.")
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.01)
    there = inflation_between(*question)
    assert there[0]["inflation"] < here[0]["inflation"]
    assert exact(there) == exact(reference_inflation_between(*question))


def test_another_macro_folder_is_asked_again_even_when_file_versions_look_the_same(tmp_path, monkeypatch):
    """Dosya numarası vermeyen disklerde (ör. bazı taşınır diskler) iki klasördeki dosyaların sürümü aynı görünebilir."""
    question = ("2020-03-02", "2023-06-30", "TRY")
    monkeypatch.setattr(real_returns, "_file_version", lambda path: (1, 1, 0))
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    here = inflation_between(*question)
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path / "baska-makro"))
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.01)
    there = inflation_between(*question)
    assert there[0]["inflation"] < here[0]["inflation"]
    assert exact(there) == exact(reference_inflation_between(*question))


def test_changing_a_returned_answer_does_not_change_the_next_one():
    question = ("2020-03-02", "2023-06-30", "TRY")
    write_series("tufe_tr", "2019-11-01", "2023-12-01", 0.03)
    first = inflation_between(*question)
    expected = exact(first)
    first[0]["inflation"] = 99.0
    first[0]["extra"] = "eklendi"
    assert exact(inflation_between(*question)) == expected
    assert real_returns.inflation_between is inflation_between
