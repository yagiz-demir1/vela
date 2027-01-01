"""G-108: toplu test API'si (kod aynı süreçte çalıştırılır; ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.results.db import count_trials
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.validation.cross_symbol import summarize
from vela.web.app import create_app
from vela.web.batch_api import _edge, symbol_row

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
PEEK = '@strateji(ad="Yarını gören")\ndef y(f, g, p):\n    return f.close.shift(-1) > f.close, f.close.shift(-1) < f.close\n'
SYMBOLS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS"]


def source(ticker, start, end):
    """2016–2025 arası iş günleri; her sembol farklı (sembol adından tohum)."""
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    watchlists.save_watchlist("Bankalar", SYMBOLS)
    seen = {}

    def runner(code, frames, params=None, **kwargs):
        seen["last_date"] = max(df.index.max() for df in frames.values())
        seen["symbols"] = sorted(frames)
        strategy = compile_strategy(code)
        positions, errors = {}, {}
        for symbol, df in frames.items():
            if symbol == seen.get("fail"):
                errors[symbol] = "ZeroDivisionError: division by zero"
            else:
                positions[symbol] = strategy.positions(df)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": positions, "errors": errors,
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(positions)[:1]}}

    def _make(data=source):
        db = tmp_path / "sonuc.sqlite"
        app = create_app(source=data, store_root=tmp_path / "depo", results_db=db, research_runner=runner)
        return TestClient(app, base_url=BASE), seen, db

    return _make


def post(client, **body):
    return client.post("/api/strategy/batch", json={"code": MA, "universe": "Bankalar", **body}, headers=OWN)


def test_batch_reports_every_symbol_against_buy_and_hold_and_matches_the_single_symbol_test(make):
    client, seen, db = make()
    response = post(client, cost_bps=10)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Ortalama üstü" and body["universe"] == "Bankalar" and body["period"] == "gelistirme"
    rows = body["rows"]
    assert sorted(row["symbol"] for row in rows) == sorted(SYMBOLS)
    for row in rows:
        assert set(row) == {"symbol", "name", "total_return", "sharpe", "max_drawdown", "trades",
                            "bench_total_return", "bench_sharpe", "beat", "real_total_return", "bench_real_total_return",
                            "sortino", "bench_sortino", "profit_factor", "hit_rate", "avg_worst", "avg_best"}
        assert row["beat"] == (row["sharpe"] > row["bench_sharpe"])
        assert row["trades"] > 0 and row["max_drawdown"] <= 0
    assert [row["sharpe"] for row in rows] == sorted((row["sharpe"] for row in rows), reverse=True)
    assert rows[0]["name"] != rows[0]["symbol"]  # sembolün adı sembol listesinden gelir (ör. "Garanti BBVA")

    summary = body["summary"]
    assert summary["tested"] == 3 and summary["beat"] == sum(row["beat"] for row in rows)
    assert summary["median_sharpe"] == pytest.approx(float(np.median([row["sharpe"] for row in rows])))
    assert set(summary["benchmark"]) == {"total_return", "sharpe", "sortino", "max_drawdown", "real_total_return"}
    assert set(summary["portfolio"]) == set(summary["benchmark"]) | {"profit_factor", "hit_rate"}
    assert body["errors"] == {} and body["failed"] == [] and body["lookahead"] is False

    # Aynı kod, aynı sembol, aynı dönem: toplu testteki satır tek sembol testiyle aynı sonucu verir.
    row = next(r for r in rows if r["symbol"] == "GARAN.IS")
    single = client.post("/api/strategy/test", headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme"})
    assert single.status_code == 200, single.text
    single = single.json()
    assert row["total_return"] == pytest.approx(single["metrics"]["total_return"])
    assert row["sharpe"] == pytest.approx(single["metrics"]["sharpe"])
    assert row["trades"] == single["metrics"]["trades"]
    assert row["bench_total_return"] == pytest.approx(single["benchmark"]["total_return"])


def test_batch_only_sees_the_development_period_and_counts_trials(make):
    client, seen, db = make()
    body = post(client).json()
    assert seen["last_date"] < pd.Timestamp("2024-01-01")  # kod final verisini hiç görmez
    assert body["cutoff"] == "2024-01-01" and body["start"] == "2016-01-01" and body["end"] == "2023-12-29"
    assert body["trials"] == count_trials(str(db), "gelistirme", source="ekran") == 3  # her sembol bir deneme
    assert post(client).json()["trials"] == 6
    assert count_trials(str(db), "final") == 0


def test_one_failing_symbol_does_not_hide_the_others(make):
    client, seen, db = make()
    seen["fail"] = "AKBNK.IS"
    body = post(client).json()
    assert sorted(row["symbol"] for row in body["rows"]) == ["GARAN.IS", "ISCTR.IS"]
    assert body["errors"] == {"AKBNK.IS": "ZeroDivisionError: division by zero"}
    assert body["summary"]["tested"] == 2 and body["trials"] == 2


def test_symbols_without_data_are_listed_as_failed(make):
    def partial(ticker, start, end):
        if ticker == "ISCTR.IS":
            raise RuntimeError("veri yok")
        return source(ticker, start, end)

    client, seen, db = make(partial)
    body = post(client).json()
    assert body["failed"] == ["ISCTR.IS"] and seen["symbols"] == ["AKBNK.IS", "GARAN.IS"]
    assert len(body["rows"]) == 2


def test_lookahead_is_flagged(make):
    client, seen, db = make()
    assert post(client, code=PEEK).json()["lookahead"] is True


def test_bad_requests(make):
    client, seen, db = make()
    assert post(client, universe="Yok").status_code == 400
    bad = post(client, code="import os\n" + MA)
    assert bad.status_code == 400 and "os" in bad.json()["detail"]
    assert post(client, code="x = 1").status_code == 400  # strateji yok
    assert post(client, cost_bps=-1).status_code == 422
    foreign = client.post("/api/strategy/batch", json={"code": MA, "universe": "Bankalar"},
                          headers={"Origin": "http://kotu.example"})
    assert foreign.status_code == 403
    assert count_trials(str(db), "gelistirme") == 0  # reddedilen istek deneme sayılmaz


def test_failed_symbols_say_why(make):
    """Gerçek veri denemesi (06.12): indirilemeyen ve geliştirme döneminden sonra başlayan semboller nedeniyle yazılır."""
    def mixed(ticker, start, end):
        if ticker == "ISCTR.IS":
            raise RuntimeError("veri yok")
        frame = source(ticker, start, end)
        return frame[frame.index >= "2024-03-01"] if ticker == "AKBNK.IS" else frame  # sınırdan sonra halka arz

    client, seen, db = make(mixed)
    body = post(client).json()
    assert sorted(body["failed"]) == ["AKBNK.IS", "ISCTR.IS"]
    reasons = body["failed_reasons"]
    assert "yüklenemedi" in reasons["ISCTR.IS"]
    assert "2024-03-01" in reasons["AKBNK.IS"] and "2024-01-01" in reasons["AKBNK.IS"]


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_zero_or_negative_prices_fail_one_symbol_not_the_whole_test(make, execution):
    """CL=F 2020'de negatif, eski BIST verisinde açılış 0: toplu test 500 veriyordu (gerçek veri denemesi, 06.12)."""
    def broken(ticker, start, end):
        frame = source(ticker, start, end)
        if ticker == "AKBNK.IS":
            frame.loc["2020-04-20", ["open", "close", "low"]] = [-5.0, -37.6, -40.0]
        if ticker == "GARAN.IS":
            frame.loc[:"2017-01-01", "open"] = 0.0
        return frame

    client, seen, db = make(broken)
    response = post(client, assumptions={"execution": execution})
    assert response.status_code == 200, response.text
    body = response.json()
    assert sorted(row["symbol"] for row in body["rows"]) == ["GARAN.IS", "ISCTR.IS"]
    assert "sıfır ya da negatif" in body["errors"]["AKBNK.IS"] and "2020-04-20" in body["errors"]["AKBNK.IS"]


def test_data_warnings_are_listed_per_symbol(make):
    """Gerçek veri denemesi (06.12): şüpheli veri (ör. tek günde −%98) toplu testte sembolüyle bildirilir."""
    def crash(ticker, start, end):
        frame = source(ticker, start, end)
        if ticker == "ISCTR.IS":
            frame.loc["2018-06-01":, ["open", "high", "low", "close"]] /= 40
        return frame

    client, seen, db = make(crash)
    body = post(client).json()
    assert list(body["data_warnings"]) == ["ISCTR.IS"]
    assert "2018-06-01" in body["data_warnings"]["ISCTR.IS"][0]


def test_batch_cross_summary_on_request(make):
    """G-540: çapraz test özeti sadece istenince döner; keşif sembolleri sayılmaz."""
    client, _, _ = make()
    body = post(client, cross=True, discovery=["GARAN.IS"]).json()
    cross = body["cross"]
    others = [row for row in body["rows"] if row["symbol"] != "GARAN.IS"]
    assert cross["tested"] == 2 and cross["beat"] == sum(row["edge"] > 0 for row in others)
    assert cross["discovery"]["tested"] == 1
    assert cross["verdict"] == "az"  # 5'ten az sembol: hüküm yok
    assert 0 < cross["chance"] <= 1 and cross["edge"] is not None
    assert post(client).json()["cross"] is None
    assert post(client, cross=True).json()["cross"]["tested"] == 0  # G-2248: aynı kod bu listede artık denendi


def test_symbols_are_not_dropped_when_yahoo_limit_is_reached(make, monkeypatch):
    """G-915: paketsiz bilgisayarda sınır dolunca toplu test bekler; ön indirmenin bütün işçileri aynı süreyi kullanır."""
    from vela.data import yahoo_errors
    from vela.web import universe

    now = [1000.0]
    monkeypatch.setattr(yahoo_errors, "gate", yahoo_errors.LimitGate(clock=lambda: now[0]))
    deadlines = []

    def watched(ticker, start, end):
        deadlines.append(yahoo_errors.deadline())
        return source(ticker, start, end)

    client, _, _ = make(watched)
    assert post(client).status_code == 200
    assert len(deadlines) > 1 and set(deadlines) == {now[0] + universe.LIMIT_WAIT_SECONDS}


def _levels(changes):
    return pd.Series(100 * np.cumprod(1 + np.asarray(changes)), index=pd.date_range("2015-01-02", periods=len(changes), freq="W-FRI"))


def test_wiped_out_symbol_counts_as_a_loss_not_as_a_tie():
    """Sermayesi biten strateji al-tut'la berabere sayılıyordu; üç iyi sembol listeyi geçirebilirdi."""
    rng, timings = np.random.default_rng(1), {}
    hold = _levels(rng.normal(0.001, 0.02, 200))
    ruined = hold.where(np.arange(200) < 90, 0.0)
    assert _edge("BATIK", ruined, hold, None, timings) < -0.1 and np.nanmin(timings["BATIK"][1]) < -0.9
    assert _edge("FIYATSIZ", hold, ruined, None, timings) is None and "FIYATSIZ" not in timings


def test_symbol_equal_to_buy_and_hold_keeps_its_weeks_in_the_average():
    rng, timings = np.random.default_rng(2), {}
    hold = _levels(rng.normal(0.001, 0.02, 200))
    late = _levels(rng.normal(0.001, 0.02, 200)).iloc[100:]
    better = late * np.cumprod(1 + rng.normal(0.002, 0.005, 100))
    edges = {"AYNI": _edge("AYNI", hold, hold, None, timings), "IYI": _edge("IYI", better, late, None, timings)}
    rows = [{"symbol": name, "sharpe": 1.0, "edge": edge} for name, edge in edges.items()]
    assert edges["AYNI"] == 0.0 and summarize(rows, timings)["edge"] == pytest.approx(edges["IYI"] / 2 * 99 / 199, rel=0.02)
    same = summarize([rows[0]] * 5, timings)
    assert same["edge"] == 0.0 and same["verdict"] == "karisik" and same["chance"] > 0.5


def test_ruin_in_the_first_week_is_a_loss_too():
    """G-2241: ilk hafta bitmeden batan strateji de al-tut'la berabere sayılmaz."""
    rng, timings = np.random.default_rng(1), {}
    hold = _levels(rng.normal(0.001, 0.02, 200))
    for kept in (0, 1):
        ruined = hold.where(np.arange(200) < kept, 0.0)
        assert _edge("BATIK", ruined, hold, None, timings) < -0.1 and np.nanmin(timings["BATIK"][1]) < -0.9


def test_loss_of_the_first_week_is_measured_against_that_week():
    """G-2241: kayıp ikinci haftanın piyasa hareketine yazılsaydı fark artıya dönebilirdi."""
    changes = np.where(np.arange(200) % 2, -0.005, -0.015)
    changes[:2] = 0.0, -0.10
    hold, timings = _levels(changes), {}
    assert _edge("BATIK", hold * 0.0, hold, None, timings) < -0.1
    week = pd.Timestamp("2015-01-04").timestamp() // (7 * 86400)
    assert timings["BATIK"][0] == int(week) and timings["BATIK"][1][0] < -0.9


def test_strategy_wiped_out_on_the_second_day_stays_in_the_summary():
    from vela.validation.cross_symbol import summarize

    days, timings = pd.bdate_range("2015-01-02", periods=900), {}
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(4).normal(0, 0.01, 900))), days)
    close.iloc[1:] += 200  # ikinci gün üç katına çıkar: açığa satış batar
    row = symbol_row("BATIK", close, pd.Series(-1.0, days), 10.0, timings=timings)
    assert row["sharpe"] is None and row["total_return"] == -1.0 and row["edge"] < 0
    summary = summarize([row], timings)
    assert (summary["tested"], summary["skipped"]) == (1, 0) and summary["edge"] < 0
