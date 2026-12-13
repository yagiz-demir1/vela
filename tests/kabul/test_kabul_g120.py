"""G-120 kabul testi: tarama raporunda ve sonuç istatistiğinde Sharpe faize göre (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.metrics.basic import sharpe
from vela.results.history import daily_stats
from vela.validation.code_sweep import sweep_report
from vela.validation.dsr import deflated_sharpe
from vela.validation.walkforward import walk_forward_splits


INDEX = pd.bdate_range("2018-01-01", "2023-12-29")
COST = 5.0


def make_close() -> pd.Series:
    rng = np.random.default_rng(11)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0012, 0.0125, len(INDEX)))), index=INDEX)


def make_rf() -> pd.Series:
    rf = pd.Series(0.0006, index=INDEX)  # günlük %0,06 (yılda ~%16)
    rf.iloc[0] = 0.0
    return rf


def make_results() -> list[dict]:
    always = pd.Series(1.0, index=INDEX)
    rare = pd.Series((np.arange(len(INDEX)) % 10 == 0).astype(float), index=INDEX)  # on günde bir içeride
    short = pd.Series(-1.0, index=INDEX)  # hep açıkta: yükselen fiyatta zarar
    return [{"params": {"k": 1}, "positions": always, "error": None},
            {"params": {"k": 2}, "positions": rare, "error": None},
            {"params": {"k": 3}, "positions": short, "error": None},
            {"params": {"k": 4}, "positions": None, "error": "bozuk"}]


def equities(close, rf) -> dict[int, pd.Series]:
    return {item["params"]["k"]: run_backtest(close, item["positions"], cost_bps=COST, cash_returns=rf)["equity"]
            for item in make_results() if item["positions"] is not None}


def test_sharpe_values_are_measured_over_the_risk_free_rate():
    close, rf = make_close(), make_rf()
    options = {"cash_returns": rf}  # boştaki nakit faiz kazanır (run_backtest seçeneği)
    nominal = sweep_report(make_results(), close, cost_bps=COST, options=options)
    report = sweep_report(make_results(), close, cost_bps=COST, options=options, risk_free=rf)
    curves = equities(close, rf)

    by_k = {row["params"]["k"]: row for row in report["combos"] if row.get("error") is None}
    for k, equity in curves.items():
        assert by_k[k]["sharpe"] == pytest.approx(sharpe(equity, cash_returns=rf))
        assert by_k[k]["total_return"] == pytest.approx(equity.iloc[-1] / equity.iloc[0] - 1)  # getiri değişmez
    nominal_by_k = {row["params"]["k"]: row for row in nominal["combos"] if row.get("error") is None}
    for k, equity in curves.items():
        assert nominal_by_k[k]["sharpe"] == pytest.approx(sharpe(equity))  # risk_free yokken eski hesap

    # Çoğu zaman nakitte duran kombinasyon nominal Sharpe'ta birinci; faize göre ölçülünce hep içeride olanın gerisinde.
    assert nominal["best"]["params"] == {"k": 2}
    assert report["best"]["params"] == {"k": 1}
    assert [row["params"]["k"] for row in report["combos"] if row.get("error") is None] == [1, 2, 3]
    assert report["best"]["sharpe"] == pytest.approx(sharpe(curves[1], cash_returns=rf))

    bench = run_buy_and_hold(close, cost_bps=COST, cash_returns=rf)["equity"]
    assert report["benchmark"]["sharpe"] == pytest.approx(sharpe(bench, cash_returns=rf))
    assert report["benchmark"]["total_return"] == pytest.approx(nominal["benchmark"]["total_return"])
    assert any(row.get("error") == "bozuk" for row in report["combos"])


def test_deflated_sharpe_uses_excess_returns():
    close, rf = make_close(), make_rf()
    report = sweep_report(make_results(), close, cost_bps=COST, options={"cash_returns": rf}, risk_free=rf)
    curves = equities(close, rf)
    excess = {k: equity.pct_change().dropna() - rf.reindex(equity.index[1:]) for k, equity in curves.items()}
    daily = [float(series.mean() / series.std()) for series in excess.values()]
    expected = deflated_sharpe(excess[1], n_trials=3, var_sr=float(np.var(daily, ddof=1)))
    assert report["deflated_sharpe"] == pytest.approx(float(expected))


def test_walk_forward_selects_by_excess_sharpe():
    close, rf = make_close(), make_rf()
    options = {"cash_returns": rf}
    nominal = sweep_report(make_results(), close, cost_bps=COST, options=options)
    report = sweep_report(make_results(), close, cost_bps=COST, options=options, risk_free=rf)
    curves = equities(close, rf)
    splits = walk_forward_splits(close.index, train_years=3, test_years=1)
    assert len(splits) == report["walk_forward"]["count"] >= 2
    for (train, _), window in zip(splits, report["walk_forward"]["windows"]):
        scores = {k: sharpe(equity.loc[train], cash_returns=rf) for k, equity in curves.items()}
        assert window["params"] == {"k": max(scores, key=scores.get)}
    assert [w["params"] for w in report["walk_forward"]["windows"]] != [w["params"] for w in nominal["walk_forward"]["windows"]]


def test_risk_free_must_cover_the_same_days():
    close, rf = make_close(), make_rf()
    with pytest.raises(ValueError, match="risk_free"):
        sweep_report(make_results(), close, cost_bps=COST, risk_free=rf.iloc[:-5])
    with pytest.raises(ValueError, match="risk_free"):
        sweep_report(make_results(), close, cost_bps=COST, risk_free=rf.where(rf.index != INDEX[100]))


def test_flat_combo_still_reports_zero_sharpe():
    close, rf = make_close(), make_rf()
    flat = [{"params": {"k": 9}, "positions": pd.Series(0.0, index=INDEX), "error": None}]
    report = sweep_report(flat, close, cost_bps=COST, risk_free=rf)  # nakit getirisi yok: sermaye sabit
    assert report["combos"][0]["sharpe"] == 0.0 and report["deflated_sharpe"] is None


def test_daily_stats_over_the_risk_free_rate():
    close, rf = make_close(), make_rf()
    equity = run_backtest(close, pd.Series(1.0, index=INDEX), cost_bps=COST)["equity"]
    plain = daily_stats(equity)
    stats = daily_stats(equity, risk_free=rf)
    excess = equity.pct_change().dropna() - rf.reindex(equity.index[1:])
    assert stats["n_days"] == len(excess) == plain["n_days"]
    assert stats["sr_daily"] == pytest.approx(float(excess.mean() / excess.std()))
    assert stats["skew"] == pytest.approx(float(excess.skew()))
    assert stats["kurt"] == pytest.approx(float(excess.kurt() + 3.0))
    assert stats["sr_daily"] < plain["sr_daily"]
    assert daily_stats(equity, risk_free=None) == plain

    cash_only = (1 + rf).cumprod()  # hep nakitte: fazla getiri yok → istatistik yok
    assert daily_stats(cash_only, risk_free=rf) is None
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=rf.iloc[:-5])
    with pytest.raises(ValueError, match="risk_free"):
        daily_stats(equity, risk_free=rf.where(rf.index != INDEX[100]))
