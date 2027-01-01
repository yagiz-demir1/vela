"""Sonuç geçmişi API'si (G-117). `create_app` bu yolları bağlar; kayıt ve hesap `vela.results.history`'de (G-113).

- `GET /api/history?kind=&strategy=&target=&limit=`: kayıtlar, en yeni önce (kod hariç). Atölye denemeleri de
  (`kind` "atolye" ya da "parametre", kimlik "atolye-<aday>", `session_id`, `candidate_id`) listeye katılır (G-1190).
- `GET /api/history/{id}`: tek kayıt: kodu, ayrıntısı (`detail`), deflated Sharpe'ı, testteki parametrelerle kodu
  (`code_used`) ve gördüğü semboller (`seen_symbols`; G-1262, G-1263).
  İkisinde de eski veriyle üretilmiş kayıt `validity` taşır (G-2124, `results.validity`).
- `DELETE /api/history/{id}`: siler; sadece kendi sayfamızdan.
- `POST /api/history/compare` `{"ids": [...]}`: seçilen kayıtlar yan yana, deflated Sharpe ile.

`remember(...)`: test yollarının (tek sembol, toplu, tarama) başarılı sonucu kaydetmek için kullandığı yardımcı.
Kayıt başarısız olursa test sonucu yine döner (geçmiş yardımcı bir özelliktir; testi bozmamalı).
"""

import logging
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path
from typing import Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from vela.research import exam
from vela.research import store as research_store
from vela.research.chance import latest_chances
from vela.research.param_grid import code_params, with_params
from vela.results import history, validity
from vela.results.db import sleeve_symbols
from vela.ui.watchlists import load_watchlists
from vela.web.assumptions import native_currency
from vela.web.universe import universe
from vela.web.version import finished_with

MAX_COMPARE = 20
log = logging.getLogger(__name__)
OWN_KINDS = ("tek", "toplu", "tarama", "capraz")
# G-1262: gönderildiği sonuç: "12", "atolye-7" ya da "arama-3.45" (arama oturumu ve gönderilen ayarın adayı; `originOf`)
ORIGIN_PATTERN = r"^(\d{1,18}|atolye-\d{1,18}|arama-\d{1,18}\.\d{1,18})$"
WORKSHOP_KINDS = ("atolye", "parametre")  # G-1190: araştırma tablolarından okunan satırlar
# real_total_return (G-122): enflasyondan arındırılmış getiri; hesaplanamadıysa kayıtta None.
METRIC_KEYS = ("total_return", "sharpe", "max_drawdown", "trades", "real_total_return")
EXTRA_KEYS = ("sortino", "profit_factor", "hit_rate", "avg_worst", "avg_best")  # G-1420, G-1460: sadece hesaplayan testin kaydına yazılır
BENCHMARK_KEYS = ("total_return", "sharpe", "max_drawdown", "real_total_return")


class Compare(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_COMPARE)


def remember(results_db: str, *, kind: str, strategy: str, target: str, period: str, cost_bps: float,
             assumptions: dict, params: dict, metrics: dict, benchmark: dict, start: str, end: str, made: dict,
             code: str | None, equity: pd.Series | None = None, risk_free: pd.Series | None = None,
             origin: str | None = None, cross: dict | None = None, detail: dict | None = None) -> int | None:
    """Sonucu geçmişe yazar ve kaydın numarasını döndürür; yazılamazsa None (test sonucu yine gösterilir).

    `risk_free` verilirse deflated Sharpe'ın istatistikleri faizin üstündeki fazla getiriden hesaplanır (G-120).
    `made`: fiyatlar okunmadan önce alınan `made_with()` (G-2123).
    """
    try:
        return history.record_result(results_db, {
            "kind": kind, "strategy": strategy, "target": target, "period": period, "cost_bps": float(cost_bps),
            "assumptions": assumptions, "params": params,
            "metrics": {key: metrics.get(key) for key in (*METRIC_KEYS, *(key for key in EXTRA_KEYS if key in metrics))},
            "benchmark": {key: benchmark.get(key) for key in (*BENCHMARK_KEYS, *(key for key in EXTRA_KEYS if key in benchmark))},
            "stats": history.daily_stats(equity, risk_free=risk_free) if equity is not None else None,
            "start": start, "end": end, "code": code, "origin": origin, "cross": cross, "detail": detail,
            **finished_with(made),
        })
    except Exception:  # disk dolu, kilitli dosya vb.: sonuç ekranda kalsın
        return None


def code_as_tested(record: dict) -> str | None:
    """G-1263: kaydın kodu, testte kullanılan parametre değerleriyle (kayıt kodun varsayılanından farklı olabilir)."""
    code = record["code"]
    if not code:
        return code
    known = code_params(code)
    changed = {name: value for name, value in record["params"].items()
               if name in known and isinstance(value, (int, float)) and not isinstance(value, bool) and value != known[name]}
    return with_params(code, changed) if changed else code


def seen_symbols(record: dict) -> list[str]:
    """G-1263: stratejinin uydurulmuş olabileceği semboller (listede eski üyeler dahil); çapraz test onları saymaz.
    Çapraz testin kendi listesi bunlara girmez: orada ayar aranmadı, aynı test yinelenebilsin."""
    detail = record["detail"] or {}
    earlier = detail.get("discovery") or []
    if record["kind"] in ("tek", "tarama"):
        return [record["target"]]
    if record["kind"] == "capraz":
        return earlier
    if detail.get("rows"):  # liste sonradan değişmiş ya da silinmiş olabilir: testteki semboller geçerli
        return list(dict.fromkeys([*earlier, *(row["symbol"] for row in detail["rows"])]))
    if not load_watchlists().get(record["target"]):
        return earlier
    return list(dict.fromkeys([*earlier, *universe(record["target"]).symbols]))


@lru_cache(maxsize=2048)
def measured_symbols(results_db: str, result_id: int, created_at: str) -> tuple[str, ...]:
    """Liste testinde ölçülen semboller, kaydın ayrıntısından (liste sonradan değişmiş olabilir); eski kayıtta yoksa boş."""
    detail = history.result_detail(results_db, result_id) or {}
    return tuple(row["symbol"] for row in detail.get("rows") or [])


@lru_cache(maxsize=2048)
def has_ruined(results_db: str, result_id: int, created_at: str) -> bool:
    """Çapraz testte sermayesi biten sembol var mı (`validity.RUINED`)?"""
    detail = history.result_detail(results_db, result_id) or {}
    return any((row.get("total_return") or 0) <= -0.9999 for row in detail.get("rows") or [])


def with_validity(results_db: str, rows: list[dict]) -> list[dict]:
    """G-2124: damgasız (eski) ve eski fiyat paketiyle üretilmiş kayıtlara `validity` etiketi; kaydın kendisi ve rakamları
    değişmez. Atölye satırı sembollerini taşır (`symbols`); cevaba girmez, hedef adı onları söylemeyebilir."""
    own = {row["id"]: row.pop("symbols") for row in rows if "symbols" in row}
    old = [row for row in rows if not row.get("app_version") or validity.old_pack(row.get("data_version"))
           or validity.no_pack(row.get("data_version")) or validity.before_any_fix(row)]
    if not old:
        return rows
    lists, codes = load_watchlists(), validity.code_users(results_db)
    tested: dict[tuple, tuple[list[str], bool]] = {}  # aynı hedef ve para birimi bir kez çözülür
    for row in old:
        known = own.get(row["id"]) or (measured_symbols(results_db, row["id"], row["created_at"])
                                       if row["kind"] in ("toplu", "capraz") else [row["target"]] if row["kind"] == "tek" else ())
        key = (tuple(known) or row["target"], row["assumptions"].get("currency") or "local")
        if key not in tested:
            symbols = known or lists.get(row["target"]) or [row["target"]]
            tested[key] = symbols, not native_currency(symbols, key[1])
        if found := validity.label(row, *tested[key], codes.get(row["id"], ()), row["kind"] == "capraz" and has_ruined(
                results_db, row["id"], row["created_at"])):
            row["validity"] = found
    return rows


def current_chance(results_db: str, detail: dict | None) -> dict | None:
    """G-2147: kaydın şans testi, şu ana kadarki bütün denemelerle. Şans testi saklanmamış kayıtta (eski, final, saatlik) None."""
    saved = (detail or {}).pop("chance", None)  # test günündeki değer cevaba girmez: kayıtta tek hüküm olsun
    if not saved or saved.get("id") is None:
        return saved
    try:
        now = latest_chances(results_db, [saved["id"]]).get(saved["id"])
    except (sqlite3.Error, OSError):  # kilitli ya da bozuk deneme tablosu kaydın açılmasını engellemesin
        return saved
    # Aynı test düzeltilmiş fiyatla yinelenince saklanan getiri değişir (`save_screen_timing`): yeni getirinin şansı bu kaydın değildir.
    return now if now and now["edge"] == saved["edge"] else saved


def seen_along(results_db: str, origin: str | None) -> set[str]:
    """G-1264: gönderilen testin kaynak zincirindeki bütün sonuçların sembolleri. Silinmiş kayıtta zincir biter."""
    seen, visited = set(), set()
    while origin and origin not in visited:
        visited.add(origin)
        kind, _, number = origin.partition("-")
        try:
            if not number:
                record = {**history.get_result(results_db, int(kind)), "detail": history.result_detail(results_db, int(kind))}
                seen.update(seen_symbols(record))
            else:
                session_id = (int(number.partition(".")[0]) if kind == "arama"
                              else research_store.get_candidate(results_db, int(number))["session_id"])
                record = research_store.get_session(results_db, session_id)
                seen.update(record["universe"], record["former"] or [])
        except KeyError:
            break
        origin = record.get("origin")
    return seen


def seen_with(results_db: str, code: str) -> set[str]:
    """G-2248: aynı kuralların (`exam.idea`: ad, ayar değeri ve yazım fark etmez) daha önce ölçüldüğü semboller, sonuçlar birbirine
    bağlı olmasa da. Çapraz testler girmez: kendi listeleri yinelenebilsin, elle çıkarılan semboller kalıcı olmasın."""
    wanted = exam.idea(code)
    seen: set[str] = set()
    for number, text in history.codes(results_db, skip="capraz"):
        if exam.idea(text) == wanted:
            try:
                seen.update(seen_symbols({**history.get_result(results_db, number), "detail": history.result_detail(results_db, number)}))
            except KeyError:  # bu sırada silindi
                continue
    matched: set[int] = set()
    for session_id, text in research_store.measured_codes(results_db):
        if session_id in matched or exam.idea(text) != wanted:
            continue
        matched.add(session_id)
        try:
            session = research_store.get_session(results_db, session_id)
        except KeyError:
            continue
        seen.update(session["universe"], session["former"] or [])
    for text, symbols in sleeve_symbols(results_db):
        if exam.idea(text) == wanted:
            seen.update(symbols)
    return seen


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
    def history_list(kind: Literal["tek", "toplu", "tarama", "capraz", "atolye", "parametre"] | None = None,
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
        return sorted(with_validity(str(results_db), own + workshop), key=lambda row: row["created_at"], reverse=True)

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
                row.update({key: record["metrics"].get(key) for key in EXTRA_KEYS})  # G-1460
                row["bench_sortino"] = record["benchmark"].get("sortino")
            return rows
        except KeyError:
            raise HTTPException(404, "Seçilen kayıtlardan biri artık yok; listeyi yenile.") from None

    @app.get("/api/history/{result_id}")
    def history_get(result_id: int) -> dict:
        try:
            record = {**history.get_result(results_db, result_id), "detail": history.result_detail(results_db, result_id)}
        except KeyError:
            raise HTTPException(404, f"Kayıt bulunamadı: {result_id}") from None
        with_validity(str(results_db), [record])
        row = history.comparison(results_db, [result_id])[0]
        return {**record, "deflated_sharpe": row["deflated_sharpe"], "n_trials": row["n_trials"],
                "chance": current_chance(str(results_db), record["detail"]),
                "code_used": code_as_tested(record), "seen_symbols": seen_symbols(record)}

    @app.delete("/api/history/{result_id}")
    def history_delete(request: Request, result_id: int) -> dict:
        check_own_page(request)
        try:
            history.delete_result(results_db, result_id)
        except KeyError:
            raise HTTPException(404, f"Kayıt bulunamadı: {result_id}") from None
        return {"status": "ok"}
