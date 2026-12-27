"""G-1820: rapor penceresinin üç yeni bölümü. Aylık getiri, en büyük beş düşüş ve işlem listesi.

Ölçülenler: aylar yılı, düşüşler ölçülen en büyük düşüşü, işlem listesi işlem sayısını ve isabeti verir; liste sınırlıdır;
adımlı, emirli ve katmanlı stratejide de günler doğrudur; işlem listesi veritabanında sıkışık durur ve aynen geri gelir;
yapay zekâ bağlantısının cevabına girmez.
"""

import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from tests.test_layers_api import HEDGED
from tests.test_layers_api import client as layer_client  # noqa: F401
from tests.test_rapor_detay import frames  # noqa: F401
from tests.test_research import ALWAYS, MA, NEVER, positions_of
from vela.ai_link import shape
from vela.research import store
from vela.research.evaluate import evaluate_candidate, symbol_breakdown
from vela.research.report_parts import MAX_TRADES, Held, largest_drawdowns, monthly_returns, trade_rows


def details_of(code, frames, **options):  # noqa: F811
    return evaluate_candidate(frames, positions_of(code, frames), cost_bps=options.pop("cost_bps", 10), **options)


def test_months_compound_to_the_years(frames):  # noqa: F811
    details = details_of(MA, frames)["details"]
    years = {row["year"]: row["strategy"] for row in details["yearly"]}
    assert [row["year"] for row in details["monthly"]] == list(years)
    for row in details["monthly"]:
        assert len(row["months"]) == 12
        assert np.prod([1 + value for value in row["months"] if value is not None]) - 1 == pytest.approx(years[row["year"]], abs=1e-4)


def test_months_outside_the_period_are_empty():
    days = pd.bdate_range("2020-11-16", "2021-02-10")
    rows = monthly_returns(pd.Series(np.linspace(1.0, 2.0, len(days)), index=days))
    assert [[value is not None for value in row["months"]] for row in rows] == [[False] * 10 + [True] * 2, [True] * 2 + [False] * 10]


def test_largest_drawdowns_start_with_the_measured_one(frames):  # noqa: F811
    result = details_of(MA, frames)
    rows, worst = result["details"]["drawdowns"], result["details"]["drawdown"]
    assert 2 <= len(rows) <= 5 and [row["depth"] for row in rows] == sorted(row["depth"] for row in rows)
    assert rows[0]["depth"] == pytest.approx(worst["depth"], abs=1e-5)
    assert all(rows[0][key] == worst[key] for key in ("peak", "trough", "recovered"))
    spans = sorted((row["peak"], row["recovered"] or "9999") for row in rows)
    assert all(before[1] <= after[0] for before, after in zip(spans, spans[1:]))  # düşüşler üst üste binmez


def test_only_the_five_deepest_drawdowns_are_kept():
    drops = [0.9, 0.7, 0.95, 0.8, 0.6, 0.99, 0.85]
    equity = pd.Series([value for i, drop in enumerate(drops) for value in (i + 1.0, (i + 1.0) * drop)],
                       index=pd.bdate_range("2024-01-01", periods=2 * len(drops)))
    assert [row["depth"] for row in largest_drawdowns(equity)] == pytest.approx([-0.4, -0.3, -0.2, -0.15, -0.1])


def test_a_rise_that_stays_under_the_peak_does_not_split_a_drawdown():
    equity = pd.Series([1.0, 2.0, 1.0, 1.9, 1.5, 2.1, 2.0], index=pd.bdate_range("2024-01-01", periods=7))
    assert largest_drawdowns(equity) == [
        {"depth": -0.5, "peak": "2024-01-02", "trough": "2024-01-03", "recovered": "2024-01-08"},
        {"depth": pytest.approx(-0.047619), "peak": "2024-01-08", "trough": "2024-01-09", "recovered": None}]
    assert largest_drawdowns(equity.cummax()) == []


def test_trade_list_matches_trade_count_and_win_rate(frames):  # noqa: F811
    one = {"AAA": frames["AAA"].iloc[:900]}
    result = details_of(MA, one)
    trades = result["details"]["trade_list"]
    assert trades["total"] == result["metrics"]["trades"] == len(trades["rows"]) <= MAX_TRADES
    assert sum(row[4] > 0 for row in trades["rows"]) / trades["total"] == pytest.approx(result["details"]["win_rate"])
    assert all(row[0] == "AAA" and row[5] <= min(row[4], 0) + 1e-9 for row in trades["rows"])
    starts = [row[1] for row in trades["rows"]]
    assert starts == sorted(starts, reverse=True)
    closed = [row for row in trades["rows"] if row[2]]
    close, days = one["AAA"]["close"], one["AAA"].index
    for _, start, end, length, gain, _ in closed:
        assert gain == pytest.approx(close[end] / close[start] - 1, abs=1e-5)
        assert length == days.get_loc(end) - days.get_loc(start)


def test_open_trade_has_no_exit_day(frames):  # noqa: F811
    one = {"AAA": frames["AAA"]}
    (row,) = details_of(ALWAYS, one, cost_bps=0)["details"]["trade_list"]["rows"]
    assert row[2] is None and row[3] == len(one["AAA"]) - 1
    assert details_of(NEVER, one)["details"]["trade_list"] == {"total": 0, "net": False, "rows": []}


def test_long_list_keeps_the_newest_trades_and_the_total():
    days = pd.bdate_range("2000-01-03", periods=2 * MAX_TRADES + 100)
    amounts = np.arange(len(days)) % 2.0
    held = [Held(name, days, amounts, np.ones(len(days) - 1)) for name in ("AAA", "BBB")]
    trades = trade_rows(held, days)
    assert trades["total"] == len(days) and len(trades["rows"]) == MAX_TRADES
    assert trades["rows"][0][1] == days[-1].date().isoformat() and {row[0] for row in trades["rows"]} == {"AAA", "BBB"}


def test_opposite_direction_is_a_new_trade():
    days = pd.bdate_range("2024-01-01", periods=5)
    trades = trade_rows([Held("AAA", days, np.array([0.0, 1.0, -1.0, -0.5, 0.0]), np.array([1.0, 1.1, 0.9, 1.2]))], days)
    assert trades["total"] == 2
    assert trades["rows"] == [["AAA", "2024-01-03", "2024-01-05", 2, pytest.approx(0.08), pytest.approx(-0.1)],
                              ["AAA", "2024-01-02", "2024-01-03", 1, pytest.approx(0.1), 0.0]]


def test_layered_strategy_lists_its_layer_trades(layer_client):  # noqa: F811
    from tests.test_layers_api import research
    candidate = research(layer_client, code=HEDGED)["candidates"][0]
    result = layer_client.get(f"/api/research/candidates/{candidate['id']}").json()["result"]
    trades = result["details"]["trade_list"]
    assert trades["net"] and trades["total"] == result["metrics"]["trades"] and trades["rows"]
    assert result["details"]["monthly"] and result["details"]["drawdowns"]


def test_trades_after_a_ruinous_short_show_their_own_return():
    days = pd.bdate_range("2024-01-01", periods=7)
    closes = pd.DataFrame({"AAA": [100.0, 250, 200, 100, 100, 150, 150]}, index=days)
    positions = {"AAA": pd.Series([-1.0, 0, -1, 0, 1, 0, 0], index=days)}
    held = []
    (row,) = symbol_breakdown(closes, positions, held_out=held)
    gains = [trade[4] for trade in trade_rows(held, days)["rows"]]
    assert gains == [pytest.approx(0.5), pytest.approx(0.5), pytest.approx(-1.0)]
    assert row["win_rate"] == pytest.approx(2 / 3) and row["strategy"] == pytest.approx(-1.0)


def test_layer_trade_closed_on_the_last_day_is_not_open(frames):  # noqa: F811
    one = {"AAA": frames["AAA"]}
    code = ('@strateji(ad="Son gün çıkan")\ndef k(f, g, p):\n    acik = f.close > 0\n'
            '    acik.iloc[-1] = {last}\n    return [spot(1.0 * acik)]\n')
    last = one["AAA"].index[-1].date().isoformat()
    for still_open, end in ((True, None), (False, last)):
        rows = details_of(code.replace("{last}", str(still_open)), one)["details"]["trade_list"]["rows"]
        assert [row[2] for row in rows] == [end]


def test_brief_search_rows_know_the_last_day(tmp_path, frames):  # noqa: F811
    db = str(tmp_path / "a.sqlite")
    session = store.create_session(db, "istek", list(frames), "Deneme", 1, 10)
    result = details_of(MA, frames)
    store.add_candidate(db, session, "Ad", MA, result=result)
    (brief,) = store.brief_candidates(db, session)
    assert brief["result"]["last_date"] == result["last_date"]


def test_trade_list_is_stored_packed_and_comes_back(tmp_path, frames):  # noqa: F811
    db = str(tmp_path / "a.sqlite")
    result = details_of(MA, frames)
    before = json.dumps(result, sort_keys=True)
    session = store.create_session(db, "istek", list(frames), "Deneme", 1, 10)
    candidate = store.add_candidate(db, session, "Ad", MA, result=result)
    assert json.dumps(result, sort_keys=True) == before  # çağıranın sonucu değişmez
    raw = sqlite3.connect(db).execute("SELECT result FROM research_candidates").fetchone()[0]
    assert "trade_list" not in raw
    loaded = store.get_candidate(db, candidate)["result"]
    (listed,) = store.list_candidates(db, session)  # sık okunan oturum cevabını şişirmez
    assert "trade_list" not in listed["result"]["details"] and "trade_list" not in listed["result"]["curves"]
    assert loaded["details"] == result["details"] and "trade_list" not in loaded["curves"]


def test_ai_link_answer_leaves_the_long_parts_out(frames):  # noqa: F811
    result = details_of(MA, frames)
    row = {"id": 1, "session_id": 1, "name": "Ad", "code": MA, "error": None, "final": None, "result": result}
    answer = shape.candidate(row)
    assert "win_rate" in answer["details"] and not set(shape.REPORT_ONLY) & set(answer["details"])
    record = shape.history_record({"id": 1, "period": "gelistirme", "metrics": {}, "assumptions": {}, "end": "2020-01-01",
                                   "detail": {"notes": ["not"], **{key: result["details"][key] for key in shape.REPORT_ONLY}}}, 5)
    assert not set(shape.REPORT_ONLY) & set(record)
