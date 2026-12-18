"""G-144: Gemini ile nedensellik zinciri önerisi (deneme kaydına girer) ve ileri test kaydı."""

import io
import json

import numpy as np
import pandas as pd
import pytest

from vela.causal import ask as ask_module
from vela.causal import forward, propose, sectors, trials
from vela.data import gdelt, polecat, ucdp
from vela.research import gemini


def _symbols():
    rows = [("A1.IS", "BIST", "Banka", "hisse"), ("A2.IS", "BIST", "Banka", "hisse"),
            ("B1.IS", "BIST", "Enerji", "hisse"), ("B2.IS", "BIST", "Enerji", "hisse"),
            ("XU100.IS", "BIST", "", "endeks"), ("BZ=F", "NYMEX", "", "emtia"), ("USDTRY=X", "", "", "doviz")]
    return pd.DataFrame(rows, columns=["symbol", "exchange", "sector", "asset_class"]).assign(
        name=lambda f: f["symbol"])


def _panel(n=6000, seed=0, link=0.0, link_until=None, start="2001-01-01"):
    """Petrol (BZ=F) → kur → BIST Enerji. `link_until`: bu tarihten sonra bağ yok (None: her zaman)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=n)
    strength = np.full(n, link, dtype=float)
    if link_until is not None:
        strength[days >= pd.Timestamp(link_until)] = 0.0
    oil = rng.normal(0, 0.02, n)
    fx = rng.normal(0, 0.01, n)
    fx[1:] += strength[1:] * 0.01 * np.sign(oil[:-1])
    data = {"close:BZ=F": 100 * np.cumprod(1 + oil), "close:USDTRY=X": 10 * np.cumprod(1 + fx)}
    for symbol in ("A1.IS", "A2.IS", "B1.IS", "B2.IS", "XU100.IS"):
        r = rng.normal(0, 0.015, n)
        if symbol.startswith("B"):
            r[1:] += strength[1:] * 0.015 * np.sign(fx[:-1])
        data[f"close:{symbol}"] = 100 * np.cumprod(1 + r)
    data["faiz:TRY"] = np.repeat(np.arange(n // 250 + 1, dtype=float), 250)[:n]
    flags = np.zeros(n)
    flags[::60] = 1
    data["olay:PPK"] = flags
    return sectors.add_sector_series(pd.DataFrame(data, index=days), _symbols())


ENERJI = sectors.column("BIST/Enerji")
CHAIN = {"mechanism": "Petrol düşünce TL güçlenir, enerji şirketlerinin maliyeti düşer",
         "cause": {"column": "close:BZ=F", "direction": "down"},
         "steps": [{"column": "close:USDTRY=X", "direction": "down", "lag": [1, 1]},
                   {"column": ENERJI, "direction": "down", "lag": [1, 1]}]}


def _answer(*chains, prose="Önerilerim:"):
    return f"{prose}\n```json\n{json.dumps(list(chains), ensure_ascii=False)}\n```\n"


class FakeAsk:
    def __init__(self, text):
        self.text = text
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.text


@pytest.fixture
def logs(tmp_path):
    return trials.Register(tmp_path / "denemeler.jsonl"), forward.ForwardLog(tmp_path / "ileri.jsonl")


# --- istem -----------------------------------------------------------------------------------------------------

def test_prompt_lists_only_allowed_columns_without_stocks():
    panel = _panel()
    guide = propose.allowed_columns(panel, _symbols())
    names = {c for group in guide.values() for c, _ in group}
    assert ENERJI in names and "close:BZ=F" in names and "close:XU100.IS" in names
    assert "faiz:TRY" in names and "olay:PPK" in names
    assert not any(c in names for c in ("close:A1.IS", "close:B1.IS"))  # hisse yok
    prompt = propose.build_prompt("Petrol Türkiye'yi nasıl etkiler?", guide, [], 3)
    assert ENERJI in prompt and "close:B1.IS" not in prompt and "Petrol Türkiye'yi" in prompt
    with_stocks = propose.allowed_columns(panel, _symbols(), allow_stocks=True)
    assert "close:B1.IS" in {c for group in with_stocks.values() for c, _ in group}


def test_guide_names_rate_calendar_and_geopolitical_series_readably():
    """G-480 (denetim 12.12): Zincir listelerinde ham kod (faiz:TRY, tcmb_faiz) yerine okunur ad; jeopolitik risk
    endeksi (GPR) neden olarak seçilebilir, vekil ölçü olduğu grup başlığında yazar."""
    panel = _panel(n=600)
    panel["olay:tcmb_faiz"] = panel["olay:PPK"]
    for column in ("jeopolitik:gpr", "jeopolitik:gpr_eylem", "jeopolitik:gpr_tehdit"):
        panel[column] = np.linspace(80, 120, len(panel))
    guide = propose.allowed_columns(panel, _symbols())
    names = {c: label for group in guide.values() for c, label in group}
    assert names["faiz:TRY"] == "Politika faizi – Türkiye"
    assert names["olay:tcmb_faiz"] == "TCMB faiz kararı (PPK)" and names["olay:PPK"] == "PPK"  # takvimde olmayan kod kalır
    assert names["jeopolitik:gpr"] == "Jeopolitik risk endeksi (GPR)"
    assert {"jeopolitik:gpr_eylem", "jeopolitik:gpr_tehdit"} <= set(names)
    title = next(t for t, items in guide.items() if any(c == "jeopolitik:gpr" for c, _ in items))
    assert "vekil" in title


def test_geopolitical_index_can_only_be_a_cause():
    """G-480: GPR'nin tablodaki değeri ertesi günün gazetesidir; adım ya da hedef olursa sonuç gazete çıkmadan
    biliniyormuş gibi okunur. Bu yüzden takvim olayı gibi sadece neden olabilir."""
    panel = _panel(n=600)
    panel["jeopolitik:gpr"] = np.linspace(80, 120, len(panel))
    allowed = set(panel.columns)
    as_cause = dict(CHAIN, cause={"column": "jeopolitik:gpr", "direction": "up"})
    assert propose.normalize(as_cause, allowed)["spec"]["cause"]["column"] == "jeopolitik:gpr"
    as_step = dict(CHAIN, steps=[{"column": "jeopolitik:gpr", "direction": "up", "lag": [1, 1]}, CHAIN["steps"][1]])
    with pytest.raises(ValueError, match="sadece neden"):
        propose.normalize(as_step, allowed)


def test_gdelt_political_series_are_named_and_cause_only():
    """G-428: GDELT olay payları neden listesinde okunur adla ve kendi grubunda; adım olamaz."""
    panel = _panel(n=600)
    for column in gdelt.PANEL_COLUMNS:
        panel[column] = np.linspace(1, 5, len(panel))
    guide = propose.allowed_columns(panel, _symbols())
    names = {c: label for group in guide.values() for c, label in group}
    assert names[gdelt.panel_column("catisma", "tr")] == "Silahlı çatışma ve saldırı – Türkiye (GDELT, binde pay)"
    assert set(gdelt.PANEL_COLUMNS) <= set(names)
    title = next(t for t, items in guide.items() if any(c == gdelt.panel_column("catisma", "tr") for c, _ in items))
    assert "GDELT" in title and "sadece neden" in title
    column = gdelt.panel_column("yaptirim", "rusya_ukrayna")
    allowed = set(panel.columns)
    as_cause = dict(CHAIN, cause={"column": column, "direction": "up"})
    assert propose.normalize(as_cause, allowed)["spec"]["cause"]["column"] == column
    as_step = dict(CHAIN, steps=[{"column": column, "direction": "up", "lag": [1, 1]}, CHAIN["steps"][1]])
    with pytest.raises(ValueError, match="siyasi olay serisi .* sadece neden"):
        propose.normalize(as_step, allowed)


def test_conflict_death_series_are_not_offered_as_causes():
    """G-797: UCDP can kaybı sayıları sonradan derlenir (o gün bilinmez): neden listesine ve aday havuzuna girmez."""
    panel = _panel(n=600)
    for column in ucdp.PANEL_COLUMNS:
        panel[column] = np.linspace(1, 5, len(panel))
    names = propose._names(propose.allowed_columns(panel, _symbols(), allow_stocks=True))
    assert not names & set(ucdp.PANEL_COLUMNS) and not any(c.startswith(ucdp.PANEL_PREFIX) for c in names)


def test_polecat_series_are_not_offered_as_causes():
    """G-801: POLECAT kaydı 2024 ortasında biter (yeni gün gelmez): neden listesine ve aday havuzuna girmez."""
    panel = _panel(n=600)
    for column in polecat.PANEL_COLUMNS:
        panel[column] = np.linspace(1, 5, len(panel))
    names = propose._names(propose.allowed_columns(panel, _symbols(), allow_stocks=True))
    assert not names & set(polecat.PANEL_COLUMNS) and not any(c.startswith(polecat.PANEL_PREFIX) for c in names)


def test_prompt_history_shows_discovery_only(logs):
    register, _ = logs
    register.add({"source": "gemini", "label": "eski fikir", "spec": CHAIN, "p_discovery": 0.0123,
                  "n_discovery": 140, "p_confirmation": 0.987654, "verdict": "desteklenmiyor",
                  "reason": "doğrulama döneminde tutmadı"})
    history = propose.history(register)
    prompt = propose.build_prompt("x", propose.allowed_columns(_panel(n=600), _symbols()), history, 2)
    assert "eski fikir" in prompt and "0.0123" in prompt
    assert "0.987654" not in prompt and "desteklenmiyor" not in prompt and "doğrulama döneminde tutmadı" not in prompt


# --- okuma ve doğrulama ------------------------------------------------------------------------------------------

def test_parse_rejects_invalid_chains_with_reason():
    allowed = propose.allowed_columns(_panel(n=600), _symbols())
    bad = [
        dict(CHAIN, steps=[{"column": "close:YOK", "direction": "up", "lag": [1, 1]}, CHAIN["steps"][1]]),
        dict(CHAIN, steps=[{"column": "close:B1.IS", "direction": "up", "lag": [1, 1]}, CHAIN["steps"][1]]),
        dict(CHAIN, steps=CHAIN["steps"][:1]),
        dict(CHAIN, steps=[dict(CHAIN["steps"][0], lag=[0, 1]), CHAIN["steps"][1]]),
        dict(CHAIN, steps=[dict(CHAIN["steps"][0], direction="yan"), CHAIN["steps"][1]]),
        {k: v for k, v in CHAIN.items() if k != "mechanism"},
        dict(CHAIN, cause={"column": "close:BZ=F", "direction": "down", "kind": "level"}),
        dict(CHAIN, steps=[{"column": "olay:PPK", "direction": "up", "lag": [1, 1]}, CHAIN["steps"][1]]),
    ]
    chains, rejected = propose.parse_chains(_answer(CHAIN, *bad), allowed,
                                            stock_columns=propose.stock_columns(_symbols()))
    assert len(chains) == 1 and chains[0]["mechanism"] == CHAIN["mechanism"]
    assert chains[0]["spec"]["cause"]["quantile"] == 0.1 and chains[0]["spec"]["steps"][0]["market"] is None
    assert len(rejected) == len(bad) and all(item["reason"] for item in rejected)
    assert "close:YOK" in rejected[0]["reason"] and "hisse" in rejected[1]["reason"]


def test_parse_handles_missing_or_broken_json():
    allowed = propose.allowed_columns(_panel(n=600), _symbols())
    chains, rejected = propose.parse_chains("Bugün öneri yok.", allowed)
    assert chains == [] and "JSON" in rejected[0]["reason"]  # boş cevap da sebebiyle görünür
    chains, rejected = propose.parse_chains("```json\n[{bozuk\n```", allowed)
    assert chains == [] and len(rejected) == 1
    # Çitsiz ya da büyük harfli blok da okunur
    assert len(propose.parse_chains("Öneri: " + json.dumps([CHAIN]), allowed)[0]) == 1
    assert len(propose.parse_chains("```JSON " + json.dumps([CHAIN]) + "```", allowed)[0]) == 1


def test_parse_rejects_bool_lag_and_merges_calendar_cause_variants():
    allowed = propose.allowed_columns(_panel(n=600), _symbols())
    bad = dict(CHAIN, steps=[dict(CHAIN["steps"][0], lag=[True, True]), CHAIN["steps"][1]])
    assert propose.parse_chains(_answer(bad), allowed)[0] == []
    up = dict(CHAIN, cause={"column": "olay:PPK", "direction": "up"})
    down = dict(CHAIN, cause={"column": "olay:PPK", "direction": "down", "quantile": 0.2})
    chains, rejected = propose.parse_chains(_answer(up, down), allowed)
    assert len(chains) == 1 and "tekrar" in rejected[0]["reason"]  # takvim olayında yön/dilim ölçümü değiştirmez


# --- öneri, deneme kaydı ve ileri kayıt ---------------------------------------------------------------------------

def test_valid_proposals_become_trials_and_forward_entries(logs):
    register, flog = logs
    register.add({"source": "arama", "screened_p": [0.5] * 10})  # önceden 10 denemelik aile
    other = dict(CHAIN, mechanism="Kur yükselince bankalar düşer",
                 steps=[{"column": "close:USDTRY=X", "direction": "up", "lag": [1, 1]},
                        {"column": sectors.column("BIST/Banka"), "direction": "down", "lag": [1, 3]}])
    ask = FakeAsk(_answer(CHAIN, other, dict(CHAIN, steps=CHAIN["steps"][:1])))
    result = propose.propose(_panel(link=0.9), "petrol", ask, register, flog, count=3, symbols=_symbols(),
                             now=pd.Timestamp("2026-12-11 15:00", tz="UTC"))
    assert len(ask.prompts) == 1
    assert len(result["chains"]) == 2 and len(result["rejected"]) == 1
    first = result["chains"][0]
    assert first["source"] == "gemini" and first["label"] == CHAIN["mechanism"]
    assert first["contaminated"] is True and "geçmiş" in first["contamination_note"]
    assert first["trials"] == 11 and result["chains"][1]["trials"] == 12  # her öneri aileyi büyütür
    assert [r["source"] for r in register.all()] == ["arama", "gemini", "gemini"]
    entries = flog.all()
    assert len(entries) == 2 and entries[0]["start"] == "2026-12-14"  # cuma → pazartesi
    assert entries[0]["trial_id"] == first["id"] and entries[0]["label"] == CHAIN["mechanism"]
    json.dumps(result)  # JSON'a uygun


def test_already_tried_chain_is_not_a_new_trial(logs):
    register, flog = logs
    panel = _panel(n=1500)
    propose.propose(panel, "x", FakeAsk(_answer(CHAIN)), register, flog, symbols=_symbols())
    again = propose.propose(panel, "x", FakeAsk(_answer(dict(CHAIN, mechanism="aynı zincir başka sözle"))),
                            register, flog, symbols=_symbols())
    assert again["chains"] == [] and "zaten" in again["rejected"][0]["reason"]
    assert register.count() == 1 and len(flog.all()) == 1


def test_chain_tried_by_search_with_missing_defaults_is_not_retried(logs):
    register, flog = logs
    bare = {"cause": {"column": "close:BZ=F", "direction": "down"},
            "steps": [{"column": "close:USDTRY=X", "direction": "down", "lag": [1, 1], "market": None},
                      {"column": ENERJI, "direction": "down", "lag": [1, 1], "market": None}]}
    register.add({"source": "arama", "spec": bare, "p_discovery": 0.4})
    result = propose.propose(_panel(n=1500), "x", FakeAsk(_answer(CHAIN)), register, flog, symbols=_symbols())
    assert result["chains"] == [] and "zaten" in result["rejected"][0]["reason"]


def test_count_limits_number_of_evaluated_proposals(logs):
    register, flog = logs
    variants = [dict(CHAIN, steps=[CHAIN["steps"][0], dict(CHAIN["steps"][1], lag=[1, b])]) for b in (1, 2, 3, 4)]
    result = propose.propose(_panel(n=1500), "x", FakeAsk(_answer(*variants)), register, flog, count=2,
                             symbols=_symbols())
    assert len(result["chains"]) == 2 and register.count() == 2
    assert any("fazla" in item["reason"] for item in result["rejected"])


# --- ileri test ---------------------------------------------------------------------------------------------------

def test_start_is_next_business_day():
    assert forward.start_after(pd.Timestamp("2026-12-11 23:00", tz="UTC")) == "2026-12-14"
    assert forward.start_after(pd.Timestamp("2026-12-08 10:00", tz="UTC")) == "2026-12-09"


def test_forward_ignores_events_before_start(tmp_path):
    panel = _panel(link=0.9, seed=3)
    flog = forward.ForwardLog(tmp_path / "ileri.jsonl")
    entry = flog.add_chain(propose.normalize(CHAIN)["spec"], source="gemini", label="m", trial_id=1, start="2020-01-01")
    before = forward.check(panel.loc[:"2019-12-31"], entry)
    assert before["n"] == 0 and before["status"] == "bekliyor"
    full = forward.check(panel, entry)
    assert full["n"] > 30 and full["start"] == "2020-01-01"
    # Başlangıçtan çok önceki veri (eşik penceresinin de dışında) tamamen değişse sonuç aynı kalır
    other = _panel(link=0.0, seed=99)
    early = panel.index < pd.Timestamp("2018-06-01")
    spliced = panel.copy()
    spliced.loc[early] = other.loc[early].to_numpy()
    assert forward.check(spliced, entry)["n"] == full["n"]
    assert forward.check(spliced, entry)["p_chain"] == pytest.approx(full["p_chain"])


def test_forward_status_holds_fails_and_waits(tmp_path):
    flog = forward.ForwardLog(tmp_path / "ileri.jsonl")
    spec = propose.normalize(CHAIN)["spec"]
    entry = flog.add_chain(spec, source="gemini", label="m", trial_id=1, start="2018-01-01")
    assert forward.check(_panel(link=0.9, seed=2), entry)["status"] == "tutuyor"
    assert forward.check(_panel(link=0.9, seed=2, link_until="2018-01-01"), entry)["status"] == "tutmuyor"
    late = flog.add_chain(spec, source="gemini", label="m", trial_id=1, start="2023-12-01")
    waiting = forward.check(_panel(link=0.9, seed=2), late)
    assert waiting["status"] == "bekliyor" and waiting["n"] < 30
    table = forward.check_all(_panel(link=0.9, seed=2), flog)
    assert [row["status"] for row in table] == ["tutuyor", "bekliyor"]
    json.dumps(table)


def test_check_all_adds_sector_series_and_marks_errors(tmp_path):
    flog = forward.ForwardLog(tmp_path / "ileri.jsonl")
    flog.add_chain(propose.normalize(CHAIN)["spec"], source="gemini", label="m", trial_id=1, start="2018-01-01")
    broken = dict(propose.normalize(CHAIN)["spec"], cause={"column": "close:SILINDI", "direction": "down"})
    flog.add_chain(broken, source="gemini", label="eski", trial_id=2, start="2018-01-01")
    raw = _panel(link=0.9, seed=2).drop(columns=[c for c in _panel(n=10).columns if c.startswith(sectors.PREFIX)])
    table = forward.check_all(raw, flog, symbols=_symbols())
    assert table[0]["status"] == "tutuyor" and table[1]["status"] == "hata" and table[1]["error"]


# --- Gemini istemcisi ---------------------------------------------------------------------------------------------

def test_gemini_ask_returns_text():
    seen = {}

    def opener(request, timeout):
        seen["body"] = json.loads(request.data)
        reply = {"candidates": [{"content": {"parts": [{"text": "merhaba"}]}}]}
        return io.BytesIO(json.dumps(reply).encode())

    proposer = gemini.GeminiProposer({"free": "k"}, models=["m"], opener=opener, sleep=lambda s: None)
    assert proposer.ask("soru") == "merhaba"
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "soru"


# G-671: şemalı model çağrısı ve JSON öğeleri tek yerde (propose).

def test_model_is_called_with_a_schema_only_when_it_accepts_one():
    seen = []

    def with_schema(prompt, schema=None):
        seen.append(("şemalı", prompt, schema))
        return "a"

    def plain(prompt):
        seen.append(("düz", prompt))
        return "b"

    assert propose.call(with_schema, "soru", {"type": "array"}) == "a"
    assert propose.call(plain, "soru", {"type": "array"}) == "b"
    assert seen == [("şemalı", "soru", {"type": "array"}), ("düz", "soru")]
    assert propose.accepts_schema(with_schema) and not propose.accepts_schema(plain)
    assert not propose.accepts_schema(print)  # imzası okunamayan işlev: düz çağrılır
    assert ask_module._call is propose.call  # başlıklar, haber zinciri ve API aynı işlevi kullanır


def test_chain_prompt_asks_for_json_only_when_the_model_takes_a_schema():
    prompts = []
    propose.ask_chains(lambda prompt, schema=None: prompts.append((prompt, schema)) or "", f"x {propose.BLOCK_WORDS} y")
    propose.ask_chains(lambda prompt: prompts.append((prompt, None)) or "", f"x {propose.BLOCK_WORDS} y")
    assert prompts[0] == (f"x {propose.JSON_WORDS} y", propose.CHAIN_SCHEMA)
    assert prompts[1] == (f"x {propose.BLOCK_WORDS} y", None)


def test_json_items_flattens_blocks_and_skips_broken_ones():
    text = 'önce\n```json\n[{"a": 1}, {"a": 2}]\n```\nara\n```json\n{bozuk\n```\n```json\n{"a": 3}\n```'
    assert propose.json_items(text) == [{"a": 1}, {"a": 2}, {"a": 3}]
    assert propose.json_items('cevap: [{"a": 1}] bitti') == [{"a": 1}]  # kod bloğu yoksa ilk [ … son ]
    assert propose.json_items("JSON yok") == [] and propose.json_items("") == [] and propose.json_items(None) == []
