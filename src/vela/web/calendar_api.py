"""Ekonomik takvim API'si (07.12; Haberler → Ekonomik takvim; dosya biçimi `vela.data.calendar`).

GitHub her iş günü takvimi resmi kaynaklardan yeniler (`.github/workflows/ekonomik-takvim.yml`, `kayit/takvim`
dalındaki `takvim.csv`). Program dosyayı oradan indirir; internet yoksa eldeki dosya gösterilir.

- `GET /api/calendar?refresh=false`: bütün olaylar (eskiden yeniye), ülke ve tür adları, olay kataloğu, yıllık değeri
  hiç yayımlanmayan satırlar (`not_published`).
  Dosya bu bilgisayarda yoksa ya da `STALE_HOURS`'tan eskiyse (ya da `refresh` verilirse) önce GitHub'dan indirilir;
  indirilemezse eldeki dosya ve `warning` döner. Süzme ve "yaklaşan / geçmiş" ayrımı ekranda yapılır.
Dosya: `veri/takvim/takvim.csv` (`VELA_TAKVIM_DOSYASI` ile değişir).
"""

import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Query

from vela.data import calendar

CALENDAR_URL = "https://raw.githubusercontent.com/yagiz-demir1/vela/kayit/takvim/takvim.csv"
DEFAULT_PATH = Path("veri") / "takvim" / "takvim.csv"
STALE_HOURS = 3


def calendar_path() -> Path:
    return Path(os.environ.get("VELA_TAKVIM_DOSYASI") or DEFAULT_PATH)


def fetch_calendar() -> str:
    """Takvimi GitHub'dan indirir (depo herkese açık; kimlik gerekmez)."""
    request = urllib.request.Request(CALENDAR_URL, headers={"User-Agent": "Vela"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 (sabit https adresi)
        return response.read().decode("utf-8")


def register_calendar_routes(app: FastAPI, *, fetch: Callable[[], str] | None = None) -> None:
    fetch = fetch or fetch_calendar

    @app.get("/api/calendar")
    def economic_calendar(refresh: bool = Query(False)) -> dict:  # async değil: indirme bekletmesin
        path = calendar_path()
        warning = None
        stale = not path.is_file() or time.time() - path.stat().st_mtime > STALE_HOURS * 3600
        if refresh or stale:
            try:
                rows = calendar.parse_csv(fetch())  # biçim yanlışsa (ör. hata sayfası) yazılmaz
                calendar.save(rows, path)
            except Exception as exc:  # internet yoksa eldeki takvim gösterilir
                warning = f"Takvim GitHub'dan alınamadı: {exc}"
        try:
            rows = calendar.load(path)
        except Exception as exc:
            rows, warning = [], f"Takvim okunamadı: {exc}"
        updated = (datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="minutes")
                   if path.is_file() else None)
        events = [{"code": event.code, "country": event.country, "category": event.category, "title": event.title,
                   "unit": event.unit, "source": event.source, "url": event.url, "revised": event.revised}
                  for event in calendar.EVENTS.values()]
        return {"rows": rows, "countries": calendar.COUNTRIES, "categories": calendar.CATEGORIES, "events": events,
                "not_published": sorted(calendar.NOT_PUBLISHED), "updated": updated, "warning": warning}
