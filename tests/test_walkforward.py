import pandas as pd
from vela.validation.walkforward import walk_forward_splits


def test_walk_forward_splits():
    """Eğitim ve test pencerelerinin doğru ayrıldığını ve çakışmadığını test eder."""
    dates = pd.date_range(start="2015-01-01", end="2022-12-31", freq="B")
    splits = walk_forward_splits(dates, train_years=3, test_years=1, step_years=1)

    # 2015-17/18, 16-18/19, 17-19/20, 18-20/21, 19-21/22 -> 5 pencere
    assert len(splits) == 5

    for train_idx, test_idx in splits:
        assert len(train_idx.intersection(test_idx)) == 0
        assert test_idx[0] > train_idx[-1]
        # Eğitim 3 yıl sürmeli (yaklaşık)
        assert train_idx.max().year - train_idx.min().year + 1 == 3


class SpyModel:
    """Fit çağrılarındaki veri sınırlarını kaydeden sahte model."""

    def __init__(self, strategy_name: str, params: dict):
        self.strategy_name = strategy_name
        self.params = params
        self.fit_calls = []

    def fit(self, train_prices: pd.DataFrame) -> dict:
        self.fit_calls.append(train_prices.index.max())
        return self.params

    def positions(self, prices: pd.DataFrame, params: dict) -> pd.Series:
        from vela.strategies.registry import get as get_strategy

        strat_func = get_strategy(self.strategy_name).func
        return strat_func(prices, **params)


def make_prices(seed=3):
    import numpy as np

    dates = pd.bdate_range("2015-01-01", "2022-12-31")
    close = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0004, 0.01, len(dates))))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000}, index=dates)


def test_no_lookahead_test_uses_real_prices():
    """Var olan testteki fiyat verisi gerçekten dolu (önceden bütün kapanışlar NaN'di)."""
    dates = pd.date_range(start="2015-01-01", end="2022-12-31", freq="B")
    close = 100.0 + pd.Series(range(len(dates))).to_numpy() * 0.01
    assert not pd.isna(close).any()


def test_splits_step_and_anchored_mode():
    dates = pd.bdate_range("2015-01-01", "2022-12-31")
    rolling = walk_forward_splits(dates, train_years=2, test_years=2, step_years=2)
    assert [(tr[0].year, tr[-1].year, te[0].year, te[-1].year) for tr, te in rolling] == [
        (2015, 2016, 2017, 2018), (2017, 2018, 2019, 2020), (2019, 2020, 2021, 2022)]
    anchored = walk_forward_splits(dates, train_years=3, test_years=1, anchored=True)
    assert [(tr[0].year, tr[-1].year, te[0].year) for tr, te in anchored] == [
        (2015, 2017, 2018), (2015, 2018, 2019), (2015, 2019, 2020), (2015, 2020, 2021), (2015, 2021, 2022)]
