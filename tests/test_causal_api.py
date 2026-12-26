"""G-146: Nedensellik sekmesinin API'si ve tablonun bu bilgisayarda kurulması. Ağa çıkılmaz."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import forward, sectors, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

ROWS = [("BZ=F", "NYMEX", "", "emtia"), ("USDTRY=X", "FX", "", "doviz"), ("XU100.IS", "BIST", "", "endeks"),
        ("B1.IS", "BIST", "Enerji", "hisse"), ("B2.IS", "BIST", "Enerji", "hisse"), ("B3.IS", "BIST", "Enerji", "hisse"),
        ("A1.IS", "BIST", "Banka", "hisse"), ("A2.IS", "BIST", "Banka", "hisse"), ("A3.IS", "BIST", "Banka", "hisse"),
        ("YOK.IS", "BIST", "Banka", "hisse")]
SYMBOLS = pd.DataFrame(ROWS, columns=["symbol", "exchange", "sector", "asset_class"]).assign(name=lambda f: f["symbol"])
DAYS = pd.bdate_range("2001-01-01", periods=6000)


def _prices():
    rng = np.random.default_rng(0)
    n = len(DAYS)
    oil = rng.normal(0, 0.02, n)
    out = {"BZ=F": oil}
    for symbol, *_ in ROWS:
        if symbol in ("BZ=F", "YOK.IS"):
            continue
        r = rng.normal(0, 0.012, n)
        if symbol.startswith("B"):
            r[2:] += 0.012 * np.sign(oil[:-2])  # petrol düşer, enerji iki gün sonra düşer (ertesi gün tepkidir: G-1597)
        out[symbol] = r
    return {s: pd.DataFrame({"close": 100 * np.cumprod(1 + r)}, index=DAYS) for s, r in out.items()}


PRICES = _prices()


def read_daily(symbol):
    if symbol not in PRICES:
        raise ConnectionError("indirilemedi")
    return PRICES[symbol]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    prefetched = []
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=prefetched.extend, root=tmp_path)
    asked = []

    def ask_factory():
        def ask(prompt):
            asked.append(prompt)
            chain = {"mechanism": "Petrol düşünce enerji düşer, bankalar etkilenir",
                     "cause": {"column": "close:BZ=F", "direction": "down"},
                     "steps": [{"column": sectors.column("BIST/Enerji"), "direction": "down", "lag": [1, 1]},
                               {"column": sectors.column("BIST/Banka"), "direction": "up", "lag": [1, 2]}]}
            return "```json\n" + json.dumps([chain]) + "\n```"
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    return client, work, prefetched, asked


SPEC = {"cause": {"column": "close:BZ=F", "direction": "down"},
        "steps": [{"column": "close:B1.IS", "direction": "down", "lag": [2, 2]},  # listede yok: borsası bilinmez, saat kaymaz
                  {"column": "close:USDTRY=X", "direction": "up", "lag": [1, 1]}]}


def test_requires_table_then_builds_it(setup):
    client, work, prefetched, _ = setup
    assert client.get("/api/causal/status").json()["ready"] is False
    response = client.post("/api/causal/chain", json={"spec": SPEC})
    assert response.status_code == 409 and "Veriyi hazırla" in response.json()["detail"]
    meta = work.build()
    assert set(prefetched) == set(SYMBOLS["symbol"])  # bütün semboller önce indirilir
    assert meta["failed"] == ["YOK.IS"] and meta["sectors"] == 2  # okunamayan atlanır; ≥3 üyeli sektörler
    status = client.get("/api/causal/status").json()
    assert status["ready"] and status["last_date"] == DAYS[-1].strftime("%Y-%m-%d") and not status["building"]
    panel = work.load()
    assert sectors.column("BIST/Enerji") in panel.columns and "close:B1.IS" in panel.columns


def test_table_built_by_an_older_version_is_reported_as_outdated(setup):
    """G-746: tablo program güncellenince kendiliğinden değişmez; eski sürümle kurulmuş tabloyu durum söyler."""
    client, work, _, _ = setup
    assert client.get("/api/causal/status").json()["outdated"] is False  # tablo yok: eski değil, yok
    work.build()
    assert client.get("/api/causal/status").json()["outdated"] is False
    meta_file = work.root / workspace.META_FILE
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    assert meta.pop("schema") == workspace.SCHEMA
    meta_file.write_text(json.dumps(meta), encoding="utf-8")  # sürüm numarası yazmayan eski program
    assert client.get("/api/causal/status").json()["outdated"] is True
    meta_file.unlink()  # bilgi dosyası yok: en eski sürüm sayılır
    assert client.get("/api/causal/status").json()["outdated"] is True
    work.build()
    assert client.get("/api/causal/status").json()["outdated"] is False


def test_columns_are_sector_level_by_default(setup):
    client, work, _, _ = setup
    work.build()
    names = {c["column"] for g in client.get("/api/causal/columns").json()["groups"] for c in g["columns"]}
    assert sectors.column("BIST/Enerji") in names and "close:BZ=F" in names and "close:B1.IS" not in names
    with_stocks = client.get("/api/causal/columns?stocks=true").json()
    assert "close:B1.IS" in {c["column"] for g in with_stocks["groups"] for c in g["columns"]}


def test_user_chain_may_use_stocks_and_is_recorded(setup):
    client, work, _, _ = setup
    work.build()
    result = client.post("/api/causal/chain", json={"spec": SPEC, "label": "deneme"}).json()
    assert result["source"] == "hipotez" and result["verdict"] in {"destekleniyor", "desteklenmiyor", "ters", "belirsiz"}
    assert result["discovery"]["steps"][0]["lift"] > 0.1  # petrol → enerji hissesi bağı görünür
    rows = client.get("/api/causal/trials").json()["rows"]
    assert rows[0]["label"] == "deneme" and rows[0]["source"] == "hipotez"
    bad = client.post("/api/causal/chain", json={"spec": {**SPEC, "steps": SPEC["steps"][:1]}})
    assert bad.status_code == 400 and "adım" in bad.json()["detail"]


def test_search_propose_forward_sharp_and_relation(setup):
    client, work, _, asked = setup
    work.build()
    found = client.post("/api/causal/search", json={"cause": {"column": "close:BZ=F", "direction": "down"},
                                                    "depth": 2, "beam": 1}).json()
    assert found["screened"] > 0 and found["chains"]
    assert all(s["column"].startswith(sectors.PREFIX) for c in found["chains"] for s in c["spec"]["steps"])
    proposed = client.post("/api/causal/propose", json={"request": "Petrol bankaları nasıl etkiler?"}).json()
    assert len(asked) == 1 and "close:B1.IS" not in asked[0]
    assert len(proposed["chains"]) == 1 and proposed["chains"][0]["contaminated"] is True
    assert all("Hüküm" in item["summary"] for item in proposed["chains"])  # G-154: öneri sonucu da özet taşır
    fwd = client.get("/api/causal/forward").json()["rows"]
    assert len(fwd) == 1 and fwd[0]["status"] == "bekliyor"  # başlangıç gelecekte: henüz olay yok
    moves = client.post("/api/causal/sharp", json={"column": sectors.column("BIST/Enerji"),
                                                   "since": "2020-01-01"}).json()
    assert moves["moves"] and moves["moves"][0]["date"] >= moves["moves"][-1]["date"]  # en yeni üstte
    assert all(m["social_media"] == "veri yok" for m in moves["moves"])
    relation = client.post("/api/causal/relation", json={"spec": SPEC, "split": "2012-01-01"}).json()
    assert relation["status"] == "değişmedi"
    status = client.get("/api/causal/status").json()
    assert status["trials"] > 2 and status["forward"] == 1


def test_post_from_another_site_is_rejected(setup):
    client, work, _, _ = setup
    response = client.post("/api/causal/build", headers={"origin": "http://evil.example"})
    assert response.status_code == 403


def test_search_rejects_stock_cause_and_bad_dates(setup):
    client, work, _, _ = setup
    work.build()
    stock = client.post("/api/causal/search", json={"cause": {"column": "close:B1.IS", "direction": "down"}})
    assert stock.status_code == 400 and "hisse" in stock.json()["detail"]
    bad = client.post("/api/causal/sharp", json={"column": "close:XU100.IS", "since": "2020-13-01"})
    assert bad.status_code == 400


def test_second_build_does_not_start_while_first_runs(tmp_path):
    import threading
    gate = threading.Event()

    def slow_prefetch(names):
        gate.wait(5)

    work = workspace.Workspace(symbols=lambda: SYMBOLS, read_daily=read_daily, prefetch=slow_prefetch, root=tmp_path)
    assert work.start() is True
    assert work.status()["building"] is True  # hemen işaretlenir
    assert work.start() is False
    with pytest.raises(RuntimeError):
        work.build()
    gate.set()
    for _ in range(200):
        if not work.status()["building"]:
            break
        threading.Event().wait(0.05)
    assert work.status()["ready"] and work.status()["error"] is None


def test_question_translates_to_a_chain_with_the_named_stock_and_strong_model(tmp_path, monkeypatch):
    """G-153: soru → tek zincir tarifi (deneme sayılmaz); `strong` güçlü (ücretli) istemciyi ister."""
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda names: None, root=tmp_path)
    calls = []

    def ask_factory(strong=False):
        def ask(prompt):
            calls.append((strong, prompt))
            chain = {"mechanism": "Petrol düşünce enerji hissesi düşer",
                     "cause": {"column": "close:BZ=F", "direction": "down"},
                     "steps": [{"column": "close:USDTRY=X", "direction": "up", "lag": [1, 1]},
                               {"column": "close:B1.IS", "direction": "down", "lag": [1, 2]}]}
            return "```json\n" + json.dumps([chain]) + "\n```"
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    work.build()
    result = client.post("/api/causal/question", json={"question": "Petrol düşerse B1 ne olur?"}).json()
    assert result["spec"]["steps"][1]["column"] == "close:B1.IS" and result["mechanism"].startswith("Petrol")
    assert calls[0][0] is False and "close:B1.IS" in calls[0][1] and "close:B2.IS" not in calls[0][1]
    assert client.get("/api/causal/status").json()["trials"] == 0  # çeviri deneme değildir
    client.post("/api/causal/question", json={"question": "Petrol düşerse B1?", "strong": True})
    assert calls[-1][0] is True
    client.post("/api/causal/propose", json={"request": "Petrol sektörleri?", "strong": True})
    assert calls[-1][0] is True
    bad = client.post("/api/causal/question", json={"question": "ab"})
    assert bad.status_code == 422
    other = client.post("/api/causal/question", json={"question": "Petrol düşerse B1?"},
                        headers={"origin": "http://evil.example"})
    assert other.status_code == 403


def test_chain_result_has_summary_and_explain_checks_numbers(tmp_path, monkeypatch):
    """G-154: zincir sonucu kısa özet taşır; açıklama sayı denetiminden geçmezse gösterilmez ve deneme sayılmaz."""
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda names: None, root=tmp_path)
    answers = {"text": ""}
    calls = []

    def ask_factory(strong=False):
        def ask(prompt):
            calls.append((strong, prompt))
            return answers["text"]
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    work.build()
    result = client.post("/api/causal/chain", json={"spec": SPEC}).json()
    assert "2000–2017" in result["summary"] and "Hüküm" in result["summary"]
    assert str(result["discovery"]["direct"]["n"]) in result["summary"]
    trials_before = client.get("/api/causal/status").json()["trials"]

    answers["text"] = "Petrol sert düştüğünde zincir her zamankinden sık gerçekleşti."
    good = client.post("/api/causal/explain", json={"result": result}).json()
    assert good["text"].startswith("Petrol") and good["rejected"] is None and calls[-1][0] is False
    assert "SADE DİLLE" in calls[-1][1]
    answers["text"] = "Bu zincir %73 ihtimalle tutar."
    bad = client.post("/api/causal/explain", json={"result": result, "strong": True}).json()
    assert bad["text"] is None and "%73" in bad["rejected"] and calls[-1][0] is True
    assert client.get("/api/causal/status").json()["trials"] == trials_before  # açıklama deneme değildir
    assert client.post("/api/causal/explain", json={"result": {"spec": {}}}).status_code == 400


def test_loop_rounds_respect_daily_limit_and_paid_fallback_default_off(tmp_path, monkeypatch):
    """G-155: döngü turu; günlük sınır dolunca 429 ve model çağrılmaz; ücretli geçiş varsayılan kapalı; hisse seçimi."""
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    monkeypatch.setenv("VELA_DONGU_LIMIT", "2")
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda names: None, root=tmp_path)
    calls = []
    chains = iter([
        [{"column": sectors.column("BIST/Enerji"), "direction": "down", "lag": [1, 1]},
         {"column": sectors.column("BIST/Banka"), "direction": "up", "lag": [1, 2]}],
        [{"column": "close:USDTRY=X", "direction": "up", "lag": [1, 1]},
         {"column": sectors.column("BIST/Banka"), "direction": "down", "lag": [1, 3]}],
    ])

    def ask_factory(**options):
        def ask(prompt):
            calls.append((options, prompt))
            chain = {"mechanism": "Sahte döngü mekanizması", "cause": {"column": "close:BZ=F", "direction": "down"},
                     "steps": next(chains)}
            return "```json\n" + json.dumps([chain]) + "\n```"
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    work.build()
    assert client.get("/api/causal/loop").json() == {"used": 0, "limit": 2, "left": 2}
    first = client.post("/api/causal/loop", json={"request": "Petrol sektörleri?"}).json()
    assert first["round"] == 1 and first["budget"]["left"] == 1 and len(first["chains"]) == 1
    assert "Hüküm" in first["chains"][0]["summary"]
    assert calls[0][0] == {"paid_fallback": False} and "close:B1.IS" not in calls[0][1]
    second = client.post("/api/causal/loop", json={"request": "Petrol sektörleri?", "stocks": True,
                                                   "paid_fallback": True}).json()
    assert second["round"] == 2 and calls[1][0] == {} and "close:B1.IS" in calls[1][1]
    third = client.post("/api/causal/loop", json={"request": "Petrol sektörleri?"})
    assert third.status_code == 429 and "sınır" in third.json()["detail"] and len(calls) == 2
    assert client.get("/api/causal/status").json()["forward"] == 2
    paid = client.post("/api/causal/loop", json={"request": "Petrol?", "strong": True})
    assert paid.status_code == 400 and "ücretli" in paid.json()["detail"]  # güçlü model döngüde açık onay ister


def test_contrary_moves_endpoint(setup):
    """G-156: ters giden vakalar; model istenmezse çağrılmaz, istenirse sadece başlık seçer."""
    client, work, _, asked = setup
    work.build()
    result = client.post("/api/causal/contrary", json={"spec": SPEC}).json()
    assert result["n_cases"] == result["n_held"] + result["n_contrary"] and result["verdict"] in ("belirgin", "fark yok", "yetersiz")
    assert result["cases"] and result["cases"][0]["date"] >= result["cases"][-1]["date"] and not asked
    bad = client.post("/api/causal/contrary", json={"spec": {**SPEC, "steps": SPEC["steps"][:1]}})
    assert bad.status_code == 400
    other = client.post("/api/causal/contrary", json={"spec": SPEC}, headers={"origin": "http://evil.example"})
    assert other.status_code == 403


def test_refresh_news_uses_archive_and_shows_note(tmp_path, monkeypatch):
    """G-167: "Başlıkları güncelle" gizli arşivi + KAP'ı okur; şirket bildirimi o şirketin sert gününde aday olur."""
    from vela.data import news, news_sync

    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda s: None, root=tmp_path)
    work.build()
    panel = work.load()
    returns = panel["close:B1.IS"].pct_change()
    day = returns.loc["2020-01-01":].abs().idxmax()  # B1'in sert günlerinden biri
    stamp = f"{day:%Y-%m-%d}T08:00:00Z"
    archive = [{"id": news.row_id("kap", "https://www.kap.org.tr/tr/Bildirim/5"), "source": "kap",
                "title": "B1 Özel Durum: yeni sözleşme", "url": "https://www.kap.org.tr/tr/Bildirim/5",
                "published_utc": stamp, "first_seen_utc": stamp}]
    text = ",".join(news.COLUMNS) + "\n" + "\n".join(",".join(r[c] for c in news.COLUMNS) for r in archive) + "\n"
    calls = []

    def refresh(path):
        calls.append(path)
        return news_sync.refresh(path, fetch=lambda url: (_ for _ in ()).throw(OSError("ağ yok")),
                                 get=lambda url, secret: text, secret="t", now="2026-12-11T03:00:00Z")

    monkeypatch.setattr(news_sync, "COMPANY_SOURCES", ())  # KAP/NSM'ye gerçek istek atılmaz
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, news_refresh=refresh)
    client = TestClient(app, base_url="http://127.0.0.1")
    result = client.post("/api/causal/sharp", json={"column": "close:B1.IS", "since": "2020-01-01",
                                                    "refresh_news": True}).json()
    assert len(calls) == 1
    assert "gizli arşivden 1" in result["news_info"]
    assert "Okunamayan" in result["warning"]  # RSS düştü: ayrı uyarı
    move = next(m for m in result["moves"] if m["date"] == f"{day:%Y-%m-%d}")
    assert any("B1 Özel Durum" in h["title"] for h in move["headlines"])
    quiet = client.post("/api/causal/sharp", json={"column": "close:B1.IS"}).json()
    assert len(calls) == 1 and quiet["news_info"] is None


def test_scorecard_counts_sources_with_and_without_table(setup):
    """G-172: karne tablo yokken de döner; Gemini önerisi ve elle zincir kendi kaynağında sayılır."""
    client, work, _, _ = setup
    empty = client.get("/api/causal/scorecard").json()
    assert [row["source"] for row in empty["rows"]] == ["gemini", "arama", "hipotez"]
    assert all(row["trials"] == 0 for row in empty["rows"]) and "en az 20" in empty["comparison"]["text"]
    work.build()
    client.post("/api/causal/chain", json={"spec": SPEC})
    client.post("/api/causal/propose", json={"request": "petrol", "count": 1})
    rows = {row["source"]: row for row in client.get("/api/causal/scorecard").json()["rows"]}
    assert rows["hipotez"]["trials"] == 1 and rows["gemini"]["trials"] == 1
    assert sum(rows["gemini"]["forward"].values()) == 1


def test_confound_endpoint_defaults_gemini_candidates_and_no_trial(tmp_path, monkeypatch):
    """G-173: ortak neden kontrolü iki dönemde ölçülür, deneme kaydına girmez; Gemini adayı listeden olmalı."""
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda s: None, root=tmp_path)
    prompts = []

    def ask_factory(**_):
        def ask(prompt, schema=None):
            prompts.append(prompt)
            return json.dumps([{"column": "close:XU100.IS", "reason": "piyasa geneli"},
                               {"column": "close:YOK", "reason": "uydurma"}])
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    work.build()
    plain = client.post("/api/causal/confound", json={"spec": SPEC}).json()
    assert plain["discovery"]["verdict"] == "aday yok" and prompts == []  # tabloda varsayılan aday yok
    body = client.post("/api/causal/confound", json={"spec": SPEC, "mechanism": "petrol", "gemini": True}).json()
    assert [p["column"] for p in body["proposed"]] == ["close:XU100.IS"] and len(body["rejected"]) == 1
    part = body["discovery"]
    assert set(body) >= {"discovery", "confirmation"}
    assert part["original"]["n"] >= 30 and part["original"]["lift"] > 0  # petrol → enerji zinciri anlamlı
    assert [row["column"] for row in part["confounders"]] == ["close:XU100.IS"]
    assert part["confounders"][0]["reason"] == "Gemini: piyasa geneli"
    assert part["verdict"] in ("ilişki sürüyor", "ortak neden olabilir", "belirsiz", "yetersiz")
    assert "petrol" in prompts[0]
    assert client.get("/api/causal/trials").json()["family"] == 0  # deneme değil


def test_chain_card_and_adding_own_chain_to_forward_test(setup):  # G-205
    client, work, _, _ = setup
    work.build()
    trial = client.post("/api/causal/chain", json={"spec": SPEC, "label": "benim"}).json()
    assert client.get("/api/causal/chain-card").json()["rows"] == []
    added = client.post("/api/causal/forward", json={"trial_id": trial["id"]})
    assert added.status_code == 200 and added.json()["source"] == "hipotez" and added.json()["trial_id"] == trial["id"]
    assert added.json()["start"] == forward.start_after()  # ertesi iş günü
    assert client.get("/api/causal/trials").json()["tracked"] == [trial["id"]]
    again = client.post("/api/causal/forward", json={"trial_id": trial["id"]})
    assert again.status_code == 409
    assert client.post("/api/causal/forward", json={"trial_id": 999}).status_code == 404
    card = client.get("/api/causal/chain-card").json()
    row = card["rows"][0]
    assert row["label"] == "benim" and row["past"] == trial["verdict"] and row["result"] == "erken"
    assert card["summary"]["tracked"] == 1 and card["summary"]["decided"] == 0
    other = client.post("/api/causal/forward", json={"trial_id": trial["id"]}, headers={"origin": "http://evil.example"})
    assert other.status_code == 403


def test_auto_endpoint_picks_the_chain_and_gemini_only_narrows_candidates(tmp_path, monkeypatch):
    """G-371: sade zincir. Neden (+ hedef) verilir; taranan adaylar "derin" ailesine girer, ana aile değişmez."""
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=read_daily, prefetch=lambda s: None, root=tmp_path)
    prompts = []
    energy = sectors.column("BIST/Enerji")

    def ask_factory(**_):
        def ask(prompt, schema=None):
            prompts.append(prompt)
            return json.dumps([{"column": energy, "reason": "petrol enerji gelirini belirler"},
                               {"column": "close:USDTRY=X", "reason": "enerji ithalatı kuru etkiler"},
                               {"column": "close:B1.IS", "reason": "hisse önerilemez"}])
        return ask

    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=ask_factory)
    client = TestClient(app, base_url="http://127.0.0.1")
    work.build()
    cause = {"column": "close:BZ=F", "direction": "down"}
    plain = client.post("/api/causal/auto", json={"cause": cause}).json()
    assert plain["screened"] > 0 and plain["suggested"] == [] and prompts == []
    assert "Öngörü gücü nedensellik değildir" in plain["note"]
    assert client.get("/api/causal/status").json()["trials"] == 0  # ana aile (elle zincirler) etkilenmedi
    body = client.post("/api/causal/auto", json={"cause": cause, "gemini": True, "target": "close:XU100.IS"}).json()
    assert [(s["column"], s["label"]) for s in body["suggested"]] == [(energy, "BIST/Enerji"), ("close:USDTRY=X", "USDTRY=X")]
    assert len(body["rejected"]) == 1 and body["screened"] < plain["screened"] and body["target"] == "close:XU100.IS"
    assert "2 seri önerdi" in body["note"] and "close:B1.IS" not in prompts[0] and "close:XU100.IS" in prompts[0]
    for item in body["chains"]:  # hedefe ulaşan zincir varsa hedefte biter ve özeti vardır
        assert item["spec"]["steps"][-1]["column"] == "close:XU100.IS" and "summary" in item
    assert client.post("/api/causal/auto", json={"cause": cause, "target": "close:BZ=F"}).status_code == 400
    assert client.post("/api/causal/auto", json={"cause": cause, "target": "olay:yok"}).status_code == 400


def test_deep_search_runs_in_the_background_one_at_a_time(setup, monkeypatch):
    """G-372: POST işi başlatır, GET ilerlemeyi ve sonucu verir; iş sürerken ikinci istek 409."""
    import threading
    import time

    from vela.causal import deep

    client, work, _, _ = setup
    cause = {"column": "close:BZ=F", "direction": "down"}
    assert client.post("/api/causal/deep", json={"cause": cause}).status_code == 409  # tablo yok
    work.build()
    assert client.get("/api/causal/deep").json()["running"] is False
    assert client.post("/api/causal/deep", json={"cause": {"column": "close:YOK"}}).status_code == 400

    gate, real = threading.Event(), deep.run

    def slow(*args, progress=None, **kwargs):
        progress({"pass": 1, "passes": 3, "name": "her hareket", "screened": 7})
        gate.wait(10)
        return real(*args, progress=progress, lags=[(1, 1)], **kwargs)

    monkeypatch.setattr(deep, "run", slow)
    assert client.post("/api/causal/deep", json={"cause": cause}).json() == {"started": True}
    busy = client.get("/api/causal/deep").json()
    assert busy["running"] is True and busy["result"] is None
    second = client.post("/api/causal/deep", json={"cause": cause})
    assert second.status_code == 409 and "zaten sürüyor" in second.json()["detail"]
    gate.set()
    for _ in range(300):
        state = client.get("/api/causal/deep").json()
        if not state["running"]:
            break
        time.sleep(0.1)
    assert state["error"] is None and state["progress"]["pass"] == 3
    result = state["result"]
    assert len(result["passes"]) == 3 and result["screened"] > 0 and state["tracked"] == []
    assert sum(result["counts"].values()) == len(result["chains"])
    assert client.get("/api/causal/status").json()["trials"] == 0  # ana aile değişmedi
    if result["chains"]:  # bulunan zincir kayıttan ileri teste eklenebilir
        added = client.post("/api/causal/forward", json={"trial_id": result["chains"][0]["id"]})
        assert added.status_code == 200
        assert client.get("/api/causal/deep").json()["tracked"] == [result["chains"][0]["id"]]



def test_split_setting_is_saved_and_used_by_chain_tests(setup):
    """G-740: bulma/doğrulama ayrımı ayardır; kaydedilen tarih sonraki testlerde kullanılır ve kayda yazılır."""
    client, work, _, _ = setup
    work.build()
    settings = client.get("/api/causal/settings").json()
    assert settings["split"] == settings["default"] == "2018-01-01"  # testlerde ortam değişkeni (conftest)
    assert settings["min"] == "2005-01-01" and settings["max"] < settings["today"]
    saved = client.put("/api/causal/settings", json={"split": "2015-01-01"}).json()
    assert saved["split"] == "2015-01-01"
    result = client.post("/api/causal/chain", json={"spec": SPEC}).json()
    assert result["split"] == "2015-01-01" and result["confirmation"]["period"][0] == "2015-01-01"
    assert client.get("/api/causal/trials").json()["rows"][0]["split"] == "2015-01-01"
    assert client.put("/api/causal/settings", json={"split": "1999-01-01"}).status_code == 400
    assert client.put("/api/causal/settings", json={"split": None}).json()["split"] == "2018-01-01"
    other_site = client.put("/api/causal/settings", json={"split": "2015-01-01"}, headers={"origin": "http://evil.example"})
    assert other_site.status_code == 403


def test_both_directions_run_as_two_searches_and_both_count_as_trials(setup, monkeypatch):
    """G-741 (Yağız 13.12): "ikisi de" yönü artışı ve düşüşü tek istekte arar; sonuç yön yön döner, iki yönün taranan
    adayları da şans düzeltmesine girer. Takvim olayında yön yoktur: tek arama."""
    import time

    from vela.causal import deep, trials

    client, work, _, _ = setup
    work.build()
    both = {"column": "close:BZ=F", "direction": "both"}
    found = client.post("/api/causal/search", json={"cause": both, "depth": 2, "beam": 1}).json()
    assert [way["cause"]["direction"] for way in found["ways"]] == ["up", "down"]
    one = client.post("/api/causal/search", json={"cause": {**both, "direction": "up"}, "depth": 2, "beam": 1}).json()
    assert found["ways"][0]["screened"] == one["screened"] and found["screened"] == 2 * one["screened"]
    rows = trials.Register(workspace.folder() / trials.FILE).all()
    assert sorted(r["cause"]["direction"] for r in rows if "screened_p" in r) == ["down", "up", "up"]

    auto = client.post("/api/causal/auto", json={"cause": both}).json()
    assert [way["cause"]["direction"] for way in auto["ways"]] == ["up", "down"]
    assert auto["screened"] == sum(way["screened"] for way in auto["ways"])
    from vela.web import causal_api
    assert causal_api._ways({"column": "olay:tcmb_faiz", "direction": "both"}) == [
        {"column": "olay:tcmb_faiz", "direction": "up"}]  # takvim olayında yön yok: tek arama
    # iki yön bitince hükümler ortak aileyle yenilenir: iki yönün zincirleri aynı aile büyüklüğünü gösterir
    sizes = {item["fdr"]["family"] for way in found["ways"] for item in way["chains"]}
    assert len(sizes) <= 1

    calls = []
    def fake(panel, cause, *a, progress=None, **k):
        calls.append(cause["direction"])
        if len(calls) == 4:
            raise RuntimeError("ikinci yön düştü")
        return {"cause": cause, "chains": [], "screened": 3, "passes": [], "counts": {}, "seconds": 0.0, "note": "",
                "family": 0}

    monkeypatch.setattr(deep, "run", fake)
    assert client.post("/api/causal/deep", json={"cause": both}).json() == {"started": True}
    for _ in range(100):
        state = client.get("/api/causal/deep").json()
        if not state["running"]:
            break
        time.sleep(0.05)
    assert calls == ["up", "down"] and [w["cause"]["direction"] for w in state["result"]["ways"]] == ["up", "down"]
    assert client.post("/api/causal/deep", json={"cause": both}).json() == {"started": True}  # ikinci yön hata verir
    for _ in range(100):
        state = client.get("/api/causal/deep").json()
        if not state["running"]:
            break
        time.sleep(0.05)
    assert state["error"] is None and state["result"]["ways"][0]["screened"] == 3  # biten yön kaybolmaz
    assert state["result"]["ways"][1]["error"] == "ikinci yön düştü"
    assert client.post("/api/causal/search", json={"cause": {**both, "direction": "yan"}}).status_code == 400


def test_target_only_search_scans_what_affects_the_target(setup):
    """G-742 (Yağız 13.12): neden verilmez, sadece hedef: sektör araması hedefi etkileyen sektörleri, derin arama
    bütün serileri tarar (arka planda) ve desteklenen nedenler için hedefe giden zincirleri de arar."""
    import time

    client, work, _, _ = setup
    work.build()
    energy = sectors.column("BIST/Enerji")
    found = client.post("/api/causal/search", json={"target": "close:BZ=F"}).json()
    assert found["target"] == "close:BZ=F" and found["screened"] > 0
    assert all(c["cause"]["column"].startswith(sectors.PREFIX) for c in found["causes"])
    assert client.post("/api/causal/search", json={}).status_code == 400
    assert client.post("/api/causal/deep", json={"target": "olay:tcmb_faiz"}).status_code == 400
    both = {"cause": {"column": "close:BZ=F", "direction": "down"}, "target": energy}  # hedef sessizce yok sayılmaz
    assert client.post("/api/causal/search", json=both).status_code == 400
    assert client.post("/api/causal/deep", json=both).status_code == 400
    assert client.post("/api/causal/deep", json={"target": energy}).json() == {"started": True}
    for _ in range(600):
        state = client.get("/api/causal/deep").json()
        if not state["running"]:
            break
        time.sleep(0.1)
    result = state["result"]
    assert state["error"] is None and result["target"] == energy
    best = result["causes"][0]
    assert best["cause"]["column"] == "close:BZ=F" and best["verdict"] == "destekleniyor" and "chains" in best
    assert client.get("/api/causal/status").json()["trials"] == 0  # ana aile değişmedi


def test_table_takes_news_event_types_from_the_downloaded_event_library(setup):
    """G-782: indirilmiş olay kütüphanesinin Wikipedia olayları tabloya `haber:<tür>` olarak girer ve olay
    listesinde neden olur; paket yoksa tablo bu türler olmadan kurulur."""
    from vela.causal import event_pack, events, wiki_log
    from vela.data import pack_sync

    client, work, _, _ = setup
    work.build()
    assert not any(c.startswith("haber:") for c in work.load().columns)  # paket yok
    days = DAYS[100:5000:100]  # 49 olay günü
    items = pd.DataFrame([dict.fromkeys(wiki_log.COLUMNS, "") | {"date": d.strftime("%Y-%m-%d"), "type": "siyaset:secim",
                                                                 "region": "avrupa", "important": "0"} for d in days])
    library = event_pack.build(pd.DataFrame({"close:X": 1.0}, index=DAYS), None, items)
    event_pack.write(pack_sync.default_dir(), library)
    work.build()
    panel = work.load()
    assert panel["haber:siyaset:secim"].sum() == len(days)
    types = {row["type"]: row for row in client.get("/api/causal/events").json()["types"]}
    assert types["siyaset:secim"]["n"] == len(days) and types["siyaset:secim"]["enough"]
    assert events.proxy_note("siyaset:secim") == events.NEWS_NOTE


def test_headline_events_stay_out_and_days_after_the_wikipedia_record_are_blank(setup):
    """G-1380: haber başlığı olayları tabloya girmez (13.12.2026'dan sonra olay günü tanımı değişmesin). Wikipedia
    kaydının son gününden sonrası 0 değil boştur; kaç gün olduğu tablo bilgisinde yazar (G-804)."""
    from vela.causal import event_pack, headline_log, wiki_log
    from vela.data import pack_sync

    client, work, _, _ = setup
    days = DAYS[100:5000:100]
    items = pd.DataFrame([dict.fromkeys(wiki_log.COLUMNS, "") | {"date": d.strftime("%Y-%m-%d"), "type": "siyaset:secim",
                                                                 "region": "avrupa", "important": "0"} for d in days])
    news = pd.DataFrame([dict.fromkeys(headline_log.COLUMNS, "") | {
        "date": f"{d:%Y-%m-%d}", "seen_utc": f"{d:%Y-%m-%d}T09:00:00Z", "type": kind, "title": f"{kind} {d}"}
        for d in DAYS[101:104] for kind in ("siyaset:secim", "afet:siber")])
    library = event_pack.build(pd.DataFrame({"close:X": 1.0}, index=DAYS), news, items)
    assert (library["source"] == event_pack.NEWS).sum() == 6  # kütüphanede ayrı kaynak olarak durur
    event_pack.write(pack_sync.default_dir(), library)
    meta = work.build()
    table = work.load()
    column = table["haber:siyaset:secim"]
    assert column[DAYS[100]] == 1.0 and (column[DAYS[101]:DAYS[104]] == 0.0).all() and "haber:afet:siber" not in table
    last = days[-1]
    after = table.index[table.index > last]
    assert len(after) and column[last] == 1.0 and column[after].isna().all()
    assert not column[:last].isna().any()
    assert meta["news_gap_days"] == len(after) == client.get("/api/causal/status").json()["news_gap_days"]
