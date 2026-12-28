"""Borsayı sarsan günlerin elle yazılan sebepleri (G-1943): `static/piyasa-sebepleri.json`.

Her kayıt bir işlem gününü, o gün sarsılan borsaları, olayın adını ve basının gösterdiği sebebi üç dilde ve kaynağıyla taşır. Liste büyük
hareketlerden seçildi ve sebebi kaynağından okundu; basında açık bir sebep bulunmayan gün yazılmaz. Olay adı ve açıklama programın cümlesidir,
alıntı değildir: ekran "Haberlere göre" diye gösterir.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

REASONS_FILE = Path(__file__).parents[1] / "web" / "static" / "piyasa-sebepleri.json"


@lru_cache(maxsize=1)
def records() -> list[dict]:
    """Yeniden eskiye."""
    return json.loads(REASONS_FILE.read_text(encoding="utf-8"))


def of(market: str | None) -> dict[str, dict]:
    """`market`: `market_names.market`; işlem günü → kayıt."""
    return {record["day"]: record for record in records() if market in record["markets"]}
