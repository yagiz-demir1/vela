"""Hızlandırılmış (vektörel) hesapların eski döngülü hâllerle aynı sonucu verdiğini doğrular (2026-11-29).

Aşağıdaki `_ref_*` fonksiyonları, hızlandırmadan önceki kodun birebir kopyasıdır (G-1070: açığa satışta sabit adet
kuralı, G-2249: kısmi alımda günlük dengeleme `_ref_run_backtest`'e de eklendi). Yeni kod her rastgele
girdide bunlarla aynı sonucu vermeli: backtest, işlem sayısı, durum koruyan pozisyonlar ve göstergeler
bit bit aynı; isabet oranı aynı (kârlı/kârsız sınıflaması değişmez).
"""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.indicators.atr import atr
from vela.indicators.bollinger import bollinger
from vela.indicators.rsi import rsi
from vela.metrics.trades import hit_rate, trade_count
from vela.strategies.bollinger_breakout import bollinger_breakout_positions
from vela.strategies.rsi_reversion import threshold_positions

# --- Eski (döngülü) uygulamalar -------------------------------------------------


def _ref_run_backtest(close, positions, cost_bps=0.0):
    n = len(close)
    equity_values = np.zeros(n)
    current_equity = 1.0
    cost_rate = cost_bps / 10000.0
    current_equity *= (1.0 - cost_rate * abs(positions.iloc[0]))
    equity_values[0] = current_equity
    entry = close.iloc[0]
    for i in range(1, n):
        price_ret = (close.iloc[i] / close.iloc[i - 1]) - 1.0
        target = positions.iloc[i - 1]
        held, closing = target, target
        if target < 0:  # G-1070: satılan adet sabit; oran girişten bugüne fiyatla değişir
            before, now = close.iloc[i - 1] / entry, close.iloc[i] / entry
            held = target * before / (1.0 + target * (before - 1.0))
            closing = target * now / (1.0 + target * (now - 1.0))
        current_equity *= (1.0 + held * price_ret)
        if 0 < target < 1:  # G-2249: kısmi alımda fiyatın kaydırdığı pay da geri çekilir
            closing = target * (1.0 + price_ret) / (1.0 + held * price_ret)
        pos_change = abs(positions.iloc[i] - closing) if positions.iloc[i] != target or 0 < target < 1 else 0.0
        if positions.iloc[i] != target:
            entry = close.iloc[i]
        current_equity *= (1.0 - cost_rate * pos_change)
        equity_values[i] = current_equity
    equity = pd.Series(equity_values, index=close.index)
    return pd.DataFrame({"returns": equity.pct_change().fillna(0.0), "equity": equity}, index=close.index)


def _ref_trade_count(positions):
    if positions.empty:
        return 0
    count = 0
    in_trade = False
    active_sign = 0
    for pos in positions:
        if pos == 0:
            in_trade = False
            active_sign = 0
            continue
        current_sign = 1 if pos > 0 else -1
        if not in_trade:
            count += 1
            in_trade = True
            active_sign = current_sign
        elif current_sign != active_sign:
            count += 1
            active_sign = current_sign
    return count


def _ref_hit_rate(close, positions):
    if positions.empty:
        return np.nan
    trade_returns = []
    current_trade_compound = 1.0
    in_trade = False
    active_sign = 0
    for i in range(len(positions) - 1):
        pos = positions.iloc[i]
        if pos == 0:
            if in_trade:
                trade_returns.append(current_trade_compound - 1.0)
                in_trade = False
                active_sign = 0
            continue
        current_sign = 1 if pos > 0 else -1
        if not in_trade:
            in_trade = True
            active_sign = current_sign
            current_trade_compound = 1.0
        elif current_sign != active_sign:
            trade_returns.append(current_trade_compound - 1.0)
            active_sign = current_sign
            current_trade_compound = 1.0
        p_ret = (close.iloc[i + 1] / close.iloc[i]) - 1.0
        current_trade_compound *= (1.0 + pos * p_ret)
    last = positions.iloc[-1]
    last_sign = 0 if last == 0 else (1 if last > 0 else -1)
    if in_trade and last_sign != active_sign:
        trade_returns.append(current_trade_compound - 1.0)
        in_trade = False
    if in_trade:
        trade_returns.append(current_trade_compound - 1.0)
    elif last_sign != 0:
        trade_returns.append(0.0)
    if not trade_returns:
        return np.nan
    return float(sum(1 for ret in trade_returns if ret > 0) / len(trade_returns))


def _ref_threshold_positions(signal, low, high):
    positions = np.zeros(len(signal), dtype=int)
    current_pos = 0
    for i in range(len(signal)):
        val = signal.iloc[i]
        if pd.isna(val):
            current_pos = 0
        elif val < low:
            current_pos = 1
        elif val > high:
            current_pos = 0
        positions[i] = current_pos
    return pd.Series(positions, index=signal.index)


def _ref_bollinger_breakout(close, window=20, k=2.0):
    bands = bollinger(close, window=window, k=k)
    upper, mid = bands["upper"], bands["mid"]
    positions = pd.Series(0, index=close.index, dtype=int)
    current_pos = 0
    for i in range(len(close)):
        c_val, u_val, m_val = close.iloc[i], upper.iloc[i], mid.iloc[i]
        if pd.isna(u_val) or pd.isna(m_val):
            current_pos = 0
        elif c_val > u_val:
            current_pos = 1
        elif c_val < m_val:
            current_pos = 0
        positions.iloc[i] = current_pos
    return positions


def _ref_rsi(series, window=14):
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = np.full(len(series), np.nan)
    avg_loss = np.full(len(series), np.nan)
    if len(series) <= window:
        return pd.Series(avg_gain, index=series.index)
    curr_avg_gain = gain.iloc[1: window + 1].mean()
    curr_avg_loss = loss.iloc[1: window + 1].mean()
    avg_gain[window] = curr_avg_gain
    avg_loss[window] = curr_avg_loss
    for i in range(window + 1, len(series)):
        curr_avg_gain = (curr_avg_gain * (window - 1) + gain.iloc[i]) / window
        curr_avg_loss = (curr_avg_loss * (window - 1) + loss.iloc[i]) / window
        avg_gain[i] = curr_avg_gain
        avg_loss[i] = curr_avg_loss
    rsi_values = np.full(len(series), np.nan)
    for i in range(window, len(series)):
        ag, al = avg_gain[i], avg_loss[i]
        if al == 0:
            rsi_values[i] = 100.0 if ag > 0 else np.nan
        else:
            rsi_values[i] = 100.0 - (100.0 / (1.0 + ag / al))
    return pd.Series(rsi_values, index=series.index)


def _ref_atr(high, low, close, window=14):
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr_values = [float("nan")] * len(tr)
    if len(tr) < window:
        return pd.Series(atr_values, index=tr.index)
    current_atr = tr.iloc[:window].mean()
    atr_values[window - 1] = current_atr
    for i in range(window, len(tr)):
        current_atr = (current_atr * (window - 1) + tr.iloc[i]) / window
        atr_values[i] = current_atr
    return pd.Series(atr_values, index=tr.index)


# --- Rastgele girdiler ------------------------------------------------------------


def random_prices(seed, n=600):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2020-01-01", periods=n)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0002, 0.02, n))), index=index)
    spread = np.abs(rng.normal(0, 0.01, n))
    high = close * (1 + spread)
    low = close * (1 - spread)
    return close, high, low


def random_positions(seed, n=600):
    """Kesirli, açığa satış, sıfır, tekrar eden ve son gün değişen pozisyonlar."""
    rng = np.random.default_rng(seed + 1000)
    choices = np.array([-1.0, -0.5, 0.0, 0.0, 0.25, 0.5, 1.0, 1.0])
    raw = choices[rng.integers(0, len(choices), n)]
    hold = rng.random(n) < 0.7  # günlerin çoğunda önceki pozisyon korunur
    values = raw.copy()
    for i in range(1, n):
        if hold[i]:
            values[i] = values[i - 1]
    return values


# 13.12 (G-700): 25 yerine 8 rastgele seri. Her seri 600 günlük ve her günü ayrı karşılaştırılıyor; eski ve yeni
# kod arasındaki bir fark (sıra, yuvarlama, uç gün) ilk birkaç seride görünür, 17 seri daha aynı yolu tekrar ediyordu.
SEEDS = range(8)
COSTS = [0.0, 10.0, 37.5]


@pytest.mark.parametrize("seed", SEEDS)
def test_backtest_is_bit_identical(seed):
    close, _, _ = random_prices(seed)
    positions = pd.Series(random_positions(seed), index=close.index)
    for cost_bps in COSTS:
        new = run_backtest(close, positions, cost_bps=cost_bps)
        old = _ref_run_backtest(close, positions, cost_bps=cost_bps)
        assert np.array_equal(new["equity"].to_numpy(), old["equity"].to_numpy()), cost_bps
        assert np.array_equal(new["returns"].to_numpy(), old["returns"].to_numpy()), cost_bps
        assert new.index.equals(old.index) and list(new.columns) == list(old.columns)


def test_backtest_integer_positions_and_single_day():
    close, _, _ = random_prices(1, n=50)
    positions = pd.Series(np.r_[np.zeros(10, int), np.ones(40, int)], index=close.index)
    assert np.array_equal(run_backtest(close, positions, 10)["equity"], _ref_run_backtest(close, positions, 10)["equity"])
    one = run_backtest(close.iloc[:1], positions.iloc[:1] + 1, 10)
    assert one["equity"].tolist() == _ref_run_backtest(close.iloc[:1], positions.iloc[:1] + 1, 10)["equity"].tolist()


@pytest.mark.parametrize("seed", SEEDS)
def test_trade_count_and_hit_rate_match(seed):
    close, _, _ = random_prices(seed)
    positions = pd.Series(random_positions(seed), index=close.index)
    assert trade_count(positions) == _ref_trade_count(positions)
    new, old = hit_rate(close, positions), _ref_hit_rate(close, positions)
    assert (np.isnan(new) and np.isnan(old)) or new == old


@pytest.mark.parametrize("values", [
    [0, 0, 0], [1, 1, 1], [0, 0, 1], [1, 1, -1], [1, 0, 1], [-1, -1, 0], [0.5, 1, 1], [1], [0], [-1],
    [1, -1, 1, -1], [0, 1, 1, 0, 0, -1, -1, 1],
])
def test_trade_count_and_hit_rate_edge_cases(values):
    close = pd.Series(np.linspace(100, 110, len(values)) * (1 + 0.03 * np.sin(np.arange(len(values)))))
    positions = pd.Series(values, dtype=float)
    assert trade_count(positions) == _ref_trade_count(positions)
    new, old = hit_rate(close, positions), _ref_hit_rate(close, positions)
    assert (np.isnan(new) and np.isnan(old)) or new == old


@pytest.mark.parametrize("seed", SEEDS)
def test_threshold_and_bollinger_positions_match(seed):
    close, _, _ = random_prices(seed)
    signal = rsi(close, 14)
    signal.iloc[::97] = np.nan  # arada boş değerler de olsun
    assert threshold_positions(signal, 30, 70).equals(_ref_threshold_positions(signal, 30, 70))
    for window, k in [(20, 2.0), (10, 1.0), (5, 0.0)]:
        assert bollinger_breakout_positions(close, window, k).equals(_ref_bollinger_breakout(close, window, k))


@pytest.mark.parametrize("seed", SEEDS)
def test_rsi_and_atr_are_bit_identical(seed):
    close, high, low = random_prices(seed)
    for window in (2, 14, 30):
        assert np.array_equal(rsi(close, window).to_numpy(), _ref_rsi(close, window).to_numpy(), equal_nan=True)
        assert np.array_equal(atr(high, low, close, window).to_numpy(),
                              _ref_atr(high, low, close, window).to_numpy(), equal_nan=True)


def test_rsi_flat_prices_and_short_series():
    flat = pd.Series([100.0] * 30)
    assert np.array_equal(rsi(flat, 14).to_numpy(), _ref_rsi(flat, 14).to_numpy(), equal_nan=True)
    short = pd.Series([1.0, 2.0, 3.0])
    assert np.array_equal(rsi(short, 14).to_numpy(), _ref_rsi(short, 14).to_numpy(), equal_nan=True)
    assert np.array_equal(atr(short, short, short, 14).to_numpy(),
                          _ref_atr(short, short, short, 14).to_numpy(), equal_nan=True)


# --- İkinci tur (2026-11-29): CCI, ADX, kural pozisyonları -----------------------

from vela.indicators.oscillators import cci  # noqa: E402
from vela.indicators.trend import adx  # noqa: E402
from vela.strategies.rules import IndicatorSpec, Rule, rule_positions, rule_signal  # noqa: E402


def _ref_adx(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.DataFrame:
    if window < 1:
        raise ValueError("window en az 1 olmalıdır.")

    n = len(close)
    h, l, c = high.to_numpy(float), low.to_numpy(float), close.to_numpy(float)
    plus_di = np.full(n, np.nan)
    minus_di = np.full(n, np.nan)
    adx_values = np.full(n, np.nan)

    if n > window:
        up = h[1:] - h[:-1]
        down = l[:-1] - l[1:]
        plus_dm = np.where((up > down) & (up > 0), up, 0.0)
        minus_dm = np.where((down > up) & (down > 0), down, 0.0)
        tr = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])])

        s_tr, s_plus, s_minus = tr[:window].mean(), plus_dm[:window].mean(), minus_dm[:window].mean()
        dx = np.full(n, np.nan)
        for i in range(window, n):  # i = veri indeksi; dizilerde i − 1
            if i > window:
                s_tr = (s_tr * (window - 1) + tr[i - 1]) / window
                s_plus = (s_plus * (window - 1) + plus_dm[i - 1]) / window
                s_minus = (s_minus * (window - 1) + minus_dm[i - 1]) / window
            plus_di[i] = 100.0 * s_plus / s_tr if s_tr > 0 else 0.0
            minus_di[i] = 100.0 * s_minus / s_tr if s_tr > 0 else 0.0
            total = plus_di[i] + minus_di[i]
            dx[i] = 100.0 * abs(plus_di[i] - minus_di[i]) / total if total > 0 else 0.0

        first_adx = 2 * window - 1
        if n > first_adx:
            current = dx[window:first_adx + 1].mean()
            adx_values[first_adx] = current
            for i in range(first_adx + 1, n):
                current = (current * (window - 1) + dx[i]) / window
                adx_values[i] = current

    return pd.DataFrame({"plus_di": plus_di, "minus_di": minus_di, "adx": adx_values}, index=close.index)


def _ref_cci(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20) -> pd.Series:
    if window < 1:
        raise ValueError("window en az 1 olmalıdır.")

    tp = (high + low + close) / 3.0
    tp_sma = tp.rolling(window=window).mean()

    mad = tp.rolling(window=window).apply(lambda x: np.mean(np.abs(x - np.mean(x))), raw=True)
    
    cci_series = pd.Series(np.nan, index=close.index)
    valid_mask = (mad > 0) & tp_sma.notna()
    cci_series[valid_mask] = (tp[valid_mask] - tp_sma[valid_mask]) / (0.015 * mad[valid_mask])

    return cci_series


def _ref_rule_positions(prices, entry, exit):
    entry_signal = rule_signal(prices, entry).to_numpy()
    exit_signal = rule_signal(prices, exit).to_numpy()
    positions = np.zeros(len(prices), dtype=int)
    current = 0
    for i in range(len(prices)):
        if entry_signal[i]:
            current = 1
        elif exit_signal[i]:
            current = 0
        positions[i] = current
    return pd.Series(positions, index=prices.index)


SEEDS_FAST = range(6)  # tam döngü testleri yavaş; 6 rastgele seri + uç durumlar yeterli


def _hlc(seed, n=600, with_nan=False, flat=False):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    if flat:
        close[50:120] = close[50]
    spread = np.abs(rng.normal(0, 0.01, n)) * close
    high, low = close + spread, close - spread
    idx = pd.bdate_range("2018-01-01", periods=n)
    h, l, c = (pd.Series(v, index=idx) for v in (high, low, close))
    if with_nan:
        for s in (h, l, c):
            s.iloc[[10, 200, 201]] = np.nan
    return h, l, c


@pytest.mark.parametrize("seed", SEEDS_FAST)
@pytest.mark.parametrize("variant", ["normal", "nan", "flat"])
def test_cci_and_adx_are_bit_identical(seed, variant):
    h, l, c = _hlc(seed, with_nan=variant == "nan", flat=variant == "flat")
    for window in (1, 2, 14, 20, 50):
        pd.testing.assert_series_equal(cci(h, l, c, window), _ref_cci(h, l, c, window), check_exact=True, obj=f"cci {window}")
        pd.testing.assert_frame_equal(adx(h, l, c, window), _ref_adx(h, l, c, window), check_exact=True, obj=f"adx {window}")


@pytest.mark.parametrize("n", [0, 1, 5, 14, 15, 27, 28, 29])
def test_cci_and_adx_short_series(n):
    h, l, c = (s.iloc[:n] for s in _hlc(3, n=40))
    pd.testing.assert_series_equal(cci(h, l, c, 14), _ref_cci(h, l, c, 14), check_exact=True)
    pd.testing.assert_frame_equal(adx(h, l, c, 14), _ref_adx(h, l, c, 14), check_exact=True)


RULE_PAIRS = [
    (Rule(IndicatorSpec("rsi", {"window": 14}), "<", 35.0), Rule(IndicatorSpec("rsi", {"window": 14}), ">", 65.0)),
    (Rule(IndicatorSpec("close"), "crosses_above", IndicatorSpec("sma", {"window": 20})),
     Rule(IndicatorSpec("close"), "crosses_below", IndicatorSpec("sma", {"window": 20}))),
    # Giriş ve çıkış aynı gün doğru olabilir: giriş öncelikli olmalı.
    (Rule(IndicatorSpec("close"), ">", IndicatorSpec("ema", {"window": 10})),
     Rule(IndicatorSpec("cci", {"window": 20}), ">", 0.0)),
    (Rule(IndicatorSpec("adx", {"window": 14}), ">", 25.0), Rule(IndicatorSpec("stochastic", {"k": 14, "d": 3}), ">", 80.0)),
]


@pytest.mark.parametrize("seed", SEEDS_FAST)
def test_rule_positions_match(seed):
    h, l, c = _hlc(seed)
    prices = pd.DataFrame({"high": h, "low": l, "close": c})
    for number, (entry, exit_) in enumerate(RULE_PAIRS):
        pd.testing.assert_series_equal(rule_positions(prices, entry, exit_), _ref_rule_positions(prices, entry, exit_),
                                       check_exact=True, obj=f"kural çifti {number}")


def test_rule_positions_empty_prices():
    prices = pd.DataFrame({"high": [], "low": [], "close": []}, index=pd.DatetimeIndex([]), dtype=float)
    entry, exit_ = RULE_PAIRS[0]
    pd.testing.assert_series_equal(rule_positions(prices, entry, exit_), _ref_rule_positions(prices, entry, exit_),
                                   check_exact=True)
