"""G-112 kabul testi: parametre taraması (Claude yazdı, 06.12).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.

İki bölüm: (1) `sweep_report` elle doğrulanabilir küçük örneklerle; (2) `POST /api/strategy/sweep` uçtan uca
(yol, güvenlik ve final dönemi koruması `web/sweep_api.py`'de hazır; hesabı `sweep_report` yapar).
Kod gerçek alt süreçte çalışır; ağa çıkılmaz.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.validation.code_sweep as code_sweep

from vela.engine.backtest import run_backtest, run_buy_and_hold  # noqa: E402
from vela.metrics import equity_metrics  # noqa: E402
from vela.results.db import count_trials  # noqa: E402
from vela.web.app import create_app  # noqa: E402


# --- 1. sweep_report: elle doğrulanabilir örnekler ---------------------------------------------------

def rising(years=6) -> pd.Series:
    """Her iş günü %0,1 yükselen, küçük dalgalı kapanış (dalga: Sharpe tanımlı olsun)."""
    index = pd.bdate_range("2015-01-01", f"{2015 + years - 1}-12-31", name="date")
    wave = 1 + 0.004 * np.sin(np.arange(len(index)) / 3.0)
    return pd.Series(100 * 1.001 ** np.arange(len(index)) * wave, index=index)


def results_for(close: pd.Series) -> list[dict]:
    """Üç "kombinasyon": hep dışarıda, hep içeride, hata veren."""
    return [
        {"params": {"n": 2}, "positions": pd.Series(0, index=close.index), "error": None},
        {"params": {"n": 1}, "positions": pd.Series(1, index=close.index), "error": None},
        {"params": {"n": 0}, "positions": None, "error": "pencere 0 olamaz"},
    ]


def test_report_ranks_combinations_and_keeps_errors_last():
    close = rising()
    report = code_sweep.sweep_report(results_for(close), close, cost_bps=10)
    assert set(report) == {"combos", "best", "benchmark", "deflated_sharpe", "walk_forward"}
    combos = report["combos"]
    assert [c["params"] for c in combos] == [{"n": 1}, {"n": 2}, {"n": 0}]  # Sharpe'a göre; hatalı sonda
    inside = equity_metrics(run_backtest(close, pd.Series(1, index=close.index), cost_bps=10)["equity"])
    assert combos[0] == {"params": {"n": 1}, "total_return": pytest.approx(inside["total_return"]),
                         "sharpe": pytest.approx(inside["sharpe"]),
                         "max_drawdown": pytest.approx(inside["max_drawdown"]), "trades": 1}
    assert combos[1] == {"params": {"n": 2}, "total_return": 0.0, "sharpe": 0.0, "max_drawdown": 0.0, "trades": 0}  # Sharpe tanımsız → 0.0
    assert combos[2] == {"params": {"n": 0}, "error": "pencere 0 olamaz"}
    assert report["best"] == combos[0]
    bench = equity_metrics(run_buy_and_hold(close, cost_bps=10)["equity"])
    assert report["benchmark"] == {key: pytest.approx(bench[key]) for key in ("total_return", "sharpe", "max_drawdown")}


def test_report_passes_engine_options_to_strategy_and_benchmark():
    close = rising()
    open_prices = close * 0.999
    options = {"execution": "next_open", "open_prices": open_prices, "borrow_bps": 0.0}
    report = code_sweep.sweep_report(results_for(close), close, cost_bps=10, options=options)
    inside = equity_metrics(run_backtest(close, pd.Series(1, index=close.index), cost_bps=10, **options)["equity"])
    assert report["combos"][0]["total_return"] == pytest.approx(inside["total_return"])
    assert report["benchmark"]["total_return"] == pytest.approx(inside["total_return"])
    plain = code_sweep.sweep_report(results_for(close), close, cost_bps=10)
    assert plain["combos"][0]["total_return"] != pytest.approx(inside["total_return"])


def test_deflated_sharpe_needs_at_least_two_working_combinations():
    close = rising()
    both = code_sweep.sweep_report(results_for(close), close)
    assert 0.0 <= both["deflated_sharpe"] <= 1.0
    one = code_sweep.sweep_report(results_for(close)[1:], close)  # hep içeride + hatalı: tek çalışan
    assert one["deflated_sharpe"] is None


def test_walk_forward_chooses_on_train_and_measures_on_the_next_year():
    """6 yıl (2015–2020), 3 yıl eğitim / 1 yıl test → test yılları 2018, 2019, 2020.

    Yükselen seride eğitimde en iyi Sharpe hep "hep içeride"; test getirisi al-tut'la aynı (maliyet 0).
    """
    close = rising()
    walk = code_sweep.sweep_report(results_for(close), close, cost_bps=0)["walk_forward"]
    assert set(walk) == {"windows", "count", "beat", "oos_total_return", "oos_bench_return", "distinct_params",
                         # G-241: ayarlar, birleşik eğri, verim oranı ve olasılıklar
                         "beat_p", "train_years", "test_years", "anchored", "oos_annual", "oos_bench_annual",
                         "oos_sharpe", "oos_bench_sharpe", "oos_max_drawdown", "oos_bench_max_drawdown",
                         "efficiency", "sharpe_p", "sharpe_diff", "equity", "bench_equity"}
    assert [w["test_start"][:4] for w in walk["windows"]] == ["2018", "2019", "2020"]
    assert walk["count"] == 3 and walk["distinct_params"] == 1
    for window in walk["windows"]:
        assert set(window) == {"train_start", "train_end", "test_start", "test_end", "params", "test_return",
                               "bench_return", "beat", "train_sharpe", "train_annual", "test_sharpe", "test_annual"}
        assert window["params"] == {"n": 1}
        assert window["train_end"] < window["test_start"]
        year = close.loc[window["test_start"]:window["test_end"]]
        before = close.loc[:window["train_end"]].iloc[-1]
        assert window["test_return"] == pytest.approx(year.iloc[-1] / before - 1)  # eğitimin son gününden test sonuna
        assert window["bench_return"] == pytest.approx(window["test_return"])
        assert window["beat"] is False  # eşit: geçmiş sayılmaz
    assert walk["oos_total_return"] == pytest.approx(np.prod([1 + w["test_return"] for w in walk["windows"]]) - 1)
    assert walk["beat"] == 0


def test_walk_forward_can_pick_different_parameters_per_window():
    """İlk 4 yıl yükselen, sonra 4 yıl düşen seri: eğitim yükselişi görünce "içeride", düşüşü görünce "dışarıda" seçilir."""
    up = rising(4)
    index = pd.bdate_range("2019-01-01", "2022-12-31", name="date")
    wave = 1 + 0.004 * np.sin(np.arange(len(index)) / 3.0)
    down = pd.Series(up.iloc[-1] * 0.999 ** np.arange(1, len(index) + 1) * wave, index=index)
    close = pd.concat([up, down])
    walk = code_sweep.sweep_report(results_for(close), close, cost_bps=0)["walk_forward"]
    chosen = [w["params"] for w in walk["windows"]]
    assert chosen[0] == {"n": 1} and chosen[-1] == {"n": 2}
    assert walk["distinct_params"] == 2
    last = walk["windows"][-1]  # eğitim 2019–2021 (düşüş): "dışarıda" seçilir, 2022 düşüşünden korunur
    assert last["test_return"] == 0.0 and last["bench_return"] < 0 and last["beat"] is True


def test_short_history_has_no_walk_forward_and_all_errors_raise():
    close = rising(3)
    assert code_sweep.sweep_report(results_for(close), close)["walk_forward"] is None
    with pytest.raises(ValueError, match="çalışan kombinasyon yok"):
        code_sweep.sweep_report([{"params": {"n": 0}, "positions": None, "error": "hata"}], close)


# --- 2. POST /api/strategy/sweep: uçtan uca ----------------------------------------------------------

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
CODE = ('@strateji(ad="Kesişim", parametreler={"hizli": 20, "yavas": 50})\ndef k(f, g, p):\n'
        '    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2014-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close * 1.001, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


def short_source(ticker, start, end):
    return source(ticker, start, end).loc["2021-01-01":]


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")

    def _make(data=source):
        db = tmp_path / "sonuc.sqlite"
        return TestClient(create_app(source=data, store_root=tmp_path / "depo", results_db=db), base_url=BASE), db

    return _make


def sweep(client, grid=None, **extra):
    body = {"code": CODE, "symbol": "GARAN.IS", "cost_bps": 10,
            "grid": {"hizli": [10, 20], "yavas": [50, 100, 150]} if grid is None else grid, **extra}
    return client.post("/api/strategy/sweep", json=body, headers=OWN)


def test_sweep_lists_every_combination_sorted_by_sharpe(make):
    client, db = make()
    response = sweep(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Kesişim" and body["symbol"] == "GARAN.IS" and body["period"] == "gelistirme"
    assert body["cutoff"] == "2024-01-01" and body["end"] == "2023-12-29"  # sadece geliştirme dönemi
    combos = body["combos"]
    assert sorted((c["params"]["hizli"], c["params"]["yavas"]) for c in combos) == [
        (10, 50), (10, 100), (10, 150), (20, 50), (20, 100), (20, 150)]
    assert [c["sharpe"] for c in combos] == sorted((c["sharpe"] for c in combos), reverse=True)
    assert set(combos[0]) == {"params", "total_return", "sharpe", "max_drawdown", "trades"}
    assert body["best"] == combos[0]
    assert set(body["benchmark"]) == {"total_return", "sharpe", "max_drawdown"}
    assert body["trials"] == count_trials(str(db), "gelistirme", source="ekran") == 6  # her kombinasyon bir deneme
    assert count_trials(str(db), "final") == 0
    assert 0.0 <= body["deflated_sharpe"] <= 1.0
    assert body["lookahead"] is False


def test_one_combination_matches_the_single_test(make):
    client, db = make()
    body = sweep(client, grid={"hizli": [10], "yavas": [100]}, assumptions={"execution": "next_open"}).json()
    single = client.post("/api/strategy/test", headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": CODE, "cost_bps": 10, "period": "gelistirme",
        "params": {"hizli": 10, "yavas": 100}, "assumptions": {"execution": "next_open"}}).json()
    combo = body["combos"][0]
    assert combo["total_return"] == pytest.approx(single["metrics"]["total_return"])
    assert combo["sharpe"] == pytest.approx(single["metrics"]["sharpe"])
    assert combo["trades"] == single["metrics"]["trades"]
    assert body["benchmark"]["total_return"] == pytest.approx(single["benchmark"]["total_return"])
    assert body["assumptions"]["execution"] == "next_open"
    assert body["deflated_sharpe"] is None  # tek deneme: düzeltilecek bir seçim yok


def test_walk_forward_picks_parameters_on_train_and_scores_the_next_year(make):
    client, db = make()
    walk = sweep(client).json()["walk_forward"]
    windows = walk["windows"]
    assert [w["test_start"][:4] for w in windows] == ["2017", "2018", "2019", "2020", "2021", "2022", "2023"]
    for window in windows:
        assert window["train_end"] < window["test_start"]  # eğitim testten önce biter
        assert set(window["params"]) == {"hizli", "yavas"}
        assert set(window) == {"train_start", "train_end", "test_start", "test_end", "params", "test_return",
                               "bench_return", "beat", "train_sharpe", "train_annual", "test_sharpe", "test_annual"}
        assert window["beat"] == (window["test_return"] > window["bench_return"])
    chained = np.prod([1 + w["test_return"] for w in windows]) - 1
    assert walk["oos_total_return"] == pytest.approx(chained)
    assert walk["oos_bench_return"] == pytest.approx(np.prod([1 + w["bench_return"] for w in windows]) - 1)
    assert walk["beat"] == sum(w["beat"] for w in windows) and walk["count"] == 7
    assert walk["distinct_params"] >= 1


def test_short_history_has_no_walk_forward(make):
    client, db = make(short_source)
    body = sweep(client).json()
    assert body["walk_forward"] is None
    assert any("Kayan pencere" in note for note in body["notes"])


def test_failing_combinations_are_reported_last(make):
    client, db = make()
    body = sweep(client, grid={"hizli": [0, 10], "yavas": [50]}).json()  # sma(0) hata verir
    assert [bool(c.get("error")) for c in body["combos"]] == [False, True]
    assert body["combos"][1]["params"] == {"hizli": 0, "yavas": 50}
    assert body["trials"] == 1


def test_grid_limits_and_bad_requests(make):
    client, db = make()
    assert "en fazla 200" in sweep(client, grid={"hizli": list(range(1, 21)), "yavas": list(range(30, 50))}).json()["detail"]
    assert sweep(client, grid={"hizli": list(range(1, 22))}).status_code == 400  # 21 değer
    assert sweep(client, grid={}).status_code == 400
    assert sweep(client, grid={"hizli": []}).status_code == 400
    unknown = sweep(client, grid={"yok": [1, 2]})
    assert unknown.status_code == 400 and "yok" in unknown.json()["detail"] and "hizli" in unknown.json()["detail"]
    assert sweep(client, code="import os\n" + CODE).status_code == 400
    assert sweep(client, symbol="YOKBOYLE").status_code == 404
    foreign = client.post("/api/strategy/sweep", json={"code": CODE, "symbol": "GARAN.IS", "grid": {"hizli": [10]}},
                          headers={"Origin": "http://kotu.example"})
    assert foreign.status_code == 403
    assert count_trials(str(db), "gelistirme") == 0
