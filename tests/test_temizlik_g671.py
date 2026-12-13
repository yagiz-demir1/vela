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

# G-671'de BACKLOG.md'den arşive taşınan 61 görevin numaraları (G-360 iki ayrı görevde kullanılmış).
MOVED = """
    G-286 G-310 G-340 G-341 G-360 G-361 G-362 G-370 G-371 G-372 G-380 G-390 G-391 G-395 G-397 G-398 G-412
    G-413 G-414 G-420 G-421 G-422 G-423 G-424 G-425 G-426 G-427 G-428 G-430 G-431 G-440 G-450 G-470 G-471
    G-472 G-473 G-474 G-475 G-476 G-477 G-478 G-479 G-480 G-481 G-520 G-521 G-531 G-540 G-560 G-570 G-600
    G-601 G-602 G-603 G-620 G-621 G-622 G-630 G-640 G-650
""".split()


def headings(name: str) -> list[tuple[str, str]]:
    return re.findall(r"(?m)^## \[x\] (G-\d+[a-z]?): (.+)$", (ROOT / name).read_text(encoding="utf-8"))


def test_moved_tasks_left_the_backlog():
    """Biten görevler arşivdedir: her çalışmanın başında okunan `BACKLOG.md` kısa kalır."""
    still_there = {number for number, _ in headings("BACKLOG.md")} & set(MOVED)
    assert still_there == set()


def test_archive_keeps_every_moved_task_once():
    titles = headings("BACKLOG_ARSIV.md")
    numbers = [number for number, _ in titles]
    assert len(MOVED) == 60 and set(MOVED) <= set(numbers)  # taşınan hiçbir görev kaybolmadı
    assert numbers.count("G-360") == 2
    assert len(titles) >= 275  # önceki taşımalarla birlikte
    assert len(set(titles)) == len(titles)  # aynı görev iki kez taşınmamış
