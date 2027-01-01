"""G-1530 (bulgular-13): VIX, getiri eğrisi ve başka saat dilimindeki endeks haftalık ve aylık mumda bir dönem geriden
gelmez; mumun son gününe kadar bilinen son günlük kapanış yazılır. Geleceğe bakılmaz. Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data.store import resample_prices
from vela.indicators import registry, relative
from vela.strategies.sandbox import run_strategy_code, run_strategy_code_many
from vela.web.app import create_app

DAYS = pd.bdate_range("2024-01-02", "2026-12-24", name="date")  # son gün perşembe: hafta ve ay sürüyor
PERIODS = ["1w", "1mo"]


def frame(close, index=DAYS):
    close = pd.Series(np.asarray(close, dtype=float), index=index)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1000.0})


def walk(seed, n=len(DAYS)):
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0003, 0.015, n)))


VIX, TNX, IRX = frame(walk(1) / 5), frame(walk(2) / 25), frame(walk(3) / 30)
DATA = {"^VIX": VIX, "^TNX": TNX, "^IRX": IRX, "^GSPC": frame(walk(4)), "XU100.IS": frame(walk(5))}


def bars(symbol, timeframe, daily=None):
    result = resample_prices(frame(walk(9)) if daily is None else daily, timeframe)
    result.attrs.update(symbol=symbol, timeframe=timeframe)
    return result


def load(ticker, timeframe):
    return DATA[ticker] if timeframe == "1d" else resample_prices(DATA[ticker], timeframe)


def compute(name, prices, **params):
    with relative.use_loader(load):
        return registry.compute(name, prices, **params)[name]


def day_before(close, dates):
    """Her tarihten önceki son iş gününün kapanışı."""
    return [close[close.index < day].iloc[-1] for day in dates]


@pytest.mark.parametrize("timeframe", PERIODS)
@pytest.mark.parametrize("symbol", ["AAPL", "^GSPC", "THYAO.IS"])
def test_vix_and_yield_curve_are_not_a_whole_period_late(symbol, timeframe):
    prices = bars(symbol, timeframe)
    assert compute("vix", prices).tolist() == pytest.approx(day_before(VIX["close"], prices.index))
    curve = TNX["close"] - IRX["close"]
    assert compute("getiri_egrisi", prices).tolist() == pytest.approx(day_before(curve, prices.index))


@pytest.mark.parametrize("timeframe", PERIODS)
def test_an_index_of_another_market_is_not_a_whole_period_late(timeframe):
    prices = bars("THYAO.IS", timeframe)
    ratio = compute("goreli_guc", prices, endeks=2, window=0)
    expected = 100 * prices["close"].to_numpy() / np.array(day_before(DATA["^GSPC"]["close"], prices.index))
    assert ratio.tolist() == pytest.approx(expected.tolist())


@pytest.mark.parametrize("timeframe", PERIODS)
def test_the_same_market_uses_the_same_day_even_if_the_index_is_a_day_ahead(timeframe):
    """Hissenin son günü endeksinkinden eskiyse (geç inen ya da durdurulmuş hisse) eskiden önceki dönemin endeksi yazıyordu."""
    prices = bars("THYAO.IS", timeframe, frame(walk(9)).iloc[:-1])
    ratio = compute("goreli_guc", prices, endeks=0, window=0)
    expected = 100 * prices["close"].to_numpy() / DATA["XU100.IS"]["close"][prices.index].to_numpy()
    assert ratio.tolist() == pytest.approx(expected.tolist())


@pytest.mark.parametrize("timeframe", PERIODS)
def test_no_bar_sees_its_own_day_or_later(timeframe, monkeypatch):
    prices = bars("AAPL", timeframe)
    before = compute("vix", prices)
    changed = VIX.copy()
    cut = prices.index[-5]
    changed.loc[changed.index >= cut] = 999.0  # o mumun son gününden itibaren bütün VIX değerleri değişir
    monkeypatch.setitem(DATA, "^VIX", changed)
    after = compute("vix", prices)
    assert after.loc[:cut].tolist() == before.loc[:cut].tolist() and after.iloc[-1] == 999.0


def test_the_chart_answer_ends_near_today(tmp_path):
    data = {**DATA, "AAPL": frame(walk(9))}
    client = TestClient(create_app(source=lambda ticker, start, end: data[ticker], store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite"), base_url="http://127.0.0.1:8000")
    for timeframe in ("1d", *PERIODS):
        answer = client.get("/api/indicator", params={"symbol": "AAPL", "timeframe": timeframe, "name": "vix"})
        assert answer.json()["series"][0]["points"][-1]["value"] == pytest.approx(VIX["close"].iloc[-2]), timeframe


def probe(call):
    return f'@strateji(ad="x")\ndef x(f, g, p):\n    r = {call}\n    return r > 20, r < 20\n'


@pytest.mark.parametrize("name,rule", [("haftalik", "W-SUN"), ("aylik", "ME")])
def test_strategy_sees_the_finished_period_and_nothing_later(name, rule):
    """`g.haftalik.vix()`: pazartesi, biten haftanın cuma kapanışı (eskiden bir önceki haftanınki)."""
    prices = frame(walk(9))
    result = run_strategy_code(probe(f"g.{name}.vix()"), prices, symbol="AAPL", read_daily=DATA.__getitem__)
    assert result["lookahead"] == []
    known = VIX["close"].set_axis(VIX.index + pd.Timedelta(days=1)).resample(rule).last()  # dönem bitmeden bilinen
    known.index += pd.Timedelta(days=1)  # dönem bittikten sonraki gün kullanılır
    seen = known.reindex(DAYS, method="ffill")
    expected = np.where(seen > 20, 1, np.where(seen < 20, 0, np.nan))[60:]
    assert result["positions"].iloc[60:].tolist() == expected.tolist()


@pytest.mark.parametrize("call,ticker", [("g.haftalik.vix()", "^VIX"), ("g.haftalik.goreli_guc(0, 5)", "^NDX"),
                                         ("g.aylik.vix()", "^VIX")])
def test_a_recorded_day_waits_for_the_finished_period(call, ticker):
    """Takip kaydı: pazartesi (ay başında) karar verilirken cuma kapanışı gelmediyse beklenir, eski değer kaydedilmez."""
    last = "2026-12-21" if "haftalik" in call else "2026-12-01"
    prices = frame(walk(9))[:last]
    data = {**DATA, "^NDX": frame(walk(6))}

    def reader(until):
        return lambda symbol: data[symbol][:until]

    def run(until):
        return run_strategy_code_many(probe(call), {"AAPL|son": prices}, read_daily=reader(until), fresh=True)

    complete, missing = ("2026-12-18", "2026-12-17") if "haftalik" in call else ("2026-11-30", "2026-11-26")
    assert run(complete)["positions"]
    with pytest.raises(ValueError, match="henüz gelmedi"):
        run(missing)
