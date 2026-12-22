"""Faktör portföyü motoru (G-390): sıralama, dönem başı yeniden dengeleme, tutup bekleme, maliyet. Ağ yok."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.factor import binomial_chance, rebalance_days, run_rebalanced, selections, yearly_edge

DAYS = pd.bdate_range("2023-01-02", "2023-06-30")


def test_rebalance_days_are_first_trading_day_of_each_period():
    monthly = rebalance_days(DAYS, "ay")
    assert list(monthly.strftime("%Y-%m-%d")) == ["2023-01-02", "2023-02-01", "2023-03-01", "2023-04-03",
                                                  "2023-05-01", "2023-06-01"]
    assert list(rebalance_days(DAYS, "ceyrek").strftime("%Y-%m-%d")) == ["2023-01-02", "2023-04-03"]
    assert list(rebalance_days(DAYS, "yil").strftime("%Y-%m-%d")) == ["2023-01-02"]
    with pytest.raises(ValueError):
        rebalance_days(DAYS, "hafta")


def test_selection_ranks_only_members_with_a_value_and_breaks_ties_by_name():
    day = pd.Timestamp("2023-02-01")
    values = pd.DataFrame({"A": [5.0], "B": [1.0], "C": [3.0], "D": [np.nan], "E": [0.5]}, index=[day])
    members = pd.DataFrame({"A": [True], "B": [True], "C": [True], "D": [True], "E": [False]}, index=[day])
    picks = selections(values, members, n=2, lower_better=True)
    row = picks.loc[day]
    assert row["best"] == ["B", "C"]  # E üye değil, D'nin değeri yok
    assert row["worst"] == ["A", "C"]
    assert row["eligible"] == 3 and row["members"] == 4
    high = selections(values, members, n=2, lower_better=False).loc[day]
    assert high["best"] == ["A", "C"] and high["worst"] == ["B", "C"]
    tie = pd.DataFrame({"X": [1.0], "A": [1.0], "M": [2.0]}, index=[day])
    assert selections(tie, tie.notna(), n=1, lower_better=True).loc[day, "best"] == ["A"]


def test_groups_are_ranked_inside_themselves_and_merged_by_percentile():
    """G-952: ucuz görünen bankalar listenin tepesini doldurmaz; iki grup da payı kadar yer alır."""
    day = pd.Timestamp("2023-02-01")
    values = pd.DataFrame({"B1": [1.0], "B2": [2.0], **{f"S{i}": [10.0 + i] for i in range(8)}}, index=[day])
    members = values.notna()
    plain = selections(values, members, n=3, lower_better=True).loc[day]
    assert plain["best"] == ["B1", "B2", "S0"]
    split = selections(values, members, n=3, lower_better=True, groups={"B1": "Banka", "B2": "Banka"}).loc[day]
    assert split["best"] == ["S0", "S1", "B1"]  # yerler: 1/16, 3/16, 1/4
    assert split["worst"] == ["S7", "S6", "B2"]
    assert split["eligible"] == 10
    alone = selections(values, members, n=3, lower_better=True, groups={"B1": "Banka"}).loc[day]
    assert alone["best"] == plain["best"]  # tek hisselik grup ortaya sabitlenmez


def test_holdings_drift_between_rebalances_and_only_trades_are_charged():
    index = pd.bdate_range("2023-01-02", periods=5)
    closes = pd.DataFrame({"A": [100, 110, 121, 121, 121.0], "B": [100, 100, 100, 100, 100.0]}, index=index)
    targets = pd.DataFrame({"A": [0.5], "B": [0.5]}, index=[index[0]])
    result = run_rebalanced(closes, targets, cost_bps=0.0)
    # Gün içinde yeniden dengelenmez: A %21 artar, yarısı A → sermaye %10,5 artar
    assert result["equity"].iloc[-1] == pytest.approx(1.105)
    costly = run_rebalanced(closes, targets, cost_bps=100.0)
    assert costly["equity"].iloc[0] == pytest.approx(0.99)  # nakitten %100'e: %1 maliyet bir kez
    assert costly["equity"].iloc[-1] == pytest.approx(0.99 * 1.105)
    assert result.attrs["turnover"] == [pytest.approx(1.0)]


def test_rebalance_charges_only_the_changed_part_and_sells_dropped_names():
    index = pd.bdate_range("2023-01-02", periods=4)
    closes = pd.DataFrame({"A": [100, 100, 100, 100.0], "B": [100, 100, 100, 100.0]}, index=index)
    targets = pd.DataFrame({"A": [1.0, 0.0], "B": [0.0, 1.0]}, index=[index[0], index[2]])
    result = run_rebalanced(closes, targets, cost_bps=100.0)
    assert result["equity"].iloc[1] == pytest.approx(0.99)
    assert result["equity"].iloc[2] == pytest.approx(0.99 * (1 - 0.02))  # A'yı sat + B'yi al = %200 ciro
    assert result["before_trade"].iloc[2] == pytest.approx(0.99)  # dengeleme maliyetinden önce
    assert result.attrs["turnover"] == [pytest.approx(1.0), pytest.approx(2.0)]


def test_per_symbol_and_daily_costs_and_idle_cash():
    index = pd.bdate_range("2023-01-02", periods=3)
    closes = pd.DataFrame({"A": [100, 100, 100.0], "B": [100, 100, 100.0]}, index=index)
    targets = pd.DataFrame({"A": [0.5], "B": [0.0]}, index=[index[0]])
    cash = pd.Series([0.0, 0.01, 0.01], index=index)
    result = run_rebalanced(closes, targets, cost_bps={"A": pd.Series([200.0], index=[index[0]]), "B": 0.0},
                            cash_returns=cash)
    start = 1 - 0.5 * 0.02
    assert result["equity"].iloc[0] == pytest.approx(start)  # maliyetten sonra yarısı A, yarısı nakit
    assert result["equity"].iloc[-1] == pytest.approx(start * 0.5 + start * 0.5 * 1.01 ** 2)
    with pytest.raises(ValueError):
        run_rebalanced(closes, targets, cost_bps={"A": 1.0})


def test_weight_on_a_symbol_without_price_is_rejected():
    index = pd.bdate_range("2023-01-02", periods=3)
    closes = pd.DataFrame({"A": [np.nan, 100, 100.0], "B": [100, 100, 100.0]}, index=index)
    with pytest.raises(ValueError):
        run_rebalanced(closes, pd.DataFrame({"A": [1.0], "B": [0.0]}, index=[index[0]]), cost_bps=0.0)


def test_binomial_chance_is_two_sided_and_one_for_even_split():
    assert binomial_chance(5, 10) == pytest.approx(1.0)
    assert binomial_chance(10, 10) == pytest.approx(2 * 0.5 ** 10)
    assert binomial_chance(0, 10) == pytest.approx(2 * 0.5 ** 10)
    assert binomial_chance(0, 0) is None


def test_yearly_edge_range_covers_zero_for_noise_and_not_for_a_steady_gain():
    noise = np.random.default_rng(3).normal(0, 0.02, 120)
    flat = yearly_edge(noise - noise.mean(), 12)
    assert flat["annual"] == pytest.approx(0) and flat["low"] < 0 < flat["high"]
    steady = yearly_edge(0.01 + (noise - noise.mean()) / 10, 12)
    assert steady["annual"] == pytest.approx(np.expm1(0.12)) and steady["low"] > 0
    assert yearly_edge(noise[:59], 12) is None  # beş yıldan kısa: aralık güvenilir değil


@pytest.mark.parametrize("years", [5, 14])
def test_yearly_edge_range_excludes_zero_rarely_when_there_is_no_edge(years):
    rng = np.random.default_rng(0)
    ranges = [yearly_edge(rng.normal(0, 0.02, 12 * years), 12) for _ in range(1000)]
    assert np.mean([not item["low"] < 0 < item["high"] for item in ranges]) < 0.09
