"""G-601 (12.12, Yağız): Topluluk taramaları 2. parça.

Boğa mum formasyonları (Kıvanç'ın Matriks formülleri), MOST, Ekosistem puanı, endekse göre getiri farkı ve Özkan Filiz
taramaları. Geleceğe bakmama testi (test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.indicators import registry, relative
from vela.indicators.formula import evaluate
from vela.indicators.moving_averages import ema
from vela.indicators.topluluk import _volume_growth
from vela.scan import presets
from vela.web.app import create_app


def _candles(rows, lead=6):
    """rows: [(açılış, yüksek, düşük, kapanış)]; başa nötr mumlar eklenir (formüller 4 mum geriye bakar)."""
    rows = [(50.0, 51.0, 49.0, 50.0)] * lead + list(rows)
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"],
                         index=pd.bdate_range("2024-01-01", periods=len(rows)))
    frame["volume"] = 1000.0
    return frame


def _last(frame, column):
    return registry.compute("boga_mum", frame)[column].iloc[-1]


# --- mum formasyonları: her biri elle kurulmuş örnekte 1, bir mum değişince 0 -----------------------------------

PATTERNS = {
    # büyük kırmızı, aşağı boşluklu küçük gövde, büyük yeşil
    "sabah_yildizi": [(110, 110.5, 99.5, 100), (95, 96, 93, 95.5), (96, 107, 96, 106)],
    # tepe = kapanış, alt fitil gövdenin ≥ 2 katı, önceki iki dibin altında açılış
    "cekic": [(100, 101, 99, 100), (100, 101, 99, 100), (95, 97, 90, 97)],
    # büyük kırmızının içinde küçük yeşil
    "harami": [(110, 111, 99, 100), (102, 105, 101, 104)],
    # büyük kırmızının içinde doji
    "harami_doji": [(110, 111, 99, 100), (104, 105, 103, 104)],
    # düşen kapanışlardan sonra kırmızının üstüne kapanan yeşil
    "beyaz_asker": [(106, 107, 104, 105), (105, 106, 103, 104), (104, 105, 102, 103), (104, 104.5, 101, 102),
                    (103, 108, 102.5, 107)],
    # kırmızıyı yutan büyük yeşil
    "yutan_boga": [(105, 106, 99, 100), (99, 108, 98, 107)],
}
BREAK = {  # aynı örnekte son mumu bozan değişiklik
    "sabah_yildizi": (98, 99, 96, 97),  # son mum kırmızı
    "cekic": (95, 98, 90, 97),
    "harami": (102, 112, 101, 111),
    "harami_doji": (104, 105, 103, 104.5),
    "beyaz_asker": (103, 104, 102, 102.8),
    "yutan_boga": (99, 104, 98, 103),
}


@pytest.mark.parametrize("name", sorted(PATTERNS))
def test_each_candle_pattern_on_a_hand_built_example(name):
    frame = _candles(PATTERNS[name])
    assert _last(frame, name) == 1
    assert _last(frame, "toplam") >= 1
    broken = _candles(PATTERNS[name][:-1] + [BREAK[name]])
    assert _last(broken, name) == 0


def test_morning_star_needs_close_above_middle_of_first_body():
    # ilk gövde 110→100, ortası 105: üçüncü mum 104'te kapanırsa sabah yıldızı değil (dosyadaki koşul hep doğruydu)
    below = _candles(PATTERNS["sabah_yildizi"][:-1] + [(96, 105, 96, 104)])
    assert _last(below, "sabah_yildizi") == 0


def test_candle_scans_use_the_columns():
    frame = _candles(PATTERNS["yutan_boga"])
    assert evaluate(presets.render("tt_mum_yutan_boga", []), frame).iloc[-1]
    assert evaluate(presets.render("tt_boga_mum", []), frame).iloc[-1]
    assert not evaluate(presets.render("tt_mum_cekic", []), frame).iloc[-1]


# --- MOST ---------------------------------------------------------------------------------------------------------

def _most_reference(source, window, percent):
    average = ema(source, window).tolist()
    out, direction, long_prev, short_prev = [], 1, None, None
    for m in average:
        long_stop, short_stop = m * (1 - percent / 100), m * (1 + percent / 100)
        if long_prev is not None and m > long_prev:
            long_stop = max(long_stop, long_prev)
        if short_prev is not None and m < short_prev:
            short_stop = min(short_stop, short_prev)
        if direction == -1 and short_prev is not None and m > short_prev:
            direction = 1
        elif direction == 1 and long_prev is not None and m < long_prev:
            direction = -1
        long_prev, short_prev = long_stop, short_stop
        out.append(long_stop if direction == 1 else short_stop)
    return pd.Series(out, index=source.index)


def test_most_matches_reference_for_both_sources():
    rng = np.random.default_rng(3)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 200))), index=pd.bdate_range("2024-01-01", periods=200))
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.98, "close": close, "volume": 1.0})
    plain = registry.compute("most", frame, window=3, percent=2.0)["most"]
    pd.testing.assert_series_equal(plain, _most_reference(close, 3, 2.0), check_names=False)
    weighted = registry.compute("most", frame, window=20, percent=3.0, kaynak=1)["most"]
    source = (frame["high"] + frame["low"] + 2 * frame["close"]) / 4
    pd.testing.assert_series_equal(weighted, _most_reference(source, 20, 3.0), check_names=False)


# --- Ekosistem ----------------------------------------------------------------------------------------------------

def test_volume_growth_compares_last_k_with_the_k_before():
    volume = np.array([1, 1, 1, 1, 2, 2], dtype=float)
    cumulative = np.concatenate([[0.0], np.cumsum(volume)])
    bars = np.array([np.nan, 0, 1, 1, 2, 3])
    # i=3,k=1: 1 ≥ 1·1,25 yanlış; i=4,k=2: (1+2)/2 ≥ 1·1,25 doğru; i=5,k=3: 5/3 ≥ 1,25 doğru
    assert _volume_growth(volume, cumulative, bars).tolist() == [False, False, False, False, True, True]


def test_ecosystem_score_parts_on_steady_uptrend():
    n = 300
    close = pd.Series(100 * 1.003 ** np.arange(n), index=pd.bdate_range("2024-01-01", periods=n))
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1000.0})
    table = registry.compute("ekosistem", frame)
    last = table.iloc[-1]
    assert last["ortalama"] == 20 and last["macd_mom"] >= 10
    assert last["toplam"] == last[["ortalama", "hacim", "macd_mom", "rsi", "bollinger"]].sum()
    assert table["toplam"].max() <= 95


# --- endekse göre getiri farkı ------------------------------------------------------------------------------------

class _Loader:
    def __init__(self, frames):
        self.frames = frames

    def __call__(self, symbol, timeframe):
        return self.frames[symbol]


def _flat(values, index):
    close = pd.Series(values, index=index, dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_return_gap_is_stock_return_minus_index_return():
    index = pd.bdate_range("2026-01-01", periods=60)
    stock = _flat(np.linspace(100, 110, 60), index)
    stock.attrs.update(symbol="THYAO.IS", timeframe="1d")
    bench = _flat(np.linspace(1000, 1200, 60), index)
    with relative.use_loader(_Loader({"XU100.IS": bench})):
        gap = registry.compute("endeks_fark", stock, endeks=0, window=59)["endeks_fark"]
    assert gap.iloc[-1] == pytest.approx(10 - 20)
    assert gap.iloc[:59].isna().all()
    with relative.use_loader(_Loader({"XU100.IS": bench})):
        assert evaluate(presets.render("tt_endekse_gore_ucuz", [59, 5]), stock).iloc[-1]


def test_return_gap_is_empty_without_index_data():
    stock = _flat(np.linspace(100, 110, 60), pd.bdate_range("2026-01-01", periods=60))
    stock.attrs.update(symbol="THYAO.IS", timeframe="1d")
    assert registry.compute("endeks_fark", stock)["endeks_fark"].isna().all()


def test_ecosystem_does_not_change_past_values_when_future_volume_changes():
    n = 320
    rng = np.random.default_rng(9)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.001, 0.02, n))), index=pd.bdate_range("2024-01-01", periods=n))
    frame = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                          "volume": rng.uniform(1e5, 1e6, n)})
    before = registry.compute("ekosistem", frame).iloc[:280]
    changed = frame.copy()
    changed.loc[changed.index[280:], ["volume", "close", "high", "low"]] *= 3
    after = registry.compute("ekosistem", changed).iloc[:280]
    pd.testing.assert_frame_equal(before, after)


def test_missing_index_is_a_row_error_and_scan_goes_on(tmp_path):
    def failing(ticker, start, end):
        if ticker.startswith("^"):
            raise ConnectionError("endeks indirilemedi")
        return _source(ticker, start, end)

    client = TestClient(create_app(source=failing, store_root=tmp_path / "depo"))
    data = client.get("/api/scan", params={"condition": "endeks_fark(2, 50) < 1000", "universe": "Emtia"}).json()
    assert data["count"] == 0 and data["total"] > 0
    assert len(data["errors"]) == data["total"]
    assert all("Endeks verisi okunamadı" in message for message in data["errors"].values())


def _source(ticker, start, end):
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=300, name="date")
    close = pd.Series(100 + 0.1 * np.arange(300), index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


def test_scan_api_reads_the_index_for_return_gap(tmp_path):
    client = TestClient(create_app(source=_source, store_root=tmp_path / "depo"))
    data = client.get("/api/scan", params={"condition": "endeks_fark(2, 50) > -1000", "universe": "Emtia"}).json()
    assert data["count"] == data["total"] > 0  # endeks okunmasaydı fark boş olur, koşul hiçbirinde sağlanmazdı


# --- menü ---------------------------------------------------------------------------------------------------------

def test_part_two_scans_are_in_the_community_group():
    ids = {item["id"] for group in presets.catalog() for item in group["items"]}
    assert {"tt_boga_mum", "tt_endekse_gore_ucuz", "tt_ekosistem", "tt_ozkan_41", "tt_ozkan_arif",
            "tt_ozkan_ikisi"} <= ids
    assert {f"tt_mum_{name}" for name in PATTERNS} <= ids
