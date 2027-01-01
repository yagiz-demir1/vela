"""G-1410: gün içinde gerçekleşen emirler (zarar kes, kâr al, takip eden stop, limitli giriş). Beklenen fiyatlar elle hesaplandı."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.orders import (DAY_END, HALT, SIGNAL, STOP, TAKE, TRAIL, emir, halted_run, held_by_day, prepared_orders,
                                run_orders)
from vela.engine.sessions import daily_result, spread_cash
from vela.ui.workshop import trade_list


def candles(rows, start="2024-01-01"):
    """Satır: (açılış, en yüksek, en düşük, kapanış)."""
    index = pd.bdate_range(start, periods=len(rows), name="date")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float).assign(volume=1000.0)


def run(prices, signal, decide="close", fresh=None, **options):
    orders = {key: options.pop(key) for key in ("stop", "kar_al", "takip", "limit", "limit_gun") if key in options}
    series = pd.Series(signal, index=prices.index, dtype=float)
    fresh = None if fresh is None else pd.Series(fresh, index=prices.index)
    return run_orders(prices, series, prepared_orders(emir(**orders), prices.index), decide, fresh=fresh, **options)


def trades(result):
    table = trade_list(result.steps, result.positions)
    return [(round(row.giris_fiyati, 6), None if np.isnan(row.cikis_fiyati) else round(row.cikis_fiyati, 6), reason)
            for row, reason in zip(table.itertuples(), result.reasons, strict=True)]


def total(result, **options):
    return daily_result(run_backtest(result.steps["close"], result.positions, **options))["equity"].iloc[-1]


FLAT = (100, 101, 99, 100)


def test_stop_fills_at_its_level_during_the_day():
    prices = candles([FLAT, (100, 101, 94, 99), (99, 120, 98, 120)])
    result = run(prices, [1, 1, 1], stop=5)
    assert trades(result) == [(100, 95, STOP)]
    assert total(result) == pytest.approx(0.95)  # sonraki yükselişte yok: yeni sinyal gelmedi
    assert total(result, cost_bps=10) == pytest.approx(0.95 * 0.999 ** 2)


def test_gap_through_the_stop_fills_at_the_open():
    result = run(candles([FLAT, (90, 92, 88, 91)]), [1, 1], stop=5)
    assert trades(result) == [(100, 90, STOP)]
    assert result.gaps == 1


def test_take_profit_fills_at_its_level_and_at_a_better_open():
    assert trades(run(candles([FLAT, (101, 112, 100, 104)]), [1, 1], kar_al=10)) == [(100, 110, TAKE)]
    assert trades(run(candles([FLAT, (115, 118, 113, 114)]), [1, 1], kar_al=10)) == [(100, 115, TAKE)]


def test_take_profit_that_is_only_touched_does_not_fill():
    assert trades(run(candles([FLAT, (101, 110, 100, 104)]), [1, 1], kar_al=10)) == [(100, None, None)]


def test_both_levels_on_one_day_count_as_the_stop_and_are_reported():
    prices = candles([FLAT, (100, 112, 94, 100)])
    worst, best = (run(prices, [1, 1], stop=5, kar_al=10, best_case=flag) for flag in (False, True))
    assert trades(worst) == [(100, 95, STOP)] and trades(best) == [(100, 110, TAKE)]
    assert worst.unclear == best.unclear == 1


def test_open_beyond_one_level_settles_the_order_of_the_day():
    """Kâr al'ın üstünde açılan gün sonradan stopa da değse belirsiz değildir."""
    result = run(candles([FLAT, (112, 113, 90, 95)]), [1, 1], stop=5, kar_al=10)
    assert trades(result) == [(100, 112, TAKE)] and result.unclear == 0


def test_short_side_mirrors_the_levels():
    assert trades(run(candles([FLAT, (100, 106, 99, 100)]), [-1, -1], stop=5)) == [(100, 105, STOP)]
    result = run(candles([FLAT, (100, 101, 88, 95)]), [-1, -1], kar_al=10)
    assert trades(result) == [(100, 90, TAKE)]
    assert total(result) == pytest.approx(1.10)


def test_trailing_stop_follows_the_best_price_until_yesterday():
    prices = candles([FLAT, (101, 120, 100, 119), (119, 119.5, 107, 111)])
    assert trades(run(prices, [1, 1, 1], takip=10)) == [(100, 108, TRAIL)]  # 120'nin yüzde 10 altı


def test_trailing_stop_uses_todays_high_only_when_the_close_proves_it():
    fell = candles([FLAT, (101, 120, 100, 107)])  # kapanış en yüksekten sonradır: 108'den geçmiş olmalı
    assert trades(run(fell, [1, 1], takip=10)) == [(100, 108, TRAIL)]
    held = candles([FLAT, (101, 120, 100, 109)])  # 100 en yüksekten önce mi sonra mı bilinmez
    assert trades(run(held, [1, 1], takip=10)) == [(100, None, None)]


def test_fixed_stop_still_works_with_a_trailing_stop():
    result = run(candles([FLAT, (100, 101, 94, 96)]), [1, 1], stop=5, takip=10)
    assert trades(result) == [(100, 95, STOP)]


def test_limit_entry_waits_for_its_price():
    prices = candles([FLAT, (100, 102, 98.5, 101), (101, 103, 97, 102), (102, 104, 101, 104)])
    result = run(prices, [1, 1, 1, 1], limit=2)
    assert trades(result) == [(98, None, None)]
    assert (result.placed, result.filled) == (1, 1)
    assert total(result) == pytest.approx(104 / 98)


def test_limit_entry_gets_a_lower_open():
    assert trades(run(candles([FLAT, (95, 99, 94, 98)]), [1, 1], limit=2)) == [(95, None, None)]


def test_limit_entry_expires_and_waits_for_a_new_signal():
    rows = [FLAT] * 3 + [(100, 101, 90, 95)]
    assert trades(run(candles(rows), [1, 1, 1, 1], limit=2, limit_gun=2)) == []
    renewed = run(candles(rows), [1, 1, 1, 1], fresh=[True, False, True, False], limit=2, limit_gun=2)
    assert trades(renewed) == [(98, None, None)] and renewed.placed == 2


def test_limit_order_is_cancelled_when_the_signal_ends():
    assert trades(run(candles([FLAT, FLAT, (95, 96, 90, 95)]), [1, 0, 0], limit=2)) == []


def test_stop_on_the_day_of_a_limit_fill():
    """98'den alındıktan sonra fiyat 88'e indi: stop (93,1) kesin çalıştı. Kâr al'ın önce olup olmadığı bilinmez."""
    result = run(candles([FLAT, (100, 115, 88, 97)]), [1, 1], limit=2, stop=5, kar_al=10)
    assert trades(result) == [(98, 93.1, STOP)] and result.unclear == 1
    above = run(candles([FLAT, (100, 115, 97, 109)]), [1, 1], limit=2, kar_al=10)
    assert trades(above) == [(98, 107.8, TAKE)]  # kapanış seviyenin üstünde: alıştan sonra geçildi
    early = run(candles([FLAT, (100, 115, 97, 99)]), [1, 1], limit=2, kar_al=10)
    assert trades(early) == [(98, None, None)] and early.unclear == 1


def test_no_new_entry_until_the_signal_is_renewed():
    rows = [FLAT, (100, 101, 94, 96), (96, 97, 95, 96), (96, 98, 95, 97)]
    assert len(trades(run(candles(rows), [1, 1, 1, 1], stop=5))) == 1
    again = run(candles(rows), [1, 1, 1, 1], fresh=[True, False, True, False], stop=5)
    assert trades(again) == [(100, 95, STOP), (96, None, None)]
    left = run(candles(rows), [1, 1, 0, 1], stop=5)
    assert trades(left) == [(100, 95, STOP), (97, None, None)]


def test_next_open_entry_is_watched_from_the_open():
    prices = candles([FLAT, (102, 103, 95, 100), FLAT])
    assert trades(run(prices, [1, 1, 1], "next_open", stop=5)) == [(102, 96.9, STOP)]
    assert trades(run(prices, [1, 0, 0], "next_open", stop=20)) == [(102, 100, SIGNAL)]


def test_day_strategy_leaves_at_the_close_and_starts_afresh_every_morning():
    prices = candles([FLAT, (100, 101, 97, 101), (101, 102, 95, 96), (96, 99, 95.5, 98)])
    result = run(prices, [1, 1, 1, 1], "day", stop=5)
    assert trades(result) == [(100, 101, DAY_END), (101, 95.95, STOP), (96, 98, DAY_END)]


def test_untouched_orders_change_nothing():
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 400)))
    opens = np.concatenate([[100], close[:-1]]) * (1 + rng.normal(0, 0.003, 400))
    prices = candles(np.column_stack([opens, np.maximum(opens, close) * 1.002, np.minimum(opens, close) * 0.998, close]))
    signal = pd.Series(np.repeat(rng.choice([-1, 0, 1], 40), 10), index=prices.index, dtype=float)
    cash = pd.Series(0.0001, index=prices.index)
    result = run(prices, signal, stop=90, kar_al=900)
    options = {"cost_bps": 7, "borrow_bps": 50}
    steps = run_backtest(result.steps["close"], result.positions, cash_returns=spread_cash(cash, result.steps.index), **options)
    plain = run_backtest(prices["close"], signal, cash_returns=cash, **options)["equity"]
    np.testing.assert_array_equal(daily_result(steps)["equity"].to_numpy(), plain.to_numpy())
    opened = run(prices, signal, "next_open", stop=90, kar_al=900)
    options.pop("borrow_bps")  # açılışta girilen gün motor gün içini, adımlar geceyi sayar
    later = run_backtest(prices["close"], signal, open_prices=prices["open"], execution="next_open", **options)["equity"]
    own = daily_result(run_backtest(opened.steps["close"], opened.positions, **options))["equity"]
    np.testing.assert_allclose(own.to_numpy(), later.to_numpy(), rtol=1e-9)


def test_copied_opens_never_give_a_better_price():
    """Çeyrek boyunca açılış kapanışın kopyasıysa boşluk bilinmez: stop kapanışın altındaki seviyeden dolmuş sayılmaz."""
    rows = [(100, 101, 99, 100), (101, 102, 98, 101)] * 10 + [(90, 100, 89, 90)]
    result = run(candles(rows), [1] * 21, stop=5)
    assert result.bad_opens == 1.0
    assert trades(result) == [(100, 90, STOP)]
    jumped = rows[:-1] + [(120, 121, 112, 120)]
    assert trades(run(candles(jumped), [1] * 21, kar_al=10)) == [(100, 110, TAKE)]


def test_locked_day_postpones_the_stop():
    """BIST hissesi tabanda açılıp tabanda kapandı: satış ertesi açılışa kalır, fiyat geri dönse de emir geçerlidir."""
    prices = candles([FLAT, (90, 90, 90, 90), (97, 98, 95, 96)])
    result = run(prices, [1, 1, 1], stop=5, limits_of="THYAO.IS")
    assert trades(result) == [(100, 97, STOP)] and result.postponed > 0
    assert trades(run(prices, [1, 1, 1], stop=5)) == [(100, 90, STOP)]


def test_size_from_risk_and_volatility():
    prices = candles([FLAT, (100, 101, 94, 96)])
    result = run(prices, [1, 1], stop=5, risk_pct=1.0)
    assert result.sizes == [pytest.approx(0.2)]
    assert total(result) == pytest.approx(0.99)
    vol = pd.Series([0.1, 0.5], index=prices.index)
    assert run(prices, [1, 1], stop=5, risk_pct=1.0, vol=vol).sizes == [pytest.approx(0.1)]
    calm = run(candles([FLAT, FLAT]), [1, 1], stop=50, vol=vol)
    assert calm.positions.tolist() == [0.1, 0.5]


def test_warming_distance_delays_the_entry():
    prices = candles([FLAT, (100, 104, 99, 103), (103, 104, 102, 103)])
    result = run(prices, [1, 1, 1], stop=pd.Series([np.nan, 5, 5], index=prices.index))
    assert trades(result) == [(103, None, None)]


def test_daily_positions_and_halt():
    prices = candles([FLAT, FLAT, (100, 101, 97, 99), FLAT])
    result = run(prices, [0, 1, 0, 0], "day", stop=2)
    assert trades(result) == [(100, 100, DAY_END)]
    held = held_by_day(result.positions)
    assert held.index.equals(prices.index) and held.tolist() == [1, 0, 0, 0]
    long = run(prices, [1, 1, 1, 1], stop=50)
    stopped = halted_run(long, prices.index[2])
    assert stopped.positions.tolist() == [1, 1, 0, 0] and stopped.reasons == [HALT]


@pytest.mark.parametrize("orders, message", [
    ({}, "boş"), ({"stop": 0.05}, "yüzde olarak"), ({"stop": 120}, "en çok"), ({"kar_al": -3}, "0'dan büyük"),
    ({"takip": "5"}, "sayı ya da pandas"), ({"limit": 1, "limit_gun": 0}, "limit_gun")])
def test_wrong_distances_are_refused(orders, message):
    with pytest.raises(ValueError, match=message):
        prepared_orders(emir(**orders), pd.bdate_range("2024-01-01", periods=3))


def test_delayed_exit_is_not_bought_back_at_the_same_price():
    # 2. gün tabandan açılır (90; stop 95 o açılışta satılamaz), gün içinde yükselir; aynı gün giriş koşulu yenilenir
    prices = candles([FLAT, (90, 97, 90, 96), (96, 98, 95, 97), (97, 98, 96, 97)])
    result = run(prices, [1, 1, 1, 1], fresh=[1, 1, 0, 0], stop=5, limits_of="THYAO.IS")
    assert result.postponed > 0 and trades(result)[0] == (100, 96, STOP)
    assert len(trade_list(result.steps, result.positions)) == len(result.reasons)


def test_halt_waits_for_an_unlocked_close():
    prices = candles([FLAT, (99, 99, 90, 90), (81, 81, 81, 81), (80, 84, 79, 83), FLAT])
    long = run(prices, [1] * 5, kar_al=50, limits_of="THYAO.IS")
    stopped = halted_run(long, prices.index[1])
    assert trades(stopped) == [(100, 83, HALT)] and stopped.postponed == 2
    free = halted_run(run(prices, [1] * 5, kar_al=50), prices.index[1])
    assert trades(free) == [(100, 90, HALT)] and free.postponed == 0


def test_counts_after_a_halt_stop_at_the_halt():
    prices = candles([FLAT, (100, 101, 97, 98), (98, 99, 90, 91), FLAT, (100, 101, 97, 98), (98, 99, 90, 91)])
    whole = run(prices, [1, 1, 1, 1, 1, 1], fresh=[1, 0, 0, 1, 0, 0], limit=2, stop=5)
    assert (whole.placed, whole.filled, len(whole.reasons)) == (2, 2, 2)
    cut = halted_run(whole, prices.index[2])
    assert (cut.placed, cut.filled, len(cut.reasons)) == (1, 1, 1)


def test_halt_forgets_the_turns_of_the_trades_it_removes():
    turn = (100, 112, 99, 101)  # gün içinde tepeden döner: takip eden stop aynı gün çalışır
    prices = candles([FLAT, FLAT, FLAT, turn, FLAT])
    whole = run(prices, [1, 0, 1, 1, 0], takip=5)
    assert whole.turns == {1: 112}
    assert halted_run(whole, prices.index[0]).turns == {}  # ikinci işlem hiç açılmadı
    assert halted_run(whole, prices.index[2]).turns == {}  # ikinci işlem dönüşten önce kapandı
    assert halted_run(whole, prices.index[3]).turns == {1: 112}


def test_volatility_size_changes_at_the_next_open_and_never_on_a_locked_close():
    prices = candles([FLAT, FLAT, (102, 103, 101, 102), (102, 103, 101, 102)])
    vol = pd.Series([1.0, 0.5, 0.5, 0.5], index=prices.index)
    later = run(prices, [1, 1, 1, 1], "next_open", stop=50, vol=vol)
    assert later.positions[pd.Timestamp("2024-01-02 12:00")] == 1.0  # 2. günün oynaklığı 3. günün açılışında uygulanır
    assert later.positions[pd.Timestamp("2024-01-03 00:00")] == 0.5
    down = candles([FLAT, (99, 99, 90, 90), (91, 93, 90, 92)])
    size = pd.Series([1.0, 0.5, 0.5], index=down.index)
    stuck = run(down, [1, 1, 1], stop=50, vol=size, limits_of="THYAO.IS")
    assert stuck.positions.tolist() == [1.0, 1.0, 0.5]


def test_stop_in_the_weekend_gap_of_a_currency_fills_at_the_next_open():
    """G-1750: kurda cumanın kapanışı pazartesinin açılışıdır ve mumun ucu onu kapsar; stop, aradaki fiyattan dolamaz."""
    rows = [FLAT] * 4 + [(100, 101, 93, 93), (93, 94, 92, 93)]  # beşinci gün cuma
    rate, stock = candles(rows), candles(rows)
    rate.attrs["kesintisiz"] = True
    assert trades(run(rate, [1] * 6, stop=5)) == [(100, 93, STOP)]
    assert trades(run(stock, [1] * 6, stop=5)) == [(100, 95, STOP)]
    seen = candles([FLAT] * 4 + [(100, 101, 92, 93), (93, 94, 92, 93)])  # dip kapanışın altında: seviye gün içinde görüldü
    seen.attrs["kesintisiz"] = True
    assert trades(run(seen, [1] * 6, stop=5)) == [(100, 95, STOP)]
    up = candles([FLAT] * 4 + [(100, 107, 99, 107), (107, 108, 106, 107)])
    up.attrs["kesintisiz"] = True
    assert trades(run(up, [-1] * 6, stop=5)) == [(100, 107, STOP)]
    midweek = candles([FLAT, (100, 101, 93, 93), (93, 94, 92, 93)])
    midweek.attrs["kesintisiz"] = True
    assert trades(run(midweek, [1] * 3, stop=5)) == [(100, 95, STOP)]


def test_the_weekend_gap_of_a_currency_fills_limits_and_profits_at_the_next_open():
    def rate(friday, monday):
        prices = candles([FLAT] * 4 + [friday, monday])
        prices.attrs["kesintisiz"] = True
        return prices

    down = rate((100, 101, 93, 93), (93, 94, 92, 93))
    signal = [0, 0, 0, 1, 1, 1]
    bought = run(down, signal, limit=3, stop=2)
    assert trades(bought)[0][0] == 93 and bought.entry_days[0] == down.index[5]  # cumada 97'den değil
    assert trades(run(down, signal, limit=3, limit_gun=1)) == []  # cumada biten emir hafta sonu boşluğuyla dolmaz
    up = rate((100, 107, 99, 107), (107, 108, 106, 107))
    assert trades(run(up, [1] * 6, kar_al=5)) == [(100, 107, TAKE)]
    both = run(rate((100, 107, 94, 107), (107, 108, 106, 107)), [1] * 6, stop=5, kar_al=5)
    assert trades(both) == [(100, 95, STOP)] and both.unclear == 0


def test_the_last_friday_of_a_currency_waits_for_the_next_open():
    """Sanal takip geçmişi o güne kadar keser: cuma son satırdır, stop seviyesinden dolmuş yazılmaz."""
    friday = candles([FLAT] * 4 + [(100, 101, 93, 93)])
    friday.attrs["kesintisiz"] = True
    assert trades(run(friday, [1] * 5, stop=5)) == [(100, None, None)]
