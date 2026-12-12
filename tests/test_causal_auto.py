"""G-371: sade zincir: neden (ve istenirse hedef) verilir; yön, gecikme ve ara adımları motor, adayları Gemini seçer."""

import json

import pytest

from vela.causal import auto, search, sectors, trials
from tests.test_causal_deep import _two_link_panel
from tests.test_causal_sectors import _symbols

CAUSE = {"column": "close:BZ=F", "direction": "down"}
ENERJI, KIMYA, BANKA = (sectors.column(name) for name in ("BIST/Enerji", "XETRA/Kimya", "BIST/Banka"))


def _register(tmp_path, name="d.jsonl"):
    return trials.Register(tmp_path / name)


def test_search_with_target_ends_every_chain_at_the_target_and_never_starts_with_it(tmp_path):
    panel = _two_link_panel()
    items = search.pool(panel, _symbols(), lags=[(1, 1)])
    res = search.search(panel, {**CAUSE, "quantile": 0.1}, _symbols(), register=_register(tmp_path), depth=4, beam=2,
                        keep=3, candidates=items, family="derin", source="oto", conditional=True, target=KIMYA)
    assert res["chains"]
    for item in res["chains"]:
        columns = [s["column"] for s in item["spec"]["steps"]]
        assert columns[-1] == KIMYA and KIMYA not in columns[:-1] and len(columns) >= 2
    assert [s["column"] for s in res["chains"][0]["spec"]["steps"]] == [ENERJI, KIMYA]
    assert res["chains"][0]["spec"]["steps"][-1]["direction"] == "down"  # yönü motor seçti


def test_target_can_be_a_stock_and_unreachable_target_gives_no_chain(tmp_path):
    panel = _two_link_panel()
    done = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path), target="close:D1.DE", lags=[(1, 1)])
    assert done["chains"] and done["chains"][0]["spec"]["steps"][-1]["column"] == "close:D1.DE"
    none = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path, "b.jsonl"), target="close:C1.IS", lags=[(1, 1)])
    assert none["chains"] == [] and "bulunamadı" in none["note"]
    with pytest.raises(ValueError):
        auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path, "c.jsonl"), target="close:BZ=F")


def test_auto_chain_without_gemini_picks_direction_lag_and_steps(tmp_path):
    panel = _two_link_panel()
    register = _register(tmp_path)
    result = auto.auto_chain(panel, CAUSE, _symbols(), register)
    best = result["chains"][0]
    assert [(s["column"], s["direction"], s["lag"]) for s in best["spec"]["steps"][:2]] == [
        (ENERJI, "down", [1, 1]), (KIMYA, "down", [1, 1])]
    assert best["verdict"] == "destekleniyor" and len(result["chains"]) <= auto.KEEP
    assert result["suggested"] == [] and result["screened"] > 100
    assert all(row["family"] == "derin" and row["source"] == "oto" for row in register.all())
    assert trials.family_size(register) == 0  # ana aile (elle yazılan zincirler) etkilenmez


def test_gemini_narrows_the_candidates_and_sees_no_results(tmp_path):
    panel = _two_link_panel()
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return json.dumps([{"column": ENERJI, "reason": "petrol fiyatı enerji şirketlerinin gelirini belirler"},
                           {"column": KIMYA, "reason": "enerji kimyanın girdisidir"},
                           {"column": "close:A1.IS", "reason": "hisse"}, {"column": "close:YOK", "reason": "yok"},
                           {"column": "close:BZ=F", "reason": "nedenin kendisi"}])

    wide = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path, "a.jsonl"), lags=[(1, 1)])
    narrow = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path, "b.jsonl"), ask=ask, lags=[(1, 1)])
    assert [s["column"] for s in narrow["chains"][0]["spec"]["steps"]] == [ENERJI, KIMYA]
    assert {s["column"] for c in narrow["chains"] for s in c["spec"]["steps"]} <= {ENERJI, KIMYA}
    assert [s["column"] for s in narrow["suggested"]] == [ENERJI, KIMYA] and len(narrow["rejected"]) == 3
    assert narrow["screened"] < wide["screened"] / 2  # az aday: şans düzeltmesi daha az sertleşir
    assert narrow["chains"][0]["fdr"]["family"] < wide["chains"][0]["fdr"]["family"]
    prompt = prompts[0]
    assert ENERJI in prompt and "close:BZ=F" in prompt and "close:A1.IS" not in prompt  # hisse listede yok
    assert "p =" not in prompt and "%" not in prompt  # modele hiçbir ölçüm gösterilmez


def test_gemini_failure_or_too_few_suggestions_falls_back_to_the_whole_pool(tmp_path):
    panel = _two_link_panel()

    def broken(prompt):
        raise RuntimeError("kota bitti")

    result = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path), ask=broken, lags=[(1, 1)])
    assert result["chains"] and "kota bitti" in result["note"] and result["suggested"] == []
    one = auto.auto_chain(panel, CAUSE, _symbols(), _register(tmp_path, "b.jsonl"), lags=[(1, 1)],
                          ask=lambda prompt: json.dumps([{"column": ENERJI, "reason": "tek aday"}]))
    assert one["chains"] and "bütün havuz" in one["note"]  # 2 adım için en az 2 seri gerekir


def test_prompt_words_the_cause_by_the_kind_of_series():
    """G-476: faiz serisinin "sert düşüşü" olmaz; neden istemde indirim / artırım diye anlatılır."""
    guide = {"Sektörler": [(ENERJI, "Enerji")]}
    for cause, expected in (({"column": "close:BZ=F", "direction": "down"}, "serisinin sert düşüşü."),
                            ({"column": "faiz:TRY", "direction": "down"}, "serisinin indirimi."),
                            ({"column": "faiz:TRY", "direction": "up"}, "serisinin artırımı."),
                            ({"column": "olay:tcmb_faiz", "direction": "down"}, "serisinin olay günü."),
                            ({"column": "issizlik:us", "direction": "up"}, "serisinin yükselişi (yeni açıklanan değer).")):
        assert expected in auto.build_prompt(cause, None, guide)
    with pytest.raises(ValueError, match="direction"):
        auto.build_prompt({"column": "faiz:TRY", "direction": ""}, None, guide)
