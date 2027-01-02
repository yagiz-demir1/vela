"""G-2315: Uzun Vade sepetinin fiyat tablosu (para birimi, ortak dönem, tatil, biten varlık)."""

import pandas as pd
import pytest

from vela.data.loader import UNFINISHED
from vela.research.basket_history import beside, load


def _frame(days, closes):
    return pd.DataFrame({"close": [float(value) for value in closes]}, index=pd.DatetimeIndex(days))


def _reader(frames):
    return lambda symbol: frames[symbol]


WEEK = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]


def test_prices_are_converted_with_the_rate_of_the_day_also_on_a_holiday():
    read = _reader({"EUNL.DE": _frame(WEEK, [100, 101, 102, 103]), "AAPL": _frame([WEEK[0], WEEK[1], WEEK[3]], [200, 210, 220]),
                    "EURUSD=X": _frame(WEEK, [1.0, 1.25, 2.0, 1.1])})
    prices = load(["EUNL.DE", "AAPL"], "EUR", read)
    assert prices.closes["EUNL.DE"].tolist() == [100, 101, 102, 103]
    assert prices.closes["AAPL"].tolist() == pytest.approx([200, 168, 105, 200])  # 4 Ocak: son fiyat 210, günün kuru 2
    assert prices.open_days.tolist() == [True, True, False, True]


def test_period_starts_with_the_youngest_asset_and_its_rate():
    read = _reader({"EUNL.DE": _frame(WEEK[1:], [1, 1, 1]), "THYAO.IS": _frame(WEEK, [30, 30, 30, 30]),
                    "USDTRY=X": _frame(WEEK[2:], [30, 30]), "EURUSD=X": _frame(WEEK, [1, 1, 1, 1])})
    prices = load(["EUNL.DE", "THYAO.IS"], "EUR", read)
    assert prices.youngest == "THYAO.IS" and prices.starts["EUNL.DE"] == pd.Timestamp(WEEK[1])
    assert prices.closes.index.tolist() == [pd.Timestamp(WEEK[2]), pd.Timestamp(WEEK[3])] and prices.ended is None
    assert prices.closes["THYAO.IS"].tolist() == pytest.approx([1, 1])


def test_later_start_waits_for_a_common_open_day():
    read = _reader({"EUNL.DE": _frame(WEEK, [1, 2, 3, 4]), "SXR8.DE": _frame([WEEK[0], WEEK[3]], [5, 6])})
    prices = load(["EUNL.DE", "SXR8.DE"], "EUR", read)
    assert prices.since(pd.Timestamp(WEEK[1])).closes.index[0] == pd.Timestamp(WEEK[3])
    with pytest.raises(ValueError, match="fiyat yok"):
        prices.since(pd.Timestamp("2025-01-01"))


def test_calculation_ends_when_an_asset_leaves_the_exchange():
    days = pd.bdate_range("2024-01-02", "2024-03-29")
    read = _reader({"EUNL.DE": _frame(days, range(1, len(days) + 1)), "SAP.DE": _frame(days[:20], [5] * 20)})
    prices = load(["EUNL.DE", "SAP.DE"], "EUR", read)
    assert prices.ended == "SAP.DE" and prices.closes.index[-1] == days[19]
    late = _reader({"EUNL.DE": _frame(days[30:], [1] * (len(days) - 30)), "SAP.DE": _frame(days[:20], [5] * 20)})
    with pytest.raises(ValueError, match="ortak dönemi yok"):
        load(["EUNL.DE", "SAP.DE"], "EUR", late)


def test_unfinished_day_is_not_used():
    frame = _frame(WEEK, [1, 2, 3, 99])
    frame.attrs[UNFINISHED] = WEEK[3]
    assert load(["EUNL.DE"], "EUR", _reader({"EUNL.DE": frame})).closes.index[-1] == pd.Timestamp(WEEK[2])


def test_missing_prices_and_unknown_currency_are_named():
    read = _reader({"EUNL.DE": _frame([], [])})
    with pytest.raises(ValueError, match="EUNL.DE için fiyat yok"):
        load(["EUNL.DE"], "EUR", read)
    with pytest.raises(ValueError, match="Bilinmeyen para birimi"):
        load(["EUNL.DE"], "GBP", read)


def test_unfinished_exchange_rate_is_not_used():
    rate = _frame(WEEK, [1.0, 1.0, 1.0, 5.0])
    rate.attrs[UNFINISHED] = WEEK[3]
    prices = load(["AAPL"], "EUR", _reader({"AAPL": _frame(WEEK, [10, 10, 10, 10]), "EURUSD=X": rate}))
    assert prices.closes["AAPL"].tolist() == pytest.approx([10, 10, 10, 10])


def test_compared_fund_follows_the_rate_on_its_own_holiday():
    read = _reader({"EUNL.DE": _frame([WEEK[0], WEEK[2]], [100, 100]), "EURUSD=X": _frame(WEEK, [1.0, 1.1, 1.2, 1.3])})
    found, first = beside("EUNL.DE", "USD", read, pd.DatetimeIndex(WEEK[:3]))
    assert found.tolist() == pytest.approx([100, 110, 120]) and first == pd.Timestamp(WEEK[0])


def test_compared_fund_with_stale_prices_is_refused():
    days = pd.bdate_range("2024-01-02", "2024-03-29")
    with pytest.raises(ValueError, match="güncel değil"):
        beside("EUNL.DE", "EUR", _reader({"EUNL.DE": _frame(days[:20], [5] * 20)}), days)


def test_stale_exchange_rate_is_named_also_on_one_side_of_a_cross_rate():
    days = pd.bdate_range("2024-01-02", "2024-03-29")
    fresh, old = _frame(days, [2] * len(days)), _frame(days[:20], [2] * 20)
    assert len(load(["THYAO.IS"], "EUR", _reader({"THYAO.IS": fresh, "USDTRY=X": fresh, "EURUSD=X": fresh})).closes) == len(days)
    for stale in ("USDTRY=X", "EURUSD=X"):
        read = _reader({"THYAO.IS": fresh, "USDTRY=X": fresh, "EURUSD=X": fresh, stale: old})
        with pytest.raises(ValueError, match=f"{stale} kuru güncel değil"):
            load(["THYAO.IS"], "EUR", read)
