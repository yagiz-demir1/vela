"""G-122: nakit faizi varsayımı (boştaki para faiz kazanır, Sharpe faize göre) ve reel getirinin toplu test,
tarama ve geçmişe taşınması. Ağa çıkılmaz; faiz ve makro klasörleri testte geçicidir."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
ALWAYS = '@strateji(ad="Hep içeride")\ndef h(f, g, p):\n    return f.close > 0, f.close < 0\n'
NEVER = '@strateji(ad="Hep dışarıda")\ndef d(f, g, p):\n    return f.close < 0, f.close > 0\n'
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
SYMBOLS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS"]
INDEX = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
DEVELOPMENT = INDEX[INDEX < "2024-01-01"]
YEARS = (DEVELOPMENT[-1] - DEVELOPMENT[0]).days / 365


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0006, 0.012, len(INDEX))))
    if ticker == "USDTRY=X":
        close = np.linspace(3.0, 30.0, len(INDEX))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=INDEX)


def write_rates(**annual_pct) -> None:
    folder = Path(os.environ["VELA_FAIZ_DIR"])
    for currency, rate in annual_pct.items():
        (folder / f"{currency}.csv").write_text(f"date,annual_pct\n2010-01-01,{rate}\n", encoding="utf-8")


def write_inflation(monthly: float = 0.02) -> None:
    folder = Path(os.environ["VELA_MAKRO_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "seriler.csv").write_text("name,title,unit,frequency,source\ntufe_tr,Türkiye TÜFE,endeks,aylik,OECD\n",
                                        encoding="utf-8")
    periods = pd.date_range("2015-06-01", "2024-03-01", freq="MS")
    rows = [f"{p.date()},{100 * (1 + monthly) ** i!r},{(p + pd.Timedelta(days=45)).date()}" for i, p in enumerate(periods)]
    (folder / "tufe_tr.csv").write_text("period,value,published\n" + "\n".join(rows) + "\n", encoding="utf-8")


def runner(code, frames, params=None, **kwargs):
    strategy = compile_strategy(code)
    positions = {symbol: strategy.positions(df) for symbol, df in frames.items()}
    return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction, "positions": positions,
            "errors": {}, "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(positions)[:1]}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    watchlists.save_watchlist("Bankalar", SYMBOLS)
    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite", research_runner=runner)
    return TestClient(app, base_url=BASE)


def test(client, code=ALWAYS, symbol="GARAN.IS", **assumptions):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 0, "period": "gelistirme",
            "assumptions": {"execution": "close", **assumptions}}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


test.__test__ = False  # yardımcı fonksiyon: pytest bunu adı yüzünden test sanıp çalıştırıyordu (08.12)


def test_idle_cash_earns_interest(client):
    write_rates(TRY=40.0)
    assert test(client, NEVER, cash="none")["metrics"]["total_return"] == 0
    idle = test(client, NEVER, cash="rate")
    assert idle["metrics"]["total_return"] == pytest.approx(1.40 ** YEARS - 1)  # hiç pozisyon yok: para faizde
    assert idle["assumptions"]["cash"] == "rate" and not any("faiz verisi" in note for note in idle["notes"])
    assert test(client, NEVER, cash="rate", execution="next_open")["metrics"]["total_return"] == pytest.approx(
        1.40 ** YEARS - 1, rel=1e-3)
    assert test(client, NEVER)["metrics"]["total_return"] == 0  # alan verilmezse eski davranış (faizsiz)


def test_sharpe_is_measured_over_the_rate(client):
    write_rates(TRY=40.0)
    plain, rate = test(client, ALWAYS, cash="none"), test(client, ALWAYS, cash="rate")
    assert rate["metrics"]["total_return"] == pytest.approx(plain["metrics"]["total_return"])  # hep yatırımda: boşta para yok
    assert rate["metrics"]["sharpe"] < plain["metrics"]["sharpe"] - 1.0   # %40 faiz düşülünce Sharpe belirgin düşer
    assert rate["benchmark"]["sharpe"] == pytest.approx(rate["metrics"]["sharpe"])  # hep içeride = al-tut
    assert rate["metrics"]["max_drawdown"] == pytest.approx(plain["metrics"]["max_drawdown"])


def test_missing_rate_data_is_noted_not_silently_zero(client):
    result = test(client, NEVER, cash="rate")  # faiz klasörü boş
    assert result["metrics"]["total_return"] == 0
    assert "TRY için faiz verisi yok; nakit getirisi 0 sayıldı." in result["notes"]


def test_usd_measure_converts_idle_cash(client):
    write_rates(TRY=40.0, USD=5.0)
    result = test(client, NEVER, cash="rate", currency="USD")
    fx = 1 / pd.Series(np.linspace(3.0, 30.0, len(INDEX)), index=INDEX).loc[DEVELOPMENT]
    expected = 1.40 ** YEARS * (fx.iloc[-1] / fx.iloc[0]) - 1  # TL faizi kazanıldı, dolar bazında kur kaybı düşüldü
    assert result["metrics"]["total_return"] == pytest.approx(expected)
    always = test(client, ALWAYS, cash="rate", currency="USD")
    assert always["metrics"]["sharpe"] < test(client, ALWAYS, cash="none", currency="USD")["metrics"]["sharpe"]  # USD faizi düşüldü


def batch(client, **assumptions):
    body = {"code": MA, "universe": "Bankalar", "cost_bps": 10, "assumptions": {"execution": "close", **assumptions}}
    response = client.post("/api/strategy/batch", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def test_batch_rows_and_portfolio_use_cash_and_report_real_returns(client):
    write_rates(TRY=40.0)
    write_inflation()
    plain, rate = batch(client, cash="none"), batch(client, cash="rate")
    by_symbol = {row["symbol"]: row for row in plain["rows"]}
    for row in rate["rows"]:
        before = by_symbol[row["symbol"]]
        assert row["total_return"] > before["total_return"]            # ortalama altındayken para faizde
        assert row["bench_total_return"] == pytest.approx(before["bench_total_return"])
        assert row["bench_sharpe"] < before["bench_sharpe"]
        assert row["real_total_return"] == pytest.approx((1 + row["total_return"]) / (1 + rate["real"]["inflation"]) - 1)
        assert row["bench_real_total_return"] < row["bench_total_return"]
    portfolio, before = rate["summary"]["portfolio"], plain["summary"]["portfolio"]
    assert portfolio["total_return"] > before["total_return"] and rate["summary"]["benchmark"]["sharpe"] < plain["summary"]["benchmark"]["sharpe"]
    assert rate["real"]["series"] == "tufe_tr" and rate["real"]["inflation"] > 1
    assert portfolio["real_total_return"] == pytest.approx((1 + portfolio["total_return"]) / (1 + rate["real"]["inflation"]) - 1)
    assert not any("faiz verisi" in note or "Reel getiri" in note for note in rate["notes"])
    assert rate["assumptions"]["cash"] == "rate"


def test_batch_notes_missing_data_once(client):
    result = batch(client, cash="rate")  # faiz ve enflasyon verisi yok
    assert result["notes"].count("TRY için faiz verisi yok; nakit getirisi 0 sayıldı.") == 1  # üç sembol, tek not
    assert sum("Reel getiri hesaplanmadı" in note for note in result["notes"]) == 1
    assert result["real"] is None and all(row["real_total_return"] is None for row in result["rows"])
    assert result["summary"]["portfolio"]["real_total_return"] is None


def test_history_keeps_real_return_and_excess_statistics(client):
    write_rates(TRY=40.0)
    write_inflation()
    plain, rate = test(client, ALWAYS, cash="none"), test(client, ALWAYS, cash="rate")
    records = {key: client.get(f"/api/history/{result['history_id']}").json() for key, result in
               (("plain", plain), ("rate", rate))}
    assert records["rate"]["assumptions"]["cash"] == "rate"
    assert records["rate"]["metrics"]["real_total_return"] == pytest.approx(rate["real"]["total_return"])
    assert records["rate"]["benchmark"]["real_total_return"] == pytest.approx(rate["real"]["benchmark_total_return"])
    assert records["rate"]["stats"]["sr_daily"] < records["plain"]["stats"]["sr_daily"]  # deflated Sharpe faize göre
    listed = client.get("/api/history").json()
    assert listed[0]["metrics"]["real_total_return"] == pytest.approx(rate["real"]["total_return"])
