"""G-1100: tek strateji testinde vergi ve fon gideri sonrası getiri (istekteki `tax` alanı). Ağa çıkılmaz."""

import pandas as pd
import pytest

from tests.test_assumptions_api import MA, OWN, frame, make  # noqa: F401  (make: pytest fixture)
from vela.engine.backtest import run_backtest, run_buy_and_hold
from vela.engine.sessions import half_days
from vela.engine.tax import net_of_tax
from vela.results import history
from vela.strategies.python_strategy import compile_strategy

TAX = {"tax_pct": 25, "exempt_pct": 30, "fund_cost_pct": 0.2}


def run(client, tax=None, code=MA, cost=10, **assumptions):
    body = {"symbol": "GARAN.IS", "timeframe": "1d", "code": code, "cost_bps": cost, "period": "gelistirme",
            "assumptions": assumptions}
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
    # Ana sonuç gibi ilk günün sermayesine göre (al-tut ilk gün giriş maliyetini ödemiş başlar).
    assert after["total_return"] == pytest.approx(expected["final"] / equity.iloc[0] - 1)
    assert after["benchmark_total_return"] == pytest.approx(expected_hold["final"] / hold.iloc[0] - 1)
    assert after["tax"] == pytest.approx(expected["tax"] / equity.iloc[0])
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


def test_next_open_fills_are_taxed_on_the_fill_day(make):
    # Gün i'nin pozisyonu i+1'in açılışında başlar: vergi hesabı bir gün kaydırılmış pozisyonu görür.
    after = run(make(), {"tax_pct": 25, "exempt_pct": 30}, execution="next_open").json()["after_costs"]
    prices = frame("GARAN.IS")
    positions = compile_strategy(MA).positions(prices)
    equity = run_backtest(prices["close"], positions, cost_bps=10, open_prices=prices["open"],
                          execution="next_open")["equity"]
    expected = net_of_tax(equity, positions.shift(1, fill_value=0.0), tax_rate=0.25, taxable_share=0.7, opens=True)
    assert after["total_return"] == pytest.approx(expected["final"] - 1)
    unshifted = net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7)
    assert after["total_return"] != pytest.approx(unshifted["final"] - 1)


def test_intraday_strategy_realizes_its_gain_every_day(make):
    # Her gün açılışta alıp kapanışta satan strateji: kazanç o gün gerçekleşir, vergi sona ertelenmez.
    code = '@strateji(ad="Hep gün içi", zaman="gun_ici")\ndef h(f, g, p):\n    return f.open > 0\n'
    body = run(make(), {"tax_pct": 25}, code=code, cost=0).json()  # maliyetsiz: her gün ödenen maliyet kazancı silmesin
    prices = frame("GARAN.IS")
    steps, positions, _ = half_days(prices, pd.Series(1.0, index=prices.index), "gun_ici", None, prices)
    equity = run_backtest(steps["close"], positions, cost_bps=0)["equity"].iloc[1:]
    expected = net_of_tax(equity, positions.iloc[1:], tax_rate=0.25)
    assert body["after_costs"]["total_return"] == pytest.approx(expected["final"] / equity.iloc[0] - 1)
    deferred = net_of_tax(equity, pd.Series(1.0, index=equity.index), tax_rate=0.25)  # hiç satılmamış gibi
    assert body["after_costs"]["total_return"] != pytest.approx(deferred["final"] / equity.iloc[0] - 1)
    assert body["after_costs"]["total_return"] <= body["metrics"]["total_return"]
