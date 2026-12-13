"""G-742 (Yağız 13.12): hedeften geriye arama: sadece hedef seçilir, motor onu nelerin etkilediğini tarar."""

import pytest

from vela.causal import reverse, sectors, trials
from tests.test_causal_deep import _wide_panel
from tests.test_causal_sectors import _symbols

ENERJI = sectors.column("BIST/Enerji")


def test_reverse_scan_finds_the_real_cause_of_the_target_and_counts_every_candidate(tmp_path):
    """Sahte veride petrol düşünce ertesi gün enerji düşer: hedef Enerji iken petrol ilk sırada ve destekleniyor."""
    panel = _wide_panel(link=0.9)
    register = trials.Register(tmp_path / trials.FILE)
    seen = []
    result = reverse.run(panel, ENERJI, _symbols(), register, lags=[(1, 1)], chains=False, progress=seen.append)
    best = result["causes"][0]
    assert best["cause"]["column"] == "close:BZ=F" and best["verdict"] == "destekleniyor"
    # neden ile hedef aynı yöne gider: petrol ↓ → enerji ↓ ve petrol ↑ → enerji ↑ ayrı satırlar
    pairs = {(c["cause"]["direction"], c["target_direction"]) for c in result["causes"] if c["cause"]["column"] == "close:BZ=F"}
    assert pairs == {("down", "down"), ("up", "up")}
    assert best["discovery"]["p_cond"] > best["discovery"]["base_rate"] and best["confirmation"]["n"] >= 30
    assert best["q_value"] < 0.05 and best["confirmation_q"] < 0.05
    assert all(c["cause"]["column"] != ENERJI for c in result["causes"])  # hedef kendi nedeni olamaz
    # her aday (neden × neden yönü × hedef yönü × gecikme) deneme sayılır ve "hedef" ailesine girer
    # (olayı 30'dan az olan aday sayılır ama p'si olmadığı için aileyi büyütmez)
    assert result["screened"] > 20 and 15 < result["family"] == trials.family_size(register, reverse.FAMILY) <= result["screened"]
    assert trials.family_size(register) == 0  # elle yazılan zincirlerin ailesi değişmedi
    assert result["counts"]["destekleniyor"] >= 1 and result["split"] == "2018-01-01"
    assert "aday" in result["note"] and seen and seen[-1]["screened"] == result["screened"]
    supported = [c for c in result["causes"] if c["verdict"] == "destekleniyor"]
    assert len(supported) <= 4  # şansla geçen çok az: düzeltme iki dönemde de uygulanır


def test_reverse_scan_on_noise_supports_nothing(tmp_path):
    panel = _wide_panel(link=0.0)
    result = reverse.run(panel, ENERJI, _symbols(), trials.Register(tmp_path / trials.FILE), lags=[(1, 1)], chains=False)
    assert result["counts"].get("destekleniyor", 0) == 0 and result["screened"] > 20


def test_reverse_scan_with_chains_adds_paths_that_end_at_the_target(tmp_path):
    panel = _wide_panel(link=0.9)
    register = trials.Register(tmp_path / trials.FILE)
    result = reverse.run(panel, ENERJI, _symbols(), register, lags=[(1, 1)], chains=True, keep=1)
    best = result["causes"][0]
    assert "chains" in best
    for item in best["chains"]:
        assert item["spec"]["cause"]["column"] == "close:BZ=F" and item["spec"]["steps"][-1]["column"] == ENERJI
    assert all(row["family"] == reverse.FAMILY for row in register.all())


def test_reverse_scan_rejects_bad_targets_and_can_be_limited_to_sectors(tmp_path):
    panel = _wide_panel(link=0.9)
    register = trials.Register(tmp_path / trials.FILE)
    for bad in ("close:YOK", "olay:fed"):
        with pytest.raises(ValueError):
            reverse.run(panel, bad, _symbols(), register)
    only = reverse.run(panel, "close:BZ=F", _symbols(), register, lags=[(1, 1)], chains=False, sectors_only=True)
    assert only["screened"] > 0 and all(c["cause"]["column"].startswith(sectors.PREFIX) for c in only["causes"])
