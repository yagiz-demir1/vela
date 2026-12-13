"""G-058 kabul testi: döviz çevirimi (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
Bütün veri sahte kaynaktan gelir (internet yok).
"""

import numpy as np
import pandas as pd
import pytest

import vela.data.fx as fx

from vela.ui.logic import run_selected  # noqa: E402

DAYS = pd.bdate_range("2024-01-01", periods=60, name="date")
START, END = "2024-01-01", "2024-04-01"


def ohlcv(close, index=DAYS, open_=None):
    close = pd.Series(close, index=index, dtype=float)
    opens = close if open_ is None else pd.Series(open_, index=index, dtype=float)
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close), "low": np.minimum(opens, close),
                         "close": close, "volume": 1000.0}, index=index)


def make_source(data):
    calls = []

    def source(ticker, start, end):
        calls.append(ticker)
        if ticker not in data:
            raise AssertionError(f"Beklenmeyen indirme: {ticker}")
        frame = data[ticker]
        return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]

    source.calls = calls
    return source


USDTRY = np.linspace(10.0, 20.0, len(DAYS))
EURUSD = np.linspace(1.10, 1.00, len(DAYS))


def test_fx_tickers():
    assert fx.FX_TICKERS == {"TRY": "TRY=X", "EUR": "EURUSD=X"}


def test_usd_per_unit_for_each_currency(tmp_path):
    source = make_source({"TRY=X": ohlcv(USDTRY), "EURUSD=X": ohlcv(EURUSD)})
    usd = fx.usd_per_unit("USD", DAYS, START, END, source=source, cache_dir=tmp_path)
    assert (usd == 1.0).all() and usd.index.equals(DAYS)
    tr = fx.usd_per_unit("TRY", DAYS, START, END, source=source, cache_dir=tmp_path)
    np.testing.assert_allclose(tr.to_numpy(), 1 / USDTRY, rtol=1e-12)
    eur = fx.usd_per_unit("EUR", DAYS, START, END, source=source, cache_dir=tmp_path)
    np.testing.assert_allclose(eur.to_numpy(), EURUSD, rtol=1e-12)
    assert "TRY=X" in source.calls and "EURUSD=X" in source.calls


def test_example_from_task(tmp_path):
    days = DAYS[:2]
    source = make_source({"TRY=X": ohlcv([10.0, 20.0], index=days)})
    result = fx.to_usd(pd.Series([100.0, 100.0], index=days), "TRY", START, END, source=source, cache_dir=tmp_path)
    np.testing.assert_allclose(result.to_numpy(), [10.0, 5.0], rtol=1e-12)


def test_missing_fx_day_uses_previous_value(tmp_path):
    holiday = DAYS[10]
    source = make_source({"TRY=X": ohlcv(USDTRY).drop(holiday)})
    tr = fx.usd_per_unit("TRY", DAYS, START, END, source=source, cache_dir=tmp_path)
    assert not tr.isna().any()
    assert tr.loc[holiday] == pytest.approx(1 / USDTRY[9], rel=1e-12)


def test_future_fx_value_does_not_change_today(tmp_path):
    changed = USDTRY.copy()
    changed[40:] *= 3.0
    base = fx.usd_per_unit("TRY", DAYS, START, END, source=make_source({"TRY=X": ohlcv(USDTRY)}),
                           cache_dir=tmp_path / "a")
    other = fx.usd_per_unit("TRY", DAYS, START, END, source=make_source({"TRY=X": ohlcv(changed)}),
                            cache_dir=tmp_path / "b")
    pd.testing.assert_series_equal(base.iloc[:40], other.iloc[:40], check_exact=True, check_freq=False)


def test_missing_fx_at_start_or_unknown_currency_raises(tmp_path):
    late = ohlcv(USDTRY).iloc[5:]  # kur 6. günden başlıyor
    with pytest.raises(ValueError):
        fx.usd_per_unit("TRY", DAYS, START, END, source=make_source({"TRY=X": late}), cache_dir=tmp_path)
    with pytest.raises(ValueError):
        fx.usd_per_unit("JPY", DAYS, START, END, source=make_source({}), cache_dir=tmp_path / "b")


def test_run_selected_in_usd_turns_flat_tl_price_into_minus_50_percent(tmp_path):
    source = make_source({"DENEME.IS": ohlcv(np.full(len(DAYS), 100.0)), "TRY=X": ohlcv(USDTRY)})
    result = run_selected("DENEME.IS", "macd", START, END, 0.0, source=source, cache_dir=str(tmp_path),
                          base_currency="USD")
    assert result["base_currency"] == "USD"
    assert result["cash_currency"] == "USD"
    assert result["bench_equity"].iloc[-1] / result["bench_equity"].iloc[0] == pytest.approx(0.5, rel=1e-9)
    assert result["metrics"]["Al-tut Toplam Getiri"] == pytest.approx(-0.5, rel=1e-6)


def test_run_selected_positions_come_from_local_prices(tmp_path):
    rng = np.random.default_rng(58)
    local = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, len(DAYS))))
    data = {"DENEME.IS": ohlcv(local), "TRY=X": ohlcv(USDTRY)}
    in_usd = run_selected("DENEME.IS", "macd", START, END, 0.0, source=make_source(data),
                          cache_dir=str(tmp_path / "a"), base_currency="USD")
    in_tl = run_selected("DENEME.IS", "macd", START, END, 0.0, source=make_source(data),
                         cache_dir=str(tmp_path / "b"))
    pd.testing.assert_series_equal(in_usd["positions"], in_tl["positions"], check_exact=True)
    assert not in_usd["bench_equity"].equals(in_tl["bench_equity"])


def test_run_selected_next_open_converts_open_too(tmp_path):
    source = make_source({"DENEME.IS": ohlcv(np.full(len(DAYS), 100.0)), "TRY=X": ohlcv(USDTRY)})
    result = run_selected("DENEME.IS", "macd", START, END, 0.0, source=source, cache_dir=str(tmp_path),
                          base_currency="USD", execution="next_open")
    # Açılış ve kapanış aynı günün kuruyla çevrilince gün içi getiri 0, gece getirisi kur değişimi:
    # al-tut 1. günün açılışında alınır → sonuç kur(1) / kur(son).
    assert result["bench_equity"].iloc[-1] == pytest.approx(USDTRY[1] / USDTRY[-1], rel=1e-9)


def test_usd_asset_is_bit_identical_in_usd_base(tmp_path):
    rng = np.random.default_rng(580)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(DAYS))))
    data = {"DENEME": ohlcv(close)}
    in_usd = run_selected("DENEME", "macd", START, END, 5.0, source=make_source(data),
                          cache_dir=str(tmp_path / "a"), base_currency="USD")
    local = run_selected("DENEME", "macd", START, END, 5.0, source=make_source(data), cache_dir=str(tmp_path / "b"))
    pd.testing.assert_series_equal(in_usd["strat_equity"], local["strat_equity"], check_exact=True)
    pd.testing.assert_series_equal(in_usd["bench_equity"], local["bench_equity"], check_exact=True)
