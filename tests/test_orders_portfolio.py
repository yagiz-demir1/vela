"""G-1450: gün içi emirler strateji karmasında. Kol tek testle ve toplu testle, aynı iki kol tek testle aynı sonucu verir.

Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.test_orders_api import OWN, PLAIN, STOPPED, TREND, batch, client, frame, pair, result_of  # noqa: F401 (sabitler ve hazırlıklar)
from vela.engine.orders import emir, prepared_orders
from vela.web.assumptions import Assumptions
from vela.web.order_measure import IN_CODE_AND_WINDOW, order_steps
from vela.web.portfolio_steps import StepGrid

DIP = '@strateji(ad="Dip")\ndef d(f, g, p):\n    ucuz = f.close < g.sma(20)\n    return ucuz, ~ucuz, emir(limit=1, takip=6)\n'


def mix(client, *sleeves, status=200, **body):
    rows = [{"code": code, **({"universe": where} if where == "İkili" else {"symbol": where})} for code, where in sleeves]
    answer = client.post("/api/strategy/portfolio", headers=OWN, json={"sleeves": rows, "cost_bps": 5, **body})
    assert answer.status_code == status, answer.text
    return answer.json()


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_a_sleeve_equals_the_single_test(client, execution):
    (Path(os.environ["VELA_FAIZ_DIR"]) / "USD.csv").write_text("date,annual_pct\n2010-01-01,6\n", encoding="utf-8")
    choice = {"assumptions": {"cash": "rate", "execution": execution}}
    data = mix(client, (STOPPED, "AAPL"), (DIP, "MSFT"), **choice)
    for sleeve, code, symbol in zip(data["sleeves"], (STOPPED, DIP), ("AAPL", "MSFT")):
        alone = result_of(client, code, symbol=symbol, **choice)["metrics"]
        for key in ("total_return", "sharpe", "max_drawdown", "trades", "sortino", "profit_factor", "hit_rate"):
            assert sleeve["metrics"][key] == pytest.approx(alone[key]), key
    assert data["orders"]["takes"] > 0 and data["orders"]["trails"] > 0 and data["orders"]["filled"] > 0
    assert any("Emirler gün içinde" in note for note in data["notes"])


def test_two_equal_sleeves_equal_the_single_test(client):
    data = mix(client, (STOPPED, "AAPL"), (STOPPED, "AAPL"))
    alone = result_of(client)["metrics"]
    assert data["portfolio"]["total_return"] == pytest.approx(alone["total_return"])
    assert data["portfolio"]["max_drawdown"] == pytest.approx(alone["max_drawdown"])
    assert data["portfolio"]["hit_rate"] == pytest.approx(alone["hit_rate"])
    assert data["portfolio"]["profit_factor"] == pytest.approx(alone["profit_factor"], rel=0.01)
    assert data["correlation"]["matrix"][0][1] == pytest.approx(1.0)


def test_a_list_sleeve_equals_the_batch_portfolio(client, pair):
    portfolio = batch(client)["summary"]["portfolio"]
    sleeve = mix(client, (STOPPED, "İkili"), (PLAIN, "AAPL"))["sleeves"][0]["metrics"]
    assert sleeve["total_return"] == pytest.approx(portfolio["total_return"])
    assert sleeve["sharpe"] == pytest.approx(portfolio["sharpe"])


def test_window_orders_equal_the_same_orders_in_code(client):
    rules = {"stop_pct": 5, "take_pct": 8, "stop_fill": "intraday"}
    window = mix(client, (PLAIN, "AAPL"), (PLAIN, "MSFT"), risk=rules)
    code = mix(client, (STOPPED, "AAPL"), (STOPPED, "MSFT"))
    assert window["portfolio"] == code["portfolio"] and window["orders"] == code["orders"]
    refused = mix(client, (PLAIN, "AAPL"), (STOPPED, "MSFT"), risk=rules, status=400)
    assert refused["detail"] == f"2. strateji: {IN_CODE_AND_WINDOW}"


@pytest.mark.parametrize("extra", [{}, {"risk": {"vol_target_pct": 20}}, {"risk": {"max_drawdown_pct": 8}},
                                   {"assumptions": {"limits": "market"}}])
def test_an_order_that_never_fires_changes_nothing(client, extra):
    never = PLAIN.replace("~ust", "~ust, emir(kar_al=1000)")
    plain = mix(client, (PLAIN, "AAPL"), (PLAIN, "THYAO.IS"), **extra)
    ordered = mix(client, (never, "AAPL"), (PLAIN, "THYAO.IS"), **extra)
    assert plain["orders"] is None and ordered["orders"]["takes"] == 0
    for key in ("total_return", "sharpe", "max_drawdown", "trades"):
        assert ordered["portfolio"][key] == pytest.approx(plain["portfolio"][key]), key
    assert ordered["benchmark"] == plain["benchmark"]
    assert (ordered["risk"] or {}).get("halted") == (plain["risk"] or {}).get("halted")


def test_drawdown_limit_stops_the_whole_account(client):
    free = mix(client, (STOPPED, "AAPL"), (PLAIN, "MSFT"))["portfolio"]
    limited = mix(client, (STOPPED, "AAPL"), (PLAIN, "MSFT"), risk={"max_drawdown_pct": 5})
    assert limited["risk"]["halted"] and limited["portfolio"]["max_drawdown"] > free["max_drawdown"]
    # emir sayıları da durdurulan güne kadardır
    everything = mix(client, (STOPPED, "AAPL"), (PLAIN, "MSFT"))["orders"]
    assert 0 < limited["orders"]["trades"] < everything["trades"] and limited["orders"]["takes"] < everything["takes"]
    assert limited["risk"]["without"]["total_return"] == pytest.approx(free["total_return"])


def test_mixed_execution_is_explained(client):
    data = mix(client, (STOPPED, "AAPL"), (PLAIN, "MSFT"), assumptions={"execution": "next_open"})
    assert any("emirsizlerde ertesi günün kapanışından" in note for note in data["notes"])


def test_each_sleeve_trades_the_same_symbol_at_its_own_price():
    index = pd.bdate_range("2024-01-01", periods=3, name="date")
    prices = pd.DataFrame([(100, 101, 99, 100), (100, 101, 90, 92), (92, 93, 91, 92)], index=index,
                          columns=["open", "high", "low", "close"], dtype=float).assign(volume=1.0)
    signal = pd.Series(1.0, index=index)
    stepped = [{"AAPL": order_steps(prices, prices["close"], signal, "AAPL", prepared_orders(emir(stop=stop), index), None,
                                    "kapanis", Assumptions(), prices)} for stop in (5, 7)]
    closes = prices[["close"]].set_axis(["AAPL"], axis=1)
    grid = StepGrid(closes, stepped)
    for number, exit_price in enumerate((95.0, 93.0)):
        chosen = grid.account_positions(number, {"AAPL": signal})["AAPL"].reindex(grid.account.index).ffill()
        assert grid.account.at[chosen.index[chosen.eq(0)][0], "AAPL"] == pytest.approx(exit_price)
        alone, _ = grid.sleeve(number, {"AAPL": signal}, ["AAPL"])
        assert alone["AAPL"].tolist() == pytest.approx([100.0, exit_price, 92.0, 92.0])
    assert grid.account["AAPL"].tolist() == pytest.approx([100.0, 95.0, 93.0, 92.0, 92.0])


def test_the_account_is_close_to_the_sum_of_its_sleeves(client):
    """Bağımsız hesap: günlük pay korunur, hesabın günü kolların o günkü getirisinin ortalamasıdır."""
    codes = [TREND + f", emir(stop={stop}, kar_al={take})\n" for stop, take in ((3, 5), (6, 9))]
    data = mix(client, *((code, "AAPL") for code in codes), cost_bps=0)
    prices = frame("AAPL").loc[:"2021-12-31"]
    above = prices["close"] > prices["close"].rolling(20).mean()
    signal, fresh = above.astype(float), above & ~above.shift(1, fill_value=False)
    days = []
    for stop, take in ((3, 5), (6, 9)):
        steps = order_steps(prices, prices["close"], signal, "AAPL", prepared_orders(emir(stop=stop, kar_al=take), prices.index),
                            fresh, "kapanis", Assumptions(), prices)
        moves = 1 + steps.positions.shift(1).fillna(0) * steps.local["close"].pct_change().fillna(0)
        days.append(moves.groupby(moves.index.normalize()).prod() - 1)
    assert data["portfolio"]["total_return"] == pytest.approx(np.prod(1 + (days[0] + days[1]) / 2) - 1, abs=0.01)
