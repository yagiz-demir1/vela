"""Günün kısa haber listesinin sunucu yolu (G-1611): `GET /api/news/candidates?days=`.

Haber arşivinden (`headline_archive`) son `days` günün olayları `vela.causal.daily_candidates` ile elenir: önemli, en az üç kuruluş
yazmış ve ilgili piyasası normalinin iki katı oynamış (savaş, faiz kararı gibi türler fiyat oynamasa da kalır).

- `events`: kalan olaylar; `days`: her gün hangi adımda kaç olay kaldığı; `missing`: arşiv yoksa nedeni (`pack_sync.why_missing`), dosyaları o an
  değişiyorsa "yenileniyor"; `archive_updated`: arşivin son güncellenmesi.
- `prices_missing`: fiyatı alınamayan ya da eski kalan semboller.
- Yalnız son `MAX_DAYS` gün: fiyattan çıkan tek bilgi "ilgili piyasa bugünlerde alışılmıştan çok oynadı mı"dır (yönü yok); ayrılmış
  dönemin geçmişi bu yoldan okunup kural aranamaz.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Callable

import pandas as pd
from fastapi import FastAPI, Query

from vela.causal import daily_candidates, headline_archive, headline_log
from vela.data import event_effect, market_close, news, pack_sync
from vela.web import news_api

MAX_DAYS = 14
LATE = 3  # bu kadar kapanışı eksik fiyat eskidir (iki gün üst üste tatil olabilir)


def _late(close: pd.Series, symbol: str, now: datetime) -> bool:
    due = pd.bdate_range(close.index[-1] + timedelta(days=1), str(now.date())) if len(close) else ()
    return sum(market_close.is_final(symbol, day, now) for day in due) >= LATE


def register_news_candidate_routes(app: FastAPI, *, read_daily: Callable[[str], pd.DataFrame],
                                   prefetch: Callable[[list[str]], None] = lambda symbols: None) -> None:
    @app.get("/api/news/candidates")
    def news_candidates(days: int = Query(5, ge=1, le=MAX_DAYS)) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        now = datetime.now(UTC)
        until, since = (str((now - timedelta(days=back)).date()) for back in (0, days - 1))
        opened = str((now - timedelta(days=days - 1 + headline_log.EVENT_LIFE)).date())  # olay `since`ten önce başlamış olabilir
        folder = pack_sync.default_dir()
        news_api.auto_archive_refresh(folder)  # haber sayfası açılmamış olabilir: eski arşiv "haber yok" diye okunmasın
        try:
            rows = news_api.archive_table(folder)
            missing = pack_sync.why_missing() if rows is None else None
        except headline_archive.Corrupt:
            rows, missing = None, "yenileniyor"
        rows = pd.DataFrame(columns=list(headline_archive.COLUMNS)) if rows is None else rows[rows["date"].between(opened, until)]
        closes, failed = {}, []
        symbols = daily_candidates.symbols_needed(rows, since, until)
        prefetch(symbols)
        for symbol in symbols:
            try:
                close = read_daily(symbol)["close"].dropna()
            except Exception:  # alınamayan piyasa öbürlerini düşürmesin; cevap eksik olduğunu yazar
                failed.append(symbol)
                continue
            closes[symbol] = event_effect.finished(close[close > 0], symbol, now)
            if _late(closes[symbol], symbol, now):
                failed.append(symbol)
        answer = daily_candidates.daily(rows, closes, since, until, late=failed)
        for report in (report for event in answer["events"] for report in event["reports"]):
            report["url"] = news.safe_url(report["url"])
        return {**answer, "since": since, "until": until, "missing": missing, "prices_missing": failed,
                "archive_updated": headline_archive.read_manifest(folder).get("updated")}
