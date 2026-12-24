"""Yarım inen veri paketi ve yarım yazılmış önbellek fiyat geçmişini bozmaz (G-1390, G-1391, G-1392)."""

import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from vela.data import loader, pack, pack_sync

SPLIT = pd.Timestamp("2024-11-20")
NOW = datetime(2024, 11, 22, 1)


def prices(last, split=False):
    days = pd.bdate_range("2021-01-01", last)
    raw = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.005, len(days)))), days)
    close = raw.copy()
    if split:  # 2'ye 1: ham fiyat o gün yarıya iner, düzeltilmiş fiyatın geçmişi yarıya çekilir
        raw[raw.index >= SPLIT] /= 2
        close = raw.where(raw.index >= SPLIT, raw / 2)
    return pd.DataFrame({"open": close, "high": close * 1.001, "low": close * 0.999, "close": close, "volume": 1e6,
                         "raw_close": raw})


class Release:
    """Sahte sürüm: `down` içindeki dosyalar ağ hatası verir."""

    def __init__(self, root):
        self.root, self.down, self.calls = root, set(), []

    def publish(self, table):
        pack.write(self.root, {"AAPL": table}, table.index[-1])

    def __call__(self, url, secret, accept):
        self.calls.append(url)
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": p.name, "url": p.name} for p in self.root.iterdir()]}).encode()
        if url in self.down:
            raise OSError("HTTP 502")
        return (self.root / url).read_bytes()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """(sürüm, yahoo'nun tablosunu değiştiren işlev, eşitleme, yükleme)"""
    release, source = Release(tmp_path / "surum"), {}
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda *a, **k: None)
    monkeypatch.setattr(pack_sync, "FILE_RETRY_WAITS", (0.0, 0.0), raising=False)
    monkeypatch.setattr(loader, "_fetch_yfinance",
                        lambda t, s, e: source["table"][(source["table"].index >= s) & (source["table"].index < e)].copy())

    def sync(now=NOW):
        return pack_sync.sync(get=release, secret="anahtar", now=now)

    def load(end, hour=8):
        moment = (pd.Timestamp(end) + pd.Timedelta(hours=hour)).to_pydatetime().replace(tzinfo=UTC)
        return loader.load_prices("AAPL", "2021-01-01", end, now=moment)

    return release, lambda table: source.update(table=table), sync, load


def same(df, table):
    expected = table[table.index <= df.index[-1]]
    assert df.index.equals(expected.index)
    np.testing.assert_allclose(df["close"], expected["close"], rtol=3e-5)


# --- G-1390: paket bütün olarak geçerli olur ---


def test_missing_year_leaves_no_hole_and_is_asked_again_within_two_hours(world):
    release, yahoo, sync, load = world
    full = prices("2024-11-22")
    yahoo(full)
    release.publish(full[:-1])
    release.down = {"fiyat-2022.parquet"}
    assert "502" in sync()["error"]
    assert pack_sync.stored("AAPL").empty  # yarım paket okunmaz
    same(load("2024-11-22"), full)
    release.down, release.calls = set(), []
    state = sync(NOW + timedelta(hours=2))
    assert state["error"] == "" and state["date"] == "2024-11-21"
    assert [name for name in release.calls if name.endswith("parquet")] == ["fiyat-2022.parquet"]  # inenler beklemişti
    same(pack_sync.stored("AAPL"), full)
    assert not list(pack_sync.default_dir().glob("*" + pack_sync.STAGED))


@pytest.mark.parametrize("missing", ["duzeltme.parquet", "fiyat-2024.parquet"])
def test_split_day_with_one_missing_file_keeps_the_old_pack_whole(world, missing):
    release, yahoo, sync, load = world
    old, new = prices("2024-11-19"), prices("2024-11-22", split=True)
    yahoo(old)
    release.publish(old)
    assert sync(NOW - timedelta(days=2))["error"] == ""
    load("2024-11-20")
    yahoo(new)
    release.publish(new[:-1])
    release.down = {missing}
    state = sync()
    assert state["error"] and state["date"] == "2024-11-19"  # görünen tarih eldeki paketin tarihi
    same(pack_sync.stored("AAPL"), old)
    df = load("2024-11-22")
    same(df, new)
    assert df["close"].pct_change().min() > -0.05


def test_network_error_of_one_file_is_retried_in_the_same_sync(world):
    release, yahoo, sync, _ = world
    release.publish(prices("2024-11-21"))
    release.down = {"fiyat-2022.parquet"}
    original = release.__call__

    def flaky(url, secret, accept):
        try:
            return original(url, secret, accept)
        except OSError:
            release.down = set()
            raise

    assert pack_sync.sync(get=flaky, secret="anahtar", now=NOW)["error"] == ""


def test_interrupted_swap_is_not_read_and_is_completed_later(world, monkeypatch):
    release, yahoo, sync, _ = world
    release.publish(prices("2024-11-19"))
    sync(NOW - timedelta(days=2))
    release.publish(prices("2024-11-21", split=True))
    real, done = pack_sync.replace_patiently, []

    def second_fails(temp, path):
        done.append(path)
        if len(done) == 2:
            raise PermissionError("dosya kullanımda")
        real(temp, path)

    monkeypatch.setattr(pack_sync, "replace_patiently", second_fails)
    assert sync()["error"]
    assert pack_sync.stored("AAPL").empty  # yarısı yeni, yarısı eski dosya
    monkeypatch.setattr(pack_sync, "replace_patiently", real)
    release.calls = []
    assert sync(NOW + timedelta(hours=2))["error"] == ""
    assert not [name for name in release.calls if name.endswith("parquet")]
    same(pack_sync.stored("AAPL"), prices("2024-11-21", split=True))


def test_pack_left_mixed_by_an_older_version_is_repaired_without_waiting(world):
    """Eski sürüm inmeyen dosyanın yerine eskisini bırakıp 12 saat bekliyordu."""
    release, yahoo, sync, _ = world
    folder = pack_sync.default_dir()
    pack.write(folder, {"AAPL": prices("2024-11-19")}, pd.Timestamp("2024-11-19"))
    stale = (folder / pack.FACTORS_FILE).read_bytes()
    new = prices("2024-11-21", split=True)
    pack.write(folder, {"AAPL": new}, pd.Timestamp("2024-11-21"))
    (folder / pack.FACTORS_FILE).write_bytes(stale)  # listede yeni kayıt, diskte eski dosya
    (folder / pack_sync.STATE_FILE).write_text(json.dumps({"checked": NOW.isoformat(), "date": "2024-11-21"}))
    release.publish(new)
    assert sync(NOW + timedelta(hours=1))["error"] == ""
    assert [name for name in release.calls if name.endswith("parquet")] == ["duzeltme.parquet"]
    same(pack_sync.stored("AAPL"), new)


# --- G-1391: eski yarım paketin önbellekte bıraktığı iz bir kez onarılır ---


def poison(table, broken):
    """Eski sürümün yazdığı gibi bir önbellek: bozuk tablo, karşılaştırma işareti yok."""
    good, loader._fetch_yfinance = loader._fetch_yfinance, lambda t, s, e: broken[(broken.index >= s) & (broken.index < e)]
    try:
        loader.load_prices("AAPL", "2021-01-01", "2024-11-22", now=datetime(2024, 11, 22, 8, tzinfo=UTC))
    finally:
        loader._fetch_yfinance = good


def hole(table):
    return table[table.index.year != 2022]


def fake_split(table):
    out = table.copy()
    out.loc[out.index < SPLIT, ["open", "high", "low", "close"]] *= 2
    return out


@pytest.mark.parametrize("damage", [hole, fake_split])
def test_cache_damaged_by_an_older_version_heals_once(world, damage, monkeypatch):
    release, yahoo, sync, load = world
    full = prices("2024-11-22", split=True)
    yahoo(full)
    poison(full, damage(full[:-1]))
    release.publish(full[:-1])
    sync()
    same(load("2024-11-23"), full)
    calls = []
    real = loader._fetch_yfinance
    monkeypatch.setattr(loader, "_fetch_yfinance", lambda *a: calls.append(a) or real(*a))
    monkeypatch.setattr(loader, "_differs_from_pack", lambda *a: pytest.fail("ikinci kez karşılaştırıldı"))
    same(load("2024-11-23", hour=9), full)
    assert calls == []


def test_dividend_after_the_pack_is_not_damage(world):
    release, yahoo, sync, load = world
    full = prices("2024-11-22")
    dividend = full.copy()
    dividend.loc[dividend.index < "2024-11-22", ["open", "high", "low", "close"]] *= 0.99
    yahoo(dividend)
    release.publish(full[:-1])
    sync()
    df = load("2024-11-23")
    np.testing.assert_allclose(df["close"], dividend["close"], rtol=3e-5)
    assert loader._differs_from_pack("AAPL", df) is False


def test_cache_is_not_compared_before_the_pack_is_verified(world):
    _, yahoo, _, _ = world
    full = prices("2024-11-22")
    pack.write(pack_sync.default_dir(), {"AAPL": full}, pd.Timestamp("2024-11-22"))
    assert loader._differs_from_pack("AAPL", hole(full)) is None


def test_damaged_cache_stays_readable_while_the_source_is_down(world, monkeypatch):
    release, yahoo, sync, load = world
    full = prices("2024-11-22")
    yahoo(full)
    load("2024-11-23")
    release.publish(full[full.index <= "2024-11-20"].assign(close=lambda d: d["close"].where(d.index.year != 2023, d["close"] * 2)))
    sync()

    def down(*args):
        raise OSError("Yahoo kapalı")

    monkeypatch.setattr(loader, "_fetch_yfinance", down)
    assert load("2024-11-23").index[-1] == full.index[-1]  # paket geride: eldeki son günler silinmez


# --- G-1392: yarım yazılmış önbellek dosyası ---


@pytest.fixture
def cached(tmp_path):
    full = prices("2024-11-26")
    folder = tmp_path / "fiyat"

    def load(day, source=lambda t, s, e: full[(full.index >= s) & (full.index < e)].copy()):
        return loader.load_prices("AAPL", "2021-01-01", f"2024-11-{day}", source=source, cache_dir=str(folder),
                                  now=datetime(2024, 11, day, 9, tzinfo=UTC))

    load(22)
    return folder / "AAPL.csv", full, load


@pytest.mark.parametrize("extra", [0, 1, 4, 7, 10, 11, 25])
def test_half_written_cache_is_downloaded_again(cached, extra):
    """Dosya son satırın `extra` baytında kesilmiş: başında, tarihin ortasında, tarihten sonra, fiyatın ortasında."""
    path, full, load = cached
    data = path.read_bytes()
    row = data.rfind(b"\n", 0, len(data) - 1) + 1
    path.write_bytes(data[:row + extra])
    loader._forget_cache_csv(path)
    assert loader.forget_latest_day("AAPL", str(path.parent)) is True  # "Şimdi güncelle"
    same(load(23), full[full.index < "2024-11-23"])
    same(load(26), full[full.index < "2024-11-26"])


def test_unreadable_cache_with_a_closed_source_says_so(cached):
    path, _, load = cached
    path.write_bytes(path.read_bytes()[:-60])
    loader._forget_cache_csv(path)

    def down(*args):
        raise OSError("Yahoo kapalı")

    with pytest.raises(OSError, match="Yahoo kapalı"):
        load(23, down)


@pytest.mark.parametrize("whole", [False, True])
def test_failed_write_leaves_the_old_cache_file(cached, monkeypatch, whole):
    """Yazma yarıda kalırsa (kapanma, dolu disk) eski dosya bayt bayt durur; hem son satır hem bütün dosya yazımında."""
    path, full, _ = cached
    before = path.read_bytes()
    table = loader._read_cache_csv(path)
    table = table * 2 if whole else pd.concat([table, table.iloc[[-1]].set_axis([pd.Timestamp("2024-11-25")])])

    def crash(temp, target):
        raise OSError("disk dolu")

    monkeypatch.setattr("vela.data.atomic.replace_patiently", crash)
    with pytest.raises(OSError):
        loader._save_cache_csv(path, table)
    assert path.read_bytes() == before and [p.name for p in path.parent.glob("*.tmp")] == []
