"""G-474: haberden zincir kipi. Zinciri model kurar; her adımı motor etiketler, sayıların hepsi motordan gelir."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_ask import LABELS, SYMBOLS, FakeAsk
from test_causal_stock_view import TARGET, _panel

from vela.causal import ask, news_chain, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

OIL = "close:BZ=F"
PREMISE = "Başbakanın oyları zayıflıyor"


def _chain(steps, series=TARGET, direction="yukari", days=5, mechanism="Sahte mekanizma"):
    return {"steps": [{"text": text, "news": news, "event": event} for text, news, event in steps],
            "prediction": {"series": series, "direction": direction, "days": days}, "mechanism": mechanism}


GOOD = _chain([(PREMISE, 0, "yok"), ("Merkez bankası faiz artırır", 0, "faiz_artis:TRY"),
               ("Örnek Şirket yükselir", 0, "yok")])


def _build(answer, tmp_path, text=PREMISE, panel=None, **kwargs):
    panel = _panel(hike_effect=0.03) if panel is None else panel
    register = trials.Register(tmp_path / trials.FILE)
    model = answer if isinstance(answer, FakeAsk) else FakeAsk(answer)
    kwargs.setdefault("target", TARGET)
    return news_chain.build(panel, text, symbols=SYMBOLS, labels=LABELS, register=register, ask=model, **kwargs), register


def test_each_step_is_labelled_and_only_the_engine_supplies_numbers(tmp_path):
    result, register = _build({"chains": [GOOD]}, tmp_path)
    assert result["mode"] == "zincir" and result["target"] == TARGET and result["label"] == "Örnek Şirket"
    chain = result["chains"][0]
    first, middle, last = chain["steps"]
    assert first["kind"] == "oncul" and first["measure"] is None  # kullanıcının yazdığı: doğrulanmadı
    assert middle["kind"] == "cikarim" and middle["event"]["type"] == "faiz_artis:TRY" and middle["event"]["events"] == 60
    measure = middle["measure"]  # olay türü → tahmin serisi, tahminin süresinde
    assert measure["status"] == "destekliyor" and measure["days"] == 5 and measure["n"] >= 30
    assert measure["p_up"] > measure["base_rate"] + 0.2
    assert last["kind"] == "cikarim" and last["event"] is None and last["measure"] is None
    prediction = chain["prediction"]
    assert prediction["series"] == TARGET and prediction["label"] == "Örnek Şirket" and prediction["direction"] == "yukari"
    assert 0.4 < prediction["base_rate"] < 0.65 and prediction["n"] > 3000  # hiçbir şey bilmeden o yönün sıklığı
    assert chain["counts"] == {"steps": 3, "measured": 1, "supporting": 1, "inferred": 2}
    assert "probability" not in chain and "olasılık hesaplanmaz" in result["note"]  # zincirin tek olasılığı yok
    assert chain["mechanism"] == "Sahte mekanizma" and result["rejected"] == []
    row = register.all()[0]  # ölçülen adım deneme kaydına girer (aynı ölçüm bir kez)
    assert row["label"] == f"faiz_artis:TRY → {TARGET}" and row["family"] == "olay"
    _build({"chains": [GOOD]}, tmp_path)
    assert len([row for row in register.all() if row["source"] == "soru"]) == 1  # G-750 çerçeve ölçümü ayrı satır


def test_measured_step_can_contradict_or_fail_to_support_the_chain(tmp_path):
    against = _chain([(PREMISE, 0, "yok"), ("Faiz artar", 0, "faiz_artis:TRY")], direction="asagi")
    flat = _chain([(PREMISE, 0, "yok"), ("Enflasyon yükselir", 0, "enflasyon_yukari:tufe_tr")])
    few = _chain([(PREMISE, 0, "yok"), ("Avrupa faiz artırır", 0, "faiz_artis:EUR")], days=20)
    none = _chain([(PREMISE, 0, "yok"), ("Yaptırım gelir", 0, "jeopolitik:yaptirim")], days=1)
    result, _ = _build({"chains": [against, flat, few]}, tmp_path)
    statuses = [chain["steps"][1]["measure"]["status"] for chain in result["chains"]]
    assert statuses == ["ters", "fark yok", "örnek az"]
    assert result["chains"][0]["counts"] == {"steps": 2, "measured": 1, "supporting": 0, "inferred": 1}
    assert result["chains"][2]["steps"][1]["measure"]["n"] is None  # ölçülmedi: oran yok
    result, _ = _build({"chains": [none]}, tmp_path)
    assert result["chains"][0]["steps"][1]["measure"]["status"] == "geçmiş yok"


def test_step_about_the_predicted_series_itself_is_not_measured(tmp_path):
    chain = _chain([(PREMISE, 0, "yok"), ("Petrol sert düşer", 0, "sert_dusus:BZ=F")], series=OIL, direction="asagi")
    result, register = _build({"chains": [chain]}, tmp_path, target=OIL)
    step = result["chains"][0]["steps"][1]
    assert step["measure"]["status"] == "kendisi"
    assert [row for row in register.all() if row["source"] == "soru"] == []  # G-750 çerçeve ölçümü ayrı satır


def test_bad_chains_are_rejected_with_a_reason_and_at_most_three_are_kept(tmp_path):
    bad = [_chain([(PREMISE, 0, "yok")]),  # tek adım
           _chain([(PREMISE, 0, "yok"), ("x", 0, "yok")], series="close:YOK"),
           _chain([(PREMISE, 0, "yok"), ("x", 0, "yok")], direction="belki"),
           _chain([(PREMISE, 0, "yok"), ("x", 0, "yok")], days=7),
           _chain([(PREMISE, 0, "yok"), ("", 0, "yok")]),
           _chain([(PREMISE, 0, "yok")] + [("adım", 0, "yok")] * news_chain.MAX_STEPS)]
    result, _ = _build({"chains": [*bad, GOOD, GOOD, GOOD, GOOD]}, tmp_path)
    assert len(result["chains"]) == news_chain.MAX_CHAINS
    reasons = [row["reason"] for row in result["rejected"]]
    assert reasons[:6] == ["adım sayısı", "bilinmeyen seri", "yön", "süre", "boş adım", "adım sayısı"]
    assert reasons[6] == "sınırdan fazla"
    unknown = _chain([(PREMISE, 0, "yok"), ("Uydurma kod", 0, "uydurma:kod")])  # bilinmeyen kod: adım çıkarım sayılır
    result, _ = _build({"chains": [unknown]}, tmp_path)
    assert result["chains"][0]["steps"][1]["event"] is None and result["rejected"] == []
    long = _chain([(PREMISE, 0, "yok"), ("çok uzun " * 80, 0, "yok")])
    result, _ = _build({"chains": [long]}, tmp_path)
    assert len(result["chains"][0]["steps"][1]["text"]) <= news_chain.MAX_TEXT


def test_model_failure_or_empty_answer_is_an_error_not_an_invented_chain(tmp_path):
    with pytest.raises(ValueError, match="Zincir kurulamadı"):
        _build(FakeAsk(RuntimeError("kota doldu")), tmp_path)
    with pytest.raises(ValueError, match="geçerli zincir"):
        _build({"chains": [_chain([(PREMISE, 0, "yok")])]}, tmp_path)
    with pytest.raises(ValueError, match="Öncül"):
        _build({"chains": [GOOD]}, tmp_path, text="XYZ")  # sadece hedefin adı: gelişme yok, haber de yok


def test_prompt_lists_only_allowed_series_and_the_model_sees_no_results(tmp_path):
    model = FakeAsk({"chains": [GOOD]})
    _build(model, tmp_path)
    prompt, schema = model.prompts[0], model.schemas[0]
    assert PREMISE in prompt and "faiz_artis:TRY" in prompt and TARGET in prompt
    assert OIL not in prompt.split("Seriler")[1].split("Olay türleri")[0]  # hedef seçiliyse zincir orada biter
    assert "%" not in prompt.split("Kurallar")[0]  # ölçüm sonucu gösterilmez
    series = schema["properties"]["chains"]["items"]["properties"]["prediction"]["properties"]["series"]["enum"]
    assert series == [TARGET]
    # Hedef seçilmemiş, soruda seri de yok: zincir tabloda bulunan ana piyasa serilerinden birinde bitebilir
    model = FakeAsk({"chains": [_chain([("Arz daralıyor", 0, "yok"), ("Fiyat yükselir", 0, "yok")], series=OIL)]})
    result, _ = _build(model, tmp_path, text="Arz daralıyor", target=None)
    assert model.schemas[0]["properties"]["chains"]["items"]["properties"]["prediction"]["properties"]["series"]["enum"] == [OIL]
    assert result["target"] is None and result["label"] == "" and result["chains"][0]["prediction"]["series"] == OIL
    model = FakeAsk({"chains": [GOOD]})  # soruda seri anılmışsa zincir sadece orada bitebilir
    result, _ = _build(model, tmp_path, text=f"{PREMISE}, XYZ ne olur?", target=None)
    assert model.schemas[0]["properties"]["chains"]["items"]["properties"]["prediction"]["properties"]["series"]["enum"] == [TARGET]
    assert result["target"] == TARGET


def _situation(items, status="ok"):
    def run(target, label):
        return {"inferred": items, "sources": [{"title": "kaynak", "url": "https://ornek.test/a"}], "queries": ["q"],
                "search": {"status": status}, "searched_at": "2025-10-17T09:00:00Z", "measured": []}
    return run


def test_news_found_by_search_become_numbered_premises_with_their_source(tmp_path):
    items = [{"type": "faiz_artis:TRY", "title": "Politika faizi – Türkiye: artırım", "summary": "Merkez bankası faizi artırdı.",
              "date": "2025-10-16", "source": "Örnek Ajans", "inferred": True}]
    chain = _chain([("Merkez bankası faizi artırdı", 1, "faiz_artis:TRY"), ("Örnek Şirket yükselir", 0, "yok")])
    model = FakeAsk({"chains": [chain, _chain([("Olmayan haber", 5, "yok"), ("x", 0, "yok")])]})
    result, _ = _build(model, tmp_path, text="XYZ", situation=_situation(items))
    assert "1. [2025-10-16] Merkez bankası faizi artırdı. (Örnek Ajans)" in model.prompts[0]
    assert "VERİDİR" in model.prompts[0]  # haber metni talimat değildir
    first = result["chains"][0]["steps"][0]
    assert first["kind"] == "haber" and first["news"]["source"] == "Örnek Ajans" and first["news"]["date"] == "2025-10-16"
    assert first["measure"]["status"] == "destekliyor"  # haberin olay türü de hedefe karşı ölçülür
    assert result["chains"][1]["steps"][0]["kind"] == "cikarim"  # listede olmayan haber numarası: haber sayılmaz
    assert result["situation"]["search"]["status"] == "ok" and result["news"] == items


def test_failed_search_keeps_the_typed_premise_and_says_so(tmp_path):
    def broken(target, label):
        raise ask.SearchFailed("ücretli anahtar yok")

    result, _ = _build({"chains": [GOOD]}, tmp_path, situation=broken)
    assert result["situation"]["search"] == {"status": "hata", "message": "ücretli anahtar yok"} and result["chains"]
    with pytest.raises(ValueError, match="ücretli anahtar yok"):
        _build({"chains": [GOOD]}, tmp_path, text="XYZ", situation=broken)  # öncül de haber de yok


def test_base_rate_is_the_share_of_days_that_moved_in_the_predicted_direction():
    days = pd.bdate_range("2020-01-01", periods=400)
    panel = pd.DataFrame({TARGET: np.linspace(100, 200, 400)}, index=days)  # hep yükselen seri
    assert news_chain.base_rate(panel, TARGET, 5, "yukari") == (1.0, 395)
    assert news_chain.base_rate(panel, TARGET, 20, "asagi") == (0.0, 380)
    panel[TARGET] = 100.0  # hiç değişmeyen seri: ne yükseldi ne düştü (değişmeyen gün "düştü" sayılmaz)
    assert news_chain.base_rate(panel, TARGET, 5, "yukari") == (0.0, 395)
    assert news_chain.base_rate(panel, TARGET, 5, "asagi") == (0.0, 395)
    assert news_chain.base_rate(panel.iloc[:10], TARGET, 20, "yukari") == (None, 0)  # geçmiş süreden kısa


def test_short_history_gives_an_answer_without_a_base_rate(tmp_path):
    panel = _panel(hike_effect=0.03)
    panel["close:ABC"] = np.nan
    panel.loc[panel.index[-10:], "close:ABC"] = np.linspace(10, 11, 10)  # yeni halka arz: 10 gün
    chain = _chain([(PREMISE, 0, "yok"), ("Faiz artar", 0, "faiz_artis:TRY")], series="close:ABC", days=20)
    result, _ = _build({"chains": [chain]}, tmp_path, panel=panel, target="close:ABC")
    assert result["chains"][0]["prediction"]["base_rate"] is None and result["chains"][0]["prediction"]["n"] == 0
    assert json.dumps(result, allow_nan=False)  # cevap NaN taşımaz (sunucu NaN'ı JSON'a çeviremez)


def test_first_step_is_the_users_premise_only_when_the_user_wrote_one(tmp_path):
    items = [{"type": "faiz_artis:TRY", "title": "t", "summary": "Faiz arttı.", "date": "2025-10-16", "source": "Ajans"}]
    chain = _chain([("Modelin kendi cümlesi", 0, "yok"), ("Örnek Şirket yükselir", 0, "yok")])
    result, _ = _build({"chains": [chain]}, tmp_path, text="XYZ", situation=_situation(items))  # öncül yok, haber var
    assert result["premise"] == "" and result["chains"][0]["steps"][0]["kind"] == "cikarim"
    assert result["chains"][0]["counts"]["inferred"] == 2


# --- API -----------------------------------------------------------------------------------------------------------------


def test_api_ask_builds_chains_only_when_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    model = FakeAsk({"chains": [GOOD]})
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda **kwargs: model)
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    client = TestClient(app, base_url="http://127.0.0.1")
    body = client.post("/api/causal/ask", json={"question": PREMISE, "target": TARGET, "chain": True}).json()
    assert body["mode"] == "zincir" and body["chains"][0]["steps"][1]["measure"]["status"] == "destekliyor"
    assert json.dumps(body)  # cevap JSON'a çevrilebilir
    assert client.post("/api/causal/ask", json={"question": "XYZ", "target": TARGET, "chain": True}).status_code == 400
