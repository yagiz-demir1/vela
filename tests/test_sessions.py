"""G-970: gün içi, gecelik ve açılış stratejileri. Beklenen sonuçlar elle hesaplandı."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.sessions import daily_result, day_trades, half_days, held_days, usable_opens
from vela.research.evaluate import evaluate_candidate
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_grid, run_strategy_code_many
from vela.ui.workshop import trade_list
from vela.web.assumptions import Assumptions
from vela.web.portfolio_measure import evaluate_universe

GAP = '@strateji(ad="Boşluk", parametreler={"d": 0.02}, zaman="gun_ici")\ndef b(f, g, p):\n    return f.open < f.dun.close * (1 - p.d)\n'
NIGHT = '@strateji(ad="Gece", zaman="gecelik")\ndef n(f, g, p):\n    return f.close > 0\n'
OPEN = '@strateji(ad="Açılış", zaman="acilis")\ndef a(f, g, p):\n    return f.open > f.dun.close, f.open < f.dun.close\n'


def frame(opens, closes, start="2024-01-01"):
    index = pd.bdate_range(start, periods=len(closes), name="date")
    opens, closes = np.array(opens, dtype=float), np.array(closes, dtype=float)
    return pd.DataFrame({"open": opens, "high": np.fmax(opens, closes) * 1.01, "low": np.fmin(opens, closes) * 0.99,
                         "close": closes, "volume": 1000.0}, index=index)


def noisy(n=700, seed=1):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, n)))
    opens = np.concatenate([[100.0], close[:-1]]) * (1 + rng.normal(0, 0.012, n))
    return frame(opens, close, "2019-01-01")


PRICES = frame([100, 95, 104, 110], [100, 98, 105, 100])


def equity(prices, signal, timing, **options):
    steps, positions, _ = half_days(prices, pd.Series(signal, index=prices.index), timing)
    return daily_result(run_backtest(steps["close"], positions, **options))["equity"], positions, steps


def test_intraday_earns_open_to_close_of_the_same_day_and_pays_twice():
    result, positions, _ = equity(PRICES, [0, 1, 0, 1], "gun_ici", cost_bps=10)
    cost = 0.999 ** 2
    assert result.tolist() == pytest.approx([1, 98 / 95 * cost, 98 / 95 * cost, 98 / 95 * 100 / 110 * cost ** 2])
    assert positions.tolist() == [0, 0, 1, 0, 0, 0, 1, 0]


def test_overnight_earns_close_to_next_open_only():
    result, _, _ = equity(PRICES, [1, 1, 0, 0], "gecelik")
    assert result.tolist() == pytest.approx([1, 0.95, 0.95 * 104 / 98, 0.95 * 104 / 98])


def test_open_strategy_trades_at_the_same_open_and_carries():
    result, _, _ = equity(PRICES, [0, 1, 1, 0], "acilis")
    assert result.tolist() == pytest.approx([1, 98 / 95, 105 / 95, 110 / 95])


def test_short_overnight_pays_borrow_and_intraday_does_not():
    night, _, _ = equity(PRICES, [-1, 0, 0, 0], "gecelik", borrow_bps=3650)
    assert night.iloc[-1] == pytest.approx(1.05 * (1 - 0.001))
    day, _, _ = equity(PRICES, [0, -1, 0, 0], "gun_ici", borrow_bps=3650)
    assert day.iloc[-1] == pytest.approx(1 - (98 / 95 - 1))


def test_missing_open_means_no_trade_and_carried_position_keeps_the_day():
    prices = PRICES.copy()
    prices.iloc[2, 0] = 0.0
    assert equity(prices, [0, 0, 1, 0], "gun_ici")[0].iloc[-1] == 1
    assert equity(prices, [0, 1, 0, 0], "gecelik")[0].iloc[-1] == 1  # çıkılacak açılış yok: girilmez
    held = equity(prices, [0, 1, 0, 0], "acilis")[0]  # 3. günün açılışında satılamaz, 4. günün açılışında satılır
    assert held.tolist() == pytest.approx([1, 98 / 95, 105 / 95, 110 / 95])


def test_quarters_whose_opens_copy_the_close_are_not_traded():
    prices = noisy(260)
    bad = prices.index.quarter == 2
    copied = prices.copy()
    copied.loc[bad, "open"] = copied.loc[bad, "close"]
    copied["high"], copied["low"] = copied[["open", "close"]].max(axis=1) + 1, copied[["open", "close"]].min(axis=1) - 1
    opens = usable_opens(copied)
    assert opens[bad].isna().all() and opens[~bad].notna().all()
    stale = prices.copy()  # FTSE gibi: açılış dünkü kapanışın kopyası
    stale["open"] = stale["close"].shift(1).fillna(100.0)
    assert usable_opens(stale).isna().all()
    assert usable_opens(prices).notna().all()


def test_cut_period_judges_opens_from_the_whole_history():
    """Çeyreğin son günlerinden başlayan dönemde de kopya açılış tanınır; ilk günün tavanı önceki kapanışla ölçülür."""
    prices = noisy(260)
    bad = prices.index.quarter == 2
    prices.loc[bad, "open"] = prices.loc[bad, "close"]
    late = prices[prices.index >= prices.index[bad][-6]]
    signal = pd.Series(1, index=late.index)
    _, positions, _ = half_days(late, signal, "gun_ici", history=prices)
    copied = np.repeat(late.index.quarter == 2, 2)
    assert positions[copied].sum() == 0 and positions[~copied].sum() > 0


def test_close_only_data_has_no_usable_open():
    prices = noisy(260)
    for column in ("open", "high", "low"):
        prices[column] = prices["close"]
    assert usable_opens(prices).isna().all()


def test_price_limit_blocks_the_buy_at_a_locked_open():
    prices = frame([100, 110, 112, 112], [100, 105, 112, 112])
    prices.iloc[1, 1] = 110.0  # açılış = en yüksek ve +%10: tavan
    signal = pd.Series([0, 1, 0, 0], index=prices.index)
    assert half_days(prices, signal, "gun_ici", "GARAN.IS")[1].abs().sum() == 0
    assert half_days(prices, signal, "gun_ici", "GARAN.IS")[2] == 1
    assert half_days(prices, signal, "gun_ici", "AAPL")[1].abs().sum() == 1


def test_trades_are_listed_with_open_and_close_prices():
    _, positions, steps = equity(PRICES, [0, 1, 0, 1], "gun_ici")
    trades = day_trades(trade_list(steps, positions), PRICES.index)
    assert trades["giris_fiyati"].tolist() == [95, 110] and trades["cikis_fiyati"].tolist() == [98, 100]
    assert (trades["giris_tarihi"] == trades["cikis_tarihi"]).all() and trades["gun"].tolist() == [0, 0]
    assert held_days(positions).tolist() == [1, 0, 1, 0]  # önceki kapanıştan sonra tutulan


# --- Strateji kodu ---


def test_gap_code_uses_yesterdays_close_and_todays_open():
    strategy = compile_strategy(GAP)
    assert strategy.timing == "gun_ici"
    assert strategy.positions(PRICES).tolist() == [0, 1, 0, 0]
    assert lookahead_dates(strategy, strategy.prepared(noisy())) == []


@pytest.mark.parametrize("expression, wanted", [
    ("f.close > 0", "f.dun.close"), ("f.high > 0", "f.dun.high"), ("f.volume > 0", "f.dun.volume"),
    ("f.haftalik.close > 0", "f.dun.haftalik"), ("f.open > g.sma(20)", "g.dun.sma")])
def test_open_decision_cannot_read_the_rest_of_the_day(expression, wanted):
    code = f'@strateji(ad="x", zaman="gun_ici")\ndef x(f, g, p):\n    return {expression}\n'
    with pytest.raises(ValueError, match="henüz bilinmez") as error:
        compile_strategy(code).positions(noisy(60))
    assert wanted in str(error.value)


def test_yesterday_shifted_back_is_reported_as_lookahead():
    code = '@strateji(ad="x", zaman="gun_ici")\ndef x(f, g, p):\n    return f.dun.close.shift(-1) > f.open\n'
    strategy = compile_strategy(code)
    assert lookahead_dates(strategy, noisy())


def test_yesterday_values_match_the_shifted_series_in_every_timing():
    prices = noisy(300)
    code = ('@strateji(ad="x")\ndef x(f, g, p):\n'
            '    ok = f.dun.close.equals(f.close.shift(1)) and g.dun.sma(20).equals(g.sma(20).shift(1))\n'
            '    ok = ok and f.dun.haftalik.close.equals(f.haftalik.close.shift(1))\n'
            '    ok = ok and g.haftalik.dun.sma(5).equals(g.haftalik.sma(5).shift(1))\n'
            '    return f.close > (0 if ok else 1e9), f.close < 0\n')
    assert compile_strategy(code).positions(prices).all()


def test_wrong_timing_and_wrong_return_have_clear_messages():
    with pytest.raises(ValueError, match="zaman şunlardan biri"):
        compile_strategy(GAP.replace("gun_ici", "sabah"))
    pair = GAP.replace("(1 - p.d)", "(1 - p.d), f.open > 0")
    with pytest.raises(ValueError, match="tek koşul"):
        compile_strategy(pair).positions(PRICES)


def test_only_callers_that_measure_the_timing_can_run_it():
    prices = noisy(120)
    for call in (lambda: run_strategy_code(GAP, prices), lambda: run_strategy_code_many(GAP, {"A": prices}),
                 lambda: run_strategy_code_grid(GAP, prices, [{"d": 0.01}])):
        with pytest.raises(ValueError, match="açılış fiyatıyla işlem yapıyor"):
            call()
    run = run_strategy_code(GAP, prices, timings=("kapanis", "gun_ici"))
    assert run["timing"] == "gun_ici" and run["lookahead"] == []


# --- Portföy ---


def test_single_symbol_portfolio_equals_the_single_test():
    prices = noisy()
    signal = compile_strategy(GAP).positions(prices, d=0.005)
    single, positions, steps = equity(prices, signal.to_numpy(), "gun_ici", cost_bps=10)
    result = evaluate_candidate({"A": prices}, {"A": positions}, 10.0, steps={"A": steps})
    assert result["metrics"]["total_return"] == pytest.approx(single.iloc[-1] / single.iloc[0] - 1)
    assert result["metrics"]["trades"] == int(signal.iloc[1:].sum())
    assert result["cost"]["free_return"] > result["metrics"]["total_return"]
    assert result["details"]["avg_hold_days"] == pytest.approx(0.5)
    hold = prices["close"].iloc[-1] / prices["close"].iloc[0] - 1
    assert result["details"]["symbols"][0]["buy_hold"] == pytest.approx(hold)


def test_holiday_of_one_symbol_neither_trades_nor_loses_the_night():
    a, b = noisy(300, 1), noisy(300, 2).drop(noisy(300, 2).index[100:103])
    signal = {name: compile_strategy(NIGHT).positions(f) for name, f in (("A", a), ("B", b))}
    legs = {name: half_days(f, signal[name], "gecelik") for name, f in (("A", a), ("B", b))}
    result = evaluate_candidate({"A": a, "B": b}, {k: v[1] for k, v in legs.items()}, 0.0,
                                steps={k: v[0] for k, v in legs.items()})
    rows = {row["symbol"]: row for row in result["details"]["symbols"]}
    nights = np.prod(b["open"].to_numpy()[1:] / b["close"].to_numpy()[:-1]) - 1
    assert rows["B"]["strategy"] == pytest.approx(nights)
    assert rows["B"]["trades"] == len(b)  # tatil günleri ayrı işlem açmaz


def test_universe_ignores_the_assumed_execution_and_says_so():
    frames = {"AAPL": noisy(700, 3), "MSFT": noisy(700, 4)}
    positions = {s: compile_strategy(OPEN).positions(f) for s, f in frames.items()}
    results = [evaluate_universe(frames, positions, 5.0, Assumptions(execution=e), None, timing="acilis")
               for e in ("close", "next_open")]
    assert results[0]["metrics"] == results[1]["metrics"]
    assert any("İşlem zamanı koddan" in note for note in results[0]["notes"])
    assert any("kullanılmadı" in note for note in results[1]["notes"])
    assert any("maliyeti olmasaydı" in note for note in results[0]["notes"])
