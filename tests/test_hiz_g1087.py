"""G-1087 (7. hız turu, 7. parça): mum temizliği (`clean_candles`) temiz tabloda boşuna kopya çıkarmaz.

Ölçüm (23.12.2026): liste okuyan her istekte (puan sıralaması, faktör testi, değerleme taraması, toplu test) ve her
grafik/gösterge isteğinde sembol başına `clean_candles` çalışır. Depodaki günlük tablo zaten sıralı, tekrarsız ve
sonsuz değersizdir; yine de her seferinde tekrar süzgeci, sıralama, sonsuz değer değiştirme ve boş satır atma tablonun
birer kopyasını çıkarıyordu: 25 yıllık günlük tabloda (17 oran sütunuyla) 2,6 ms; yeni yol 0,6 ms. 90 hisseli listede
puan sıralaması isteğinin 1,08 sn'sinin 0,2 sn'si buydu.

Ölçülenler:

1. Sonuç eski yolla son basamağa kadar aynı: değerler, sütun sırası, tipler, indeks (saat dilimi, birim, ad, sıklık),
   tablo notları (`attrs`); verilen tablo değişmez ve sonuçtan bağımsızdır.
2. Temiz tabloda pahalı adımların hiçbiri çalışmaz (0; önce 6): sütunları etiketle seçme (her sembolün yeni sütun
   indeksinde arama), tekrar süzgeci, sıralama, sonsuz değer değiştirme, boş satır atma, hacim sütununu yeniden yazma.
3. Kirli tabloda her düzeltme eskisi gibi yapılır: aynı günün sonuncusu kalır, sıralanır, sonsuz fiyatlı ve boş
   fiyatlı satır atılır, sonsuz oran boş olur, boş hacim 0 olur.
4. Uygulama üzerinden: mum ve puan sıralaması cevapları eski yolla aynı; hazır göstergelerin hepsi temizlenmiş tabloda
   eski yolla aynı çıktıyı verir.

Eski yol bu dosyada referans olarak durur (`reference_clean_candles`: G-1087 öncesi `clean_candles`).
"""

import sys
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from tests.test_factor_api import OWN, SCORED, make  # noqa: F401 (make: pytest fixture)
from vela.web import candles
from vela.web.candles import clean_candles

PRICES = ["open", "high", "low", "close"]
RATIOS = ["fin_fk", "fin_roe", "fin_net_marj"]


def reference_clean_candles(df: pd.DataFrame) -> pd.DataFrame:
    """G-1087 öncesi: her adım koşulsuz çalışır."""
    prices = ["open", "high", "low", "close"]
    extra = ["raw_close"] if "raw_close" in df.columns else []
    extra += [c for c in df.columns if str(c).startswith("fin_")]
    data = df[prices + ["volume"] + extra].astype(float)
    index = pd.DatetimeIndex(data.index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    data.index = index
    data = data[~data.index.duplicated(keep="last")].sort_index()
    data = data.replace([float("inf"), float("-inf")], float("nan")).dropna(subset=prices)
    data["volume"] = data["volume"].fillna(0.0)
    return data


def table(rows: int = 400, seed: int = 1, ratios: bool = True) -> pd.DataFrame:
    """Depodaki gibi temiz günlük tablo: sıralı, tekrarsız, dolu; oran sütunlarında boşluk olur."""
    rng = np.random.default_rng(seed)
    index = pd.DatetimeIndex(pd.bdate_range("2015-01-01", periods=rows).to_numpy())  # sıklık bilgisi yok (dosyadan gibi)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, rows)))
    frame = pd.DataFrame({"open": close * 0.99, "high": close * 1.02, "low": close * 0.97, "close": close,
                          "volume": rng.integers(1_000, 9_000_000, rows).astype(float), "raw_close": close * 1.1},
                         index=index)
    if ratios:
        values = rng.normal(size=(rows, len(RATIOS)))
        values[: rows // 4] = np.nan  # ilk bilançodan önce oran yok
        frame = pd.concat([frame, pd.DataFrame(values, index=index, columns=RATIOS)], axis=1)
    return frame


def put(frame: pd.DataFrame, rows, column: str, value: float) -> pd.DataFrame:
    frame = frame.copy()
    frame.iloc[list(rows), frame.columns.get_loc(column)] = value
    return frame


def variants() -> dict[str, pd.DataFrame]:
    base = table()
    noted = table()
    noted.attrs["veri_uyarilari"] = ["örnek uyarı"]
    named = table()
    named.index.name = "date"
    texts = table(30)
    texts.index = [str(day.date()) for day in texts.index]
    doubled = pd.concat([base.iloc[:200], put(base.iloc[150:], [0, 1], "close", 7.0)])
    return {
        "olagan": base,
        "oransiz": table(ratios=False),
        "ham kapanis yok": base.drop(columns="raw_close"),
        "sutun sirasi ve ek sutun": base[["close", "fin_roe", "raw_close", "volume", "open", "high", "low"]].assign(ek=1),
        "tam sayi hacim": base.astype({"volume": "int64"}),
        "kucuk ondalik": base.astype("float32"),
        "nesne tipli": base.astype(object),
        "notlu": noted,
        "isimli indeks": named,
        "siklikli indeks": base.set_axis(pd.bdate_range("2015-01-01", periods=len(base))),
        "saniye birimli indeks": base.set_axis(base.index.as_unit("s")),
        "metin indeks": texts,
        "saat dilimli istanbul": base.tz_localize("Europe/Istanbul"),
        "saat dilimli utc": base.tz_localize("UTC"),
        "tekrarli gun": doubled,
        "sirali ama tekrarli": doubled.sort_index(kind="stable"),
        "sirasiz": base.iloc[::-1],
        "sirasiz ve tekrarli": doubled.iloc[::-1],
        "bos acilis ve kapanis": put(put(base, [3, 4], "open", np.nan), [9], "close", np.nan),
        "sonsuz fiyat": put(put(base, [5], "high", np.inf), [6], "low", -np.inf),
        "sonsuz oran": put(base, [150, 151], "fin_fk", np.inf),
        "eksi sonsuz ham kapanis": put(base, [20], "raw_close", -np.inf),
        "bos ham kapanis": put(base, [20, 21], "raw_close", np.nan),
        "bos hacim": put(base, [0, 7, 399], "volume", np.nan),
        "sonsuz hacim": put(base, [8], "volume", np.inf),
        "son satir bos": put(base, [399], "close", np.nan),
        "butun fiyatlar bos": base.assign(close=np.nan),
        "tek satir": base.iloc[:1],
        "bos tablo": base.iloc[:0],
    }


def random_case(seed: int) -> pd.DataFrame:
    """Rastgele boyut ve rastgele kirler: tekrar, sıra, boş/sonsuz değer, saat dilimi, tip."""
    rng = np.random.default_rng(1000 + seed)
    frame = table(int(rng.integers(0, 120)), seed, ratios=bool(rng.integers(0, 2)))
    if len(frame) > 3:
        for column in frame.columns:
            if rng.random() < 0.25:
                rows = rng.integers(0, len(frame), int(rng.integers(1, 4)))
                frame = put(frame, rows, column, float(rng.choice([np.nan, np.inf, -np.inf])))
        if rng.random() < 0.3:
            frame = pd.concat([frame, frame.iloc[rng.integers(0, len(frame), 3)] * 2.0])
        if rng.random() < 0.3:
            frame = frame.iloc[rng.permutation(len(frame))]
    if rng.random() < 0.3:
        frame = frame.tz_localize(str(rng.choice(["UTC", "Europe/Istanbul", "America/New_York"])))
    if rng.random() < 0.2:
        frame = frame.drop(columns="raw_close")
    if rng.random() < 0.2 and not frame["volume"].isin([np.nan, np.inf, -np.inf]).any():
        frame = frame.astype({"volume": "int64"})
    return frame


def snapshot(frame: pd.DataFrame) -> tuple:
    return frame.copy(deep=True), dict(frame.attrs), frame.index.copy(deep=True)


def assert_same_table(new: pd.DataFrame, old: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(new, old, check_exact=True, check_freq=True)
    assert list(new.dtypes) == list(old.dtypes) and list(new.columns) == list(old.columns)
    assert new.index.dtype == old.index.dtype and new.index.name == old.index.name
    assert new.attrs == old.attrs
    assert new.index.is_monotonic_increasing and new.index.is_unique


def assert_untouched(frame: pd.DataFrame, before: tuple) -> None:
    values, attrs, index = before
    pd.testing.assert_frame_equal(frame, values, check_exact=True, check_freq=True)
    assert frame.attrs == attrs and frame.index.equals(index) and frame.index.dtype == index.dtype


# ---------- 1. Sonuç aynı ----------

@pytest.mark.parametrize("name", list(variants()))
def test_cleaned_table_equals_the_old_unconditional_cleaning(name):
    frame = variants()[name]
    before = snapshot(frame)
    new = clean_candles(frame)
    assert_untouched(frame, before)  # verilen tablo değişmedi
    assert_same_table(new, reference_clean_candles(frame))


@pytest.mark.parametrize("seed", range(80))
def test_random_dirty_tables_are_cleaned_as_before(seed):
    frame = random_case(seed)
    before = snapshot(frame)
    new = clean_candles(frame)
    assert_untouched(frame, before)
    assert_same_table(new, reference_clean_candles(frame))


def odd_tables() -> dict[str, pd.DataFrame]:
    """Uygulamada oluşmayan tablolar: eski yol ne yapıyorsa (sonuç ya da hata) yenisi de onu yapar."""
    base = table(60)
    dirty = put(put(put(base, [3], "close", np.nan), [5], "fin_roe", np.inf), [7], "volume", np.nan)
    nat = base.set_axis(base.index.where(np.arange(len(base)) != 4, pd.NaT))
    return {
        "ayni adli iki oran sutunu": pd.concat([dirty, dirty[["fin_roe"]] * 2.0], axis=1),
        "ayni adli iki kapanis": pd.concat([dirty, dirty[["close"]] * 2.0], axis=1),
        "ayni adli iki hacim": pd.concat([dirty, dirty[["volume"]] * 2.0], axis=1),
        "ayni adli iki ek sutun": pd.concat([dirty, dirty[["raw_close"]].set_axis(["ek"], axis=1)] * 2, axis=1).iloc[:, 9:],
        "iki katli sutun adlari": dirty.set_axis(pd.MultiIndex.from_product([["a"], dirty.columns]), axis=1),
        "sayi adli sutun": dirty.assign(**{"7": 1.0}).rename(columns={"7": 7}),
        "hacim yok": dirty.drop(columns="volume"),
        "kapanis yok": dirty.drop(columns="close"),
        "metin fiyat": dirty.astype({"open": object}).assign(open="yok"),
        "tam sayi indeks": dirty.reset_index(drop=True),
        "bos gunlu indeks": nat,
        "tarih olmayan indeks": dirty.set_axis([f"x{i}" for i in range(len(dirty))]),
    }


def outcome(clean, frame: pd.DataFrame):
    try:
        return clean(frame)
    except Exception as error:  # noqa: BLE001 (hatanın türü karşılaştırılır)
        return type(error)


@pytest.mark.parametrize("name", list(odd_tables()))
def test_odd_tables_give_the_same_result_or_the_same_error_as_before(name):
    frame = odd_tables()[name]
    new, old = outcome(clean_candles, frame), outcome(reference_clean_candles, frame)
    if isinstance(old, type):
        assert new is old
    else:
        pd.testing.assert_frame_equal(new, old, check_exact=True, check_freq=True)
        assert list(new.dtypes) == list(old.dtypes) and new.attrs == old.attrs


@pytest.mark.parametrize("name", ["olagan", "oransiz", "sutun sirasi ve ek sutun", "tam sayi hacim", "bos hacim"])
def test_cleaned_table_is_independent_of_the_given_table(name):
    frame = variants()[name]
    before = snapshot(frame)
    cleaned = clean_candles(frame)
    expected = reference_clean_candles(frame)
    cleaned.iloc[0, 0] = -1.0  # sonuca yazmak verilen tabloyu değiştirmez
    cleaned["volume"] = 0.0
    cleaned.index = cleaned.index.tz_localize(None)  # araştırma yolu indeksi böyle değiştirir (`read_daily`)
    cleaned.attrs["veri_uyarilari"] = ["yeni"]
    assert_untouched(frame, before)
    cleaned = clean_candles(frame)
    frame.iloc[0, frame.columns.get_loc("open")] = -5.0  # verilen tabloya yazmak sonucu değiştirmez
    frame.iloc[1, frame.columns.get_loc("volume")] = 3
    frame.attrs["veri_uyarilari"] = ["sonradan"]
    assert_same_table(cleaned, expected)


def test_two_cleanings_of_one_table_do_not_share_changes():
    frame = table()
    first, second = clean_candles(frame), clean_candles(frame)
    first.iloc[0, 3] = -1.0
    first.index = first.index.tz_localize(None)
    assert_same_table(second, reference_clean_candles(frame))


# ---------- 2. Yapılan iş ----------

def heavy_steps(run) -> Counter:
    """`run` çalışırken tablonun kopyasını çıkaran adımlar kaç kez çalıştı."""
    steps: Counter = Counter()

    def counted(owner, name, label, only=None):
        real = getattr(owner, name)

        def wrapper(self, *args, **kwargs):
            if only is None or only(self, *args, **kwargs):
                steps[label] += 1
            return real(self, *args, **kwargs)
        return wrapper

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.Index, "duplicated", counted(pd.Index, "duplicated", "tekrar süzgeci"))
        patch.setattr(pd.DatetimeIndex, "duplicated", counted(pd.DatetimeIndex, "duplicated", "tekrar süzgeci"))
        patch.setattr(pd.DataFrame, "sort_index", counted(pd.DataFrame, "sort_index", "sıralama"))
        patch.setattr(pd.DataFrame, "replace", counted(pd.DataFrame, "replace", "sonsuz değiştirme"))
        patch.setattr(pd.DataFrame, "dropna", counted(pd.DataFrame, "dropna", "boş satır atma"))
        patch.setattr(pd.DataFrame, "__setitem__", counted(pd.DataFrame, "__setitem__", "hacim yazma",
                                                             only=lambda self, key, value: key == "volume"))
        patch.setattr(pd.DataFrame, "__getitem__", counted(pd.DataFrame, "__getitem__", "etiketle seçim",
                                                             only=lambda self, key: isinstance(key, list)))
        run()
    return steps


ALL_STEPS = {"etiketle seçim", "tekrar süzgeci", "sıralama", "sonsuz değiştirme", "boş satır atma", "hacim yazma"}


@pytest.mark.parametrize("name", ["olagan", "oransiz", "ham kapanis yok", "sutun sirasi ve ek sutun", "tam sayi hacim",
                                  "notlu", "saat dilimli istanbul", "bos ham kapanis", "tek satir"])
def test_clean_table_runs_none_of_the_copying_steps(name):
    frame = variants()[name]
    assert heavy_steps(lambda: clean_candles(frame)) == Counter()
    assert set(heavy_steps(lambda: reference_clean_candles(frame))) == ALL_STEPS  # önce: hepsi, her seferinde


@pytest.mark.parametrize("name, needed", [
    ("tekrarli gun", {"tekrar süzgeci", "sıralama"}),
    ("sirasiz", {"tekrar süzgeci", "sıralama"}),
    ("sirali ama tekrarli", {"tekrar süzgeci", "sıralama"}),
    ("sonsuz oran", {"sonsuz değiştirme"}),
    ("bos acilis ve kapanis", {"boş satır atma"}),
    ("sonsuz fiyat", {"sonsuz değiştirme", "boş satır atma"}),
    ("bos hacim", {"hacim yazma"}),
    ("sonsuz hacim", {"sonsuz değiştirme", "hacim yazma"}),
])
def test_dirty_table_runs_only_the_steps_it_needs(name, needed):
    frame = variants()[name]
    assert set(heavy_steps(lambda: clean_candles(frame))) == needed


def python_calls(run) -> int:
    count = 0

    def tracer(frame, event, arg):
        nonlocal count
        if event == "call":
            count += 1

    sys.setprofile(tracer)
    try:
        run()
    finally:
        sys.setprofile(None)
    return count


def test_clean_table_takes_far_fewer_python_calls_than_before():
    frame = table(2000)
    clean_candles(frame), reference_clean_candles(frame)  # ilk çağrının tek seferlik işleri sayılmasın
    new = python_calls(lambda: clean_candles(frame))
    old = python_calls(lambda: reference_clean_candles(frame))
    assert new * 3 < old, (new, old)  # ölçülen: 322 ve 2.008


def indicator_outcome(name: str, prices: pd.DataFrame):
    from vela.indicators import registry
    try:
        return registry.compute(name, prices)
    except Exception as error:  # noqa: BLE001 (hatanın türü karşılaştırılır)
        return type(error)


def test_every_registered_indicator_gives_the_same_output_on_the_cleaned_table():
    """Temiz, oransız tabloda yeni sonuç bellekte tek parça durur: tablonun bütün sayı dizisi (`to_numpy()`) salt okunur
    bir görünümdür (eski yolda hacim yazıldığı için kopyaydı; sütun dizileri eskiden de salt okunurdu). Hazır
    göstergelerin hiçbiri bu diziye yazmaz: hepsinin çıktısı eski yolun tablosundakiyle aynıdır."""
    import vela.indicators.builtin  # noqa: F401 (hazır göstergeleri kaydeder)
    from vela.indicators import registry
    frame = table(700, ratios=False)
    new, old = clean_candles(frame), reference_clean_candles(frame)
    assert not new.to_numpy().flags.writeable and not old["close"].to_numpy().flags.writeable
    names = registry.names()
    assert len(names) > 100
    computed = 0
    for name in names:
        after, before = indicator_outcome(name, new), indicator_outcome(name, old)
        if isinstance(before, type):
            assert after is before, name
        else:
            pd.testing.assert_frame_equal(after, before, check_exact=True, obj=name)
            computed += 1
    assert computed > 100


# ---------- 3. Kirli tabloda düzeltmeler ----------

def test_last_of_a_repeated_day_is_kept_and_days_are_sorted():
    base = table(50)
    late = put(base.iloc[10:12], [0, 1], "close", 7.0)
    cleaned = clean_candles(pd.concat([base.iloc[::-1], late]))
    assert len(cleaned) == 50 and cleaned.index.is_monotonic_increasing and cleaned.index.is_unique
    assert list(cleaned["close"].iloc[10:12]) == [7.0, 7.0] and cleaned["close"].iloc[12] == base["close"].iloc[12]
    assert str(cleaned.index.tz) == "UTC"


def test_rows_with_empty_or_infinite_prices_are_dropped_and_infinite_ratio_becomes_empty():
    base = table(50)
    dirty = put(put(put(base, [3], "open", np.nan), [5], "high", np.inf), [6], "low", -np.inf)
    dirty = put(put(dirty, [40], "fin_fk", np.inf), [41], "raw_close", -np.inf)
    cleaned = clean_candles(dirty)
    utc = base.index.tz_localize("UTC")
    assert len(cleaned) == 47 and not set(utc[[3, 5, 6]]) & set(cleaned.index)
    assert np.isnan(cleaned.loc[utc[40], "fin_fk"]) and np.isnan(cleaned.loc[utc[41], "raw_close"])
    assert np.isfinite(cleaned[PRICES].to_numpy()).all() and not np.isinf(cleaned.to_numpy()).any()


def test_empty_or_infinite_volume_becomes_zero():
    base = table(50)
    cleaned = clean_candles(put(put(base, [0, 7], "volume", np.nan), [8], "volume", np.inf))
    assert list(cleaned["volume"].iloc[[0, 7, 8]]) == [0.0, 0.0, 0.0] and len(cleaned) == 50
    assert cleaned["volume"].iloc[9] == base["volume"].iloc[9] and cleaned["volume"].notna().all()


def test_only_candle_and_ratio_columns_stay_in_their_fixed_order():
    base = table(20)
    mixed = base[["fin_roe", "close", "raw_close", "volume", "fin_fk", "open", "high", "low"]].assign(ek=1, not_="a")
    assert list(clean_candles(mixed).columns) == [*PRICES, "volume", "raw_close", "fin_roe", "fin_fk"]
    assert list(clean_candles(base.drop(columns=["raw_close", *RATIOS])).columns) == [*PRICES, "volume"]
    with pytest.raises(KeyError):
        clean_candles(base.drop(columns="volume"))


# ---------- 4. Uygulama üzerinden ----------

def use_old_path(monkeypatch) -> None:
    """Uygulamanın bütün yolları eski temizliği kullansın (ad, onu alan her modülde değişir)."""
    for name, module in list(sys.modules.items()):
        if name.startswith("vela.") and getattr(module, "clean_candles", None) is candles.clean_candles:
            monkeypatch.setattr(module, "clean_candles", reference_clean_candles)


def test_candle_and_score_answers_are_the_same_as_with_the_old_path(make, monkeypatch):  # noqa: F811
    client, _ = make({"Altılı": SCORED})

    def answers():
        bars = client.get("/api/candles", params={"symbol": "GARAN.IS", "timeframe": "1d"}, headers=OWN)
        weekly = client.get("/api/candles", params={"symbol": "AKBNK.IS", "timeframe": "1w"}, headers=OWN)
        ranking = client.post("/api/factor/score", json={"universe": "Altılı"}, headers=OWN)
        assert bars.status_code == weekly.status_code == ranking.status_code == 200, (bars.text[:300], ranking.text[:300])
        return bars.json(), weekly.json(), ranking.json()

    new = answers()
    use_old_path(monkeypatch)
    old = answers()
    assert len(new[0]["candles"]) > 1000 and len(new[2]["rows"]) >= 5
    assert new == old
