"""G-123: yapay zeka araştırması ekrandaki testlerle aynı varsayımları kullanır (işlem zamanı, nakit faizi, para
birimi) ve her adayı faizli ve faizsiz iki hesapla karşılaştırır. Ağa çıkılmaz."""

import os
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import open_final

from vela.research import store
from vela.research.session import DECISIONS, session_summary
from vela.results.db import count_trials
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.validation.luck import annual_edge
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
ALWAYS = '@strateji(ad="Hep içeride")\ndef h(f, g, p):\n    return f.close > 0, f.close < 0\n'
SYMBOLS = ["GARAN.IS", "AKBNK.IS", "ISCTR.IS"]
INDEX = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
REALISTIC = {"execution": "next_open", "borrow_bps": 0.0, "currency": "local", "cash": "rate", "costs": "fixed",
             "shorts": "allow", "limits": "none"}


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0006, 0.012, len(INDEX))))
    if ticker == "USDTRY=X":
        close = np.linspace(3.0, 30.0, len(INDEX))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=INDEX)


def runner(code, frames, params=None, **kwargs):
    strategy = compile_strategy(code)
    positions = {symbol: strategy.positions(df) for symbol, df in frames.items()}
    return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction, "positions": positions,
            "errors": {}, "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(positions)[:1]}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    watchlists.save_watchlist("Bankalar", SYMBOLS)
    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite",
                     research_runner=runner)
    app.db = str(tmp_path / "s.sqlite")
    return TestClient(app, base_url=BASE)


def write_rates(**annual_pct) -> None:
    for currency, rate in annual_pct.items():
        (Path(os.environ["VELA_FAIZ_DIR"]) / f"{currency}.csv").write_text(
            f"date,annual_pct\n2010-01-01,{rate}\n", encoding="utf-8")


def research(client, **body):
    response = client.post("/api/research/start", json={"request": "Trend stratejileri bul", "universe": "Bankalar", "source": "yapay",
                                                        "codes": [MA, ALWAYS], "cost_bps": 10, **body}, headers=OWN)
    assert response.status_code == 200, response.text
    session_id = response.json()["session_id"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        data = client.get(f"/api/research/{session_id}").json()
        if data["session"]["status"] != "calisiyor":
            assert data["session"]["status"] == "bitti", data["session"]["message"]
            return data
        time.sleep(0.05)
    raise AssertionError("Araştırma bitmedi")


def batch(client, code, assumptions):
    response = client.post("/api/strategy/batch", json={"code": code, "universe": "Bankalar", "cost_bps": 10,
                                                        "assumptions": assumptions}, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()["summary"]


def test_research_uses_the_given_assumptions_like_the_batch_test(client):
    write_rates(TRY=40.0)
    data = research(client, assumptions=REALISTIC)
    assert data["session"]["assumptions"] == REALISTIC
    by_name = {c["name"]: c for c in data["candidates"]}
    assert set(by_name) == {"Ortalama üstü", "Hep içeride"}
    for name, code in (("Ortalama üstü", MA), ("Hep içeride", ALWAYS)):
        result = by_name[name]["result"]
        assert result["assumptions"] == REALISTIC
        summary = batch(client, code, REALISTIC)  # toplu testin portföy özeti: aynı hesap, aynı sayı
        assert result["metrics"]["total_return"] == pytest.approx(summary["portfolio"]["total_return"])
        assert result["metrics"]["sharpe"] == pytest.approx(summary["portfolio"]["sharpe"])
        assert result["benchmark"]["sharpe"] == pytest.approx(summary["benchmark"]["sharpe"])
        assert any("ertesi günün kapanışında" in note for note in result["notes"])  # portföyde açılış fiyatı yok


def test_each_candidate_is_also_measured_without_interest(client):
    write_rates(TRY=40.0)
    data = research(client, assumptions=REALISTIC)
    by_name = {c["name"]: c for c in data["candidates"]}
    ma = by_name["Ortalama üstü"]
    alt = ma["result"]["alt"]
    assert alt["cash"] == "none" and set(alt) >= {"metrics", "benchmark", "stats", "windows", "cost"}
    plain = batch(client, MA, {**REALISTIC, "cash": "none"})
    assert alt["metrics"]["total_return"] == pytest.approx(plain["portfolio"]["total_return"])
    assert alt["metrics"]["sharpe"] == pytest.approx(plain["portfolio"]["sharpe"])
    assert ma["result"]["metrics"]["total_return"] > alt["metrics"]["total_return"]  # boştaki para faiz kazandı
    always = by_name["Hep içeride"]["result"]
    # Hep içeride: boşta para yok (ilk birkaç gün hariç: ertesi gün girildiği için o günlerde para faizde) → getiri ~aynı
    assert always["metrics"]["total_return"] == pytest.approx(always["alt"]["metrics"]["total_return"], rel=0.01)
    assert always["metrics"]["sharpe"] < always["alt"]["metrics"]["sharpe"]                              # Sharpe faize göre
    for candidate in data["candidates"]:
        assert candidate["decision"] in DECISIONS and "alt_decision" not in candidate  # karar asıl hesapla (G-885)
    assert count_trials(client.app.db, "gelistirme", source="arastirma") == 2  # karşılaştırma ayrı deneme sayılmaz


def test_default_request_keeps_the_old_calculation_and_compares_with_interest(client):
    write_rates(TRY=40.0)
    data = research(client)  # varsayım verilmedi: kapanışta işlem, faizsiz (eski davranış)
    assert data["session"]["assumptions"] == {"execution": "close", "borrow_bps": 0.0, "currency": "local", "cash": "none",
                                   "costs": "fixed", "shorts": "allow", "limits": "none"}
    ma = {c["name"]: c for c in data["candidates"]}["Ortalama üstü"]["result"]
    plain = batch(client, MA, {"execution": "close", "cash": "none"})
    assert ma["metrics"]["total_return"] == pytest.approx(plain["portfolio"]["total_return"])
    assert ma["alt"]["cash"] == "rate" and ma["alt"]["metrics"]["total_return"] > ma["metrics"]["total_return"]
    assert not any("kapanışında" in note for note in ma["notes"])


def test_missing_rate_and_inflation_data_are_noted_and_real_return_is_none(client):
    data = research(client, assumptions=REALISTIC)  # faiz klasörü boş
    result = data["candidates"][0]["result"]
    assert "TRY için faiz verisi yok; nakit getirisi 0 sayıldı." in result["notes"]
    assert result["metrics"]["total_return"] == pytest.approx(result["alt"]["metrics"]["total_return"])
    # Enflasyon verisi de yok: reel getiri boş kalır ve not düşülür (aynı araştırma; 13.12'de tek teste alındı).
    assert result["real"] is None and result["metrics"]["real_total_return"] is None
    assert any("enflasyon" in note.lower() or "reel" in note.lower() for note in result["notes"])


def test_usd_measurement(client):
    write_rates(TRY=40.0, USD=5.0)
    usd = {**REALISTIC, "currency": "USD"}
    data = research(client, assumptions=usd)
    result = {c["name"]: c for c in data["candidates"]}["Hep içeride"]["result"]
    local = batch(client, ALWAYS, REALISTIC)
    assert result["metrics"]["total_return"] < local["portfolio"]["total_return"]  # TL değer kaybetti: dolar bazında daha az
    assert result["metrics"]["total_return"] == pytest.approx(batch(client, ALWAYS, usd)["portfolio"]["total_return"])
    assert any("USD bazında" in note for note in result["notes"])


def test_final_test_uses_the_session_assumptions(client):
    write_rates(TRY=40.0)
    data = research(client, assumptions=REALISTIC)
    candidate = {c["name"]: c for c in data["candidates"]}["Ortalama üstü"]
    response = open_final(client, candidate['id'])
    assert response.status_code == 200, response.text
    final = response.json()
    assert final["assumptions"] == REALISTIC and final["alt"]["cash"] == "none"
    assert final["metrics"]["total_return"] > final["alt"]["metrics"]["total_return"]
    assert final["first_date"] >= "2024-01-01"
    assert open_final(client, candidate['id']).status_code == 400


def test_invalid_assumptions_are_rejected(client):
    response = client.post("/api/research/start", json={"request": "x", "universe": "Bankalar", "budget": 1,
                                                        "assumptions": {"cash": "bedava"}}, headers=OWN)
    assert response.status_code == 422


def test_old_database_and_old_sessions_still_work(tmp_path):
    """Eski veritabanında `assumptions` sütunu yok: sütun eklenir, eski oturumlar varsayımsız (None) okunur."""
    db = str(tmp_path / "eski.sqlite")
    with sqlite3.connect(db) as conn:
        conn.executescript("""
            CREATE TABLE research_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, finished_at TEXT,
                request TEXT, universe TEXT, universe_name TEXT, budget INTEGER, cost_bps REAL, status TEXT, message TEXT);
            INSERT INTO research_sessions (created_at, request, universe, universe_name, budget, cost_bps, status, message)
                VALUES ('2026-11-30T10:00:00+00:00', 'eski istek', '["GARAN.IS"]', 'Bankalar', 5, 10.0, 'bitti', '');
        """)
    old = store.get_session(db, 1)
    assert old["request"] == "eski istek" and old["assumptions"] is None
    new_id = store.create_session(db, "yeni", ["GARAN.IS"], "Bankalar", 3, 10.0, assumptions=REALISTIC)
    assert store.get_session(db, new_id)["assumptions"] == REALISTIC
    assert [s["assumptions"] for s in store.list_sessions(db)] == [REALISTIC, None]

    legacy = {"metrics": {"total_return": 0.2, "sharpe": 0.8, "max_drawdown": -0.1, "trades": 4},
              "benchmark": {"total_return": 0.1, "sharpe": 0.5, "max_drawdown": -0.2},
              "stats": {"ex_sr_daily": 0.02, "ex_skew": 0.0, "ex_kurt": 3.0, "n_days": 900},
              "windows": [], "lookahead": [], "cost": {}, "params": {}}
    store.add_candidate(db, 1, "Eski aday", "kod", result=legacy)  # karşılaştırması (alt) olmayan eski sonuç
    summary = session_summary(db, 1)
    assert summary["candidates"][0]["decision"] in DECISIONS
    assert summary["candidates"][0]["chance_p"] is None


def test_candidates_carry_the_real_return_like_the_batch_test(client):
    from tests.test_cash_assumption import write_inflation
    write_inflation(0.02)
    write_rates(TRY=40.0)
    data = research(client, assumptions=REALISTIC)
    result = next(c for c in data["candidates"] if c["name"] == "Ortalama üstü")["result"]
    summary = batch(client, MA, REALISTIC)
    assert result["real"]["series"] == "tufe_tr"
    assert result["metrics"]["real_total_return"] == pytest.approx(summary["portfolio"]["real_total_return"])
    assert result["benchmark"]["real_total_return"] == pytest.approx(summary["benchmark"]["real_total_return"])
    assert result["alt"]["metrics"]["real_total_return"] is not None


def test_column_added_by_another_connection_at_the_same_time_is_not_an_error(tmp_path):
    """19.12: iki istek aynı anda eski veritabanını açınca ikisi de sütunu eklemeye çalışıyordu ("duplicate column
    name" → 500). Öteki bağlantı eklediyse hata yok sayılır; başka hata yine yükselir."""
    db = tmp_path / "eski.sqlite"
    with sqlite3.connect(db) as conn:
        conn.executescript(store.SCHEMA)
    with sqlite3.connect(db) as first, sqlite3.connect(db) as second:
        store.add_column(first, "assumptions", "TEXT")
        store.add_column(second, "assumptions", "TEXT")  # ikinci bağlantı da eksik görmüştü
        names = [row[1] for row in second.execute("PRAGMA table_info(research_sessions)")]
        assert names.count("assumptions") == 1
        with pytest.raises(sqlite3.OperationalError):
            store.add_column(second, "bozuk", "TEXT )(")
    store.create_session(str(db), "istek", ["A"], "liste", 1, 10.0)  # bütün sütunlar tamamlanır


def test_old_candidates_are_measured_when_the_exchange_rate_starts_midweek(tmp_path, monkeypatch):
    """G-885: USD ölçümünde dönem kurun ilk gününden (çarşamba) başlar; eski adayın nakit faizi de o günden aranır."""
    def late_rate(ticker, start, end):
        frame = source(ticker, start, end)
        return frame[frame.index >= "2016-06-08"] if ticker == "USDTRY=X" else frame

    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    watchlists.save_watchlist("Bankalar", SYMBOLS)
    db = str(tmp_path / "s.sqlite")
    app = create_app(source=late_rate, store_root=tmp_path / "depo", results_db=db,
                     research_runner=runner)
    client = TestClient(app, base_url=BASE)
    write_rates(TRY=40.0, USD=2.0)
    data = research(client, assumptions={**REALISTIC, "currency": "USD"})
    fresh = {c["name"]: c for c in data["candidates"]}["Ortalama üstü"]
    assert fresh["result"]["first_date"] == "2016-06-08" and fresh["chance_p"] is not None
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")
    again = {c["name"]: c for c in client.get(f"/api/research/{data['session']['id']}").json()["candidates"]}["Ortalama üstü"]
    assert again["decision"] == fresh["decision"]
    assert again["edge"] == pytest.approx(fresh["edge"], abs=0.005)


def test_old_candidates_keep_the_interest_they_were_computed_with(client):
    """G-1031: eski kararlar (`gecmis/`) gelmeden önce hesaplanan adayın şans testi, eğrisindeki nakit hesabıyla yapılır."""
    folder = Path(os.environ["VELA_FAIZ_DIR"])
    (folder / "TRY.csv").write_text("date,annual_pct\n2020-01-01,40\n", encoding="utf-8")
    session = research(client, assumptions=REALISTIC)["session"]["id"]
    before = [annual_edge(timing) for _, timing in store.timings(client.app.db)]
    (folder / "gecmis").mkdir()
    (folder / "gecmis" / "TRY.csv").write_text("date,annual_pct\n2010-01-01,40\n", encoding="utf-8")
    with sqlite3.connect(client.app.db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")
    client.get(f"/api/research/{session}")
    after = [annual_edge(timing) for _, timing in store.timings(client.app.db)]
    assert before and after == pytest.approx(before, abs=0.002)


SHORT = '@strateji(ad="Kısa", yon="kisa")\ndef k(f, g, p):\n    return g.sma(5) < g.sma(20), g.sma(5) > g.sma(20)\n'


@pytest.mark.parametrize("extra", [{}, {"currency": "USD"}, {"costs": "liquidity", "limits": "market"}, {"currency": "USD", "cash": "none"}])
@pytest.mark.parametrize("code", [MA, SHORT])
def test_research_of_one_symbol_equals_the_single_test_at_the_next_open(tmp_path, monkeypatch, code, extra):
    """G-2275: tek sembolde arama da tekli test gibi ertesi günün açılışını kullanır."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    write_rates(TRY=40.0, USD=4.0)
    rng = np.random.default_rng(5)
    gap = np.exp(rng.normal(0, 0.01, len(INDEX)))

    def gapped(ticker, start, end):
        frame = source(ticker, start, end)
        return frame if ticker == "USDTRY=X" else frame.assign(open=frame["close"].shift(1).fillna(frame["close"]) * gap, high=frame["close"] * 1.05,
                                                               low=frame["close"] * 0.95)

    client = TestClient(create_app(source=gapped, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite", research_runner=runner), base_url=BASE)
    assumptions = {**REALISTIC, **extra}
    started = client.post("/api/research/start", headers=OWN, json={"source": "kendi", "code": code, "symbols": ["GARAN.IS"], "cost_bps": 10, "assumptions": assumptions})
    assert started.status_code == 200, started.text
    while (data := client.get(f"/api/research/{started.json()['session_id']}").json())["session"]["status"] == "calisiyor":
        time.sleep(0.05)
    found = data["candidates"][0]["result"]
    response = client.post("/api/strategy/test", headers=OWN, json={"code": code, "symbol": "GARAN.IS", "cost_bps": 10, "assumptions": assumptions})
    assert response.status_code == 200, response.text
    single = response.json()["metrics"]
    for key in ("total_return", "sharpe", "max_drawdown"):
        assert found["metrics"][key] == pytest.approx(single[key], rel=1e-9), key
    assert not any("ertesi günün kapanışında" in note for note in found["notes"])
