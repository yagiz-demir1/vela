"""G-650: Tarayıcı'da yazıyla tarif edilen taramayı formüle çevirme (sahte model; ağa çıkılmaz)."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.scan import natural
from vela.web.app import create_app

SECTORS = ["Banka", "Enerji", "Sigorta"]
UNIVERSES = ["BIST30", "BIST100", "Emtia"]


def answer(formula, sector="", universe="", unsupported=(), explanation="Açıklama"):
    return json.dumps({"formula": formula, "sector": sector, "universe": universe, "explanation": explanation,
                       "unsupported": list(unsupported)})


class FakeModel:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []
        self.schemas = []

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        self.schemas.append(schema)
        return self.answers.pop(0)


def translate(model, text="hacmi artan, RSI 30 altı bankalar"):
    return natural.translate(text, model, sectors=SECTORS, universes=UNIVERSES)


def test_valid_answer_gives_formula_sector_and_universe():
    model = FakeModel(answer("volume > 1.5 * sma(volume, 20) and rsi(close, 14) < 30", "banka", "BIST100",
                             explanation="Hacim 20 günlük ortalamanın 1,5 katı ve RSI 30 altı."))
    result = translate(model)
    assert result["formula"] == "volume > 1.5 * sma(volume, 20) and rsi(close, 14) < 30"
    assert result["sector"] == "Banka" and result["universe"] == "BIST100"  # büyük-küçük harf listeye göre
    assert result["explanation"].startswith("Hacim") and result["unsupported"] == [] and result["attempts"] == 1
    assert model.schemas[0] == natural.SCHEMA  # JSON modunda istenir


def test_prompt_has_request_functions_presets_sectors_and_universes():
    model = FakeModel(answer("close > 0"))
    translate(model, "fiyatı 200 günlük ortalamanın üstünde bankalar")
    prompt = model.prompts[0]
    assert "fiyatı 200 günlük ortalamanın üstünde bankalar" in prompt
    for text in ("crosses_above(a, b)", "- macd(fast=12, slow=26, signal=9)", "- fk()", "fk_yuzdelik",
                 "Fiyat ortalamanın üstünde → close > sma(close, 200)", "Banka, Enerji, Sigorta",
                 "BIST30, BIST100, Emtia"):
        assert text in prompt, text


@pytest.mark.parametrize("bad, error", [
    ("close + 1", "mantıksal"),                                  # sayı verir, koşul değil
    ("close == 5", "İzin verilmeyen karşılaştırma"),             # dilde == yok
    ('macd(12, 26, 9, column="yok") > 0', "bilinmeyen sütun"),  # sahte tabloda hesaplanamaz
    ("import os", "Sözdizimi"),
    ("hacim > 5", "Bilinmeyen ad"),
])
def test_invalid_formula_is_sent_back_once_then_fixed(bad, error):
    model = FakeModel(answer(bad), answer("rsi(close, 14) < 30"))
    result = translate(model)
    assert result["formula"] == "rsi(close, 14) < 30" and result["attempts"] == 2
    assert len(model.prompts) == 2
    assert f"Formül: {bad}" in model.prompts[1] and error.lower() in model.prompts[1].lower()


def test_still_invalid_after_repair_is_rejected():
    model = FakeModel(answer("close + 1"), answer("close * 2"))
    with pytest.raises(ValueError, match="geçerli bir formül üretemedi.*close \\* 2"):
        translate(model)
    assert len(model.prompts) == natural.ATTEMPTS == 2


def test_non_json_answer_counts_as_a_failed_attempt():
    model = FakeModel("Üzgünüm, anlayamadım.", "```json\n" + answer("close > sma(close, 50)") + "\n```")
    assert translate(model)["formula"] == "close > sma(close, 50)"


def test_unknown_sector_and_universe_are_dropped_and_reported():
    model = FakeModel(answer("close > 0", "Kripto", "NASDAQ5000", ["yabancı payı artan"]))
    result = translate(model)
    assert result["sector"] == "" and result["universe"] == ""
    assert result["unsupported"] == ["yabancı payı artan", "Sektör: Kripto"]


def test_formulas_with_fundamentals_and_macro_are_checked_without_data():
    # Finansal oran, makro ve endeks verisi sahte tabloda yok: sadece yapı denetlenir, tarama hesaplar.
    for formula in ("fk() < 10 and pddd_yuzdelik() < 25", "faiz_try() > 30", "goreli_guc() > 0"):
        natural.check_formula(formula)
    with pytest.raises(ValueError, match="mantıksal"):
        natural.check_formula("fk() + 1")


@pytest.mark.parametrize("text", ["", "   ", "x" * (natural.MAX_TEXT + 1)])
def test_empty_or_too_long_text_is_rejected_without_calling_the_model(text):
    model = FakeModel()
    with pytest.raises(ValueError):
        translate(model, text)
    assert model.prompts == []


# --- API --------------------------------------------------------------------------------------------------------------

def source(ticker, start, end):
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=300, name="date")
    close = pd.Series(100 + 0.1 * np.arange(300), index=index)
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})


MODEL = FakeModel()


@pytest.fixture
def client(tmp_path):
    MODEL.answers.clear()
    MODEL.prompts.clear()
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", scan_ask=lambda: MODEL))


def test_api_translates_text(client):
    MODEL.answers.append(answer("rsi(close, 14) < 30", "Banka", "BIST30"))
    response = client.post("/api/scan/natural", json={"text": "RSI 30 altı bankalar"})
    assert response.status_code == 200
    data = response.json()
    assert data["formula"] == "rsi(close, 14) < 30" and data["sector"] == "Banka" and data["universe"] == "BIST30"
    assert "Banka" in MODEL.prompts[0].split("Sektörler")[1]


def test_api_rejects_invalid_formula_with_400(client):
    MODEL.answers.extend([answer("close + 1"), answer("close + 2")])
    response = client.post("/api/scan/natural", json={"text": "bir şey"})
    assert response.status_code == 400 and "geçerli bir formül üretemedi" in response.json()["detail"]


def test_api_without_gemini_key_says_where_to_write_it(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_UCRETLI_API_KEY", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"))
    response = client.post("/api/scan/natural", json={"text": "RSI 30 altı"})
    assert response.status_code == 400 and "Ayarlar → Entegrasyon" in response.json()["detail"]  # G-920: dosya yerine Ayarlar


def test_api_lists_sectors_and_filters_scan_by_sector(client):
    sectors = client.get("/api/scan/sectors").json()["sectors"]
    assert "Banka" in sectors and sectors == sorted(sectors)
    everyone = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30"}).json()
    banks = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30", "sector": "Banka"}).json()
    assert 0 < banks["total"] < everyone["total"] and banks["sector"] == "Banka"
    assert {row["symbol"] for row in banks["results"]} <= {"AKBNK.IS", "GARAN.IS", "ISCTR.IS", "YKBNK.IS",
                                                           "VAKBN.IS", "HALKB.IS", "TSKB.IS", "SKBNK.IS"}
    empty = client.get("/api/scan", params={"condition": "close > 0", "universe": "Emtia", "sector": "Banka"})
    assert empty.status_code == 400 and "bu sektörde hisse yok" in empty.json()["detail"]
