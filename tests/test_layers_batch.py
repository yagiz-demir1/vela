"""G-1700, G-1701: çapraz ve toplu test katmanlı stratejiyi tek sembol testiyle aynı ölçer; ölçülemeyen strateji veri
indirilmeden, tek kısa nedenle reddedilir.

Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

import pytest
from fastapi.testclient import TestClient

from test_layers_api import BASE, HEDGED, OWN, PLAIN, SPOT_LAYER, frame
from vela.data import membership
from vela.data.rates import _REPO_RATES_DIR
from vela.results.db import count_trials
from vela.strategies.sandbox import LAYERS_REFUSED, ORDERS_REFUSED
from vela.ui import watchlists
from vela.web.app import create_app
from vela.web.layered_measure import RISK_WITH_LAYERS

FUTURES = ('@strateji(ad="Vadeli", parametreler={"n": 100})\ndef k(f, g, p):\n'
           '    return vadeli(1.5 * (f.close > g.sma(p.n)) - 0.5 * (f.close < g.sma(p.n)))\n')
ORDERS = '@strateji(ad="Emirli")\ndef t(f, g, p):\n    return f.close > g.sma(20), None, emir(stop=5)\n'
GAP = '@strateji(ad="Boşluk", zaman="gun_ici")\ndef t(f, g, p):\n    return f.open < f.dun.close\n'
MEASURES = ("total_return", "sharpe", "sortino", "max_drawdown", "trades", "hit_rate", "profit_factor", "avg_worst",
            "avg_best", "real_total_return")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(_REPO_RATES_DIR))
    watchlists.save_watchlist("Karışık", ["^NDX", "^GSPC", "AAPL"])
    watchlists.save_watchlist("Hisseler", ["AAPL", "MSFT"])
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "AKBNK.IS"])
    read = []

    def source(ticker, start, end):
        read.append(ticker)
        return frame(ticker, "2012-01-02")

    db = tmp_path / "s.sqlite"
    client = TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=db), base_url=BASE)
    return client, read, db


def cross(client, code, universe="Karışık", **body):
    return client.post("/api/strategy/batch", headers=OWN, json={
        "code": code, "universe": universe, "cost_bps": 5, "cross": True, "assumptions": {"cash": "rate"}, **body})


def single(client, code, symbol, **body):
    answer = client.post("/api/strategy/test", headers=OWN, json={
        "symbol": symbol, "code": code, "cost_bps": 5, "assumptions": {"cash": "rate"}, **body})
    assert answer.status_code == 200, answer.text
    return answer.json()


def close_to(value):
    """Hesaplanamayan ölçü (None) iki yanda da None olmalı; pytest 9.2 `approx(None, rel=...)` kabul etmez."""
    return None if value is None else pytest.approx(value, rel=1e-9)


@pytest.mark.parametrize("code, assumptions", [
    (HEDGED, {"cash": "rate"}),
    (HEDGED, {"cash": "none", "execution": "next_open"}),
    (SPOT_LAYER, {"cash": "rate", "costs": "liquidity"}),
    (FUTURES, {"cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}),
])
def test_every_symbol_gives_the_same_result_as_the_single_symbol_test(app, code, assumptions):
    client, _, _ = app
    answer = cross(client, code, assumptions=assumptions)
    assert answer.status_code == 200, answer.text
    data = answer.json()
    assert len(data["rows"]) + len(data["errors"]) == 3 and len(data["rows"]) >= 2
    for row in data["rows"]:
        alone = single(client, code, row["symbol"], assumptions=assumptions)
        for key in MEASURES:
            assert row[key] == close_to(alone["metrics"][key]), (row["symbol"], key)
        for key in ("total_return", "sharpe"):
            assert row[f"bench_{key}"] == pytest.approx(alone["benchmark"][key], rel=1e-9), (row["symbol"], key)
        assert data["assumptions"] == alone["assumptions"]
    assert data["layers"]["rows"] and data["cross"]["tested"] == len(data["rows"])


def test_other_currency_and_market_rules_match_the_single_test_too(app):
    client, _, _ = app
    options = {"cash": "rate", "currency": "USD", "limits": "market", "shorts": "market", "costs": "market"}
    data = cross(client, FUTURES, "Bankalar", assumptions=options).json()
    assert {row["symbol"] for row in data["rows"]} == {"GARAN.IS", "AKBNK.IS"}
    for row in data["rows"]:
        alone = single(client, FUTURES, row["symbol"], assumptions=options)["metrics"]
        assert [row[key] for key in MEASURES] == [close_to(alone[key]) for key in MEASURES]


def test_spot_only_layer_equals_the_plain_strategy(app):
    client, _, _ = app
    layered, plain = cross(client, SPOT_LAYER).json(), cross(client, PLAIN).json()
    rows = {row["symbol"]: row for row in plain["rows"]}
    for row in layered["rows"]:
        for key in ("total_return", "sharpe", "max_drawdown", "trades"):
            assert row[key] == pytest.approx(rows[row["symbol"]][key], rel=1e-6)
    assert layered["cross"]["beat"] == plain["cross"]["beat"]
    assert layered["cross"]["chance"] == pytest.approx(plain["cross"]["chance"], rel=1e-6)
    assert plain["layers"] is None


def test_symbol_without_volatility_is_reported_not_estimated(app):
    client, _, db = app
    data = cross(client, HEDGED).json()
    assert {row["symbol"] for row in data["rows"]} == {"^NDX", "^GSPC"}
    assert "oynaklık endeksi yok" in data["errors"]["AAPL"]
    assert count_trials(db, "gelistirme", "ekran") == 2  # ölçülemeyen sembol deneme sayılmaz
    nothing = cross(client, HEDGED, "Hisseler")
    assert nothing.status_code == 400 and "AAPL için oynaklık endeksi yok" in nothing.json()["detail"]
    assert "1 hata daha" in nothing.json()["detail"] and "MSFT" not in nothing.json()["detail"]
    assert count_trials(db, "gelistirme", "ekran") == 2


def test_final_period_stays_closed_and_the_result_is_kept_in_history(app):
    client, _, _ = app
    data = cross(client, HEDGED, assumptions={"cash": "none", "execution": "next_open"}).json()
    assert data["period"] == "gelistirme" and data["end"] < "2022-01-01"
    kept = client.get("/api/history", params={"kind": "capraz"}).json()[0]
    assert kept["id"] == data["history_id"]
    assert kept["assumptions"]["cash"] == "rate" and kept["assumptions"]["execution"] == "next_open"
    assert kept["assumptions"]["execution_label"] == "ertesi gün kapanışı"


def test_days_outside_the_index_hold_no_layer(app, monkeypatch, tmp_path):
    """Endeks listesinde sembol üye olmadığı günlerde ne pozisyon ne opsiyon taşır; al-tut'u da o günlerde nakittedir."""
    client, _, _ = app
    whole = {row["symbol"]: row for row in cross(client, FUTURES).json()["rows"]}
    path = tmp_path / "uyelik.csv"
    path.write_text("date,index,symbol,change\n2018-01-02,Karışık,AAPL,giris\n", encoding="utf-8")
    events = membership.load_events(path)
    monkeypatch.setattr(membership, "load_events", lambda *args, **kwargs: events)
    monkeypatch.setattr(membership, "INDEX_TAGS", (*membership.INDEX_TAGS, "Karışık"))  # üyelik kuralı bu listede geçerli
    rows = {row["symbol"]: row for row in cross(client, FUTURES).json()["rows"]}
    assert 0 < rows["AAPL"]["trades"] < whole["AAPL"]["trades"]
    assert rows["AAPL"]["bench_total_return"] != whole["AAPL"]["bench_total_return"]
    assert rows["^NDX"]["trades"] == whole["^NDX"]["trades"]


@pytest.mark.parametrize("section, code, reason", [
    ("capraz", GAP, "açılış fiyatıyla işlem yapıyor"), ("toplu", GAP, "açılış fiyatıyla işlem yapıyor"),
    ("karma", HEDGED, LAYERS_REFUSED), ("durum", HEDGED, LAYERS_REFUSED), ("durum", ORDERS, ORDERS_REFUSED),
    ("capraz", HEDGED, None), ("toplu", HEDGED, None), ("capraz", ORDERS, None), ("karma", ORDERS, None), ("durum", PLAIN, None)],
    ids=lambda value: None if value and len(value) > 10 else str(value))
def test_section_says_up_front_what_it_cannot_measure(app, section, code, reason):
    """Sayfanın önceden sorduğu cevap, testin kendi cevabıyla aynıdır; ret veri okunmadan ve deneme yazılmadan gelir."""
    client, read, db = app
    asked = client.post("/api/strategy/support", json={"code": code, "section": section})
    assert asked.status_code == 200, asked.text
    refused = asked.json()["refused"]
    assert refused is None if reason is None else reason in refused
    path, body = {
        "capraz": ("batch", {"code": code, "universe": "Karışık", "cross": True}),
        "toplu": ("batch", {"code": code, "universe": "Karışık"}),
        "karma": ("portfolio", {"sleeves": [{"code": PLAIN, "symbol": "AAPL"}, {"code": code, "symbol": "AAPL"}]}),
        "durum": ("status", {"code": code, "universe": "Karışık"})}[section]
    answer = client.post(f"/api/strategy/{path}", json=body, headers=OWN)
    if reason is None:
        assert answer.status_code == 200, answer.text
    else:
        assert answer.status_code == 400 and refused in answer.json()["detail"]
        assert read == [] and count_trials(db, "gelistirme", "ekran") == 0


def test_risk_rules_with_layers_and_broken_code_are_refused_up_front(app):
    client, read, _ = app
    ask = lambda **body: client.post("/api/strategy/support", json={"section": "capraz", **body})  # noqa: E731
    assert ask(code=HEDGED, risk={"stop_pct": 5}).json()["refused"] == RISK_WITH_LAYERS
    assert ask(code=PLAIN, risk={"stop_pct": 5}).json()["refused"] is None
    assert cross(client, HEDGED, risk={"stop_pct": 5}).json()["detail"] == RISK_WITH_LAYERS
    assert "Sözdizimi hatası" in ask(code="def (").json()["refused"] and read == []


def test_misspelled_timing_lists_the_valid_values(app):
    client, read, _ = app
    refused = client.post("/api/strategy/support", json={"section": "capraz", "code": GAP.replace("gun_ici", "gunici")}).json()["refused"]
    assert refused.startswith("zaman şunlardan biri olmalı") and '"gunici"' in refused and read == []
