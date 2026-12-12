"""G-215: Arayüz English seçiliyken Gemini'nin yazdığı metinler (nedensellik önerisi, ortak neden, "Gemini ile anlat",
strateji yorumu) İngilizce gelsin (Yağız 11.12).

Sayfa her istekte `X-Vela-Dil` başlığıyla dili bildirir (`js/i18n.js`); sunucu bunu isteğin süresince
`ANSWER_LANGUAGE`'a yazar; `GeminiProposer` kurulurken bu dili alır ve Gemini'den o dilde cevap ister. Ağa çıkılmaz.
"""

import io
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import explain
from vela.research.gemini import ANSWER_LANGUAGE, GeminiProposer
from vela.web.answer_language import AnswerLanguage
from vela.web.app import create_app

KEYS = {"free": "ucretsiz-anahtar", "paid": "ucretli-anahtar"}
PROMPT = 'Cevap biçimi: [{"column": "<sütun>", "reason": "<tek cümle Türkçe gerekçe>"}]'


class FakeHttp:
    def __init__(self):
        self.bodies = []

    def __call__(self, request, timeout=None):
        self.bodies.append(json.loads(request.data.decode("utf-8")))
        answer = {"candidates": [{"content": {"parts": [{"text": "[]"}]}}]}
        return io.BytesIO(json.dumps(answer).encode("utf-8"))


def sent(language=None):
    http = FakeHttp()
    GeminiProposer(KEYS, models=["m1"], opener=http, sleep=lambda s: None, language=language).ask(PROMPT)
    return http.bodies[0]


def prompt_of(body):
    return body["contents"][0]["parts"][0]["text"]


def test_english_asks_gemini_to_answer_in_english():
    body = sent("en")
    rule = body["systemInstruction"]["parts"][0]["text"]
    assert "English" in rule and "JSON" in rule  # metin İngilizce; anahtarlar, sütunlar, kodlar aynen
    assert "Türkçe" not in prompt_of(body)  # istemdeki "Türkçe gerekçe" talimatı çelişmesin
    assert "English" in prompt_of(body)


def test_turkish_request_is_unchanged():
    for language in (None, "tr"):
        body = sent(language)
        assert "systemInstruction" not in body
        assert prompt_of(body) == PROMPT


def test_language_comes_from_the_request_when_not_given():
    token = ANSWER_LANGUAGE.set("en")
    try:
        assert "systemInstruction" in sent()
    finally:
        ANSWER_LANGUAGE.reset(token)
    assert "systemInstruction" not in sent()


def test_header_sets_the_language_for_the_request_only():
    app = FastAPI()
    app.add_middleware(AnswerLanguage)

    @app.get("/dil")
    def language() -> str:  # eşzamanlı uç (iş parçacığında çalışır), Gemini uçları gibi
        return ANSWER_LANGUAGE.get()

    client = TestClient(app)
    assert client.get("/dil", headers={"X-Vela-Dil": "en"}).json() == "en"
    assert client.get("/dil").json() == "tr"
    assert client.get("/dil", headers={"X-Vela-Dil": "fr"}).json() == "tr"  # bilinmeyen dil: Türkçe
    assert ANSWER_LANGUAGE.get() == "tr"


def test_app_reads_the_language_header():
    app = create_app(source=lambda *a, **k: None)
    assert any(item.cls is AnswerLanguage for item in app.user_middleware)


def test_number_check_accepts_english_number_style():
    from test_causal_explain import LABELS, _result

    allowed = explain.allowed_numbers(_result(), LABELS)
    text = "The path happened 15.9% of the time (base rate 10.2%) in 328 events; 16 percent overall, p 0.002."
    assert explain.unknown_numbers(text, allowed) == []
    assert explain.unknown_numbers("It happened in 2,000 events.", allowed) == []
    assert explain.unknown_numbers("Probability 73%, in 500 events.", allowed) == ["73", "500"]


# --- G-450: Almanca (Deutsch) ------------------------------------------------------------------------------------------


def test_german_asks_gemini_to_answer_in_german():
    body = sent("de")
    rule = body["systemInstruction"]["parts"][0]["text"]
    assert "German" in rule and "Deutsch" in rule and "JSON" in rule
    assert "Türkçe" not in prompt_of(body)  # "Türkçe gerekçe" talimatı Almancayla çelişmesin
    assert "Deutsch" in prompt_of(body)


def test_german_header_sets_german_for_the_request():
    app = FastAPI()
    app.add_middleware(AnswerLanguage)

    @app.get("/dil")
    def language() -> str:
        return ANSWER_LANGUAGE.get()

    client = TestClient(app)
    assert client.get("/dil", headers={"X-Vela-Dil": "de"}).json() == "de"
    assert client.get("/dil", headers={"X-Vela-Dil": "fr"}).json() == "tr"  # bilinmeyen dil: Türkçe


def test_number_check_accepts_german_number_style():
    from test_causal_explain import LABELS, _result

    allowed = explain.allowed_numbers(_result(), LABELS)
    text = "Der Pfad trat in 15,9 % der Fälle ein (Basisrate 10,2 %) bei 328 Ereignissen; p 0,002."
    assert explain.unknown_numbers(text, allowed) == []
    assert explain.unknown_numbers("Wahrscheinlichkeit 73 %, bei 500 Ereignissen.", allowed) == ["73", "500"]
