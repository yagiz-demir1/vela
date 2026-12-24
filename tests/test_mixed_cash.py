"""G-1400: farklı para birimli portföyde her sembolün boştaki parası kendi parasının faizini kazanır; sıra önemsizdir."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.mixed_cash import MixedCash, per_asset
from vela.engine.portfolio import equal_weight, run_portfolio
from vela.metrics.trades import without_best_trades
from vela.web.assumptions import Assumptions
from vela.web.portfolio_measure import evaluate_universe

INDEX = pd.bdate_range("2015-01-01", "2019-12-31", name="date")
RATES = pd.DataFrame({"A": 0.001, "B": 0.003}, index=INDEX)
SYMBOLS = ("^NDX", "XU100.IS")


@pytest.fixture(autouse=True)
def rates_dir(tmp_path, monkeypatch):
    for currency, annual in (("USD", 2), ("TRY", 20), ("EUR", 1)):
        (tmp_path / f"{currency}.csv").write_text(f"date,annual_pct\n2010-01-01,{annual}\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path))


def frame(name):
    rng = np.random.default_rng(sum(map(ord, name)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6}, index=INDEX)


def flat():
    return pd.DataFrame({"A": 10.0, "B": 10.0}, index=INDEX)


@pytest.mark.parametrize("weight_a, weight_b, daily", [
    (0.0, 0.0, 0.002),    # iki pay da boşta: yarısı 0,001, yarısı 0,003
    (0.5, 0.0, 0.0015),   # A yatırımda: yalnız B'nin yarısı bekler
    (0.0, 0.5, 0.0005),
    (0.5, 0.5, 0.0),
])
def test_each_share_earns_its_own_rate(weight_a, weight_b, daily):
    weights = pd.DataFrame({"A": weight_a, "B": weight_b}, index=INDEX)
    cash = MixedCash(RATES, equal_weight(flat()))
    equity = run_portfolio(flat(), weights, cash_returns=cash)["equity"]
    assert equity.iloc[-1] == pytest.approx((1 + daily) ** (len(INDEX) - 1))


def test_futures_short_earns_interest_in_its_own_currency():
    weights = pd.DataFrame({"A": 0.5, "B": -0.5}, index=INDEX)  # B'de açığa satış: payının iki katı bekler
    cash = MixedCash(RATES, equal_weight(flat()))
    equity = run_portfolio(flat(), weights, cash_returns=cash, short_interest=["B"])["equity"]
    assert equity.iloc[-1] == pytest.approx(1.003 ** (len(INDEX) - 1))


def test_one_rate_gives_the_single_series_result():
    closes = pd.DataFrame({name: frame(name)["close"] for name in ("A", "B")})
    weights = equal_weight(closes).where(closes > closes.rolling(20).mean(), 0.0)
    cash = pd.Series(np.linspace(0, 0.001, len(INDEX)), index=INDEX)
    mixed = MixedCash(pd.DataFrame({"A": cash, "B": cash}), equal_weight(closes))
    pd.testing.assert_frame_equal(run_portfolio(closes, weights, 10, cash_returns=mixed), run_portfolio(closes, weights, 10, cash_returns=cash))


def test_missed_interest_of_a_trade_is_in_its_own_currency():
    closes = flat() * np.linspace(1, 1.5, len(INDEX))[:, None]  # günde ~%0,03: A'nın faizinden az, B'ninkinden de az
    weights = pd.DataFrame({"A": 0.5, "B": 0.5}, index=INDEX)
    rates = RATES.assign(A=0.0)  # A'da faiz yok: A işlemi kazandırdı, B işlemi faizin altında kaldı
    left, _ = without_best_trades(closes, weights, 5, cash=MixedCash(rates))
    assert (left["A"] == 0).all() and (left["B"] == 0.5).all()
    assert per_asset(MixedCash(rates), ["B", "A"])[0].tolist() == [0.003, 0.0]


def fx(symbol):
    if symbol not in ("USDTRY=X", "EURUSD=X"):
        raise ValueError(symbol)
    rate = np.linspace(2.0, 6.0, len(INDEX)) if symbol == "USDTRY=X" else np.full(len(INDEX), 1.1)
    return pd.DataFrame({"close": rate}, index=INDEX)


def measured(symbols, currency, held=lambda symbol, close: close > close.rolling(50).mean()):
    frames = {symbol: frame(symbol) for symbol in symbols}
    positions = {symbol: held(symbol, df["close"]).astype(float) for symbol, df in frames.items()}
    return evaluate_universe(frames, positions, 10.0, Assumptions(cash="rate", currency=currency), fx, compare_cash=True)


@pytest.mark.parametrize("currency", ["local", "USD", "EUR", "TRY"])
def test_symbol_order_does_not_change_the_list_result(currency):
    first, second = measured(SYMBOLS, currency), measured(SYMBOLS[::-1], currency)
    for part in ("metrics", "benchmark", "without_best", "cost"):
        assert first[part] == pytest.approx(second[part]), part
        if part in first["alt"]:
            assert first["alt"][part] == pytest.approx(second["alt"][part]), part
    assert first["real"] == second["real"]
    assert any("kendi para biriminin faizini kazandı (TRY, USD)" in note for note in first["notes"])


def test_index_in_cash_earns_dollars_not_lira():
    """Hep nakitte duran NASDAQ payı, lira değer kaybederken dolar olarak kalır (eskiden TL mevduat sayılıyordu)."""
    out = measured(SYMBOLS, "USD", held=lambda symbol, close: close < 0)
    lira = measured(SYMBOLS[1:], "USD", held=lambda symbol, close: close < 0)
    dollar = measured(SYMBOLS[:1], "USD", held=lambda symbol, close: close < 0)
    assert dollar["metrics"]["total_return"] == pytest.approx(1.02 ** 5 - 1, abs=0.01)
    assert lira["metrics"]["total_return"] == pytest.approx(1.2 ** 5 / 3 - 1, abs=0.03)  # 2 TL'den 6 TL'ye çıkan dolar
    assert lira["metrics"]["total_return"] < out["metrics"]["total_return"] < dollar["metrics"]["total_return"]


def test_interest_starts_on_the_first_day_even_if_that_market_is_on_holiday():
    from vela.web.portfolio_measure import period_cash
    frames = {symbol: frame(symbol) for symbol in SYMBOLS}
    start = INDEX[300]
    lira = next(symbol for symbol in SYMBOLS if symbol.endswith(".IS"))
    frames[lira] = frames[lira].drop(INDEX[300:305])  # dönem o borsanın tatilinde başlıyor
    cash = period_cash(frames, INDEX[300:], Assumptions(cash="rate", currency="local"), fx)[0]
    assert (cash.table.loc[INDEX[301:306], lira] > 0).all() and cash.table.index[0] == start


def test_old_sessions_keep_the_interest_they_were_measured_with():
    from vela.web.portfolio_measure import portfolio_cash
    assumptions = Assumptions(cash="rate", currency="local")
    for symbols in (SYMBOLS, SYMBOLS[::-1]):
        old = portfolio_cash({symbol: frame(symbol) for symbol in symbols}, assumptions, fx, history=False)[0]
        first = portfolio_cash({symbols[0]: frame(symbols[0])}, assumptions, fx, history=False)[0]
        pd.testing.assert_series_equal(old, first)  # eşitlikte listede ilk gelenin faizi
