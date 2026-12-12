"""G-423: hisse görünümü. Bir hedefi etkileyen her şey tek listede: doğrudan olay etkileri + kayıttaki zincirler."""

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import events, stock_view, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

DAYS = pd.bdate_range("2012-01-02", periods=3600)
TARGET = "close:XYZ"


def _panel(seed=0, hike_effect=0.0, oil_effect=0.0, hike_shock=0.0, hike_later=0.0):
    """Hedef: faiz artırımı gününde `hike_effect`, petrolün sert düşüş gününde `oil_effect` kadar ek getiri.
    `hike_shock` (G-471): faiz artırımı gününde rastgele yönde bu kadar ek hareket (yön yok, büyüklük var).
    `hike_later` (G-472): artırımdan 2, 3 ve 4 gün sonra rastgele yönde bu kadar ek hareket (sonraki günlerin oynaklığı)."""
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    ret = rng.normal(0.0003, 0.012, n)
    hike_days = np.sort(rng.choice(np.arange(300, n - 60), size=60, replace=False))
    few_days = np.sort(rng.choice(np.arange(300, n - 60), size=10, replace=False))
    oil = rng.normal(0, 0.02, n)
    panel = pd.DataFrame({"close:BZ=F": 80 * np.cumprod(1 + oil)}, index=DAYS)
    rate, euro = np.full(n, 10.0), np.full(n, 2.0)
    for day in hike_days:
        rate[day:] += 0.5
    for day in few_days:
        euro[day:] += 0.25
    panel["faiz:TRY"], panel["faiz:EUR"] = rate, euro
    inflation = np.full(n, 20.0)
    for k, day in enumerate(range(250, n, 21)):  # ayda bir yayın, yönü rastgele
        inflation[day:] = 20.0 + rng.normal(0, 1) + k * 0.01
    panel["enflasyon:tufe_tr"] = inflation
    ret[hike_days] += hike_effect
    ret[hike_days] += hike_shock * np.random.default_rng(seed + 1000).choice([-1.0, 1.0], size=len(hike_days))
    for offset in (2, 3, 4):
        ret[hike_days + offset] += hike_later * np.random.default_rng(seed + 2000 + offset).choice(
            [-1.0, 1.0], size=len(hike_days))
    sharp = events.library(panel)
    drops = DAYS.get_indexer(sharp[sharp["type"] == "sert_dusus:BZ=F"]["date"])
    ret[drops] += oil_effect
    panel[TARGET] = 100 * np.cumprod(1 + ret)
    return panel


def _view(panel, tmp_path, **kwargs):
    register = trials.Register(tmp_path / trials.FILE)
    return stock_view.view(panel, events.library(panel), TARGET, register, **kwargs), register


def test_strong_direct_effect_is_listed_first_with_one_correction_for_all_rows(tmp_path):
    panel = _panel(hike_effect=0.03)
    result, _ = _view(panel, tmp_path)
    first = result["direct"][0]
    assert first["type"] == "faiz_artis:TRY" and first["verdict"] == "yukari" and first["relation"] == "doğrudan"
    assert first["best"]["days"] == 1 and first["best"]["p_up"] > first["best"]["base_rate"] + 0.2
    rows = [w for entry in result["direct"] for w in entry["windows"]]
    rows += [w for entry in result["direct"] for w in entry["magnitude"]]  # G-471: büyüklük pencereleri de ailede
    assert result["tests"] == len(rows) == 6 * len(result["direct"])  # her tür × üç pencere × (yön, büyüklük) tek ailede
    later = [w for entry in result["direct"] for key in ("windows", "magnitude") for w in entry["after"][key]]
    assert result["tests_after"] == len(later) and all(w["q_value"] >= w["p_raw"] - 1e-12 for w in later)  # G-472: ayrı aile
    assert all(w["q_value"] >= w["p_raw"] - 1e-12 for w in rows)
    others = [entry for entry in result["direct"] if entry["type"] != "faiz_artis:TRY"]
    assert others and all(entry["verdict"] == "fark yok" for entry in others)
    assert {"enflasyon_yukari:tufe_tr", "sert_dusus:BZ=F"} <= {entry["type"] for entry in result["direct"]}


def test_lasts_tells_one_day_reaction_from_a_lasting_effect(tmp_path):
    result, _ = _view(_panel(hike_effect=0.03), tmp_path)
    first = result["direct"][0]
    significant = [w["days"] for w in first["windows"] if w["verdict"] == "yukari"]
    assert first["lasts"] == max(significant) >= 1
    assert all(entry["lasts"] == 0 for entry in result["direct"] if entry["verdict"] == "fark yok")


def test_rare_types_are_listed_as_insufficient_and_not_tested(tmp_path):
    result, _ = _view(_panel(), tmp_path)
    rare = {row["type"]: row for row in result["insufficient"]}
    assert rare["faiz_artis:EUR"]["events"] == 10
    assert "faiz_artis:EUR" not in {entry["type"] for entry in result["direct"]}


def test_target_is_not_its_own_cause(tmp_path):
    panel = _panel()
    register = trials.Register(tmp_path / trials.FILE)
    result = stock_view.view(panel, events.library(panel), "close:BZ=F", register)
    listed = {entry["type"] for entry in result["direct"]} | {row["type"] for row in result["insufficient"]}
    assert not any(kind.endswith(":BZ=F") for kind in listed)


def test_no_effect_rarely_lists_anything(tmp_path):
    alarms = 0
    for seed in range(20):
        result, _ = _view(_panel(seed=seed), tmp_path / str(seed))
        alarms += any(part["verdict"] != "fark yok" or part["size"]["verdict"] != "fark yok"
                      for entry in result["direct"] for part in (entry, entry["after"]))
    assert alarms <= 2  # yanlış alarm ≤ %10 (bütün satırlar: yön, büyüklük, tepki ve sonraki günler, birlikte düzeltilir)


def test_event_that_moves_the_target_in_either_direction_is_listed_by_size(tmp_path):
    """G-471: yönü değiştirmeyen ama büyük hareket getiren olay "büyük hareket" hükmüyle listenin başına gelir."""
    result, register = _view(_panel(hike_shock=0.04), tmp_path)
    first = result["direct"][0]
    assert first["type"] == "faiz_artis:TRY" and first["verdict"] == "fark yok" and first["lasts"] == 0
    size = first["size"]
    assert size["verdict"] == "buyuk" and size["best"]["days"] == 1 and size["lasts"] >= 1
    assert size["best"]["rate"] > size["best"]["base_rate"] + 0.3 and size["best"]["q_value"] < 0.05
    assert result["found"] == 1 and result["found_size"] == 1
    others = [entry for entry in result["direct"][1:]]
    assert others and all(entry["size"]["verdict"] == "fark yok" and entry["size"]["lasts"] == 0 for entry in others)
    assert result["suggested_causes"] == []  # zincir nedeni sadece yön etkisi belirgin piyasa sürücüsünden önerilir
    logged = [row for row in register.all() if row.get("family") == stock_view.FAMILY][0]
    assert len(logged["screened_p"]) + logged["screened_more"] == result["tests"] + result["tests_after"]


def test_event_followed_by_volatile_days_is_listed_under_the_following_days(tmp_path):
    """G-472: olay gününden sonra süren oynaklık "sonraki günler" ölçüsünde görünür; olay günü şoku görünmez."""
    result, register = _view(_panel(hike_later=0.04), tmp_path)
    entry = next(e for e in result["direct"] if e["type"] == "faiz_artis:TRY")
    after = entry["after"]
    # şoklar D+2, D+3 ve D+4'te: en güçlü pencere D+1 → D+2, fark beş günlük pencerede de sürer
    assert after["size"]["verdict"] == "buyuk" and after["size"]["best"]["days"] == 1 and after["size"]["lasts"] >= 5
    assert after["size"]["best"]["rate"] > after["size"]["best"]["base_rate"] + 0.2
    assert after["verdict"] == "fark yok" and after["lasts"] == 0 and after["best"]["days"] in (1, 5, 20)
    assert result["found_after"] == 1 and result["found"] == 1 and "ertesi gün" in result["after_note"]
    logged = [row for row in register.all() if row.get("family") == stock_view.FAMILY][0]
    assert len(logged["screened_p"]) + logged["screened_more"] == result["tests"] + result["tests_after"]
    shock, _ = _view(_panel(hike_shock=0.05), tmp_path / "s")  # sadece olay günü oynar: sonrası sıradan
    entry = next(e for e in shock["direct"] if e["type"] == "faiz_artis:TRY")
    assert entry["size"]["verdict"] == "buyuk" and entry["after"]["size"]["verdict"] == "fark yok"
    assert shock["found_after"] == 0


def test_significant_market_driver_is_suggested_as_chain_cause(tmp_path):
    result, _ = _view(_panel(oil_effect=-0.03), tmp_path)
    oil = next(entry for entry in result["direct"] if entry["type"] == "sert_dusus:BZ=F")
    assert oil["verdict"] == "asagi"
    assert {"column": "close:BZ=F", "direction": "down", "title": "Brent petrol: sert düşüş"} in result["suggested_causes"]
    assert not any(c["column"].startswith("faiz") for c in result["suggested_causes"])  # sadece fiyat serisi nedenler


def test_known_chains_ending_at_the_target_are_listed_with_current_verdict(tmp_path):
    panel = _panel()
    register = trials.Register(tmp_path / trials.FILE)
    to_target = {"cause": {"column": "close:BZ=F", "direction": "down"},
                 "steps": [{"column": "faiz:TRY", "direction": "up", "lag": [1, 5]},
                           {"column": TARGET, "direction": "down", "lag": [1, 5]}]}
    elsewhere = {"cause": {"column": TARGET, "direction": "down"},
                 "steps": [{"column": "faiz:TRY", "direction": "up", "lag": [1, 5]},
                           {"column": "close:BZ=F", "direction": "down", "lag": [1, 5]}]}
    register.add({"spec": to_target, "source": "hipotez", "label": "petrol zinciri", "p_discovery": 0.5,
                  "verdict": "belirsiz"})
    register.add({"spec": elsewhere, "source": "hipotez", "label": "başka", "p_discovery": 0.5, "verdict": "belirsiz"})
    result = stock_view.view(panel, events.library(panel), TARGET, register)
    assert [(c["label"], c["verdict"], c["relation"]) for c in result["chains"]] == [("petrol zinciri", "belirsiz", "zincir")]
    assert result["chains"][0]["path"] == ["close:BZ=F", "faiz:TRY", TARGET]


def test_view_is_logged_once_per_day_without_touching_the_main_family(tmp_path):
    panel = _panel(hike_effect=0.03)
    result, register = _view(panel, tmp_path)
    logged = [row for row in register.all() if row.get("family") == stock_view.FAMILY]
    assert len(logged) == 1 and logged[0]["label"] == TARGET and logged[0]["as_of"] == result["as_of"]
    assert len(logged[0]["screened_p"]) + logged[0]["screened_more"] == result["tests"] + result["tests_after"]  # tepki + sonraki günler (G-472)
    assert trials.family_size(register) == 0 and trials.family_size(register, stock_view.FAMILY) == result["tests"] + result["tests_after"]
    stock_view.view(panel, events.library(panel), TARGET, register)
    assert len([row for row in register.all() if row.get("family") == stock_view.FAMILY]) == 1  # aynı gün yeniden yazılmaz
    assert trials.fdr_table(register) == []  # görünüm satırı zincir tablosunda görünmez


def test_unknown_target_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="Hedef"):
        stock_view.view(_panel(), events.library(_panel()), "close:YOK", trials.Register(tmp_path / trials.FILE))


def test_api_stock_view(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    symbols = pd.DataFrame({"symbol": ["XYZ", "BZ=F"], "exchange": ["BIST", "ICE"], "sector": ["Banka", ""],
                            "asset_class": ["hisse", "emtia"], "name": ["Örnek Şirket", "Brent"]})
    work = workspace.Workspace(symbols=symbols, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda: (lambda prompt: ""))
    client = TestClient(app, base_url="http://127.0.0.1")
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    body = client.post("/api/causal/stock-view", json={"target": TARGET}).json()
    assert body["direct"][0]["type"] == "faiz_artis:TRY" and "Örnek Şirket" in body["label"]
    assert client.post("/api/causal/stock-view", json={"target": "close:YOK"}).status_code == 400
