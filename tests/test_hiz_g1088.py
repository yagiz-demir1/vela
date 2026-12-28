"""G-1088 (7. hız turu, 8. parça): puan geçmiş testinde hissenin ölçüleri sıralama günlerine tek seferde taşınır.

Ölçüm (23.12.2026): puan geçmiş testi (`puan_toplam`, `puan_temel`, `puan_teknik`) her hisse için `measures_on`
çağırır; her ölçü sütunu sıralama günlerine ayrı ayrı hizalanıyordu (hisse başına 9 hizalama + sütun yerleştirme,
3,1 ms). BIST30 listesinde (90 hisse, 167 gün) isteğin 1,8 sn'sinin 0,28 sn'si buydu. Tablo günlere bir kez hizalanır,
sütunlar tek sayı tablosuna yazılır.

Ölçülenler:

1. Sonuç eski yolla son basamağa kadar aynı (değerler, sütunlar ve sırası, tipler, gün indeksi): dolu / eksik / hiç
   oran sütunu, arada boş kapanış, tablodan önceki ve sonraki günler, tatil günleri, kısa geçmiş, boş gün listesi,
   tam sayı ve nesne tipli sütunlar, rastgele tablolar; verilen tablo değişmez.
2. Günlere hizalama hisse başına en çok iki kez yapılır (tablo ve momentum; önce her ölçü için ayrı).
3. Sonraki günlere bakılmaz: bir günden sonraki değerler değişince o günün satırı değişmez.
4. Sırasız ya da tekrarlı günlü tabloda eski yol gibi hata verir; günleri tabloyla birebir aynıysa eski yol gibi çalışır.
5. Uygulama üzerinden: puan geçmiş testi cevabı eski yolla aynı.

Eski yol bu dosyada referans olarak durur (`reference_measures_on`: G-1088 öncesi `measures_on`).
"""

import numpy as np
import pandas as pd
import pytest

from tests.test_factor_api import SCORED, make, post  # noqa: F401 (make: pytest fixture)
from vela.engine import score
from vela.engine.score import COLUMNS, MONTH, PARTS, YEAR, measures_on

PREFIX = "fin_"
RATIOS = [PREFIX + name for name in COLUMNS if name != "momentum"]


def reference_measures_on(frame: pd.DataFrame, days: pd.DatetimeIndex, prefix: str) -> pd.DataFrame:
    """G-1088 öncesi: her ölçü günlere ayrı hizalanır."""
    close = frame["close"].dropna()
    known = {name: frame[prefix + name].astype(float) for name in COLUMNS if prefix + name in frame}
    known["momentum"] = (close.shift(MONTH) / close.shift(YEAR) - 1) * 100
    return pd.DataFrame({name: series.reindex(days, method="ffill") for name, series in known.items()},
                        index=days).reindex(columns=COLUMNS)


def table(rows: int = 700, seed: int = 1, ratios=RATIOS) -> pd.DataFrame:
    """Uygulamanın verdiği gibi günlük tablo: sıralı, tekrarsız, saat dilimsiz; oranlar ilk bilançoya kadar boş."""
    rng = np.random.default_rng(seed)
    index = pd.DatetimeIndex(pd.bdate_range("2019-01-01", periods=rows).to_numpy())
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, rows)))
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                          "volume": 1e6, "raw_close": close, "symbol": "X.IS"}, index=index)
    values = rng.normal(size=(rows, len(ratios)))
    values[: rows // 5] = np.nan
    values[rng.random(values.shape) < 0.05] = np.nan  # zarar eden çeyrek: oran boş
    return pd.concat([frame, pd.DataFrame(values, index=index, columns=list(ratios))], axis=1)


def month_ends(frame: pd.DataFrame, before: int = 2, after: int = 2) -> pd.DatetimeIndex:
    """Ay sonları: tablodan önce başlar, sonra biter; çoğu işlem günü değildir."""
    start = frame.index[0] - pd.DateOffset(months=before) if len(frame) else pd.Timestamp("2019-01-01")
    end = frame.index[-1] + pd.DateOffset(months=after) if len(frame) else pd.Timestamp("2019-06-30")
    return pd.date_range(start, end, freq="ME")


def put(frame: pd.DataFrame, rows, column: str, value) -> pd.DataFrame:
    frame = frame.copy()
    frame.iloc[list(rows), frame.columns.get_loc(column)] = value
    return frame


def cases() -> dict[str, tuple[pd.DataFrame, pd.DatetimeIndex]]:
    base = table()
    days = month_ends(base)
    gaps = put(put(base, range(300, 330), "close", np.nan), [699], "close", np.nan)
    whole = base.astype({"fin_piotroski": object}).assign(fin_piotroski=7)
    named = pd.DatetimeIndex(days, name="gun")
    return {
        "olagan": (base, days),
        "oran sutunu yok": (table(ratios=[]), days),
        "bazi oranlar yok": (table(ratios=["fin_fk", "fin_net_marj", "fin_favok_marj"]), days),
        "fazladan oran sutunu": (base.assign(fin_roe=1.0, fin_momentum=5.0), days),
        "sutun sirasi karisik": (base[list(base.columns[::-1])], days),
        "arada ve sonda bos kapanis": (gaps, days),
        "butun kapanislar bos": (base.assign(close=np.nan), days),
        "kisa gecmis": (table(120), month_ends(table(120))),
        "tam bir yil": (table(YEAR + 1), month_ends(table(YEAR + 1))),
        "tek satir": (base.iloc[:1], days),
        "bos tablo": (base.iloc[:0], days),
        "bos gun listesi": (base, days[:0]),
        "tek gun": (base, days[20:21]),
        "gunler tablonun kendisi": (base, base.index),
        "gunler tablodan once": (base, pd.date_range("2010-01-31", periods=5, freq="ME")),
        "gunler tablodan sonra": (base, pd.date_range("2030-01-31", periods=5, freq="ME")),
        "her gun": (base, pd.date_range(base.index[0] - pd.Timedelta(days=3), base.index[-1] + pd.Timedelta(days=3))),
        "isimli gun indeksi": (base, named),
        "tam sayi oran": (base.assign(fin_piotroski=np.arange(len(base)) % 9), days),
        "nesne tipli oran": (whole, days),
        "saniye birimli indeksler": (base.set_axis(base.index.as_unit("s")), days.as_unit("s")),
    }


def random_case(seed: int) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    rng = np.random.default_rng(500 + seed)
    ratios = [name for name in RATIOS if rng.random() < 0.8]
    frame = table(int(rng.integers(1, 900)), seed, ratios)
    if len(frame) > 10 and rng.random() < 0.4:
        frame = put(frame, rng.integers(0, len(frame), 8), "close", np.nan)
    if len(frame) > 10 and rng.random() < 0.4:  # işlem görmeyen günler: satır yok
        frame = frame.drop(frame.index[rng.integers(0, len(frame), 15)])
    days = month_ends(frame, int(rng.integers(0, 4)), int(rng.integers(0, 4)))
    return frame, days[:: int(rng.integers(1, 4))]


def assert_same(new: pd.DataFrame, old: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(new, old, check_exact=True, check_freq=True)
    assert list(new.columns) == COLUMNS == list(old.columns) and (new.dtypes == float).all()
    assert new.index.name == old.index.name and new.index.dtype == old.index.dtype and new.attrs == old.attrs


# ---------- 1. Sonuç aynı ----------

@pytest.mark.parametrize("name", list(cases()))
def test_measures_equal_the_old_column_by_column_alignment(name):
    frame, days = cases()[name]
    before = frame.copy(deep=True)
    new = measures_on(frame, days, PREFIX)
    pd.testing.assert_frame_equal(frame, before, check_exact=True)  # verilen tablo değişmedi
    assert_same(new, reference_measures_on(frame, days, PREFIX))


@pytest.mark.parametrize("seed", range(60))
def test_random_tables_give_the_same_measures_as_before(seed):
    frame, days = random_case(seed)
    assert_same(measures_on(frame, days, PREFIX), reference_measures_on(frame, days, PREFIX))


def test_other_prefix_and_missing_prefix_are_handled_as_before():
    frame, days = cases()["olagan"]
    renamed = frame.rename(columns=lambda name: name.replace("fin_", "oran_"))
    assert_same(measures_on(renamed, days, "oran_"), reference_measures_on(renamed, days, "oran_"))
    nothing = measures_on(frame, days, "yok_")
    assert_same(nothing, reference_measures_on(frame, days, "yok_"))
    assert nothing.drop(columns="momentum").isna().all().all() and nothing["momentum"].notna().any()


def test_measures_do_not_share_memory_with_the_table():
    frame, days = cases()["olagan"]
    expected = reference_measures_on(frame, days, PREFIX)
    result = measures_on(frame, days, PREFIX)
    result.iloc[10, 0] = -1.0  # sonuca yazmak tabloyu değiştirmez
    pd.testing.assert_frame_equal(frame, cases()["olagan"][0], check_exact=True)
    result = measures_on(frame, days, PREFIX)
    frame.iloc[:, frame.columns.get_loc("fin_fk")] = 0.0  # tabloya yazmak sonucu değiştirmez
    assert_same(result, expected)


# ---------- 2. Yapılan iş ----------

def alignments(run) -> int:
    """`run` çalışırken günlere hizalama (`reindex`) kaç kez yapıldı (seri ya da tablo; sütun yerleştirme dahil)."""
    calls = []

    def counted(owner):
        real = owner.reindex

        def wrapper(self, *args, **kwargs):
            calls.append(owner.__name__)
            return real(self, *args, **kwargs)
        return wrapper

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.Series, "reindex", counted(pd.Series))
        patch.setattr(pd.DataFrame, "reindex", counted(pd.DataFrame))
        run()
    return len(calls)


@pytest.mark.parametrize("name", ["olagan", "oran sutunu yok", "arada ve sonda bos kapanis", "her gun"])
def test_table_is_aligned_to_the_days_at_most_twice(name):
    frame, days = cases()[name]
    assert alignments(lambda: measures_on(frame, days, PREFIX)) <= 2
    ratios = sum(column in frame for column in RATIOS)
    assert alignments(lambda: reference_measures_on(frame, days, PREFIX)) == ratios + 2  # önce: her ölçü + sütunlar


# ---------- 3. Sonraki günlere bakılmaz ----------

def test_values_after_a_day_do_not_change_that_days_measures():
    frame, days = cases()["olagan"]
    known = measures_on(frame, days, PREFIX)
    cut = days[len(days) // 2]
    changed = frame.copy()
    later = changed.index > cut
    changed.loc[later, "close"] = changed.loc[later, "close"] * 3.0
    changed.loc[later, RATIOS] = 999.0
    again = measures_on(changed, days, PREFIX)
    pd.testing.assert_frame_equal(again.loc[:cut], known.loc[:cut], check_exact=True)
    assert not again.loc[days[days > cut][2]:].equals(known.loc[days[days > cut][2]:])  # sonrası gerçekten değişti


def test_day_without_trading_takes_the_last_trading_day_and_days_before_the_table_are_empty():
    frame, days = cases()["olagan"]
    result = measures_on(frame, days, PREFIX)
    weekend = next(day for day in days[::-1] if day not in frame.index and frame.index[0] < day < frame.index[-1])
    last = frame.index[frame.index <= weekend][-1]
    assert result.loc[weekend, "fk"] == frame.loc[last, "fin_fk"] or (np.isnan(result.loc[weekend, "fk"])
                                                                        and np.isnan(frame.loc[last, "fin_fk"]))
    position = frame.index.get_loc(last)
    assert position > YEAR
    assert result.loc[weekend, "momentum"] == (frame["close"].iloc[position - MONTH]
                                                / frame["close"].iloc[position - YEAR] - 1) * 100
    assert result.loc[days < frame.index[0]].isna().all().all()
    after = result.loc[days > frame.index[-1]]
    assert len(after) and (after["favok_marj"] == frame["fin_favok_marj"].iloc[-1]).all()


# ---------- 4. Geçersiz tablolar ----------

def outcome(measure, frame, days):
    try:
        return measure(frame, days, PREFIX)
    except Exception as error:  # noqa: BLE001 (hatanın türü karşılaştırılır)
        return type(error)


def odd_cases() -> dict[str, tuple[pd.DataFrame, pd.DatetimeIndex]]:
    base = table(300)
    days = month_ends(base)
    doubled = pd.concat([base.iloc[:200], base.iloc[150:]])
    return {
        "sirasiz tablo": (base.iloc[::-1], days),
        "karisik sirali tablo": (base.iloc[np.random.default_rng(3).permutation(len(base))], days),
        "tekrarli gunlu tablo": (doubled, days),
        "sirasiz ama gunleri tabloyla ayni": (base.iloc[::-1], base.index[::-1]),
        "tekrarli ama gunleri tabloyla ayni": (doubled, doubled.index),
        "kapanis sutunu yok": (base.drop(columns="close"), days),
        "metin oran": (base.astype({"fin_fk": object}).assign(fin_fk="yok"), days),
        "saat dilimli gunler": (base, days.tz_localize("UTC")),
        "sirasiz gunler": (base, days[::-1]),
        "tekrarli gunler": (base, days.append(days[:3])),
    }


@pytest.mark.parametrize("name", list(odd_cases()))
def test_odd_tables_give_the_same_result_or_the_same_error_as_before(name):
    frame, days = odd_cases()[name]
    new, old = outcome(measures_on, frame, days), outcome(reference_measures_on, frame, days)
    if isinstance(old, type):
        assert new is old
    else:
        assert_same(new, old)


# ---------- 5. Uygulama üzerinden ----------

def test_score_backtest_answer_is_the_same_as_with_the_old_path(make, monkeypatch):  # noqa: F811
    monkeypatch.setenv("VELA_HOLDOUT_START", "2025-01-01")
    client, _ = make({"Altılı": SCORED})
    new = {part: post(client, universe="Altılı", factor=f"puan_{part}").json() for part in PARTS}
    from vela.web import factor_api
    assert factor_api.measures_on is score.measures_on
    monkeypatch.setattr(factor_api, "measures_on", reference_measures_on)
    old = {part: post(client, universe="Altılı", factor=f"puan_{part}").json() for part in PARTS}
    assert new["toplam"]["periods"]["edge"]["annual"] is not None and new["toplam"]["latest"]["values"]
    counters = ("trials", "chance")  # deneme sayacı ve bütün denemelerle ölçülen şans olasılığı (G-960): her istekte değişir
    for part in PARTS:
        assert {key: value for key, value in new[part].items() if key not in counters} == \
               {key: value for key, value in old[part].items() if key not in counters}
