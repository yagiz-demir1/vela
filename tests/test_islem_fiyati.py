"""Ertesi gün açılışında işlem: işlem listesi ve kazanan işlem oranı motorun işlem fiyatıyla (G-1065)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.metrics.trades import hit_rate
from vela.ui.workshop import next_open_fill, trade_list
from vela.web.app import create_app

DAYS = pd.bdate_range("2024-01-01", periods=10)
CLOSE = pd.Series([100, 100, 100, 100, 100, 100, 100, 120, 120, 120.0], index=DAYS)
OPEN = pd.Series([100, 100, 100, 100, 100, 130, 100, 100, 110, 120.0], index=DAYS)
FRAME = pd.DataFrame({"open": OPEN, "high": 140.0, "low": 90.0, "close": CLOSE, "volume": 1e6})


def held(first, end, side=1.0):
    return pd.Series(np.where((np.arange(10) >= first) & (np.arange(10) < end), side, 0.0), index=DAYS)


def test_list_shows_the_open_after_the_signal():
    row = trade_list(FRAME, held(4, 7), "next_open").iloc[0]
    assert (row.giris_tarihi, row.giris_fiyati) == (DAYS[5], 130) and (row.cikis_tarihi, row.cikis_fiyati) == (DAYS[8], 110)
    assert row.getiri == pytest.approx(110 / 130 - 1) and row.gun == 3
    old = trade_list(FRAME, held(4, 7)).iloc[0]  # kapanışta işlem değişmedi
    assert (old.giris_tarihi, old.giris_fiyati, old.cikis_fiyati) == (DAYS[4], 100, 120)


def test_signal_on_the_last_day_has_not_traded_yet():
    leaving = trade_list(FRAME, held(4, 9), "next_open").iloc[0]
    assert pd.isna(leaving.cikis_tarihi) and leaving.getiri == pytest.approx(120 / 130 - 1) and leaving.gun == 4
    entering = trade_list(FRAME, held(9, 10), "next_open").iloc[0]
    assert (entering.getiri, entering.gun) == (0, 0) and pd.isna(entering.cikis_tarihi)


def test_day_without_an_open_uses_the_previous_close_like_the_engine():
    opens = OPEN.copy()
    opens.iloc[5] = 0.0
    assert next_open_fill(opens, CLOSE).iloc[4] == 100


@pytest.mark.parametrize("side", [1.0, -1.0])
@pytest.mark.parametrize("seed", range(4))
def test_list_and_rate_agree_with_the_engine(seed, side):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2020-01-01", periods=300)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 300))), index=days)
    opens = close.shift(1).fillna(100) * np.exp(rng.normal(0, 0.015, 300))
    frame = pd.DataFrame({"open": opens, "close": close})
    positions = pd.Series(np.repeat(rng.integers(0, 2, 60), 5) * side, index=days)
    trades = trade_list(frame, positions, "next_open")
    equity = run_backtest(close, positions, cost_bps=0, open_prices=opens, execution="next_open")["equity"]
    assert (1 + trades["getiri"]).prod() == pytest.approx(equity.iloc[-1] / equity.iloc[0])
    assert hit_rate(next_open_fill(opens, close), positions) == pytest.approx((trades["getiri"] > 0).mean())


def test_page_result_uses_the_traded_prices(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    app = create_app(source=lambda ticker, start, end: FRAME, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    code = ("@strateji('t')\ndef s(f, g, p):\n    d = pd.Series(range(len(f.close)), index=f.close.index)\n"
            "    return d == 4, d == 7\n")
    body = client.post("/api/strategy/test", headers={"Origin": "http://127.0.0.1:8000"},
                       json={"code": code, "symbol": "AAPL", "cost_bps": 0, "assumptions": {"execution": "next_open"}}).json()
    assert body["metrics"]["total_return"] == pytest.approx(110 / 130 - 1)
    assert body["metrics"]["hit_rate"] == 0.0
    assert body["trades"][0]["getiri"] == pytest.approx(110 / 130 - 1)
