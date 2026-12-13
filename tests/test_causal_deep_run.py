"""G-372: derin arama: üç geçiş (her hareket, büyük hareket, nadir neden), ilerleme, oynaklık / yön etiketi."""

import numpy as np
import pandas as pd

from vela.causal import deep, sectors, trials
from tests.test_causal_deep import _two_link_panel
from tests.test_causal_sectors import _symbols

CAUSE = {"column": "close:BZ=F", "direction": "down"}
ENERJI, KIMYA = sectors.column("BIST/Enerji"), sectors.column("XETRA/Kimya")


def test_deep_run_makes_three_passes_reports_progress_and_counts(tmp_path):
    panel = _two_link_panel()
    register = trials.Register(tmp_path / "d.jsonl")
    seen = []
    result = deep.run(panel, CAUSE, _symbols(), register, lags=[(1, 1)],
                      progress=lambda state: seen.append((state["pass"], state["screened"])))
    assert [p["name"] for p in result["passes"]] == ["her hareket", "büyük hareket", "nadir neden"]
    assert [p["quantile"] for p in result["passes"]] == [0.1, 0.1, 0.05]
    assert result["screened"] == sum(p["screened"] for p in result["passes"]) > 0
    assert sum(result["counts"].values()) == len(result["chains"]) and result["chains"]
    best = result["chains"][0]
    assert best["verdict"] == "destekleniyor"  # desteklenenler başta
    assert [s["column"] for s in best["spec"]["steps"][:2]] == [ENERJI, KIMYA]
    keys = [str(c["spec"]) for c in result["chains"]]
    assert len(keys) == len(set(keys))
    # ilerleme: geçiş numarası ve taranan aday sayısı hiç azalmaz, sonu toplamla aynı
    assert seen and seen == sorted(seen) and seen[-1] == (3, result["screened"])
    assert {p for p, _ in seen} == {1, 2, 3}
    rows = register.all()
    assert all(r["family"] == "derin" and r["source"] == "derin" for r in rows)
    assert trials.family_size(register) == 0  # elle yazılan zincirlerin ailesi değişmedi
    assert "aday" in result["note"] and result["seconds"] >= 0
    for item in result["chains"]:  # her zincirde özet sayılar ve adım etiketleri
        assert set(item["extreme"]) >= {"p_discovery", "base_discovery", "p_confirmation", "base_confirmation", "ratio"}
        assert len(item["tail_kinds"]) == len(item["spec"]["steps"])


def _shock_panel(directional: bool):
    """X sert düşünce ertesi gün Y'de büyük hareket: `directional` ise hep aşağı, değilse yarı yarıya iki yöne."""
    rng = np.random.default_rng(4)
    n = 5000
    days = pd.bdate_range("2001-01-01", periods=n)
    x = rng.normal(0, 0.01, n)
    y = rng.normal(0, 0.01, n)
    z = rng.normal(0, 0.01, n)
    shock = np.flatnonzero(x < np.quantile(x, 0.1))
    shock = shock[shock < n - 2]
    sign = -1.0 if directional else rng.choice([-1.0, 1.0], len(shock))
    y[shock + 1] += sign * 0.03
    z[shock + 1] -= 0.004  # ilk adım: X düşünce Z de düşer (her iki tabloda aynı)
    return pd.DataFrame({"close:X": 100 * np.cumprod(1 + x), "close:Y": 100 * np.cumprod(1 + y),
                         "close:Z": 100 * np.cumprod(1 + z)}, index=days)


SHOCK = {"cause": {"column": "close:X", "direction": "down", "quantile": 0.1},
         "steps": [{"column": "close:Z", "direction": "down", "lag": [1, 1]},
                   {"column": "close:Y", "direction": "down", "lag": [1, 1], "tail": 0.1}]}


def test_tail_step_is_labelled_volatility_when_the_opposite_big_move_rises_as_much():
    spec = {"cause": SHOCK["cause"], "steps": [dict(SHOCK["steps"][1]), dict(SHOCK["steps"][0], lag=[1, 2])]}
    assert deep.tail_kinds(_shock_panel(directional=True), spec) == ["yön", None]
    assert deep.tail_kinds(_shock_panel(directional=False), spec) == ["oynaklık", None]
    quiet = _shock_panel(directional=True).iloc[:310]  # bir yıllık eşikten sonra çok az olay
    assert deep.tail_kinds(quiet, spec) == ["yetersiz", None]


def test_deep_run_keeps_one_split_even_if_the_setting_changes_mid_run(tmp_path, monkeypatch):
    """Kod incelemesi (#420): derin arama sürerken ayrım değişirse geçişler farklı dönemlerle ölçülmez (aynı ailede
    düzeltilen finalistler karşılaştırılabilir kalır)."""
    monkeypatch.delenv("VELA_NEDENSELLIK_AYRIM", raising=False)
    trials.save_split("2018-01-01", tmp_path, today="2026-12-13")
    register = trials.Register(tmp_path / trials.FILE)

    def change(state):
        if state["pass"] == 2:
            trials.save_split("2012-01-02", tmp_path, today="2026-12-13")

    result = deep.run(_two_link_panel(), CAUSE, _symbols(), register, lags=[(1, 1)], progress=change)
    assert result["chains"]
    assert {row["split"] for row in register.all() if row.get("spec")} == {"2018-01-01"}
