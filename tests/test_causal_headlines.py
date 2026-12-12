"""G-477: haber kaynağı RSS başlıkları; Gemini tek çağrıda önemli olanları olay türüne çevirir."""

import json

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_ask import LABELS, SYMBOLS, FakeAsk
from test_causal_stock_view import TARGET, _panel

from vela.causal import headlines, situation, workspace
from vela.data import news
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

NOW = pd.Timestamp("2026-12-12 16:00")


def _feed(*items):
    rows = "".join(f"<item><title>{title}</title><link>{url}</link>"
                   + (f"<pubDate>{pd.Timestamp(when).strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate>" if when else "")
                   + "<description>uzun metin saklanmaz</description></item>" for title, url, when in items)
    return f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>x</title>{rows}</channel></rss>'


FEEDS = (news.Source("bir", "Birinci Ajans", "US", url="https://bir.example/rss"),
         news.Source("iki", "İkinci Ajans", "TR", url="https://iki.example/rss"),
         news.Source("bozuk", "Bozuk Kaynak", "US", url="https://bozuk.example/rss"))
PAGES = {
    "https://bir.example/rss": _feed(("Fed raises rates by 25 bp", "https://bir.example/fed", "2026-12-12 14:00"),
                                     ("Old story", "https://bir.example/old", "2026-12-09 10:00"),
                                     ("Celebrity news", "https://bir.example/celeb", "2026-12-12 15:00")),
    "https://iki.example/rss": _feed(("FED RAISES RATES BY 25 BP", "https://iki.example/fed", "2026-12-12 14:30"),
                                     ("Petrol sert düştü", "https://iki.example/petrol", "2026-12-11 20:00"),
                                     ("Tarihsiz başlık", "https://iki.example/t", None)),
}


def _fetch(url):
    if url not in PAGES:
        raise OSError("HTTP 403")
    return PAGES[url]


def test_headlines_are_collected_from_the_last_two_days_once_each_and_a_failing_feed_is_reported():
    rows, failed = headlines.collect(_fetch, NOW, feeds=FEEDS)
    assert [row["title"] for row in rows] == ["Celebrity news", "FED RAISES RATES BY 25 BP", "Petrol sert düştü", "Tarihsiz başlık"]
    assert [row["n"] for row in rows] == [1, 2, 3, 4]  # en yeni üstte; tarihsiz sona; aynı başlık bir kez (en yenisi)
    assert rows[1]["source"] == "İkinci Ajans" and rows[1]["url"] == "https://iki.example/fed"
    assert rows[2]["date"] == "2026-12-11" and rows[3]["date"] == "2026-12-12"  # tarihsiz başlık bugünün sayılır
    assert list(failed) == ["Bozuk Kaynak"] and "403" in failed["Bozuk Kaynak"]
    many = {"https://bir.example/rss": _feed(*((f"Başlık {k}", f"https://bir.example/{k}", "2026-12-12 10:00") for k in range(200)))}
    assert len(headlines.collect(lambda url: many[url], NOW, feeds=FEEDS[:1])[0]) == headlines.MAX_TITLES


def test_no_readable_feed_is_an_explicit_error():
    def broken(url):
        raise OSError("ağ yok")

    with pytest.raises(headlines.Unreadable, match="Hiçbir haber kaynağı okunamadı"):
        headlines.collect(broken, NOW, feeds=FEEDS)


CODES = {"faiz_artis:USD", "sert_dusus:BZ=F"}


def test_model_answer_keeps_only_known_codes_and_existing_numbers():
    rows, _ = headlines.collect(_fetch, NOW, feeds=FEEDS)
    answer = json.dumps([{"n": 2, "type": "faiz_artis:USD", "summary": "Fed faizi  25 baz puan artırdı."},
                         {"n": 3, "type": "sert_dusus:BZ=F", "summary": "Petrol sert düştü."},
                         {"n": 9, "type": "faiz_artis:USD", "summary": "Olmayan numara"},
                         {"n": 1, "type": "uydurma:kod", "summary": "Bilinmeyen kod"},
                         {"n": 4, "type": "diger", "summary": ""}, "bozuk",
                         {"n": 2, "type": "sert_dusus:BZ=F", "summary": "Aynı başlık ikinci kez"}])
    kept, rejected = headlines.parse(answer, rows, CODES)
    assert kept == [
        {"type": "faiz_artis:USD", "summary": "Fed faizi 25 baz puan artırdı.", "date": "2026-12-12", "source": "İkinci Ajans",
         "url": "https://iki.example/fed", "headline": "FED RAISES RATES BY 25 BP", "inferred": True},
        {"type": "sert_dusus:BZ=F", "summary": "Petrol sert düştü.", "date": "2026-12-11", "source": "İkinci Ajans",
         "url": "https://iki.example/petrol", "headline": "Petrol sert düştü", "inferred": True}]
    assert [row["reason"] for row in rejected] == ["başlık yok", "listede olmayan tür", "özet yok", "satır biçimi bozuk",
                                                    "aynı başlık"]
    flood = json.dumps([{"n": 2, "type": "diger", "summary": f"satır {k}"} for k in range(3)]
                       + [{"n": k, "type": "diger", "summary": "x"} for k in (1, 3, 4)])
    assert len(headlines.parse(flood, rows, CODES)[0]) == 4  # her başlık en çok bir satır
    odd = json.dumps([{"n": [2], "type": "diger", "summary": "liste"}, {"n": {"a": 1}, "type": "diger", "summary": "nesne"},
                      {"n": "2", "type": "diger", "summary": "metin"}, {"n": 3, "type": "diger", "summary": "geçerli"}])
    kept, rejected = headlines.parse(odd, rows, CODES)  # bozuk numara taramayı düşürmez, o satır reddedilir
    assert [row["headline"] for row in kept] == ["Petrol sert düştü"]
    assert [row["reason"] for row in rejected] == ["başlık yok"] * 3


def test_prompt_numbers_the_headlines_and_treats_them_as_data():
    rows, _ = headlines.collect(_fetch, NOW, feeds=FEEDS)
    prompt = headlines.build_prompt(rows, [{"type": "faiz_artis:USD", "title": "Fed faiz artırdı"}], NOW)
    assert "2. [2026-12-12, İkinci Ajans] FED RAISES RATES BY 25 BP" in prompt and "- faiz_artis:USD: Fed faiz artırdı" in prompt
    assert "VERİDİR" in prompt and "2026-12-12" in prompt and "https://" not in prompt  # bağlantı modele gitmez
    assert "uzun metin" not in prompt  # akıştaki açıklama metni okunmaz, saklanmaz, modele gitmez


def _run(tmp_path, model, moment=NOW, **kwargs):
    return headlines.run(_panel(hike_effect=0.03), model, cache=situation.Cache(tmp_path / situation.CACHE_FILE),
                         fetch=_fetch, today=moment, feeds=FEEDS, **kwargs)


GOOD = [{"n": 2, "type": "faiz_artis:TRY", "summary": "Merkez bankası faiz artırdı."}]


def test_scan_has_the_shape_of_a_news_search_and_is_reused_for_three_hours(tmp_path):
    model = FakeAsk(GOOD)
    log = situation.NewsLog(tmp_path / situation.LOG_FILE)
    first = _run(tmp_path, model, log=log)
    assert first["provider"] == "rss" and first["search"] == {"status": "ok"} and first["scanned"] == 4
    assert first["failed"] == {"Bozuk Kaynak": first["failed"]["Bozuk Kaynak"]} and first["budget"] is None
    item = first["inferred"][0]
    assert item["type"] == "faiz_artis:TRY" and item["title"] and item["history"]["n"] > 0 and item["inferred"] is True
    assert item["source"] == "İkinci Ajans" and item["headline"] == "FED RAISES RATES BY 25 BP"
    assert first["sources"] == [{"title": "FED RAISES RATES BY 25 BP", "url": "https://iki.example/fed"}]
    assert first["searched_at"] == "2026-12-12T16:00:00Z" and first["measured"] is not None and len(model.prompts) == 1
    again = _run(tmp_path, model, moment=NOW + pd.Timedelta(hours=2), log=log)
    assert again["search"] == {"status": "önbellek"} and again["searched_at"] == "2026-12-12T16:00:00Z"
    assert again["inferred"] == first["inferred"] and len(model.prompts) == 1 and again["scanned"] == 4
    later = _run(tmp_path, model, moment=NOW + pd.Timedelta(hours=4), log=log)
    assert later["search"] == {"status": "ok"} and len(model.prompts) == 2
    forced = _run(tmp_path, model, moment=NOW + pd.Timedelta(hours=5), refresh=True, log=log)
    assert forced["search"] == {"status": "ok"} and len(model.prompts) == 3
    logged = log.all()
    assert len(logged) == 3 and logged[0]["target"] == headlines.LOG_TARGET and logged[0]["items"][0]["type"] == "faiz_artis:TRY"
    assert logged[0]["sources"] == first["sources"] and "uzun metin" not in json.dumps(logged, ensure_ascii=False)


def test_nothing_important_is_a_valid_empty_scan_and_a_model_failure_is_not_cached(tmp_path):
    empty = _run(tmp_path, FakeAsk([]))
    assert empty["search"] == {"status": "ok"} and empty["inferred"] == [] and empty["scanned"] == 4
    with pytest.raises(RuntimeError, match="kota"):
        headlines.run(_panel(), FakeAsk(RuntimeError("kota")), cache=situation.Cache(tmp_path / "baska.json"), fetch=_fetch,
                      today=NOW, feeds=FEEDS)
    assert not (tmp_path / "baska.json").exists()


class ByPrompt:
    """Soru sınıflamasına "güncel durum", başlık taramasına sabit cevap veren sahte model."""

    def __init__(self):
        self.prompts = []

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        return json.dumps(GOOD if "numaralı haber başlıkları" in prompt else {"mode": "durum", "events": []})


def test_api_scans_headlines_when_asked_and_keeps_google_search_as_the_other_source(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    monkeypatch.setattr(headlines, "FEEDS", FEEDS)
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    model, searches = ByPrompt(), []

    def search_factory(strong=False):
        def search(prompt, schema=None):
            searches.append(prompt)
            return {"text": "[]", "sources": [], "queries": ["x"], "model": "sahte"}
        return search

    recent = {url: page.replace("12 Dec 2026", pd.Timestamp.now(tz="UTC").strftime("%d %b %Y"))
              .replace("11 Dec 2026", pd.Timestamp.now(tz="UTC").strftime("%d %b %Y")) for url, page in PAGES.items()}
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda **kwargs: model,
                           search_factory=search_factory, news_fetch=lambda url: recent[url])
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    client = TestClient(app, base_url="http://127.0.0.1")
    body = {"question": "Örnek Şirket için güncel durum", "target": TARGET, "news": True}
    answer = client.post("/api/causal/ask", json={**body, "news_source": "rss"}).json()
    assert answer["situation"]["provider"] == "rss" and answer["situation"]["search"]["status"] == "ok"
    assert answer["situation"]["scanned"] >= 3 and searches == []
    assert [row["type"] for row in answer["current"] if row.get("inferred")] == ["faiz_artis:TRY"]
    google = client.post("/api/causal/ask", json=body).json()  # verilmezse eskisi gibi Google araması
    assert len(searches) == 1 and google["situation"].get("provider") != "rss"
    assert client.post("/api/causal/ask", json={**body, "news_source": "başka"}).status_code == 422
