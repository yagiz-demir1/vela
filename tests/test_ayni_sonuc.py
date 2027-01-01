"""G-2154: aynı strateji, aynı fiyat ve aynı varsayım programın altı yerinde aynı sonucu verir.

Yerler: tekli test, toplu test satırı, araştırma adayı, karma portföyün kolu, yapay zekâ bağlantısı (MCP) ve sanal takip. Sanal takip
günlüğü her zaman piyasa maliyetiyle ve faizsiz hesaplanır; bu yüzden aynı günlerdeki faizsiz tekli testle karşılaştırılır.
Fiyat sahte, kod gerçek kum havuzunda çalışır, final dönemi açılmaz.
"""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_ai_link import Assistant
from test_layers_api import BASE, OWN, PLAIN, research
from vela.data.rates import _REPO_RATES_DIR
from vela.forward import paper
from vela.metrics import equity_metrics
from vela.ui import saved_strategies, watchlists
from vela.web.app import create_app

MEASURES = ("total_return", "sharpe", "max_drawdown", "trades")
SCREEN = {"execution": "close", "borrow_bps": 0, "currency": "local", "cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}
FIXED = {"execution": "close", "cash": "none", "costs": "fixed"}
INDEX = pd.bdate_range("2014-01-01", "2026-12-31", name="date")
SYMBOLS = ["AAPL", "MSFT"]


def differing(expected: dict, others: dict[str, dict], digits: int | None = None) -> list[tuple[str, str]]:
    """Beklenenden sapan (yer, ölçü) çiftleri; `digits`: o yerin yazdığı anlamlı basamak."""
    wanted = expected if digits is None else {name: float(f"{expected[name]:.{digits}g}") for name in MEASURES}
    return [(place, name) for place, found in others.items() for name in MEASURES if found.get(name) != pytest.approx(wanted[name], rel=1e-9, abs=1e-12)]


def frame(ticker):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.013, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close, "volume": 1e6}, index=INDEX)


@pytest.fixture
def clock():
    return {"now": datetime(2026, 6, 1, 12, tzinfo=UTC)}


@pytest.fixture
def client(tmp_path, monkeypatch, clock):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")  # fiyatların hiçbiri final döneminde değil
    monkeypatch.setenv("VELA_FAIZ_DIR", str(_REPO_RATES_DIR))
    watchlists.save_watchlist("Deneme", SYMBOLS)
    return TestClient(create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                                 paper_clock=lambda: clock["now"]), base_url=BASE)


def post(client, path, **body):
    answer = client.post(path, headers=OWN, json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def single(client, **body):
    return post(client, "/api/strategy/test", symbol="AAPL", code=PLAIN, cost_bps=10, **body)["metrics"]


@pytest.mark.parametrize("assumptions", [SCREEN, FIXED], ids=["ekran varsayılanı", "sabit maliyet, faizsiz"])
def test_single_batch_research_and_portfolio_agree(client, assumptions):
    common = {"cost_bps": 10, "assumptions": assumptions}
    expected = single(client, assumptions=assumptions)
    batch = post(client, "/api/strategy/batch", code=PLAIN, universe="Deneme", cross=True, **common)
    mixed = post(client, "/api/strategy/portfolio", sleeves=[{"code": PLAIN, "symbol": symbol, "weight": 50} for symbol in SYMBOLS], **common)
    places = {"toplu test": next(row for row in batch["rows"] if row["symbol"] == "AAPL"),
              "araştırma": research(client, symbols=["AAPL"], code=PLAIN, **common)["candidates"][0]["result"]["metrics"],
              "karma portföy": mixed["sleeves"][0]["metrics"]}
    assert expected["trades"] > 50 and differing(expected, places) == []


def test_ai_link_gives_the_screens_result(client):
    assistant = Assistant(client)
    assistant.turn_on()
    answer = assistant.use("run_test", code=PLAIN, symbols=["AAPL"])
    assert differing(single(client, assumptions=SCREEN), {"MCP": answer["metrics"]}, digits=4) == []


def test_paper_tracking_gives_the_single_tests_result(client, clock):
    saved_strategies.save_strategy(PLAIN)
    tracking = post(client, "/api/paper", strategy=saved_strategies.list_strategies()[0]["file"], symbol="AAPL")
    clock["now"] = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    while post(client, "/api/paper/check")["remaining"]:
        pass
    detail = client.get(f"/api/paper/{tracking['id']}").json()
    assert detail["days"] > 140 and detail["mismatch_days"] == 0
    growth = paper.row_growth(paper.read_journal(tracking["id"]), [], paper.trade_cost_bps("AAPL") / 10_000)
    equity = pd.Series(np.cumprod(growth), pd.to_datetime(paper.read_journal(tracking["id"])["date"]))
    entries = sum(item["from"] == 0 for item in detail["trades"])  # takip alışı ve satışı ayrı yazar, tekli test ikisini bir işlem sayar
    found = equity_metrics(equity) | {"total_return": detail["paper_return"], "trades": entries}
    expected = single(client, assumptions=SCREEN | {"cash": "none"}, start=detail["first"], end=detail["last"])
    assert differing(expected, {"sanal takip": found}) == []


@pytest.mark.parametrize("name", MEASURES)
def test_a_place_that_drifts_is_named(name):
    expected = {"total_return": 1.1031341709, "sharpe": 0.2823588, "max_drawdown": -0.3753273, "trades": 142}
    drifted = expected | {name: expected[name] * 1.01}
    assert differing(expected, {"doğru": dict(expected), "sapan": drifted}) == [("sapan", name)]
    rounded = {key: float(f"{value:.4g}") for key, value in expected.items()}
    assert differing(expected, {"MCP": rounded}, digits=4) == []
    assert differing(expected, {"MCP": rounded | {name: drifted[name]}}, digits=4) == [("MCP", name)]
    assert differing(expected, {"MCP": rounded | {"sharpe": 0.2822}}, digits=4) == [("MCP", "sharpe")]  # doğru yuvarlama 0,2824
