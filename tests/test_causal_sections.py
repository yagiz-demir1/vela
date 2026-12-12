"""G-479: Sektör ve Makro bölümleri: olay türleri bütün sektörlere / piyasa göstergelerine karşı tek tabloda ölçülür."""

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_ask import LABELS, SYMBOLS
from test_causal_stock_view import DAYS, TARGET, _panel

from vela.causal import ask, events, sections, situation, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

BANK, ENERGY, US_BANK = "close:sektor:BIST/Banka", "close:sektor:BIST/Enerji", "close:sektor:NYSE/Banka"
NAMES = {**LABELS, BANK: "BIST/Banka (sektör)", ENERGY: "BIST/Enerji (sektör)", US_BANK: "NYSE/Banka (sektör)"}


def _table(bank_effect=0.03, seed=5):
    """`_panel` + üç sektör serisi (BIST/Banka faiz artırımı gününde `bank_effect` kadar ek getiri alır) + iki piyasa
    göstergesi (BIST 100, altın; etkisiz)."""
    panel = _panel()
    rng = np.random.default_rng(seed)
    library = events.library(panel)
    hikes = DAYS.get_indexer(library[library["type"] == "faiz_artis:TRY"]["date"])
    for column in (BANK, ENERGY, US_BANK, "close:XU100.IS", "close:GC=F"):
        ret = rng.normal(0.0003, 0.012, len(DAYS))
        if column == BANK:
            ret[hikes] += bank_effect
        panel[column] = 100 * np.cumprod(1 + ret)
    return panel


def test_markets_and_targets_come_from_the_table():
    panel = _table()
    assert sections.markets(panel) == [{"code": "BIST", "sectors": 2}, {"code": "NYSE", "sectors": 1}]
    assert sections.targets(panel, "sektor", "BIST", NAMES) == [{"column": BANK, "label": "BIST/Banka (sektör)"},
                                                              {"column": ENERGY, "label": "BIST/Enerji (sektör)"}]
    assert [row["column"] for row in sections.targets(panel, "sektor", "", NAMES)] == [BANK, ENERGY, US_BANK]  # boş: hepsi
    macro = sections.targets(panel, "makro", "", NAMES)  # sabit liste, tabloda olanlar, sabit sırayla
    assert macro == [{"column": "close:XU100.IS", "label": "BIST 100"}, {"column": "close:BZ=F", "label": "Brent petrol"},
                     {"column": "close:GC=F", "label": "Altın"}]
    with pytest.raises(ValueError, match="Piyasa"):
        sections.targets(panel, "sektor", "YOK", NAMES)


def test_event_types_are_measured_against_every_series_in_one_family(tmp_path):
    panel = _table()
    register = trials.Register(tmp_path / trials.FILE)
    kinds = ["enflasyon_yukari:tufe_tr", "faiz_artis:TRY", "faiz_artis:EUR", "sirket:bilanco_kotu"]
    series = sections.targets(panel, "sektor", "BIST", NAMES)
    result = sections.table(panel, events.library(panel), kinds, series, register, section="sektor", scope="BIST")
    assert [event["type"] for event in result["events"]] == ["enflasyon_yukari:tufe_tr", "faiz_artis:TRY"]  # verilen sırayla
    assert [row["type"] for row in result["insufficient"]] == ["faiz_artis:EUR", "sirket:bilanco_kotu"]
    assert [row["events"] for row in result["insufficient"]] == [10, 0]  # az örnek ve hiç geçmişi olmayan tür ölçülmez
    hike = result["events"][1]
    assert hike["title"] and hike["events"] == 60 and [row["target"] for row in hike["rows"]] == [BANK, ENERGY]
    bank, energy = hike["rows"]
    assert bank["verdict"] == "yukari" and bank["label"] == "BIST/Banka (sektör)" and bank["best"]["days"] == 1
    assert bank["best"]["p_up"] > bank["best"]["base_rate"] + 0.2 and bank["best"]["n"] >= 30
    assert energy["verdict"] == "fark yok" and "windows" not in bank  # cevap özet taşır, pencere dökümü taşımaz
    assert result["tests"] == 2 * 2 * 3 * 2  # 2 tür × 2 seri × 3 pencere × (yön, büyüklük): tek aile
    assert result["tests_after"] == result["tests"]  # sonraki günler ayrı aile
    assert [(row["type"], row["target"]) for row in result["found"]] == [("faiz_artis:TRY", BANK)]
    assert all(row["verdict"] == "fark yok" for row in result["events"][0]["rows"])
    logged = register.all()
    assert len(logged) == 1 and logged[0]["family"] == "olay" and logged[0]["source"] == "sektor"
    assert len(logged[0]["screened_p"]) + logged[0]["screened_more"] == result["tests"] + result["tests_after"]
    sections.table(panel, events.library(panel), kinds, series, register, section="sektor", scope="BIST")
    assert len(register.all()) == 1  # aynı tablo aynı gün ikinci kez kayda yazılmaz


def test_weak_effect_does_not_pass_when_many_series_are_tested_together(tmp_path):
    """Tek seride belirgin görünebilecek küçük etki, aile büyüyünce (çok seri × çok tür) düzeltmeden geçmez."""
    panel = _table(bank_effect=0.004)
    rng = np.random.default_rng(11)
    extra = []
    for k in range(40):
        column = f"close:sektor:BIST/Ek{k:02d}"
        panel[column] = 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, len(DAYS)))
        extra.append({"column": column, "label": column})
    register = trials.Register(tmp_path / trials.FILE)
    series = [*sections.targets(panel, "sektor", "BIST", {**NAMES, **{row["column"]: row["label"] for row in extra}})]
    result = sections.table(panel, events.library(panel), ["faiz_artis:TRY", "enflasyon_yukari:tufe_tr", "enflasyon_asagi:tufe_tr"],
                            series, register, section="sektor", scope="BIST")
    assert result["tests"] == 3 * 42 * 6 and len(result["found"]) <= 2  # 756 ölçümde şansla geçen en çok bir iki satır


def test_a_series_is_not_measured_against_its_own_sharp_move(tmp_path):
    panel = _table()
    series = sections.targets(panel, "makro", "", NAMES)
    result = sections.table(panel, events.library(panel), ["sert_dusus:BZ=F"], series, trials.Register(tmp_path / trials.FILE),
                            section="makro", scope="")
    assert [row["target"] for row in result["events"][0]["rows"]] == ["close:XU100.IS", "close:GC=F"]
    assert result["tests"] == 2 * 6


def _news(target, label):
    return {"provider": "rss", "search": {"status": "ok"}, "searched_at": "2026-12-12T16:00:00Z", "scanned": 12, "failed": {},
            "sources": [], "queries": [], "note": "not", "read": {"tried": 1, "ok": 1},
            "inferred": [{"type": "faiz_artis:TRY", "title": "TCMB faiz artırdı", "summary": "Merkez bankası faiz artırdı.",
                          "date": "2026-12-12", "source": "Örnek Ajans", "url": "https://ornek.example/a", "basis": "sayfa"},
                         {"type": "diger", "title": "Diğer", "summary": "Listede olmayan haber.", "date": "2026-12-12",
                          "source": "Örnek Ajans", "url": "https://ornek.example/b", "basis": "baslik", "basis_why": "okunamadi"},
                         {"type": "sirket:bilanco_kotu", "title": "Kötü bilanço", "summary": "Bir şirket beklentinin altında bilanço açıkladı.",
                          "date": "2026-12-11", "source": "Örnek Ajans", "url": "https://ornek.example/c"}]}


def _run(tmp_path, **kwargs):
    panel = kwargs.pop("panel", None)
    return sections.run(_table() if panel is None else panel, labels=NAMES, register=trials.Register(tmp_path / trials.FILE), **kwargs)


def test_current_mode_uses_recent_measured_events_and_scanned_news(tmp_path):
    panel = _table()
    library = events.library(panel)
    measured = list(dict.fromkeys(row["type"] for row in events.recent(library, as_of=panel.index.max(), days=14)))
    quiet = _run(tmp_path, section="sektor", market="BIST")  # haber istenmedi: sadece ölçülen son olaylar
    assert quiet["section"] == "sektor" and quiet["scope"] == "BIST" and quiet["mode"] == "guncel"
    assert quiet["situation"] is None and quiet["news"] == [] and quiet["as_of"] == panel.index.max().strftime("%Y-%m-%d")
    assert {event["type"] for event in quiet["events"]} | {row["type"] for row in quiet["insufficient"]} == set(measured)
    assert [row["column"] for row in quiet["targets"]] == [BANK, ENERGY]
    result = _run(tmp_path, section="sektor", market="BIST", situation=_news)
    assert result["events"][0]["type"] == "faiz_artis:TRY"  # haberden çıkan türler önce
    assert result["situation"]["provider"] == "rss" and "inferred" not in result["situation"]
    news = result["news"]
    assert [row["type"] for row in news] == ["faiz_artis:TRY", "diger", "sirket:bilanco_kotu"]
    assert [row["status"] for row in news] == ["ölçüldü", "listede yok", "örnek az"]
    assert news[0]["summary"] == "Merkez bankası faiz artırdı." and news[0]["basis"] == "sayfa" and news[0]["found"] == 1
    assert news[1]["basis_why"] == "okunamadi" and news[1]["url"] == "https://ornek.example/b"
    assert result["found"][0]["target"] == BANK and result["note"] and result["size_note"] and result["after_note"]


def test_one_chosen_event_is_measured_alone_and_bad_choices_are_refused(tmp_path):
    result = _run(tmp_path, section="makro", event="faiz_artis:TRY", situation=_news)
    assert result["mode"] == "olay" and [event["type"] for event in result["events"]] == ["faiz_artis:TRY"]
    assert result["situation"] is None and result["news"] == []  # tek olay seçilince haber taranmaz
    assert sorted(row["label"] for row in result["events"][0]["rows"]) == ["Altın", "BIST 100", "Brent petrol"]
    with pytest.raises(ValueError, match="Olay türü"):
        _run(tmp_path, section="makro", event="uydurma:kod")
    with pytest.raises(ValueError, match="Piyasa"):
        _run(tmp_path, section="sektor", market="YOK")
    with pytest.raises(ValueError, match="Bölüm"):
        _run(tmp_path, section="baska")
    empty = _table().drop(columns=[BANK, ENERGY, US_BANK])
    with pytest.raises(ValueError, match="sektör serisi yok"):
        _run(tmp_path, section="sektor", panel=empty)


def test_too_many_current_event_types_are_capped_and_the_skipped_ones_are_named(tmp_path, monkeypatch):
    monkeypatch.setattr(sections, "MAX_TYPES", 1)
    result = _run(tmp_path, section="sektor", market="BIST", situation=_news)
    measured = [event["type"] for event in result["events"]] + [row["type"] for row in result["insufficient"]]
    assert measured == ["faiz_artis:TRY"] and result["skipped"] and all(row["title"] for row in result["skipped"])


def test_failed_news_scan_still_shows_measured_events(tmp_path):
    def broken(target, label):
        raise ask.SearchFailed("Hiçbir haber kaynağı okunamadı (x)")

    result = _run(tmp_path, section="makro", situation=broken)
    assert result["situation"]["search"] == {"status": "hata", "message": "Hiçbir haber kaynağı okunamadı (x)"}
    assert result["news"] == [] and result["mode"] == "guncel"


def test_answer_can_be_asked_for_a_chosen_section_without_classifying_the_question(tmp_path):
    """Hisse bölümü: hedef ve kip arayüzden seçilir; model çağrılmaz, soru metni çözülmez."""
    calls = []

    def model(prompt, schema=None):
        calls.append(prompt)
        return "{}"

    result = ask.answer(_panel(hike_effect=0.03), "Örnek Şirket", symbols=SYMBOLS, labels=LABELS,
                        register=trials.Register(tmp_path / trials.FILE), ask=model, target=TARGET, mode="durum")
    assert result["mode"] == "durum" and result["target"] == TARGET and calls == []
    assert result["understood"]["by"] == "secim" and "current" in result and "view" in result
    with pytest.raises(ValueError, match="hedef"):
        ask.answer(_panel(), "Örnek Şirket", symbols=SYMBOLS, labels=LABELS, register=trials.Register(tmp_path / "b.jsonl"),
                   mode="durum")


def test_api_serves_options_and_both_sections(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page, ask_factory=lambda **kwargs: (lambda prompt: "[]"),
                           news_fetch=lambda url: (_ for _ in ()).throw(OSError("HTTP 403")))
    _table().to_parquet(tmp_path / workspace.PANEL_FILE)
    client = TestClient(app, base_url="http://127.0.0.1")
    options = client.get("/api/causal/sections").json()
    assert options["markets"] == [{"code": "BIST", "sectors": 2}, {"code": "NYSE", "sectors": 1}]
    assert [row["label"] for row in options["macro"]] == ["BIST 100", "Brent petrol", "Altın"]
    kinds = {row["type"]: row for row in options["events"]}
    assert "faiz_artis:TRY" in kinds and kinds["faiz_artis:TRY"]["n"] == 60 and "faiz_artis:EUR" not in kinds  # ölçülebilenler
    answer = client.post("/api/causal/sections", json={"section": "sektor", "market": "BIST", "event": "faiz_artis:TRY"}).json()
    assert answer["found"][0]["target"] == BANK and answer["events"][0]["rows"][0]["label"].startswith("BIST/Banka")
    macro = client.post("/api/causal/sections", json={"section": "makro", "news": True}).json()
    assert macro["mode"] == "guncel" and macro["situation"]["search"]["status"] == "hata"  # kaynak okunamadı: ölçülenler yine gelir
    assert "okunamadı" in macro["situation"]["search"]["message"]
    assert client.post("/api/causal/sections", json={"section": "baska"}).status_code == 422
    assert client.post("/api/causal/sections", json={"section": "sektor", "market": "YOK"}).status_code == 400
    forced = client.post("/api/causal/ask", json={"question": "Örnek Şirket", "target": TARGET, "mode": "durum"}).json()
    assert forced["mode"] == "durum" and forced["understood"]["by"] == "secim"
    assert not (tmp_path / situation.LOG_FILE).exists()  # başarısız tarama haber kaydına yazılmaz
