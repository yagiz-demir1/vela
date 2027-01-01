"""G-1460: Sortino, kâr faktörü ve ortalama en kötü / en iyi nokta toplu testte, karmada ve karşılaştırmada tek testteki
sayıyı verir; önceki kayıtlarda boştur."""

import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from test_batch_api import MA, OWN, make, post  # noqa: F401  (fikstür)
from vela.web.portfolio_api import pooled_hit_rate, pooled_profit_factor

SHORT = MA.replace('ad="Ortalama üstü"', 'ad="Kısa", yon="kisa"')
MEASURES = ("sortino", "profit_factor", "avg_worst", "avg_best", "hit_rate")


def single(client, symbol, **body):
    answer = client.post("/api/strategy/test", headers=OWN, json={
        "symbol": symbol, "timeframe": "1d", "code": MA, "period": "gelistirme", **body})
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.parametrize("fields", [
    {"cost_bps": 10},
    {"cost_bps": 25, "assumptions": {"execution": "next_open"}},
    {"cost_bps": 10, "assumptions": {"costs": "liquidity", "execution": "next_open"}},
    {"cost_bps": 10, "assumptions": {"cash": "rate", "costs": "market", "limits": "market"}},
    {"cost_bps": 10, "risk": {"stop_pct": 3, "risk_pct": 1}},
    {"cost_bps": 10, "code": SHORT, "assumptions": {"borrow_bps": 200, "execution": "next_open"}},
])
def test_batch_row_has_the_numbers_of_the_single_test(make, fields):  # noqa: F811
    client, _, _ = make()
    answer = post(client, **fields)
    assert answer.status_code == 200, answer.text
    for row in answer.json()["rows"]:
        alone = single(client, row["symbol"], **fields)
        for key in MEASURES:
            assert row[key] is not None and row[key] == pytest.approx(alone["metrics"][key], rel=1e-9), key
        assert row["bench_sortino"] == pytest.approx(alone["benchmark"]["sortino"])


def test_averages_are_the_mean_of_the_trade_list(make):  # noqa: F811
    client, _, _ = make()
    body = single(client, "GARAN.IS", cost_bps=10)
    assert body["metrics"]["avg_worst"] == pytest.approx(np.mean([trade["en_kotu"] for trade in body["trades"]]))
    assert body["metrics"]["avg_best"] == pytest.approx(np.mean([trade["en_iyi"] for trade in body["trades"]]))
    assert body["metrics"]["avg_worst"] < 0 < body["metrics"]["avg_best"]


def test_batch_portfolio_summary_has_the_measures_and_the_history_keeps_them(make):  # noqa: F811
    client, _, db = make()
    body = post(client, cost_bps=10).json()
    summary = body["summary"]
    assert summary["portfolio"]["sortino"] is not None and summary["benchmark"]["sortino"] is not None
    assert summary["portfolio"]["profit_factor"] > 0
    kept = client.get(f"/api/history/{body['history_id']}").json()
    for key in ("sortino", "profit_factor", "hit_rate"):
        assert kept["metrics"][key] == summary["portfolio"][key]
    assert kept["detail"]["rows"][0]["profit_factor"] == body["rows"][0]["profit_factor"]


def test_mix_sleeve_on_one_symbol_equals_the_single_test_and_a_list_sleeve_the_batch(make):  # noqa: F811
    client, _, _ = make()
    answer = client.post("/api/strategy/portfolio", headers=OWN, json={"cost_bps": 10, "sleeves": [
        {"code": MA, "symbol": "GARAN.IS"}, {"code": MA, "universe": "Bankalar"}]})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    alone, listed = (sleeve["metrics"] for sleeve in body["sleeves"])
    expected = single(client, "GARAN.IS", cost_bps=10)
    batch = post(client, cost_bps=10).json()["summary"]
    for key in ("sortino", "profit_factor", "hit_rate"):
        assert alone[key] == pytest.approx(expected["metrics"][key]), key
        assert listed[key] == pytest.approx(batch["portfolio"][key]), key
    assert body["sleeves"][0]["benchmark"]["sortino"] == pytest.approx(expected["benchmark"]["sortino"])
    low, high = sorted((alone["profit_factor"], listed["profit_factor"]))
    assert low <= body["portfolio"]["profit_factor"] <= high  # hesabın işlemleri iki stratejinin işlemleridir
    assert body["portfolio"]["sortino"] is not None and body["benchmark"]["sortino"] is not None


def test_mix_counts_opposite_trades_of_two_strategies_separately():
    days = pd.bdate_range("2024-01-01", periods=3)
    closes = pd.DataFrame({"A": [100.0, 110.0, 110.0]}, index=days)
    long = pd.DataFrame({"A": [0.5, 0.0, 0.0]}, index=days)
    both = [long, -0.4 * long]
    assert pooled_profit_factor(closes, both, 0.0) == pytest.approx(0.05 / 0.02)
    assert pooled_hit_rate(closes, [{"A": table["A"]} for table in both]) == 0.5
    assert pooled_profit_factor(closes, [long], 0.0) is None and pooled_hit_rate(closes, [{"A": long["A"]}]) == 1.0
    assert pooled_profit_factor(closes, [0 * long], 0.0) is None and pooled_hit_rate(closes, [{"A": 0 * long["A"]}]) is None


def test_mix_that_is_whole_in_one_symbol_pays_no_equalising():
    """G-2129: iki strateji sermayeyi aynı sembolde böler: hesap tek varlıktadır ve pay kaymaz. Hesapta kullanılmayan başka
    bir sembol olması kâr faktörünü değiştirmez."""
    days = pd.bdate_range("2024-01-01", periods=6)
    closes = pd.DataFrame({"A": [100.0, 110, 121, 100, 90, 95], "B": 50.0}, index=days)
    half = pd.DataFrame({"A": [0.5, 0.5, 0.0, 0.5, 0.5, 0.0], "B": 0.0}, index=days)
    alone = pooled_profit_factor(closes[["A"]], [half[["A"]]] * 2, 100.0)
    assert alone > 0 and pooled_profit_factor(closes, [half, half], 100.0) == pytest.approx(alone, rel=1e-12)


def test_mix_stopped_by_the_drawdown_limit_counts_only_the_trades_done(make):  # noqa: F811
    client, _, _ = make()
    sleeves = [{"code": MA, "symbol": "GARAN.IS"}, {"code": MA, "symbol": "AKBNK.IS"}]
    free, limited = (client.post("/api/strategy/portfolio", headers=OWN, json={
        "cost_bps": 10, "sleeves": sleeves, "risk": risk}).json() for risk in ({}, {"max_drawdown_pct": 5}))
    assert limited["risk"]["halted"] is not None
    assert limited["portfolio"]["profit_factor"] != free["portfolio"]["profit_factor"]
    assert limited["sleeves"][0]["metrics"]["profit_factor"] == free["sleeves"][0]["metrics"]["profit_factor"]


def test_comparisons_show_the_same_numbers_and_old_records_stay_empty(make):  # noqa: F811
    client, _, db = make()
    alone = single(client, "GARAN.IS", cost_bps=10)
    batch = post(client, cost_bps=10).json()
    body = {"symbol": "GARAN.IS", "cost_bps": 10, "strategies": [{"code": MA}, {"code": MA.replace("20", "50")}]}
    compared = client.post("/api/strategy/compare", headers=OWN, json=body).json()
    row = next(row for row in compared["rows"] if row["params"] == {"n": 20})
    ids = [alone["history_id"], batch["history_id"]]
    first, second = client.post("/api/history/compare", json={"ids": ids}, headers=OWN).json()
    for key in MEASURES:
        assert row["metrics"][key] == first[key] == alone["metrics"][key]
    assert first["bench_sortino"] == alone["benchmark"]["sortino"]
    assert second["sortino"] == batch["summary"]["portfolio"]["sortino"] and second["avg_worst"] is None

    with sqlite3.connect(db) as conn:  # ölçülerden önceki kayıt
        old = {key: value for key, value in alone["metrics"].items() if key not in MEASURES}
        conn.execute("UPDATE history SET metrics = ? WHERE id = ?", (json.dumps(old), ids[0]))
    old_row = client.post("/api/history/compare", json={"ids": ids[:1]}, headers=OWN).json()[0]
    assert [old_row[key] for key in MEASURES] == [None] * len(MEASURES)
    assert old_row["sharpe"] == alone["metrics"]["sharpe"]
