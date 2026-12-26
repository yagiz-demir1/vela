"""G-1081: "Şimdi güncelle" bir sembol için 27 yılı yeniden okumaz ve yeniden yazmaz; sonuç eski yolla aynı.

Ölçüm (23.12.2026, Yağız'ın bilgisayarı): 1.204 sembol 10 dk 6 sn; sembol başına yaklaşık 0,40 sn bizim işlememiz,
0,25 sn Yahoo. Bulutta sahte paketle sembol başına 340 ms: paketin 27 yıl dosyasını okuma 125, önbellek CSV'sini baştan
yazma 77, haftalık/aylık mum kurma 51, depo yazma 30, önbellek okuma 28.

Değişiklikler ve her birinin eski hâli (bu dosyada `reference_*`: G-1081 öncesi kod, aynen):

1. Paket: son günler istenirken sadece son yılların dosyaları okunur (`pack.read_symbol(since=...)`).
2. Önbellek: dosyanın değişmeyen başı yeniden yazılmaz, sadece değişen son satırlar yazılır (`loader._save_cache_csv`);
   dosya, baştan yazılmış hâliyle bayt bayt aynıdır.
3. Haftalık/aylık mum: dönemler bir kez bulunur (`store.resample_prices`).
4. İş sürerken durum sorgusu her seferinde bütün depo dosyalarına bakmaz.
5. Windows'ta başka bir programın tuttuğu dosya ("dosya kullanımda") kısa aralıklarla yeniden denenir; yine olmazsa o
   sembol işin sonunda bir kez daha güncellenir.
6. Önbellek dosyası Arrow okuyucusuyla okunur (`loader._parse_cache_csv`); tablo pandas'ın okuduğuyla bit bit aynıdır.
7. Dört işçi Yahoo'yu birlikte bekler ama hesabı sırayla yapar (`data/turn.py`): aynı anda hesap yapan iş
   parçacıkları birbirini bekletiyordu (sembol başına 88 ms'lik iş 231 ms sürüyordu).

Hız süreyle değil yapılan işle ölçülür (okunan dosya, biçimlenen satır, Python çağrısı): makineye ve yüke göre değişmez.
"""

import json
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_hiz_g670 import daily_frame, python_calls
from vela.data import atomic, loader, old_prices, pack, pack_sync, parquet_file, store, yahoo_errors
from vela.data.history import DEFAULT_START, lacks_early_years
from vela.data.loader import _fetch_yfinance as real_fetch  # testlerde kapatılmadan önceki gerçek işlev
from vela.data.quality import without_stray_closes
from vela.data.symbols import is_delisted, load_symbols
from vela.data.turn import in_turn
from vela.web import data_refresh_api
from vela.web.app import create_app

PACK_DAY = "2026-12-08"


def adjusted_history(seed: int, start: str = "2000-01-03", end: str = PACK_DAY, dividends: int = 6) -> pd.DataFrame:
    """Temettüleri olan sahte hisse: düzeltilmiş OHLCV ve ham kapanış (düzeltme çarpanı birkaç adımlı)."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, end)
    raw = 40 * np.exp(np.cumsum(rng.normal(0.0002, 0.02, len(index))))
    factor = np.ones(len(index))
    for at in sorted(rng.choice(max(len(index) - 10, 1), min(dividends, max(len(index) - 10, 1)), replace=False)):
        factor[:at] *= 1 - rng.uniform(0.005, 0.04)  # temettü günü: önceki günler küçülür
    close = raw * factor
    return pd.DataFrame({"open": close * 0.99, "high": close * 1.012, "low": close * 0.985, "close": close,
                         "volume": rng.integers(1_000, 900_000, len(index)).astype(float), "raw_close": raw},
                        index=index)


def extended(frame: pd.DataFrame, end: str, seed: int = 99) -> pd.DataFrame:
    """Tablonun `end` gününe kadar uzatılmış hâli (eski günler aynı kalır)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(frame.index[-1] + pd.Timedelta(days=1), end)
    close = float(frame["close"].iloc[-1]) * np.exp(np.cumsum(rng.normal(0.0002, 0.02, len(days))))
    more = pd.DataFrame({"open": close * 0.99, "high": close * 1.012, "low": close * 0.985, "close": close,
                         "volume": rng.integers(1_000, 900_000, len(days)).astype(float), "raw_close": close},
                        index=days)
    return pd.concat([frame, more])


class Source:
    """Sahte kaynak: verilen tablodan istenen aralığı döndürür, istekleri kaydeder."""

    def __init__(self, data, fail: bool = False, tz: str | None = None):
        self.data, self.fail, self.tz, self.calls = data, fail, tz, []

    def __call__(self, ticker, start, end):
        self.calls.append((ticker, start, end))
        if self.fail:
            raise OSError("Yahoo kapalı")
        df = self.data
        out = df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))].copy()
        if self.tz:
            out.index = out.index.tz_localize(self.tz)
        return out


def read_file_names(monkeypatch) -> list[str]:
    """Bundan sonra `parquet_file.read` ile okunan dosyaların adları."""
    names: list[str] = []
    real = parquet_file.read

    def counting(path, *args, **kwargs):
        names.append(Path(path).name)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(parquet_file, "read", counting)
    return names


# ---------- 1. Paket: sadece son yıllar ----------

def reference_pack_first(fetch, pack_dir=None):
    """G-1081 öncesi `pack_sync.pack_first` (aynen; arka plandaki paket denetimi hariç): her istekte sembolün bütün
    yılları okunur."""

    def wrapped(ticker: str, start: str, end: str) -> pd.DataFrame:
        from vela.data.loader import _normalize

        data = pack_sync.stored(ticker, pack_dir)
        if data.empty:
            return fetch(ticker, start, end)
        first, last = pd.Timestamp(start), pd.Timestamp(end)
        if first < pd.Timestamp(DEFAULT_START) and lacks_early_years(ticker, data.index[0]):
            head = _normalize(fetch(ticker, start, data.index[0].strftime("%Y-%m-%d")))
            if head.empty or lacks_early_years(ticker, pd.DatetimeIndex(head.index).tz_localize(None)[0]):
                raise ValueError(f"{ticker}: 2000 öncesi fiyatlar eksik geldi")
            head.index = pd.DatetimeIndex(head.index).tz_localize(None).normalize()
            data = pd.concat([head[head.index < data.index[0]], data])
        part = data[(data.index >= first) & (data.index < last)]
        final = data.index[-1]
        if last <= final + pd.Timedelta(days=1) or is_delisted(ticker):
            return part
        try:
            tail = _normalize(fetch(ticker, final.strftime("%Y-%m-%d"), end))
        except Exception:  # noqa: BLE001
            return part
        tail.index = pd.DatetimeIndex(tail.index).tz_localize(None) if pd.DatetimeIndex(tail.index).tz else tail.index
        tail.index = pd.DatetimeIndex(tail.index).normalize()
        if final in tail.index and ticker in old_prices.RATES:
            part = part[part.index < final]
            final -= pd.Timedelta(days=1)
        elif final in tail.index:
            seam = without_stray_closes(ticker, pd.concat([data[data.index < final].iloc[-2:], tail.loc[[final]]]))
            old, new = float(data.at[final, "close"]), float(seam.at[final, "close"])
            if abs(new - old) > pack_sync.SEAM_RTOL * abs(old):
                fresh = fetch(ticker, start, end)
                if fresh is None or fresh.empty or not pack_sync.spliced_version(ticker, pack_dir):
                    return fresh
                fresh = _normalize(fresh)
                joined = old_prices.splice(old_prices.fix_close(old_prices.fix_raw(fresh, data), data), data)
                return joined[joined.index >= first]
        newer = tail[(tail.index > final) & (tail.index >= first) & (tail.index < last)]
        return pd.concat([part, newer]) if not newer.empty else part

    return wrapped


def test_pack_read_since_a_year_equals_those_years_of_the_whole_read(tmp_path):
    folder = tmp_path / "paket"
    starts = ["2000-01-03", "1990-01-02", "2015-06-01", "2026-12-07", "2000-01-03"]
    prices = {f"S{i}": adjusted_history(i, start=start) for i, start in enumerate(starts)}
    prices["S4"] = prices["S4"][prices["S4"].index < "2019-03-01"]  # paketteki son günü eski (işlemi durmuş)
    pack.write(folder, prices, pd.Timestamp(PACK_DAY))
    for symbol in prices:
        whole = pack.read_symbol(folder, symbol)
        assert len(whole) == len(prices[symbol])
        for since in (1980, 2000, 2016, 2019, 2025, 2026, 2027):
            part = pack.read_symbol(folder, symbol, since=since)
            expected = whole[whole.index.year >= since]
            assert len(part) == len(expected)
            if len(expected):  # boş tabloda indeksin birimi karşılaştırılmaz
                pd.testing.assert_frame_equal(part, expected, check_exact=True, check_freq=False)


def test_recent_request_reads_only_the_last_year_files_of_the_pack(tmp_path, monkeypatch):
    folder = tmp_path / "paket"
    history = adjusted_history(1)
    pack.write(folder, {"AAA": history, "BBB": adjusted_history(2)}, pd.Timestamp(PACK_DAY))
    assert len([p for p in folder.iterdir() if p.name.startswith("fiyat-")]) == 27  # 2000–2026
    source = Source(extended(history, "2026-12-10"))
    names = read_file_names(monkeypatch)
    df = pack_sync.pack_first(source, folder)("AAA", "2026-12-04", "2026-12-11")
    assert sorted(names) == ["duzeltme.parquet", "fiyat-2026.parquet"]
    assert source.calls == [("AAA", PACK_DAY, "2026-12-11")]
    assert list(df.index) == list(pd.bdate_range("2026-12-04", "2026-12-10"))


def test_first_days_of_a_year_also_read_the_year_before(tmp_path, monkeypatch):
    """Paketin o yılda üçten az günü varsa dikiş karşılaştırması için önceki yıl da okunur (yine 27 yıl değil)."""
    prices, source, ticker, start, end, _ = pack_cases()["yilin ilk gunleri"]
    folder = tmp_path / "paket"
    pack.write(folder, prices, pd.Timestamp("2026-01-02"))
    names = read_file_names(monkeypatch)
    df = pack_sync.pack_first(source, folder)(ticker, start, end)
    assert set(names) == {"duzeltme.parquet", "fiyat-2025.parquet", "fiyat-2026.parquet"}
    assert list(df.index) == list(pd.bdate_range("2026-01-02", "2026-01-06"))


def pack_cases() -> dict:
    """Ad → (paketteki tablolar, kaynak, sembol, başlangıç, bitiş, pakette "düzeltilmiş" işaretli semboller)."""
    base = adjusted_history(3)
    longer = extended(base, "2026-12-10")
    dividend = longer.copy()
    dividend.loc[dividend.index < "2026-12-10", ["open", "high", "low", "close"]] *= 0.98  # paketten sonra temettü
    stopped = base[base.index < "2019-03-01"]
    new_year = base[base.index <= "2026-01-02"]  # paketin o yılda iki günü var: dikiş için önceki yıl da gerekir
    young = adjusted_history(4, start="2026-12-07")
    rate = adjusted_history(5, dividends=0)
    moved = extended(rate, "2026-12-10")
    moved.loc[pd.Timestamp(PACK_DAY), "close"] *= 1.002  # paketin son günü kaynakta başka (gün kapanmamıştı)
    early = adjusted_history(6, start="1987-12-30")
    late = early[early.index >= "2000-01-03"]
    return {
        "son gunler kaynaktan": ({"AAA": base}, Source(longer), "AAA", "2026-12-04", "2026-12-11", {}),
        "hepsi pakette": ({"AAA": base}, Source(longer), "AAA", "2026-11-02", "2026-12-09", {}),
        "ocak basi": ({"AAA": base}, Source(longer), "AAA", "2026-01-02", "2026-12-11", {}),
        "yilin ilk gunleri": ({"AAA": new_year}, Source(extended(new_year, "2026-01-06")), "AAA", "2026-01-02",
                              "2026-01-07", {}),
        "butun gecmis": ({"AAA": base}, Source(longer), "AAA", DEFAULT_START, "2026-12-11", {}),
        "temettu": ({"AAA": base}, Source(dividend), "AAA", "2026-12-04", "2026-12-11", {}),
        "temettu duzeltilmis sembol": ({"AAA": base}, Source(dividend), "AAA", "2026-12-04", "2026-12-11",
                                       {"AAA": "v1"}),
        "kaynak kapali": ({"AAA": base}, Source(None, fail=True), "AAA", "2026-12-04", "2026-12-11", {}),
        "saat dilimli kaynak": ({"AAA": base}, Source(longer, tz="America/New_York"), "AAA", "2026-12-04",
                                "2026-12-11", {}),
        "paketi eski biten": ({"AAA": stopped}, Source(extended(stopped, "2026-12-10")), "AAA", "2026-12-04",
                              "2026-12-11", {}),
        "pakette iki gunu olan": ({"AAA": young}, Source(extended(young, "2026-12-10")), "AAA", "2026-12-04",
                                  "2026-12-11", {}),
        "pakette yok": ({"AAA": base}, Source(longer), "BBB", "2026-12-04", "2026-12-11", {}),
        "kur": ({"EURUSD=X": rate}, Source(moved), "EURUSD=X", "2026-12-04", "2026-12-11", {}),
        "eski yillar pakette": ({"^GDAXI": early}, Source(extended(early, "2026-12-10")), "^GDAXI", "1987-12-30",
                                "2026-12-11", {}),
        "eski yillar kaynaktan": ({"^GDAXI": late}, Source(extended(early, "2026-12-10")), "^GDAXI", "1987-12-30",
                                  "2026-12-11", {}),
        "eski yillari olan sembolun son gunleri": ({"^GDAXI": early}, Source(extended(early, "2026-12-10")),
                                                   "^GDAXI", "2026-12-04", "2026-12-11", {}),
    }


def outcome(read, ticker, start, end):
    try:
        return read(ticker, start, end)
    except Exception as error:  # noqa: BLE001 (iki yolun hatası da karşılaştırılır)
        return f"{type(error).__name__}: {error}"


@pytest.mark.parametrize("name", list(pack_cases()))
def test_pack_first_gives_what_reading_the_whole_pack_gave(tmp_path, name):
    prices, source, ticker, start, end, spliced = pack_cases()[name]
    folder = tmp_path / "paket"
    pack.write(folder, prices, pd.Timestamp(PACK_DAY), spliced=spliced)
    new = outcome(pack_sync.pack_first(source, folder), ticker, start, end)
    asked, source.calls = list(source.calls), []
    old = outcome(reference_pack_first(source, folder), ticker, start, end)
    assert asked == source.calls  # kaynağa aynı istekler, aynı sırayla
    if isinstance(old, str) or old is None:
        assert new == old or (new is None and old is None)
    else:
        pd.testing.assert_frame_equal(new, old, check_exact=True)
        assert len(old)  # karşılaştırma boş tabloyla yapılmış olmasın


def test_rescaled_spliced_symbol_is_joined_with_the_whole_pack_history(tmp_path, monkeypatch):
    """Paketten sonra düzeltme değişmiş ve sembol pakette ikinci kaynakla düzeltilmiş: birleştirme paketin bütün
    geçmişini ister, son yıllar yetmez."""
    prices, source, ticker, start, end, spliced = pack_cases()["temettu duzeltilmis sembol"]
    folder = tmp_path / "paket"
    pack.write(folder, prices, pd.Timestamp(PACK_DAY), spliced=spliced)
    seen = []
    real = old_prices.splice
    monkeypatch.setattr(old_prices, "splice", lambda df, old, *args: (seen.append(old.index[0]), real(df, old, *args))[1])
    pack_sync.pack_first(source, folder)(ticker, start, end)
    assert seen == [prices[ticker].index[0]]


# ---------- 2. Önbellek: sadece değişen son satırlar ----------

def long_frame(volume_as_int: bool = False, raw: bool = True) -> pd.DataFrame:
    frame = adjusted_history(7, end="2026-12-04")
    frame.index.name = None
    if volume_as_int:
        frame["volume"] = frame["volume"].astype("int64")
    if not raw:
        frame["raw_close"] = float("nan")
    return frame


def cache_cases() -> dict:
    """Ad → (dosyadaki tablo, yazılacak tablo, sadece son satırlar mı yazılmalı)."""
    old = long_frame()
    new_day = extended(old, "2026-12-07")
    changed = old.copy()
    changed.iloc[-1, changed.columns.get_loc("close")] *= 1.01
    three = extended(old, "2026-12-08")
    three.iloc[-5:-2, three.columns.get_loc("high")] *= 1.02
    middle = old.copy()
    middle.iloc[100, middle.columns.get_loc("low")] *= 0.5
    scaled = old.copy()
    scaled[["open", "high", "low", "close"]] *= 0.98
    whole = long_frame(volume_as_int=True)
    blank = long_frame(raw=False)
    zero = old.copy()
    zero.iloc[-1, zero.columns.get_loc("volume")] = 0.0
    minus_zero = zero.copy()
    minus_zero.iloc[-1, minus_zero.columns.get_loc("volume")] = -0.0
    hole = old.copy()
    hole.iloc[-1, hole.columns.get_loc("raw_close")] = float("nan")
    timed = extended(old, "2026-12-07")
    timed.index = timed.index[:-1].append(pd.DatetimeIndex([timed.index[-1] + pd.Timedelta(hours=17)]))
    wider = extended(old, "2026-12-07").assign(fazla=1.5)
    many = extended(old, "2028-12-29")
    return {
        "yeni gun": (old, new_day, True),
        "son gun degisti": (old, changed, True),
        "son gunler degisti ve yeni gunler": (old, three, True),
        "degisiklik yok": (old, old.copy(), True),
        "son gun dustu": (old, old.iloc[:-1], True),
        "ortadan degisti": (old, middle, False),
        "yeniden olceklendi": (old, scaled, False),
        "cok yeni gun": (old, many, False),
        "tam sayi hacim": (whole, extended(whole, "2026-12-07").astype({"volume": "int64"}), True),
        "hacim tam sayidan kesirliye": (whole, extended(whole.astype({"volume": float}), "2026-12-07"), False),
        "ham kapanis bos": (blank, extended(blank, "2026-12-07").assign(raw_close=float("nan")), True),
        "eksi sifir": (zero, minus_zero, True),
        "bos deger doldu": (hole, old.copy(), True),
        "deger bosaldi": (old, hole, True),
        "saatli gun": (old, timed, False),
        "sutun eklendi": (old, wider, False),
        "tek satirlik dosya": (old.iloc[:1], old.iloc[:2], True),
        "bos tablodan": (old.iloc[:0], old.iloc[:3], False),
    }


def formatted_rows(monkeypatch) -> list[int]:
    """Bundan sonraki her `to_csv` çağrısında biçimlenen satır sayısı."""
    rows: list[int] = []
    real = pd.DataFrame.to_csv

    def counting(self, *args, **kwargs):
        rows.append(len(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "to_csv", counting)
    return rows


@pytest.mark.parametrize("name", list(cache_cases()))
def test_cache_file_is_byte_for_byte_what_a_whole_rewrite_gives(tmp_path, monkeypatch, name):
    old, new, only_tail = cache_cases()[name]
    path, whole = tmp_path / "AAA.csv", tmp_path / "bastan.csv"
    old.to_csv(path)
    new.to_csv(whole)
    rows = formatted_rows(monkeypatch)
    loader._save_cache_csv(path, new)
    assert path.read_bytes() == whole.read_bytes()
    if only_tail:
        assert sum(rows) <= 8, rows  # 27 yıl (7.000 satır) değil, değişen son satırlar ve bir karşılaştırma satırı
    else:
        assert max(rows) == len(new)  # bu durumda dosya baştan yazılır
    pd.testing.assert_frame_equal(loader._read_cache_csv(path), loader._read_cache_csv(whole), check_exact=True)


def test_unchanged_cache_file_is_not_written_at_all(tmp_path):
    old = long_frame()
    path = tmp_path / "AAA.csv"
    old.to_csv(path)
    before = path.stat()
    time.sleep(0.01)
    loader._save_cache_csv(path, loader._read_cache_csv(path))
    after = path.stat()
    assert (after.st_mtime_ns, after.st_size) == (before.st_mtime_ns, before.st_size)


@pytest.mark.parametrize("ending", ["\r\n", "\n"])
def test_cache_file_with_another_line_ending_is_rewritten_whole(tmp_path, ending):
    """Dosya başka satır sonuyla yazılmışsa (başka işletim sisteminden taşınmış) sona ekleme iki biçimi karıştırırdı."""
    if ending == os.linesep:
        pytest.skip("bu işletim sisteminin kendi satır sonu")
    old = long_frame()
    path, whole = tmp_path / "AAA.csv", tmp_path / "bastan.csv"
    old.to_csv(path, lineterminator=ending)
    new = extended(old, "2026-12-07")
    new.to_csv(whole)
    loader._save_cache_csv(path, new)
    assert path.read_bytes() == whole.read_bytes()


def test_cache_file_without_a_final_line_ending_is_rewritten_whole(tmp_path):
    old = long_frame()
    path, whole = tmp_path / "AAA.csv", tmp_path / "bastan.csv"
    old.to_csv(path)
    path.write_bytes(path.read_bytes().rstrip(b"\r\n"))  # yarım kalmış yazma
    new = extended(old, "2026-12-07")
    new.to_csv(whole)
    loader._save_cache_csv(path, new)
    assert path.read_bytes() == whole.read_bytes()


def test_cache_read_after_a_tail_write_sees_the_new_rows(tmp_path):
    """Bellekteki okuma kaydı eski dosyayı göstermez (dosya boyutu aynı kalsa da)."""
    old = long_frame()
    path = tmp_path / "AAA.csv"
    old.to_csv(path)
    assert loader._read_cache_csv(path)["close"].iloc[-1] == old["close"].iloc[-1]
    new = old.copy()
    new.iloc[-1, new.columns.get_loc("close")] = float(old["close"].iloc[-1]) + 1e-9  # aynı uzunlukta metin olabilir
    loader._save_cache_csv(path, new)
    assert loader._read_cache_csv(path)["close"].iloc[-1] == new["close"].iloc[-1]


def reference_read_cache_csv(path: Path) -> pd.DataFrame:
    """G-1081 öncesi önbellek okuması (aynen)."""
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def pandas_reads(monkeypatch) -> list[str]:
    """Bundan sonra pandas'ın CSV okuyucusuyla okunan dosyalar."""
    names: list[str] = []
    real = pd.read_csv
    monkeypatch.setattr(pd, "read_csv", lambda path, *args, **kwargs: (names.append(Path(path).name), real(path, *args, **kwargs))[1])
    return names


def assert_same_table(new: pd.DataFrame, old: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(new, old, check_exact=True, check_freq=True)
    assert new.index.dtype == old.index.dtype and new.index.name == old.index.name
    assert list(new.dtypes) == list(old.dtypes) and new.columns.dtype == old.columns.dtype
    for column in old.columns:
        if old[column].dtype == np.dtype("float64"):  # 0.0 ile -0.0 ve son basamak dahil
            assert np.array_equal(new[column].to_numpy().view("int64"), old[column].to_numpy().view("int64")), column


@pytest.mark.parametrize("name", list(cache_cases()))
def test_cache_reader_gives_what_the_pandas_reader_gave(tmp_path, monkeypatch, name):
    path = tmp_path / "AAA.csv"
    cache_cases()[name][1].to_csv(path)
    old = reference_read_cache_csv(path)
    slow = pandas_reads(monkeypatch)
    assert_same_table(loader._parse_cache_csv(path), old)
    assert slow == ([] if name not in ("saatli gun",) else ["AAA.csv"])  # düz dosyada pandas okuyucusu çalışmaz


def test_cache_reader_keeps_every_bit_of_the_numbers(tmp_path, monkeypatch):
    """Rastgele bit dizileri (çok küçük sayılar, 17 basamaklı sayılar), sonsuzlar, boşlar ve eksi sıfır."""
    rng = np.random.default_rng(3)
    values = rng.integers(-2**63, 2**63 - 1, 60_000, dtype="int64").view("float64").copy()
    values = values[np.abs(values) < 9e18]  # daha büyüğü (ve boş değer) aşağıdaki testte: pandas okur
    values[:5] = [float("inf"), float("-inf"), -0.0, 0.0, 5e-324]
    frame = pd.DataFrame({"open": values, "close": values[::-1], "volume": rng.integers(0, 10**12, len(values)),
                          "raw_close": np.where(rng.random(len(values)) < 0.1, np.nan, values)},
                         index=pd.date_range("1900-01-01", periods=len(values)))
    path = tmp_path / "AAA.csv"
    frame.to_csv(path)
    old = reference_read_cache_csv(path)
    slow = pandas_reads(monkeypatch)
    new = loader._parse_cache_csv(path)
    assert slow == [] and len(new) == len(values) > 30_000
    assert_same_table(new, old)
    assert np.array_equal(new["open"].to_numpy().view("int64"), values.view("int64"))  # yazılan sayı geri geldi
    assert new["volume"].dtype == np.dtype("int64")


def test_cache_reader_leaves_huge_numbers_to_pandas(tmp_path, monkeypatch):
    """9,2e18 ve üstü: yazı int64'e sığmayan bir tam sayı olabilir, pandas onu başka türle okur."""
    rng = np.random.default_rng(4)
    values = rng.integers(-2**63, 2**63 - 1, 4_000, dtype="int64").view("float64").copy()
    values = values[np.isfinite(values)]
    frame = pd.DataFrame({"open": values, "close": 1.0, "volume": 1}, index=pd.date_range("1990-01-01", periods=len(values)))
    path = tmp_path / "AAA.csv"
    frame.to_csv(path)
    old = reference_read_cache_csv(path)
    slow = pandas_reads(monkeypatch)
    assert_same_table(loader._parse_cache_csv(path), old)
    assert slow == ["AAA.csv"] and np.abs(values).max() > 1e300


def odd_files() -> dict[str, str]:
    """Programın yazmadığı ya da yarım kalmış dosyalar: sonuç (ya da hata) pandas okuyucusununkiyle aynı olmalı."""
    head = ",open,high,low,close,volume,raw_close\n"
    rows = "2026-12-01,1.5,2.5,1.0,2.0,100,2.0\n2026-12-02,2.5,3.5,2.0,3.0,200,3.0\n2026-12-03,3.5,4.5,3.0,4.0,300,4.0\n"
    return {
        "bos dosya": "",
        "sadece baslik": head,
        "satir sonu eksik": head + rows.rstrip("\n"),
        "yarim satir": head + rows + "2026-12-04,4.5,5.5",
        "windows satir sonu": (head + rows).replace("\n", "\r\n"),
        "saatli gunler": head + rows.replace("2026-12-02,", "2026-12-02 17:30:00,"),
        "hep saatli": head + rows.replace(",1.5", " 00:00:00,1.5").replace(",2.5,3.5", " 00:00:00,2.5,3.5").replace(",3.5,4.5", " 00:00:00,3.5,4.5"),
        "baska tarih bicimi": head + rows.replace("2026-12-0", "0").replace(",1.5", ".12.2026,1.5"),
        "tarih degil": head + rows.replace("2026-12-02", "yarin"),
        "bos gun": head + rows.replace("2026-12-02", ""),
        "adli indeks": "date" + head + rows,
        "metin sutunu": head.replace("raw_close", "not") + rows.replace(",3.0\n", ",x\n"),
        "dogru yanlis": head + rows.replace(",2.0\n", ",True\n").replace(",3.0\n", ",False\n").replace(",4.0\n", ",True\n"),
        "tirnakli sayi": head + rows.replace(",100,", ',"100",'),
        "bosluklu sayi": head + rows.replace(",100,", ", 100,"),
        "bos hucreler": head + rows.replace(",200,", ",,").replace(",4.0\n", ",\n"),
        "bos sutun": head + rows.replace(",2.0\n", ",\n").replace(",3.0\n", ",\n").replace(",4.0\n", ",\n"),
        "yok yazilari": head + rows.replace(",200,", ",NA,").replace(",3.5,4.5", ",null,nan"),
        "none yazisi": head + rows.replace(",200,", ",None,"),
        "buyuk tam sayi": head + rows.replace(",100,", ",9007199254740993,").replace(",200,", ","),
        "cok buyuk tam sayi": head + rows.replace(",100,", ",99999999999999999999,"),
        "sifirla baslayan": head + rows.replace(",100,", ",007,"),
        "arti isaretli": head + rows.replace(",1.5,", ",+1.5,"),
        "ussel": head + rows.replace(",1.5,", ",1.5e-05,").replace(",2.5,3.5", ",2E3,3.5"),
        "sonsuz": head + rows.replace(",1.5,", ",inf,").replace(",2.5,3.5", ",-inf,Infinity"),
        "ayni ad iki kez": head.replace("raw_close", "close") + rows,
        "ayni gun iki kez": head + rows + rows,
        "sirasiz gunler": head + "".join(reversed(rows.splitlines(keepends=True))),
        "fazla sutun": head + rows.replace(",2.0\n", ",2.0,9\n"),
        "tek sutun": "\n2026-12-01\n2026-12-02\n",
        "eski tarih": head + rows.replace("2026-12-01", "1650-03-04"),
        "bos satir": head + rows.replace("\n2026-12-03", "\n\n2026-12-03"),
        "bom": "\ufeff" + head + rows,
    }


@pytest.mark.parametrize("name", list(odd_files()))
def test_cache_reader_matches_pandas_on_odd_files(tmp_path, name):
    path = tmp_path / "AAA.csv"
    path.write_bytes(odd_files()[name].encode("utf-8"))
    try:
        old = reference_read_cache_csv(path)
    except Exception as error:  # noqa: BLE001 (hata da aynı olmalı)
        with pytest.raises(type(error)):
            loader._parse_cache_csv(path)
        return
    assert_same_table(loader._parse_cache_csv(path), old)


def test_cache_read_of_a_long_history_does_no_python_work_per_row(tmp_path):
    path = tmp_path / "AAA.csv"
    long_frame().to_csv(path)
    assert python_calls(loader._parse_cache_csv, path) < 400  # 7.000 satır


def run_updates(cache_dir: Path, monkeypatch, whole_rewrite: bool) -> list:
    """Aynı güncelleme sırası; her adımdan sonra (dönen tablo, önbellek dosyası, kayıt) saklanır."""
    if whole_rewrite:  # G-1081 öncesi: önbellek her seferinde baştan yazılır ve pandas ile okunur
        monkeypatch.setattr(loader, "_save_cache_csv", lambda path, merged: merged.to_csv(path))
        monkeypatch.setattr(loader, "_parse_cache_csv", reference_read_cache_csv)
    base = adjusted_history(8, start="2001-01-02", end="2026-12-04")
    day2 = extended(base, "2026-12-07")
    midday = extended(day2, PACK_DAY)
    final = midday.copy()
    final.iloc[-1, final.columns.get_loc("close")] *= 1.003  # gün içi fiyatı kapanışa döndü
    dividend = extended(final, "2026-12-09")
    dividend.loc[dividend.index < "2026-12-09", ["open", "high", "low", "close"]] *= 0.97

    def at(day: int, hour: int) -> datetime:
        return datetime(2026, 12, day, hour, 0, tzinfo=UTC)

    steps = [  # (kaynaktaki veri, başlangıç, bitiş, an); tanımsız sembolde gün ertesi gün 00:29 UTC'de kesinleşir
        (base, "2010-01-04", "2026-12-05", at(5, 1)),
        (base, "2010-01-04", "2026-12-05", at(5, 9)),  # yeni gün yok
        (day2, "2010-01-04", "2026-12-08", at(8, 1)),  # yeni gün
        (midday, "2010-01-04", "2026-12-09", at(8, 12)),  # gün ortası mumu
        (final, "2010-01-04", "2026-12-09", at(9, 1)),  # kapanış kesinleşti
        (final, "2001-01-02", "2026-12-09", at(9, 2)),  # daha eski başlangıç istendi: başa satır eklenir
        (dividend, "2001-01-02", "2026-12-10", at(10, 1)),  # temettü: bütün geçmiş yeniden ölçeklenir
        (dividend, "2001-01-02", "2026-12-10", at(10, 2)),
    ]
    seen = []
    for data, start, end, now in steps:
        loader.forget_latest_day("AAA", cache_dir=str(cache_dir))  # "Şimdi güncelle" böyle çağırır
        df = loader.load_prices("AAA", start, end, source=Source(data), cache_dir=str(cache_dir), now=now)
        seen.append((df, (cache_dir / "AAA.csv").read_bytes(), json.loads((cache_dir / "AAA.json").read_text())))
    return seen


def test_load_prices_leaves_the_same_cache_and_result_as_whole_rewrites(tmp_path, monkeypatch):
    new = run_updates(tmp_path / "yeni", monkeypatch, whole_rewrite=False)
    old = run_updates(tmp_path / "eski", monkeypatch, whole_rewrite=True)
    for step, ((df_new, csv_new, meta_new), (df_old, csv_old, meta_old)) in enumerate(zip(new, old, strict=True)):
        assert csv_new == csv_old, step
        assert meta_new == meta_old, step
        pd.testing.assert_frame_equal(df_new, df_old, check_exact=True, check_freq=True)
        assert df_new.attrs == df_old.attrs, step
    assert new[3][0].attrs[loader.UNFINISHED] == PACK_DAY  # sıra gün ortası durumunu da içeriyor
    assert len(new[0][1]) > 300_000 and len(new[5][1]) > len(new[4][1]) + 100_000  # uzun geçmiş; başa ekleme oldu


def test_new_day_formats_only_the_new_rows_of_a_long_history(tmp_path, monkeypatch):
    base = adjusted_history(8, end="2026-12-04")
    evening = datetime(2026, 12, 4, 23, 0, tzinfo=UTC)
    loader.load_prices("AAA", "2000-01-03", "2026-12-05", source=Source(base), cache_dir=str(tmp_path), now=evening)
    rows = formatted_rows(monkeypatch)
    loader.forget_latest_day("AAA", cache_dir=str(tmp_path))
    df = loader.load_prices("AAA", "2000-01-03", "2026-12-08", source=Source(extended(base, "2026-12-07")),
                            cache_dir=str(tmp_path), now=evening.replace(day=7))
    assert df.index[-1] == pd.Timestamp("2026-12-07") and len(df) > 7_000
    assert sum(rows) <= 8, rows


# ---------- 3. Haftalık ve aylık mum ----------

def reference_resample_prices(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """G-1081 öncesi `store.resample_prices` (aynen): dönemler iki kez bulunur (mumlar ve mumun tarihi için)."""
    if timeframe == "1w":
        rule = "W"
    elif timeframe == "1mo":
        rule = "ME"
    else:
        raise ValueError(f"Bilinmeyen zaman dilimi: {timeframe}")

    if df.empty:
        return df.copy()

    agg_rules = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum"
    }
    if "raw_close" in df.columns:
        agg_rules["raw_close"] = "last"
    for column in df.columns:
        if str(column).startswith("fin_"):
            agg_rules[column] = store.last_row

    resampled = store.resample_agg(df, rule, agg_rules)
    actual_dates = df.index.to_series().resample(rule).max()
    resampled.index = actual_dates
    resampled.index.name = "date"
    return resampled.dropna(subset=["close"])


def resample_cases() -> dict:
    base = daily_frame()  # iki tam hafta ve bir tam ay boş
    rng = np.random.default_rng(5)
    holes = base.copy()
    holes.loc[holes.index[rng.choice(len(holes), 300, replace=False)], "close"] = float("nan")
    holes.loc[holes.index[rng.choice(len(holes), 300, replace=False)], ["open", "volume"]] = float("nan")
    holes.iloc[1000:1040, holes.columns.get_loc("close")] = float("nan")  # haftalarca kapanış yok
    holes.iloc[3000:3010, :] = float("nan")
    ratios = base.copy()
    ratios["fin_fk"] = rng.normal(12, 3, len(base))
    ratios.loc[ratios.index[rng.choice(len(base), 900, replace=False)], "fin_fk"] = float("nan")
    ratios["fin_pddd"] = float("nan")
    labelled = ratios.copy()
    labelled["fin_not"] = "a"
    times = base.copy()
    times.index = times.index + pd.Timedelta(hours=18)
    weekend = base.copy()
    weekend.index = weekend.index.where(np.arange(len(base)) % 9 != 0, weekend.index + pd.Timedelta(days=2, hours=3))
    weekend = weekend[~weekend.index.duplicated()].sort_index()
    doubled = pd.concat([base.iloc[:50], base.iloc[40:200]]).sort_index()
    return {
        "duz": base,
        "bosluklu": holes,
        "tam sayi hacim": base.astype({"volume": "int64"}),
        "ham kapanis yok": base.drop(columns="raw_close"),
        "oranli": ratios,
        "metin sutunlu": labelled,
        "saatli": times,
        "hafta sonu gunleri": weekend,
        "saat dilimli": daily_frame(tz="Europe/Istanbul"),
        "sirasiz": base.iloc[::-1],
        "ayni gun iki kez": doubled,
        "tek gun": base.iloc[:1],
        "iki gun": base.iloc[4:6],
        "bos": base.iloc[:0],
        "kapanis hep bos": base.assign(close=float("nan")),
        "saniye birimli": base.set_axis(base.index.as_unit("s")),
        "nanosaniye birimli": base.set_axis(base.index.as_unit("ns")),
        "adsiz indeks": base.rename_axis(None),
        "1970 oncesi": base.set_axis(base.index - pd.Timedelta(weeks=52 * 45)),
        "isaretli": base.copy(),
    }


@pytest.mark.parametrize("timeframe", ["1w", "1mo"])
@pytest.mark.parametrize("name", list(resample_cases()))
def test_weekly_and_monthly_bars_equal_the_old_resample(name, timeframe):
    df = resample_cases()[name]
    if name == "isaretli":
        df.attrs[loader.UNFINISHED] = "2026-12-08"
    new, old = store.resample_prices(df, timeframe), reference_resample_prices(df, timeframe)
    pd.testing.assert_frame_equal(new, old, check_exact=True, check_freq=True)
    assert new.index.dtype == old.index.dtype and new.index.name == old.index.name
    assert new.attrs == old.attrs
    assert len(old) or name in ("bos", "kapanis hep bos")


def test_unknown_timeframe_is_still_refused():
    with pytest.raises(ValueError, match="Bilinmeyen zaman dilimi"):
        store.resample_prices(daily_frame(), "2w")


def calendar_binnings(func, *args) -> int:
    """`func` çalışırken pandas'ın takvim dönemlerini kaç kez kurduğu (`resample`): haftalıkta işin asıl pahalı adımı."""
    count = [0]
    with pytest.MonkeyPatch.context() as patch:
        for kind in (pd.DataFrame, pd.Series):
            real = kind.resample

            def counting(self, *a, _real=real, **k):
                count[0] += 1
                return _real(self, *a, **k)

            patch.setattr(kind, "resample", counting)
        func(*args)
    return count[0]


@pytest.mark.parametrize("timeframe", ["1w", "1mo"])
def test_weekly_and_monthly_bars_are_built_without_the_calendar_binning(timeframe):
    """Eski yol dönemleri iki kez kuruyordu (mumlar ve mumun tarihi için); yenisi günlerden doğrudan bulur."""
    df = daily_frame()
    assert calendar_binnings(reference_resample_prices, df, timeframe) == 2
    assert calendar_binnings(store.resample_prices, df, timeframe) == 0
    assert python_calls(store.resample_prices, df, timeframe) < 5_000  # satır başına Python işi yok (6.400 gün)


# ---------- 4. Durum sorgusu ----------

def stored_symbols(root: Path, count: int = 3) -> list[str]:
    symbols = list(load_symbols()["symbol"][:count])
    for symbol in symbols:
        store.write_prices(symbol, adjusted_history(1, start="2026-11-02"), "1d", root=root)
    return symbols


def refresh_client(root: Path, refresh_one) -> TestClient:
    app = FastAPI()
    data_refresh_api.register_data_refresh_routes(app, store_root=root, refresh_one=refresh_one,
                                                  check_own_page=lambda request: None)
    return TestClient(app)


def wait_until_done(client) -> dict:
    for _ in range(500):
        state = client.get("/api/veri-guncelleme").json()
        if not state["is"]["calisiyor"]:
            return state
        time.sleep(0.01)
    raise AssertionError("güncelleme bitmedi")


def test_status_polls_during_a_job_do_not_look_at_every_file_each_time(tmp_path, monkeypatch):
    root = tmp_path / "depo"
    symbols = stored_symbols(root)
    release = threading.Event()

    def refresh_one(symbol):
        release.wait(10)
        store.write_prices(symbol, adjusted_history(1, start="2026-11-02"), "1d", root=root)
        return None

    looked = []
    real = data_refresh_api.store_path
    monkeypatch.setattr(data_refresh_api, "store_path", lambda *args, **kwargs: (looked.append(1), real(*args, **kwargs))[1])
    client = refresh_client(root, refresh_one)
    try:
        assert client.post("/api/veri-guncelleme").json()["is"]["toplam"] == len(symbols)
        looked.clear()
        for _ in range(20):
            state = client.get("/api/veri-guncelleme").json()
            assert state["is"]["calisiyor"] and state["sembol_sayisi"] == len(symbols)
        assert len(looked) <= 2 * len(load_symbols())  # 20 sorguda 20 kez değil
        started = time.time() * 1000
    finally:
        release.set()
    done = wait_until_done(client)
    assert done["is"]["biten"] == len(symbols) and done["is"]["hatalar"] == {}
    assert done["son_guncelleme"] >= started - 1000  # iş bitince dosyalara yeniden bakılır


def test_status_without_a_job_always_looks_at_the_files(tmp_path):
    root = tmp_path / "depo"
    client = refresh_client(root, lambda symbol: None)
    assert client.get("/api/veri-guncelleme").json()["sembol_sayisi"] == 0
    stored_symbols(root, 2)
    assert client.get("/api/veri-guncelleme").json()["sembol_sayisi"] == 2


# ---------- 5. "Dosya kullanımda" ----------

def busy_error() -> PermissionError:
    """Windows'ta başka bir programın tuttuğu dosyanın yerine yazılamaması (WinError 32)."""
    error = PermissionError(13, "The process cannot access the file because it is being used by another process")
    error.winerror = 32
    return error


def flaky_replace(monkeypatch, failures: int, error=busy_error) -> list[float]:
    """`os.replace` ilk `failures` çağrıda hata verir; dönen liste beklenen süreleri toplar (gerçekte beklenmez)."""
    waits: list[float] = []
    left = [failures]
    real = os.replace

    def replace(source, target):
        if left[0] > 0:
            left[0] -= 1
            raise error()
        return real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(atomic.time, "sleep", waits.append)
    return waits


def test_store_write_waits_for_a_file_another_program_holds(tmp_path, monkeypatch):
    frame = adjusted_history(1, start="2026-11-02")
    store.write_prices("AAA", frame.iloc[:-1], "1d", root=tmp_path)
    waits = flaky_replace(monkeypatch, failures=2)
    store.write_prices("AAA", frame, "1d", root=tmp_path)
    assert waits == list(atomic.BUSY_WAITS[:2])
    assert len(store.read_prices("AAA", root=tmp_path)) == len(frame)
    assert not list((tmp_path / "1d").glob("*.tmp"))


def test_text_write_waits_for_a_file_another_program_holds(tmp_path, monkeypatch):
    path = tmp_path / "AAA.json"
    atomic.atomic_write_text(path, "eski")
    waits = flaky_replace(monkeypatch, failures=3)
    atomic.atomic_write_text(path, "yeni")
    assert waits == list(atomic.BUSY_WAITS[:3]) and path.read_text(encoding="utf-8") == "yeni"


def test_write_gives_up_after_the_waits_and_keeps_the_old_file(tmp_path, monkeypatch):
    frame = adjusted_history(1, start="2026-11-02")
    store.write_prices("AAA", frame.iloc[:-1], "1d", root=tmp_path)
    waits = flaky_replace(monkeypatch, failures=1000)
    with pytest.raises(PermissionError):
        store.write_prices("AAA", frame, "1d", root=tmp_path)
    assert waits == list(atomic.BUSY_WAITS) and sum(waits) <= 2.0
    assert len(store.read_prices("AAA", root=tmp_path)) == len(frame) - 1
    assert not list((tmp_path / "1d").glob("*.tmp"))


def test_a_real_permission_error_is_not_waited_for(tmp_path, monkeypatch):
    waits = flaky_replace(monkeypatch, failures=1000, error=lambda: PermissionError(13, "Permission denied"))
    with pytest.raises(PermissionError):
        atomic.atomic_write_text(tmp_path / "AAA.json", "yeni")
    assert waits == []


def denied_error() -> PermissionError:
    """Windows'ta "erişim engellendi" (WinError 5): hedef başka programda açıkken de, salt okunurken de bu hata gelir."""
    error = PermissionError(13, "Access is denied")
    error.winerror = 5
    return error


def test_access_denied_is_waited_for_when_the_target_can_be_written(tmp_path, monkeypatch):
    path = tmp_path / "AAA.json"
    atomic.atomic_write_text(path, "eski")
    waits = flaky_replace(monkeypatch, failures=2, error=denied_error)
    atomic.atomic_write_text(path, "yeni")
    assert waits == list(atomic.BUSY_WAITS[:2]) and path.read_text(encoding="utf-8") == "yeni"


def test_access_denied_on_a_read_only_target_is_not_waited_for(tmp_path, monkeypatch):
    """Salt okunur hedefte beklemek hiçbir şeyi çözmez: her yazma 1,55 sn bekleyip hata vermesin."""
    path = tmp_path / "AAA.json"
    atomic.atomic_write_text(path, "eski")
    path.chmod(0o444)
    waits = flaky_replace(monkeypatch, failures=1000, error=denied_error)
    with pytest.raises(PermissionError):
        atomic.atomic_write_text(path, "yeni")
    path.chmod(0o644)
    assert waits == [] and path.read_text(encoding="utf-8") == "eski"
    assert not list(tmp_path.glob("*.tmp"))


def test_access_denied_without_a_target_is_not_waited_for(tmp_path, monkeypatch):
    waits = flaky_replace(monkeypatch, failures=1000, error=denied_error)
    with pytest.raises(PermissionError):
        atomic.atomic_write_text(tmp_path / "AAA.json", "yeni")
    assert waits == []


def test_waiting_for_a_busy_file_lets_the_other_workers_compute(tmp_path, monkeypatch):
    """Meşgul dosya beklenirken hesap sırası bırakılır: yoksa tek bir dosya dört işçiyi birden bekletirdi."""
    path = tmp_path / "AAA.json"
    atomic.atomic_write_text(path, "eski")
    turn, held = threading.Lock(), []
    flaky_replace(monkeypatch, failures=3)
    monkeypatch.setattr(atomic.time, "sleep", lambda seconds: held.append(turn.locked()))
    with in_turn(turn):
        atomic.atomic_write_text(path, "yeni")
        assert turn.locked()  # bekleme bitince sıra geri alınır
    assert held == [False] * 3 and path.read_text(encoding="utf-8") == "yeni"


def test_refresh_tries_symbols_with_a_busy_file_once_more_at_the_end(tmp_path, monkeypatch):
    root = tmp_path / "depo"
    busy, broken, fine = stored_symbols(root)
    calls: list[str] = []
    monkeypatch.setattr(data_refresh_api, "BUSY_RETRY_SECONDS", 0)

    def refresh_one(symbol):
        calls.append(symbol)
        if symbol == busy and calls.count(busy) == 1:
            return "[WinError 32] Dosya başka bir işlem tarafından kullanıldığından bu işlem dosyaya erişemiyor: 'x.parquet'"
        return "kaynak cevap vermedi" if symbol == broken else None

    client = refresh_client(root, refresh_one)
    client.post("/api/veri-guncelleme")
    done = wait_until_done(client)
    assert done["is"]["hatalar"] == {broken: "kaynak cevap vermedi"}  # başka hata yeniden denenmez
    assert sorted(calls) == sorted([busy, busy, broken, fine]) and calls[-1] == busy
    assert done["is"]["biten"] == done["is"]["toplam"] == 3


def test_a_file_that_stays_busy_is_reported(tmp_path, monkeypatch):
    root = tmp_path / "depo"
    symbols = stored_symbols(root, 1)
    monkeypatch.setattr(data_refresh_api, "BUSY_RETRY_SECONDS", 0)
    calls: list[str] = []
    message = "[Errno 13] Permission denied: 'x.csv'"
    client = refresh_client(root, lambda symbol: (calls.append(symbol), message)[1])
    client.post("/api/veri-guncelleme")
    assert wait_until_done(client)["is"]["hatalar"] == {symbols[0]: message}
    assert calls == symbols * 2  # bir kez daha denendi, üçüncü kez değil


@pytest.mark.parametrize("count, tries", [(3, 2), (4, 1)])
def test_refresh_does_not_ask_again_when_very_many_symbols_fail_the_same_way(tmp_path, monkeypatch, count, tries):
    """Sınırdan çok sembol aynı izin hatasını veriyorsa bu kısa süre tutulan dosya değildir (ör. yazılamayan klasör):
    hepsi için Yahoo'ya bir kez daha gidilmez. Sınıra kadar olanlar yeniden denenir."""
    root = tmp_path / "depo"
    symbols = stored_symbols(root, count)
    monkeypatch.setattr(data_refresh_api, "BUSY_RETRY_SECONDS", 0)
    monkeypatch.setattr(data_refresh_api, "BUSY_RETRY_LIMIT", 3)
    calls: list[str] = []
    message = "[Errno 13] Permission denied: 'x.csv'"
    client = refresh_client(root, lambda symbol: (calls.append(symbol), message)[1])
    client.post("/api/veri-guncelleme")
    assert wait_until_done(client)["is"]["hatalar"] == dict.fromkeys(symbols, message)
    assert sorted(calls) == sorted(symbols * tries)


# ---------- 6. Kayıt dosyası tek seferde yazılır ----------

def test_forgetting_the_latest_day_never_leaves_a_half_written_record(tmp_path, monkeypatch):
    """Kayıt (`.json`) geçici dosyaya yazılıp yerine konur: yazma yarıda kalırsa eski kayıt olduğu gibi durur.
    Doğrudan yazılırken başka bir iş parçacığı yarım dosyayı okuyabiliyordu."""
    base = adjusted_history(8, start="2026-01-02", end="2026-12-04")
    loader.load_prices("AAA", "2026-01-02", "2026-12-08", source=Source(base), cache_dir=str(tmp_path),
                       now=datetime(2026, 12, 9, 1, 0, tzinfo=UTC))
    meta = tmp_path / "AAA.json"
    before = meta.read_bytes()
    assert json.loads(before)["end"] == "2026-12-08"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "replace", lambda source, target: (_ for _ in ()).throw(OSError("disk dolu")))
        with pytest.raises(OSError, match="disk dolu"):
            loader.forget_latest_day("AAA", cache_dir=str(tmp_path))
    assert meta.read_bytes() == before and not list(tmp_path.glob("*.tmp"))
    assert loader.forget_latest_day("AAA", cache_dir=str(tmp_path)) is True
    assert json.loads(meta.read_bytes()) == json.loads(before) | {"end": "2026-12-04"}


# ---------- 7. Hesap sırayla, Yahoo beklemesi birlikte ----------

class Busy:
    """Aynı anda kaç iş parçacığının hesap yaptığını sayar."""

    def __init__(self):
        self.guard, self.now, self.most = threading.Lock(), 0, 0

    def work(self) -> None:
        with self.guard:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(0.01)
        with self.guard:
            self.now -= 1


def yahoo_table(frame: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Yahoo'nun `auto_adjust=False` cevabı biçiminde tablo."""
    part = frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]
    return pd.DataFrame({"Open": part["open"], "High": part["high"], "Low": part["low"], "Close": part["close"],
                         "Adj Close": part["close"], "Volume": part["volume"]})


def test_threads_wait_for_yahoo_together_but_compute_one_at_a_time(monkeypatch):
    workers = 4
    together = threading.Barrier(workers, timeout=10)  # dördü de aynı anda Yahoo'yu bekliyor olmalı
    turn, busy, errors = threading.Lock(), Busy(), []

    def answer(ticker, **options):
        together.wait()
        return pd.DataFrame({"Close": [1.0]})

    monkeypatch.setattr(yahoo_errors, "_download", answer)

    def one(number: int) -> None:
        try:
            with in_turn(turn):
                busy.work()
                yahoo_errors.download(f"S{number}", start="2026-12-01", end="2026-12-02")
                busy.work()
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=one, args=(number,)) for number in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert errors == []  # sıra Yahoo beklenirken bırakılmasaydı öbür iş parçacıkları Yahoo'ya hiç varamazdı
    assert busy.most == 1 and not turn.locked()


def test_turn_is_held_again_after_a_failed_yahoo_request(monkeypatch):
    turn = threading.Lock()

    def fail(ticker, **options):
        assert not turn.locked()  # beklerken sıra başkasında olabilir
        raise yahoo_errors.SourceError("network")

    monkeypatch.setattr(yahoo_errors, "_download", fail)
    with in_turn(turn):
        with pytest.raises(yahoo_errors.SourceError):
            yahoo_errors.download("AAA", start="2026-12-01", end="2026-12-02")
        assert turn.locked()
    assert not turn.locked()


def test_split_history_request_does_not_hold_the_turn(monkeypatch):
    """Geçmişte biten istekte bölünme geçmişi ayrı bir Yahoo isteğidir (`loader._fetch_yfinance`): o da sıra
    bırakılarak beklenir, yoksa cevap gelene kadar öbür işçiler hesap yapamazdı."""
    import yfinance

    frame = adjusted_history(1, start="2026-06-01")
    turn, held = threading.Lock(), []

    class Ticker:
        def __init__(self, ticker):
            self.ticker = ticker

        @property
        def splits(self):
            held.append(turn.locked())
            return pd.Series(dtype=float)

    monkeypatch.setattr(yfinance, "Ticker", Ticker)
    monkeypatch.setattr(yahoo_errors, "_download",
                        lambda ticker, start=None, end=None, **options: yahoo_table(frame, start, end))
    with in_turn(turn):
        table = real_fetch("AAA", "2026-06-01", "2026-07-01")
        assert turn.locked()
    assert held == [False] and len(table) > 15


def test_refresh_job_waits_for_yahoo_together_and_processes_one_symbol_at_a_time(tmp_path, monkeypatch):
    frame = adjusted_history(1, start="2026-06-01")
    # Testlerde kapalı olan gerçek indirme yolu (`loader._fetch_yfinance`), Yahoo'nun cevabı sahte:
    monkeypatch.setattr(loader, "_fetch_yfinance", lambda ticker, start, end: loader.from_yahoo(
        yahoo_errors.download(ticker, start=start, end=end, auto_adjust=False, actions=True)))
    monkeypatch.setattr(yahoo_errors, "_download",
                        lambda ticker, start=None, end=None, **options: yahoo_table(frame, start, end))
    client = TestClient(create_app(store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")
    symbols = ["THYAO.IS", "ASELS.IS", "GARAN.IS"]
    for symbol in symbols:
        assert client.get("/api/candles", params={"symbol": symbol, "timeframe": "1d"}).status_code == 200
    together = threading.Barrier(len(symbols), timeout=10)
    asked: list[str] = []

    def answer(ticker, start=None, end=None, **options):
        asked.append(ticker)
        together.wait()
        return yahoo_table(frame, start, end)

    busy, real = Busy(), store.write_prices
    monkeypatch.setattr(yahoo_errors, "_download", answer)
    monkeypatch.setattr(store, "write_prices", lambda *args, **kwargs: (busy.work(), real(*args, **kwargs))[1])
    assert client.post("/api/veri-guncelleme").json()["is"]["toplam"] == len(symbols)
    done = wait_until_done(client)
    assert done["is"]["hatalar"] == {} and sorted(asked) == sorted(symbols)
    assert busy.most == 1  # dosyalar (ve önceki hesap) sembol sembol


# ---------- Baştan sona: depodaki dosyalar eski yolla aynı ----------

def run_store_updates(root: Path, monkeypatch, old_way: bool) -> list[dict]:
    """Gerçek kaynak yolu (paket + sahte Yahoo) ile dört güncelleme; her adımdan sonra bütün dosyalar."""
    monkeypatch.setenv("VELA_DEPO_DIR", str(root / "depo"))
    monkeypatch.setenv("VELA_CACHE_DIR", str(root / "onbellek"))
    if old_way:
        monkeypatch.setattr(loader, "_save_cache_csv", lambda path, merged: merged.to_csv(path))
        monkeypatch.setattr(loader, "_parse_cache_csv", reference_read_cache_csv)
        monkeypatch.setattr(store, "resample_prices", reference_resample_prices)
        monkeypatch.setattr(pack_sync, "pack_first", reference_pack_first)
    base = {"AAA": adjusted_history(11), "BBB": adjusted_history(12, start="2012-03-01")}
    pack.write(pack_sync.default_dir(), base, pd.Timestamp(PACK_DAY))
    served: dict[str, pd.DataFrame] = {}
    monkeypatch.setattr(loader, "_fetch_yfinance", lambda ticker, start, end: Source(served[ticker])(ticker, start, end))
    day2 = {s: extended(f, "2026-12-09", seed=1) for s, f in base.items()}
    changed = {s: f.copy() for s, f in day2.items()}
    for frame in changed.values():
        frame.iloc[-1, frame.columns.get_loc("close")] *= 1.004
    snapshots = []
    for data, end in [(base, "2026-12-09"), (day2, "2026-12-10"), (day2, "2026-12-10"), (changed, "2026-12-10")]:
        served.clear()
        served.update(data)
        for symbol in base:
            loader.forget_latest_day(symbol)
        result = store.update_store(list(base), DEFAULT_START, end)
        assert result["hatalar"] == {}
        files: dict[str, object] = {}
        for path in sorted((root / "onbellek").iterdir()):
            if path.suffix == ".json":
                files[path.name] = {k: v for k, v in json.loads(path.read_text()).items() if k != "fetched"}
            else:
                files[path.name] = path.read_bytes()
        for timeframe in ("1d", "1w", "1mo"):
            for symbol in base:
                table = pd.read_parquet(store.store_path(symbol, timeframe))
                files[f"{timeframe}/{symbol}"] = (table, dict(table.attrs))
        snapshots.append(files)
    return snapshots


def test_refresh_leaves_the_same_files_as_the_old_path(tmp_path, monkeypatch):
    new = run_store_updates(tmp_path / "yeni", monkeypatch, old_way=False)
    old = run_store_updates(tmp_path / "eski", monkeypatch, old_way=True)
    for step, (files_new, files_old) in enumerate(zip(new, old, strict=True)):
        assert list(files_new) == list(files_old)
        for name, value in files_old.items():
            if isinstance(value, tuple):
                pd.testing.assert_frame_equal(files_new[name][0], value[0], check_exact=True)
                assert files_new[name][1] == value[1], (step, name)
            else:
                assert files_new[name] == value, (step, name)
    assert len(new[1]["1d/AAA"][0]) == len(new[0]["1d/AAA"][0]) + 1  # ikinci adımda yeni gün geldi
    assert not new[3]["1d/AAA"][0].equals(new[2]["1d/AAA"][0])  # son adımda son günün kapanışı değişti


def test_refresh_of_a_symbol_reads_few_pack_files_and_formats_few_rows(tmp_path, monkeypatch):
    """Bir sembolün güncellenmesinde yapılan iş: paketin 27 yıl dosyasından biri ve düzeltme dosyası okunur, önbelleğe
    birkaç satır biçimlenir (önce: 28 dosya, 7.000 satır)."""
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "depo"))
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))
    base = adjusted_history(11)
    pack.write(pack_sync.default_dir(), {"AAA": base}, pd.Timestamp(PACK_DAY))
    served = {"AAA": base}
    monkeypatch.setattr(loader, "_fetch_yfinance", lambda ticker, start, end: Source(served[ticker])(ticker, start, end))
    assert store.update_store(["AAA"], DEFAULT_START, "2026-12-09")["hatalar"] == {}
    served["AAA"] = extended(base, "2026-12-09", seed=1)
    with pack_sync._MEMO_LOCK:
        pack_sync._MEMO.clear()  # 1.200 sembollük güncellemede bellekteki 64 sembol yetmez: her sembol diskten okunur
    names, rows = read_file_names(monkeypatch), formatted_rows(monkeypatch)
    loader.forget_latest_day("AAA")
    assert store.update_store(["AAA"], DEFAULT_START, "2026-12-10")["hatalar"] == {}
    assert sorted(names) == ["duzeltme.parquet", "fiyat-2026.parquet"]
    assert sum(rows) <= 8, rows
    assert store.read_prices("AAA").index[-1] == pd.Timestamp("2026-12-09")
