"""Nedensellik sekmesinin API'si (G-146, nedensellik 7. parça; Strateji atölyesi → Nedensellik).

Sektör düzeyi varsayılandır; hisse sütunu sadece kullanıcının kendi yazdığı zincirde (açık soru) kullanılabilir,
arama ve Gemini önerisinde hiç yoktur.

- `GET  /api/causal/status`: tablonun durumu (kuruluyor mu, kaçıncı sembolde, son gün).
- `POST /api/causal/build`: tabloyu arka planda kurar ya da günceller.
- `GET  /api/causal/columns`: seçilebilir sütunlar (gruplu); `stocks=true` ile hisseler de.
- `POST /api/causal/chain`: kullanıcının zinciri (hipotez): bulma + doğrulama + FDR, kayda girer.
- `POST /api/causal/search`: verilen nedenden sektör zinciri araması (taranan her aday deneme).
- `POST /api/causal/propose`: Gemini zincir önerir, motor ölçer, ileri kayda alır.
- `POST /api/causal/question`: Türkçe soruyu tek zincir tarifine çevirir (G-153; ölçmez, deneme sayılmaz). Soruda
  geçen hisse kullanılabilir. `strong=true` ("Güçlü model (ücretli)") öneri ve soruda ücretli Pro modeli kullanır.
- `POST /api/causal/ask`: tek soru kutusu (G-424): soru → olay etkisi, hisse görünümü ya da güncel durum. `chain=true` (G-474):
  soru öncül sayılır; Gemini zincir kurar, motor her adımı etiketler (`news_chain.build`).
- `GET  /api/causal/event-forward`: olay tahminlerinin ileri testi (G-425); karne `events` altında sayılarını verir.
- `GET  /api/causal/chain-predictions`: zincir tahminlerinin (G-475) durumu ve taban orana karşı karnesi.
- `POST /api/causal/loop`: otomatik araştırma döngüsünün bir turu (G-155): günlük tur sınırı, ücretli anahtara geçiş
  varsayılan kapalı (`paid_fallback`), hisse sadece `stocks=true` ile. `GET /api/causal/loop`: bugünkü tur sayacı.
- `POST /api/causal/explain`: bir zincir sonucunu Gemini sade dille anlatır; sayı denetiminden geçmeyen metin
  gösterilmez (G-154). Zincir ve öneri sonuçları ayrıca `summary` (motorun sayılarından kısa özet) taşır.
- `POST /api/causal/confound`: ortak neden kontrolü (G-173).
- `POST /api/causal/auto`: sade zincir (G-371): neden (+ hedef) verilir; yön, gecikme ve ara adımları motor seçer,
  `gemini=true` ise aday serileri Gemini önerir (model ölçüm görmez; hata verirse bütün havuz taranır).
- `POST /api/causal/deep`: derin aramayı arka planda başlatır (G-372; aynı anda tek iş); `GET /api/causal/deep`:
  ilerleme (geçiş, taranan aday) ve bitince sonuç.
- `GET  /api/causal/trials`: bütün denemelerin güncel FDR tablosu; `GET /api/causal/forward`: ileri kayıt durumu.
- `GET  /api/causal/scorecard`: kaynağa göre YZ karnesi (G-172).
- `GET  /api/causal/chain-card`: zincir karnesi, geçmiş hüküm ve ileri sonuç tek tabloda (G-205).
  `POST /api/causal/forward` {trial_id}: kayıttaki bir zinciri (kullanıcının, taramanın) ileri teste ekler.
- `POST /api/causal/sharp`: bir serinin sert hareketleri ve açıklamaları (isteğe bağlı Gemini haber etiketi).
- `POST /api/causal/relation`: zincir bir tarihten önce / sonra değişti mi.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from vela.causal import analog, ask as ask_module, auto, chain_card, confound, deep, events, explain, forward, headlines, loop, news_chain, propose, question, scorecard, search, sections, sharp, situation, stock_view, trials, workspace
from vela.data import news, news_sync

MARKETS = {"BIST": "close:XU100.IS", "XETRA": "close:^GDAXI", "NASDAQ": "close:^NDX", "NYSE": "close:^GSPC",
           "LSE": "close:^FTSE", "TSE": "close:^N225"}


class ChainBody(BaseModel):
    spec: dict
    label: str | None = Field(None, max_length=300)


class ForwardBody(BaseModel):
    trial_id: int


class SearchBody(BaseModel):
    cause: dict
    depth: int = Field(2, ge=2, le=3)
    beam: int = Field(3, ge=1, le=4)
    market: bool = False


class ProposeBody(BaseModel):
    request: str = Field(..., min_length=3, max_length=1000)
    count: int = Field(3, ge=1, le=propose.MAX_COUNT)
    strong: bool = False


class QuestionBody(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    strong: bool = False


class SharpBody(BaseModel):
    column: str
    since: str | None = None
    label: bool = False
    refresh_news: bool = False


class LoopBody(BaseModel):
    request: str = Field(..., min_length=3, max_length=1000)
    count: int = Field(2, ge=1, le=propose.MAX_COUNT)
    strong: bool = False
    paid_fallback: bool = False
    stocks: bool = False


class ExplainBody(BaseModel):
    result: dict
    strong: bool = False


class RelationBody(BaseModel):
    spec: dict
    split: str


class ContraryBody(BaseModel):
    spec: dict
    label: bool = False


class AutoBody(BaseModel):
    cause: dict
    target: str | None = Field(None, max_length=200)
    gemini: bool = False
    strong: bool = False


class DeepBody(BaseModel):
    cause: dict


class ConfoundBody(BaseModel):
    spec: dict
    mechanism: str | None = Field(None, max_length=500)
    gemini: bool = False
    strong: bool = False


class SituationBody(BaseModel):
    target: str = Field(max_length=200)
    days: int = Field(situation.WINDOW_DAYS, ge=1, le=60)
    refresh: bool = False
    strong: bool = False


class EffectBody(BaseModel):
    type: str = Field(max_length=100)
    target: str = Field(max_length=200)


class AnalogBody(BaseModel):
    target: str = Field(max_length=200)


class AskBody(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    target: str | None = Field(None, max_length=200)
    news: bool = False  # güncel haberler de kullanılsın (kaynak: `news_source`)
    # G-477: "rss" = haber sitelerinin RSS başlıkları, Gemini ön elemesi (ücretsiz anahtar yeter);
    # "google" = Google aramalı Gemini (ücretli anahtar; aylık sınıra sayılır)
    news_source: Literal["rss", "google"] = "google"
    strong: bool = False
    refresh: bool = False  # G-470: son 24 saatte aranmış olsa da haberleri yeniden ara
    chain: bool = False  # G-474: soru bir öncül sayılır; Gemini zincir kurar, motor adımları etiketler
    mode: Literal["hisse", "durum"] | None = None  # G-479: kip arayüzden seçildi (hedefle birlikte); soru çözülmez


class SectionBody(BaseModel):
    """G-479: Sektör / Makro bölümü. `event` boşsa güncel olaylar; `news`: haber sitelerinin başlıkları da taransın."""
    section: Literal["sektor", "makro"]
    market: str = Field("", max_length=40)
    event: str = Field("", max_length=80)
    news: bool = False
    strong: bool = False
    refresh: bool = False


class SearchLimitBody(BaseModel):
    limit: int = Field(ge=0, le=100000)


def _headlines_path() -> Path:
    return workspace.folder() / "haberler.csv"


def register_causal_routes(app: FastAPI, *, work: workspace.Workspace, check_own_page: Callable[[Request], None],
                           ask_factory: Callable[[], Callable[[str], str]] | None = None,
                           news_fetch: Callable[[str], bytes | str] | None = None,
                           news_refresh: Callable[[Path], dict] | None = None,
                           search_factory: Callable[..., Callable[..., dict]] | None = None) -> None:
    """ask_factory(): istem → metin döndüren işlev (Gemini); testlerde sahte. `ask_factory(strong=True)` güçlü
    (ücretli) modeli ister; güçlü model hiç istenmeyen yerde factory argümansız çağrılır. news_fetch: başlık okuyucu.
    news_refresh(yol) → özet: "Başlıkları güncelle" (G-167); testlerde sahte, yoksa `news_sync.refresh`.
    search_factory(strong=False) → Google aramalı istek işlevi (G-421, `situation.Search`); testlerde sahte."""

    def ask_default(strong: bool = False, paid_fallback: bool = True) -> Callable[[str], str]:
        from vela.research.gemini import GeminiProposer, QuotaExhausted
        from vela.research.keys import load_keys
        try:
            return GeminiProposer(load_keys(), strong=strong, paid_fallback=paid_fallback).ask
        except QuotaExhausted as error:
            raise HTTPException(400, str(error)) from None

    factory = ask_factory or ask_default

    def search_default(strong: bool = False) -> Callable[..., dict]:
        from vela.research.gemini import GeminiProposer, QuotaExhausted
        from vela.research.keys import load_keys
        try:
            return GeminiProposer(load_keys(), strong=strong, search=True).search
        except QuotaExhausted as error:
            raise HTTPException(400, str(error)) from None

    make_search = search_factory or search_default

    def make_ask(strong: bool = False, paid_fallback: bool = True) -> Callable[[str], str]:
        if strong:
            return factory(strong=True)
        return factory() if paid_fallback else factory(paid_fallback=False)

    def table() -> pd.DataFrame:
        try:
            return work.load()
        except FileNotFoundError:
            raise HTTPException(409, "Veri tablosu henüz kurulmadı: önce \"Veriyi hazırla\"ya bas.") from None

    def register() -> trials.Register:
        return trials.Register(workspace.folder() / trials.FILE)

    def forward_log() -> forward.ForwardLog:
        return forward.ForwardLog(workspace.folder() / forward.FILE)

    def event_log() -> forward.EventLog:  # G-425: olay tahminlerinin ileri test kaydı
        return forward.EventLog(workspace.folder() / forward.EVENT_FILE)

    def prediction_log() -> forward.PredictionLog:  # G-475: zincir tahminlerinin ileri kaydı
        return forward.PredictionLog(workspace.folder() / forward.PREDICTION_FILE)

    forward_lock = threading.Lock()

    def tracked_trials() -> list[int]:
        """İleri testteki denemelerin numaraları (G-205; tablo gerekmez)."""
        return sorted({e["trial_id"] for e in forward_log().all() if e.get("trial_id") is not None})

    def reject_log() -> propose.RejectLog:  # G-168: reddedilen öneriler sonraki istemde gösterilir
        return propose.RejectLog(workspace.folder() / propose.REJECT_FILE)

    def checked_spec(spec: dict, panel: pd.DataFrame) -> dict:
        """Kullanıcının zinciri: bütün sütunlar tabloda olmalı (hisse serbest: açık soru)."""
        allowed = {c for c in panel.columns}
        try:
            return propose.normalize({"mechanism": "-", **spec}, allowed)["spec"]
        except ValueError as error:
            raise HTTPException(400, f"Zincir geçersiz: {error}") from None

    def labels(panel: pd.DataFrame) -> dict[str, str]:
        guide = propose.allowed_columns(panel, work.symbols, allow_stocks=True)
        return {column: label for items in guide.values() for column, label in items}

    def with_summary(result: dict, names: dict[str, str]) -> dict:
        try:
            result["summary"] = explain.summary(result, names)
        except (KeyError, TypeError, ValueError, IndexError):  # özet yazılamazsa ölçülen sonuç yine gösterilir
            result["summary"] = None
        return result

    @app.get("/api/causal/status")
    def causal_status() -> dict:
        state = work.status()
        state.update({"trials": trials.family_size(register()), "forward": len(forward_log().all())})
        return state

    @app.post("/api/causal/build")
    def causal_build(request: Request) -> dict:
        check_own_page(request)
        started = work.start()
        return {"started": started, **work.status()}

    @app.get("/api/causal/columns")
    def causal_columns(stocks: bool = False) -> dict:
        panel = table()
        guide = propose.allowed_columns(panel, work.symbols, allow_stocks=stocks)
        return {"groups": [{"title": title, "columns": [{"column": c, "label": label} for c, label in items]}
                           for title, items in guide.items()]}

    @app.get("/api/causal/events")
    def causal_events(days: int = 30) -> dict:
        """Olay kütüphanesi (G-420): tür başına geçmiş örnek sayısı ve son `days` günün olayları."""
        if not 1 <= days <= 20000:
            raise HTTPException(400, "Gün sayısı 1 ile 20000 arasında olmalı")
        panel = table()
        if panel.empty:
            raise HTTPException(409, "Veri tablosu henüz kurulmadı: önce \"Veriyi hazırla\"ya bas.")
        library = events.library(panel)
        as_of = panel.index.max()
        return {"types": events.summary(library), "recent": events.recent(library, as_of=as_of, days=days),
                "total": int(len(library)), "as_of": as_of.strftime("%Y-%m-%d"),
                "first": library["date"].min().strftime("%Y-%m-%d") if len(library) else None,
                "last": library["date"].max().strftime("%Y-%m-%d") if len(library) else None}

    @app.post("/api/causal/effect")
    def causal_effect(body: EffectBody, request: Request) -> dict:
        """Olay türü → hedef (G-422): tepki, 1 hafta, 1 ay pencerelerinde taban orana göre."""
        check_own_page(request)
        panel = table()
        try:
            result = analog.event_effect(panel, events.library(panel), body.type, body.target)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        result["label"] = labels(panel).get(body.target, body.target)
        return result

    @app.post("/api/causal/stock-view")
    def causal_stock_view(body: AnalogBody, request: Request) -> dict:
        """Hisse görünümü (G-423): hedefi etkileyen doğrudan olaylar (tek şans düzeltmesiyle) ve kayıttaki zincirler."""
        check_own_page(request)
        panel = table()
        try:
            result = stock_view.view(panel, events.library(panel), body.target, register())
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        result["label"] = labels(panel).get(body.target, body.target)
        return result

    @app.post("/api/causal/ask")
    def causal_ask(body: AskBody, request: Request) -> dict:
        """Tek soru kutusu (G-424): soru → kip (olay / hisse / durum) + hedef; sayılar motordan. Model sadece soruyu
        çözer; cevap vermezse kural tabanlı çözüm kullanılır. `news=true` durum kipinde haber araması yapar."""
        check_own_page(request)
        panel = table()
        names = labels(panel)

        model, current = news_reader(panel, strong=body.strong, refresh=body.refresh, source=body.news_source)
        try:
            if body.chain:  # G-474: zinciri model kurar (kural tabanlı yedeği yok); her adımı motor etiketler
                return news_chain.build(panel, body.question.strip(), symbols=work.symbols, labels=names,
                                        register=register(), ask=model, target=body.target or None,
                                        situation=current if body.news else None, prediction_log=prediction_log())
            return ask_module.answer(panel, body.question.strip(), symbols=work.symbols, labels=names,
                                     register=register(), ask=model, target=body.target or None,
                                     situation=current if body.news else None, event_log=event_log(), mode=body.mode)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    def news_reader(panel: pd.DataFrame, *, strong: bool, refresh: bool, source: str):
        """(model, güncel haber okuyucu). Okuyucu `situation.run` biçiminde sonuç döner; yapılamazsa `SearchFailed`."""
        def model(prompt: str, schema: dict | None = None) -> str:  # anahtar ancak model gerçekten gerekiyorsa okunur
            try:
                inner = make_ask(strong)
            except HTTPException as error:
                raise RuntimeError(str(error.detail)) from None
            return ask_module._call(inner, prompt, schema)

        def current(target: str, label: str) -> dict:
            def search(prompt: str, schema: dict | None = None) -> dict:
                return make_search(strong=strong)(prompt, schema=schema)

            try:
                if source == "rss":  # G-477: hedeften bağımsız genel gündem; arama sınırına sayılmaz
                    return headlines.run(panel, model, cache=situation.Cache(workspace.folder() / situation.CACHE_FILE),
                                         fetch=news_fetch, today=situation.now(), refresh=refresh, log=news_log(),
                                         variant="güçlü" if strong else "")
                return situation.run(panel, target, label, search, budget=search_budget(),
                                     cache=situation.Cache(workspace.folder() / situation.CACHE_FILE),
                                     today=situation.now(), variant="güçlü" if strong else "",
                                     refresh=refresh, log=news_log())
            except HTTPException as error:
                raise ask_module.SearchFailed(str(error.detail)) from None
            except headlines.Unreadable as error:
                raise ask_module.SearchFailed(str(error)) from None
            except Exception as error:  # kota, ağ: ölçülen olaylar yine gösterilir
                raise ask_module.SearchFailed(f"Gemini: {error}") from None

        return model, current

    @app.get("/api/causal/sections")
    def causal_section_options() -> dict:
        """Sektör / Makro bölümlerinin seçenekleri (G-479): sektör serisi olan piyasalar, piyasa göstergeleri ve
        ölçülebilen (geçmişte yeterli örneği olan) olay türleri."""
        panel = table()
        library = events.library(panel)
        return {"markets": sections.markets(panel), "macro": sections.targets(panel, "makro", "", {}),
                "events": [{"type": row["type"], "title": row["title"], "group": row["group"], "n": row["n"]}
                           for row in events.summary(library) if row["enough"]]}

    @app.post("/api/causal/sections")
    def causal_sections(body: SectionBody, request: Request) -> dict:
        """Sektör / Makro bölümü (G-479): olay türleri (güncel olaylar ya da seçilen tek tür) bütün sektör serilerine
        ya da piyasa göstergelerine karşı tek tabloda, tek şans düzeltmesiyle ölçülür. Haberler haber sitelerinin RSS
        başlıklarından gelir (hedeften bağımsız genel gündem)."""
        check_own_page(request)
        panel = table()
        _, current = news_reader(panel, strong=body.strong, refresh=body.refresh, source="rss")
        try:
            return sections.run(panel, labels=labels(panel), register=register(), section=body.section,
                                market=body.market.strip(), event=body.event.strip(),
                                situation=current if body.news else None)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    @app.post("/api/causal/analog")
    def causal_analog(body: AnalogBody, request: Request) -> dict:
        """Bugüne benzeyen geçmiş günler ve sonrasında hedefin yaptığı (G-422)."""
        check_own_page(request)
        panel = table()
        try:
            result = analog.similar(panel, body.target)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        result["label"] = labels(panel).get(body.target, body.target)
        return result

    def search_budget() -> situation.Budget:
        return situation.Budget(workspace.folder() / situation.BUDGET_FILE)

    def news_log() -> situation.NewsLog:
        return situation.NewsLog(workspace.folder() / situation.LOG_FILE)

    @app.get("/api/causal/news-log")
    def causal_news_log(limit: int = Query(50, ge=1, le=500)) -> dict:
        """Aramayla bulunan haberlerin kalıcı kaydı (G-470): en yeni bulunan üstte; `hours`: yeniden aramama süresi."""
        log = news_log()
        return {"items": log.items(limit), "searches": log.count(), "hours": situation.MAX_AGE_HOURS}

    @app.post("/api/causal/situation")
    def causal_situation(body: SituationBody, request: Request) -> dict:
        """Güncel durum (G-421): ölçülen son olaylar + Gemini'nin Google aramasıyla bulduğu haberlerin olay türleri."""
        check_own_page(request)
        panel = table()
        names = labels(panel)
        if body.target not in names:
            raise HTTPException(400, "Hedef seri tabloda yok")
        budget = search_budget()
        cache = situation.Cache(workspace.folder() / situation.CACHE_FILE)

        def search(prompt: str, schema: dict | None = None) -> dict:  # anahtar ancak arama gerçekten yapılacaksa okunur
            return make_search(strong=body.strong)(prompt, schema=schema)

        try:
            return situation.run(panel, body.target, names[body.target], search, budget=budget, cache=cache,
                                 today=situation.now(), days=body.days, refresh=body.refresh,
                                 variant="güçlü" if body.strong else "", log=news_log())
        except HTTPException:
            raise
        except Exception as error:  # model hatası (kota, ağ) ekranda okunur
            raise HTTPException(502, f"Gemini: {error}") from None

    @app.get("/api/causal/situation/budget")
    def causal_situation_budget() -> dict:
        return search_budget().state(situation.now())

    @app.post("/api/causal/situation/budget")
    def causal_situation_limit(body: SearchLimitBody, request: Request) -> dict:
        check_own_page(request)
        budget = search_budget()
        budget.set_limit(body.limit)
        return budget.state(situation.now())

    @app.post("/api/causal/chain")
    def causal_chain(body: ChainBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        spec = checked_spec(body.spec, panel)
        result = trials.evaluate(panel, spec, register(), source="hipotez", label=body.label)
        return with_summary(result, labels(panel))

    @app.post("/api/causal/search")
    def causal_search(body: SearchBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        try:
            cause = propose.normalize_cause(body.cause, set(panel.columns), propose.stock_columns(work.symbols))
            return search.search(panel, cause, register=register(), depth=body.depth, beam=body.beam,
                                 market_by_exchange=MARKETS if body.market else None, label="arama")
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    @app.post("/api/causal/propose")
    def causal_propose(body: ProposeBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        ask = make_ask(body.strong)
        try:
            result = propose.propose(panel, body.request, ask, register(), forward_log(), count=body.count,
                                     symbols=work.symbols, reject_log=reject_log())
        except HTTPException:
            raise
        except Exception as error:  # model hatası (kota, ağ) ekranda okunur
            raise HTTPException(502, f"Gemini: {error}") from None
        names = labels(panel)
        for item in result["chains"]:
            with_summary(item, names)
        return result

    @app.post("/api/causal/question")
    def causal_question(body: QuestionBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        ask = make_ask(body.strong)
        try:
            return question.translate(panel, body.question, ask, symbols=work.symbols)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        except HTTPException:
            raise
        except Exception as error:  # model hatası (kota, ağ) ekranda okunur
            raise HTTPException(502, f"Gemini: {error}") from None

    def budget() -> loop.Budget:
        return loop.Budget(workspace.folder() / loop.FILE)

    @app.get("/api/causal/loop")
    def causal_loop_state() -> dict:
        return budget().state()

    @app.post("/api/causal/loop")
    def causal_loop(body: LoopBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        rounds = budget()
        if body.strong and not body.paid_fallback:
            raise HTTPException(400, "Güçlü model ücretlidir: döngüde kullanmak için \"Ücretsiz kota bitince ücretli "
                                     "anahtara geç\" kutusunu da işaretle ya da \"Güçlü model\" kutusunu kapat.")
        if rounds.left() <= 0:  # model hiç kurulmadan (anahtar okunmadan) dur
            try:
                rounds.take()
            except loop.LimitReached as error:
                raise HTTPException(429, str(error)) from None
            rounds.give_back()
        ask = make_ask(body.strong, body.paid_fallback)
        try:
            result = loop.run_round(panel, body.request, ask, register(), forward_log(), rounds, count=body.count,
                                    symbols=work.symbols, allow_stocks=body.stocks, reject_log=reject_log())
        except loop.LimitReached as error:
            raise HTTPException(429, str(error)) from None
        except HTTPException:
            raise
        except Exception as error:  # model hatası (kota, ağ) ekranda okunur
            raise HTTPException(502, f"Gemini: {error}") from None
        names = labels(panel)
        for item in result["chains"]:
            with_summary(item, names)
        return result

    @app.post("/api/causal/explain")
    def causal_explain(body: ExplainBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        try:
            for key in ("spec", "discovery", "confirmation"):
                if not isinstance(body.result.get(key), dict):
                    raise ValueError(f"sonuçta {key} yok")
            names = labels(panel)
        except ValueError as error:
            raise HTTPException(400, f"Sonuç okunamadı: {error}") from None
        ask = make_ask(body.strong)
        try:
            return explain.explain(body.result, ask, names)
        except HTTPException:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(400, f"Sonuç okunamadı: {error}") from None
        except Exception as error:  # model hatası (kota, ağ) ekranda okunur
            raise HTTPException(502, f"Gemini: {error}") from None

    @app.get("/api/causal/trials")
    def causal_trials() -> dict:
        reg = register()
        return {"rows": list(reversed(trials.fdr_table(reg))), "family": trials.family_size(reg), "q": trials.Q,
                "tracked": tracked_trials()}

    @app.get("/api/causal/scorecard")
    def causal_scorecard(forward_counts: bool = True) -> dict:
        """G-172: kaynağa göre karne (Gemini, tarama, kullanıcı). Tablo yoksa ya da `forward_counts=false` ise ileri
        test ölçülmez (`forward_available: false`); arayüz sayıları zaten çektiği ileri test listesinden doldurur."""
        rows = None
        if forward_counts:
            try:
                rows = forward.check_all(table(), forward_log(), symbols=work.symbols)
            except HTTPException:
                rows = None
        try:
            event_rows = forward.check_events(table(), event_log())
        except HTTPException:
            event_rows = None
        return scorecard.scorecard(register(), rows, event_rows=event_rows)

    @app.get("/api/causal/event-forward")
    def causal_event_forward() -> dict:
        """Olay tahminlerinin ileri testi (G-425): kayıttan sonraki olaylarla her tahminin durumu."""
        panel = table()
        names = labels(panel)
        rows = forward.check_events(panel, event_log())
        for row in rows:
            row["label"] = names.get(row.get("target"), row.get("target"))
        return {"rows": list(reversed(rows)), "min_events": forward.MIN_EVENTS}

    @app.get("/api/causal/chain-predictions")
    def causal_chain_predictions() -> dict:
        """Zincir tahminlerinin ileri testi (G-475): her tahminin durumu (en yeni cevap üstte, cevabın içinde ana
        tahmin önce) ve ilk sıradaki tahminlerin karnesi."""
        rows = forward.check_predictions(table(), prediction_log())
        newest = sorted(rows, key=lambda row: (row.get("made_at") or "", -int(row.get("rank") or 1)), reverse=True)
        return {"rows": newest, "score": forward.score_predictions(rows), "min": forward.MIN_PREDICTIONS}

    @app.get("/api/causal/forward")
    def causal_forward() -> dict:
        panel = table()
        return {"rows": list(reversed(forward.check_all(panel, forward_log(), symbols=work.symbols)))}

    @app.post("/api/causal/forward")
    def causal_forward_add(body: ForwardBody, request: Request) -> dict:
        """G-205: kayıttaki zinciri ileri teste ekler; başlangıç ertesi iş günü (Gemini önerisiyle aynı kural)."""
        check_own_page(request)
        row = next((r for r in register().all() if r.get("id") == body.trial_id and r.get("spec")), None)
        if row is None:
            raise HTTPException(404, f"Kayıtta {body.trial_id} numaralı zincir yok.")
        log = forward_log()
        with forward_lock:  # iki sekmeden aynı anda eklense de bir kez girer
            if body.trial_id in tracked_trials():
                raise HTTPException(409, "Bu zincir zaten ileri testte.")
            return log.add_chain(row["spec"], source=row.get("source") or "hipotez", label=row.get("label"),
                                 trial_id=body.trial_id, start=forward.start_after())

    @app.get("/api/causal/chain-card")
    def causal_chain_card() -> dict:
        panel = table()
        rows = forward.check_all(panel, forward_log(), symbols=work.symbols)
        today = panel.index.max().strftime("%Y-%m-%d") if len(panel) else None
        card = chain_card.card(trials.fdr_table(register()), rows, today=today)
        return {**card, "rows": list(reversed(card["rows"]))}

    @app.post("/api/causal/sharp")
    def causal_sharp(body: SharpBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        if body.column not in panel.columns:
            raise HTTPException(400, f"Tabloda yok: {body.column}")
        path = _headlines_path()
        warning = news_info = None
        if body.refresh_news:
            try:  # G-167: gizli arşiv (anahtar varsa) + resmi akışlar + KAP/NSM (30 dakikada bir)
                summary = (news_refresh or partial(news_sync.refresh, fetch=news_fetch))(path)
                news_info = news_sync.note(summary)
                failed = {code: reason for code, reason in summary["failed"].items()
                          if code not in news_sync.COMPANY_SOURCES}  # KAP/NSM hatası notta yazar
                if failed:
                    warning = "Okunamayan başlık kaynakları: " + "; ".join(
                        f"{code} ({reason})" for code, reason in failed.items())
            except OSError as error:
                warning = f"Başlıklar güncellenemedi: {error}"
        ask = make_ask() if body.label else None
        try:
            since = pd.Timestamp(body.since) if body.since else None
        except ValueError:
            raise HTTPException(400, f"Tarih okunamadı: {body.since}") from None
        result = sharp.explain(panel, body.column, headlines=news.load(path), ask=ask, since=since)
        result["warning"] = warning
        result["news_info"] = news_info
        result["moves"] = list(reversed(result["moves"]))  # en yeni üstte
        return result

    @app.post("/api/causal/relation")
    def causal_relation(body: RelationBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        try:
            return sharp.relation_change(panel, checked_spec(body.spec, panel), body.split)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    @app.post("/api/causal/auto")
    def causal_auto(body: AutoBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        ask = None
        if body.gemini:
            try:
                ask = make_ask(body.strong)
            except HTTPException as error:  # anahtar yok: arama modelsiz sürer, neden notta yazar
                reason = str(error.detail)

                def ask(prompt: str) -> str:
                    raise RuntimeError(reason)
        try:
            result = auto.auto_chain(panel, body.cause, work.symbols, register(), target=body.target or None, ask=ask,
                                     market_by_exchange=None)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        names = labels(panel)
        for item in result["chains"]:
            with_summary(item, names)
        for item in result["suggested"]:
            item["label"] = names.get(item["column"], item["column"])
        return result

    _deep_routes(app, table=table, register=register, symbols=lambda: work.symbols, check_own_page=check_own_page,
                 tracked_trials=tracked_trials)
    _confound_routes(app, table=table, checked_spec=checked_spec, make_ask=make_ask, symbols=work.symbols,
                     check_own_page=check_own_page)

    @app.post("/api/causal/contrary")
    def causal_contrary(body: ContraryBody, request: Request) -> dict:
        """G-156: ilişkiye rağmen ters giden vakalar ve olası sebepleri (hakem motor; model sadece başlık seçer)."""
        check_own_page(request)
        panel = table()
        ask = make_ask() if body.label else None
        try:
            return sharp.contrary(panel, checked_spec(body.spec, panel), headlines=news.load(_headlines_path()), ask=ask)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None


def _deep_routes(app, *, table, register, symbols, check_own_page, tracked_trials) -> None:
    """G-372: derin arama arka plan işi. Durum bellekte tutulur (program kapanınca gider; zincirler kayıtta kalır)."""
    lock = threading.Lock()
    state: dict = {"running": False, "progress": None, "result": None, "error": None}

    def work(panel: pd.DataFrame, cause: dict) -> None:
        def progress(update: dict) -> None:
            with lock:
                state["progress"] = update

        try:
            result = deep.run(panel, cause, symbols(), register(), progress=progress)
            with lock:
                state.update({"result": result, "error": None})
        except Exception as error:  # iş parçacığında kalan hata ekranda okunur
            with lock:
                state.update({"result": None, "error": str(error)})
        finally:
            with lock:
                state["running"] = False

    @app.get("/api/causal/deep")
    def causal_deep_state() -> dict:
        with lock:
            snapshot = dict(state)
        return {**snapshot, "tracked": tracked_trials()}

    @app.post("/api/causal/deep")
    def causal_deep(body: DeepBody, request: Request) -> dict:
        check_own_page(request)
        panel = table()
        try:
            cause = propose.normalize_cause(body.cause, set(panel.columns))
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        with lock:
            if state["running"]:
                raise HTTPException(409, "Derin arama zaten sürüyor; bitmesini bekle.")
            state.update({"running": True, "progress": None, "result": None, "error": None})
        threading.Thread(target=work, args=(panel, cause), daemon=True, name="vela-derin-arama").start()
        return {"started": True}


def _confound_routes(app, *, table, checked_spec, make_ask, symbols, check_own_page) -> None:
    @app.post("/api/causal/confound")
    def causal_confound(body: ConfoundBody, request: Request) -> dict:
        """G-173: ortak neden kontrolü. Adaylar: varsayılanlar (+ istenirse Gemini'nin önerdikleri; model sonuç görmez).
        Bulma ve doğrulama dönemi ayrı ölçülür; deneme değildir (kayda girmez)."""
        check_own_page(request)
        panel = table()
        spec = checked_spec(body.spec, panel)
        columns = confound.default_confounders(panel, spec)
        reasons = {c: "varsayılan aday" for c in columns}
        proposed, rejected = [], []
        if body.gemini:
            guide = propose.allowed_columns(panel, symbols, allow_stocks=False)
            try:
                proposed, rejected = confound.propose_confounders(spec, body.mechanism or "", guide,
                                                                  make_ask(body.strong))
            except HTTPException:
                raise
            except Exception as error:  # model hatası (kota, ağ) ekranda okunur
                raise HTTPException(502, f"Gemini: {error}") from None
            for item in proposed:
                if item["column"] not in reasons:
                    columns.append(item["column"])
                reasons[item["column"]] = f"Gemini: {item['reason']}"
        try:
            periods = {name: confound.check(panel, spec, columns, period=period, reasons=reasons)
                       for name, period in (("discovery", trials.DISCOVERY), ("confirmation", trials.CONFIRMATION))}
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        return trials._clean({**periods, "proposed": proposed, "rejected": rejected, "note": confound.NOTE})


def default_workspace(*, read_daily, prefetch) -> workspace.Workspace:
    from vela.data.symbols import load_symbols
    from vela.web.calendar_api import calendar_path
    from vela.data import calendar

    def rows():
        path = calendar_path()
        try:
            return calendar.load(path) if path.is_file() else []
        except Exception:
            return []

    return workspace.Workspace(symbols=load_symbols, read_daily=read_daily, prefetch=prefetch,
                               calendar_rows=rows)
