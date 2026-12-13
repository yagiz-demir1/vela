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


def test_verdict_needs_the_shift_test_and_skips_undersampled_confirmation():
    """`trials.verdict` ile aynı dil: analitik p tek başına yetmez (kümelenme); örneği yetmeyen doğrulama "belirsiz"."""
    found = {"n": 200, "lift": 0.1, "p_value": 0.001, "p_shift": 0.001}
    later = {"n": 60, "lift": 0.1, "p_value": 0.01, "p_shift": 0.01}
    assert reverse._verdict(True, found, later, True)[0] == "destekleniyor"
    assert reverse._verdict(True, {**found, "p_shift": 0.4}, later, True) == (
        "desteklenmiyor", "bulma döneminde kaydırma testi şans sınırının içinde (kümelenme)")
    assert reverse._verdict(True, found, {**later, "p_shift": 0.4}, True)[0] == "desteklenmiyor"
    assert reverse._verdict(True, found, {**later, "n": 12}, False)[0] == "belirsiz"
    assert reverse._verdict(True, found, {**later, "p_shift": float("nan")}, True)[0] == "belirsiz"
    assert reverse._verdict(False, found, None, False)[0] == "desteklenmiyor"


def test_undersampled_finalists_do_not_harden_the_confirmation_correction(tmp_path, monkeypatch):
    """Doğrulama dönemi kısayken (ayrım geç) örneği yetmeyen finalistler düzeltmeye girmez: q değerleri boş kalır."""
    monkeypatch.setenv("VELA_NEDENSELLIK_AYRIM", str(_wide_panel(link=0.9).index[-150].date()))
    panel = _wide_panel(link=0.9)
    result = reverse.run(panel, ENERJI, _symbols(), trials.Register(tmp_path / trials.FILE), lags=[(1, 1)], chains=False)
    finalists = [c for c in result["causes"] if c["confirmation"] is not None]
    assert finalists and all(c["confirmation"]["n"] < 30 for c in finalists)
    assert all(c["verdict"] == "belirsiz" and c["confirmation_q"] is None for c in finalists)


def test_chain_search_error_keeps_the_scan_table(tmp_path, monkeypatch):
    """Tarama kayda girdikten sonra bir nedenin zincir araması düşerse tablo yine döner (hata o satıra yazılır)."""
    def broken(*args, **kwargs):
        raise RuntimeError("bozuk")

    monkeypatch.setattr(reverse.search, "search", broken)
    result = reverse.run(_wide_panel(link=0.9), ENERJI, _symbols(), trials.Register(tmp_path / trials.FILE),
                         lags=[(1, 1)], chains=True, keep=1)
    best = result["causes"][0]
    assert best["verdict"] == "destekleniyor" and best["chains"] == [] and "bozuk" in best["chain_error"]


def test_shown_rows_merge_causes_that_fire_on_the_same_days():
    """G-744 (Yağız 13.12: "tam doğru bir tablo değil"): aynı günlerde olan nedenler (yüz sektörün aynı gün düşmesi)
    tabloda tek satırdır; benzerlerin sayısı ve ilk adları o satıra yazılır."""
    import pandas as pd

    index = pd.bdate_range("2010-01-01", periods=400)
    period = (str(index[0].date()), str(index[-1].date()))

    def row(name, days, direction="down", verdict="desteklenmiyor"):
        event = pd.Series(0.0, index=index)
        event.iloc[list(days)] = 1.0
        return {"cause": {"column": name, "direction": "down"}, "target_direction": direction, "event": event,
                "verdict": verdict}

    rows = [row("a", range(0, 100, 2)), row("b", range(0, 100, 2)), row("c", range(0, 90, 2)),
            row("d", range(1, 100, 2)), row("e", range(0, 100, 2), direction="up"), row("f", range(0, 80, 2)),
            row("g", range(0, 70, 2)), row("h", range(0, 100, 2), verdict="belirsiz")]
    shown = reverse._collapse(rows, period)
    assert [r["cause"]["column"] for r in shown] == ["a", "d", "e", "h"]  # yön ya da hüküm farklıysa ayrı satır
    assert shown[0]["similar"] == 4 and [c["column"] for c in shown[0]["similar_names"]] == ["b", "c", "f"]
    assert shown[1]["similar"] == 0 and shown[1]["similar_names"] == []
    # az olaylı neden, günlerinin çoğu çok olaylı nedenin içinde diye onun benzeri olmaz (ölçü karşılıklı)
    rare = reverse._collapse([row("a", range(0, 300)), row("nadir", range(0, 20))], period)
    assert [r["cause"]["column"] for r in rare] == ["a", "nadir"]
    # doğrulamada ölçülmüş satır katlanmaz: sayıları tabloda kalır
    measured = row("b", range(0, 100, 2))
    measured["confirmation"] = {"n": 40}
    kept = reverse._collapse([row("a", range(0, 100, 2)), measured], period)
    assert [r["cause"]["column"] for r in kept] == ["a", "b"]


def test_result_says_how_many_passed_discovery_and_rows_carry_their_own_p(tmp_path):
    panel = _wide_panel(link=0.0)
    result = reverse.run(panel, ENERJI, _symbols(), trials.Register(tmp_path / trials.FILE), lags=[(1, 1)], chains=False)
    assert result["passed"] == 0 and result["finalists"] == 0  # bağ yok: şans düzeltmesinden geçen çıkmaz
    assert not any(c["passed"] for c in result["causes"])
    groups = {g["title"]: g for g in result["groups"]}  # her grup tarandığını ve en yakın adayını söyler
    assert "Sektörler" in groups and groups["Sektörler"]["series"] >= 2
    assert sum(g["series"] for g in result["groups"]) * 2 >= result["measured"] / 2
    best = groups["Sektörler"]["best"]
    assert best["cause"]["column"].startswith(sectors.PREFIX) and 0 <= best["discovery"]["p_value"] <= 1
    assert result["measured"] >= len(result["causes"]) + sum(c["similar"] for c in result["causes"])
    assert all(0 <= c["discovery"]["p_value"] <= 1 and "event" not in c for c in result["causes"])
    assert f"{result['passed']} tanesi bulma döneminde şans düzeltmesinden geçti" in result["note"]


def test_deep_reverse_scan_carries_the_same_day_table_or_the_reason_it_is_missing(tmp_path):
    """G-745: derin hedef taraması olay günü tablosunu da verir; veremiyorsa nedenini (G-746: seri yok, sektör araması)."""
    import numpy as np

    panel = _wide_panel(link=0.0)
    register = trials.Register(tmp_path / trials.FILE)
    assert reverse.run(panel, "close:BZ=F", _symbols(), register, lags=[(1, 1)], chains=False)["same_day"] == {"missing": "veri"}
    panel["jeopolitik:gpr_eylem"] = 100 + np.random.default_rng(8).normal(0, 20, len(panel))
    before = len(register.all())
    full = reverse.run(panel, "close:BZ=F", _symbols(), register, lags=[(1, 1)], chains=False)
    assert full["same_day"]["tests"] >= 2 and full["same_day"]["target"] == "close:BZ=F"
    assert len(register.all()) == before + 1  # aynı gün ölçümü kayda ayrı deneme yazmaz
    only = reverse.run(panel, "close:BZ=F", _symbols(), register, lags=[(1, 1)], chains=False, sectors_only=True)
    assert only["same_day"] == {"missing": "sektor"}
    rate = reverse.run(panel.assign(**{"faiz:TRY": panel["close:BZ=F"]}), "faiz:TRY", _symbols(), register,
                       lags=[(1, 1)], chains=False, sectors_only=True)
    assert rate["same_day"] == {"missing": "hedef"}  # fiyat serisi olmayan hedef derin aramaya yönlendirilmez


def test_same_day_error_keeps_the_scan_result(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("bozuk")

    monkeypatch.setattr(reverse.sameday, "run", broken)
    result = reverse.run(_wide_panel(link=0.0), "close:BZ=F", _symbols(), trials.Register(tmp_path / trials.FILE),
                         lags=[(1, 1)], chains=False)
    assert result["causes"] and "bozuk" in result["same_day"]["error"]
