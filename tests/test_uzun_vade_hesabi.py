"""G-2314: Uzun Vade sepetinin hesabı. Beklenen sayılar elle ya da başka yoldan bulunur."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.factor import rebalance_days, run_rebalanced
from vela.engine.long_term import first_days, money_weighted, risk, simulate, summary

HALF = {"A": 0.5, "B": 0.5}


def _walk(days, seed=1, names=("A", "B")):
    steps = np.random.default_rng(seed).normal(0.0004, 0.012, (len(days), len(names)))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=days, columns=list(names))


def test_monthly_money_by_hand():
    """Üç ay, 100'er: fiyat 10 → 20 → 10. Adet 10 + 5 + 10 = 25, son değer 250."""
    days = pd.DatetimeIndex(["2024-01-02", "2024-01-15", "2024-02-01", "2024-03-01"])
    closes = pd.DataFrame({"A": [10.0, 12.0, 20.0, 10.0]}, index=days)
    history = simulate(closes, {"A": 1.0}, initial=0, monthly=100, rebalance="ceyrek")
    assert history.table["value"].tolist() == pytest.approx([100, 120, 300, 250])
    assert history.table["paid"].tolist() == [100, 100, 200, 300]
    assert history.table["index"].tolist() == pytest.approx([1, 1.2, 2, 1])  # sepet başladığı yerde, yatıran 50 zararda
    assert history.flows.index.tolist() == [days[0], days[2], days[3]]


def test_initial_money_then_monthly_from_the_next_month():
    days = pd.bdate_range("2024-01-10", "2024-03-29")
    history = simulate(pd.DataFrame({"A": 5.0}, index=days), {"A": 1.0}, initial=1000, monthly=50, rebalance="yil")
    assert history.flows.to_dict() == {days[0]: 1000, pd.Timestamp("2024-02-01"): 50, pd.Timestamp("2024-03-01"): 50}
    assert history.table["value"].iloc[-1] == pytest.approx(1100)


@pytest.mark.parametrize("every", ["ay", "ceyrek", "yil"])
def test_without_monthly_money_equals_the_existing_rebalancing_engine(every):
    days = pd.bdate_range("2019-02-04", "2023-06-30")
    closes = _walk(days)
    costs = {"A": 10.0, "B": 20.0}
    targets = pd.DataFrame(0.5, index=days[:1].union(rebalance_days(days, every)), columns=["A", "B"])
    expected = run_rebalanced(closes, targets, costs)["equity"]
    ours = simulate(closes, HALF, initial=1000, monthly=0, rebalance=every, cost_bps=costs).table
    assert ours["value"].to_numpy() / 1000 == pytest.approx(expected.to_numpy(), rel=1e-9)
    assert ours["index"].to_numpy() == pytest.approx(expected.to_numpy(), rel=1e-9)


def test_cost_of_a_monthly_purchase_and_of_a_rebalance():
    days = pd.DatetimeIndex(["2024-01-02", "2024-02-01", "2024-04-01"])
    closes = pd.DataFrame({"A": [10.0, 10.0, 30.0], "B": [10.0, 10.0, 10.0]}, index=days)
    history = simulate(closes, HALF, initial=0, monthly=100, rebalance="ceyrek", cost_bps=100)
    # 1 ve 2. ay 1'er; nisanda A 297, B 99 → para eklenince 496, hedef 248'er: 49 satım + 149 alım = 1,98
    assert history.costs == pytest.approx(1 + 1 + 1.98)
    assert history.table["value"].iloc[-1] == pytest.approx(496 - 1.98)
    assert history.held.tolist() == pytest.approx([(496 - 1.98) / 2] * 2)


def test_time_weighted_return_does_not_depend_on_the_size_of_the_payments():
    days = pd.bdate_range("2018-01-02", "2022-12-30")
    closes = _walk(days, seed=5)[["A"]]
    small, large = (simulate(closes, {"A": 1.0}, initial=1000, monthly=monthly, rebalance="yil").table["index"]
                    for monthly in (0, 5000))
    assert small.to_numpy() == pytest.approx(large.to_numpy())
    assert small.to_numpy() == pytest.approx((closes["A"] / closes["A"].iloc[0]).to_numpy())


def test_money_weighted_return_finds_the_rate_of_a_savings_account():
    """Yılda %6 kazanan hesap: her ödeme kendi süresi kadar büyür; bulunan oran %6 olmalı."""
    end = pd.Timestamp("2030-01-01")
    flows = pd.Series(100.0, index=pd.date_range("2020-01-01", periods=60, freq="MS"))
    for rate in (0.06, -0.2, 3.0):
        final = sum(100 * (1 + rate) ** ((end - day).days / 365.25) for day in flows.index)
        assert money_weighted(flows, final, end) == pytest.approx(rate, abs=1e-9)
    assert money_weighted(flows[:3], 320, pd.Timestamp("2020-10-01")) is None  # bir yıldan kısa


def test_single_payment_gives_the_same_two_returns():
    days = pd.bdate_range("2015-01-02", "2024-12-31")
    numbers = summary(simulate(_walk(days), HALF, initial=5000, monthly=0, rebalance="ceyrek", cost_bps=10))
    assert numbers["money_weighted"] == pytest.approx(numbers["time_weighted"], abs=1e-9)
    assert numbers["paid"] == 5000 and numbers["gain"] == pytest.approx(numbers["final"] - 5000)


def test_drawdown_is_not_hidden_by_new_money():
    days = pd.DatetimeIndex(["2024-01-02", "2024-02-01", "2024-03-01"])
    closes = pd.DataFrame({"A": [100.0, 50.0, 50.0]}, index=days)
    history = simulate(closes, {"A": 1.0}, initial=100, monthly=1000, rebalance="yil")
    assert history.table["value"].is_monotonic_increasing and summary(history)["max_drawdown"] == pytest.approx(-0.5)


def test_first_days_wait_for_every_market_to_open():
    days = pd.bdate_range("2024-01-01", "2024-02-29")
    usable = ~np.isin(days, pd.DatetimeIndex(["2024-01-01", "2024-02-01", "2024-02-02"]))
    assert first_days(days, "ay", usable).tolist() == [pd.Timestamp("2024-01-02"), pd.Timestamp("2024-02-05")]
    assert first_days(days, "ay", np.zeros(len(days), bool)).tolist() == [days[0], pd.Timestamp("2024-02-01")]  # para atlanmaz


def test_risk_shares_of_two_independent_assets():
    """Oynaklığı iki kat olan varlık, eşit payda riskin 4/5'ini taşır."""
    days = pd.date_range("2020-01-03", periods=157, freq="W-FRI")
    turn = np.tile([1, 1, -1, -1], 39)
    other = np.tile([1, -1], 78)
    returns = np.vstack([np.zeros(2), np.column_stack([0.02 * turn, 0.01 * other])])
    found = risk(pd.DataFrame(100 * np.cumprod(1 + returns, axis=0), index=days, columns=["A", "B"]), HALF)
    assert found["share"].tolist() == pytest.approx([0.8, 0.2]) and found["share"].sum() == pytest.approx(1)
    assert found["related"].loc["A", "B"] == pytest.approx(0, abs=1e-12) and found["weeks"] == 156
    assert found["volatility"] == pytest.approx(np.sqrt(0.25 * (0.02 ** 2 + 0.01 ** 2) * 52 * 156 / 155))


def test_short_history_gives_no_risk():
    assert risk(_walk(pd.bdate_range("2024-01-01", "2024-10-01")), HALF) is None


@pytest.mark.parametrize("change", [{"initial": 0, "monthly": 0}, {"initial": -1, "monthly": 5}, {"rebalance": "gun"}])
def test_wrong_inputs_are_refused(change):
    closes = _walk(pd.bdate_range("2024-01-01", "2024-06-01"))
    with pytest.raises(ValueError):
        simulate(closes, HALF, **{"initial": 100, "monthly": 10, "rebalance": "ay", **change})
    with pytest.raises(ValueError):
        simulate(closes, {"A": 0.5, "B": 0.4}, initial=1, monthly=0, rebalance="ay")


def test_no_rate_is_written_when_the_last_payment_is_larger_than_the_value():
    days = pd.to_datetime(["2020-01-01", "2022-01-03"])
    assert money_weighted(pd.Series([1000.0, 100.0], index=days), 99.0, days[-1]) is None
    assert money_weighted(pd.Series([1000.0, 100.0], index=days), 101.0, days[-1]) < -0.9
