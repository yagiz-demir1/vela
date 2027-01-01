"""Borsanın ve sektörün sert dönemlerinin okunmuş sebepleri (G-2040): `static/alan-sebepleri.json`.

Haberi olmayan borsa ve sektör dönemleri için kurum, emtia arzı ve savaş haberleri (`kayit/haber-kurum`) ile o günlerin bütün GDELT başlıkları
arandı; sebebi bulunamayan dönem dosyada yoktur. `market`: borsa (`market_names.MARKETS`); `area`: sektör alanı, alanı olmayan sektörde sembol
listesindeki adı, borsanın kendisinde boş. `sure`: başlık hareketi kendisi anlatıyor; değilse aynı günün, hareketle aynı yönde haberi.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from vela.data import market_names

FILE = Path(__file__).parents[1] / "web" / "static" / "alan-sebepleri.json"


@lru_cache(maxsize=1)
def records() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8"))


def of(symbol: str, exchange: str, sector: str, rows: list[dict] | None = None) -> dict[str, list[dict]]:
    """Hissenin borsasının ve sektörünün sebepleri; `sector`: sembol listesindeki sektör adı."""
    home = [row for row in (records() if rows is None else rows) if row["market"] == market_names.market(exchange)]
    area = (market_names.sector(symbol, exchange, sector) or sector).removeprefix("TR/")
    return {"market": [row for row in home if not row["area"]], "sector": [row for row in home if row["area"] == area]}


def of_index(market: str | None, area: str | None) -> dict[str, list[dict]]:
    """Endeksin sebepleri: borsasının, sektör endeksinde sektörünün de; endeksin tek katmanı borsadır."""
    return {"market": [row for row in records() if row["market"] == market and row["area"] in ("", area)]}


def match(toward: pd.Series, sign: float, rows: list[dict]) -> dict | None:
    """Dönemin en az yarısını açıklayan sebep, en çok açıklayan; eşitlikte kısa olanı. `toward`: dönemin günleri, hareketin yönünde artı. Aynı
    sebep sektörün bütün hisselerinindir ve hissenin döneminden uzun sürebilir."""
    best, most = None, (0.0, 0)
    for row in rows:
        if row["sign"] * sign <= 0:
            continue
        part = float(toward.loc[row["first"]:row["last"]].sum() / toward.sum())
        score = (round(part, 6), -(pd.Timestamp(row["last"]) - pd.Timestamp(row["first"])).days)
        if part >= 0.5 and (best is None or score > most):
            best, most = row, score
    return best
