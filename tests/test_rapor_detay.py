"""G-770: Strateji fikirleri raporunun ayrıntıları (`evaluate_candidate` → `details`).

Yıllara göre getiri, en büyük düşüşün tarihleri, piyasada kalma oranı, kazanan işlem oranı ve sembol kırılımı.
"""

import numpy as np
import pandas as pd
import pytest

from vela.research.evaluate import evaluate_candidate
from vela.metrics import hit_rate, trade_count
from tests.test_research import ALWAYS, MA, NEVER, frame, positions_of


@pytest.fixture
def frames():
    return {"AAA": frame(1), "BBB": frame(2), "CCC": frame(3, start="2017-01-01", years=5)}


def test_details_have_yearly_returns_that_compound_to_total(frames):
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    years = result["details"]["yearly"]
    assert [row["year"] for row in years] == [2016, 2017, 2018, 2019, 2020, 2021]
    for key, total in (("strategy", result["metrics"]["total_return"]), ("benchmark", result["benchmark"]["total_return"])):
        compounded = np.prod([1 + row[key] for row in years]) - 1
        assert compounded == pytest.approx(total, rel=1e-9)


def test_always_long_is_fully_invested_and_symbols_match_buy_and_hold(frames):
    result = evaluate_candidate(frames, positions_of(ALWAYS, frames), cost_bps=0)
    details = result["details"]
    assert details["exposure"] == pytest.approx(1.0)
    rows = {row["symbol"]: row for row in details["symbols"]}
    assert set(rows) == set(frames)
    for symbol, df in frames.items():
        close = df["close"]
        assert rows[symbol]["buy_hold"] == pytest.approx(float(close.iloc[-1] / close.iloc[0] - 1), rel=1e-9)
        assert rows[symbol]["strategy"] == pytest.approx(rows[symbol]["buy_hold"], rel=1e-9)
        assert rows[symbol]["exposure"] == pytest.approx(1.0, abs=1e-3) and rows[symbol]["trades"] == 1


def test_never_in_has_no_trades_and_no_win_rate(frames):
    details = evaluate_candidate(frames, positions_of(NEVER, frames), cost_bps=10)["details"]
    assert details["exposure"] == 0.0 and details["win_rate"] is None and details["avg_hold_days"] is None
    assert details["drawdown"] is None  # hiç düşüş yok
    assert all(row["trades"] == 0 and row["strategy"] == 0.0 and row["win_rate"] is None for row in details["symbols"])


def test_win_rate_and_hold_days_add_up_over_symbols(frames):
    positions = positions_of(MA, frames)
    details = evaluate_candidate(frames, positions, cost_bps=10)["details"]
    trades = {s: trade_count(p) for s, p in positions.items()}
    wins = sum(hit_rate(frames[s]["close"], positions[s]) * trades[s] for s in frames)
    assert details["win_rate"] == pytest.approx(wins / sum(trades.values()), rel=1e-9)
    held = sum(int((positions[s] != 0).sum()) for s in frames)
    assert details["avg_hold_days"] == pytest.approx(held / sum(trades.values()))
    assert sum(row["trades"] for row in details["symbols"]) == sum(trades.values())


def test_drawdown_episode_dates_bracket_the_worst_fall(frames):
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    episode = result["details"]["drawdown"]
    assert episode["depth"] == pytest.approx(result["metrics"]["max_drawdown"])
    assert episode["peak"] < episode["trough"]
    assert episode["recovered"] is None or episode["recovered"] > episode["trough"]
    assert episode["days"] >= 1


def test_details_are_json_ready(frames):
    import json
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    json.dumps(result["details"], allow_nan=False)


def test_exposure_is_the_share_of_days_with_any_position(frames):
    """Tek sembolde hep içeride: portföy ağırlığı 1/3 ama piyasada kalma (gün payı) 1'e yakın."""
    positions = positions_of(NEVER, frames)
    positions["AAA"] = positions_of(ALWAYS, frames)["AAA"]
    assert evaluate_candidate(frames, positions, cost_bps=10)["details"]["exposure"] > 0.99


def test_symbol_rows_include_the_return_of_idle_cash(frames):  # G-1403
    one = {"AAA": frames["AAA"]}
    dates = one["AAA"].index
    cash = pd.Series(0.0004, index=dates)
    for code in (MA, NEVER, ALWAYS):
        result = evaluate_candidate(one, positions_of(code, one), cost_bps=0, cash_returns=cash)
        assert result["details"]["symbols_cash"] is True
        assert result["details"]["symbols"][0]["strategy"] == pytest.approx(result["metrics"]["total_return"], rel=1e-9)
    plain = evaluate_candidate(one, positions_of(NEVER, one), cost_bps=0)["details"]
    assert plain["symbols_cash"] is False and plain["symbols"][0]["strategy"] == 0.0


def test_idle_cash_counts_only_while_the_symbol_is_in_the_list(frames):  # G-1403
    one = {"AAA": frames["AAA"]}
    dates = one["AAA"].index
    inside = pd.Series(np.arange(len(dates)) < 101, index=dates)
    row = evaluate_candidate(one, positions_of(NEVER, one), cost_bps=0, cash_returns=pd.Series(0.0004, index=dates),
                             member=lambda symbol, days: inside.reindex(days))["details"]["symbols"][0]
    assert row["strategy"] == pytest.approx(1.0004 ** 101 - 1, rel=1e-9)
