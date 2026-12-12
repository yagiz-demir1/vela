"""G-424: tek soru kutusu. Soru → kip (olay / hisse / durum) + hedef + olay türleri; sayılar motordan gelir."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_stock_view import TARGET, _panel

from vela.causal import ask, events, stock_view, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

SYMBOLS = pd.DataFrame({"symbol": ["XYZ", "BZ=F", "ABC"], "exchange": ["BIST", "ICE", "BIST"],
                        "sector": ["Banka", "", "Banka"], "asset_class": ["hisse", "emtia", "hisse"],
                        "name": ["Örnek Şirket", "Brent petrol (vadeli)", "Başka Şirket"]})
LABELS = {TARGET: "Örnek Şirket", "close:BZ=F": "Brent petrol (vadeli)"}


class FakeAsk:
    def __init__(self, answer):
        self.answer, self.prompts, self.schemas = answer, [], []

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        self.schemas.append(schema)
        if isinstance(self.answer, Exception):
            raise self.answer
        return json.dumps(self.answer)


def _answer(text, tmp_path, panel=None, **kwargs):
    panel = _panel(hike_effect=0.03) if panel is None else panel
    register = trials.Register(tmp_path / trials.FILE)
    return ask.answer(panel, text, symbols=SYMBOLS, labels=LABELS, register=register, **kwargs), register


# --- hedef bulma ---------------------------------------------------------------------------------------------------------


def test_target_is_found_by_uppercase_code_or_full_name():
    panel = _panel()
    assert ask.mentioned(panel, "XYZ ne olur?", SYMBOLS, LABELS) == [TARGET]
    assert ask.mentioned(panel, "örnek şirket ne olur?", SYMBOLS, LABELS) == [TARGET]
    assert ask.mentioned(panel, "xyz ne olur?", SYMBOLS, LABELS) == []  # küçük harfli kod sıradan kelime sayılır


def test_series_are_listed_in_the_order_they_are_mentioned_and_missing_ones_are_dropped():
    panel = _panel()
    assert ask.mentioned(panel, "Brent petrol düşerse XYZ ne olur?", SYMBOLS, LABELS) == ["close:BZ=F", TARGET]
    assert ask.mentioned(panel, "XYZ düşerse brent petrol ne olur?", SYMBOLS, LABELS) == [TARGET, "close:BZ=F"]
    assert ask.mentioned(panel, "ABC ne olur?", SYMBOLS, LABELS) == []  # tabloda sütunu yok


def test_everyday_names_are_understood_only_as_separate_words():
    panel = _panel()
    assert ask.mentioned(panel, "Faiz artarsa petrol ne olur?", SYMBOLS, LABELS) == ["close:BZ=F"]
    assert ask.mentioned(panel, "Petrolcüler ne olur?", SYMBOLS, LABELS) == []


def test_question_without_a_known_series_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="hedef"):
        _answer("faiz artarsa ne olur?", tmp_path)


# --- kip: hisse ----------------------------------------------------------------------------------------------------------


def test_only_the_stock_name_gives_the_stock_view_without_calling_the_model(tmp_path):
    model = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY"]})
    result, _ = _answer("XYZ", tmp_path, ask=model)
    assert model.prompts == []
    assert result["mode"] == "hisse" and result["target"] == TARGET and result["label"] == "Örnek Şirket"
    assert result["understood"]["by"] == "kural"
    assert result["view"]["direct"][0]["type"] == "faiz_artis:TRY"


def test_model_failure_falls_back_to_the_stock_view_and_says_so(tmp_path):
    result, _ = _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path, ask=FakeAsk(RuntimeError("kota")))
    assert result["mode"] == "hisse" and result["understood"]["by"] == "kural"
    assert "kota" in result["understood"]["note"]


# --- kip: olay -----------------------------------------------------------------------------------------------------------


def test_event_question_measures_the_named_event_on_the_target(tmp_path):
    model = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY"], "target": TARGET})
    result, register = _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path, ask=model)
    assert len(model.prompts) == 1 and "faiz_artis:TRY" in model.prompts[0]
    assert model.schemas[0]["properties"]["events"]["items"]["enum"]  # sadece katalog kodları seçilebilir
    assert result["mode"] == "olay" and result["understood"]["by"] == "yz"
    effect = result["effects"][0]
    assert effect["type"] == "faiz_artis:TRY" and effect["history"] == "var" and effect["verdict"] == "yukari"
    assert effect["best"]["days"] == 1 and effect["best"]["p_up"] > effect["best"]["base_rate"] + 0.2
    logged = [row for row in register.all() if row.get("source") == ask.SOURCE]
    assert len(logged) == 1 and logged[0]["family"] == stock_view.FAMILY
    _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path, ask=model)
    assert len([row for row in register.all() if row.get("source") == ask.SOURCE]) == 1  # aynı soru aynı gün bir kez


def test_event_answer_also_says_whether_the_target_moves_big_whatever_the_direction(tmp_path):
    """G-471: yönü değiştirmeyen ama hedefi oynatan olay "büyük hareket" hükmüyle cevaplanır; ölçülmeyen türde hüküm yok."""
    model = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY", "faiz_artis:EUR"], "target": TARGET})
    result, register = _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path, panel=_panel(hike_shock=0.04), ask=model)
    hike, few = result["effects"]
    assert hike["verdict"] == "fark yok" and hike["size"]["verdict"] == "buyuk" and hike["size"]["lasts"] >= 1
    assert [w["days"] for w in hike["magnitude"]] == [1, 5, 20]
    assert hike["size"]["best"]["rate"] > hike["size"]["best"]["base_rate"] + 0.3
    assert few["magnitude"] == [] and few["size"] == {"verdict": "yetersiz", "best": None, "lasts": 0}
    assert "en büyük %10" in result["size_note"] and "oynaklık kümelenmesi" in result["size_note"]
    logged = [row for row in register.all() if row.get("source") == ask.SOURCE]
    assert len(logged[0]["screened_p"]) + logged[0]["screened_more"] == 12  # (yön + büyüklük) × (tepki + sonraki günler) × 3
    view = _answer("XYZ", tmp_path / "v", panel=_panel(hike_shock=0.04))[0]["view"]
    assert view["direct"][0]["size"]["verdict"] == "buyuk" and "en büyük %10" in view["size_note"]


def test_event_answer_measures_the_days_after_the_reaction_separately(tmp_path):
    """G-472: olay günü ve ertesi gün bittikten sonraki günler ayrı ölçülür; ölçülmeyen türde hüküm yok."""
    model = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY", "faiz_artis:EUR"], "target": TARGET})
    result, _ = _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path, panel=_panel(hike_later=0.04), ask=model)
    hike, few = result["effects"]
    after = hike["after"]
    assert [w["days"] for w in after["windows"]] == [1, 5, 20] == [w["days"] for w in after["magnitude"]]
    assert after["verdict"] == "fark yok" and after["size"]["verdict"] == "buyuk" and after["size"]["lasts"] >= 5
    assert few["after"] == {"windows": [], "magnitude": [], "verdict": "yetersiz", "best": None, "lasts": 0,
                            "size": {"verdict": "yetersiz", "best": None, "lasts": 0}}
    assert "ertesi gün" in result["after_note"]
    only_day, _ = _answer("TCMB faiz artırırsa XYZ ne olur?", tmp_path / "s", panel=_panel(hike_shock=0.05), ask=model)
    assert only_day["effects"][0]["size"]["verdict"] == "buyuk"
    assert only_day["effects"][0]["after"]["size"]["verdict"] == "fark yok"
    view = _answer("XYZ", tmp_path / "v", panel=_panel(hike_later=0.04))[0]["view"]
    assert next(e for e in view["direct"] if e["type"] == "faiz_artis:TRY")["after"]["size"]["verdict"] == "buyuk"


def test_event_without_history_or_with_few_samples_is_labelled_not_measured(tmp_path):
    model = FakeAsk({"mode": "olay", "events": ["jeopolitik:catisma", "faiz_artis:EUR", "jeopolitik:tehdit"],
                     "target": TARGET})
    result, register = _answer("Savaş çıkarsa ya da ECB faiz artırırsa XYZ ne olur?", tmp_path, ask=model)
    by_type = {effect["type"]: effect for effect in result["effects"]}
    assert by_type["jeopolitik:catisma"]["history"] == "yok" and by_type["jeopolitik:catisma"]["verdict"] == "yetersiz"
    assert by_type["faiz_artis:EUR"]["history"] == "az" and by_type["faiz_artis:EUR"]["events"] == 10
    assert not [row for row in register.all() if row.get("source") == ask.SOURCE]  # ölçülmeyen şey deneme sayılmaz


def test_unknown_codes_from_the_model_are_dropped_and_at_most_three_events_are_measured(tmp_path):
    codes = ["uydurma:kod", "faiz_artis:TRY", "sert_dusus:BZ=F", "enflasyon_yukari:tufe_tr", "enflasyon_asagi:tufe_tr"]
    result, _ = _answer("Her şey olursa XYZ ne olur?", tmp_path, ask=FakeAsk({"mode": "olay", "events": codes}))
    assert [e["type"] for e in result["effects"]] == ["faiz_artis:TRY", "sert_dusus:BZ=F", "enflasyon_yukari:tufe_tr"]
    assert result["understood"]["dropped"] == 2


def test_model_picks_the_target_only_among_the_series_named_in_the_question(tmp_path):
    model = FakeAsk({"mode": "olay", "events": ["sert_dusus:BZ=F"], "target": "close:BZ=F"})
    result, _ = _answer("XYZ düşerse Brent petrol ne olur?", tmp_path, ask=model)
    assert result["target"] == "close:BZ=F"
    assert model.schemas[0]["properties"]["target"]["enum"] == [TARGET, "close:BZ=F"]
    outside = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY"], "target": "close:ABC"})
    result, _ = _answer("Brent petrol düşerse XYZ ne olur?", tmp_path, ask=outside)
    assert result["target"] == TARGET  # listede olmayan hedef yok sayılır: son anılan hisse


def test_chosen_target_overrides_the_text(tmp_path):
    model = FakeAsk({"mode": "olay", "events": ["faiz_artis:TRY"]})
    result, _ = _answer("TCMB faiz artırırsa ne olur?", tmp_path, ask=model, target=TARGET)
    assert result["target"] == TARGET and result["mode"] == "olay"
    with pytest.raises(ValueError, match="Hedef"):
        _answer("faiz artarsa?", tmp_path, target="close:YOK")


# --- kip: durum ----------------------------------------------------------------------------------------------------------


def test_current_situation_matches_recent_events_with_their_measured_effect(tmp_path):
    panel = _panel(hike_effect=0.03)
    panel.loc[panel.index[-3]:, "faiz:TRY"] += 0.5  # üç gün önce bir artırım daha: güncel ölçülen olay
    library = events.library(panel)
    recent = events.recent(library, as_of=panel.index.max(), days=ask.WINDOW_DAYS)
    assert "faiz_artis:TRY" in {row["type"] for row in recent}

    def situation(target, label):
        assert (target, label) == (TARGET, "Örnek Şirket")
        return {"measured": recent,
                "inferred": [{"type": "faiz_artis:TRY", "summary": "TCMB faizi artırdı", "date": "2025-10-10",
                              "source": "https://ornek.test/haber", "inferred": True},
                             {"type": "jeopolitik:catisma", "summary": "Çatışma", "date": "2025-10-11",
                              "source": "https://ornek.test/b", "inferred": True}],
                "sources": [{"title": "Haber", "url": "https://ornek.test/haber"}],
                "search": {"status": "ok"}, "budget": {"used": 2, "limit": 1000, "left": 998}}

    result, _ = _answer("Şu anki durum XYZ'yi nasıl etkiler?", tmp_path, panel=panel, situation=situation,
                        ask=FakeAsk({"mode": "durum", "events": []}))
    assert result["mode"] == "durum" and result["situation"]["search"]["status"] == "ok"
    assert "measured" not in result["situation"]
    current = {(row["type"], row["inferred"]): row for row in result["current"]}
    hike = current[("faiz_artis:TRY", True)]
    assert hike["status"] == "ölçüldü" and hike["effect"]["verdict"] == "yukari" and hike["source"].startswith("https://")
    assert current[("jeopolitik:catisma", True)]["status"] == "geçmiş yok"
    measured = [row for row in result["current"] if not row["inferred"]]
    assert current[("faiz_artis:TRY", False)]["effect"]["best"]["n"] >= 30
    assert len(measured) == len({row["type"] for row in measured})  # aynı tür bir kez (en yenisi)
    assert not any(row["type"].endswith(":XYZ") for row in measured)  # hedefin kendi hareketi neden sayılmaz
    assert all(row["status"] in ("ölçüldü", "örnek az") for row in measured)
    assert result["similar"]["check"]["verdict"] and "reliable" in result["similar"]


def test_current_situation_words_work_without_the_model_and_without_search(tmp_path):
    result, _ = _answer("XYZ için güncel durum", tmp_path)
    assert result["mode"] == "durum" and result["understood"]["by"] == "kural"
    assert result["situation"]["search"]["status"] == "kapalı" and result["situation"]["inferred"] == []
    assert all(not row["inferred"] for row in result["current"])


# --- API -----------------------------------------------------------------------------------------------------------------


def _client(tmp_path, monkeypatch, answer, search=None):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda **kwargs: FakeAsk(answer),
                           search_factory=search)
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    return TestClient(app, base_url="http://127.0.0.1")


def test_api_ask_event_question(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, {"mode": "olay", "events": ["faiz_artis:TRY"], "target": TARGET})
    body = client.post("/api/causal/ask", json={"question": "TCMB faiz artırırsa XYZ ne olur?"}).json()
    assert body["mode"] == "olay" and body["effects"][0]["verdict"] == "yukari" and "Örnek Şirket" in body["label"]
    assert client.post("/api/causal/ask", json={"question": "faiz artarsa ne olur?"}).status_code == 400
    assert client.post("/api/causal/ask", json={"question": "x"}).status_code == 422


def test_api_ask_current_situation_searches_only_when_asked(tmp_path, monkeypatch):
    calls = []

    def search_factory(strong=False):
        def search(prompt, schema=None):
            calls.append(prompt)
            return {"text": "[]", "sources": [{"title": "a", "url": "https://ornek.test/a"}], "queries": ["q"],
                    "model": "sahte"}
        return search

    client = _client(tmp_path, monkeypatch, {"mode": "durum", "events": []}, search=search_factory)
    quiet = client.post("/api/causal/ask", json={"question": "Şu anki durum XYZ'yi nasıl etkiler?"}).json()
    assert quiet["mode"] == "durum" and quiet["situation"]["search"]["status"] == "kapalı" and calls == []
    loud = client.post("/api/causal/ask", json={"question": "Şu anki durum XYZ'yi nasıl etkiler?", "news": True}).json()
    assert len(calls) == 1 and loud["situation"]["search"]["status"] == "ok" and loud["situation"]["budget"]["used"] == 1


def test_api_ask_reports_a_missing_paid_key_inside_the_answer(tmp_path, monkeypatch):
    from fastapi import HTTPException

    def search_factory(strong=False):
        raise HTTPException(400, "Güncel haber araması ücretli anahtar ister")

    client = _client(tmp_path, monkeypatch, {"mode": "durum", "events": []}, search=search_factory)
    body = client.post("/api/causal/ask", json={"question": "XYZ güncel durum", "news": True})
    assert body.status_code == 200  # ölçülen olaylar yine gösterilir
    search = body.json()["situation"]["search"]
    assert search["status"] == "hata" and "ücretli anahtar" in search["message"]


def test_geopolitical_answer_says_its_history_is_a_proxy(tmp_path):
    """G-427: jeopolitik türün geçmişi GPR endeksinden gelir; cevap bunun vekil ölçü olduğunu söyler."""
    panel = _panel()
    rng = np.random.default_rng(5)
    panel["jeopolitik:gpr_eylem"] = 50 + rng.normal(0, 3, len(panel))
    model = FakeAsk({"mode": "olay", "events": ["jeopolitik:catisma", "faiz_artis:EUR", "jeopolitik:tehdit"],
                     "target": TARGET})
    result = ask.answer(panel, "Savaş çıkarsa ne olur?", target=TARGET, symbols=SYMBOLS, labels=LABELS, ask=model,
                        register=trials.Register(tmp_path / "d.jsonl"))
    by_type = {effect["type"]: effect for effect in result["effects"]}
    assert by_type["jeopolitik:catisma"]["history"] == "var" and "vekil ölçü" in by_type["jeopolitik:catisma"]["note"]
    assert by_type["faiz_artis:EUR"]["note"] == ""
    # tehdit endeksi tabloda yok: geçmiş örnek olmadığından "geçmiş örnekler..." notu da yazılmaz
    assert by_type["jeopolitik:tehdit"]["history"] == "yok" and by_type["jeopolitik:tehdit"]["note"] == ""
    view = ask.answer(panel, "ne etkiler", target=TARGET, symbols=SYMBOLS, labels=LABELS,
                      register=trials.Register(tmp_path / "e.jsonl"))["view"]
    listed = {entry["type"] for entry in view["direct"]} | {entry["type"] for entry in view["insufficient"]}
    assert "jeopolitik:catisma" in listed and view["proxy_notes"] == [events.GPR_NOTE]
