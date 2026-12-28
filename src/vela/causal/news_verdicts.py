"""Okunmuş borsa ve sektör haberleri (G-1949): `static/haber-yorumlari.json`.

Kod adayı seçer (`news_effects`: payın belirgin oynadığı gün), yapay zekâ başlığı okuyup o günkü hareketi açıklayıp açıklamadığına karar verdi.
`UNTIL` gününe kadar borsa ve sektör katmanında yalnız "açıklıyor" denen haberler kalır; sonraki günlerin haberi okunmamıştır, kod elemesiyle
geçer. `time`: başlığın kaynak dosyalarında ilk görüldüğü dakika (UTC); paketteki saat sitenin yazdığıdır, bir güne kadar erken olabilir.
`on`: borsa haberinin açıkladığı işlem günü; kapanıştan sonra yazılan "bugün düştü" haberi ertesi güne kaymaz. Sektörde boştur: gün ülkeye göre değişir.
`name`: olayın üç dilde kısa adı (G-2002); ekranda başlık odur, basının kendi başlığı (`title`) kaynağıyla açılan kutudadır.
`why` yapay zekânın kısa yorumudur, basının sözü değildir: ekran öyle yazar. `sign`: haberin açıkladığı hareketin yönü; aynı haber ters yöne
giden sektörde gösterilmez.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from vela.data import market_names

VERDICTS_FILE = Path(__file__).parents[1] / "web" / "static" / "haber-yorumlari.json"
UNTIL = "2026-12-26"  # okunan son gün
NEAR = 2  # gün: paket yeniden toplanınca haberin günü bu kadar kayabilir


@lru_cache(maxsize=1)
def records() -> list[dict]:
    """Yeniden eskiye."""
    return json.loads(VERDICTS_FILE.read_text(encoding="utf-8"))


def kept(area: str, rows: list[dict]) -> list[dict]:
    """`rows`: `news_pack` alan satırları; okunmuş dönemde yalnız hareketi açıklayanlar, yorumuyla."""
    read = {record["title"]: record for record in records() if record["area"] == area}
    out = []
    for row in rows:
        if row["day"] > UNTIL:
            if area in market_names.MARKETS or market_names.tells_move(area, row["title"]):
                out.append(row)
        elif (record := read.get(row["title"])) and abs(date.fromisoformat(row["day"]) - date.fromisoformat(record["day"])).days <= NEAR:
            out.append({**row, "time": record["time"], "on": record["on"], "title": record["name"], "headline": row["title"], "why": record["why"], "why_url": None, "sign": record["sign"], "read": True})
    return out
