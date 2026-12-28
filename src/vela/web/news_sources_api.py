"""Haberler → Başlıklar → Kaynaklar (G-1990): programın okuduğu her haber kaynağı çalışıyor mu?

`GET /api/news/sources`: {"sources", "runs", "updated"}.

- `sources`: önce Başlıklar sayfasının kaynakları (`group` "basliklar": resmî kurumlar, şirket bildirimleri), sonra
  yalnız Haber arşivine giden basın akışları (`group` "arsiv"). `status`: `scan_health` durumları ve "yok" (hiç
  okunmadı); `reads` son okumalar ("1" okundu, "0" hatalı); `fresh` en yeni başlığın, `last_ok` son okumanın anı.
- `runs`: 4 saatte bir çalışan taramanın son çalışmaları ({time, scanned, new}, eskiden yeniye).

Tarama durumu veri paketiyle iner (`headline_archive` içerik listesi). Listede bütün kaynaklar yoksa (giriş yapılmadı ya da
liste G-1990'dan eski) sorunlu akışlar ve bu bilgisayarın kendi okumaları gösterilir.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI

from vela.causal import headline_archive, scan_health
from vela.data import news, news_sync, pack_sync
from vela.web.news_api import headlines_path

FIELDS = ("code", "title", "status", "reads", "last_ok", "fresh", "since", "detail")
KNOWN = ("tamam", *scan_health.SEVERITY)


def _scan(folder: Path) -> tuple[dict[str, dict], list[dict]]:
    """İçerik listesindeki kaynaklar (kod → satır) ve taramalar; bozuk ya da tanınmayan kayıt atlanır."""
    status = headline_archive.read_manifest(folder).get("status")
    status = status if isinstance(status, dict) else {}
    lists = [status.get(name) if isinstance(status.get(name), list) else [] for name in ("feeds", "sources", "runs")]
    problems, sources, runs = ([item for item in items if isinstance(item, dict)] for items in lists)
    found = {row["code"]: row for row in ({key: str(item.get(key) or "") for key in FIELDS} for item in (*problems, *sources))
             if row["code"] and row["status"] in KNOWN}
    counts = [{"time": str(item.get("time") or ""), **{key: item[key] if isinstance(item.get(key), int) else 0
                                                      for key in ("scanned", "new")}} for item in runs]
    return found, [run for run in counts if run["time"]]


def _headline_source(code: str, scan: dict | None, health: dict, reads: dict) -> dict:
    """Başlıklar sayfasının bir kaynağı. Taramanın durumu yoksa (şirket bildirimleri, girişsiz bilgisayar) bu
    bilgisayarın son okuması ve listedeki en yeni başlık kullanılır."""
    own = reads["sources"].get(code) or {}
    row = scan or {"status": "yok" if health["status"] == "kayıt yok" else "tamam", "reads": "", "since": "", "detail": "",
                   "last_ok": max(reads["archive"], str(own.get("time") or "") if own.get("ok") else ""), "fresh": ""}
    if not scan and own and not own.get("ok") and reads["archive"] < str(own.get("time") or ""):  # sonradan inen arşiv o okumanın yerini tutar
        row["status"] = "hata"
    elif row["status"] == "tamam" and health["status"] == "sessiz":
        row = {**row, "status": "sessiz", "since": health["newest_utc"] or ""}
    return {**row, "code": code, "title": news.SOURCES[code].title, "kind": news.SOURCES[code].kind, "group": "basliklar",
            "fresh": max(row["fresh"], health["newest_utc"] or "")}


def source_list(headlines: Path, folder: Path) -> dict:
    scan, runs = _scan(folder)
    reads = news_sync.last_reads(headlines)
    # sessizlik listenin son güncellendiği ana göredir: günlerdir açılmayan programda bütün kaynaklar sessiz görünmesin
    now = reads["list"] or datetime.now(UTC).strftime(news_sync.STAMP)
    health = news.source_health(news.load(headlines), now=now, sources=news.SOURCES)
    own = [_headline_source(code, scan.get(code), health[code], reads) for code in news.SOURCES]
    press = [{**row, "kind": "basin", "group": "arsiv"} for code, row in scan.items() if code not in news.SOURCES]
    return {"sources": [*own, *press], "runs": runs, "updated": reads["list"]}


def register_news_source_routes(app: FastAPI) -> None:
    @app.get("/api/news/sources")
    def news_sources() -> dict:
        return source_list(headlines_path(), pack_sync.default_dir())
