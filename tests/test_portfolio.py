"""Portfolio motoru testleri (G-059); günlük dengelemenin maliyeti (G-2129)."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.engine.sessions import CLOSE_STEP, daily_result
from vela.metrics.trades import net_trade_returns, without_best_trades
from vela.research.evaluate import evaluate_candidate


def test_align_closes_union_and_ffill():
    """Hizalama: ortak tarih ekseni, ffill ve geriye doldurmama kontrolü."""
    idx = pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"])
    df1 = pd.DataFrame({"close": [100.0, 101.0, 102.0]}, index=idx)
    df2 = pd.DataFrame({"close": [50.0, 52.0]}, index=idx[[0, 2]])  # 02.01 eksik (tatil)
    df3 = pd.DataFrame({"close": [10.0]}, index=idx[[2]])           # 03.01'de başlıyor

    aligned = align_closes({"A": df1, "B": df2, "C": df3})
    assert aligned.loc["2025-01-02", "B"] == 50.0  # ffill (önceki kapanış)
    assert aligned.loc["2025-01-03", "B"] == 52.0
    assert pd.isna(aligned.loc["2025-01-01", "C"])  # geriye doldurma yok
    assert aligned.loc["2025-01-03", "C"] == 10.0


def test_run_portfolio_basic_no_cost():
    """Temel portföy getirisi: iki varlık, maliyetsiz."""
    closes = pd.DataFrame(
        {"A": [100.0, 110.0], "B": [100.0, 90.0]},
        index=pd.to_datetime(["2025-01-01", "2025-01-02"]),
    )
    # A: %10 kâr, B: %10 zarar. 0.5 ağırlık ile toplam getiri 0 olmalı.
    weights = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=closes.index)

    res = run_portfolio(closes, weights)
    np.testing.assert_allclose(res["equity"].to_numpy(), [1.0, 1.0])


def test_run_portfolio_invalid_weights():
    """Hata durumları: geçersiz ağırlıklar ve NaN fiyatlar."""
    closes = pd.DataFrame(
        {"A": [100.0, 101.0]},
        index=pd.to_datetime(["2025-01-01", "2025-01-02"]),
    )

    # Toplam mutlak ağırlık > 1
    w_bad = pd.DataFrame({"A": [1.1, 1.1]}, index=closes.index)
    with pytest.raises(ValueError, match="mutlak ağırlık 1'den büyük"):
        run_portfolio(closes, w_bad)

    # NaN ağırlık
    w_nan = pd.DataFrame({"A": [np.nan, 1.0]}, index=closes.index)
    with pytest.raises(ValueError):
        run_portfolio(closes, w_nan)

    # NaN fiyatlı varlığa ağırlık verilmesi
    closes_nan = pd.DataFrame({"A": [np.nan, 100.0]}, index=closes.index)
    w_ok = pd.DataFrame({"A": [0.5, 0.5]}, index=closes.index)
    with pytest.raises(ValueError, match="Fiyatı olmayan"):
        run_portfolio(closes_nan, w_ok)


def test_equal_weight_logic():
    """Eşit ağırlık: sadece fiyatı olan varlıklara dağılım."""
    closes = pd.DataFrame(
        {"A": [100.0, 101.0, 102.0], "B": [np.nan, 50.0, 51.0]},
        index=pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"]),
    )

    w = equal_weight(closes)
    # Gün 1: sadece A -> [1, 0]
    # Gün 2: A ve B -> [0.5, 0.5]
    np.testing.assert_allclose(w.iloc[0].to_numpy(), [1.0, 0.0])
    np.testing.assert_allclose(w.iloc[1].to_numpy(), [0.5, 0.5])


# ---------- G-2129: payları her gün hedefe geri çekmek de işlemdir ----------

def walk(seed: int, days: int = 300, assets: int = 4, vol: float = 0.02) -> pd.DataFrame:
    index = pd.bdate_range("2015-01-01", periods=days)
    moves = np.random.default_rng(seed).normal(0.0003, vol, (days, assets))
    return pd.DataFrame(100 * np.exp(np.cumsum(moves, axis=0)), index=index, columns=[f"V{i}" for i in range(assets)])


def test_pulling_the_weights_back_to_target_is_charged():
    """Elle: 50/50, biri +%10 → paylar 0,55/1,05 ve 0,50/1,05 olur; %50'ye dönmek için sermayenin %4,76'sı işlem görür."""
    closes = pd.DataFrame({"A": [100.0, 110.0], "B": [100.0, 100.0]}, index=pd.bdate_range("2025-01-01", periods=2))
    weights = pd.DataFrame(0.5, index=closes.index, columns=closes.columns)
    traded = 2 * (0.55 / 1.05 - 0.5)
    assert traded == pytest.approx(0.0476, abs=1e-4)
    for cost in (100.0, {"A": 100.0, "B": 100.0}):
        equity = run_portfolio(closes, weights, cost)["equity"]
        assert equity.tolist() == pytest.approx([0.99, 0.99 * 1.05 * (1 - 0.01 * traded)], rel=1e-14)
    one_side = run_portfolio(closes, weights, {"A": 100.0, "B": 0.0})["equity"]
    assert one_side.iloc[-1] == pytest.approx((1 - 0.005) * 1.05 * (1 - 0.01 * traded / 2), rel=1e-14)


@pytest.mark.parametrize("seed", range(12))
def test_portfolio_equals_an_account_that_counts_shares(seed):
    """Bağımsız hesap: adet ve nakit tutan hesap, her kapanışta hedef tutara gelene kadar alır ve satar."""
    rng = np.random.default_rng(seed)
    closes = walk(seed)
    targets = rng.uniform(-1 if seed % 2 else 0, 1, (len(closes), 4)) * (rng.random((len(closes), 4)) > 0.3)
    targets = targets / np.maximum(np.abs(targets).sum(axis=1, keepdims=True), 1)
    if seed % 3:  # hedef günlerce aynı kalır
        targets = targets[np.arange(len(closes)) // 20 * 20]
    cash_rate = rng.uniform(0, 0.0005, len(closes))
    rates = rng.uniform(0, 0.003, (len(closes), 4))
    capital, units = 1.0, np.zeros(4)
    curve = []
    for day, price in enumerate(closes.to_numpy()):
        if day:
            last = closes.to_numpy()[day - 1]
            # boştaki para: sermayenin pozisyonlarca (açığa satış dahil) kullanılmayan kısmı
            capital += units @ (price - last) + (capital - np.abs(units) @ last) * cash_rate[day]
        bought = targets[day] * capital - units * price
        paid = rates[day] @ np.abs(bought)
        units = targets[day] * (capital - paid) / price
        capital -= paid
        curve.append(capital)
    costs = {name: pd.Series(rates[:, at] * 1e4, index=closes.index) for at, name in enumerate(closes)}
    equity = run_portfolio(closes, pd.DataFrame(targets, closes.index, closes.columns), costs, pd.Series(cash_rate, closes.index))["equity"]
    np.testing.assert_allclose(equity, curve, rtol=1e-10)


def test_a_portfolio_held_in_one_asset_trades_nothing():
    """Sermayenin tamamı tek varlıktaysa pay kaymaz: sonuç tek sembol testiyle aynı, tabloda başka semboller olsa da."""
    closes = walk(1)
    weights = pd.DataFrame(0.0, closes.index, closes.columns)
    weights["V1"] = (np.arange(len(closes)) % 50 > 10).astype(float)
    alone = run_backtest(closes["V1"], weights["V1"], 20.0)["equity"]
    np.testing.assert_allclose(run_portfolio(closes, weights, 20.0)["equity"], alone, rtol=1e-13)


def test_strategy_and_benchmark_pay_by_the_same_rule():
    closes = walk(2)
    always = {name: pd.Series(1.0, index=closes.index) for name in closes}
    result = evaluate_candidate({name: closes[[name]].set_axis(["close"], axis=1) for name in closes}, always, 20.0)
    assert result["metrics"]["total_return"] == pytest.approx(result["benchmark"]["total_return"], rel=1e-12)
    targets = equal_weight(closes)
    free = run_portfolio(closes, targets)["equity"].iloc[-1]
    assert result["benchmark"]["total_return"] < free * (1 - 0.002) - 1 - 0.005  # yalnız ilk alım değil


@pytest.mark.parametrize("steps", [2, 7])
def test_steps_inside_the_day_are_balanced_once_at_the_close(steps):
    """Yarım günlük ve saatlik adımlarda da dengeleme günde bir kezdir; yoksa aynı pozisyon al-tuttan pahalıya gelirdi."""
    hours = pd.DataFrame(walk(3, days=200 * steps, vol=0.02 / steps ** 0.5).to_numpy())
    days = pd.bdate_range("2015-01-01", periods=200)
    offsets = CLOSE_STEP - pd.to_timedelta(np.arange(steps)[::-1], unit="h")
    hours.index = pd.DatetimeIndex([day + offset for day in days for offset in offsets])
    closes = hours.iloc[steps - 1::steps].set_axis(days)
    held = pd.DataFrame(0.25, hours.index, hours.columns)
    inside = daily_result(run_portfolio(hours, held, 30.0))["equity"].iloc[-1] / daily_result(run_portfolio(hours, held))["equity"].iloc[-1]
    daily = run_portfolio(closes, equal_weight(closes), 30.0)["equity"].iloc[-1] / run_portfolio(closes, equal_weight(closes))["equity"].iloc[-1]
    assert np.log(inside) == pytest.approx(np.log(daily), rel=0.01)
    held.iloc[1::steps, 0] = 0.0  # gün içinde hedef değişirse o adımda öder
    traded = run_portfolio(hours, held, 30.0)["equity"].iloc[-1] / run_portfolio(hours, held)["equity"].iloc[-1]
    assert np.log(traded) < np.log(inside) - 0.9 * 0.003 * 0.25 * 2 * 199


def test_ruined_portfolio_does_not_divide_by_zero():
    closes = pd.DataFrame({"A": [100.0, 200.0, 210.0], "B": [100.0, 100.0, 100.0]}, index=pd.bdate_range("2025-01-01", periods=3))
    weights = pd.DataFrame({"A": [-1.0, -1.0, -1.0], "B": 0.0}, index=closes.index)
    with np.errstate(all="raise"):
        equity = run_portfolio(closes, weights, 10.0)["equity"]
    assert equity.iloc[1:].abs().max() == 0


def test_trade_gains_include_the_cost_of_staying_at_target():
    """İşlemlerin net getirisi dengeleme maliyetini de öder; en iyi işlemler çıkarılınca sonuç iyileşmez."""
    closes = walk(4)
    weights = pd.DataFrame(0.25, closes.index, closes.columns)
    gross, net = net_trade_returns(closes, weights), net_trade_returns(closes, weights, 0.002)
    traded = np.log1p(gross) - np.log1p(net)
    lost = np.log(run_portfolio(closes, weights)["equity"].iloc[-1] / run_portfolio(closes, weights, 20.0)["equity"].iloc[-1])
    assert traded.sum() == pytest.approx(lost, rel=0.01) and lost > 0.002 * 1.5
    for seed in range(40):
        rng = np.random.default_rng(seed)
        closes = walk(seed, vol=0.03)
        held = pd.DataFrame((rng.random((15, 4)) > 0.5)[np.arange(len(closes)) // 20] / 4.0, closes.index, closes.columns)
        left, _ = without_best_trades(closes, held, 5, cost_rate=0.005)
        before, after = (run_portfolio(closes, table, 50.0)["equity"].iloc[-1] for table in (held, left))
        assert after <= before * (1 + 1e-4), seed


def test_a_single_step_inside_the_day_has_nothing_to_balance():
    """G-2243: tek satırlık saatlik tabloda hata vermez; yalnız alış maliyeti ödenir."""
    one = pd.DataFrame({"A": [10.0], "B": [20.0]}, index=pd.DatetimeIndex(["2024-01-02 15:00"]))
    result = run_portfolio(one, one * 0 + 0.5, 30.0)
    assert len(result) == 1 and result["equity"].iloc[0] == pytest.approx(0.997, abs=1e-4)
