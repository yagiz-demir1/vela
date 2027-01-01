"""Piyasaya göre gerçekçi test koşulları (güvenilirlik denetimi, 07.12): maliyet profili ve açığa satış kısıtı.

- `costs="market"`: işlem maliyeti sembolün piyasasına göre (komisyon + kayma [+ damga vergisi]).
- `shorts="market"`: açığa satışın bireysel yatırımcıya fiilen kapalı olduğu piyasada (BIST hisseleri) kısa
  pozisyonlar 0'a çekilir.
Sunucuda varsayılan eski davranıştır (sabit maliyet, açığa satış serbest); ekran yeni koşulları varsayılan seçer.
Ağa çıkılmaz.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.engine.market_rules import allow_shorts, cost_profile, restrict_shorts, trade_cost_bps
from vela.metrics import equity_metrics
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app
from vela.web.assumptions import Assumptions

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
SHORT = ('@strateji(ad="Ortalama altı", yon="kisa", parametreler={"n": 20})\ndef a(f, g, p):\n'
         '    return f.close < g.sma(p.n), f.close > g.sma(p.n)\n')
LONG = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date").drop("2023-02-08")  # G-2120: BIST seansı iptal edildi


# --- Saf kurallar --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("symbol, total", [
    ("GARAN.IS", 20.0),   # BIST hissesi: komisyon 10 + kayma 10
    ("AAPL", 5.0),        # ABD hissesi: komisyon 1 + kayma 4
    ("SAP.DE", 10.0),     # Xetra
    ("7203.T", 10.0),     # Tokyo
    ("HSBA.L", 35.0),     # Londra: alışta %0,5 damga vergisi (işlem başına ortalama 25)
    ("XU100.IS", 10.0),   # endeks (fon ya da vadeli ile)
    ("^GDAXI", 5.0),
    ("GC=F", 5.0),        # vadeli emtia
    ("USDTRY=X", 15.0),   # TL'li kur: makas geniş
    ("EURUSD=X", 3.0),
    ("YOK.XX", 10.0),     # katalogda yok: eski varsayılan
])
def test_trade_cost_by_market(symbol, total):
    assert trade_cost_bps(symbol) == total
    profile = cost_profile(symbol)
    assert profile["commission"] + profile["slippage"] + profile.get("tax", 0.0) == total
    assert profile["label"]


def test_bist_stocks_cannot_short_by_default():
    assert not allow_shorts("GARAN.IS")
    assert allow_shorts("XU100.IS")  # endeks vadelisiyle kısa pozisyon mümkün
    assert allow_shorts("AAPL")
    assert allow_shorts("GC=F")


def test_restrict_shorts_clips_only_where_not_allowed():
    positions = pd.Series([0.0, -1.0, -0.5, 1.0, 0.0], index=pd.bdate_range("2020-01-01", periods=5))
    clipped, note = restrict_shorts(positions, "GARAN.IS")
    assert clipped.tolist() == [0.0, 0.0, 0.0, 1.0, 0.0]
    assert "açığa satış" in note and "2" in note  # kaç gün etkilendi
    same, none = restrict_shorts(positions, "AAPL")
    assert same.equals(positions) and none is None
    long_only = positions.clip(lower=0)
    kept, none = restrict_shorts(long_only, "GARAN.IS")
    assert kept.equals(long_only) and none is None


def test_server_default_is_old_behaviour():
    defaults = Assumptions()
    assert defaults.costs == "fixed" and defaults.shorts == "allow"


# --- Web ------------------------------------------------------------------------------------------------------

def frame(ticker: str) -> pd.DataFrame:
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(INDEX))))
    open_ = close * (1 + rng.normal(0, 0.006, len(INDEX)))
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.004, "low": np.minimum(open_, close) * 0.996,
                         "close": close, "volume": 1000.0}, index=INDEX)


def source(ticker, start, end):
    return frame(ticker)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")  # bütün veri geliştirme dönemi
    # Toplu testler hazır BIST30 listesi (45 sembol indirme) yerine dört hisselik listeyle çalışır: ölçülen kural aynı (G-1120).
    watchlists.save_watchlist("Dörtlü", ["GARAN.IS", "ASELS.IS", "AKBNK.IS", "THYAO.IS"])

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE)


def single(client, symbol, code, **assumptions):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme",
            "assumptions": assumptions}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def expected_sharpe(symbol, code, cost_bps):
    prices = frame(symbol)
    positions = compile_strategy(code).positions(prices)
    return equity_metrics(run_backtest(prices["close"], positions, cost_bps=cost_bps)["equity"])["sharpe"]


def test_single_test_uses_market_cost(client):
    result = single(client, "GARAN.IS", LONG, costs="market")
    assert result["metrics"]["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", LONG, 20.0))
    assert result["cost_bps"] == 20.0
    assert any("20 bps" in note and "kayma" in note for note in result["notes"])


def test_single_test_fixed_cost_unchanged(client):
    result = single(client, "GARAN.IS", LONG)
    assert result["metrics"]["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", LONG, 10.0))
    assert result["cost_bps"] == 10.0


def test_single_test_blocks_bist_shorts(client):
    result = single(client, "GARAN.IS", SHORT, shorts="market")
    assert result["metrics"]["trades"] == 0  # kısa pozisyonlar 0'a çekildi: işlem yok
    assert result["metrics"]["total_return"] == pytest.approx(0.0)
    assert any("açığa satış" in note for note in result["notes"])
    free = single(client, "AAPL", SHORT, shorts="market")
    assert free["metrics"]["trades"] > 0
    assert free["metrics"]["sharpe"] == pytest.approx(expected_sharpe("AAPL", SHORT, 10.0))
    allowed = single(client, "GARAN.IS", SHORT)  # sunucu varsayılanı: serbest
    assert allowed["metrics"]["trades"] > 0


def test_batch_rows_use_market_rules(client):
    body = {"code": LONG, "universe": "Dörtlü", "cost_bps": 10, "assumptions": {"costs": "market"}}
    response = client.post("/api/strategy/batch", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    result = response.json()
    row = next(row for row in result["rows"] if row["symbol"] == "GARAN.IS")
    assert row["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", LONG, 20.0))
    assert any("piyasaya göre" in note for note in result["notes"])

    body = {"code": SHORT, "universe": "Dörtlü", "cost_bps": 10, "assumptions": {"shorts": "market"}}
    result = client.post("/api/strategy/batch", json=body, headers=OWN).json()
    assert all(row["trades"] == 0 for row in result["rows"])
    assert any("açığa satış" in note for note in result["notes"])


def test_portfolio_accepts_cost_per_asset():
    from vela.engine.portfolio import run_portfolio
    index = pd.bdate_range("2020-01-01", periods=6)
    closes = pd.DataFrame({"A": [10, 11, 12, 11, 12, 13.0], "B": [5, 5, 6, 6, 7, 7.0]}, index=index)
    weights = pd.DataFrame({"A": [0.5, 0.5, 0, 0, 0.5, 0.5], "B": [0, 0.5, 0.5, 0, 0, 0.5]}, index=index)
    same = run_portfolio(closes, weights, cost_bps={"A": 10.0, "B": 10.0})["equity"]
    pd.testing.assert_series_equal(same, run_portfolio(closes, weights, cost_bps=10.0)["equity"], rtol=1e-12)
    cheap_b = run_portfolio(closes, weights, cost_bps={"A": 10.0, "B": 0.0})["equity"]
    assert cheap_b.iloc[-1] > same.iloc[-1]
    with pytest.raises(ValueError, match="Maliyeti verilmemiş"):
        run_portfolio(closes, weights, cost_bps={"A": 10.0})


def test_batch_portfolio_uses_market_costs(client):
    fixed = client.post("/api/strategy/batch", json={"code": LONG, "universe": "Dörtlü", "cost_bps": 20},
                        headers=OWN).json()
    market = client.post("/api/strategy/batch", json={"code": LONG, "universe": "Dörtlü", "cost_bps": 0,
                                                       "assumptions": {"costs": "market"}}, headers=OWN).json()
    # BIST hisselerinin hepsi 20 bps: sabit 20 ile aynı portföy sonucu
    assert market["summary"]["portfolio"]["total_return"] == pytest.approx(fixed["summary"]["portfolio"]["total_return"])
    assert market["summary"]["portfolio"]["total_return"] != pytest.approx(
        client.post("/api/strategy/batch", json={"code": LONG, "universe": "Dörtlü", "cost_bps": 0}, headers=OWN)
        .json()["summary"]["portfolio"]["total_return"])
