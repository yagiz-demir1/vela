"""G-811 (Yağız 18.12): yapay zekâ oturumunda istek sayısı azalır. Ağa çıkılmaz.

Bitme şartı:
- İstek başına aday varsayılan 10, 5–10 arası ayarlanır (`per_request`).
- Önerme isteğinde düşünme düzeyi "low"; reddeden modelde düzeysiz.
- Cevap çıktı sınırına takılırsa (MAX_TOKENS) grup ikiye bölünüp yeniden sorulur; aday kaybolmaz.
- 40 adaylık oturum en çok 4 model isteğiyle biter.
"""

from vela.research import session as research_session
from vela.research import store
from vela.research.gemini import GeminiProposer
from vela.research.session import run_session
from test_research_gemini import FakeHttp, FREE, http_error
from test_research import frames as _frames_fixture, in_process  # noqa: F401  (fixture)

frames = _frames_fixture


def strategy(number):
    return (f'@strateji(ad="Aday {number}", parametreler={{"n": {number + 5}}})\ndef a(f, g, p):\n'
            '    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n')


def reply(count, start=0, finish="STOP"):
    text = "\n".join(f"```python\n{strategy(start + i)}```" for i in range(count))
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 50}}


def gemini(responses):
    http = FakeHttp(responses)
    return GeminiProposer({"free": FREE, "paid": None}, models=["m1"], opener=http, sleep=lambda s: None), http


def test_default_batch_is_ten():
    assert research_session.BATCH == 10


def test_propose_asks_with_low_thinking_and_a_larger_output_limit():
    proposer, http = gemini([reply(10)])
    assert len(proposer.propose("istek", [], 10)) == 10
    config = http.requests[0]["body"]["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingLevel": "low"} and config["maxOutputTokens"] == 16384
    assert "10 yeni ve birbirinden farklı strateji" in http.requests[0]["body"]["contents"][0]["parts"][0]["text"]


def test_model_that_refuses_low_thinking_proposes_without_a_level():
    refused = http_error(400, {"error": {"code": 400, "message": "Thinking level is not supported for this model."}})
    proposer, http = gemini([refused, reply(10)])
    assert len(proposer.propose("istek", [], 10)) == 10
    assert "thinkingConfig" not in http.requests[1]["body"]["generationConfig"]


def test_cut_answer_is_split_in_two_and_no_candidate_is_lost():
    proposer, http = gemini([reply(6, finish="MAX_TOKENS"), reply(5, 100), reply(5, 200)])
    codes = proposer.propose("istek", [], 10)
    assert len(codes) == 10 and len(set(codes)) == 10
    asked = [r["body"]["contents"][0]["parts"][0]["text"] for r in http.requests]
    assert "10 yeni" in asked[0] and "5 yeni" in asked[1] and "5 yeni" in asked[2]


def test_cut_answer_of_one_candidate_keeps_what_came():
    proposer, _ = gemini([reply(1, finish="MAX_TOKENS")])
    assert len(proposer.propose("istek", [], 1)) == 1  # daha fazla bölünemez


def test_forty_candidates_take_at_most_four_requests(tmp_path, frames):
    proposer, http = gemini([reply(10, 10 * i) for i in range(4)])
    db = str(tmp_path / "s.sqlite")
    session = store.create_session(db, "istek", list(frames), "Deneme", 40, 10.0)
    run_session(db, session, proposer, frames, runner=in_process)
    assert store.get_session(db, session)["status"] == "bitti"
    assert len(http.requests) == 4 and store.get_session(db, session)["usage"]["requests"] == 4
