"""G-111: test varsayımları (ertesi gün açılışı, ödünç maliyeti, USD bazında ölçüm). Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.metrics import equity_metrics
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
SHORT = ('@strateji(ad="Ortalama altı", yon="kisa", parametreler={"n": 20})\ndef a(f, g, p):\n'
         '    return f.close < g.sma(p.n), f.close > g.sma(p.n)\n')
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date").drop("2023-02-08")  # G-2120: BIST seansı iptal edildi


def frame(ticker: str) -> pd.DataFrame:
    """Her sembol farklı; açılış kapanıştan farklı (ertesi gün açılışı gerçekten başka sonuç versin)."""
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(INDEX))))
    open_ = close * (1 + rng.normal(0, 0.006, len(INDEX)))
    if ticker == "USDTRY=X":  # kur yükselir: TL değer kaybeder
        close = 3.0 * np.exp(np.linspace(0, 2.2, len(INDEX)))
        open_ = close
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.004, "low": np.minimum(open_, close) * 0.996,
                         "close": close, "volume": 1000.0}, index=INDEX)


def source(ticker, start, end):
    return frame(ticker)


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")  # bütün veri geliştirme dönemi

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    def _make(data=source):
        app = create_app(source=data, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                         research_runner=runner)
        return TestClient(app, base_url=BASE)

    return _make


def run(client, symbol="GARAN.IS", code=MA, **assumptions):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme"}
    if assumptions:
        body["assumptions"] = assumptions
    return client.post("/api/strategy/test", json=body, headers=OWN)


def expected(symbol, code, close=None, open_prices=None, **options):
    prices = frame(symbol)
    positions = compile_strategy(code).positions(prices)
    equity = run_backtest(prices["close"] if close is None else close, positions, cost_bps=10,
                          open_prices=open_prices, **options)["equity"]
    return equity_metrics(equity)


def test_default_is_the_old_behaviour_and_reports_the_return_without_the_best_five_trades(make):
    client = make()
    body = run(client).json()
    assert body["assumptions"] == {"execution": "close", "borrow_bps": 0.0, "currency": "local", "cash": "none",
                                   "costs": "fixed", "shorts": "allow", "limits": "none"}
    assert body["metrics"]["total_return"] == pytest.approx(expected("GARAN.IS", MA)["total_return"])
    same = run(client, execution="close", borrow_bps=0, currency="local").json()
    assert same["metrics"] == body["metrics"]

    # G-1012: en iyi 5 işlemin günleri nakitte geçseydi; aynı motor ve maliyetle.
    part = body["without_best"]
    assert part["count"] == 5 and part["trades"] == body["metrics"]["trades"] > 5
    best = sorted(body["trades"], key=lambda trade: -trade["getiri"])[:5]
    prices = frame("GARAN.IS")
    positions = compile_strategy(MA).positions(prices).astype(float)
    for trade in best:
        end = trade["cikis_tarihi"] or prices.index[-1]
        days = (prices.index >= trade["giris_tarihi"]) & (prices.index < pd.Timestamp(end))
        positions[days] = 0.0
    equity = run_backtest(prices["close"], positions, cost_bps=10)["equity"]
    assert part["total_return"] == pytest.approx(equity_metrics(equity)["total_return"])
    assert part["total_return"] < body["metrics"]["total_return"]


def test_next_open_uses_the_next_days_open(make):
    client = make()
    close = run(client).json()["metrics"]
    body = run(client, execution="next_open").json()
    want = expected("GARAN.IS", MA, open_prices=frame("GARAN.IS")["open"], execution="next_open")
    assert body["metrics"]["total_return"] == pytest.approx(want["total_return"])
    assert body["metrics"]["sharpe"] == pytest.approx(want["sharpe"])
    assert body["metrics"]["total_return"] != pytest.approx(close["total_return"])
    bench = equity_metrics(run_backtest(frame("GARAN.IS")["close"], pd.Series(1, index=INDEX), cost_bps=10,
                                        open_prices=frame("GARAN.IS")["open"], execution="next_open")["equity"])
    assert body["benchmark"]["total_return"] == pytest.approx(bench["total_return"])  # al-tut da aynı varsayımla


def test_missing_open_prices_fall_back_to_previous_close(make):
    def with_gaps(ticker, start, end):
        data = frame(ticker)
        data.iloc[100:103, data.columns.get_loc("open")] = 0.0
        return data

    body = run(make(with_gaps), execution="next_open").json()
    # 06.12'den beri veri temizliği doldurur; not grafikteki gibi "Veri uyarısı" olarak gelir.
    assert "3 günde açılış fiyatı yoktu" in body["warning"]
    assert body["metrics"]["total_return"] is not None


def test_borrow_cost_only_hurts_short_positions(make):
    client = make()
    free = run(client, code=SHORT).json()["metrics"]["total_return"]
    paid = run(client, code=SHORT, borrow_bps=500).json()["metrics"]["total_return"]
    assert paid < free
    assert paid == pytest.approx(expected("GARAN.IS", SHORT, borrow_bps=500)["total_return"])
    long_only = run(client, borrow_bps=500).json()["metrics"]["total_return"]
    assert long_only == pytest.approx(run(client).json()["metrics"]["total_return"])


def test_usd_measures_a_lira_asset_in_dollars_but_signals_stay_local(make):
    client = make()
    local = run(client).json()
    usd = run(client, currency="USD").json()
    garan, kur = frame("GARAN.IS"), frame("USDTRY=X")["close"]
    want = expected("GARAN.IS", MA, close=garan["close"] / kur)
    assert usd["metrics"]["total_return"] == pytest.approx(want["total_return"])
    assert usd["metrics"]["total_return"] < local["metrics"]["total_return"]  # TL değer kaybetti
    assert usd["metrics"]["trades"] == local["metrics"]["trades"]  # sinyaller yerel fiyattan: pozisyonlar aynı
    measured = ("getiri", "net_getiri", "en_kotu", "en_iyi")

    def listed(result):
        return [{key: value for key, value in row.items() if key not in measured} for row in result["trades"]]

    assert listed(usd) == listed(local)  # tarih ve fiyatlar grafikteki gibi yerel
    closed = [pair for pair in zip(local["trades"], usd["trades"]) if pair[0]["cikis_tarihi"]]
    assert closed
    for here, there in closed:  # G-2259: getiri de net getiri gibi ölçüm parasında
        change = kur[here["giris_tarihi"]] / kur[here["cikis_tarihi"]]
        assert 1 + there["getiri"] == pytest.approx((1 + here["getiri"]) * change)
        assert there["en_kotu"] <= there["getiri"] <= there["en_iyi"]
    assert usd["trades"][0]["net_getiri"] != local["trades"][0]["net_getiri"]  # G-1420: net getiri ölçüm parasında
    assert any("USD" in note for note in usd["notes"])
    dollar = run(client, symbol="AAPL", currency="USD").json()  # zaten USD: değişmez
    assert dollar["metrics"] == run(client, symbol="AAPL").json()["metrics"]


def test_missing_fx_data_is_a_turkish_error(make):
    def no_fx(ticker, start, end):
        if ticker == "USDTRY=X":
            raise RuntimeError("yok")
        return frame(ticker)

    response = run(make(no_fx), currency="USD")
    assert response.status_code == 400 and "kur verisi" in response.json()["detail"]


@pytest.mark.parametrize("bad", [{"execution": "yarin"}, {"currency": "JPY"}, {"borrow_bps": -1}, {"borrow_bps": 6000},
                                 {"bilinmeyen": 1}])
def test_invalid_assumptions_are_rejected(make, bad):
    assert run(make(), **bad).status_code == 422


def test_batch_rows_use_the_same_assumptions(make):
    client = make()
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    post = lambda **a: client.post("/api/strategy/batch", headers=OWN, json={  # noqa: E731
        "code": MA, "universe": "İkili", "cost_bps": 10, **({"assumptions": a} if a else {})})
    plain = post().json()
    assert plain["assumptions"] == {"execution": "close", "borrow_bps": 0.0, "currency": "local", "cash": "none",
                                   "costs": "fixed", "shorts": "allow", "limits": "none"}
    body = post(execution="next_open", currency="USD").json()
    row = next(r for r in body["rows"] if r["symbol"] == "GARAN.IS")
    single = run(client, execution="next_open", currency="USD").json()
    assert row["total_return"] == pytest.approx(single["metrics"]["total_return"])
    assert row["bench_total_return"] == pytest.approx(single["benchmark"]["total_return"])
    assert body["assumptions"] == {"execution": "next_open", "borrow_bps": 0.0, "currency": "USD", "cash": "none",
                                  "costs": "fixed", "shorts": "allow", "limits": "none"}
    assert body["summary"]["portfolio"]["total_return"] != pytest.approx(plain["summary"]["portfolio"]["total_return"])
    assert any("Portföy" in note for note in body["notes"])


def late_fx(ticker, start, end):
    """Kur 2019'da başlıyor; hisse 2016'dan (gerçekte BIST 2000, USDTRY 2005)."""
    data = frame(ticker)
    return data[data.index >= "2019-01-01"] if ticker == "USDTRY=X" else data


def test_usd_measure_starts_when_the_fx_data_starts(make):
    """Gerçek veri (06.12): kur sonra başlıyorsa test 400 vermez; ölçüm kurun ilk gününden başlar ve not düşülür."""
    client = make(late_fx)
    body = run(client, currency="USD").json()
    assert first_day(body) == "2019-01-01"
    assert any("2019-01-01" in note and "USDTRY=X" in note for note in body["notes"])
    garan = frame("GARAN.IS")  # strateji bütün veriyi görür (göstergeler ısınır); ölçüm kurun ilk gününden
    window = garan.loc["2019-01-01":]
    want = expected_from(garan, MA, close=window["close"] / frame("USDTRY=X")["close"].loc["2019-01-01":])
    assert body["metrics"]["total_return"] == pytest.approx(want["total_return"])
    assert first_day(run(client).json()) == "2016-01-01"  # yerel ölçümde dönem kısalmaz


def test_batch_keeps_symbols_whose_fx_data_starts_later(make):
    client = make(late_fx)
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    body = client.post("/api/strategy/batch", headers=OWN, json={
        "code": MA, "universe": "İkili", "cost_bps": 10, "assumptions": {"currency": "USD"}}).json()
    assert sorted(row["symbol"] for row in body["rows"]) == ["AKBNK.IS", "GARAN.IS"]
    assert any("USDTRY=X" in note and "2019-01-01" in note for note in body["notes"])


def test_the_dollar_rate_itself_is_not_measured_in_dollars(make):
    response = run(make(), symbol="USDTRY=X", currency="USD")
    assert response.status_code == 400 and "sabit" in response.json()["detail"]


def expected_from(prices, code, close):
    positions = compile_strategy(code).positions(prices).loc[close.index]
    return equity_metrics(run_backtest(close, positions, cost_bps=10)["equity"])


def first_day(body):
    return pd.Timestamp(body["equity"][0]["time"], unit="s").date().isoformat()


def test_best_trades_are_ranked_by_the_prices_really_traded(make):
    """Ertesi gün açılışında işlem: sinyalden sonraki gece boşluğu kazanılmaz; sıralama açılıştan açılışa olmalı."""
    body = run(make(), execution="next_open").json()
    prices = frame("GARAN.IS")
    positions = compile_strategy(MA).positions(prices).astype(float)
    held = positions.copy()
    opens = prices["open"].shift(-1).fillna(prices["close"])
    starts = np.flatnonzero((held > 0) & (held.shift(1).fillna(0) == 0))
    ends = [next((j for j in range(i, len(held)) if held.iloc[j] == 0), len(held) - 1) for i in starts]
    gains = sorted(((opens.iloc[e] / opens.iloc[s], s, e) for s, e in zip(starts, ends)), reverse=True)[:5]
    for _, start, end in gains:
        held.iloc[start:end] = 0.0
    equity = run_backtest(prices["close"], held, cost_bps=10, execution="next_open", open_prices=prices["open"])["equity"]
    assert body["without_best"]["total_return"] == pytest.approx(equity_metrics(equity)["total_return"])
