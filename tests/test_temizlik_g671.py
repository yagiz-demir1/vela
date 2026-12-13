"""G-671: dördüncü temizlik turu. Tek yere toplanan kopyalar eskisi gibi çalışır; görev listesi kısa kalır."""

import re
from pathlib import Path

from vela.causal import ask as ask_module
from vela.causal import propose
from vela.results import history

ROOT = Path(__file__).resolve().parents[1]


# ---------- Şemalı model çağrısı ve JSON öğeleri (propose) ----------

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


# ---------- Sonuç kaydı: liste ve tek kayıt aynı alanları verir ----------

def test_history_list_and_single_result_share_the_same_fields(tmp_path):
    db = str(tmp_path / "sonuclar.sqlite")
    entry = {"kind": "tek", "strategy": "Momentum", "target": "GARAN.IS", "period": "gelistirme", "cost_bps": 10,
             "assumptions": {"execution": "close"}, "params": {"n": 20},
             "metrics": {"total_return": 0.5, "sharpe": 1.2, "max_drawdown": -0.15, "trades": 12},
             "benchmark": {"total_return": 0.25, "sharpe": 0.7, "max_drawdown": -0.3},
             "stats": None, "start": "2019-01-01", "end": "2024-11-28", "code": "# kod\n"}
    first = history.record_result(db, entry)
    history.record_result(db, {**entry, "stats": {"n_days": 1000}, "strategy": "RSI"})
    listed = history.list_results(db)
    assert [row["strategy"] for row in listed] == ["RSI", "Momentum"]  # en yeni önce
    single = history.get_result(db, first)
    assert single == {**listed[1], "code": "# kod\n"}  # tek kayıt = listedeki satır + kod
    assert "code" not in listed[0]
    assert single["cost_bps"] == 10.0 and isinstance(single["cost_bps"], float)
    assert single["stats"] is None and listed[0]["stats"] == {"n_days": 1000}
    assert single["assumptions"] == {"execution": "close"} and single["params"] == {"n": 20}


# ---------- Görev listesi ----------

def test_backlog_has_no_finished_task_older_than_this_round():
    """Biten görevler arşivdedir: her çalışmanın başında okunan `BACKLOG.md` kısa kalır. Bu turdan sonra biten
    görevler yeniden birikebilir; 40 KB'ı geçince arşive taşınmalıdır (dosyanın kendi kuralı)."""
    backlog = (ROOT / "BACKLOG.md").read_text(encoding="utf-8")
    assert len(backlog.encode("utf-8")) < 40_000, "BACKLOG.md büyüdü: biten ([x]) görevleri BACKLOG_ARSIV.md'nin sonuna taşı"


def test_archive_keeps_every_finished_task_once():
    archive = (ROOT / "BACKLOG_ARSIV.md").read_text(encoding="utf-8")
    titles = re.findall(r"(?m)^## \[x\] (G-\d+[a-z]?): (.+)$", archive)
    assert len(titles) >= 275
    assert len(set(titles)) == len(titles)  # aynı görev iki kez taşınmamış
    for number in ("G-001", "G-123", "G-430", "G-521", "G-603", "G-622", "G-650"):
        assert any(found == number for found, _ in titles), number
