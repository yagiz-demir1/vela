"""Pakette günü erken yazılan şirket haberlerinin doğru dakikası (G-1985): `static/haber-saatleri.json`.

Beş yıllık paketin 27.12.2026'ya kadarki satırlarında saat sitenin yazdığıdır; site eski sayfasının başlığını değiştirince haber bir gün erken
görünür (G-1948). Şirketin oynadığı güne denk gelebilen satırların başlığı o günün ve bir önceki günün kaynak dosyalarında arandı; dosya ilk
görüldükleri dakikayı taşır: sembol → [paketteki gün, başlık, dakika (UTC)]. Paketin kendisi değişmez.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

TIMES_FILE = Path(__file__).parents[1] / "web" / "static" / "haber-saatleri.json"


@lru_cache(maxsize=1)
def table() -> dict[str, list[list[str]]]:
    return json.loads(TIMES_FILE.read_text(encoding="utf-8"))


def corrected(symbol: str, rows: list[dict]) -> list[dict]:
    """`rows`: `news_pack` satırları; saati kendi gününden önce olan ve doğrusu bilinen düzelir."""
    known = {(day, title): time for day, title, time in table().get(symbol, ())}
    return [{**row, "time": known.get((row["day"], row["title"]), row["time"])} if row["time"][:10] < row["day"] else row for row in rows]
