"""G-098: Araştırma ajanı için Gemini önericisi ve anahtar okuma (sahte HTTP; ağa çıkılmaz)."""

import io
import json
import urllib.error

import pandas as pd
import pytest

from vela.research.gemini import GeminiProposer, QuotaExhausted, build_prompt, extract_codes
from vela.research.keys import load_keys

FREE, PAID = "ucretsiz-anahtar-123", "ucretli-anahtar-456"
CODE_A = '@strateji(ad="A")\ndef a(f, g, p):\n    return f.close > g.sma(20), f.close < g.sma(20)\n'
CODE_B = '@strateji(ad="B", parametreler={"n": 14})\ndef b(f, g, p):\n    return g.rsi(p.n) < 30, g.rsi(p.n) > 60\n'


def answer(text):
    return {"candidates": [{"content": {"parts": [{"text": "düşünce", "thought": True}, {"text": text}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}}


def http_error(code, body):
    return urllib.error.HTTPError("https://x", code, "hata", {}, io.BytesIO(json.dumps(body).encode("utf-8")))


def quota(daily):
    quota_id = "GenerateRequestsPerDayPerProjectPerModel-FreeTier" if daily else "GenerateRequestsPerMinute"
    return {"error": {"code": 429, "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7s"}]}}


class FakeHttp:
    """Sırayla verilen cevapları döndürür (sözlük → 200, HTTPError → hata); istekleri saklar."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append({"url": request.full_url, "key": request.get_header("X-goog-api-key"),
                              "body": json.loads(request.data.decode("utf-8"))})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return io.BytesIO(json.dumps(item).encode("utf-8"))


def proposer(responses, paid=PAID, models=("m1", "m2")):
    http = FakeHttp(responses)
    waits = []
    keys = {"free": FREE, "paid": paid}
    return GeminiProposer(keys, models=list(models), paid_model="p1", opener=http, sleep=waits.append), http, waits


def test_last_answer_records_finish_reason_and_token_counts():
    cut = answer("[{")
    cut["candidates"][0]["finishReason"] = "MAX_TOKENS"
    cut["usageMetadata"]["thoughtsTokenCount"] = 7000
    gemini, _, _ = proposer([cut, answer("[]")])
    assert gemini.last == {}
    gemini.ask("soru")
    assert gemini.last == {"finish": "MAX_TOKENS", "tokens": 5, "thoughts": 7000}
    gemini.ask("soru")  # alan yoksa boş kalır, önceki cevabın bilgisi taşınmaz
    assert gemini.last == {"finish": "", "tokens": 5, "thoughts": None}


def test_output_limit_and_thinking_level_are_sent_only_when_asked():
    http = FakeHttp([answer("[]"), answer("[]")])
    keys = {"free": FREE, "paid": None}
    GeminiProposer(keys, models=["m1"], opener=http).ask("soru")
    config = http.requests[0]["body"]["generationConfig"]
    assert config["maxOutputTokens"] == 8192 and "thinkingConfig" not in config
    GeminiProposer(keys, models=["m1"], opener=http, output_tokens=32768, thinking="low").ask("soru")
    config = http.requests[1]["body"]["generationConfig"]
    assert config["maxOutputTokens"] == 32768 and config["thinkingConfig"] == {"thinkingLevel": "low"}


def test_model_that_rejects_the_thinking_level_is_asked_again_without_it():
    refused = http_error(400, {"error": {"code": 400, "message": "Thinking level is not supported for this model."}})
    http = FakeHttp([refused, answer("[1]"), answer("[2]")])
    gemini = GeminiProposer({"free": FREE, "paid": None}, models=["m1"], opener=http, thinking="low")
    assert gemini.ask("soru") == "[1]" and gemini.ask("soru") == "[2]"
    assert "thinkingConfig" in http.requests[0]["body"]["generationConfig"]
    assert all("thinkingConfig" not in request["body"]["generationConfig"] for request in http.requests[1:])


def test_refused_thinking_level_does_not_switch_the_json_schema_off():
    refused = http_error(400, {"error": {"code": 400, "message": "thinkingConfig cannot be used with responseJsonSchema"}})
    http = FakeHttp([refused, answer("[1]")])
    gemini = GeminiProposer({"free": FREE, "paid": None}, models=["m1"], opener=http, thinking="low")
    assert gemini.ask("soru", {"type": "array"}) == "[1]"
    config = http.requests[1]["body"]["generationConfig"]
    assert "thinkingConfig" not in config and config["responseJsonSchema"] == {"type": "array"}


def test_last_answer_is_cleared_when_the_next_request_fails():
    gemini, _, _ = proposer([answer("[]"), http_error(400, {"error": {"message": "bozuk istek"}})])
    gemini.ask("soru")
    assert gemini.last["tokens"] == 5
    with pytest.raises(Exception, match="HTTP 400"):
        gemini.ask("soru")
    assert gemini.last == {}  # önceki cevabın bilgisi düşen isteğe yazılmaz


# --- Anahtarlar ----------------------------------------------------------------------------------

def test_keys_from_file_with_comments_and_environment_first(tmp_path, monkeypatch):
    path = tmp_path / "anahtarlar.env"
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(path))
    assert load_keys() == {"free": None, "paid": None}
    path.write_text(f"# Gemini anahtarlarım\nGEMINI_API_KEY = {FREE}\nGEMINI_UCRETLI_API_KEY={PAID}\n\n",
                    encoding="utf-8")
    assert load_keys() == {"free": FREE, "paid": PAID}
    monkeypatch.setenv("GEMINI_API_KEY", "ortamdaki")
    assert load_keys()["free"] == "ortamdaki"


def test_paid_key_alone_is_not_used(tmp_path, monkeypatch):
    path = tmp_path / "anahtarlar.env"
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(path))
    path.write_text(f"GEMINI_UCRETLI_API_KEY={PAID}\n", encoding="utf-8")
    assert load_keys() == {"free": None, "paid": None}


def test_key_file_is_ignored_by_git():
    from pathlib import Path

    assert "/anahtarlar.env" in Path(".gitignore").read_text(encoding="utf-8").split()


# --- Cevaptan kod --------------------------------------------------------------------------------

def test_extract_codes_keeps_only_strategy_blocks():
    text = f"Fikir 1:\n```python\n{CODE_A}```\nAçıklama\n```python\nprint('yok')\n```\n```\n{CODE_B}```"
    assert extract_codes(text) == [CODE_A.strip(), CODE_B.strip()]
    assert extract_codes("kod yok") == []


# --- İstem ---------------------------------------------------------------------------------------

def test_prompt_has_request_format_indicators_and_history():
    history = [
        {"name": "Ortalama üstü", "code": CODE_A, "error": None, "sharpe": 0.81, "total_return": 0.42,
         "benchmark_return": 0.35, "trades": 40, "windows_beaten": "3/5", "lookahead": False},
        {"name": None, "code": "bozuk", "error": "Sözdizimi hatası: satır 2", "result": None},
    ]
    prompt = build_prompt("BIST30'da trend takip eden stratejiler", history, count=3)
    for text in ("BIST30'da trend takip eden stratejiler", "@strateji", "3 yeni", "g.sma", "g.macd", "hist",
                 "Ortalama üstü", "0.81", "3/5", "Sözdizimi hatası", "shift(-"):
        assert text in prompt, text


# --- Model sırası, ücretli anahtar, hatalar ------------------------------------------------------

def test_propose_returns_codes_and_counts_usage():
    gemini, http, _ = proposer([answer(f"```python\n{CODE_A}```\n```python\n{CODE_B}```")])
    assert gemini.propose("istek", [], 2) == [CODE_A.strip(), CODE_B.strip()]
    assert http.requests[0]["key"] == FREE and "/models/m1:generateContent" in http.requests[0]["url"]
    assert gemini.usage == {"m1": 1, "paid_requests": 0}


def test_daily_quota_moves_to_next_model_then_to_paid_key():
    responses = [http_error(429, quota(daily=True)), http_error(404, {"error": {}}),
                 answer(f"```python\n{CODE_A}```")]
    gemini, http, waits = proposer(responses)
    assert gemini.propose("istek", [], 1) == [CODE_A.strip()]
    assert [r["key"] for r in http.requests] == [FREE, FREE, PAID]
    assert "/models/p1:" in http.requests[-1]["url"] and gemini.usage["paid_requests"] == 1
    assert waits == []
    # Sonraki öneri doğrudan ücretli anahtarla (ücretsiz modeller bu oturumda dolu).
    http.responses.append(answer(f"```python\n{CODE_B}```"))
    gemini.propose("istek", [], 1)
    assert http.requests[-1]["key"] == PAID


def test_minute_quota_and_server_errors_wait_and_retry():
    responses = [http_error(429, quota(daily=False)), http_error(503, {"error": {}}),
                 urllib.error.URLError("bağlantı yok"), answer(f"```python\n{CODE_A}```")]
    gemini, http, waits = proposer(responses)
    assert gemini.propose("istek", [], 1) == [CODE_A.strip()]
    assert len(http.requests) == 4 and waits[0] == pytest.approx(9.0)  # retryDelay 7 sn + 2


def test_free_quota_without_paid_key_stops_with_message_without_keys():
    gemini, _, _ = proposer([http_error(429, quota(True)), http_error(429, quota(True))], paid=None)
    with pytest.raises(QuotaExhausted) as error:
        gemini.propose("istek", [], 1)
    assert "kota" in str(error.value).lower() and FREE not in str(error.value)


def test_paid_credit_exhausted_stops():
    billing = http_error(400, {"error": {"message": "Your prepayment credits are depleted."}})
    gemini, _, _ = proposer([http_error(429, quota(True)), http_error(429, quota(True)), billing])
    with pytest.raises(QuotaExhausted) as error:
        gemini.propose("istek", [], 1)
    assert "kredi" in str(error.value).lower() and PAID not in str(error.value)


CAP = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message":
                 "Your project has exceeded its monthly spending cap. Please go to AI Studio at "
                 "https://aistudio.google.com/spend to manage your project spend cap."}}


def test_spending_cap_stops_at_once_without_waiting():
    """G-800 (18.12 gerçek cevap): harcama sınırı dolan projede her model ayrıntısız 429 döner. Dakikalık kota sanılıp
    8 kez 62 sn beklenirdi; sınır projenin olduğu için aynı anahtarın öteki modeli de denenmez."""
    gemini, http, waits = proposer([http_error(429, CAP)], paid=None)
    with pytest.raises(QuotaExhausted, match="harcama sınırı") as error:
        gemini.ask("soru")
    assert len(http.requests) == 1 and waits == [] and FREE not in str(error.value)


def test_spending_cap_on_one_key_moves_to_the_other_key():
    gemini, http, waits = proposer([http_error(429, CAP), answer("tamam")])
    assert gemini.ask("soru") == "tamam"
    assert [r["key"] for r in http.requests] == [FREE, PAID] and "/models/p1:" in http.requests[-1]["url"]
    gemini, http, waits = proposer([http_error(429, CAP), http_error(429, CAP)])
    with pytest.raises(QuotaExhausted, match="harcama sınırı"):
        gemini.ask("soru")
    assert len(http.requests) == 2 and waits == []


def test_no_answer_after_every_attempt_is_its_own_kind_of_model_error():
    """G-800: istekle değil modelle ilgili (bağlantı, sunucu, süren kota); tarama bunu "model yok" sayıp başlıkları bekletir."""
    from vela.research.gemini import MAX_ATTEMPTS, ModelError, Unreachable

    gemini, http, waits = proposer([http_error(503, {"error": {}})] * MAX_ATTEMPTS)
    with pytest.raises(Unreachable, match="cevap vermedi"):
        gemini.ask("soru")
    assert len(http.requests) == MAX_ATTEMPTS == len(waits) and issubclass(Unreachable, ModelError)
    gemini, _, _ = proposer([{"candidates": []}])  # cevapsız tek istek (engellenen istem) isteğe özgüdür
    with pytest.raises(ModelError) as error:
        gemini.ask("soru")
    assert not isinstance(error.value, Unreachable)


def test_missing_free_key_is_a_clear_error():
    with pytest.raises(QuotaExhausted, match="anahtar"):
        GeminiProposer({"free": None, "paid": None})


def test_prompt_describes_the_test_conditions_only_when_given():
    from vela.web.assumptions import Assumptions, describe_for_model
    realistic = describe_for_model(Assumptions(execution="next_open", cash="rate", currency="USD"), 10)
    prompt = build_prompt("Trend", [], count=2, conditions=realistic)
    assert "Test koşulları:" in prompt
    for text in ("bir gün sonra", "politika faizini", "USD", "10 baz puanı", "reel getiri"):
        assert text in prompt, text
    plain = describe_for_model(Assumptions(), 5)
    assert "kapanışında işlem yapılır" in plain and "getiri kazanmaz" in plain and "kendi para biriminde" in plain
    assert "Test koşulları:" not in build_prompt("Trend", [], count=2)


def test_research_start_gives_the_session_conditions_to_the_model(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from vela.ui import watchlists
    from vela.web.app import create_app

    class Recording:
        model, usage, conditions = "sahte", {}, ""

        def propose(self, request, history, count):
            seen.append(self.conditions)
            return []

    seen: list[str] = []
    watchlists.save_watchlist("Bankalar", ["GARAN.IS"])
    index = pd.bdate_range("2020-01-01", "2021-12-31", name="date")
    frame = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=index)
    app = create_app(source=lambda *a: frame, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite",
                     research_proposer=lambda keys: Recording())
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    body = {"request": "Trend", "universe": "Bankalar", "budget": 1, "cost_bps": 7,
            "assumptions": {"execution": "next_open", "borrow_bps": 0, "currency": "local", "cash": "rate"}}
    response = client.post("/api/research/start", json=body, headers={"Origin": "http://127.0.0.1:8000"})
    assert response.status_code == 200, response.text
    import time
    deadline = time.monotonic() + 20
    while not seen and time.monotonic() < deadline:
        time.sleep(0.05)
    assert seen and "politika faizini" in seen[0] and "7 baz puanı" in seen[0]


# --- Güçlü model (G-153) -------------------------------------------------------------------------

def test_strong_model_uses_only_the_paid_key_and_strong_model():
    http = FakeHttp([answer("tamam")])
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, models=["m1"], strong=True, strong_model="pro1",
                            opener=http, sleep=lambda s: None)
    assert gemini.ask("soru") == "tamam"
    assert "/models/pro1:" in http.requests[0]["url"] and http.requests[0]["key"] == PAID
    assert gemini.model == "pro1 (ücretli)" and gemini.usage["paid_requests"] == 1


def test_strong_model_default_and_environment_override(monkeypatch):
    from vela.research import gemini as module
    monkeypatch.delenv("VELA_GUCLU_MODEL", raising=False)
    assert GeminiProposer({"free": FREE, "paid": PAID}, strong=True).model == f"{module.DEFAULT_STRONG_MODEL} (ücretli)"
    monkeypatch.setenv("VELA_GUCLU_MODEL", "pro-x")
    assert GeminiProposer({"free": FREE, "paid": PAID}, strong=True).model == "pro-x (ücretli)"


def test_strong_model_unavailable_names_the_model_not_a_missing_key():
    http = FakeHttp([http_error(404, {"error": {"code": 404}})])
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, strong=True, strong_model="pro1", opener=http,
                            sleep=lambda s: None)
    with pytest.raises(QuotaExhausted, match="pro1.*VELA_GUCLU_MODEL"):
        gemini.ask("soru")
    assert http.requests[0]["body"]["generationConfig"]["maxOutputTokens"] > 8192  # düşünmeye yer kalır


def test_strong_model_without_paid_key_is_a_clear_error():
    with pytest.raises(QuotaExhausted, match="GEMINI_UCRETLI_API_KEY"):
        GeminiProposer({"free": FREE, "paid": None}, strong=True)


def test_paid_fallback_can_be_turned_off():
    """G-155: döngüde ücretsiz kota bitince ücretli anahtara geçiş varsayılan kapalı."""
    http = FakeHttp([http_error(429, quota(True))])
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, models=["m1"], paid_model="p1", paid_fallback=False,
                            opener=http, sleep=lambda s: None)
    with pytest.raises(QuotaExhausted):
        gemini.ask("soru")
    assert len(http.requests) == 1 and all(r["key"] == FREE for r in http.requests)


# --- Google aramalı istek (G-421) ---------------------------------------------------------------------------------

def grounded(text, chunks, queries):
    data = answer(text)
    data["candidates"][0]["groundingMetadata"] = {
        "webSearchQueries": queries, "groundingChunks": [{"web": chunk} for chunk in chunks]}
    return data


def test_search_uses_paid_key_with_google_search_tool_and_returns_sources():
    http = FakeHttp([grounded('[{"type": "diger"}]', [{"uri": "https://kaynak/1", "title": "tcmb.gov.tr"},
                                                       {"uri": "https://kaynak/1", "title": "tcmb.gov.tr"},
                                                       {"uri": "javascript:alert(1)", "title": "kötü"}],
                              ["tcmb faiz", "thy"])])
    keys = {"free": FREE, "paid": PAID}
    gemini = GeminiProposer(keys, models=["m1"], paid_model="p1", opener=http, sleep=lambda s: None, search=True)
    result = gemini.search("soru", schema={"type": "array"})
    request = http.requests[0]
    assert request["key"] == PAID and "/p1:" in request["url"]  # arama ücretsiz anahtarla yapılamaz
    assert request["body"]["tools"] == [{"google_search": {}}]
    assert request["body"]["generationConfig"]["responseJsonSchema"] == {"type": "array"}
    assert result == {"text": '[{"type": "diger"}]', "queries": ["tcmb faiz", "thy"], "model": "p1 (ücretli)",
                      "sources": [{"title": "tcmb.gov.tr", "url": "https://kaynak/1"}]}  # yinelenen ve http olmayan atılır


def test_search_without_grounding_metadata_returns_no_sources():
    http = FakeHttp([answer("[]")])
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, paid_model="p1", opener=http, search=True)
    assert gemini.search("soru") == {"text": "[]", "queries": [], "sources": [], "model": "p1 (ücretli)"}
    assert "responseJsonSchema" not in http.requests[0]["body"]["generationConfig"]


def test_search_without_paid_key_is_a_clear_error():
    with pytest.raises(QuotaExhausted, match="GEMINI_UCRETLI_API_KEY"):
        GeminiProposer({"free": FREE, "paid": None}, search=True)


def test_ordinary_requests_do_not_send_the_search_tool():
    gemini, http, _ = proposer([answer("tamam")])
    gemini.ask("soru")
    assert "tools" not in http.requests[0]["body"]


def test_search_falls_back_to_plain_prompt_when_schema_with_tools_is_refused():
    refusal = {"error": {"code": 400, "message": "Tool use with a response mime type 'application/json' is unsupported"}}
    http = FakeHttp([http_error(400, refusal), grounded("[]", [{"uri": "https://kaynak/2", "title": "x"}], ["q"])])
    gemini = GeminiProposer({"free": FREE, "paid": PAID}, paid_model="p1", opener=http, search=True)
    result = gemini.search("soru", schema={"type": "array"})
    assert result["sources"] == [{"title": "x", "url": "https://kaynak/2"}]
    second = http.requests[1]["body"]
    assert "responseJsonSchema" not in second["generationConfig"] and second["tools"] == [{"google_search": {}}]


# --- Flex katmanı (G-814, Yağız 18.12): yarı fiyat; reddedilirse tam fiyata düşülmez ------------------------------

class FlexHttp(FakeHttp):
    """`FakeHttp` + her isteğin bekleme süresi ve sunucu süresi başlığı; `took`: cevapların sürdüğü saniyeler (saat ilerler)."""

    def __init__(self, responses, took=()):
        super().__init__(responses)
        self.timeouts, self.server, self.took, self.now = [], [], list(took), 0.0

    def __call__(self, request, timeout=None):
        self.timeouts.append(timeout)
        self.server.append(request.get_header("X-server-timeout"))
        self.now += self.took.pop(0) if self.took else 0
        return super().__call__(request, timeout)


def flex(responses, took=(), models=("m1", "m2"), **options):
    from vela.research import gemini as module

    http, waits = FlexHttp(responses, took), []
    made = GeminiProposer({"free": FREE, "paid": None}, models=list(models), opener=http, sleep=waits.append,
                          tier=module.FLEX, clock=lambda: http.now, **options)
    return made, http, waits


def test_flex_tier_is_sent_only_when_asked_and_gets_a_longer_wait():
    from vela.research import gemini as module

    http = FlexHttp([answer("tamam")])  # strateji fikirleri: katman alanı yok, bekleme süresi eskisi gibi
    gemini = GeminiProposer({"free": FREE, "paid": None}, models=["m1"], opener=http)
    gemini.ask("soru")
    assert "service_tier" not in http.requests[0]["body"]
    assert http.timeouts == [module.REQUEST_TIMEOUT] and http.server == [None] and "tier" not in gemini.tokens["m1"]
    gemini, http, _ = flex([answer("tamam")])
    assert gemini.ask("soru") == "tamam"
    assert http.requests[0]["body"]["service_tier"] == "flex"  # resmi belgedeki alan ve değer
    assert http.timeouts == [module.FLEX_TIMEOUT] and http.server == [str(module.FLEX_TIMEOUT - module.SERVER_MARGIN)]
    assert gemini.tokens["m1"]["tier"] == "flex" and gemini.tokens["m1"]["requests"] == 1


def test_flex_models_are_the_documented_ones_with_a_known_price():
    from vela.research import cost
    from vela.research import gemini as module

    http = FlexHttp([answer("tamam")])
    GeminiProposer({"free": FREE, "paid": None}, opener=http, tier=module.FLEX).ask("soru")
    assert module.FLEX_MODELS[0] in http.requests[0]["url"]  # model verilmezse Flex'i destekleyenler denenir
    assert module.FLEX_MODELS and all(model in cost.PRICES for model in module.FLEX_MODELS)  # harcama "bilinmiyor" olmasın


def test_refused_flex_request_is_retried_a_few_times_and_never_sent_at_full_price():
    from vela.research import gemini as module
    from vela.research.gemini import Unreachable

    def busy():  # her cevabın gövdesi bir kez okunur
        return http_error(503, {"error": {"code": 503, "message": "The model is overloaded."}})

    full = http_error(429, {"error": {"code": 429, "message": "Resource exhausted.", "status": "RESOURCE_EXHAUSTED"}})
    gemini, http, waits = flex([busy(), full, busy(), answer("gitmemeli")])
    with pytest.raises(Unreachable, match="Flex"):
        gemini.ask("soru")
    assert len(http.requests) == module.FLEX_ATTEMPTS == 3 and waits == [module.FLEX_WAIT, module.FLEX_WAIT * 2]
    assert all(request["body"]["service_tier"] == "flex" for request in http.requests)  # katmansız (tam fiyat) istek yok
    assert gemini.tokens == {}  # cevap gelmedi: harcama yok
    gemini, http, waits = flex([busy(), answer("geldi")])  # kısa süren yoğunluk: aynı katmanda yeniden denenir
    assert gemini.ask("soru") == "geldi" and len(waits) == 1


def test_flex_answer_that_does_not_arrive_in_time_is_not_asked_again():
    from vela.research.gemini import Unreachable

    gemini, http, waits = flex([TimeoutError("timed out"), answer("gitmemeli")])
    with pytest.raises(Unreachable, match="Flex"):
        gemini.ask("soru")
    assert len(http.requests) == 1 and waits == []  # dakikalarca beklenen istek ikinci kez beklenmez
    late = http_error(504, {"error": {"code": 504, "message": "Deadline expired.", "status": "DEADLINE_EXCEEDED"}})
    gemini, http, waits = flex([late, answer("gitmemeli")])  # sunucu kendi süresinde (X-Server-Timeout) cevap üretemedi
    with pytest.raises(Unreachable, match="Flex"):
        gemini.ask("soru")
    assert len(http.requests) == 1 and waits == []


def test_model_that_refuses_the_flex_tier_is_skipped_not_asked_without_it():
    from vela.research.gemini import Unreachable

    def refused():  # her cevabın gövdesi bir kez okunur
        return http_error(400, {"error": {"code": 400, "message": "Service tier 'flex' is not supported for this model."}})

    gemini, http, _ = flex([refused(), answer("ikinci model")])
    assert gemini.ask("soru") == "ikinci model"
    assert [request["url"].split("/models/")[1].split(":")[0] for request in http.requests] == ["m1", "m2"]
    assert http.requests[1]["body"]["service_tier"] == "flex"
    gemini, http, _ = flex([refused(), refused(), answer("gitmemeli")])
    with pytest.raises(Unreachable, match="Flex"):
        gemini.ask("soru")
    assert len(http.requests) == 2  # destekleyen model kalmadı: katmansız istek gönderilmez


def test_time_budget_bounds_every_wait_and_stops_new_requests_when_it_runs_out():
    from vela.research import gemini as module
    from vela.research.gemini import Unreachable

    # 180 sn bütçe: ilk cevap 100 sn, ikincisi 60 sn sürer; kalan 20 sn yeni bir Flex isteğine yetmez
    gemini, http, _ = flex([answer("bir"), answer("iki"), answer("gitmemeli")], took=[100, 60], budget=180)
    assert gemini.ask("soru") == "bir" and gemini.ask("soru") == "iki"
    assert http.timeouts == [180, 80] and http.server == ["175", "75"]
    with pytest.raises(Unreachable, match="süre"):
        gemini.ask("soru")
    assert len(http.requests) == 2 and gemini.waited == 160  # modelde geçen süre özete yazılır
    assert module.BUDGET_MIN > module.SERVER_MARGIN
