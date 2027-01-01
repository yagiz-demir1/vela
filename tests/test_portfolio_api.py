"""Portföy testi API'si: birden çok strateji aynı hesapta ve korelasyonları (kod aynı süreçte çalışır; ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.results.db import count_trials, sleeve_symbols
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
MA_LONG = '@strateji(ad="Uzun ortalama", parametreler={"n": 100})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
CONTRA = '@strateji(ad="Ters", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close < g.sma(p.n), f.close > g.sma(p.n)\n'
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
    seen = {"last_dates": []}

    def runner(code, frames, params=None, **kwargs):
        seen["last_dates"].append(max(df.index.max() for df in frames.values()))
        strategy = compile_strategy(code)
        positions = {symbol: strategy.positions(df) for symbol, df in frames.items()}
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": positions, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(positions)[:1]}}

    def _make():
        db = tmp_path / "sonuc.sqlite"
        app = create_app(source=source, store_root=tmp_path / "depo", results_db=db, research_runner=runner)
        return TestClient(app, base_url=BASE), seen, db

    return _make


def post(client, sleeves, **body):
    return client.post("/api/strategy/portfolio", json={"sleeves": sleeves, "cost_bps": 10, **body}, headers=OWN)


def test_two_strategies_share_one_account(make):
    client, seen, db = make()
    response = post(client, [{"code": MA, "universe": "Bankalar"}, {"code": MA_LONG, "symbol": "GARAN.IS"}])
    assert response.status_code == 200, response.text
    body = response.json()
    assert [s["name"] for s in body["sleeves"]] == ["Ortalama üstü", "Uzun ortalama"]
    assert [s["target"] for s in body["sleeves"]] == ["Bankalar", "GARAN.IS"]
    assert [s["weight"] for s in body["sleeves"]] == [0.5, 0.5]
    assert body["sleeves"][0]["symbols"] == 3 and body["sleeves"][1]["symbols"] == 1
    for part in [body["portfolio"], body["benchmark"], *(s["metrics"] for s in body["sleeves"])]:
        assert {"total_return", "annual_return", "sharpe", "max_drawdown"} <= set(part)
        assert part["max_drawdown"] <= 0
    assert body["portfolio"]["trades"] == sum(s["metrics"]["trades"] for s in body["sleeves"]) > 0
    corr = body["correlation"]
    assert corr["names"] == ["Ortalama üstü", "Uzun ortalama"]
    assert corr["matrix"][0][0] == pytest.approx(1.0) and corr["matrix"][0][1] == corr["matrix"][1][0]
    assert -1 <= corr["matrix"][0][1] <= 1
    assert len(body["curves"]["portfolio"]) > 100 and len(body["curves"]["sleeves"]) == 2
    assert body["period"] == "gelistirme" and body["cutoff"] == "2024-01-01"


def test_symbol_without_development_data_is_not_recorded_as_tested(make, tmp_path, monkeypatch):
    """G-2273: geliştirme döneminde verisi olmayan sembol ölçülmedi; çapraz test onu keşif sembolü saymaz."""
    young = SYMBOLS[-1]
    full = source
    monkeypatch.setitem(globals(), "source", lambda ticker, start, end: full(ticker, start, end).loc["2024-03-01" if ticker == young else "2016":])
    client, _, db = make()
    response = post(client, [{"code": MA, "universe": "Bankalar"}, {"code": MA_LONG, "symbol": SYMBOLS[0]}])
    assert response.status_code == 200, response.text
    assert [(code, sorted(own)) for code, own in sleeve_symbols(str(db))] == [(MA, sorted(SYMBOLS[:-1])), (MA_LONG, SYMBOLS[:1])]


def test_portfolio_only_sees_the_development_period_counts_trials_and_a_sleeve_matches_the_batch_summary(make):
    client, seen, db = make()
    body = post(client, [{"code": MA, "universe": "Bankalar"}, {"code": MA_LONG, "universe": "Bankalar"}]).json()
    assert len(seen["last_dates"]) == 2 and max(seen["last_dates"]) < pd.Timestamp("2024-01-01")
    assert body["end"] < "2024-01-01"
    assert body["trials"] == count_trials(str(db), "gelistirme", source="ekran") == 2
    assert count_trials(str(db), "final") == 0

    # Kolun tek başına sonucu, aynı listede toplu testin portföy özetiyle aynı (aynı hesap).
    batch = client.post("/api/strategy/batch", json={"code": MA, "universe": "Bankalar", "cost_bps": 10},
                        headers=OWN).json()
    sleeve = body["sleeves"][0]["metrics"]
    assert sleeve["total_return"] == pytest.approx(batch["summary"]["portfolio"]["total_return"])
    assert sleeve["sharpe"] == pytest.approx(batch["summary"]["portfolio"]["sharpe"])
    assert body["sleeves"][0]["benchmark"]["total_return"] == pytest.approx(
        batch["summary"]["benchmark"]["total_return"])


def test_identical_strategies_are_flagged_as_very_similar(make):
    client, seen, db = make()
    body = post(client, [{"code": MA, "universe": "Bankalar"}, {"code": MA, "universe": "Bankalar"},
                         {"code": CONTRA, "universe": "Bankalar"}]).json()
    matrix = body["correlation"]["matrix"]
    assert matrix[0][1] == pytest.approx(1.0)
    assert matrix[0][2] < 0  # ters strateji
    assert body["similar"][0]["a"] == 0 and body["similar"][0]["b"] == 1 and body["similar"][0]["level"] == "yuksek"
    assert all(pair["b"] != 2 for pair in body["similar"])
    assert any("çok benzer" in note for note in body["notes"])


def test_given_weights_are_used(make):
    client, seen, db = make()
    body = post(client, [{"code": MA, "universe": "Bankalar", "weight": 75},
                         {"code": MA_LONG, "symbol": "GARAN.IS", "weight": 25}]).json()
    assert [s["weight"] for s in body["sleeves"]] == [0.75, 0.25]


def test_drawdown_limit_applies_to_the_whole_account(make):
    client, seen, db = make()
    body = post(client, [{"code": MA, "universe": "Bankalar"}, {"code": CONTRA, "universe": "Bankalar"}],
                risk={"max_drawdown_pct": 1}).json()
    assert body["risk"] is not None and body["risk"]["halted"] is not None
    assert body["portfolio"]["max_drawdown"] >= -0.05  # sınır aşıldıktan sonra işlem yok (bir günlük kayıp kadar)


@pytest.mark.parametrize("sleeves", [
    [{"code": MA, "universe": "Bankalar"}],  # tek strateji: portföy değil
    [{"code": MA, "universe": "Bankalar", "symbol": "GARAN.IS"}, {"code": MA, "universe": "Bankalar"}],
    [{"code": MA}, {"code": MA, "universe": "Bankalar"}],
    [{"code": MA, "universe": "Bankalar", "weight": 50}, {"code": MA, "universe": "Bankalar"}],
])
def test_invalid_requests_are_rejected(make, sleeves):
    client, seen, db = make()
    assert post(client, sleeves).status_code in (400, 422)


def test_unknown_list_is_rejected(make):
    client, seen, db = make()
    response = post(client, [{"code": MA, "universe": "Yok"}, {"code": MA, "universe": "Bankalar"}])
    assert response.status_code == 400 and "Yok" in response.json()["detail"]


def test_other_sites_cannot_run_code(make):
    client, seen, db = make()
    response = client.post("/api/strategy/portfolio", headers={"Origin": "https://kotu.example"},
                           json={"sleeves": [{"code": MA, "universe": "Bankalar"}, {"code": MA, "symbol": "GARAN.IS"}]})
    assert response.status_code == 403 and seen["last_dates"] == []


def test_portfolio_warms_a_process_for_each_remaining_strategy(make, tmp_path, monkeypatch):
    """G-246: her kol ayrı süreçte çalışır; gerçek çalıştırıcıyla istek kalan kol sayısı kadar süreci önceden açtırır
    ve bitince kullanılmayanları kapatır. Sahte çalıştırıcı (testler, araştırma) süreç açtırmaz."""
    from vela.strategies import sandbox

    calls, real = [], sandbox.prewarm
    monkeypatch.setattr(sandbox, "prewarm", lambda count: (calls.append(count), real(count))[1])
    sleeves = [{"code": MA, "universe": "Bankalar"}, {"code": MA_LONG, "symbol": "GARAN.IS"}]
    client, _, _ = make()  # sahte çalıştırıcı
    assert post(client, sleeves).status_code == 200
    assert calls == []
    app = create_app(source=source, store_root=tmp_path / "depo2", results_db=tmp_path / "sonuc2.sqlite")
    response = post(TestClient(app, base_url=BASE), sleeves)
    assert response.status_code == 200, response.text
    assert calls == [2, 1]
    assert sandbox._extra == []


@pytest.mark.parametrize("currency", ["local", "USD"])
def test_sleeve_order_does_not_change_a_mixed_currency_account(make, currency, tmp_path, monkeypatch):
    """G-1400: kolların yeri değişince sonuç değişiyordu; her kol tek başına testindeki gibi kendi faizini kazanır."""
    for code, annual in (("USD", 2), ("TRY", 20)):
        (tmp_path / f"{code}.csv").write_text(f"date,annual_pct\n2010-01-01,{annual}\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path))
    client, _, _ = make()
    sleeves = [{"code": MA, "symbol": "^NDX"}, {"code": MA_LONG, "symbol": "GARAN.IS"}]
    assumptions = {"cash": "rate", "currency": currency}
    first = post(client, sleeves, assumptions=assumptions).json()
    second = post(client, sleeves[::-1], assumptions=assumptions).json()
    assert first["portfolio"] == pytest.approx(second["portfolio"])
    assert first["benchmark"] == pytest.approx(second["benchmark"])
    assert [s["metrics"] for s in first["sleeves"]] == [pytest.approx(s["metrics"]) for s in second["sleeves"][::-1]]
    alone = client.post("/api/strategy/test", json={"code": MA, "symbol": "^NDX", "cost_bps": 10, "assumptions": assumptions},
                        headers=OWN).json()
    assert first["sleeves"][0]["metrics"]["total_return"] == pytest.approx(alone["metrics"]["total_return"])
