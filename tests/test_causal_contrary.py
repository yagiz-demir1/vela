"""G-156: ilişki varken hareket beklenenin tersine giderse sebebini ara. Hakem motor: bir etken ters vakalarda
aynı uzunluktaki sıradan pencerelerden belirgin daha sık değilse "sebep" denmez."""

import json

import numpy as np
import pandas as pd

from vela.causal import chain, sharp

SPEC = {"cause": {"column": "close:A", "direction": "down", "quantile": 0.1},
        "steps": [{"column": "close:V", "direction": "down", "lag": [1, 1]},
                  {"column": "close:C", "direction": "down", "lag": [1, 1]}]}


def _panel(*, link=0.9, z_hits_c=True, n=5000, seed=0):
    """A → B → C zinciri (ertesi gün, aynı yön). Z: günlerin %2'sinde +%6 sıçrar; `z_hits_c` ise aynı gün C'yi
    +%4 iter (zincirin beklediği düşüşün tersi)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2004-01-01", periods=n)
    a, b, c, z = (rng.normal(0, 0.01, n) for _ in range(4))
    b[1:] += link * 0.01 * np.sign(a[:-1])
    c[1:] += link * 0.01 * np.sign(b[:-1])
    jumps = rng.random(n) < 0.02
    z[jumps] += 0.06
    if z_hits_c:
        c[jumps] += 0.04
    return pd.DataFrame({"close:A": 100 * np.cumprod(1 + a), "close:V": 100 * np.cumprod(1 + b),
                         "close:C": 100 * np.cumprod(1 + c), "close:Z": 100 * np.cumprod(1 + z)}, index=days)


def test_path_cases_match_the_direct_funnel():
    panel = _panel()
    cases = chain.path_cases(panel, SPEC)
    survivors = chain.run_chain(panel, SPEC)["direct"]["survivors"]
    assert len(cases) == survivors[0]
    assert sum(c["broken"] is None for c in cases) == survivors[-1]
    assert sum(c["broken"] == 0 for c in cases) == survivors[0] - survivors[1]
    first = cases[0]
    # her adımın penceresi: D+offset+a … D+offset+b (sonuç günleri), önceki adımın bittiği günden sonra
    assert first["windows"][0]["end"] < first["windows"][1]["end"]
    assert all(c["date"] <= c["windows"][0]["start"] for c in cases[:5])


def test_contrary_search_names_the_factor_that_breaks_the_relation():
    result = sharp.contrary(_panel(), SPEC, drivers={}, others=["close:Z"])
    assert result["relation"]["exists"] is True
    assert result["n_contrary"] > 30 and result["n_held"] > result["n_contrary"]
    z = next(f for f in result["factors"] if f["column"] == "close:Z" and f["step"] == 2)
    assert z["step"] == 2 and z["node"] == "close:C"
    assert z["significant"] is True and z["share_contrary"] > 2 * z["base"]
    assert result["verdict"] == "belirgin"
    assert any(m["column"] == "close:Z" for case in result["cases"] for m in case["movers"])
    case = result["cases"][0]
    assert case["broken_column"] in ("close:V", "close:C") and case["expected"] == "down"
    json.dumps(result)


def test_contrary_search_stays_quiet_when_the_factor_is_unrelated():
    result = sharp.contrary(_panel(z_hits_c=False, seed=3), SPEC, drivers={}, others=["close:Z"])
    assert not any(f["significant"] for f in result["factors"])
    assert result["verdict"] == "fark yok"


def test_contrary_search_warns_when_there_is_no_relation():
    result = sharp.contrary(_panel(link=0.0, z_hits_c=False), SPEC, drivers={}, others=["close:Z"])
    assert result["relation"]["exists"] is False
    assert "ilişki" in result["relation"]["note"] and result["verdict"] == "ilişki yok"


def test_contrary_return_is_what_the_step_measured_and_small_samples_are_insufficient():
    spec = {**SPEC, "steps": [SPEC["steps"][0], {**SPEC["steps"][1], "market": "close:A"}]}
    result = sharp.contrary(_panel(), spec, drivers={}, others=["close:Z"])
    assert result["cases"]
    for case in result["cases"]:  # kopan adım: endekse göre değişim beklenen yönde değil
        assert (case["return"] >= 0) if case["expected"] == "down" else (case["return"] <= 0)
        assert case["market"] in (None, "close:A")
    assert any("endekse göre" in c["return_text"] for c in result["cases"])
    small = sharp.contrary(_panel(n=650), SPEC, drivers={}, others=["close:Z"])
    # toplam 10'dan çok ters vaka var ama hiçbir adımda 10 yok: "fark yok" denmez
    assert small["relation"]["exists"] is True and small["n_contrary"] >= 10 and max(small["broken_at"]) < 10
    assert small["verdict"] == "yetersiz"


def test_contrary_cases_get_window_headlines_and_model_may_only_cite_them():
    panel = _panel()
    plain = sharp.contrary(panel, SPEC, drivers={}, others=["close:Z"])
    case = plain["cases"][0]  # en yeni ters vaka
    end = pd.Timestamp(case["window"]["end"]) + pd.Timedelta(hours=12)
    headlines = [{"id": "h1", "source": "tcmb_basin", "title": "Beklenmedik açıklama", "url": "https://ornek/1",
                  "published_utc": end.isoformat(), "first_seen_utc": end.isoformat()},
                 {"id": "h2", "source": "tcmb_basin", "title": "Çok eski", "url": "https://ornek/2",
                  "published_utc": "2004-02-01T10:00:00", "first_seen_utc": "2004-02-01T10:00:00"}]
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return '```json\n[{"move": 1, "headline_ids": ["h1", "h2"], "reason": "açıklama"}]\n```'

    result = sharp.contrary(panel, SPEC, drivers={}, others=["close:Z"], headlines=headlines, ask=ask)
    first = result["cases"][0]
    assert [h["id"] for h in first["headlines"]] == ["h1"]
    assert [h["id"] for h in first["cited"]] == ["h1"] and first["dropped_ids"] == ["h2"]
    assert len(asked) == 1 and "tersine" in asked[0]

    def broken(prompt):
        raise RuntimeError("kota")

    failed = sharp.contrary(panel, SPEC, drivers={}, others=["close:Z"], headlines=headlines, ask=broken)
    assert "kota" in failed["label_error"] and failed["factors"] == result["factors"]
