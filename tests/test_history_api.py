"""G-117: sonuç geçmişi API'si ve testlerin kendiliğinden kaydı (ağa çıkılmaz)."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import single_url
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
RSI = '@strateji(ad="Dip alımı", parametreler={"n": 14})\ndef d(f, g, p):\n    return g.rsi(p.n) < 35, g.rsi(p.n) > 60\n'


def source(ticker, start, end):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close * 1.001, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE)


def single(client, code=MA, symbol="GARAN.IS", **extra):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme", **extra}
    response = client.post(single_url(client, body["period"]), json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def test_every_kind_of_test_is_recorded(client):
    assert client.get("/api/history").json() == []
    one = single(client, assumptions={"execution": "next_open"})
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    batch = client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "İkili", "cost_bps": 10}).json()
    rows = client.get("/api/history").json()
    assert [row["kind"] for row in rows] == ["toplu", "tek"]  # en yeni önce
    assert [row["id"] for row in rows] == [batch["history_id"], one["history_id"]]

    tek = rows[1]
    assert tek["strategy"] == "Ortalama üstü" and tek["target"] == "GARAN.IS" and tek["period"] == "gelistirme"
    assert tek["assumptions"]["execution"] == "next_open" and tek["params"] == {"n": 20} and tek["cost_bps"] == 10
    assert tek["metrics"] == {key: one["metrics"][key] for key in
                              ("total_return", "sharpe", "max_drawdown", "trades", "real_total_return", "sortino", "profit_factor", "hit_rate",
                               "avg_worst", "avg_best")}
    assert tek["benchmark"] == one["benchmark"]
    assert tek["start"] == "2016-01-01" and tek["end"] == "2023-12-29"
    assert tek["stats"]["n_days"] > 1000 and "code" not in tek

    toplu = rows[0]
    assert toplu["target"] == "İkili" and toplu["metrics"]["total_return"] == batch["summary"]["portfolio"]["total_return"]
    assert toplu["metrics"]["trades"] == sum(row["trades"] for row in batch["rows"])
    assert toplu["benchmark"] == batch["summary"]["benchmark"]

    full = client.get(f"/api/history/{one['history_id']}").json()
    assert full["code"] == MA
    assert client.get("/api/history/9999").status_code == 404


def test_failed_tests_are_not_recorded(client):
    bad = client.post("/api/strategy/test", headers=OWN, json={"symbol": "GARAN.IS", "timeframe": "1d",
                                                              "code": "import os\n" + MA})
    assert bad.status_code == 400
    assert client.get("/api/history").json() == []


def test_filters(client):
    single(client)
    single(client, code=RSI)
    single(client, symbol="AKBNK.IS")
    get = lambda **params: client.get("/api/history", params=params).json()  # noqa: E731
    assert [row["strategy"] for row in get(strategy="Dip alımı")] == ["Dip alımı"]
    assert len(get(target="GARAN.IS")) == 2 and len(get(kind="tek")) == 3 and get(kind="toplu") == []
    assert len(get(limit=2)) == 2
    assert client.get("/api/history", params={"limit": 0}).status_code == 422


def test_compare_returns_rows_in_the_requested_order_with_deflated_sharpe(client):
    a, b = single(client)["history_id"], single(client, code=RSI)["history_id"]
    response = client.post("/api/history/compare", json={"ids": [b, a]}, headers=OWN)
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["id"] for row in rows] == [b, a]
    assert rows[0]["strategy"] == "Dip alımı" and rows[0]["n_trials"] == 2
    assert all(0.0 <= row["deflated_sharpe"] <= 1.0 for row in rows)
    assert rows[1]["excess_return"] == pytest.approx(rows[1]["total_return"] - rows[1]["bench_total_return"])
    assert {"real_total_return", "bench_real_total_return"} <= set(rows[0])  # veri yoksa None
    assert client.post("/api/history/compare", json={"ids": [a, 9999]}, headers=OWN).status_code == 404
    assert client.post("/api/history/compare", json={"ids": []}, headers=OWN).status_code == 422
    assert client.post("/api/history/compare", json={"ids": list(range(1, 23))}, headers=OWN).status_code == 422


def test_delete_needs_our_own_page(client):
    rid = single(client)["history_id"]
    assert client.delete(f"/api/history/{rid}", headers={"Origin": "http://kotu.example"}).status_code == 403
    assert len(client.get("/api/history").json()) == 1
    assert client.delete(f"/api/history/{rid}", headers=OWN).status_code == 200
    assert client.get("/api/history").json() == []
    assert client.delete(f"/api/history/{rid}", headers=OWN).status_code == 404


def test_final_period_tests_are_recorded_as_final(client):
    body = single(client, period="final")
    row = client.get("/api/history").json()[0]
    assert row["id"] == body["history_id"] and row["period"] == "final" and row["start"] >= "2024-01-01"


def test_workshop_trials_are_listed_with_the_tests(client, tmp_path):
    """G-1190: atölye denemeleri `history` tablosuna yazılmaz; liste onları da gösterir (eskiler dahil), kopyalamadan."""
    from vela.research import store

    db = str(tmp_path / "sonuc.sqlite")

    def result(total, sharpe):
        return {"metrics": {"total_return": total, "sharpe": sharpe, "trades": 7},
                "benchmark": {"total_return": 0.1, "sharpe": 0.5}, "first_date": "2016-01-04", "last_date": "2023-12-29"}

    single(client)
    idea = store.create_session(db, "trend", ["^NDX"], "NASDAQ100", 5, 10.0, assumptions={"cash": "faiz"}, source="sablon")
    first = store.add_candidate(db, idea, "Dört vadeli ivme", "kod", result=result(0.4, 0.75))
    store.add_candidate(db, idea, "Bozuk", "kod", error="hata")  # sonuçsuz aday listeye girmez
    search = store.create_session(db, "", ["GARAN.IS"], "", 3, 10.0, source="parametre")
    store.add_candidate(db, search, "MA n=10", "kod", result=result(0.2, 0.3))
    best = store.add_candidate(db, search, "MA n=20", "kod", result=result(0.5, 0.9))
    store.add_candidate(db, search, "MA n=30", "kod", result=result(0.1, 0.1))

    rows = client.get("/api/history").json()
    assert [row["kind"] for row in rows] == ["parametre", "atolye", "tek"]  # en yeni önce
    found, trial = rows[0], rows[1]
    assert (trial["id"], trial["strategy"], trial["target"]) == (f"atolye-{first}", "Dört vadeli ivme", "NASDAQ100")
    assert (trial["session_id"], trial["candidate_id"]) == (idea, first)
    assert trial["metrics"]["sharpe"] == 0.75 and trial["start"] == "2016-01-04"
    assert (found["candidate_id"], found["strategy"], found["count"], found["target"]) == (best, "MA n=20", 3, "GARAN.IS")
    assert [row["kind"] for row in client.get("/api/history?kind=atolye").json()] == ["atolye"]
    assert [row["kind"] for row in client.get("/api/history?kind=tek").json()] == ["tek"]
    assert [row["kind"] for row in client.get("/api/history?limit=1").json()] == ["parametre", "atolye", "tek"]  # sınır kaynak başına
    # G-1200: al-tut'u riske göre geçen ve yeterli işlemi olan deneme "umut veren"; geleceğe bakan değil
    assert (found["promising"], trial["promising"]) == (True, True)
    peeking = {**result(0.4, 0.9), "lookahead": ["2020-01-02"]}
    store.add_candidate(db, idea, "Geleceğe bakan", "kod", result=peeking)
    store.add_candidate(db, idea, "Al-tut altı", "kod", result=result(0.4, 0.2))
    flags = {row["strategy"]: row["promising"] for row in client.get("/api/history?kind=atolye").json()}
    assert flags == {"Dört vadeli ivme": True, "Geleceğe bakan": False, "Al-tut altı": False}
    storage = client.get("/api/history/storage").json()
    assert storage["bytes"] > 0 and storage["warn"] is False and storage["limit"] == 500 * 1024 * 1024
    # tek işlemle şanslı ayar "en iyi" seçilmez; Sharpe'ı 0 olan ayar da eksik sayılmaz
    lucky = store.create_session(db, "", ["GARAN.IS"], "", 3, 10.0, source="parametre")
    few = result(0.9, 2.1)
    few["metrics"]["trades"] = 1
    store.add_candidate(db, lucky, "MA n=5", "kod", result=few)
    store.add_candidate(db, lucky, "MA n=6", "kod", result=result(-0.1, -0.4))
    flat = store.add_candidate(db, lucky, "MA n=7", "kod", result=result(0.0, 0.0))
    assert client.get("/api/history").json()[0]["candidate_id"] == flat
    from vela.results import history
    assert len(history.list_results(db)) == 1  # deneme sayısı hesapları (karşılaştırma) aynı kalır


def test_single_test_keeps_what_the_detail_view_shows(client):
    """G-1262: eğriler ve denetimler kayıtla saklanır; liste onları taşımaz, tek kayıt açar."""
    body = single(client)
    listed = client.get("/api/history").json()[0]
    assert "detail" not in listed and "origin" not in listed and "cross" not in listed
    full = client.get(f"/api/history/{body['history_id']}").json()
    curves = full["detail"]["curves"]
    assert len(curves["equity"]) == len(curves["benchmark_equity"]) > 100
    assert curves["equity"][-1]["value"] == pytest.approx(1 + body["metrics"]["total_return"], rel=1e-6)
    assert full["detail"]["lookahead"] == body["lookahead"] and full["detail"]["without_best"] == body["without_best"]
    assert full["code_used"] == MA and full["seen_symbols"] == ["GARAN.IS"]


def test_cross_test_is_recorded_once_with_its_verdict_and_source(client, tmp_path):
    """G-1264: çapraz test liste başına tek kayıttır; hangi sonuçtan geldiği yazılır, deneme sayısı sembol sayısı kalır."""
    from vela.results.db import count_trials

    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    source = str(single(client)["history_id"])
    db = str(tmp_path / "sonuc.sqlite")
    before = count_trials(db, "gelistirme", source="ekran")
    answer = client.post("/api/strategy/batch", headers=OWN, json={
        "code": MA, "universe": "İkili", "cross": True, "discovery": ["GARAN.IS"], "origin": source})
    assert answer.status_code == 200, answer.text
    answer = answer.json()
    rows = client.get("/api/history").json()
    assert [row["kind"] for row in rows] == ["capraz", "tek"]
    assert rows[0]["origin"] == source and rows[0]["cross"]["verdict"] == answer["cross"]["verdict"]
    assert count_trials(db, "gelistirme", source="ekran") - before == len(answer["rows"])
    full = client.get(f"/api/history/{rows[0]['id']}").json()
    assert {row["symbol"] for row in full["detail"]["rows"]} == {row["symbol"] for row in answer["rows"]}
    assert full["seen_symbols"] == ["GARAN.IS"]  # çapraz testin kendi listesi "görülmüş" sayılmaz: test yinelenebilir
    bad = client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "İkili", "origin": "<x>"})
    assert bad.status_code == 422


def test_code_is_returned_with_the_tested_parameters(client, tmp_path):
    from vela.results import history

    db = str(tmp_path / "sonuc.sqlite")
    empty = {"total_return": 0.1, "sharpe": 0.2, "max_drawdown": -0.1}
    number = history.record_result(db, {
        "kind": "tek", "strategy": "x", "target": "GARAN.IS", "period": "gelistirme", "cost_bps": 10, "assumptions": {},
        "params": {"n": 35}, "metrics": {**empty, "trades": 3}, "benchmark": empty, "start": "2016-01-01",
        "end": "2020-01-01", "code": MA})
    full = client.get(f"/api/history/{number}").json()
    assert full["code"] == MA and '"n": 35' in full["code_used"].replace("'", '"') and full["detail"] is None


def test_database_from_an_older_version_is_still_listed(client, tmp_path):
    """G-1262: yeni sütunlar eski veritabanına okurken eklenir; eski kayıtlar kaybolmaz."""
    import sqlite3
    from contextlib import closing

    single(client)
    db = str(tmp_path / "sonuc.sqlite")
    with closing(sqlite3.connect(db)) as conn:
        for name in ("origin", "cross_summary", "detail"):
            conn.execute(f"ALTER TABLE history DROP COLUMN {name}")
        conn.commit()
    row = client.get("/api/history").json()[0]
    assert row["strategy"] == "Ortalama üstü" and client.get(f"/api/history/{row['id']}").json()["detail"] is None


def test_workshop_session_remembers_its_source(client, tmp_path):
    from vela.research import store

    db = str(tmp_path / "sonuc.sqlite")
    session = store.create_session(db, "x", ["GARAN.IS"], "GARAN.IS", 1, 10.0, source="kendi", origin="atolye-7")
    store.add_candidate(db, session, "Y", "kod", result={
        "metrics": {"total_return": 0.1, "sharpe": 0.5, "trades": 7}, "benchmark": {"total_return": 0.1, "sharpe": 0.4}})
    assert client.get("/api/history").json()[0]["origin"] == "atolye-7"


def test_batch_record_opens_after_its_list_changed_and_keeps_the_tested_symbols(client):
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    batch = client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "İkili"}).json()
    watchlists.change_watchlist("İkili", [], ["GARAN.IS", "AKBNK.IS"])
    full = client.get(f"/api/history/{batch['history_id']}")
    assert full.status_code == 200 and set(full.json()["seen_symbols"]) == {"GARAN.IS", "AKBNK.IS"}


def test_cross_test_does_not_count_symbols_of_any_earlier_result(client, tmp_path):
    """G-1264: tek test → arama → çapraz test: ilk testin sembolü de keşif sayılır; bozuk zincir testi durdurmaz."""
    from vela.research import store

    db = str(tmp_path / "sonuc.sqlite")
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    first = str(single(client)["history_id"])
    search = store.create_session(db, "", ["THYAO.IS"], "THYAO.IS", 1, 10.0, source="parametre", origin=first)
    number = store.add_candidate(db, search, "MA", MA)
    answer = client.post("/api/strategy/batch", headers=OWN, json={
        "code": MA, "universe": "İkili", "cross": True, "origin": f"arama-{search}.{number}"}).json()
    assert answer["discovery"] == ["GARAN.IS", "THYAO.IS"] and answer["cross"]["discovery"]["tested"] == 1
    missing = client.post("/api/strategy/batch", headers=OWN, json={
        "code": MA, "universe": "İkili", "cross": True, "origin": "atolye-999"})
    assert missing.status_code == 200 and missing.json()["discovery"] == ["GARAN.IS"]  # G-2248: aynı kodun tek testi


def test_tests_and_workshop_sessions_carry_data_and_app_version(client, tmp_path, monkeypatch):
    """G-2123: paket yokken "yok" yazılır; paket gelince günü ve özeti. Damga deneme sayısını değiştirmez."""
    from vela.data import pack
    from vela.research import store
    from vela.web import version

    monkeypatch.setattr(version, "installed_version", lambda: {"sha": "15e88d2", "date": "2027-01-01", "source": "exe"})
    monkeypatch.setenv("VELA_DEPO_DIR", str(tmp_path / "paketli"))
    first = single(client)
    row = client.get("/api/history").json()[0]
    assert (row["data_version"], row["app_version"]) == ("yok", "15e88d2 2027-01-01")
    pack.write(tmp_path / "paketli" / pack.PACK_DIR, {"GARAN.IS": source("GARAN.IS", "", "").assign(raw_close=1.0)},
               pd.Timestamp("2026-12-31"))
    second = single(client, code=RSI)
    assert client.get(f"/api/history/{second['history_id']}").json()["data_version"].startswith("2026-12-31 ")
    assert second["trials"] == first["trials"] + 1

    db = str(tmp_path / "sonuc.sqlite")
    for stamp in ({}, version.made_with()):
        session = store.create_session(db, "x", ["GARAN.IS"], "GARAN.IS", 1, 10.0, source="kendi", **stamp)
        store.add_candidate(db, session, "Y", "kod", result={
            "metrics": {"total_return": 0.1, "sharpe": 0.5, "trades": 7}, "benchmark": {"total_return": 0.1, "sharpe": 0.4}})
    stamped, plain = [row for row in client.get("/api/history").json() if row["kind"] == "atolye"]
    assert stamped["app_version"] == "15e88d2 2027-01-01" and "app_version" not in plain and "data_version" not in plain


@pytest.mark.parametrize("kind", ["tek", "toplu"])
def test_record_names_both_packs_when_the_pack_changes_during_the_test(client, monkeypatch, kind):
    """G-2123: fiyatlar eski paketten okunup kayıt yeni paket gelince yazılırsa yalnız yeni paket yazılmaz."""
    from vela.data import pack_sync
    from vela.web import batch_api, strategy_test_api

    current = {"pack": "2026-12-31 aaaaaaaa"}
    monkeypatch.setattr(pack_sync, "data_version", lambda: current["pack"])
    module, name = (strategy_test_api, "run_strategy_code") if kind == "tek" else (batch_api, "load_development")
    original = getattr(module, name)

    def pack_arrives(*args, **kwargs):
        done = original(*args, **kwargs)
        current["pack"] = "2027-01-04 bbbbbbbb"
        return done

    monkeypatch.setattr(module, name, pack_arrives)
    if kind == "tek":
        single(client)
    else:
        watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
        assert client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "İkili", "cost_bps": 10}).status_code == 200
    assert client.get("/api/history").json()[0]["data_version"] == "2026-12-31 aaaaaaaa → 2027-01-04 bbbbbbbb"


def test_cross_test_does_not_count_symbols_the_same_code_was_tried_on(client, tmp_path):
    """G-2248: "gönder" ile bağlanmamış eski denemeler de keşiftir; ad, ayar değeri, yorum ve boşluk kodu başka yapmaz."""
    from vela.research import store
    from vela.web.history_api import seen_with

    db = str(tmp_path / "sonuc.sqlite")
    watchlists.save_watchlist("İkili", ["GARAN.IS", "AKBNK.IS"])
    single(client)  # GARAN.IS, kaynaksız
    tuned = MA.replace('"n": 20', '"n": 35').replace("Ortalama üstü", "Başka ad") + "\n# not\n"
    assert '"n": 35' in tuned

    def cross(**extra):
        answer = client.post("/api/strategy/batch", headers=OWN, json={"code": tuned, "universe": "İkili", "cross": True, **extra})
        assert answer.status_code == 200, answer.text
        return answer.json()

    assert cross(discovery=["AKBNK.IS"])["discovery"] == ["AKBNK.IS", "GARAN.IS"]
    assert cross()["discovery"] == ["GARAN.IS"]  # çapraz testin listesi ve elle çıkarılan sembol kalıcı değildir
    session = store.create_session(db, "x", ["MSFT"], "MSFT", 1, 10.0, source="kendi")
    store.add_candidate(db, session, "Y", MA, error="hata")
    assert seen_with(db, MA) == {"GARAN.IS"}  # hata veren deneme ölçmedi
    store.add_candidate(db, session, "Y", MA, result={"metrics": {}, "benchmark": {}})
    assert seen_with(db, MA) == {"GARAN.IS", "MSFT"}
    text = MA.replace('"n": 20', '"n": 20, "tip": "a#1"')
    store.add_candidate(db, store.create_session(db, "x", ["SAP.DE"], "SAP.DE", 1, 10.0), "Z", text, result={"metrics": {}})
    assert seen_with(db, text.replace("a#1", "b#2")) == {"SAP.DE"}  # yazı ayarı da değerdir, adı değil
    assert seen_with(db, MA.replace("sma", "ema")) == set()


def test_same_code_is_recognised_however_it_is_written(client, tmp_path):
    """G-2256: ayar adsız verilse de aynı fikirdir; başka bir süsleyicinin seçtiği kural ise kuralın kendisidir."""
    from vela.research import exam

    body = "\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n"
    forms = [f'@strateji({text}){body}' for text in ('"A", {"n": 20}', '"B", {"n": 35}', '"C", parametreler={"n": 20}', 'ad="D", parametreler={"n": 50}')]
    assert len({exam.idea(code) for code in forms}) == 1
    assert exam.rules(forms[0]) != exam.rules(forms[1])  # final adayının kimliğinde ayar değeri durur
    chosen = [f"@sec({name})\n{forms[0]}" for name in ("kural_bir", "kural_iki")]
    assert exam.idea(chosen[0]) != exam.idea(chosen[1])


def test_cross_test_does_not_count_symbols_of_an_earlier_portfolio_test(tmp_path):
    from vela.web import portfolio_api
    from vela.web.history_api import seen_with

    db = str(tmp_path / "sonuc.sqlite")
    sleeve = portfolio_api.Sleeve(code=MA, universe="İkili")
    for _ in range(2):
        assert portfolio_api.log_sleeves(db, ["Ortalama"], [sleeve], [["GARAN.IS", "AKBNK.IS"]], "2020-01-01", "2024-01-01") == []
    assert seen_with(db, MA.replace('"n": 20', '"n": 35')) == {"GARAN.IS", "AKBNK.IS"}
    assert seen_with(db, MA.replace("sma", "ema")) == set()
