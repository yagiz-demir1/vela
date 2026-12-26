"""G-142: nedensellik deneme kaydı, Benjamini-Hochberg düzeltmesi, bulma/doğrulama dönemi ve hüküm."""

import json
import os

import numpy as np
import pandas as pd
import pytest

from vela.causal import chain, trials


def _panel(n=6000, seed=0, link=0.0, link_after=None, start="2001-01-01"):
    """A → B → C yöne bağlı zincir. `link_after`: doğrulama döneminde (2018'den sonra) bağın gücü (None: aynı)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=n)
    ra = rng.normal(0, 0.01, n)
    rb = rng.normal(0, 0.01, n)
    rc = rng.normal(0, 0.01, n)
    strength = np.full(n, link, dtype=float)
    if link_after is not None:
        strength[days >= pd.Timestamp("2018-01-01")] = link_after
    rb[1:] += strength[1:] * 0.01 * np.sign(ra[:-1])
    rc[1:] += strength[1:] * 0.01 * np.sign(rb[:-1])
    return pd.DataFrame({"close:A": 100 * np.cumprod(1 + ra), "close:V": 100 * np.cumprod(1 + rb),
                         "close:C": 100 * np.cumprod(1 + rc)}, index=days)


SPEC = {"cause": {"column": "close:A", "direction": "down", "quantile": 0.1},
        "steps": [{"column": "close:V", "direction": "down", "lag": [1, 1]},
                  {"column": "close:C", "direction": "down", "lag": [1, 1]}]}


def test_benjamini_hochberg_known_example():
    # Klasik örnek: 10 p-değeri, q = 0,05 → ilk 4 kabul (sıralı p ≤ k/10 · 0,05 koşulunu sağlayan en büyük k = 4)
    p = [0.001, 0.008, 0.012, 0.019, 0.03, 0.04, 0.08, 0.3, 0.5, 0.9]
    passed, adjusted = trials.benjamini_hochberg(p, q=0.05)
    assert passed == [True, True, True, True, False, False, False, False, False, False]
    assert adjusted[0] == pytest.approx(0.01)   # 0,001·10/1
    assert adjusted[3] == pytest.approx(0.0475)  # 0,019·10/4
    assert all(0 <= a <= 1 for a in adjusted)


def test_benjamini_hochberg_keeps_order_and_handles_nan():
    passed, adjusted = trials.benjamini_hochberg([0.5, float("nan"), 0.001], q=0.05)
    assert passed == [False, False, True]
    assert np.isnan(adjusted[1])


def test_periods_split_events_not_data():
    """Bulma döneminde sadece 2017 sonuna kadarki olaylar; doğrulamada 2018'den sonrakiler. Eşik penceresi kesilmez."""
    panel = _panel(link=0.9, seed=1)
    found_period, later_period = trials.periods("2018-01-01")
    discovery = chain.run_chain(panel, SPEC, period=found_period)
    confirmation = chain.run_chain(panel, SPEC, period=later_period)
    whole = chain.run_chain(panel, SPEC)
    assert discovery["direct"]["n"] + confirmation["direct"]["n"] <= whole["direct"]["n"] + 2
    assert discovery["direct"]["n"] > 30 and confirmation["direct"]["n"] > 30
    early = chain.run_chain(panel.loc[:"2018-03-01"], SPEC, period=found_period)
    assert early["direct"]["n"] == discovery["direct"]["n"]  # 2018 verisi bulma dönemini değiştirmez


def test_register_counts_every_trial_and_persists(tmp_path):
    register = trials.Register(tmp_path / "denemeler.jsonl")
    assert register.count() == 0
    register.add({"spec": SPEC, "source": "hipotez", "p_discovery": 0.01})
    register.add({"spec": SPEC, "source": "arama", "p_discovery": 0.2})
    again = trials.Register(tmp_path / "denemeler.jsonl")
    assert again.count() == 2
    assert [r["source"] for r in again.all()] == ["hipotez", "arama"]
    assert all(r["id"] and r["created_at"] for r in again.all())


def test_evaluate_supported_chain(tmp_path):
    panel = _panel(link=0.9, seed=2)
    register = trials.Register(tmp_path / "d.jsonl")
    res = trials.evaluate(panel, SPEC, register, source="hipotez")
    assert res["verdict"] == "destekleniyor"
    assert res["discovery"]["direct"]["p_value"] < 0.05 and res["confirmation"]["direct"]["p_value"] < 0.05
    assert register.all()[-1]["p_discovery"] == res["discovery"]["direct"]["p_analytic"]  # FDR'ye giren
    assert register.all()[-1]["p_discovery_shift"] == res["discovery"]["direct"]["p_value"]
    assert res["trials"] == 1 and register.count() == 1
    assert res["fdr"]["passed"] is True


def test_chain_that_dies_in_confirmation_is_not_supported(tmp_path):
    panel = _panel(link=0.9, link_after=0.0, seed=3)
    res = trials.evaluate(panel, SPEC, trials.Register(tmp_path / "d.jsonl"), source="hipotez")
    assert res["discovery"]["direct"]["p_value"] < 0.05
    assert res["verdict"] == "desteklenmiyor"
    assert "doğrulama" in res["reason"]


def test_many_null_trials_push_a_borderline_chain_out(tmp_path):
    """Çok deneme: şansla p ≈ 0,03 çıkan bir zincir, 40 bağsız deneme arasında FDR'den geçemez."""
    register = trials.Register(tmp_path / "d.jsonl")
    for seed in range(40):
        register.add({"spec": SPEC, "source": "arama", "p_discovery": 0.2 + seed * 0.01})
    register.add({"spec": SPEC, "source": "arama", "p_discovery": 0.03})
    table = trials.fdr_table(register, q=0.05)
    assert table[-1]["p_discovery"] == 0.03 and table[-1]["passed"] is False
    assert table[-1]["q_value"] > 0.05


def test_verdict_is_uncertain_when_confirmation_sample_is_small(tmp_path):
    """Doğrulama dönemi daha yeni başlamışsa (az olay) hüküm 'belirsiz'; zincir reddedilmez."""
    panel = _panel(n=5000, link=0.9, seed=4, start="2001-01-01")
    res = trials.evaluate(panel.loc[:"2018-02-15"], SPEC, trials.Register(tmp_path / "d.jsonl"))
    assert res["discovery"]["direct"]["p_value"] < 0.05
    assert res["confirmation"]["direct"]["n"] < 30
    assert res["verdict"] == "belirsiz"


def test_chain_running_against_its_stated_direction_is_not_supported(tmp_path):
    """B, A düştükten sonra düşmek yerine yükseliyorsa 'A↓ → B↓' zinciri desteklenmez; 'ters' diye işaretlenir."""
    panel = _panel(link=-0.9, seed=6)
    res = trials.evaluate(panel, SPEC, trials.Register(tmp_path / "d.jsonl"))
    assert res["discovery"]["direct"]["lift"] < 0
    assert res["verdict"] == "ters"


def test_register_sees_rows_written_by_another_instance_and_skips_corrupt_lines(tmp_path):
    path = tmp_path / "d.jsonl"
    first, second = trials.Register(path), trials.Register(path)
    first.add({"spec": SPEC, "p_discovery": 0.01})
    row = second.add({"spec": SPEC, "p_discovery": 0.02})
    assert row["id"] == 2 and first.count() == 2
    with open(path, "a", encoding="utf-8") as handle:
        handle.write('{"spec": {"cau')  # yarım kalmış satır
    again = trials.Register(path)
    assert again.count() == 2 and again.skipped == 1
    assert again.add({"spec": SPEC, "p_discovery": 0.03})["id"] == 3


def test_fdr_table_shows_todays_verdict_when_later_trials_change_it(tmp_path):
    register = trials.Register(tmp_path / "d.jsonl")
    register.add({"spec": SPEC, "p_discovery": 0.03, "verdict": "destekleniyor"})
    for seed in range(40):
        register.add({"spec": SPEC, "p_discovery": 0.2 + seed * 0.01, "verdict": "desteklenmiyor"})
    first = trials.fdr_table(register)[0]
    assert first["verdict"] == "destekleniyor" and first["verdict_now"] == "desteklenmiyor"


def test_record_is_json_and_has_the_warning(tmp_path):
    panel = _panel(link=0.9, seed=2)
    register = trials.Register(tmp_path / "d.jsonl")
    res = trials.evaluate(panel, SPEC, register, source="gemini")
    text = json.dumps(res)
    assert "nedensellik" in res["note"].lower() and "düzeltildi" in res["note"]
    assert register.all()[-1]["source"] == "gemini" and register.all()[-1]["verdict"] == res["verdict"]
    json.dumps(res, allow_nan=False)  # NaN kalmış olsa hata verirdi
    assert "NaN" not in text


# --- G-740: ayarlanabilir ayrım tarihi (Yağız 13.12) ----------------------------------------------------------------

def test_periods_end_discovery_the_day_before_the_split():
    assert trials.periods("2024-11-29") == (("2000-01-01", "2024-11-28"), ("2024-11-29", None))
    assert trials.periods("2018-01-01") == (("2000-01-01", "2017-12-31"), ("2018-01-01", None))


def test_default_split_is_the_fixed_holdout_boundary(tmp_path, monkeypatch):
    """Varsayılan ayrım stratejilerin ayrılmış final sınırıyla aynı gündür (2024-11-29): iki araç aynı 'görülmemiş'
    dönemi kullanır, biri için bulma olan gün öbürü için final olmaz."""
    from vela import config

    monkeypatch.delenv("VELA_NEDENSELLIK_AYRIM", raising=False)
    assert trials.DEFAULT_SPLIT == config.HOLDOUT_START == "2024-11-29"
    assert trials.split_date(tmp_path) == "2024-11-29"


def test_saved_split_is_read_back_and_bad_values_are_refused(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_NEDENSELLIK_AYRIM", raising=False)
    trials.save_split("2021-06-01", tmp_path, today="2026-12-13")
    assert trials.split_date(tmp_path) == "2021-06-01"
    for bad in ("2004-12-31", "2026-01-01", "2021-13-01", "dün"):
        with pytest.raises(ValueError):
            trials.save_split(bad, tmp_path, today="2026-12-13")
    assert trials.split_date(tmp_path) == "2021-06-01"
    (tmp_path / trials.SETTINGS).write_text('{"ayrim": "bozuk"}', encoding="utf-8")
    assert trials.split_date(tmp_path) == trials.DEFAULT_SPLIT  # bozuk dosya varsayılana düşer
    trials.save_split(None, tmp_path, today="2026-12-13")  # boş: varsayılana dön
    assert trials.split_date(tmp_path) == trials.DEFAULT_SPLIT


def test_split_setting_is_never_half_written(tmp_path, monkeypatch):
    """G-1121: ayar yazılırken dosyayı okuyan (başka istek, test) boş ya da yarım dosya görmez: yeni içerik geçici
    dosyaya yazılır, sonra eskisinin yerine konur. 23.12'de sayfa testi yazma sırasında boş dosya okudu."""
    monkeypatch.delenv("VELA_NEDENSELLIK_AYRIM", raising=False)
    trials.save_split("2021-06-01", tmp_path, today="2026-12-13")
    seen, replace = [], os.replace

    def watched(source, target):
        # Yenisi yerine konmadan hemen önce eski ayar eksiksiz durur. Okuma ile yazma aynı kilitte sıraya girer
        # (Windows'ta okunan dosyanın yerine yenisi konamaz); bu yüzden burada dosya doğrudan okunur.
        assert trials._SETTINGS_LOCK.locked()
        seen.append(json.loads((tmp_path / trials.SETTINGS).read_text(encoding="utf-8"))["ayrim"])
        return replace(source, target)

    monkeypatch.setattr(os, "replace", watched)
    trials.save_split("2015-06-01", tmp_path, today="2026-12-13")
    assert seen == ["2021-06-01"] and trials.split_date(tmp_path) == "2015-06-01"
    assert not list(tmp_path.glob("*.tmp"))  # geçici dosya kalmaz


def test_evaluate_uses_the_split_and_records_it(tmp_path, monkeypatch):
    """Ayrım kayda yazılır; eski (ayrımı yazılmamış) satırlar 2018 ayrımıyla ölçülmüştür ve öyle gösterilir."""
    monkeypatch.delenv("VELA_NEDENSELLIK_AYRIM", raising=False)
    register = trials.Register(tmp_path / trials.FILE)
    register.add({"spec": SPEC, "source": "hipotez", "p_discovery": 0.5, "verdict": "desteklenmiyor"})
    trials.save_split("2012-01-02", tmp_path, today="2026-12-13")
    res = trials.evaluate(_panel(link=0.9, seed=1), SPEC, register)
    assert res["split"] == "2012-01-02"
    assert res["discovery"]["period"] == ["2000-01-01", "2012-01-01"]
    assert res["confirmation"]["period"] == ["2012-01-02", None]
    table = trials.fdr_table(register)
    assert [row["split"] for row in table] == [trials.LEGACY_SPLIT, "2012-01-02"]
    assert table[-1]["n_confirmation"] == res["confirmation"]["direct"]["n"]
    other = trials.evaluate(_panel(link=0.9, seed=1), SPEC, register, split="2018-01-01")
    assert other["split"] == "2018-01-01" and other["discovery"]["period"] == ["2000-01-01", "2017-12-31"]
