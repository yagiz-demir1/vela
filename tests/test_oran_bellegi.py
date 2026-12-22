"""G-1002: finansal oranların dönem özetleri her istekte yeniden hesaplanmaz; girdilerden biri değişince hesaplanır."""

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from vela.data import fundamentals_pit as pit
from vela.data import macro


def tufe(monthly: float) -> None:
    months = pd.date_range("2020-01-01", "2026-12-01", freq="MS")
    macro.save_series("tufe_tr", pd.DataFrame({
        "period": months, "value": 100 * (1 + monthly) ** np.arange(len(months)), "published": months + pd.Timedelta(days=35)}))


def make_records(scale: float = 1.0) -> list[dict]:
    """2019'dan 2026'ya çeyrekler; enflasyon muhasebesi yapmayan BIST şirketi gibi (büyüme TÜFE ile arındırılır)."""
    records = []
    for number, end in enumerate(pd.date_range("2019-03-31", "2026-09-30", freq="QE")):
        size = scale * (100.0 + 7 * number)
        records.append({"end": end.date().isoformat(), "kind": "Q", "basis": "yasal_sure",
                        "available": (end + pd.Timedelta(days=60)).date().isoformat(),
                        "values": {"revenue": size, "net_income": size / 10, "equity": size * 3, "shares": 10.0,
                                   "total_assets": size * 5}})
    return records


@pytest.fixture
def prices():
    index = pd.bdate_range("2020-01-01", "2026-12-01", name="date")
    close = pd.Series(np.linspace(10, 40, len(index)), index=index)
    return pd.DataFrame({"close": close, "raw_close": close * 2})


@pytest.fixture
def state_calls(monkeypatch):
    calls = []
    original = pit.state_at
    monkeypatch.setattr(pit, "state_at", lambda *args, **kwargs: calls.append(args[1]) or original(*args, **kwargs))
    return calls


def test_second_request_does_not_summarize_the_periods_again(prices, state_calls):
    first = pit.on_bars(make_records(2.0), prices)
    assert state_calls
    state_calls.clear()
    pd.testing.assert_frame_equal(pit.on_bars(make_records(2.0), prices), first)
    assert state_calls == []


def test_new_prices_use_the_remembered_periods_but_give_new_ratios(prices, state_calls):
    records = make_records(3.0)
    first = pit.on_bars(records, prices)
    state_calls.clear()
    doubled = pit.on_bars(records, prices * 2)
    assert state_calls == []
    np.testing.assert_allclose(doubled["fin_fk"], first["fin_fk"] * 2)


def test_corrected_records_are_summarized_again(prices):
    records = make_records(4.0)
    before = pit.on_bars(records, prices)
    corrected = deepcopy(records)
    corrected[-2]["values"]["net_income"] *= 2
    assert pit.on_bars(corrected, prices)["fin_fk"].iloc[-1] < before["fin_fk"].iloc[-1]
    pd.testing.assert_frame_equal(pit.on_bars(records, prices), before)


def test_new_inflation_file_changes_the_real_growth(prices):
    tufe(0.01)
    low = pit.on_bars(make_records(5.0), prices)["fin_satis_buyume"].iloc[-1]
    tufe(0.04)
    high = pit.on_bars(make_records(5.0), prices)["fin_satis_buyume"].iloc[-1]
    assert high < low


def test_nominal_and_real_growth_are_kept_apart(prices):
    tufe(0.02)
    records = make_records(6.0)
    real = pit.on_bars(records, prices)["fin_satis_buyume"].iloc[-1]
    nominal = pit.on_bars(records, prices, real_growth=False)["fin_satis_buyume"].iloc[-1]
    assert real < nominal


def test_ratios_computed_while_the_inflation_file_was_unreadable_are_not_kept(prices, monkeypatch):
    tufe(0.02)
    records = make_records(7.0)
    original = macro.load_series

    def locked(*args, **kwargs):
        raise ValueError("dosya kilitli")

    monkeypatch.setattr(macro, "load_series", locked)
    assert np.isnan(pit.on_bars(records, prices)["fin_satis_buyume"].iloc[-1])
    monkeypatch.setattr(macro, "load_series", original)
    assert np.isfinite(pit.on_bars(records, prices)["fin_satis_buyume"].iloc[-1])
