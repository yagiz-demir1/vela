"""G-2319: Uzun Vade hesabının ikinci, bağımsız yolu. Motor tutarlarla çalışır; burada adetlerle, kesirli sayılarla (Fraction)
ve takvimi elle yürüyen bir döngüyle aynı sonuç aranır. Bu dosya motorun hiçbir yardımcısını kullanmaz."""

from datetime import date, timedelta
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from vela.engine.long_term import money_weighted, risk, simulate, summary


def _group(day: date, every: str) -> tuple:
    return {"ay": (day.year, day.month), "ceyrek": (day.year, (day.month - 1) // 3), "yil": (day.year,)}[every]


def by_units(days, prices, shares, initial, monthly, every, cost):
    """(günlük değerler, ödemeler, maliyet toplamı). Dengelemede maliyet, hedefe göre alınıp satılan tutardan."""
    units = [Fraction(0)] * len(shares)
    values, payments, spent = [], [], Fraction(0)
    for at, day in enumerate(days):
        price = prices[at]
        first = at == 0
        new_month = not first and _group(day, "ay") != _group(days[at - 1], "ay")
        new_period = first or _group(day, every) != _group(days[at - 1], every)
        money = (initial if initial else monthly) if first else monthly if new_month else 0
        if money:
            payments.append((day, money))
        if new_period:
            capital = sum(u * p for u, p in zip(units, price)) + money
            fee = sum(abs(s * capital - u * p) * c for s, u, p, c in zip(shares, units, price, cost))
            units = [s * (capital - fee) / p for s, p in zip(shares, price)]
            spent += fee
        elif money:
            units = [u + s * money * (1 - c) / p for u, s, p, c in zip(units, shares, price, cost)]
            spent += sum(s * money * c for s, c in zip(shares, cost))
        values.append(sum(u * p for u, p in zip(units, price)))
    return values, payments, spent


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10 ** 6), count=st.integers(1, 4), every=st.sampled_from(["ay", "ceyrek", "yil"]),
       initial=st.sampled_from([0, 1000, 25000]), monthly=st.sampled_from([50, 400]), start=st.dates(date(2015, 1, 1), date(2018, 12, 31)))
def test_amounts_and_units_give_the_same_money(seed, count, every, initial, monthly, start):
    rng = np.random.default_rng(seed)
    days = [day for day in (start + timedelta(days=n) for n in range(500)) if day.weekday() < 5]
    prices = [[Fraction(int(value), 100) for value in row] for row in
              5000 * np.exp(np.cumsum(rng.normal(0, 0.03, (len(days), count)), axis=0)) + 1]
    parts = [int(part) for part in rng.integers(1, 20, count)]
    shares = [Fraction(part, sum(parts)) for part in parts]
    bps = [int(value) for value in rng.integers(0, 60, count)]
    values, payments, spent = by_units(days, prices, shares, initial, monthly, every, [Fraction(value, 10000) for value in bps])
    names = [f"V{i}" for i in range(count)]
    closes = pd.DataFrame([[float(value) for value in row] for row in prices], index=pd.DatetimeIndex(days), columns=names)
    found = simulate(closes, dict(zip(names, map(float, shares))), initial=initial, monthly=monthly, rebalance=every,
                     cost_bps=dict(zip(names, map(float, bps))))
    assert found.table["value"].to_numpy() == pytest.approx([float(value) for value in values], rel=1e-9)
    assert [(day.date(), money) for day, money in found.flows.items()] == payments
    assert found.costs == pytest.approx(float(spent), rel=1e-9, abs=1e-9)
    # Para ağırlıklı oran: bugünkü değer denklemi sıfırlanır (motor geleceğe büyüterek arar).
    rate = summary(found)["money_weighted"]
    today = sum(money / (1 + rate) ** ((day - days[0]).days / 365.25) for day, money in payments)
    assert float(values[-1]) / (1 + rate) ** ((days[-1] - days[0]).days / 365.25) == pytest.approx(today, rel=1e-6)


def test_risk_share_is_what_the_volatility_loses_when_the_share_shrinks():
    """Risk payı formülle bulunur; burada payı azıcık değiştirip oynaklığın ne kadar değiştiğine bakılır (Euler)."""
    days = pd.bdate_range("2020-01-01", "2023-12-29")
    steps = np.random.default_rng(3).normal(0, 0.01, (len(days), 3)) @ np.array([[1, 0.5, 0], [0, 1, -0.4], [0, 0, 0.3]])
    closes = pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=days, columns=["A", "B", "C"])
    shares = np.array([0.5, 0.3, 0.2])
    weekly = closes.groupby(pd.PeriodIndex(days, freq="W-FRI")).last().pct_change().iloc[1:].iloc[-156:].to_numpy()

    def volatility(plan):
        return float(np.std(weekly @ plan, ddof=1) * np.sqrt(52))

    found = risk(closes, dict(zip("ABC", shares)))
    assert found["volatility"] == pytest.approx(volatility(shares))
    for i, name in enumerate("ABC"):
        nudge = np.eye(3)[i] * 1e-6
        slope = (volatility(shares + nudge) - volatility(shares - nudge)) / 2e-6
        assert found["share"][name] == pytest.approx(shares[i] * slope / volatility(shares), rel=1e-6)


def test_known_annuity():
    """Ders kitabı: 10 yıl her yıl başı 1000, yıl sonunda 13.971,64 → %6."""
    days = pd.DatetimeIndex([pd.Timestamp("2010-01-01") + pd.Timedelta(days=365.25 * year) for year in range(10)])
    assert money_weighted(pd.Series(1000.0, index=days), 13971.64, pd.Timestamp("2010-01-01") + pd.Timedelta(days=3652.5)) == pytest.approx(0.06, abs=2e-5)  # günler tam sayıya yuvarlanır
