"""Sonuç geçmişi API'si (G-117). `create_app` bu yolları bağlar; kayıt ve hesap `vela.results.history`'de (G-113).

- `GET /api/history?kind=&strategy=&target=&limit=`: kayıtlar, en yeni önce (kod hariç). Atölye denemeleri de
  (`kind` "atolye" ya da "parametre", kimlik "atolye-<aday>", `session_id`, `candidate_id`) listeye katılır (G-1190).
- `GET /api/history/{id}`: tek kayıt, kodu dahil.
- `DELETE /api/history/{id}`: siler; sadece kendi sayfamızdan.
- `POST /api/history/compare` `{"ids": [...]}`: seçilen kayıtlar yan yana, deflated Sharpe ile.

`remember(...)`: test yollarının (tek sembol, toplu, tarama) başarılı sonucu kaydetmek için kullandığı yardımcı.
Kayıt başarısız olursa test sonucu yine döner (geçmiş yardımcı bir özelliktir; testi bozmamalı).
"""

import logging
import sqlite3
import threading
from pathlib import Path
from typing import Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from vela.research import store as research_store
from vela.results import history

MAX_COMPARE = 20
log = logging.getLogger(__name__)
OWN_KINDS = ("tek", "toplu", "tarama")
WORKSHOP_KINDS = ("atolye", "parametre")  # G-1190: araştırma tablolarından okunan satırlar
# real_total_return (G-122): enflasyondan arındırılmış getiri; hesaplanamadıysa kayıtta None.
METRIC_KEYS = ("total_return", "sharpe", "max_drawdown", "trades", "real_total_return")
BENCHMARK_KEYS = ("total_return", "sharpe", "max_drawdown", "real_total_return")


class Compare(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_COMPARE)


def remember(results_db: str, *, kind: str, strategy: str, target: str, period: str, cost_bps: float,
             assumptions: dict, params: dict, metrics: dict, benchmark: dict, start: str, end: str,
             code: str | None, equity: pd.Series | None = None, risk_free: pd.Series | None = None) -> int | None:
    """Sonucu geçmişe yazar ve kaydın numarasını döndürür; yazılamazsa None (test sonucu yine gösterilir).

    `risk_free` verilirse deflated Sharpe'ın istatistikleri faizin üstündeki fazla getiriden hesaplanır (G-120).
    """
    try:
        return history.record_result(results_db, {
            "kind": kind, "strategy": strategy, "target": target, "period": period, "cost_bps": float(cost_bps),
            "assumptions": assumptions, "params": params,
            "metrics": {key: metrics.get(key) for key in METRIC_KEYS},
            "benchmark": {key: benchmark.get(key) for key in BENCHMARK_KEYS},
            "stats": history.daily_stats(equity, risk_free=risk_free) if equity is not None else None,
            "start": start, "end": end, "code": code,
        })
    except Exception:  # disk dolu, kilitli dosya vb.: sonuç ekranda kalsın
        return None


def _compress_quietly(results_db: str) -> None:
    from vela.web import backup

    try:
        with backup.exclusive():  # yedekle/geri yükle ile aynı anda veritabanına yazılmaz
            done = research_store.compress_old(results_db)
        if any(done.values()):
            log.info("G-1200 eğri sıkıştırma: %s", done)
    except (sqlite3.Error, OSError) as exc:  # disk dolu, kilitli dosya: kayıtlar eski biçimde okunmaya devam eder
        log.warning("G-1200 eğri sıkıştırma yapılamadı: %s", exc)


def register_history_routes(app: FastAPI, *, results_db: str, check_own_page: Callable[[Request], None]) -> None:
    # G-1200: eski adayların eğrileri arka planda sıkıştırılır (kayıpsız, yedekli; yarıda kalırsa sonraki açılışta sürer).
    threading.Thread(target=_compress_quietly, args=(str(results_db),), daemon=True).start()

    @app.get("/api/history")
    def history_list(kind: Literal["tek", "toplu", "tarama", "atolye", "parametre"] | None = None,
                     strategy: str | None = None, target: str | None = None,
                     limit: int = Query(default=20000, ge=1, le=20000)) -> list[dict]:
        """`history` tablosu ile atölye denemeleri (G-1190) tek listede, en yeni önce; `limit` her kaynağa ayrı uygulanır.
        Sayfa sınırsız ister (G-1260): sıralama ve favori listeleri eski kayıtları da kapsamalı.
        Atölye satırlarının kimliği "atolye-<aday>": karşılaştırmaya ve silmeye girmez, raporu atölyede açılır."""
        own = [] if kind in WORKSHOP_KINDS else history.list_results(
            results_db, kind=kind, strategy=strategy, target=target, limit=limit)
        try:
            found = [] if kind in OWN_KINDS else research_store.history_rows(str(results_db), limit=limit)
        except Exception:  # kilitli ya da bozuk araştırma tablosu testlerin kendi listesini düşürmesin
            found = []
        workshop = [row for row in found
                    if (kind is None or row["kind"] == kind) and (strategy is None or row["strategy"] == strategy)
                    and (target is None or row["target"] == target)]
        return sorted(own + workshop, key=lambda row: row["created_at"], reverse=True)

    @app.get("/api/history/storage")
    def history_storage() -> dict:
        """G-1200: kayıt dosyasının boyutu; `warn`: `WARN_BYTES`'ı geçti (yalnız uyarı, hiçbir şey silinmez)."""
        path = Path(results_db)
        size = path.stat().st_size if path.is_file() else 0
        copies = sum(copy.stat().st_size for copy in research_store.backup_files(str(results_db)))
        return {"bytes": size + copies, "backup_bytes": copies, "limit": research_store.WARN_BYTES,
                "warn": size + copies > research_store.WARN_BYTES}

    @app.post("/api/history/compare")
    def history_compare(body: Compare) -> list[dict]:
        try:
            rows = history.comparison(results_db, body.ids)
            for row in rows:  # reel getiri (G-118, G-122) kayıttan eklenir; eski kayıtta ya da veri eksikse None
                record = history.get_result(results_db, row["id"])
                row["real_total_return"] = record["metrics"].get("real_total_return")
                row["bench_real_total_return"] = record["benchmark"].get("real_total_return")
            return rows
        except KeyError:
            raise HTTPException(404, "Seçilen kayıtlardan biri artık yok; listeyi yenile.") from None

    @app.get("/api/history/{result_id}")
    def history_get(result_id: int) -> dict:
        try:
            return history.get_result(results_db, result_id)
        except KeyError:
            raise HTTPException(404, f"Kayıt bulunamadı: {result_id}") from None

    @app.delete("/api/history/{result_id}")
    def history_delete(request: Request, result_id: int) -> dict:
        check_own_page(request)
        try:
            history.delete_result(results_db, result_id)
        except KeyError:
            raise HTTPException(404, f"Kayıt bulunamadı: {result_id}") from None
        return {"status": "ok"}
