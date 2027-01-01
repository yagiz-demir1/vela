"""G-2127: maliyet hesabının değişmez kuralları. Fiyatı, pozisyonu ve maliyeti Hypothesis seçer; motorlara dokunulmaz.

Dört kural: geçmişi kesmek maliyeti değiştirmez, maliyet artınca sermaye hiçbir gün artmaz, sermayenin tamamı tek
varlıktayken hedef değişmiyorsa maliyet yoktur (bölünmüş portföyde dengeleme ödenir, G-2129), tek varlıklı portföy tek sembol motoruyla aynı sonucu verir.
"""

import numpy as np
import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from fiyat_ornekleri import FIXED, SEEDS
from vela.engine.backtest import run_backtest
from vela.engine.portfolio import run_portfolio

MANY = settings(FIXED, max_examples=60)
BPS = st.floats(0, 200)


@st.composite
def cases(draw, assets: int = 3, shorts: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, pd.Series]]:
    """(kapanışlar, hedef ağırlıklar, varlık başına günlük maliyet). Varlıklar ayrı günlerde başlar, hedefler arada değişir."""
    days = pd.bdate_range("2021-01-04", periods=draw(st.integers(3, 80)))
    rng = np.random.default_rng(draw(SEEDS))
    names = [f"V{i}" for i in range(assets)]
    closes = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, draw(st.sampled_from((0.01, 0.05))), (len(days), assets)), axis=0)),
                          index=days, columns=names)
    for name in names[1:]:
        closes.iloc[:draw(st.integers(0, len(days) - 1)), closes.columns.get_loc(name)] = np.nan
    weights = pd.DataFrame(0.0, index=days, columns=names)
    for start in sorted(draw(st.lists(st.integers(0, len(days) - 1), min_size=1, max_size=6))):
        raw = np.array(draw(st.lists(st.floats(-1 if shorts else 0, 1), min_size=assets, max_size=assets)))
        weights.iloc[start:] = raw / max(1.0, np.abs(raw).sum())
    weights = weights.where(closes.notna(), 0.0)
    costs = {}
    for name in names:  # hacme göre kayma gibi: her gün başka; seri varlığın ilk fiyatıyla başlar
        daily = pd.Series(rng.uniform(0, 1, len(days)) * draw(BPS), index=days)
        costs[name] = daily[closes[name].notna()]
    return closes, weights, costs


@MANY
@given(cases(), st.data())
def test_cutting_the_history_does_not_change_past_costs(case, data):
    closes, weights, costs = case
    cut = data.draw(st.integers(1, len(closes)))
    whole = run_portfolio(closes, weights, costs)
    until = {name: series[series.index <= closes.index[cut - 1]] for name, series in costs.items()}
    until = {name: 10.0 if series.empty else series for name, series in until.items()}  # fiyatı başlamamış: sabit (`liquidity_cost`)
    part = run_portfolio(closes.iloc[:cut], weights.iloc[:cut], until)
    pd.testing.assert_frame_equal(part, whole.iloc[:cut], check_exact=True, check_freq=False)


@MANY
@given(cases(), BPS)
def test_a_higher_cost_never_gives_more_capital(case, extra):
    closes, weights, costs = case
    cheap = run_portfolio(closes, weights, costs)["equity"]
    dear = run_portfolio(closes, weights, {name: series + extra for name, series in costs.items()})["equity"]
    assert (dear <= cheap * (1 + 1e-12)).all()


@MANY
@given(cases(assets=1), BPS, BPS, st.sampled_from(("close", "next_open")), SEEDS)
def test_a_higher_cost_never_gives_more_capital_on_one_symbol(case, cost, extra, execution, seed):
    closes, weights, _ = case
    close = closes["V0"]
    opens = close * np.exp(np.random.default_rng(seed).normal(0, 0.01, len(close)))
    cheap, dear = (run_backtest(close, weights["V0"], bps, open_prices=opens, execution=execution)["equity"]
                   for bps in (cost, cost + extra))
    assert (dear <= cheap * (1 + 1e-12)).all()


@MANY
@given(cases(), st.data())
def test_unchanged_targets_cost_only_the_pull_back(case, data):
    """Hedefin değişmediği günde maliyet, kayan payları geri çekmenin maliyetidir (G-2129): nakitte ya da tek varlıkta 0,
    bölünmüş portföyde en çok oran × payların o günkü kayması."""
    closes, weights, costs = case
    free, paid = run_portfolio(closes, weights), run_portfolio(closes, weights, costs)
    still = (weights.diff().fillna(weights).abs().sum(axis=1) == 0).to_numpy()
    moves = closes.pct_change(fill_method=None).fillna(0.0)
    grown = 1 + free["returns"]
    drifted = weights.shift(1, fill_value=0.0) * (1 + moves)
    drift = (drifted.div(grown, axis=0) - weights).abs()
    rates = pd.DataFrame(costs).reindex(closes.index).fillna(0.0)[list(closes)] / 1e4
    expected = grown * (1 - (drift * rates).sum(axis=1)) - 1
    np.testing.assert_allclose(paid["returns"][still], expected[still], atol=1e-10)
    whole = still & (weights.abs().max(axis=1) == 0).to_numpy()
    np.testing.assert_allclose(paid["returns"][whole], free["returns"][whole], atol=1e-12)


@MANY
@given(cases(assets=1), st.booleans())
def test_one_asset_portfolio_equals_the_single_symbol_engine(case, daily):
    closes, weights, costs = case
    cost = costs["V0"] if daily else 12.5
    one = run_backtest(closes["V0"], weights["V0"], cost)
    many = run_portfolio(closes, weights, {"V0": cost})
    np.testing.assert_allclose(many["equity"], one["equity"], rtol=1e-12)
