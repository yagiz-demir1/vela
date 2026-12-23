"""G-1100: tek strateji testinde vergi ve fon gideri sonrası getiri (istekteki `tax` alanı). Ağa çıkılmaz."""

import pandas as pd
import pytest

from tests.test_assumptions_api import MA, OWN, frame, make  # noqa: F401  (make: pytest fixture)
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.engine.tax import net_of_tax
from vela.results import history
from vela.strategies.python_strategy import compile_strategy

TAX = {"tax_pct": 25, "exempt_pct": 30, "fund_cost_pct": 0.2}


def run(client, tax=None):
    body = {"symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme"}
    if tax is not None:
        body["tax"] = tax
    return client.post("/api/strategy/test", json=body, headers=OWN)


def test_without_tax_the_result_is_unchanged(make, tmp_path):
    client = make()
    plain = run(client).json()
    assert plain["after_costs"] is None
    assert not any("Vergi" in note for note in plain["notes"])
    zero = run(client, {"tax_pct": 0, "exempt_pct": 30, "fund_cost_pct": 0}).json()  # oranlar 0: kapalı
    assert zero["after_costs"] is None and zero["metrics"] == plain["metrics"]
    assert "tax" not in history.get_result(str(tmp_path / "sonuc.sqlite"), zero["history_id"])["assumptions"]


def test_tax_and_fund_cost_are_reported_beside_the_unchanged_result(make, tmp_path):
    client = make()
    plain, taxed = run(client).json(), run(client, TAX).json()
    assert taxed["metrics"] == plain["metrics"] and taxed["benchmark"] == plain["benchmark"]  # ana sonuç aynı

    prices = frame("GARAN.IS")
    positions = compile_strategy(MA).positions(prices)
    equity = run_backtest(prices["close"], positions, cost_bps=10)["equity"]
    hold = run_buy_and_hold(prices["close"], cost_bps=10)["equity"]
    expected = net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7, fund_rate=0.002)
    expected_hold = net_of_tax(hold, pd.Series(1.0, index=hold.index), tax_rate=0.25, taxable_share=0.7,
                               fund_rate=0.002)
    after = taxed["after_costs"]
    assert after["settings"] == {"tax_pct": 25.0, "exempt_pct": 30.0, "fund_cost_pct": 0.2}
    assert after["total_return"] == pytest.approx(expected["final"] - 1)
    assert after["benchmark_total_return"] == pytest.approx(expected_hold["final"] - 1)
    assert after["tax"] == pytest.approx(expected["tax"])
    assert after["total_return"] < plain["metrics"]["total_return"]
    assert after["annual_return"] < plain["metrics"]["annual_return"]
    assert any(note.startswith("Vergi") for note in taxed["notes"])
    stored = history.get_result(str(tmp_path / "sonuc.sqlite"), taxed["history_id"])["assumptions"]
    assert stored["tax"] == {"tax_pct": 25.0, "exempt_pct": 30.0, "fund_cost_pct": 0.2}


def test_fund_cost_alone_is_reported_without_tax(make):
    after = run(make(), {"fund_cost_pct": 0.5}).json()["after_costs"]
    assert after["tax"] == 0.0 and after["benchmark_total_return"] is not None


@pytest.mark.parametrize("tax", [{"tax_pct": 150}, {"exempt_pct": -1}, {"fund_cost_pct": 50}, {"oran": 1}])
def test_invalid_tax_settings_are_rejected(make, tax):
    assert run(make(), tax).status_code == 422
