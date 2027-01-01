"""G-341 (Yağız 11.12): strateji testinde TL / EUR ölçümü ve karşılaştırma ölçütü (al-tut, endeks, mevduat faizi).

Ağa çıkılmaz: sahte fiyatlar `test_assumptions_api.frame`'den (USDTRY=X yükselir: TL değer kaybeder).
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from test_assumptions_api import MA, OWN, expected, frame, make, run  # noqa: F401  (make: fikstür)
from vela.data.cash import cash_series
from vela.engine.backtest import run_buy_and_hold
from vela.web.benchmarks import market_index


def compare(client, benchmark, symbol="GARAN.IS", **assumptions):
    """Tek test, karşılaştırma ayrı alan (varsayımların dışında)."""
    body = {"symbol": symbol, "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme",
            "benchmark": benchmark, "assumptions": assumptions}
    return client.post("/api/strategy/test", json=body, headers=OWN)


def test_eur_measure_goes_through_usd(make):
    body = run(make(), currency="EUR").json()
    garan, usdtry, eurusd = frame("GARAN.IS")["close"], frame("USDTRY=X")["close"], frame("EURUSD=X")["close"]
    want = expected("GARAN.IS", MA, close=garan / usdtry / eurusd)
    assert body["metrics"]["total_return"] == pytest.approx(want["total_return"])
    assert any("EUR bazında" in note for note in body["notes"])


def test_try_measure_converts_a_dollar_stock_and_keeps_a_lira_stock(make):
    client = make()
    body = run(client, symbol="AAPL", currency="TRY").json()
    want = expected("AAPL", MA, close=frame("AAPL")["close"] * frame("USDTRY=X")["close"])
    assert body["metrics"]["total_return"] == pytest.approx(want["total_return"])
    assert body["metrics"]["total_return"] > run(client, symbol="AAPL").json()["metrics"]["total_return"]  # TL düştü
    same = run(client, currency="TRY").json()  # GARAN zaten TL
    assert same["metrics"] == run(client).json()["metrics"]


def test_default_benchmark_is_buy_and_hold(make):
    body = run(make()).json()
    assert body["benchmark_label"] == "Al-tut"
    assert "benchmark" not in body["assumptions"]  # varsayımlar (ve geçmiş kayıtları) değişmez


def test_index_benchmark_is_the_market_index_in_the_measure_currency(make):
    client = make()
    body = compare(client, "index").json()
    assert body["benchmark_label"] == "BIST 100 endeksi"
    index = frame("XU100.IS")["close"]

    def hold(close):  # al-tut ile aynı hesap (aynı maliyet)
        equity = run_buy_and_hold(close, cost_bps=10)["equity"]
        return equity.iloc[-1] / equity.iloc[0] - 1

    assert body["benchmark"]["total_return"] == pytest.approx(hold(index))
    assert body["metrics"] == run(client).json()["metrics"]  # strateji aynı; sadece karşılaştırma değişir
    usd = compare(client, "index", currency="USD").json()
    assert usd["benchmark"]["total_return"] == pytest.approx(hold(index / frame("USDTRY=X")["close"]))
    assert any("BIST 100" in note for note in body["notes"])


def test_index_benchmark_falls_back_for_the_index_itself_and_unknown_markets(make):
    client = make()
    body = compare(client, "index", symbol="XU100.IS").json()
    assert body["benchmark_label"] == "Al-tut" and any("endeksin kendisi" in n for n in body["notes"])
    assert market_index("GC=F") is None and market_index("AAPL") == "^GSPC" and market_index("SAP.DE") == "^GDAXI"


def test_cash_benchmark_compounds_the_policy_rate_and_has_zero_sharpe(make):
    (Path(os.environ["VELA_FAIZ_DIR"]) / "TRY.csv").write_text("date,annual_pct\n2010-01-01,20\n", encoding="utf-8")
    body = compare(make(), "cash").json()
    assert body["benchmark_label"] == "Mevduat (politika faizi)"
    days = frame("GARAN.IS").index
    rf = cash_series(days, "TRY", "TRY")["risk_free"]
    assert body["benchmark"]["total_return"] == pytest.approx((1 + rf).prod() / (1 + rf.iloc[0]) - 1, rel=1e-6)
    assert body["benchmark"]["total_return"] > 0
    # İnceleme düzeltmesi (11.12): mevduat neredeyse oynamaz, ham Sharpe'ı 15–20 çıkar ve fark testi anlamsız olur.
    # Kendi faizine göre Sharpe 0; fark testi stratejinin mevduata göre Sharpe'ıdır. (Aynı istek; 13.12'de birleştirildi.)
    assert body["benchmark"]["sharpe"] == pytest.approx(0.0, abs=1e-9)
    test = body["sharpe_test"]
    assert test is not None and abs(test["diff"]) < 5  # ham seriyle ~-15 çıkıyordu
    returns = pd.Series([p["value"] for p in body["equity"]]).pct_change().dropna()
    excess = returns.to_numpy() - rf.to_numpy()[-len(returns):]
    assert test["diff"] == pytest.approx(excess.mean() / excess.std(ddof=1) * 252 ** 0.5, rel=1e-6)


def test_unknown_benchmark_is_422(make):
    assert compare(make(), "altin").status_code == 422


def test_cash_benchmark_without_rate_data_stays_buy_and_hold(make):
    body = compare(make(), "cash").json()  # testlerde faiz klasörü boş
    assert body["benchmark_label"] == "Al-tut"
    assert any("faiz verisi bu dönemi kapsamıyor" in note for note in body["notes"])


# İnceleme düzeltmeleri (11.12): mevduat Sharpe'ı, geçmişteki karşılaştırma adı, kur çiftinin üçüncü parada ölçümü.


def test_history_records_which_benchmark_was_used(make):
    client = make()
    compare(client, "index")
    run(client)
    rows = client.get("/api/history", params={"kind": "tek"}).json()
    labels = [row["assumptions"].get("benchmark_label") for row in rows]  # en yeni önce
    assert labels == [None, "BIST 100 endeksi"]  # al-tut eski kayıtlar gibi yazılmaz


def test_fx_pair_measured_in_a_third_currency_is_not_constant(make):
    response = run(make(), symbol="USDTRY=X", currency="EUR")  # TL/USD → EUR: EUR/USD kuru gibi oynar, sabit değil
    assert response.status_code == 200, response.text
    usd = run(make(), symbol="EURUSD=X", currency="EUR")  # USD parası EUR'ya: EURUSD × 1/EURUSD = 1 → hata kalır
    assert usd.status_code == 400 and "sabit 1" in usd.json()["detail"]


def test_sharpe_card_tests_the_sharpes_shown_on_screen():
    """G-1095: ekrandaki Sharpe faize göre; kart ham getirinin farkını gösteriyordu (TL'de işaret ters çıkıyordu)."""
    import numpy as np
    import pandas as pd

    from vela.metrics import sharpe
    from vela.web.strategy_test_api import sharpe_summary

    days = pd.bdate_range("2020-01-01", periods=600)
    wave = np.where(np.arange(600) % 2 == 0, 1.0, -1.0)  # ortalaması tam belli, örnekleme gürültüsü yok
    cash = pd.Series(0.40 / 252, index=days)  # yüksek faiz (TL)
    strategy = pd.Series(np.cumprod(1 + 0.0017 + 0.006 * wave), index=days)  # sakin, getirisi faize yakın
    hold = pd.Series(np.cumprod(1 + 0.0026 + 0.02 * wave), index=days)
    shown = sharpe(strategy, cash_returns=cash) - sharpe(hold, cash_returns=cash)
    raw = sharpe_summary(strategy, hold)["diff"]
    got = sharpe_summary(strategy, hold, cash_returns=cash)
    assert got["diff"] == pytest.approx(shown) and 0 <= got["p_value"] <= 1
    assert raw > 0 > shown  # ham getiriyle kart "+" derdi, ekrandaki Sharpe'lar tersini söylüyor
    idle = pd.Series(np.cumprod(1 + cash.to_numpy()), index=days)  # hiç pozisyona girmedi: nakit eğrisi
    assert sharpe_summary(idle, hold, cash_returns=cash)["p_value"] is None


def test_factor_test_compares_a_list_with_its_own_index():
    """G-1170: NASDAQ 100 faktör testi ^GSPC ile değil ^NDX ile karşılaştırılır."""
    from vela.web.benchmarks import list_index

    assert list_index("NASDAQ100", "AAPL") == "^NDX"
    assert list_index("SP500", "AAPL") == "^GSPC"
    assert list_index("Kendi listem", "THYAO.IS") == "XU100.IS"  # hazır endeks listesi değil: piyasasının endeksi


def test_factor_test_falls_back_to_the_market_index():
    """G-1170: listenin kendi endeksi (XU030.IS) okunamazsa eski kıyas (XU100.IS) kalır, satır boş kalmaz."""
    from vela.web import factor_api
    from vela.web.strategy_test_api import Assumptions

    days = pd.bdate_range("2024-01-01", periods=30)
    prices = pd.DataFrame({name: np.linspace(10, 13, 30) for name in ("open", "high", "low", "close")}, index=days)
    prices["volume"] = 1.0

    def read_daily(symbol):
        if symbol == "XU030.IS":
            raise LookupError("veri yok")
        return prices

    notes: list[str] = []
    got = factor_api._index_curve(prices, {"THYAO.IS": prices}, Assumptions(), read_daily, None, notes, "BIST30")
    assert got["symbol"] == "XU100.IS"
    assert any("XU030.IS" in note for note in notes) and notes[-1] == "Karşılaştırma XU100.IS ile yapıldı."
