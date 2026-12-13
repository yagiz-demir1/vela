"""G-154: Nedensellik sonucunun kısa özeti (motorun sayılarından) ve Gemini açıklamasının sayı denetimi."""

import copy

from vela.causal import explain

LABELS = {"close:BZ=F": "Brent petrol", "close:USDTRY=X": "USD/TRY", "close:sektor:BIST/Ulaştırma": "BIST/Ulaştırma"}


def _step(column, p_cond, base, n, p_value):
    return {"column": column, "direction": "up", "lag": [1, 3], "p_cond": p_cond, "base_rate": base, "n": n,
            "p_value": p_value, "yetersiz": False}


def _period(p_chain, base, n, p_value, steps):
    return {"direct": {"p_chain": p_chain, "base_rate": base, "n": n, "p_value": p_value, "survivors": [n, n // 2]},
            "markov": {"p_chain": p_chain * 1.05}, "steps": steps, "suspicious": False, "yetersiz": False}


def _result(verdict="destekleniyor", reason="bulma ve doğrulama dönemlerinde aynı yönde ve şans sınırının dışında"):
    spec = {"cause": {"column": "close:BZ=F", "direction": "down", "quantile": 0.1, "window": 252},
            "steps": [{"column": "close:USDTRY=X", "direction": "down", "lag": [1, 1]},
                      {"column": "close:sektor:BIST/Ulaştırma", "direction": "up", "lag": [1, 3]}]}
    discovery = _period(0.159, 0.102, 328, 0.002, [_step("close:USDTRY=X", 0.6, 0.48, 328, 0.001),
                                                   _step("close:sektor:BIST/Ulaştırma", 0.51, 0.5, 2000, 0.7)])
    confirmation = _period(0.171, 0.11, 140, 0.03, [_step("close:USDTRY=X", 0.58, 0.47, 140, 0.004),
                                                    _step("close:sektor:BIST/Ulaştırma", 0.52, 0.5, 900, 0.6)])
    discovery["period"], confirmation["period"] = ["2000-01-01", "2017-12-31"], ["2018-01-01", None]  # motorun yazdığı
    return {"spec": spec, "discovery": discovery, "confirmation": confirmation, "verdict": verdict,
            "reason": reason, "fdr": {"family": 12, "q_value": 0.024, "q": 0.05, "passed": True}}


def test_summary_states_path_probability_base_rate_counts_and_verdict():
    text = explain.summary(_result(), LABELS)
    assert "Brent petrol" in text and "BIST/Ulaştırma" in text
    assert "%15,9" in text and "%10,2" in text and "328" in text  # bulma: yol, taban, olay
    assert "%17,1" in text and "%11,0" in text and "140" in text  # doğrulama
    assert "destekleniyor" in text.lower()
    assert 2 <= text.count(".") <= 6  # kısa: birkaç cümle


def test_summary_names_the_weakest_link_and_unsupported_reason():
    text = explain.summary(_result("desteklenmiyor", "doğrulama döneminde tutmadı"), LABELS)
    assert "en zayıf halka" in text.lower() and "2. adım" in text and "BIST/Ulaştırma" in text
    assert "desteklenmiyor" in text.lower() and "doğrulama döneminde tutmadı" in text
    strong = copy.deepcopy(_result())
    for period in ("discovery", "confirmation"):
        for step in strong[period]["steps"]:
            step["p_value"] = 0.001
    assert "zayıf halka" not in explain.summary(strong, LABELS).lower()


def test_number_check_accepts_rounded_engine_numbers_and_rejects_invented_ones():
    allowed = explain.allowed_numbers(_result(), LABELS)
    assert explain.unknown_numbers("Yol %16 ihtimalle (taban %10,2) gerçekleşti; 328 olay, 2018'den beri 140.", allowed) == []
    assert explain.unknown_numbers("2000–2017 arasında 1–3 gün içinde, 12 deneme, p 0,002.", allowed) == []
    assert explain.unknown_numbers("Olasılık %73, 500 olayda.", allowed) == ["%73", "500"]


def test_number_check_handles_thousands_differences_reasons_and_bare_integers():
    result = _result("belirsiz", "bulma döneminde örnek yetersiz (n < 30)")
    for period in ("discovery", "confirmation"):
        result[period]["direct"]["lift"] = result[period]["direct"]["p_chain"] - result[period]["direct"]["base_rate"]
    allowed = explain.allowed_numbers(result, LABELS)
    assert explain.unknown_numbers("2.000 olayda, taban orandan 5,7 puan fazla; örnek 30'dan az.", allowed) == []
    assert explain.unknown_numbers("yüzde 15,9 oranında", allowed) == []
    assert explain.unknown_numbers("16 olayda gerçekleşti", allowed) == ["16"]  # %15,9'a yakın ama sayı uydurma


def test_summary_mentions_unmeasured_step_without_calling_it_weakest():
    result = _result()
    result["discovery"]["steps"][0].update({"p_value": None, "p_cond": None, "base_rate": None, "n": 0})
    text = explain.summary(result, LABELS)
    assert "Ölçülemeyen adım" in text and "1." in text
    assert "En zayıf halka 2. adım" in text


def test_explain_returns_checked_text_or_rejects_invented_numbers():
    prompts = []

    def good(prompt):
        prompts.append(prompt)
        return "Petrol sert düştüğünde zincirin tamamı %15,9 oranında gerçekleşti, her zamanki oran %10,2."

    out = explain.explain(_result(), good, LABELS)
    assert out["text"].startswith("Petrol") and out["rejected"] is None
    assert "%15,9" in prompts[0] or "0.159" in prompts[0]
    assert "tavsiye" in prompts[0].lower()  # yatırım tavsiyesi yok kuralı istemde
    bad = explain.explain(_result(), lambda prompt: "Bu zincir %73 ihtimalle tutar, 2027'de de sürer.", LABELS)
    assert bad["text"] is None and "%73" in bad["rejected"] and "2027" in bad["rejected"]


def test_summary_names_the_chosen_split_dates():
    """G-740: ayrım ayarlanabilir; özet dönemleri sonucun kendi tarihleriyle yazar, sabit yıl yazmaz."""
    result = _result()
    result["discovery"]["period"], result["confirmation"]["period"] = ["2000-01-01", "2024-11-28"], ["2024-11-29", None]
    text = explain.summary(result, LABELS)
    assert "Bulma döneminde (2000–28.11.2024)" in text and "Doğrulama döneminde (29.11.2024–) 140 olayda" in text
    assert "2017" not in text and "2018" not in text
    assert explain.unknown_numbers("2000 ile 2024 arasında 328 olay.", explain.allowed_numbers(result, LABELS)) == []


def test_number_check_accepts_the_period_dates_the_model_was_given():
    """Kod incelemesi (#420): modele "2000–28.11.2024" verilir; aynen yazarsa açıklama reddedilmemeli."""
    result = _result()
    result["discovery"]["period"], result["confirmation"]["period"] = ["2000-01-01", "2024-11-28"], ["2024-11-29", None]
    allowed = explain.allowed_numbers(result, LABELS)
    assert explain.unknown_numbers("Bulma döneminde (2000–28.11.2024) ve 29.11.2024'ten beri 140 olay.", allowed) == []
    assert explain.unknown_numbers("30.11.2024'ten beri.", allowed) == ["30.11"]
