"""G-808 (Yağız 18.12): yapay zekâ denemesinin maliyeti cevaplardaki belirteç sayılarından ölçülür. Ağa çıkılmaz.

Bitme şartı:
- `GeminiProposer` her cevabın `usageMetadata`'sından girdi, çıktı ve düşünme belirteçlerini model bazında toplar.
- Fiyat tablosu tek yerde (`vela.research.cost`); tabloda olmayan modelin maliyeti `None` (bilinmiyor), ücretsiz
  anahtarla yapılan istek 0.
- Toplamlar oturum kaydına yazılır: `tests/test_research.py::test_session_record_keeps_the_model_cost_totals`.
"""

from datetime import date

import pytest

from vela.research import cost
from test_research_gemini import CODE_A, CODE_B, FakeHttp, FREE, PAID, http_error, quota
from vela.research.gemini import GeminiProposer


def billed(text, prompt, output, thoughts=None):
    usage = {"promptTokenCount": prompt, "candidatesTokenCount": output}
    if thoughts is not None:
        usage["thoughtsTokenCount"] = thoughts
    return {"candidates": [{"content": {"parts": [{"text": text}]}}], "usageMetadata": usage}


def paid_only(responses, model="gemini-3.8-flash"):
    http = FakeHttp([http_error(429, quota(daily=True)), *responses])  # ücretsiz kota dolu: ücretli modele geçilir
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, models=["m1"], paid_model=model, opener=http,
                            sleep=lambda s: None)
    return gemini, http


def test_price_table_has_source_and_unknown_model_is_none():
    assert cost.price("gemini-3.8-flash", date(2026, 12, 18)) == (0.75, 3.75)
    assert cost.price("gemini-3.8-flash", date(2027, 1, 2)) == (1.50, 7.50)
    assert cost.price("bilinmeyen-model", date(2026, 12, 18)) is None
    assert cost.SOURCE.startswith("https://ai.google.dev/")


def test_tokens_are_summed_per_model_and_cost_uses_output_plus_thinking():
    gemini, _ = paid_only([billed(f"```python\n{CODE_A}```", 10_000, 2_000, 1_000),
                           billed(f"```python\n{CODE_B}```", 20_000, 1_000)])
    gemini.propose("istek", [], 1)
    gemini.propose("istek", [], 1)
    summary = gemini.cost_summary(day=date(2026, 12, 18))
    row = summary["models"]["gemini-3.8-flash (ücretli)"]
    assert (row["requests"], row["input"], row["output"], row["thoughts"]) == (2, 30_000, 3_000, 1_000)
    expected = (30_000 * 0.75 + 4_000 * 3.75) / 1_000_000
    assert row["usd"] == pytest.approx(expected) and summary["usd"] == pytest.approx(expected)
    assert summary["requests"] == 2 and summary["unknown"] == []


def test_model_missing_from_the_table_makes_the_total_unknown_not_zero():
    gemini, _ = paid_only([billed(f"```python\n{CODE_A}```", 10, 5)], model="gemini-9-gizli")
    gemini.propose("istek", [], 1)
    summary = gemini.cost_summary()
    assert summary["usd"] is None and summary["unknown"] == ["gemini-9-gizli"]
    assert summary["models"]["gemini-9-gizli (ücretli)"]["usd"] is None


def test_free_key_requests_cost_zero_but_tokens_are_kept():
    http = FakeHttp([billed(f"```python\n{CODE_A}```", 10_000, 2_000)])
    gemini = GeminiProposer({"free": FREE, "paid": None}, models=["gemini-3.8-flash"], opener=http, sleep=lambda s: None)
    gemini.propose("istek", [], 1)
    summary = gemini.cost_summary()
    assert summary["usd"] == 0 and summary["models"]["gemini-3.8-flash"]["input"] == 10_000
