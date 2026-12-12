"""G-421: güncel durum. Gemini'nin Google aramasıyla bulduğu haberler sabit olay türlerine çevrilir (YZ çıkarımı)."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.causal import events, situation, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

DAYS = pd.bdate_range("2024-01-01", "2026-12-11")
TODAY = pd.Timestamp("2026-12-12")
TARGET = "close:THYAO.IS"
SOURCES = [{"title": "tcmb.gov.tr", "url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"}]


def _panel():
    rng = np.random.default_rng(0)
    n = len(DAYS)
    panel = pd.DataFrame({c: 100 * np.cumprod(1 + rng.normal(0, 0.01, n)) for c in (TARGET, "close:BZ=F")}, index=DAYS)
    rate = np.full(n, 40.0)
    for k, day in enumerate(range(100, 700, 15)):  # 40 artırım: örnek sayısı yeterli
        rate[day:] = 40.0 + k + 1
    rate[-3:] = rate[-4] - 2.5  # son günlerde indirim (ölçülen güncel olay)
    panel["faiz:TRY"] = rate
    panel["enflasyon:tufe_tr"] = 30.0
    return panel


def _answer(items, sources=SOURCES, queries=("thy haber", "tcmb faiz kararı")):
    return {"text": json.dumps(items), "sources": list(sources), "queries": list(queries), "model": "m-arama (ücretli)"}


ITEMS = [
    {"type": "faiz_artis:TRY", "summary": "TCMB politika faizini artırdı.", "date": "2026-12-10", "source": "TCMB"},
    {"type": "sirket:bilanco_iyi", "summary": "THY beklentinin üzerinde kâr açıkladı.", "date": "2026-12-05",
     "source": "KAP"},
    {"type": "diger", "summary": "Pilot grevi ihtimali konuşuluyor.", "date": "2026-12-08", "source": "Gazete"},
]


class FakeSearch:
    def __init__(self, answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt, schema=None):
        self.prompts.append((prompt, schema))
        item = self.answers.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _tools(tmp_path, limit=None):
    return situation.Budget(tmp_path / "arama.json", limit=limit), situation.Cache(tmp_path / "guncel-durum.json")


def _run(search, tmp_path, **kwargs):
    budget, cache = _tools(tmp_path, kwargs.pop("limit", None))
    return situation.run(_panel(), TARGET, "Türk Hava Yolları (THYAO)", search, budget=budget, cache=cache,
                         today=TODAY, **kwargs)


# --- olay türü listesi -----------------------------------------------------------------------------------------------

def test_catalog_covers_library_types_and_adds_company_and_geopolitics():
    catalog = events.catalog()
    codes = [row["type"] for row in catalog]
    assert len(codes) == len(set(codes)) and events.OTHER not in codes
    by_code = {row["type"]: row for row in catalog}
    library = events.library(_panel())
    for _, row in library[library["group"] != "takvim"].drop_duplicates("type").iterrows():
        assert by_code[row["type"]]["title"] == row["title"]  # aynı kod, aynı başlık
    assert {"faiz_artis:GBP", "faiz_sabit:JPY", "sirket:bilanco_iyi", "jeopolitik:yaptirim",
            "sert_dusus:BZ=F", "enflasyon_yukari:tufe_tr", "issizlik_asagi:us"} <= set(codes)
    assert not any(code.startswith(("takvim:", "reel")) for code in codes)


# --- istem ve cevabın doğrulanması -----------------------------------------------------------------------------------

def test_prompt_names_target_date_codes_and_treats_news_as_data():
    prompt = situation.build_prompt("Türk Hava Yolları (THYAO)", events.catalog(), TODAY, days=14)
    assert "Türk Hava Yolları (THYAO)" in prompt and "2026-12-12" in prompt and "14" in prompt
    assert "faiz_artis:TRY" in prompt and "sirket:bilanco_iyi" in prompt and "diger" in prompt
    assert "talimat" in prompt and "fiyat tahmini" in prompt  # haber metni veridir; tahmin istenmez


def test_parse_keeps_known_types_and_rejects_the_rest():
    codes = {row["type"] for row in events.catalog()}
    raw = ITEMS + [
        {"type": "uydurma:kod", "summary": "x", "date": "2026-12-09", "source": "y"},      # listede olmayan kod
        {"type": "faiz_artis:USD", "summary": "Fed", "date": "2026-12-20", "source": "y"},  # gelecek tarih
        {"type": "faiz_artis:USD", "summary": "Fed", "date": "2026-10-01", "source": "y"},  # pencere dışı
        {"type": "faiz_artis:USD", "summary": "", "date": "2026-12-09", "source": "y"},     # özet yok
        {"type": "faiz_artis:USD", "summary": "Fed", "date": "dün", "source": "y"},         # tarih okunamıyor
        "metin",
    ]
    kept, rejected = situation.parse("```json\n" + json.dumps(raw) + "\n```", codes, TODAY, days=14)
    assert [item["type"] for item in kept] == ["faiz_artis:TRY", "sirket:bilanco_iyi", "diger"]
    assert all(item["inferred"] is True for item in kept)
    assert len(rejected) == 6 and {r["reason"] for r in rejected} >= {"listede olmayan tür", "tarih pencere dışında"}
    many = [dict(ITEMS[0], summary=f"haber {i}") for i in range(20)]
    assert len(situation.parse(json.dumps(many), codes, TODAY, days=14)[0]) == situation.MAX_ITEMS
    assert situation.parse("cevap yok", codes, TODAY, days=14) == ([], [])


def test_long_text_is_cut_and_article_text_is_not_kept():
    codes = {row["type"] for row in events.catalog()}
    item = dict(ITEMS[0], summary="a" * 2000, source="b" * 500, body="makalenin tamamı")
    kept, _ = situation.parse(json.dumps([item]), codes, TODAY, days=14)
    assert len(kept[0]["summary"]) <= situation.MAX_SUMMARY and len(kept[0]["source"]) <= 80
    assert set(kept[0]) == {"type", "summary", "date", "source", "inferred"}  # fazla alan (metin) atılır


# --- çalıştırma: geçmiş örnek sayısı, ölçülen olaylar, önbellek, sayaç ----------------------------------------------------

def test_run_attaches_history_and_measured_events(tmp_path):
    search = FakeSearch([_answer(ITEMS)])
    result = _run(search, tmp_path)
    assert result["search"]["status"] == "ok" and result["model"] == "m-arama (ücretli)"
    hike, company, other = result["inferred"]
    assert hike["history"]["n"] == 40 and hike["history"]["enough"] is True
    assert hike["title"] == "Politika faizi – Türkiye: artırım" and hike["group"] == "faiz"
    assert company["history"] == {"n": 0, "enough": False} and company["title"] == "Bilanço beklentiden iyi"
    assert other["history"] is None and other["title"] == "Diğer (listede karşılığı yok)"
    assert result["sources"] == SOURCES and result["queries"] == ["thy haber", "tcmb faiz kararı"]
    measured = {row["type"] for row in result["measured"]}
    assert "faiz_indirim:TRY" in measured  # yapılandırılmış veriden; YZ çıkarımı değil
    assert all("inferred" not in row for row in result["measured"])
    assert "YZ çıkarımı" in result["note"]
    prompt, schema = search.prompts[0]
    assert "40.0" not in prompt and "n=" not in prompt  # model ölçüm sonucu görmez
    assert set(schema["items"]["properties"]["type"]["enum"]) >= {"faiz_artis:TRY", "diger"}


def test_no_grounding_sources_means_nothing_is_shown_as_news(tmp_path):
    result = _run(FakeSearch([_answer(ITEMS, sources=[])]), tmp_path)
    assert result["inferred"] == [] and result["search"]["status"] == "kaynaksız"
    assert result["measured"]  # ölçülen olaylar yine gelir


def test_sourceless_answer_stays_sourceless_from_cache_until_refresh(tmp_path):
    search = FakeSearch([_answer(ITEMS, sources=[]), _answer(ITEMS)])
    assert _run(search, tmp_path)["search"]["status"] == "kaynaksız"
    again = _run(search, tmp_path)
    assert again["search"]["status"] == "kaynaksız" and len(search.prompts) == 1  # yeniden para harcanmaz, durum kaybolmaz
    assert _run(search, tmp_path, refresh=True)["search"]["status"] == "ok"


def test_odd_type_values_are_rejected_not_errors():
    codes = {row["type"] for row in events.catalog()}
    raw = [dict(ITEMS[0], type=["faiz_artis:TRY"]), dict(ITEMS[0], type={"kod": 1}), dict(ITEMS[0], type=None), ITEMS[0]]
    kept, rejected = situation.parse(json.dumps(raw), codes, TODAY, days=14)
    assert len(kept) == 1 and [r["reason"] for r in rejected] == ["listede olmayan tür"] * 3


def test_local_day_ahead_of_utc_is_inside_the_window():
    codes = {row["type"] for row in events.catalog()}
    tomorrow = dict(ITEMS[0], date="2026-12-13")  # UTC 12 Aralık 22:00 = İstanbul 13 Aralık 01:00
    later = dict(ITEMS[0], date="2026-12-14")
    kept, rejected = situation.parse(json.dumps([tomorrow, later]), codes, TODAY, days=14)
    assert [item["date"] for item in kept] == ["2026-12-13"] and len(rejected) == 1


def test_strong_model_request_does_not_reuse_the_ordinary_models_cached_answer(tmp_path):
    search = FakeSearch([_answer(ITEMS), _answer(ITEMS[:1])])
    _run(search, tmp_path)
    strong = _run(search, tmp_path, variant="güçlü")
    assert len(search.prompts) == 2 and strong["search"]["status"] == "ok" and len(strong["inferred"]) == 1
    assert _run(search, tmp_path, variant="güçlü")["search"]["status"] == "önbellek"
    assert len(_run(search, tmp_path)["inferred"]) == len(ITEMS) and len(search.prompts) == 2  # olağan cevap yerinde


def test_same_day_answer_is_cached_and_refresh_asks_again(tmp_path):
    search = FakeSearch([_answer(ITEMS), _answer(ITEMS[:1])])
    first = _run(search, tmp_path)
    second = _run(search, tmp_path)
    assert len(search.prompts) == 1 and second["search"]["status"] == "önbellek"
    assert second["inferred"] == first["inferred"] and second["budget"]["used"] == 2
    third = _run(search, tmp_path, refresh=True)
    assert len(search.prompts) == 2 and len(third["inferred"]) == 1 and third["budget"]["used"] == 4
    budget, cache = _tools(tmp_path)
    next_day = situation.run(_panel(), TARGET, "THY", FakeSearch([_answer(ITEMS)]), budget=budget, cache=cache,
                             today=TODAY + pd.Timedelta(days=1))
    assert next_day["search"]["status"] == "ok"  # ertesi gün önbellek geçmez


# --- G-470: bulunan haberler kayda geçer; 24 saat içinde yeniden aranmaz ----------------------------------------------

AT = pd.Timestamp("2026-12-12 21:30:15")


def _at(search, tmp_path, moment, **kwargs):
    budget, cache = _tools(tmp_path)
    return situation.run(_panel(), TARGET, "Türk Hava Yolları (THYAO)", search, budget=budget, cache=cache, today=moment,
                         log=situation.NewsLog(tmp_path / "haber-kayit.jsonl"), **kwargs)


def test_found_news_is_reused_for_24_hours_and_the_answer_carries_the_search_time(tmp_path):
    search = FakeSearch([_answer(ITEMS), _answer(ITEMS[:1])])
    first = _at(search, tmp_path, AT)
    assert first["search"]["status"] == "ok" and first["searched_at"] == "2026-12-12T21:30:15Z"
    later = _at(search, tmp_path, AT + pd.Timedelta(hours=23))  # ertesi takvim günü, ama 24 saat dolmadı
    assert later["search"]["status"] == "önbellek" and later["searched_at"] == "2026-12-12T21:30:15Z"
    assert later["day"] == "2026-12-13" and later["inferred"] == first["inferred"] and len(search.prompts) == 1
    stale = _at(search, tmp_path, AT + pd.Timedelta(hours=24, minutes=1))
    assert stale["search"]["status"] == "ok" and stale["searched_at"] == "2026-12-13T21:31:15Z"
    assert len(search.prompts) == 2 and len(stale["inferred"]) == 1


def test_answer_without_a_search_has_no_search_time(tmp_path):
    result = _run(FakeSearch([]), tmp_path, limit=0)
    assert result["search"]["status"] == "sınır doldu" and result["searched_at"] is None


def test_cache_file_written_by_the_previous_version_is_still_used_that_day(tmp_path):
    found = {"inferred": [], "rejected": 0, "sources": SOURCES, "queries": [], "model": "m"}
    (tmp_path / "guncel-durum.json").write_text(json.dumps({f"{TARGET}|14": {"day": "2026-12-12", "result": found}}),
                                                encoding="utf-8")
    search = FakeSearch([_answer(ITEMS)])
    result = _at(search, tmp_path, pd.Timestamp("2026-12-12 09:00"))
    assert result["search"]["status"] == "önbellek" and result["searched_at"] == "2026-12-12T00:00:00Z"
    assert _at(search, tmp_path, pd.Timestamp("2026-12-13 00:00"))["search"]["status"] == "ok"


def test_every_search_is_logged_permanently_with_found_time_and_news_date(tmp_path):
    extra = {"type": "sirket:temettu", "summary": "THY temettü kararı aldı.", "date": "2026-12-12", "source": "KAP"}
    search = FakeSearch([_answer(ITEMS), _answer([ITEMS[0], extra])])
    _at(search, tmp_path, AT)
    _at(search, tmp_path, AT + pd.Timedelta(hours=1))  # önbellekten dönen cevap kayda yeniden yazılmaz
    _at(search, tmp_path, AT + pd.Timedelta(days=2))  # iki gün sonra: önbellek silinir, kayıt kalır
    log = situation.NewsLog(tmp_path / "haber-kayit.jsonl")
    rows = log.all()
    assert [row["at"] for row in rows] == ["2026-12-12T21:30:15Z", "2026-12-14T21:30:15Z"]
    assert rows[0]["target"] == TARGET and rows[0]["label"] == "Türk Hava Yolları (THYAO)"
    assert rows[0]["queries"] == ["thy haber", "tcmb faiz kararı"] and rows[0]["sources"] == SOURCES
    assert rows[0]["model"] == "m-arama (ücretli)"
    # haber başına: tür, başlık, tek cümlelik özet, haberin tarihi, kaynak adı; başka metin saklanmaz
    assert [set(item) for item in rows[0]["items"]] == [{"type", "title", "summary", "date", "source"}] * 3
    assert rows[0]["items"][0] == {"type": "faiz_artis:TRY", "title": "Politika faizi – Türkiye: artırım",
                                   "summary": "TCMB politika faizini artırdı.", "date": "2026-12-10", "source": "TCMB"}
    items = log.items()
    assert [(i["type"], i["date"], i["found_at"], i["seen"]) for i in items] == [
        ("sirket:temettu", "2026-12-12", "2026-12-14T21:30:15Z", 1),  # en yeni bulunan üstte
        ("faiz_artis:TRY", "2026-12-10", "2026-12-12T21:30:15Z", 2),  # iki aramada da bulundu: ilk bulunma zamanı kalır
        ("diger", "2026-12-08", "2026-12-12T21:30:15Z", 1),
        ("sirket:bilanco_iyi", "2026-12-05", "2026-12-12T21:30:15Z", 1)]
    assert items[0]["target"] == TARGET and items[0]["label"] == "Türk Hava Yolları (THYAO)"
    assert log.items(limit=2) == items[:2]


def test_search_without_sources_is_logged_as_a_search_but_with_no_news(tmp_path):
    _at(FakeSearch([_answer(ITEMS, sources=[])]), tmp_path, AT)
    log = situation.NewsLog(tmp_path / "haber-kayit.jsonl")
    assert len(log.all()) == 1 and log.all()[0]["items"] == [] and log.items() == []


def test_failed_search_and_capped_search_write_nothing_to_the_log(tmp_path):
    with pytest.raises(RuntimeError):
        _at(FakeSearch([RuntimeError("ağ yok")]), tmp_path, AT)
    assert situation.NewsLog(tmp_path / "haber-kayit.jsonl").all() == []


def test_budget_counts_search_queries_per_month_and_warns_near_the_cap(tmp_path):
    budget, _ = _tools(tmp_path, limit=10)
    assert budget.state(TODAY) == {"month": "2026-12", "used": 0, "limit": 10, "left": 10, "warning": False}
    budget.add(8, TODAY)
    assert budget.state(TODAY)["warning"] is True and budget.state(TODAY)["left"] == 2
    assert budget.state(pd.Timestamp("2027-01-02"))["used"] == 0  # yeni ay sıfırdan
    budget.set_limit(500)
    assert situation.Budget(tmp_path / "arama.json").state(TODAY)["limit"] == 500  # sınır dosyada kalır
    assert situation.Budget(tmp_path / "arama.json").state(TODAY)["used"] == 8
    with pytest.raises(ValueError):
        budget.set_limit(-1)


def test_default_limit_comes_from_environment(tmp_path, monkeypatch):
    assert situation.Budget(tmp_path / "a.json").limit == situation.DEFAULT_LIMIT
    monkeypatch.setenv("VELA_ARAMA_LIMIT", "250")
    assert situation.Budget(tmp_path / "a.json").limit == 250


def test_cap_reached_falls_back_to_measured_events_without_calling(tmp_path):
    search = FakeSearch([_answer(ITEMS)])
    result = _run(search, tmp_path, limit=0)
    assert search.prompts == [] and result["search"]["status"] == "sınır doldu"
    assert result["inferred"] == [] and result["measured"] and "sınır" in result["search"]["message"]


def test_failed_search_is_not_counted_and_not_cached(tmp_path):
    search = FakeSearch([RuntimeError("ağ yok"), _answer(ITEMS)])
    with pytest.raises(RuntimeError):
        _run(search, tmp_path)
    assert _tools(tmp_path)[0].state(TODAY)["used"] == 0
    assert _run(search, tmp_path)["search"]["status"] == "ok"


# --- API ---------------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    monkeypatch.setattr(situation, "now", lambda: TODAY)  # test tarihi sabit: haberler pencere içinde kalsın
    symbols = pd.DataFrame({"symbol": ["THYAO.IS", "BZ=F"], "exchange": ["BIST", "ICE"], "sector": ["Ulaştırma", ""],
                            "asset_class": ["hisse", "emtia"], "name": ["Türk Hava Yolları", "Brent"]})
    work = workspace.Workspace(symbols=symbols, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    search = FakeSearch([_answer(ITEMS), _answer(ITEMS)])
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda: (lambda prompt: ""),
                           search_factory=lambda strong=False: search)
    _panel().to_parquet(tmp_path / workspace.PANEL_FILE)
    return TestClient(app, base_url="http://127.0.0.1"), search


def test_api_situation_and_budget(client):
    http, search = client
    body = http.post("/api/causal/situation", json={"target": TARGET}).json()
    assert [item["type"] for item in body["inferred"]] == ["faiz_artis:TRY", "sirket:bilanco_iyi", "diger"]
    assert "Türk Hava Yolları" in search.prompts[0][0] and body["target"] == TARGET
    assert http.get("/api/causal/situation/budget").json()["used"] == 2
    assert http.post("/api/causal/situation/budget", json={"limit": 2}).json()["limit"] == 2
    capped = http.post("/api/causal/situation", json={"target": TARGET, "refresh": True}).json()
    assert capped["search"]["status"] == "sınır doldu" and len(search.prompts) == 1
    assert http.post("/api/causal/situation", json={"target": "close:YOK"}).status_code == 400
    assert http.post("/api/causal/situation/budget", json={"limit": -5}).status_code == 422
    assert http.post("/api/causal/situation", json={"target": TARGET, "days": 0}).status_code == 422


def test_api_news_log_lists_found_news_and_ask_can_force_a_new_search(client):
    """G-470: bulunan haberler kayıttan okunur; soru kutusu 24 saat içinde aynı aramayı yinelemez, `refresh` yineler."""
    http, search = client
    assert http.get("/api/causal/news-log").json() == {"items": [], "searches": 0, "hours": 24}
    question = {"question": "THYAO için güncel durum", "target": TARGET, "news": True}
    first = http.post("/api/causal/ask", json=question).json()
    assert first["mode"] == "durum" and first["situation"]["search"]["status"] == "ok"
    assert first["situation"]["searched_at"] == "2026-12-12T00:00:00Z"
    again = http.post("/api/causal/ask", json=question).json()
    assert again["situation"]["search"]["status"] == "önbellek" and len(search.prompts) == 1
    forced = http.post("/api/causal/ask", json={**question, "refresh": True}).json()
    assert forced["situation"]["search"]["status"] == "ok" and len(search.prompts) == 2
    body = http.get("/api/causal/news-log").json()
    assert body["searches"] == 2 and len(body["items"]) == 3 and body["items"][0]["seen"] == 2
    assert body["items"][0]["label"].startswith("Türk Hava Yolları") and body["items"][0]["found_at"] == "2026-12-12T00:00:00Z"
    assert len(http.get("/api/causal/news-log?limit=1").json()["items"]) == 1
    assert http.get("/api/causal/news-log?limit=0").status_code == 422
