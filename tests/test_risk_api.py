"""Risk ayarları strateji testinde ve toplu testte (`risk` alanı). Ağa çıkılmaz."""

import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.risk import RiskRules, apply_trade_rules, stop_distance
from vela.metrics import equity_metrics
from vela.strategies.python_strategy import compile_strategy
from vela.ui import watchlists
from test_assumptions_api import MA, OWN, frame, make  # noqa: F401  (fikstür)

BANKS = ["GARAN.IS", "AKBNK.IS", "YKBNK.IS"]


def run(client, risk=None, symbol="GARAN.IS"):
    body = {"symbol": symbol, "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme"}
    if risk is not None:
        body["risk"] = risk
    return client.post("/api/strategy/test", json=body, headers=OWN)


def batch(client, risk=None):
    body = {"code": MA, "universe": "Bankalar", "cost_bps": 10}
    if risk is not None:
        body["risk"] = risk
    return client.post("/api/strategy/batch", json=body, headers=OWN)


def test_no_risk_is_the_old_behaviour(make):
    client = make()
    plain = run(client).json()
    assert plain["risk"] is None
    assert run(client, {}).json()["metrics"] == plain["metrics"]


def test_stop_and_size_change_the_result_as_the_engine_says(make):
    client = make()
    body = run(client, {"risk_pct": 1, "stop_atr": 2}).json()
    prices = frame("GARAN.IS")
    raw = compile_strategy(MA).positions(prices)
    rules = RiskRules(risk_pct=1, stop_atr=2)
    sized, info = apply_trade_rules(prices["close"], raw, stop_distance(prices, rules), 1)
    expected = equity_metrics(run_backtest(prices["close"], sized, cost_bps=10)["equity"])
    assert body["metrics"]["total_return"] == pytest.approx(expected["total_return"])
    risk = body["risk"]
    assert risk["stops"] == info["stops"] and risk["trades"] == info["trades"]
    assert 0 < risk["avg_size"] < 1
    # Karşılaştırma: kurallar olmadan aynı test
    assert risk["without"]["total_return"] == pytest.approx(run(client).json()["metrics"]["total_return"])
    assert any("kapanışla kontrol" in note for note in body["notes"])


def test_drawdown_limit_stops_trading(make):
    client = make()
    body = run(client, {"max_drawdown_pct": 3}).json()
    halted = body["risk"]["halted"]
    assert halted is not None
    assert body["metrics"]["max_drawdown"] >= -0.05  # durduktan sonra düşüş büyümez (çıkış maliyeti + gün)
    assert body["trades"] and all(trade["giris_tarihi"] < halted for trade in body["trades"])
    assert any("Azami düşüş" in note for note in body["notes"])


def test_inconsistent_risk_is_rejected(make):
    client = make()
    assert run(client, {"risk_pct": 1}).status_code == 422  # zarar kes mesafesi yok
    assert run(client, {"stop_pct": 2, "stop_atr": 2}).status_code == 422
    assert run(client, {"bilinmeyen": 1}).status_code == 422


def test_batch_applies_risk_per_symbol_and_limit_to_portfolio(make):
    watchlists.save_watchlist("Bankalar", BANKS)
    client = make()
    plain = batch(client).json()
    assert plain["risk"] is None
    body = batch(client, {"stop_pct": 1, "max_drawdown_pct": 2}).json()
    assert body["risk"]["stops"] > 0
    assert body["risk"]["halted"] is not None
    assert body["summary"]["portfolio"] != plain["summary"]["portfolio"]
    assert body["risk"]["without"] == {key: plain["summary"]["portfolio"][key] for key in body["risk"]["without"]}
    assert any("portföy" in note.lower() and "düşüş" in note.lower() for note in body["notes"])


def test_risk_box_counts_only_trades_before_the_halt():
    """G-1097: düşüş sınırı işlemi durdurduktan sonraki girişler ve zarar kesler yapılmadı; kutuda sayılmaz."""
    import numpy as np

    from vela.web.risk_settings import RiskSettings, risk_summary

    days = pd.bdate_range("2024-01-01", periods=12)
    close = pd.Series([100, 101, 90, 100, 101, 102, 90, 100, 101, 90, 100, 101.0], index=days)
    raw = pd.Series([1, 1, 1, 0, 1, 1, 1, 0, 1, 1, 0, 0.0], index=days)
    _, info = apply_trade_rules(close, raw, pd.Series(0.05, index=days), None)
    assert (info["trades"], info["stops"]) == (3, 3)
    settings = RiskSettings(stop_pct=5, max_drawdown_pct=25)
    whole = risk_summary(settings, info, None)
    assert (whole["trades"], whole["stops"]) == (3, 3)
    halted = risk_summary(settings, info, days[5])  # ikinci işlem sürerken durdu
    assert (halted["trades"], halted["stops"]) == (2, 1)
    sized = {**info, "entry_sizes": [1.0, 1.0, 0.2], "avg_size": 2.2 / 3}
    assert risk_summary(settings, sized, days[5])["avg_size"] == 1.0  # durmadan sonraki küçük işlem ortalamaya girmez
    assert np.isfinite(info["avg_size"])
