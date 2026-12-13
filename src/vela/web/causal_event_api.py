"""Nedensellik sekmesinin soru kutusu ve olay bölümleri (G-420 … G-479).

- `GET  /api/causal/events`: olay kütüphanesi (G-420). `POST /api/causal/effect`: olay türü → hedef (G-422).
- `POST /api/causal/stock-view`: hisse görünümü (G-423). `POST /api/causal/analog`: bugüne benzeyen günler (G-422).
- `POST /api/causal/ask`: tek soru kutusu (G-424, G-474). `GET|POST /api/causal/sections`: Sektör / Makro (G-479).
- `POST /api/causal/situation`, `GET|POST /api/causal/situation/budget`, `GET /api/causal/news-log`: güncel durum,
  arama sınırı ve bulunan haberlerin kaydı (G-421, G-470).

13.12 (G-712): `causal_api.register_causal_routes`'tan ayrıldı; ortak yardımcılar `CausalContext`'te. Davranış aynı.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from vela.causal import analog, ask as ask_module, events, headline_log, headlines, news_chain, sections, situation, stock_view, workspace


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


def register_causal_event_routes(app: FastAPI, ctx) -> None:
    """`ctx`: `causal_api.CausalContext` (tablo, kayıt, etiketler, modeller)."""
    table, register, labels, work, check_own_page = ctx.table, ctx.register, ctx.labels, ctx.work, ctx.check_own_page
    make_ask, make_search, news_fetch = ctx.make_ask, ctx.make_search, ctx.news_fetch
    event_log, prediction_log = ctx.event_log, ctx.prediction_log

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
                                         variant="güçlü" if strong else "",
                                         stored=lambda: headline_log.stored(workspace.folder()))  # G-781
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
