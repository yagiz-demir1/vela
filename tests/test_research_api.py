"""G-099: Strateji araması API'si (kod aynı süreçte çalışır; ağa çıkılmaz)."""

import sqlite3
import threading
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import open_final

from vela.indicators.coverage import roll_notes
from vela.research import store
from vela.research.store import list_candidates
from vela.results.db import count_trials
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
MA = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
ALWAYS = '@strateji(ad="Hep içeride")\ndef h(f, g, p):\n    return f.close > 0, f.close < 0\n'


def source(ticker, start, end):
    """2016–2025 arası iş günleri; her sembol farklı (sembol adından tohum)."""
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


def in_process(code, frames, params=None, timeout=None, memory_mb=1024, lookahead_symbols=2):
    strategy = compile_strategy(code)
    return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
            "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
            "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    seen = {}

    def runner(code, frames, **kwargs):
        if gate is not None:
            gate.wait(10)
        seen["last_date"] = max(df.index.max() for df in frames.values())
        return in_process(code, frames)

    gate = None

    def _make(wait_for=None):
        nonlocal gate
        gate = wait_for
        app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                         research_runner=runner)
        app.seen = seen
        return TestClient(app, base_url=BASE)

    return _make


def start(client, **body):
    return client.post("/api/research/start", json={"request": "Trend stratejileri bul", "universe": "Emtia", "source": "yapay",
                                                    "codes": [MA, ALWAYS], "budget": 2, "cost_bps": 10, **body}, headers=OWN)


def wait_done(client, session_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = client.get(f"/api/research/{session_id}").json()
        if data["session"]["status"] != "calisiyor":
            return data
        time.sleep(0.05)
    raise AssertionError("Araştırma bitmedi")


def test_universes_are_watchlists(make):
    universes = {u["name"]: u["count"] for u in make().get("/api/research/universes").json()}
    assert universes["BIST30"] == 30 and universes["Emtia"] == 9


def test_research_runs_in_background_on_development_data_and_is_summarised(make, tmp_path):
    client = make()
    response = start(client)
    assert response.status_code == 200
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["status"] == "bitti" and data["session"]["universe_name"] == "Emtia"
    assert [c["name"] for c in data["candidates"]] == ["Ortalama üstü", "Hep içeride"]
    assert all(c["decision"] in {"zayıf", "aday", "geleceğe bakıyor"} for c in data["candidates"])
    assert data["period"] == {"cutoff": "2024-01-01", "start": "2016-01-01", "end": "2023-12-29", "early_missing": False,
                              "missing": roll_notes(["BZ=F", "CL=F", "NG=F", "ZC=F", "ZW=F"])}  # G-1520
    assert client.app.seen["last_date"] < pd.Timestamp("2024-01-01")  # model ve kod final verisini görmedi
    assert data["model"] == "yapay zekân" and data["session"]["source"] == "yapay"
    assert count_trials(str(tmp_path / "sonuc.sqlite"), "gelistirme", source="arastirma") == 2
    assert client.get("/api/research/sessions").json()[0]["id"] == data["session"]["id"]


def test_one_research_at_a_time_and_stop(make):
    gate = threading.Event()
    client = make(wait_for=gate)
    first = start(client, codes=[MA.replace("20", str(days)) for days in range(20, 25)]).json()["session_id"]
    assert start(client).status_code == 409
    assert client.post(f"/api/research/{first}/stop", headers=OWN).status_code == 200
    gate.set()
    assert wait_done(client, first)["session"]["status"] == "durduruldu"
    assert start(client).status_code == 200  # durunca yenisi başlar


def test_validation_and_security(make):
    client = make()
    assert start(client, universe="YOK").status_code == 400
    assert start(client, budget=0).status_code in (400, 422)
    assert start(client, budget=101).status_code in (400, 422)
    assert start(client, request="  ").status_code in (400, 422)
    other = client.post("/api/research/start", json={"request": "x", "universe": "Emtia", "budget": 2},
                        headers={"Origin": "https://kotu.example"})
    assert other.status_code == 403
    assert client.get("/api/research/99999").status_code == 404
    assert client.post("/api/research/99999/stop", headers={"Origin": "https://kotu.example"}).status_code == 403


def test_final_test_once_and_counted(make, tmp_path):
    client = make()
    session_id = start(client).json()["session_id"]
    wait_done(client, session_id)
    candidate = list_candidates(str(tmp_path / "sonuc.sqlite"), session_id)[0]["id"]
    response = open_final(client, candidate)
    assert response.status_code == 200 and response.json()["first_date"] >= "2024-01-01"
    again = open_final(client, candidate)
    assert again.status_code == 400 and "bir kez" in again.json()["detail"]
    assert count_trials(str(tmp_path / "sonuc.sqlite"), "final", source="arastirma") == 1
    summary = client.get(f"/api/research/{session_id}").json()
    assert summary["candidates"][0]["final"] is not None


# --- G-570: tek ya da birkaç hisseyi elle seçme (Yağız 12.12: "strateji fikirleri hisseler içinde yapılabilsin") ---


def test_single_stock_can_be_the_universe(make):
    client = make()
    response = start(client, universe="", symbols=["THYAO.IS"])
    assert response.status_code == 200, response.text
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["status"] == "bitti"
    assert data["session"]["universe"] == ["THYAO.IS"] and data["session"]["universe_name"] == "THYAO.IS"


def test_picked_stocks_are_deduplicated_and_named(make):
    client = make()
    response = start(client, universe="", symbols=["THYAO.IS", "AAPL", "THYAO.IS", "ASELS.IS", "MSFT"])
    assert response.status_code == 200, response.text
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["universe"] == ["THYAO.IS", "AAPL", "ASELS.IS", "MSFT"]
    assert data["session"]["universe_name"] == "THYAO.IS, AAPL, ASELS.IS +1"


def test_picked_symbols_win_over_list_name(make):
    client = make()
    response = start(client, universe="BIST30", symbols=["AAPL"])
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["universe"] == ["AAPL"]


def test_unknown_or_missing_picked_symbol_is_rejected(make):
    client = make()
    response = start(client, universe="", symbols=["THYAO.IS", "YOKBOYLE"])
    assert response.status_code == 400 and "YOKBOYLE" in response.json()["detail"]
    assert start(client, universe="", symbols=[]).status_code == 400
    assert start(client, universe="", symbols=[f"S{i}" for i in range(51)]).status_code == 422


# --- G-805: listenin endeksinin kendisinde test (Yağız 18.12: "endeks için denediğimiz ayrı bi yer olsun seçenek olsun") ---


def test_universes_name_their_index_and_say_which_lists_are_stocks(make):
    universes = {u["name"]: u for u in make().get("/api/research/universes").json()}
    assert universes["NASDAQ100"]["index"] == "^NDX" and universes["BIST30"]["index"] == "XU030.IS"
    assert universes["SP500"]["index"] == "^GSPC" and "NASDAQ" in universes["NASDAQ100"]["index_name"]
    assert universes["Emtia"]["index"] is None

    # universes say which lists are stocks
    assert universes["NASDAQ100"]["stocks"] is True and universes["SP100"]["stocks"] is True
    assert universes["Emtia"]["stocks"] is False


def test_research_on_the_index_itself_tests_only_the_index(make):
    client = make()
    response = start(client, universe="NASDAQ100", on_index=True)
    assert response.status_code == 200, response.text
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["status"] == "bitti"
    assert data["session"]["universe"] == ["^NDX"]  # al-tut da endeksin kendisi (tek sembol)
    assert data["session"]["universe_name"] == "NASDAQ100 endeksi (^NDX)"


def test_index_option_without_an_index_is_rejected(make):
    response = start(make(), universe="Emtia", on_index=True)
    assert response.status_code == 400 and "endeks" in response.json()["detail"]


# --- G-806: varlık türüne göre sabit sepet (Yağız 18.12: "endeks içine değil de hisse, endeks, emtia ve vadeliler bazlı
# test etmeli": bugünkü üyeler geçmişe taşınınca sonradan yükselen şirketler, ör. NVDA, baştan sepette olur) ---


def test_asset_types_are_fixed_baskets_without_stocks(make):
    types = {t["key"]: t for t in make().get("/api/research/asset-types").json()}
    assert list(types) == ["endeksler", "emtialar", "vadeliler"]
    indexes, commodities, futures = (types[k]["symbols"] for k in ("endeksler", "emtialar", "vadeliler"))
    assert {"^GSPC", "^NDX", "^GDAXI", "XU100.IS"} <= set(indexes)
    assert not {"^VIX", "DX-Y.NYB"} & set(indexes)  # VIX alınıp tutulamaz; dolar endeksi hisse endeksi değil
    assert not any(s.endswith("=F") for s in indexes)
    assert {"GC=F", "CL=F"} <= set(commodities)
    assert {"ES=F", "NQ=F", "GC=F", "CL=F"} <= set(futures) and all(s.endswith("=F") for s in futures)
    assert all(t["count"] == len(t["symbols"]) and t["name"] for t in types.values())


def test_research_on_an_asset_type_tests_the_whole_basket(make):
    client = make()
    response = start(client, universe="", asset_type="endeksler")
    assert response.status_code == 200, response.text
    data = wait_done(client, response.json()["session_id"])
    assert data["session"]["status"] == "bitti"
    expected = next(t for t in client.get("/api/research/asset-types").json() if t["key"] == "endeksler")
    assert data["session"]["universe"] == expected["symbols"]
    assert data["session"]["universe_name"] == f"Endeksler ({expected['count']} sembol)"


def test_unknown_asset_type_is_rejected(make):
    response = start(make(), universe="", asset_type="kripto")
    assert response.status_code == 400 and "varlık türü" in response.json()["detail"]


def test_template_source_needs_no_key_and_counts_as_sablon(tmp_path):
    """G-809: "sablon" kaynağı anahtar istemez, dil modeli çağırmaz; denemeler "sablon" kaynağıyla sayılır."""
    real = TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite",
                                 research_runner=lambda code, frames, **kw: in_process(code, frames)), base_url=BASE)
    response = start(real, source="sablon", request="")
    assert response.status_code == 200, response.text
    data = wait_done(real, response.json()["session_id"])
    assert data["session"]["status"] == "bitti" and data["session"]["source"] == "sablon"
    assert data["model"] == "indikatörlerle" and len(data["candidates"]) == 2
    assert data["session"]["usage"]["usd"] == 0
    assert count_trials(str(tmp_path / "s.sqlite"), "gelistirme", source="sablon") == 2
    assert start(real, source="baska").status_code == 422
    empty = start(real, request="")  # yapay zekâ fikirlerinde istek gerekir
    assert empty.status_code == 400 and "boş olamaz" in empty.json()["detail"]


def real_client(tmp_path):
    """Kod aynı süreçte çalışır."""
    return TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite",
                                 research_runner=lambda code, frames, **kw: in_process(code, frames)), base_url=BASE)


def test_own_code_source_tests_the_written_strategy_once(tmp_path):
    """G-828 (Yağız 19.12 "stratejimizi yapay zekâ dışında yazabilelim"): "kendi" kaynağı yazılan kodu tek aday
    olarak değerlendirir; anahtar istemez, deneme kaynağı "kendi"; istek boşsa oturum adı stratejinin adıdır."""
    real = real_client(tmp_path)
    response = start(real, source="kendi", request="", code=MA, budget=40)
    assert response.status_code == 200, response.text
    data = wait_done(real, response.json()["session_id"])
    assert data["session"]["status"] == "bitti" and data["session"]["source"] == "kendi"
    assert data["session"]["request"] == "Kendi stratejim: Ortalama üstü"
    assert [c["name"] for c in data["candidates"]] == ["Ortalama üstü"]
    assert data["candidates"][0]["code"] == MA and data["model"] == "kendi stratejin"
    assert data["session"]["usage"]["usd"] == 0
    assert count_trials(str(tmp_path / "s.sqlite"), "gelistirme", source="kendi") == 1
    candidate = data["candidates"][0]["id"]
    final = open_final(real, candidate)
    assert final.status_code == 200, final.text
    assert count_trials(str(tmp_path / "s.sqlite"), "final", source="kendi") == 1


def test_own_code_must_be_given_and_pass_the_check(tmp_path):
    real = real_client(tmp_path)
    empty = start(real, source="kendi", request="", code="  ")
    assert empty.status_code == 400 and "kod" in empty.json()["detail"].lower()
    bad = start(real, source="kendi", request="", code="import os\n" + MA)
    assert bad.status_code == 400 and "os" in bad.json()["detail"]
    broken = start(real, source="kendi", request="", code="def (:")
    assert broken.status_code == 400 and "Sözdizimi" in broken.json()["detail"]


def test_param_search_source_tests_every_combination(tmp_path):
    """G-829: "parametre" kaynağı kodun parametrelerini aralıklarla değiştirir; her kombinasyon bir aday ve bir deneme
    (kaynak "parametre"); 200'den fazla değer, bilinmeyen parametre ya da adım ≤ 0 → 400."""
    real = real_client(tmp_path)
    response = start(real, source="parametre", request="", code=MA, ranges={"n": {"start": 10, "stop": 30, "step": 10}})
    assert response.status_code == 200, response.text
    data = wait_done(real, response.json()["session_id"])
    assert data["session"]["status"] == "bitti" and data["session"]["source"] == "parametre"
    assert data["session"]["budget"] == 3 and data["session"]["request"] == "Parametre arama: Ortalama üstü (n 10…30 (+10))"
    assert sorted(c["result"]["params"]["n"] for c in data["candidates"]) == [10, 20, 30]
    assert count_trials(str(tmp_path / "s.sqlite"), "gelistirme", source="parametre") == 3
    for ranges in ({"n": {"start": 1, "stop": 300, "step": 1}}, {"m": {"start": 1, "stop": 3, "step": 1}},
                   {"n": {"start": 10, "stop": 30, "step": 0}}, {}):
        bad = start(real, source="parametre", request="", code=MA, ranges=ranges)
        assert bad.status_code == 400, (ranges, bad.text)


def test_params_endpoint_reads_the_decorator_and_search_returns_each_combination(tmp_path):
    """G-830: sekme parametreleri sunucudan okur (yorumdaki sözlük sayılmaz); arama sonucunda her adayın değerleri."""
    real = real_client(tmp_path)
    code = '# eski: parametreler={"x": 5}\n' + MA
    assert real.post("/api/research/params", json={"code": code}).json() == {"params": {"n": 20}}
    assert real.post("/api/research/params", json={"code": "def (:"}).status_code == 400
    response = start(real, source="parametre", request="", code=MA, ranges={"n": {"start": 10, "stop": 20, "step": 10}})
    data = wait_done(real, response.json()["session_id"])
    assert sorted(c["code_params"]["n"] for c in data["candidates"]) == [10, 20]


def test_param_search_answer_has_robustness_map_and_marks_few_trade_combos(tmp_path):
    """G-844: parametre aramasının cevabında sağlamlık haritası (`param_map`) ve her adayda `few_trades`."""
    real = real_client(tmp_path)
    response = start(real, source="parametre", request="", code=MA, ranges={"n": {"start": 10, "stop": 30, "step": 10}})
    data = wait_done(real, response.json()["session_id"])
    assert all(isinstance(c["few_trades"], bool) for c in data["candidates"])
    working = [c for c in data["candidates"] if c["result"] and not c["few_trades"]]
    assert data["param_map"] is not None and len(working) >= 1
    assert data["param_map"]["heatmaps"][0]["x"] == "n" and data["param_map"]["heatmaps"][0]["x_values"] == [10, 20, 30]
    best = max(working, key=lambda c: c["result"]["metrics"]["sharpe"])
    assert data["param_map"]["best"]["params"] == {"n": best["code_params"]["n"]}
    average = data["param_average"]  # G-1011
    assert average["count"] == len(working) and average["best"]["params"] == {"n": best["code_params"]["n"]}
    assert average["average"]["sharpe"] < average["best"]["sharpe"]


# --- G-906: yüksek sınırlar, süre tahmini ve süren arama ---------------------------------------------------------------

def test_param_limits_come_from_one_place_and_start_uses_them(tmp_path, monkeypatch):
    from vela.research import param_grid

    real = real_client(tmp_path)
    limits = real.get("/api/research/param-limits").json()
    assert limits == {"max_values": param_grid.MAX_VALUES, "max_combos": param_grid.MAX_COMBOS,
                      "base_seconds": param_grid.BASE_SECONDS, "symbol_seconds": param_grid.SYMBOL_SECONDS}
    monkeypatch.setattr(param_grid, "MAX_COMBOS", 2)
    assert real.get("/api/research/param-limits").json()["max_combos"] == 2
    ranges = {"n": {"start": 10, "stop": 30, "step": 10}}
    refused = start(real, source="parametre", request="", code=MA, ranges=ranges)
    assert refused.status_code == 400 and "En çok 2 kombinasyon" in refused.json()["detail"]


def test_progress_of_a_running_param_search(tmp_path):
    """Kombinasyonlar tek tek bırakılır: gösterge i / N'i ve kalan süreyi tamamlananlardan verir."""
    steps = threading.Semaphore(0)
    started = []

    def runner(code, frames, **kwargs):
        started.append(code)
        steps.acquire(timeout=10)
        return in_process(code, frames)

    client = TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite",
                                   research_runner=runner), base_url=BASE)
    session_id = start(client, source="parametre", request="", code=MA,
                       ranges={"n": {"start": 10, "stop": 50, "step": 10}}).json()["session_id"]

    def progress_at(done):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            progress = client.get("/api/research/active").json()
            if progress and progress["done"] == done:
                return progress
            time.sleep(0.02)
        raise AssertionError(f"{done} kombinasyona ulaşılmadı")

    first = progress_at(0)
    assert first["session_id"] == session_id and first["source"] == "parametre" and first["total"] == 5
    assert first["seconds_left"] is None  # ölçecek kombinasyon yok
    for _ in range(3):
        time.sleep(0.1)
        steps.release()
    running = progress_at(3)
    assert 0.1 < running["seconds_left"] < 5  # kalan 2 × son kombinasyonların süresi (≈ 0,1 sn ve hesap)
    deadline = time.monotonic() + 20
    while len(started) < 4 and time.monotonic() < deadline:  # durdurma dördüncü kombinasyon sürerken gelsin
        time.sleep(0.01)
    assert client.post(f"/api/research/{session_id}/stop", headers=OWN).json() == {"status": "durduruluyor"}
    steps.release()
    data = wait_done(client, session_id)
    assert data["session"]["status"] == "durduruldu" and len(data["candidates"]) == 4  # sonuçlar korunur
    assert client.get("/api/research/active").json() is None


def test_big_search_answer_is_light_and_the_full_candidate_is_read_alone(tmp_path, monkeypatch):
    """5.000 kombinasyonun eğrileri yüzlerce MB tutar: büyük oturumun cevabı özet, seçilen aday tek başına tam okunur."""
    from vela.research import session as research_session

    real = real_client(tmp_path)
    ranges = {"n": {"start": 10, "stop": 40, "step": 10}}
    session_id = start(real, source="parametre", request="", code=MA, ranges=ranges).json()["session_id"]
    full = wait_done(real, session_id)
    assert all("partial" not in c["result"] and c["result"]["curves"]["equity"] for c in full["candidates"])
    monkeypatch.setattr(research_session, "LIGHT_ABOVE", 3)
    light = real.get(f"/api/research/{session_id}").json()
    for small, whole in zip(light["candidates"], full["candidates"], strict=True):
        assert small["result"]["partial"] is True and "curves" not in small["result"]
        assert small["result"]["metrics"] == whole["result"]["metrics"]
        assert small["result"]["benchmark"] == whole["result"]["benchmark"]
        assert [w["beat"] for w in small["result"]["windows"]] == [w["beat"] for w in whole["result"]["windows"]]
        for key in ("chance_p", "edge", "decision", "code", "code_params", "few_trades"):
            assert small[key] == whole[key], key
        alone = real.get(f"/api/research/candidates/{small['id']}").json()
        assert alone["result"]["details"].pop("trade_list")["rows"]  # G-1820: işlem listesi yalnız burada
        assert alone["result"] == whole["result"]
    assert light["param_average"] == full["param_average"] is not None
    assert light["param_map"] == full["param_map"] and light["trials"] == full["trials"]
    assert real.get("/api/research/candidates/999").status_code == 404


def test_search_left_running_by_a_closed_app_is_shown_as_stopped(tmp_path):
    """Uygulama kapanınca arama durur; kayıtta "çalışıyor" kalan eski oturum açılışta süresiz sürüyor görünmez."""
    import sqlite3

    from vela.research import store

    real = real_client(tmp_path)
    db = str(tmp_path / "s.sqlite")
    fresh = store.create_session(db, "Parametre arama: x", ["GC=F"], "Emtia", 5, 10, source="parametre")
    assert real.get(f"/api/research/{fresh}").json()["session"]["status"] == "calisiyor"  # başka pencerede sürebilir
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_sessions SET created_at = '2026-01-01T00:00:00+00:00' WHERE id = ?", (fresh,))
    data = real.get(f"/api/research/{fresh}").json()["session"]
    assert data["status"] == "durduruldu" and "kapandığı için" in data["message"]


def test_step_suggestion_endpoint(tmp_path):
    real = real_client(tmp_path)
    answer = real.post("/api/research/param-steps", json={"ranges": {"n": {"start": 10, "stop": 1000, "step": 1}}})
    assert answer.json() == {"steps": {"n": 5}}
    bad = real.post("/api/research/param-steps", json={"ranges": {"n": {"start": 10, "stop": 1, "step": 1}}})
    assert bad.status_code == 400 and "Başlangıç" in bad.json()["detail"]


def test_symbols_are_fetched_together_and_patiently_before_the_search(tmp_path):
    """G-1032: listenin sonundaki eski üyeler Yahoo sınırında sessizce düşmesin (toplu testteki gibi)."""
    from fastapi import FastAPI
    from vela.data import yahoo_errors
    from vela.web.research_api import register_research_routes

    app, asked = FastAPI(), []
    register_research_routes(app, read_daily=lambda symbol: source(symbol, None, None), results_db=str(tmp_path / "s.sqlite"),
                             check_own_page=lambda request: None,
                             runner=in_process, prefetch=lambda symbols: asked.append((symbols, yahoo_errors.deadline())))
    client = TestClient(app, base_url=BASE)
    data = wait_done(client, start(client, budget=1).json()["session_id"])
    symbols, deadline = asked[0]
    assert symbols == data["session"]["universe"] and deadline is not None


def test_index_research_uses_the_years_before_2000_only_when_every_symbol_has_them(tmp_path):
    """G-1033: DAX tek başına eski yıllarıyla okunur (1987; G-1162: ölçüm varsayılan 1995'ten); 2000'den ölçülmüş kalıplar
    yeniden denenebilir. Sepette ortak yıl 2000."""
    from vela.research import store
    asked = []

    def early(ticker, start, end):
        asked.append((ticker, start))
        index = pd.bdate_range(start, "2025-12-31", name="date")
        close = 100 + 10 * np.sin(np.arange(len(index)) / 40) + np.arange(len(index)) / 50
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 0.0}, index=index)

    db = str(tmp_path / "s.sqlite")
    client = TestClient(create_app(source=early, store_root=tmp_path / "d", results_db=db, research_runner=in_process),
                        base_url=BASE)

    def first_day(**body):
        data = wait_done(client, start(client, budget=1, **body).json()["session_id"])
        assert data["session"]["status"] == "bitti", data["session"]["message"]
        assert data["period"]["start"] == data["candidates"][0]["result"]["first_date"]  # sayfadaki "Dönem"
        return data["candidates"][0]

    done = first_day(universe="DAX40", on_index=True, source="sablon", request="")
    assert done["result"]["warm_from"] == "1987-12-30" and ("^GDAXI", "1987-12-30") in asked
    assert done["result"]["first_date"] == "1995-01-02"
    pair = first_day(universe="", symbols=["^GDAXI", "GC=F"], source="kendi", code=ALWAYS)
    assert pair["result"]["first_date"] == "2000-01-03" and ("GC=F", "2000-01-01") in asked
    both = {"universe": "", "symbols": ["^GDAXI", "^NDX"], "source": "kendi", "code": ALWAYS}
    assert first_day(**both, start="1985-10-01")["result"]["first_date"] == "1985-10-01"
    converted = first_day(**both, assumptions={"currency": "USD"})  # kur 2000'de başlar: NASDAQ-100 tek başına kalmasın
    assert converted["result"]["first_date"] >= "2000-01-01"
    assert store.brief_candidates(db, done["session_id"])[0]["result"]["first_date"] == "1995-01-02"
    assert store.tried_codes(db, ["^GDAXI"], "sablon", None, "1988-12-29", "1995-01-01") == {done["code"]}
    assert store.tried_codes(db, ["^GDAXI"], "sablon", None, "1987-01-01", "1995-01-01") == set()  # daha eski yıllar gelseydi yeniden


def test_final_test_of_an_older_index_candidate_keeps_its_own_history(tmp_path, monkeypatch):
    """G-1033: 2000'den ölçülmüş adayın final testi de 2000'den başlayan geçmişle hesaplanır."""
    from vela.research import store
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    seen = []

    def runner(code, frames, **kwargs):
        seen.append(min(df.index[0] for df in frames.values()).year)
        return in_process(code, frames)

    def early(ticker, start, end):
        index = pd.bdate_range(start, "2025-12-31", name="date")
        close = 100 + np.arange(len(index)) / 50
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 0.0}, index=index)

    db = str(tmp_path / "s.sqlite")
    client = TestClient(create_app(source=early, store_root=tmp_path / "d", results_db=db, research_runner=runner),
                        base_url=BASE)
    for first, year in (("2000-01-03", 2000), ("1987-12-30", 1987)):
        session = store.create_session(db, "x", ["^GDAXI"], "DAX40 endeksi (^GDAXI)", 1, 0.0, assumptions={}, source="kendi")
        candidate = store.add_candidate(db, session, "Hep içeride", ALWAYS, result={"first_date": first, "metrics": {}})
        store.update_session(db, session, "bitti", "")
        assert open_final(client, candidate).status_code == 200
        assert seen[-1] == year


def test_index_opens_from_2000_when_the_early_years_cannot_be_downloaded(tmp_path):
    def source_without_early(ticker, start, end):
        if start < "2000":
            raise RuntimeError("Yahoo kapalı")
        return source(ticker, start, end)

    client = TestClient(create_app(source=source_without_early, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite"),
                        base_url=BASE)
    assert client.get("/api/candles", params={"symbol": "^GDAXI"}).status_code == 200


def test_a_fresh_file_without_the_early_years_is_downloaded_again_and_a_failure_is_shown(tmp_path, monkeypatch):
    """G-1035: eski sürümün az önce yazdığı, 2000'den başlayan DAX dosyası 6 saat "taze" sayılıp testi sessizce kısaltmaz.
    Eski yıllar alınamazsa ekranda yazar, kaynak her istekte zorlanmaz, sonra yeniden denenir."""
    from vela.data import history
    from vela.data.store import store_path, update_store
    closed, asked = [True], []

    def flaky(ticker, start, end):
        asked.append(start)
        if closed[0] and start < "2000":
            raise RuntimeError("Yahoo kapalı")
        return always_open(ticker, start, end)

    def always_open(ticker, start, end):
        index = pd.bdate_range(start, pd.Timestamp(end) - pd.Timedelta(days=1), name="date")
        close = 100 + pd.Series(index.dayofyear, index=index) / 50
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 0.0}, index=index)

    root, db = tmp_path / "d", str(tmp_path / "s.sqlite")
    tomorrow = (pd.Timestamp.today() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    assert not update_store(["^GDAXI"], "2000-01-01", tomorrow, source=flaky, root=root)["hatalar"]
    client = TestClient(create_app(source=flaky, store_root=root, results_db=db, research_runner=in_process), base_url=BASE)

    def candles():
        data = client.get("/api/candles", params={"symbol": "^GDAXI"}).json()
        return pd.Timestamp(data["candles"][0]["time"], unit="s").year, data["warning"] or ""

    def period(*symbols, **extra):
        body = {**extra, "universe": "", "symbols": symbols or ["^GDAXI"], "source": "kendi", "code": ALWAYS, "budget": 1}
        return wait_done(client, start(client, **body).json()["session_id"])["period"]

    year, warning = candles()
    assert year == 2000 and history.EARLY_MISSING in warning
    old = period()
    assert old["early_missing"] and old["start"].startswith("2000")
    assert sum(first < "2000" for first in asked) == 1
    assert not update_store(["^NDX"], "1985-10-01", tomorrow, source=always_open, root=root)["hatalar"]
    assert period("^NDX", "^GDAXI")["early_missing"]  # sepette yalnız DAX eksikken de yazar
    monkeypatch.setattr(history, "RETRY_SECONDS", 0)
    closed[0] = False
    year, warning = candles()
    assert year == 1987 and history.EARLY_MISSING not in warning
    new = period(start="1987-01-01")
    assert new["start"] == "1987-12-30" and not new["early_missing"]
    assert not period()["early_missing"]  # G-1162: varsayılan 1995'ten, uyarı yine yok
    count = len(asked)
    candles()
    assert len(asked) == count  # eksiksiz dosya yine 6 saat taze
    store_path("^GDAXI", root=root).write_bytes(b"bozuk")
    assert candles()[0] == 1987  # okunamayan dosya yeniden indirilir


def test_templates_are_tried_again_only_when_the_conditions_change(tmp_path):  # G-1404
    client = real_client(tmp_path)

    def codes(**body):
        response = start(client, universe="", symbols=["^NDX", "XU100.IS"], source="sablon", request="", **body)
        assert response.status_code == 200, response.text
        return [candidate["code"] for candidate in wait_done(client, response.json()["session_id"])["candidates"]]

    fixed = {"cash": "rate", "costs": "fixed"}
    first = codes(assumptions=fixed)
    assert len(first) == 2 and not set(first) & set(codes(assumptions=fixed))
    assert codes(assumptions=fixed, cost_bps=25) == first
    assert codes(assumptions={**fixed, "cash": "none"}) == first


# --- G-1781: bağlı yapay zekânın fikirleri; Velmast dil modeli çağırmaz ve anahtar istemez (Yağız 27.12) ---


def test_ideas_of_the_connected_ai_are_checked_before_the_search(tmp_path):
    client = real_client(tmp_path)
    broken = start(client, codes=[MA, "x = 1"])
    assert broken.status_code == 400 and broken.json()["detail"].startswith("2. strateji: ")
    assert "en az bir" in start(client, codes=[]).json()["detail"]
    assert start(client, codes=[MA] * 41).status_code == 422
    assert client.get("/api/research/sessions").json() == []
    mixed = start(client, codes=["# Mum: 1w\n" + MA, ALWAYS])
    assert mixed.status_code == 400 and "farklı mumlarla" in mixed.json()["detail"]
    data = wait_done(client, start(client, codes=[MA, ALWAYS, MA]).json()["session_id"])
    assert data["session"]["budget"] == 2 and [row["name"] for row in data["candidates"]] == ["Ortalama üstü", "Hep içeride"]
    weekly = wait_done(client, start(client, codes=["# Mum: 1w\n" + MA, "# Mum: 1w\n" + ALWAYS]).json()["session_id"])
    assert weekly["session"]["timeframe"] == "1w"


def test_one_broken_idea_does_not_stop_the_others(tmp_path):
    crash = '@strateji(ad="Çöken")\ndef c(f, g, p):\n    return f.close > g.sma(-1), f.close < 0\n'
    client = real_client(tmp_path)
    data = wait_done(client, start(client, codes=[crash, ALWAYS]).json()["session_id"])
    assert data["session"]["status"] == "bitti"
    assert [bool(row["error"]) for row in data["candidates"]] == [True, False]
    assert data["session"]["message"].startswith("Bazı fikirler çalışmadı")


def test_the_program_has_no_key_and_no_model_of_its_own(tmp_path):
    client = real_client(tmp_path)
    assert start(client, source="gemini").status_code == 422
    for path in ("/api/gemini-anahtari", "/api/research/keys"):
        assert client.get(path).status_code in (404, 422), path
    assert client.post("/api/scan/natural", json={"text": "RSI 30 altı"}, headers=OWN).status_code in (404, 405)


def test_session_is_stamped_with_data_and_app_version(tmp_path):
    """G-2123: atölyeden başlatılan oturum damgalı kaydedilir (paket yokken veri "yok")."""
    real = real_client(tmp_path)
    data = wait_done(real, start(real, source="kendi", request="", code=MA, budget=40).json()["session_id"])
    assert data["session"]["data_version"] == "yok" and data["session"]["app_version"]


def test_session_names_both_packs_when_the_pack_changes_during_the_run(tmp_path, monkeypatch):
    """G-2123: oturum kurulduktan sonra gelen paket de yazılır; değişmeyen paket ikinci kez yazılmaz."""
    from vela.data import pack_sync

    versions = {"now": "2026-12-31 aaaaaaaa"}
    monkeypatch.setattr(pack_sync, "data_version", lambda: versions["now"])
    db = tmp_path / "s.sqlite"

    def runner(code, frames, **kw):
        versions["now"] = "2027-01-04 bbbbbbbb"
        return in_process(code, frames)

    client = TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=db, research_runner=runner), base_url=BASE)
    for expected in ("2026-12-31 aaaaaaaa → 2027-01-04 bbbbbbbb", "2027-01-04 bbbbbbbb"):
        number = start(client, source="kendi", request="", code=MA, budget=40).json()["session_id"]
        wait_done(client, number)
        deadline = time.monotonic() + 10
        while client.get("/api/research/active").json() is not None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert store.get_session(str(db), number)["data_version"] == expected


def test_templates_measured_on_corrected_data_are_tried_again(tmp_path):
    """G-2124: bilinen bir düzeltmenin dokunduğu eski şablon denemesi "denenmiş" sayılmaz; dokunmadığı sayılır."""
    client, db = real_client(tmp_path), str(tmp_path / "s.sqlite")

    def codes(*symbols):
        response = start(client, universe="", symbols=list(symbols), source="sablon", request="")
        assert response.status_code == 200, response.text
        return [candidate["code"] for candidate in wait_done(client, response.json()["session_id"])["candidates"]]

    first, pair = {symbol: codes(symbol) for symbol in ("XU100.IS", "AAPL")}, codes("AAPL", "MSFT")
    with sqlite3.connect(db) as conn:  # damgadan önceki sürümün kayıtları
        conn.execute("UPDATE research_sessions SET data_version = NULL, app_version = NULL")
    assert codes("XU100.IS") == first["XU100.IS"]  # dönemi 08.02.2023'ü içeriyor
    assert not set(codes("XU100.IS")) & set(first["XU100.IS"])  # düzeltilmiş veriyle ölçülen yeniden denenmez
    assert not set(codes("AAPL")) & set(first["AAPL"])
    assert not set(codes("AAPL", "MSFT")) & set(pair)  # G-2129: dengeleme maliyeti tek başına yeni deneme açmaz


def test_currency_templates_wait_for_the_corrected_pack_before_they_are_tried_again(tmp_path, monkeypatch):
    """G-2124: kurlu paket düzelmeden yeniden ölçmek aynı yanlış veriyi ölçer; o zamana kadar deneme sayılır."""
    from vela.data import pack_sync

    versions = {"now": "2026-12-31 aaaaaaaa"}
    monkeypatch.setattr(pack_sync, "data_version", lambda: versions["now"])
    client = real_client(tmp_path)

    def codes():
        response = start(client, universe="", symbols=["EURUSD=X"], source="sablon", request="")
        assert response.status_code == 200, response.text
        return [candidate["code"] for candidate in wait_done(client, response.json()["session_id"])["candidates"]]

    first = codes()
    assert not set(codes()) & set(first)
    versions["now"] = "2027-01-04 bbbbbbbb"
    assert codes() == first
