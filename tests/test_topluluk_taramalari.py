"""G-600 (12.12, Yağız): Matriks tarama dosyalarından "Topluluk taramaları" + gereken göstergeler ve dil ekleri.

Göstergeler (OTT, HOTT/LOTT, T3, MavilimW, RVI, MACD-DEMA) bağımsız yazılmış basit hesapla karşılaştırılır.
Geleceğe bakmama testi (test_no_lookahead.py) kayıttaki her göstergeyi kendiliğinden kapsar.
"""

import json

import numpy as np
import pandas as pd
import pytest

from vela.indicators import registry
from vela.indicators.extra import wma
from vela.indicators.formula import evaluate, parse_formula
from vela.indicators.moving_averages import ema
from vela.scan import presets
from vela.web.app import STATIC_DIR

NEW = {"ott", "hott", "lott", "t3", "mavilim", "rvi", "macd_dema"}


def _prices(n=400, seed=5):
    rng = np.random.default_rng(seed)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, n))), index=pd.bdate_range("2023-01-02", periods=n))
    return pd.DataFrame({"open": close.shift(1).fillna(close) * (1 + rng.normal(0, 0.003, n)),
                         "high": close * 1.012, "low": close * 0.988, "close": close,
                         "volume": rng.uniform(1e5, 1e6, n)})


def _small():
    close = [1.0, 2.0, 3.0, 2.0, 1.0, 2.0]
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": [1.0] * 6},
                        index=pd.bdate_range("2024-01-01", periods=6))


# --- dil ekleri -------------------------------------------------------------------------------------------------

def test_bars_since_counts_from_last_true_bar():
    assert evaluate("bars_since(close > 2)", _small()).tolist()[2:] == [0, 1, 2, 3]
    assert evaluate("bars_since(close > 2)", _small()).iloc[:2].isna().all()


def test_value_when_keeps_value_of_last_true_bar():
    assert evaluate("value_when(close > 2, volume + close)", _small()).tolist()[2:] == [4, 4, 4, 4]


def test_sum_iff_max_min():
    frame = _small()
    assert evaluate("sum(close > 1, 3)", frame).tolist()[2:] == [2, 3, 2, 2]
    assert evaluate("iff(close > 1, 10, -1)", frame).tolist() == [-1, 10, 10, 10, -1, 10]
    assert evaluate("max(close, 2)", frame).tolist() == [2, 2, 3, 2, 2, 2]
    assert evaluate("min(close, 2)", frame).tolist() == [1, 2, 2, 2, 1, 2]


def test_true_counts_as_one_in_arithmetic():
    frame = _small()
    assert evaluate("(close > 1) - (volume > 5) + (close > 2)", frame).tolist() == [0, 1, 2, 1, 0, 1]
    assert evaluate("-(close > 1)", frame).tolist() == [0, -1, -1, -1, 0, -1]


def test_old_boolean_times_and_plus_still_mean_and_or():
    # eski kayıtlı formüller: (a) * (b) = ve, (a) + (b) = veya; sonuç mantıksal kalır
    frame = _small()
    both = evaluate("(close > 1) * (close < 3)", frame)
    either = evaluate("(close > 2) + (close < 2)", frame)
    assert both.dtype == bool and both.tolist() == [False, True, False, True, False, True]
    assert either.dtype == bool and either.tolist() == [True, False, True, False, True, False]


def test_max_min_stay_empty_while_an_input_is_empty():
    assert evaluate("max(sma(close, 3), close)", _small()).iloc[:2].isna().all()
    assert not evaluate("max(sma(close, 3), close) <= close", _small()).iloc[:2].any()


@pytest.mark.parametrize("text", ["sum(close, close)", "sum(close, 0)", "bars_since()", "iff(close > 1, 1)"])
def test_bad_new_function_calls_are_rejected(text):
    with pytest.raises(ValueError):
        parse_formula(text)


# --- göstergeler ------------------------------------------------------------------------------------------------

def _ott_reference(source, window, percent):
    """TradingView'deki OTT betiğinin satır satır karşılığı (VAR + iz süren stop, 2 mum gecikme)."""
    alpha = 2 / (window + 1)
    var, out = [], []
    values = list(source)
    for i, value in enumerate(values):
        diffs = [values[j] - values[j - 1] for j in range(max(1, i - 8), i + 1)]
        ups, downs = sum(d for d in diffs if d > 0), sum(-d for d in diffs if d < 0)
        cmo = abs((ups - downs) / (ups + downs)) if ups + downs > 0 else 0
        var.append(alpha * cmo * value + (1 - alpha * cmo) * (var[-1] if var else 0))
    direction, long_prev, short_prev = 1, None, None
    for m in var:
        long_stop, short_stop = m - m * percent / 100, m + m * percent / 100
        if long_prev is not None and m > long_prev:
            long_stop = max(long_stop, long_prev)
        if short_prev is not None and m < short_prev:
            short_stop = min(short_stop, short_prev)
        if direction == -1 and short_prev is not None and m > short_prev:
            direction = 1
        elif direction == 1 and long_prev is not None and m < long_prev:
            direction = -1
        long_prev, short_prev = long_stop, short_stop
        stop = long_stop if direction == 1 else short_stop
        out.append(stop * (200 + percent) / 200 if m > stop else stop * (200 - percent) / 200)
    return pd.Series(var, index=source.index), pd.Series(out, index=source.index).shift(2)


def test_new_indicators_are_registered_with_titles():
    assert NEW <= set(registry.names())
    for name in NEW:
        definition = registry.get(name)
        assert definition.title and definition.outputs


def test_ott_matches_reference():
    prices = _prices(120)
    mavg, line = _ott_reference(prices["close"], 2, 1.4)
    result = registry.compute("ott", prices, window=2, percent=1.4)
    pd.testing.assert_series_equal(result["mavg"], mavg, check_names=False)
    pd.testing.assert_series_equal(result["ott"], line, check_names=False)


def test_hott_and_lott_are_ott_of_highest_high_and_lowest_low():
    prices = _prices(150)
    hott = registry.compute("hott", prices, hl=10, window=2, percent=0.6)["hott"]
    lott = registry.compute("lott", prices, hl=10, window=2, percent=0.6)["lott"]
    _, high_line = _ott_reference(prices["high"].rolling(10).max().iloc[9:], 2, 0.6)
    _, low_line = _ott_reference(prices["low"].rolling(10).min().iloc[9:], 2, 0.6)
    pd.testing.assert_series_equal(hott.iloc[9:], high_line, check_names=False)
    pd.testing.assert_series_equal(lott.iloc[9:], low_line, check_names=False)


def test_t3_is_weighted_sum_of_ema_chain():
    prices = _prices()
    source = (prices["high"] + prices["low"] + 2 * prices["close"]) / 4
    chain = [ema(source, 8)]
    for _ in range(5):
        chain.append(ema(chain[-1], 8))
    a = 0.7
    expected = (-a ** 3) * chain[5] + (3 * a * a + 3 * a ** 3) * chain[4] \
        + (-6 * a * a - 3 * a - 3 * a ** 3) * chain[3] + (1 + 3 * a + a ** 3 + 3 * a * a) * chain[2]
    pd.testing.assert_series_equal(registry.compute("t3", prices)["t3"], expected, check_names=False)


def test_mavilim_is_fibonacci_wma_chain():
    prices = _prices()
    line = prices["close"]
    for length in (3, 5, 8, 13, 21, 34):
        line = wma(line, length)
    pd.testing.assert_series_equal(registry.compute("mavilim", prices)["mavilim"], line, check_names=False)


def test_rvi_matches_matriks_formula():
    prices = _prices()
    k1, k2 = prices["close"] - prices["open"], prices["high"] - prices["low"]
    swma = lambda s: (s + 2 * s.shift(1) + 2 * s.shift(2) + s.shift(3)) / 6  # noqa: E731
    line = swma(k1).rolling(10).sum() / swma(k2).rolling(10).sum()
    result = registry.compute("rvi", prices)
    pd.testing.assert_series_equal(result["rvi"], line, check_names=False)
    pd.testing.assert_series_equal(result["signal"], swma(line), check_names=False)


def test_macd_dema_matches_matriks_formula():
    prices = _prices()
    dema = lambda s, n: 2 * ema(s, n) - ema(ema(s, n), n)  # noqa: E731
    line = dema(prices["close"], 12) - dema(prices["close"], 26)
    result = registry.compute("macd_dema", prices)
    pd.testing.assert_series_equal(result["macd"], line, check_names=False)
    pd.testing.assert_series_equal(result["signal"], dema(line, 9), check_names=False)


# --- hazır taramalar --------------------------------------------------------------------------------------------

def _community():
    return next(group for group in presets.catalog() if group["name"] == "Topluluk taramaları")


def test_community_group_has_scans_with_source_notes():
    items = _community()["items"]
    assert len(items) >= 20
    assert all(item["id"].startswith("tt_") for item in items)
    # not "dosya · Yazar: … · fark" biçiminde; dosya adı Türkçe harfsiz (İngilizce/Almanca arayüzde aynen kalır)
    files = [item["note"].split(" · ")[0] for item in items]
    assert all(name.endswith((".mex", ".mib", ".docx", ".txt")) and name.isascii() for name in files)
    assert any("Yazar: @fr3762 Kivanc" in item["note"] for item in items)


@pytest.mark.parametrize("item", _community()["items"], ids=lambda item: item["id"])
def test_every_community_scan_gives_true_or_false_and_fits_the_box(item):
    formula = presets.render(item["id"], [p["default"] for p in item["params"]])
    assert len(formula) <= 2000  # iki uzun tarama yan yana 5.000 sınırına sığsın
    result = evaluate(formula, _prices())
    assert result.dtype == bool and len(result) == 400


def test_golden_cross_scan_fires_on_cross_bar_only():
    close = pd.Series([10.0] * 210 + [9.0] * 5 + [20.0] * 3, index=pd.bdate_range("2023-01-02", periods=218))
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e6})
    cross = evaluate(presets.render("tt_golden_cross", [5, 20]), frame)
    assert cross.iloc[-3] and not cross.iloc[-2] and not cross.iloc[-1]
    golden = evaluate("crosses_above(sma(close, 50), sma(close, 200))", frame)
    since = len(frame) - 1 - int(np.flatnonzero(golden.to_numpy())[-1])
    assert evaluate(presets.render("tt_golden_istatistik", [since]), frame).iloc[-1]
    assert not evaluate(presets.render("tt_golden_istatistik", [since]), frame.iloc[:-since - 1]).iloc[-1]


def test_karma_all_state_matches_six_separate_conditions():
    prices = _prices()
    state = evaluate(presets.render("tt_karma", []), prices)
    separate = [evaluate(f"{a} > {b}", prices) for a, b in presets.KARMA_PAIRS]
    expected = separate[0]
    for part in separate[1:]:
        expected = expected & part
    assert state.equals(expected)


def test_community_texts_have_english_and_german_translations():
    texts = {_community()["name"], "uzunluk", "mum"}
    for item in _community()["items"]:
        texts.add(item["label"])
        texts.update(part for part in item["note"].split(" · ")[1:] if not part.startswith("Yazar: ")
                     and not part.endswith((".txt", ".mex", ".mib")))
    texts.update(registry.get(name).title for name in NEW)
    for language in ("en", "de"):
        dictionary = json.loads((STATIC_DIR / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        assert sorted(text for text in texts if text not in dictionary["exact"]) == [], language
        assert "Yazar: {}" in dictionary["patterns"]
        # parçalı notun tamamı da birebir anahtar: kalıplar bütün metne önce uygulanır ve parçayı bozabilir
        notes = [item["note"] for item in _community()["items"] if " · " in item["note"]]
        assert [note for note in notes if note not in dictionary["exact"]] == [], language


def test_two_longest_community_scans_fit_together(tmp_path):
    from fastapi.testclient import TestClient

    from vela.web.app import create_app
    longest = sorted(_community()["items"], key=lambda item: len(item["formula"]))[-2:]
    condition = " and ".join(f"({presets.render(item['id'], [p['default'] for p in item['params']])})"
                             for item in longest)
    assert len(condition) > 2000
    client = TestClient(create_app(source=lambda *a: pd.DataFrame(), store_root=tmp_path / "depo"))
    response = client.get("/api/scan", params={"condition": condition, "universe": "yok"})
    assert response.status_code != 422, response.text
