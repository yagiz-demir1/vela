"""G-370: derin arama altyapısı: büyük hareket sonucu, geniş aday havuzu, ayrı şans düzeltmesi ailesi."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import chain, propose, search, sectors, step, trials
from tests.test_causal_sectors import _panel, _symbols
from tests.test_causal_trials import SPEC
from tests.test_causal_trials import _panel as _abc_panel


def _wide_panel(**kwargs):
    panel = sectors.add_sector_series(_panel(**kwargs), _symbols())
    rng = np.random.default_rng(5)
    panel["issizlik:TR"] = np.repeat(rng.normal(10, 1, len(panel) // 21 + 1), 21)[:len(panel)]  # ayda bir değişir
    panel["faiz:TRY"] = np.repeat(rng.normal(20, 2, len(panel) // 30 + 1), 30)[:len(panel)]
    panel["olay:fed"] = 0.0
    return panel


# --- büyük hareket sonucu ---

def test_tail_outcome_marks_about_the_tail_share_and_only_in_its_direction():
    panel = _abc_panel(n=3000)
    down = step.outcome(panel, "close:V", lag=(1, 3), direction="down", tail=0.1)
    plain = step.outcome(panel, "close:V", lag=(1, 3), direction="down")
    assert 0.07 < down.mean() < 0.13  # kendi geçmişinin en uç %10'u
    assert ((down == 1) <= (plain == 1)).all()  # büyük düşüş her zaman düşüştür
    assert down.iloc[:252].isna().all()  # eşik için bir yıllık geçmiş yoksa karar yok


def test_tail_threshold_uses_only_moves_finished_by_the_event_day():
    panel = _abc_panel(n=1500)
    lag = (1, 3)
    before = step.outcome(panel, "close:V", lag=lag, direction="up", tail=0.1)
    changed = panel.copy()
    cut = 1000
    changed.iloc[cut:, changed.columns.get_loc("close:V")] *= np.linspace(1, 3, len(panel) - cut)
    after = step.outcome(changed, "close:V", lag=lag, direction="up", tail=0.1)
    # D gününün sonucu en geç D+3 kapanışını okur: cut−3'ten önceki günler değişmez
    pd.testing.assert_series_equal(before.iloc[:cut - lag[1]], after.iloc[:cut - lag[1]])


def test_tail_outcome_on_rarely_changing_series_needs_a_real_move():
    panel = _wide_panel()
    out = step.outcome(panel, "issizlik:TR", lag=(1, 1), direction="up", tail=0.1)
    assert out.mean() < 0.06  # değişmeyen gün (fark 0) büyük hareket sayılmaz


def test_chain_step_carries_tail_and_normalize_keeps_it():
    panel = _abc_panel(n=6000, link=1.0)
    spec = {"cause": SPEC["cause"], "steps": [dict(SPEC["steps"][0], tail=0.1), SPEC["steps"][1]]}
    result = chain.run_chain(panel, spec)
    assert result["steps"][0]["tail"] == 0.1 and result["steps"][1]["tail"] is None
    assert result["steps"][0]["base_rate"] < 0.15 < chain.run_chain(panel, SPEC)["steps"][0]["base_rate"]
    kept = propose.normalize({"mechanism": "-", **spec})["spec"]
    assert kept["steps"][0]["tail"] == 0.1 and "tail" not in kept["steps"][1]
    with pytest.raises(ValueError):
        propose.normalize({"mechanism": "-", "cause": spec["cause"],
                           "steps": [dict(SPEC["steps"][0], tail=0.9), SPEC["steps"][1]]})


# --- aday havuzu ---

def test_pool_has_sectors_indexes_commodities_and_external_series_but_no_stocks_or_calendar():
    panel = _wide_panel()
    items = search.pool(panel, _symbols(), lags=[(1, 1), (1, 5)], tails=(None, 0.1))
    columns = {c["column"] for c in items}
    assert {"close:XU100.IS", "close:BZ=F", "issizlik:TR", "faiz:TRY", sectors.column("BIST/Enerji")} <= columns
    assert not any(c.startswith("olay:") for c in columns) and "close:A1.IS" not in columns
    assert len(items) == len(columns) * 2 * 2 * 2  # yön × gecikme × (her hareket, büyük hareket)
    assert "issizlik:TR" in propose._names(propose.allowed_columns(panel, _symbols()))


def test_search_with_pool_finds_the_link_and_keep_bounds_the_work(tmp_path):
    panel = _wide_panel(link=1.0, seed=2)
    register = trials.Register(tmp_path / "d.jsonl")
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    items = search.pool(panel, _symbols(), lags=[(1, 1)])
    res = search.search(panel, cause, _symbols(), register=register, depth=4, beam=3, keep=2, candidates=items,
                        family="derin", source="derin")
    assert len(res["chains"]) == 2  # her seviyede en iyi 2 yol kalır: 3⁴ = 81 zincir değil
    assert all(len(c["spec"]["steps"]) == 4 for c in res["chains"])
    assert any(c["spec"]["steps"][0]["column"] == sectors.column("BIST/Enerji") for c in res["chains"])
    assert res["screened"] <= len(items) * (1 + 2 * 3)  # 1 + keep × (derinlik − 1) genişletme
    rows = register.all()
    assert all(r["family"] == "derin" and r["source"] == "derin" for r in rows)
    # kayıt küçük kalır: p > 0,2 olanlar tek tek yazılmaz ama ailede sayılır
    head = rows[0]
    assert all(p <= trials.KEPT_P for p in head["screened_p"]) and head["screened_more"] > 0
    assert trials.family_size(register, "derin") == len(head["screened_p"]) + head["screened_more"] + 2


def _two_link_panel(branch=False):
    """Gerçek zincir: petrol ↓ → Enerji ↓ → Kimya ↓ (birer gün arayla). Nedenle ilgisiz, çok güçlü genel bağ:
    Banka ↓ → BIST 100 ↓. `branch`: Enerji ↓ → Banka ↓ bağı da var;
    yol iki kola ayrılır, biri Kimya'da biter, öteki Banka üzerinden BIST 100'e sürer."""
    panel = _panel(n=5500, link=1.0, seed=2)
    rng = np.random.default_rng(9)

    def follow(source: str, targets: list[str], strength: float):
        lead = panel[f"close:{source}"].ffill().pct_change().fillna(0).to_numpy()
        for symbol in targets:
            r = rng.normal(0, 0.004, len(panel))
            r[1:] += strength * lead[:-1]
            panel[f"close:{symbol}"] = 100 * np.cumprod(1 + r)

    follow("B1.IS", ["D1.DE", "D2.DE", "D3.DE"], 0.6)
    if branch:
        follow("B1.IS", ["A1.IS", "A2.IS", "A3.IS"], 0.6)
    follow("A1.IS", ["XU100.IS"], 1.5)
    return sectors.add_sector_series(panel, _symbols())


def test_conditional_search_follows_the_cause_and_stops_when_the_path_runs_out_of_events(tmp_path):
    panel = _two_link_panel()
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    items = search.pool(panel, _symbols(), lags=[(1, 1)])
    res = search.search(panel, cause, _symbols(), register=trials.Register(tmp_path / "d.jsonl"), depth=5, beam=2,
                        keep=3, candidates=items, family="derin", source="derin", conditional=True)
    assert res["chains"] and len(res["chains"]) <= 3
    best = res["chains"][0]
    assert [(s["column"], s["direction"]) for s in best["spec"]["steps"][:2]] == [
        (sectors.column("BIST/Enerji"), "down"), (sectors.column("XETRA/Kimya"), "down")]
    assert best["verdict"] == "destekleniyor"
    for item in res["chains"]:
        steps = item["spec"]["steps"]
        assert 2 <= len(steps) < 5  # ~370 olay her adımda azalır: 5 adıma veri yetmez, yol erken biter
        assert len({s["column"] for s in steps}) == len(steps)
        assert item["discovery"]["direct"]["survivors"][-2] >= step.MIN_SAMPLE  # son adım yeterli olayla ölçüldü
        # araya şansla girmiş halka (Banka) bütün yol anlamlı çıksa da desteklenmez: adımlar tek tek sınanır
        if sectors.column("BIST/Banka") in {s["column"] for s in steps}:
            assert item["verdict"] != "destekleniyor"
            assert item["discovery"]["direct"]["p_analytic"] < 1e-6  # bütün yol tek başına "çok anlamlı" görünüyordu


def test_short_path_and_its_extensions_are_both_finalists_without_duplicates(tmp_path):
    """Kısa yol uzatmalarıyla birlikte finalist kalır ve iki kez yazılmaz. (Kod incelemesi: `keep` bir yolun bütün
    uzatmalarını kesince yol kayboluyordu; o durum bu test verisinde oluşmuyor, düzeltme sadece çift kaydı sınar.)"""
    panel = _two_link_panel(branch=True)
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    items = search.pool(panel, _symbols(), lags=[(1, 1)])

    def chains(keep):
        res = search.search(panel, cause, _symbols(), register=trials.Register(tmp_path / f"{keep}.jsonl"), depth=5,
                            beam=2, keep=keep, candidates=items, family="derin", source="derin", conditional=True)
        return [[s["column"] for s in c["spec"]["steps"]] for c in res["chains"]]

    wide = chains(6)
    true_chain = [sectors.column("BIST/Enerji"), sectors.column("XETRA/Kimya")]
    assert true_chain in wide and any(len(c) > 2 for c in wide)  # hem kısa yol hem uzatmaları finalist
    assert len(wide) == len({tuple(c) for c in wide})  # aynı yol iki kez değil


def test_rare_path_uses_the_exact_binomial_not_the_normal_approximation():
    # 100 olayda 1 isabet, taban binde bir: normal yaklaşımı p ≈ 0,004 derdi; gerçek olasılık ≈ 0,1
    assert 0.15 < step.binomial_p(1, 100, 0.001) < 0.25
    assert step.binomial_p(0, 100, 0.001) == 1.0 and step.binomial_p(5, 100, 0.001) < 1e-6
    assert step.binomial_p(50, 100, 0.5) == 1.0
    n = 4000
    out = pd.Series(np.zeros(n)); out.iloc[np.arange(0, n, 1000) + 7] = 1.0  # taban 0,001
    ev = pd.Series(np.zeros(n)); ev.iloc[np.arange(6, n, 40)] = 1.0  # 100 olay, biri isabet
    ev.iloc[7] = 1.0; ev.iloc[6] = 0.0
    result = step.stats(ev, out, permutations=0)
    assert result["hits"] == 1 and result["p_analytic"] > 0.05


# --- ayrı aile ---

def test_deep_family_does_not_touch_the_main_family_and_the_other_way(tmp_path):
    register = trials.Register(tmp_path / "d.jsonl")
    register.add({"source": "hipotez", "spec": SPEC, "p_discovery": 0.01, "verdict": "destekleniyor"})
    register.add({"source": "derin", "family": "derin", "screened_p": [0.3 + i * 0.0001 for i in range(5000)]})
    register.add({"source": "derin", "family": "derin", "spec": SPEC, "p_discovery": 1e-9, "p_confirmation_fdr": 0.001,
                  "verdict": "destekleniyor"})
    assert trials.family_size(register) == 1 and trials.family_size(register, "derin") == 5001
    table = {row["id"]: row for row in trials.fdr_table(register)}
    assert table[1]["passed"] and table[1]["family"] == 1 and table[1]["verdict_now"] == "destekleniyor"
    assert table[3]["family"] == 5001 and table[3]["family_name"] == "derin" and table[3]["passed"]


def test_deep_chain_needs_the_holdout_correction_across_all_deep_finalists(tmp_path):
    panel = _abc_panel(n=6000, link=0.6, link_after=0.4, seed=1)
    alone = trials.evaluate(panel, SPEC, trials.Register(tmp_path / "a.jsonl"), source="derin", family="derin")
    assert alone["verdict"] == "destekleniyor" and alone["holdout"]["family"] == 1
    p_conf = alone["holdout"]["p_value"]
    assert 1e-6 < p_conf < 0.05  # sınırda bir doğrulama: tek başına geçer
    crowded = trials.Register(tmp_path / "b.jsonl")
    for i in range(int(0.05 / p_conf) + 30):  # önceki derin aramaların doğrulamada tutmayan finalistleri
        crowded.add({"source": "derin", "family": "derin", "spec": SPEC, "p_discovery": 1e-12,
                     "p_confirmation_fdr": 0.5 + i * 1e-4, "verdict": "desteklenmiyor"})
    again = trials.evaluate(panel, SPEC, crowded, source="derin", family="derin")
    assert again["fdr"]["passed"] and not again["holdout"]["passed"]
    assert again["verdict"] == "desteklenmiyor" and "finalist" in again["reason"]
    # aynı kalabalık ana ailede olsaydı derin zinciri etkilemezdi
    main = trials.Register(tmp_path / "c.jsonl")
    for i in range(200):
        main.add({"source": "hipotez", "spec": SPEC, "p_discovery": 0.5, "p_confirmation_fdr": 0.5})
    assert trials.evaluate(panel, SPEC, main, source="derin", family="derin")["verdict"] == "destekleniyor"


def test_fdr_table_downgrades_a_deep_chain_when_later_finalists_crowd_the_holdout(tmp_path):
    register = trials.Register(tmp_path / "d.jsonl")
    register.add({"source": "derin", "family": "derin", "spec": SPEC, "p_discovery": 1e-9, "p_confirmation_fdr": 0.01,
                  "verdict": "destekleniyor"})
    assert trials.fdr_table(register)[0]["verdict_now"] == "destekleniyor"
    for i in range(20):
        register.add({"source": "derin", "family": "derin", "spec": SPEC, "p_discovery": 1e-9,
                      "p_confirmation_fdr": 0.6 + i * 0.01, "verdict": "desteklenmiyor"})
    assert trials.fdr_table(register)[0]["verdict_now"] == "desteklenmiyor"
