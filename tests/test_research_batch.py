"""G-815 (Yağız 18.12): Gemini Batch API istemcisi. Yarı fiyat; iş gönderilir, sonucu sonraki çalışmalar toplar. Ağ sahte.

Biçimler resmi belgeden (ai.google.dev/gemini-api/docs/batch-api, okundu 19.12.2026): işin durumu iki ayrı biçimde
gösteriliyor (`state` + `dest`, ya da `metadata.state` + `response`); istemci ikisini de okur."""

import io
import json

import pytest

from test_research_gemini import CAP, FREE, answer, http_error
from vela.research import batch
from vela.research.gemini import ModelError, QuotaExhausted

NAME = "batches/abc-123"
SCHEMA = {"type": "array"}


class Http:
    """Sırayla verilen cevapları döndürür (sözlük → JSON, bayt → dosya içeriği, hata → yükselir); istekleri saklar.
    Durum sorgusu gövdesizdir (GET)."""

    def __init__(self, responses):
        self.responses, self.requests = list(responses), []

    def __call__(self, request, timeout=None):
        self.requests.append({"url": request.full_url, "key": request.get_header("X-goog-api-key"),
                              "body": json.loads(request.data.decode("utf-8")) if request.data else None})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return io.BytesIO(item if isinstance(item, bytes) else json.dumps(item).encode("utf-8"))


def client(responses):
    http = Http(responses)
    return batch.Client(FREE, "m1", opener=http, output_tokens=32768, thinking="low"), http


def test_send_posts_inline_requests_with_their_keys_and_returns_the_job_name():
    made, http = client([{"name": NAME, "metadata": {"state": "JOB_STATE_PENDING"}}])
    assert made.send([("g0", "birinci istem", SCHEMA), ("g1", "ikinci istem", SCHEMA)], "wiki 2005") == NAME
    (request,) = http.requests
    assert request["url"].endswith("/v1beta/models/m1:batchGenerateContent") and request["key"] == FREE
    sent = request["body"]["batch"]
    assert sent["display_name"] == "wiki 2005"
    first, second = sent["input_config"]["requests"]["requests"]
    assert first["metadata"] == {"key": "g0"} and second["metadata"] == {"key": "g1"}
    assert first["request"]["contents"][0]["parts"][0]["text"] == "birinci istem"
    config = first["request"]["generationConfig"]  # eşzamanlı istekle aynı gövde: çıktı sınırı, düşünme, JSON şeması
    assert config["maxOutputTokens"] == 32768 and config["thinkingConfig"] == {"thinkingLevel": "low"}
    assert config["responseJsonSchema"] == SCHEMA and "service_tier" not in first["request"]


def test_look_reads_both_documented_shapes_of_a_finished_job():
    usage = {"promptTokenCount": 10, "candidatesTokenCount": 5}
    lines = [{"response": answer("[1]"), "metadata": {"key": "g0"}},
             {"error": {"code": 3, "message": "bozuk istek"}, "metadata": {"key": "g1"}}]
    flat = {"name": NAME, "state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": lines}}
    nested = {"name": NAME, "done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"},
              "response": {"inlinedResponses": {"inlinedResponses": lines}}}
    for shape in (flat, nested):
        made, http = client([shape])
        found = made.look(NAME, ["g0", "g1"])
        assert http.requests[0]["url"].endswith("/v1beta/" + NAME) and http.requests[0]["key"] == FREE
        assert found["state"] == "JOB_STATE_SUCCEEDED" and found["done"] is True and found["error"] == ""
        assert found["answers"]["g0"] == {"text": "[1]", "finish": "", "counts": usage}  # düşünce parçası metne girmez
        assert "bozuk istek" in found["answers"]["g1"]["error"]
    # anahtar taşımayan cevaplar gönderilen sırayla eşlenir
    made, _ = client([{"state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": [{"response": answer("[2]")}]}}])
    assert made.look(NAME, ["g7"])["answers"]["g7"]["text"] == "[2]"


def test_finished_job_is_recognised_by_the_end_of_its_state_and_by_the_done_flag():
    """Belge durumları `JOB_STATE_…` yazıyor; canlı cevap başka önekle (`BATCH_STATE_…`) ya da sadece `done` ile
    gelirse iş sonsuza dek "sürüyor" görünmesin: parası ödenmiş cevap toplanamazdı."""
    lines = [{"response": answer("[1]"), "metadata": {"key": "g0"}}]
    made, _ = client([{"done": True, "metadata": {"state": "BATCH_STATE_SUCCEEDED"},
                       "response": {"inlinedResponses": {"inlinedResponses": lines}}}])
    found = made.look(NAME, ["g0"])
    assert found["state"] == "JOB_STATE_SUCCEEDED" and found["done"] is True and found["answers"]["g0"]["text"] == "[1]"
    made, _ = client([{"state": "BATCH_STATE_RUNNING"}])
    assert made.look(NAME, ["g0"]) == {"state": "JOB_STATE_RUNNING", "done": False, "answers": {}, "error": ""}
    made, _ = client([{"done": True, "metadata": {"state": "YENI_BIR_DURUM"}, "response": {"inlinedResponses": lines}}])
    found = made.look(NAME, ["g0"])  # bilinmeyen durum ama bitmiş: cevapları okunur, durum olduğu gibi bildirilir
    assert found["state"] == "YENI_BIR_DURUM" and found["done"] is True and found["answers"]["g0"]["text"] == "[1]"


def test_look_downloads_the_result_file_when_the_answers_are_not_inline():
    rows = [{"key": "g1", "response": answer("[b]")}, {"key": "g0", "error": {"message": "olmadı"}}]
    made, http = client([{"state": "JOB_STATE_SUCCEEDED", "dest": {"fileName": "files/batch-xyz"}},
                         "\n".join(json.dumps(row) for row in rows).encode("utf-8")])
    found = made.look(NAME, ["g0", "g1"])
    assert http.requests[1]["url"].endswith("/download/v1beta/files/batch-xyz:download?alt=media")
    assert http.requests[1]["key"] == FREE
    assert found["answers"]["g1"]["text"] == "[b]" and "olmadı" in found["answers"]["g0"]["error"]


def test_succeeded_job_whose_answers_cannot_be_found_is_an_error_not_an_empty_result():
    """Biten işin cevap yeri okunamıyorsa (beklenmeyen biçim ya da dosya adı) iş "cevapsız bitti" sayılmaz: çağıran işi
    listeden çıkarır, parası ödenmiş cevaplar kaybolurdu."""
    for shape in ({"state": "JOB_STATE_SUCCEEDED"}, {"state": "JOB_STATE_SUCCEEDED", "dest": {"fileName": "files/../x"}},
                  {"done": True, "metadata": {"state": "JOB_STATE_SUCCEEDED"}, "response": {"yeniAlan": []}}):
        made, http = client([shape])
        with pytest.raises(ModelError, match="cevap yeri"):
            made.look(NAME, ["g0"])
        assert len(http.requests) == 1  # şüpheli dosya adı adrese girmez


def test_result_file_that_is_gone_counts_as_a_missing_job():
    made, _ = client([{"state": "JOB_STATE_SUCCEEDED", "dest": {"fileName": "files/batch-xyz"}},
                      http_error(404, {"error": {"code": 404, "message": "File not found."}})])
    gone = made.look(NAME, ["g0"])  # sonuç dosyası silinmiş (saklama süresi geçmiş): iş listede sonsuza dek kalmasın
    assert gone["state"] == batch.MISSING and gone["done"] is True and gone["answers"] == {}


def test_answer_without_text_still_carries_its_token_counts():
    usage = {"promptTokenCount": 900, "candidatesTokenCount": 0}
    lines = [{"response": {"candidates": [], "usageMetadata": usage}, "metadata": {"key": "g0"}}]
    made, _ = client([{"state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": lines}}])
    found = made.look(NAME, ["g0"])["answers"]["g0"]  # engellenen ya da boş cevap da ücretlenir: deftere girmeli
    assert "text" not in found and "cevap gelmedi" in found["error"] and found["counts"] == usage
    assert batch.tokens("m1", [found])["m1"]["input"] == 900


def test_unfinished_job_has_no_answers_and_a_dead_job_says_why():
    made, _ = client([{"name": NAME, "metadata": {"state": "JOB_STATE_RUNNING"}},
                      {"name": NAME, "state": "JOB_STATE_EXPIRED"},
                      {"name": NAME, "state": "JOB_STATE_FAILED", "error": {"code": 13, "message": "iç hata"}}])
    running = made.look(NAME, ["g0"])
    assert running == {"state": "JOB_STATE_RUNNING", "done": False, "answers": {}, "error": ""}
    expired = made.look(NAME, ["g0"])
    assert expired["done"] is True and expired["answers"] == {}  # süresi dolan işin sonucu olmaz (belge)
    failed = made.look(NAME, ["g0"])
    assert failed["done"] is True and "iç hata" in failed["error"]


def test_refused_submission_is_named_and_not_retried():
    made, http = client([http_error(429, CAP)])
    with pytest.raises(QuotaExhausted, match="harcama sınırı"):
        made.send([("g0", "istem", SCHEMA)], "iş")
    assert len(http.requests) == 1
    full = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Enqueued token limit exceeded."}}
    made, http = client([http_error(429, full)])
    with pytest.raises(QuotaExhausted, match="sıra"):  # sıradaki belirteç sınırı: önceki işler bitince yer açılır
        made.send([("g0", "istem", SCHEMA)], "iş")
    made, http = client([http_error(400, {"error": {"message": "bozuk gövde"}})])
    with pytest.raises(ModelError, match="HTTP 400"):
        made.send([("g0", "istem", SCHEMA)], "iş")


def test_job_name_is_checked_before_it_goes_into_an_address():
    made, http = client([])
    for name in ("../models/x", "batches/abc?key=1", "https://kotu.example/batches/1", ""):
        with pytest.raises(ValueError, match="iş adı"):  # durum dosyası veridir: adresi o belirlemez
            made.look(name, [])
    assert http.requests == []


def test_bad_job_name_has_its_own_error_type_but_an_unparsable_status_does_not():
    made, _ = client([b"<html>ge\xc3\xa7ici hata</html>"])
    with pytest.raises(batch.BadName):  # kalıcı: çağıran işi ölü sayar, satırlarını yeniden gönderir
        made.look("batches/abc?key=1", [])
    with pytest.raises(ValueError) as caught:  # geçici (bozuk gövde): çağıran işi listede tutar, sonra yeniden sorar
        made.look(NAME, [])
    assert not isinstance(caught.value, batch.BadName)


def test_requests_that_would_not_fit_in_one_inline_job_are_refused_before_sending(monkeypatch):
    monkeypatch.setattr(batch, "MAX_BYTES", 300)
    made, http = client([])
    with pytest.raises(ValueError, match="sığmıyor"):
        made.send([("g0", "x" * 400, None)], "iş")
    assert http.requests == []


def test_missing_job_counts_as_finished_without_answers():
    made, _ = client([http_error(404, {"error": {"code": 404, "message": "Requested entity was not found."}})])
    gone = made.look(NAME, ["g0"])  # silinmiş ya da saklama süresi geçmiş iş: günler sonsuza dek beklemesin
    assert gone["state"] == batch.MISSING and gone["done"] is True and gone["answers"] == {} and "bulunamadı" in gone["error"]


def test_tokens_of_answered_requests_are_priced_at_the_batch_factor(monkeypatch):
    from vela.research import cost, spend

    monkeypatch.setattr(cost, "PRICES", {"m1": [(None, 1.0, 4.0)]})
    answers = [{"text": "[]", "finish": "", "counts": {"promptTokenCount": 600_000, "candidatesTokenCount": 100_000,
                                                      "thoughtsTokenCount": 25_000}},
               {"text": "[]", "finish": "", "counts": {"promptTokenCount": 400_000, "candidatesTokenCount": 100_000,
                                                      "thoughtsTokenCount": 25_000}},
               {"error": "cevap yok"}]  # cevapsız istek sayılmaz
    used = batch.tokens("m1", answers)
    assert used == {"m1": {"model": "m1", "paid": True, "requests": 2, "input": 1_000_000, "output": 200_000,
                           "thoughts": 50_000, "tier": "batch"}}
    assert cost.TIERS["batch"] == 0.5
    (row,) = spend.rows([used], "wikipedia", "2026-12-19T08:00:00Z")
    assert row["tier"] == "batch" and row["usd"] == 1.0  # standart 1 $ + 1 $ = 2 $'ın yarısı
    assert batch.tokens("m1", [{"error": "x"}]) == {}
