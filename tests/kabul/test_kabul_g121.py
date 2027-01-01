"""G-121 kabul testi: portföy hesabında nakit getirisi (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.
"""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.metrics.basic import sharpe
from vela.research.evaluate import evaluate_candidate, portfolio_weights


INDEX = pd.bdate_range("2019-01-01", "2023-12-29")


def make_closes() -> pd.DataFrame:
    rng = np.random.default_rng(5)
    return pd.DataFrame({name: 50 * np.exp(np.cumsum(rng.normal(0.0006, 0.015, len(INDEX)))) for name in ("A", "B")},
                        index=INDEX)


def make_cash() -> pd.Series:
    cash = pd.Series(0.0005, index=INDEX)
    cash.iloc[0] = 0.0
    return cash


def manual_equity(closes, weights, cost_bps, cash) -> pd.Series:
    """Gün gün döngü: önce dünkü ağırlıkla bugünün getirisi (+ boştaki nakdin faizi), sonra hedefe dönmenin maliyeti
    (fiyatla kaymış paydan, G-2129)."""
    c, w, rate = closes.to_numpy(), weights.to_numpy(), cost_bps / 10000.0
    values = [1.0 - rate * np.abs(w[0]).sum()]
    for t in range(1, len(c)):
        asset = float(np.sum(w[t - 1] * (c[t] / c[t - 1] - 1.0)))
        idle = (1.0 - np.abs(w[t - 1]).sum()) * cash.iloc[t]
        drifted = w[t - 1] * (c[t] / c[t - 1]) / (1.0 + asset + idle)
        values.append(values[-1] * (1.0 + asset + idle) * (1.0 - rate * np.abs(w[t] - drifted).sum()))
    return pd.Series(values, index=closes.index)


def test_idle_weight_earns_cash_in_the_portfolio():
    closes, cash = make_closes(), make_cash()
    weights = pd.DataFrame({"A": 0.5, "B": 0.0}, index=INDEX)
    weights.loc["2021-01-04":, "B"] = 0.25  # sonradan %25 daha yatırılır: boşta %25 kalır
    result = run_portfolio(closes, weights, cost_bps=10, cash_returns=cash)
    np.testing.assert_allclose(result["equity"].to_numpy(), manual_equity(closes, weights, 10, cash).to_numpy(), rtol=1e-12)
    plain = run_portfolio(closes, weights, cost_bps=10)
    assert result["equity"].iloc[-1] > plain["equity"].iloc[-1]
    np.testing.assert_allclose(plain["equity"].to_numpy(), manual_equity(closes, weights, 10, cash * 0).to_numpy(), rtol=1e-12)
    pd.testing.assert_frame_equal(run_portfolio(closes, weights, cost_bps=10, cash_returns=None), plain)
    assert result["returns"].iloc[0] == 0.0 and list(result.columns) == ["returns", "equity"]


def test_fully_invested_and_fully_idle_portfolios():
    closes, cash = make_closes(), make_cash()
    full = equal_weight(closes)
    pd.testing.assert_frame_equal(run_portfolio(closes, full, cost_bps=10, cash_returns=cash),
                                  run_portfolio(closes, full, cost_bps=10))  # boşta para yok: fark yok
    empty = pd.DataFrame(0.0, index=INDEX, columns=closes.columns)
    idle = run_portfolio(closes, empty, cost_bps=10, cash_returns=cash)
    np.testing.assert_allclose(idle["equity"].to_numpy(), (1 + cash).cumprod().to_numpy(), rtol=1e-12)
    short = pd.DataFrame({"A": -0.4, "B": 0.0}, index=INDEX)  # açık pozisyon da sermaye kullanır: boşta %60
    np.testing.assert_allclose(run_portfolio(closes, short, cash_returns=cash)["equity"].to_numpy(),
                               manual_equity(closes, short, 0, cash).to_numpy(), rtol=1e-12)


def test_single_asset_portfolio_matches_the_single_asset_backtest():
    closes, cash = make_closes(), make_cash()
    positions = pd.Series(np.where(np.arange(len(INDEX)) % 40 < 25, 1.0, 0.0), index=INDEX)
    portfolio = run_portfolio(closes[["A"]], positions.to_frame("A"), cost_bps=10, cash_returns=cash)
    single = run_backtest(closes["A"], positions, cost_bps=10, cash_returns=cash)
    np.testing.assert_allclose(portfolio["equity"].to_numpy(), single["equity"].to_numpy(), rtol=1e-10)


def test_cash_returns_must_match_the_days():
    closes, cash = make_closes(), make_cash()
    weights = equal_weight(closes)
    with pytest.raises(ValueError, match="cash_returns"):
        run_portfolio(closes, weights, cash_returns=cash.iloc[:-1])
    with pytest.raises(ValueError, match="cash_returns"):
        run_portfolio(closes, weights, cash_returns=cash.where(cash.index != INDEX[10]))


def test_evaluate_candidate_with_cash_returns():
    closes, cash = make_closes(), make_cash()
    frames = {name: pd.DataFrame({"close": closes[name]}) for name in closes.columns}
    positions = {"A": pd.Series(1.0, index=INDEX), "B": pd.Series(0.0, index=INDEX)}  # yarısı boşta
    plain = evaluate_candidate(frames, positions, 10.0)
    result = evaluate_candidate(frames, positions, 10.0, cash_returns=cash)
    assert evaluate_candidate(frames, positions, 10.0, cash_returns=None) == plain

    aligned = align_closes(frames)
    weights = portfolio_weights(aligned, positions)
    strategy = run_portfolio(aligned, weights, cost_bps=10.0, cash_returns=cash)["equity"]
    benchmark = run_portfolio(aligned, equal_weight(aligned), cost_bps=10.0, cash_returns=cash)["equity"]
    assert result["metrics"]["total_return"] == pytest.approx(strategy.iloc[-1] / strategy.iloc[0] - 1)
    assert result["metrics"]["total_return"] > plain["metrics"]["total_return"]          # boştaki yarı faiz kazandı
    assert result["metrics"]["sharpe"] == pytest.approx(sharpe(strategy, cash_returns=cash))  # Sharpe faize göre
    assert result["benchmark"]["total_return"] == pytest.approx(plain["benchmark"]["total_return"])  # al-tut hep yatırımda
    assert result["benchmark"]["sharpe"] == pytest.approx(sharpe(benchmark, cash_returns=cash))
    assert result["benchmark"]["sharpe"] < plain["benchmark"]["sharpe"]

    double = run_portfolio(aligned, weights, cost_bps=20.0, cash_returns=cash)["equity"]
    double_bench = run_portfolio(aligned, equal_weight(aligned), cost_bps=20.0, cash_returns=cash)["equity"]
    expected = (double.iloc[-1] / double.iloc[0] - 1) - (double_bench.iloc[-1] / double_bench.iloc[0] - 1)
    assert result["cost"]["excess_at_double"] == pytest.approx(expected)
    assert result["windows"] and result["windows"][0]["strategy"] != plain["windows"][0]["strategy"]
    with pytest.raises(ValueError, match="cash_returns"):
        evaluate_candidate(frames, positions, 10.0, cash_returns=cash.iloc[:-1])


def test_evaluate_candidate_measures_sharpe_over_a_separate_risk_free():
    """USD ölçümünde boştaki TL'nin dolar getirisi (cash_returns) ile Sharpe'ın ölçüldüğü dolar faizi (risk_free) ayrıdır."""
    closes, cash = make_closes(), make_cash()
    frames = {name: pd.DataFrame({"close": closes[name]}) for name in closes.columns}
    positions = {"A": pd.Series(1.0, index=INDEX), "B": pd.Series(0.0, index=INDEX)}
    risk_free = pd.Series(0.0001, index=INDEX)
    risk_free.iloc[0] = 0.0
    aligned = align_closes(frames)
    weights = portfolio_weights(aligned, positions)

    both = evaluate_candidate(frames, positions, 10.0, cash_returns=cash, risk_free=risk_free)
    with_cash = run_portfolio(aligned, weights, cost_bps=10.0, cash_returns=cash)["equity"]
    assert both["metrics"]["total_return"] == pytest.approx(with_cash.iloc[-1] / with_cash.iloc[0] - 1)  # sermaye: cash_returns
    assert both["metrics"]["sharpe"] == pytest.approx(sharpe(with_cash, cash_returns=risk_free))           # Sharpe: risk_free
    bench = run_portfolio(aligned, equal_weight(aligned), cost_bps=10.0, cash_returns=cash)["equity"]
    assert both["benchmark"]["sharpe"] == pytest.approx(sharpe(bench, cash_returns=risk_free))

    only_rf = evaluate_candidate(frames, positions, 10.0, risk_free=risk_free)  # boştaki para getirisiz, Sharpe faize göre
    plain_equity = run_portfolio(aligned, weights, cost_bps=10.0)["equity"]
    assert only_rf["metrics"]["total_return"] == pytest.approx(plain_equity.iloc[-1] / plain_equity.iloc[0] - 1)
    assert only_rf["metrics"]["sharpe"] == pytest.approx(sharpe(plain_equity, cash_returns=risk_free))

    same = evaluate_candidate(frames, positions, 10.0, cash_returns=cash, risk_free=None)  # verilmezse cash_returns
    assert same["metrics"]["sharpe"] == pytest.approx(sharpe(with_cash, cash_returns=cash))
    with pytest.raises(ValueError):
        evaluate_candidate(frames, positions, 10.0, cash_returns=cash, risk_free=risk_free.iloc[:-1])
