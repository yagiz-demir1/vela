"""G-2259: başka parada ölçülen testin işlem tablosunda getiri, uçlar ve net getiri aynı paradadır; fiyatlar grafikteki gibi yereldir."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.ui import watchlists
from vela.ui.workshop import add_excursions, measured_bars, trade_list
from vela.web.app import create_app
from vela.web.assumptions import price_unit

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2019-01-02", "2021-12-31", name="date")
RNG = np.random.default_rng(3)
CLOSE = 100 * np.exp(np.cumsum(RNG.normal(0.0005, 0.015, len(INDEX))))
RATE = np.linspace(6, 14, len(INDEX))

CROSS = '@strateji(ad="Ort")\ndef s(f, g, p):\n    return f.close > g.sma(20), f.close < g.sma(20)\n'
STOP = ('@strateji(ad="Stoplu")\ndef s(f, g, p):\n    emir(stop=0.04, kar_al=0.05, takip=0.03)\n'
        '    return f.close > g.sma(20), f.close < g.sma(20)\n')
GAP = '@strateji(ad="Gün içi", zaman="gun_ici")\ndef s(f, g, p):\n    return f.open <= f.dun.close * 1.003\n'
NIGHT = '@strateji(ad="Gece", zaman="gecelik")\ndef s(f, g, p):\n    return f.close > g.sma(3)\n'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")

    def frame(ticker, start, end):
        close = RATE if ticker == "USDTRY=X" else CLOSE
        opens = np.r_[close[0], close[:-1]] * (1 if ticker == "USDTRY=X" else 1.002)
        return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.01, "low": np.minimum(opens, close) * 0.99,
                             "close": close, "volume": 1e6}, index=INDEX)
    return TestClient(create_app(source=frame, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite"), base_url=BASE)


def post(client, code, currency, path="test", **body):
    execution = body.pop("execution", "close")
    response = client.post(f"/api/strategy/{path}", headers=OWN, json={
        "code": code, "symbol": "AAPL", "cost_bps": 0, "assumptions": {"currency": currency, "execution": execution}, **body})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(("code", "execution"), [(CROSS, "close"), (CROSS, "next_open"), (STOP, "close"), (GAP, "close"), (NIGHT, "close")])
def test_gross_and_net_return_agree_when_trading_is_free(client, code, execution):
    local, lira = (post(client, code, currency, execution=execution) for currency in ("local", "TRY"))
    assert lira["trade_currency"] == {"price": "USD", "result": "TRY"} and local["trade_currency"] is None
    assert len(lira["trades"]) == len(local["trades"]) > 5
    for here, there in zip(local["trades"], lira["trades"]):
        assert there["getiri"] == pytest.approx(there["net_getiri"])
        assert there["en_kotu"] <= min(there["getiri"], 0) + 1e-12 and there["en_iyi"] >= max(there["getiri"], 0) - 1e-12
        assert (there["giris_fiyati"], there["cikis_fiyati"]) == (here["giris_fiyati"], here["cikis_fiyati"])
    if code != GAP:  # gün içinde alınıp satılanda kur aynıdır
        assert any(there["getiri"] > here["getiri"] + 1e-4 for here, there in zip(local["trades"], lira["trades"]))


@pytest.mark.parametrize("missing", [0.0, np.nan])
def test_missing_open_is_the_previous_close_at_the_rate_of_the_day(missing):
    days = pd.bdate_range("2024-01-01", periods=3)
    prices = pd.DataFrame({"open": [100, missing, 100], "high": 100.0, "low": 100.0, "close": 100.0}, index=days)
    rate = pd.Series([1.0, 2.0, 2.0], index=days)
    bars = measured_bars(prices, prices["close"] * rate, pd.Series([100.0, 200.0, 200.0], index=days))
    held = pd.Series([1.0, 1.0, 1.0], index=days)
    [trade] = add_excursions(trade_list(bars, held, "next_open"), bars, held, "next_open").to_dict("records")
    assert (trade["giris_fiyati"], trade["en_kotu"], trade["en_iyi"]) == (200, 0, 0)


def test_london_shares_are_priced_in_pence():
    assert [price_unit(symbol) for symbol in ("SHEL.L", "^FTSE", "AAPL", "THYAO.IS")] == ["GBp", "GBP", "USD", "TRY"]


def test_open_position_row_is_in_the_measured_currency(client):
    always = '@strateji(ad="Hep")\ndef s(f, g, p):\n    return f.close > 0, f.close < 0\n'
    [local], [lira] = (post(client, always, currency, "today")["trades"] for currency in ("local", "TRY"))
    assert 1 + lira["getiri"] == pytest.approx((1 + local["getiri"]) * RATE[-1] / RATE[0])


def test_list_test_measures_the_same_extremes_as_the_single_test(client):
    watchlists.save_watchlist("Tek", ["AAPL"])
    for code in (CROSS, STOP):
        single = post(client, code, "TRY")["metrics"]
        [row] = post(client, code, "TRY", "batch", universe="Tek")["rows"]
        assert row["avg_worst"] == pytest.approx(single["avg_worst"]) and row["avg_best"] == pytest.approx(single["avg_best"])
