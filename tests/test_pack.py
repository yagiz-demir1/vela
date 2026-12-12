"""Veri paketi (G-620): ham fiyatlı yıl dosyaları, düzeltme çarpanı adımları ve içerik listesi (`vela.data.pack`)."""

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from vela.data import pack

TODAY = pd.Timestamp("2026-12-08")


def adjusted(start, end, close=100.0, dividend_day=None, dividend_factor=1.0, raw=True):
    """Düzeltilmiş tablo: ham kapanış artan; `dividend_day`'den önceki günler `dividend_factor` ile düzeltilmiş."""
    index = pd.bdate_range(start, end)
    raw_close = np.array([close + 0.25 * i for i in range(len(index))])
    factor = np.ones(len(index))
    if dividend_day is not None:
        factor[index < pd.Timestamp(dividend_day)] = dividend_factor
    adj = raw_close * factor
    df = pd.DataFrame({"open": (raw_close - 0.5) * factor, "high": (raw_close + 1) * factor,
                       "low": (raw_close - 1) * factor, "close": adj,
                       "volume": [1000.0 + i for i in range(len(index))]}, index=index)
    if raw:
        df["raw_close"] = raw_close
    return df


def test_round_trip_gives_adjusted_prices_back_within_tolerance(tmp_path):
    df = adjusted("2024-06-01", "2026-12-08", dividend_day="2025-03-03", dividend_factor=0.97)
    pack.write(tmp_path, {"AAA": df}, TODAY)
    back = pack.read_symbol(tmp_path, "AAA")
    assert list(back.index) == list(df.index)
    for col in ["open", "high", "low", "close"]:
        np.testing.assert_allclose(back[col], df[col], rtol=2e-5)
    np.testing.assert_allclose(back["raw_close"], df["raw_close"], rtol=1e-6)
    np.testing.assert_allclose(back["volume"], df["volume"])


def test_year_files_hold_raw_prices_and_factor_file_holds_steps(tmp_path):
    df = adjusted("2024-06-01", "2026-12-08", dividend_day="2025-03-03", dividend_factor=0.97)
    manifest, written = pack.write(tmp_path, {"AAA": df}, TODAY)
    assert sorted(written) == ["duzeltme.parquet", "fiyat-2024.parquet", "fiyat-2025.parquet", "fiyat-2026.parquet"]
    y2024 = pd.read_parquet(tmp_path / "fiyat-2024.parquet")
    assert y2024["close"].iloc[0] == pytest.approx(100.0)  # ham fiyat, çarpansız
    steps = pd.read_parquet(tmp_path / pack.FACTORS_FILE)
    assert list(steps["date"]) == [pd.Timestamp("2024-06-03"), pd.Timestamp("2025-03-03")]
    assert list(steps["factor"]) == pytest.approx([0.97, 1.0])


def test_new_dividend_changes_only_the_current_year_and_factor_files(tmp_path):
    first = adjusted("2024-06-01", "2026-12-07")
    pack.write(tmp_path, {"AAA": first}, pd.Timestamp("2026-12-07"))
    second = adjusted("2024-06-01", "2026-12-08", dividend_day="2026-12-08", dividend_factor=0.98)
    manifest, written = pack.write(tmp_path, {"AAA": second}, TODAY)
    assert sorted(written) == ["duzeltme.parquet", "fiyat-2026.parquet"]
    assert manifest["date"] == "2026-12-08"
    np.testing.assert_allclose(pack.read_symbol(tmp_path, "AAA")["close"], second["close"], rtol=2e-5)


def test_unchanged_prices_write_nothing(tmp_path):
    df = adjusted("2025-01-01", "2026-12-08")
    first, _ = pack.write(tmp_path, {"AAA": df}, TODAY)
    second, written = pack.write(tmp_path, {"AAA": df}, TODAY)
    assert written == []
    assert second["files"] == first["files"]


def test_unchanged_files_need_not_exist_locally(tmp_path):
    """Gece iş akışında klasörde sadece önceki içerik listesi vardır; değişmeyen dosya yazılmaz, kaydı kalır."""
    df = adjusted("2025-01-01", "2026-12-07")
    first, _ = pack.write(tmp_path, {"AAA": df}, pd.Timestamp("2026-12-07"))
    for name in first["files"]:
        (tmp_path / name).unlink()
    manifest, written = pack.write(tmp_path, {"AAA": adjusted("2025-01-01", "2026-12-08")}, TODAY)
    assert written == ["fiyat-2026.parquet"]
    assert manifest["files"]["fiyat-2025.parquet"] == first["files"]["fiyat-2025.parquet"]


def test_manifest_lists_sha256_size_and_rows_of_each_file(tmp_path):
    df = adjusted("2025-06-01", "2026-12-08")
    manifest, _ = pack.write(tmp_path, {"AAA": df, "BBB": adjusted("2026-01-01", "2026-12-08", 50)}, TODAY)
    stored = json.loads((tmp_path / pack.MANIFEST).read_text(encoding="utf-8"))
    assert stored == manifest
    assert manifest["version"] == pack.VERSION and manifest["symbols"] == 2
    for name, entry in manifest["files"].items():
        data = (tmp_path / name).read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["bytes"] == len(data)
    assert manifest["files"]["fiyat-2026.parquet"]["rows"] == 2 * len(pd.bdate_range("2026-01-01", "2026-12-08"))


def test_symbol_without_raw_close_is_stored_with_factor_one(tmp_path):
    df = adjusted("2026-01-01", "2026-12-08", raw=False)
    pack.write(tmp_path, {"AAA": df}, TODAY)
    back = pack.read_symbol(tmp_path, "AAA")
    np.testing.assert_allclose(back["close"], df["close"], rtol=1e-6)
    np.testing.assert_allclose(back["raw_close"], df["close"], rtol=1e-6)
    assert list(pd.read_parquet(tmp_path / pack.FACTORS_FILE)["factor"]) == [1.0]


def test_rounding_noise_below_tolerance_is_one_step():
    factor = pd.Series([0.9, 0.9 * (1 + 3e-6), 0.9 * (1 - 4e-6), 0.95], index=pd.bdate_range("2026-01-01", periods=4))
    steps = pack.factor_steps(factor)
    assert list(steps.index) == [factor.index[0], factor.index[3]]


def test_unknown_symbol_reads_empty(tmp_path):
    pack.write(tmp_path, {"AAA": adjusted("2026-01-01", "2026-12-08")}, TODAY)
    assert pack.read_symbol(tmp_path, "ZZZ").empty


def yahoo_table(index, raw, factor):
    """Yahoo'nun `auto_adjust=False` tablosu gibi: Adj Close 6 basamağa yuvarlanmış (kaynaktaki gürültü)."""
    return pd.DataFrame({"Open": raw - 0.37, "High": raw + 1.13, "Low": raw - 1.21, "Close": raw,
                         "Adj Close": np.round(raw * factor, 6), "Volume": 5000.0, "Stock Splits": 0.0}, index=index)


def test_closed_years_stay_byte_identical_after_a_dividend_with_rounded_source(tmp_path):
    """Gerçek akış (`loader.from_yahoo`): temettü bütün geçmişin Adj Close'unu değiştirir; eski yıllar değişmemeli."""
    from vela.data.loader import from_yahoo

    rng = np.random.default_rng(7)
    index = pd.bdate_range("2023-01-02", "2026-12-08")
    raw = np.round(50 + np.cumsum(rng.normal(0, 0.8, len(index))).clip(-40, None), 2)
    before = np.where(index < pd.Timestamp("2025-05-05"), 0.961, 1.0)
    first = from_yahoo(yahoo_table(index[:-1], raw[:-1], before[:-1]))
    manifest, _ = pack.write(tmp_path, {"AAA": first}, pd.Timestamp("2026-12-07"))
    after = before * np.where(index < pd.Timestamp("2026-12-08"), 0.9873, 1.0)
    second = from_yahoo(yahoo_table(index, raw, after))
    _, written = pack.write(tmp_path, {"AAA": second}, TODAY)
    assert sorted(written) == ["duzeltme.parquet", "fiyat-2026.parquet"]
    back = pack.read_symbol(tmp_path, "AAA")
    np.testing.assert_allclose(back["close"], second["close"], rtol=2e-5)
    np.testing.assert_allclose(back["open"], second["open"], rtol=2e-5)
