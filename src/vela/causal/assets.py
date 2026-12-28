"""Nedensellik'te endeksin ve emtianın kendisi (G-2050).

Hissenin üç katmanı burada tektir: emtianın sert hareketlerinin sebebi okunmuş haberdir (`static/emtia-sebepleri.json`), endeksinki borsasının
sebepleridir (hisselerin borsa katmanıyla aynı kaynaklar). Olayları `news_effects` seçer; yalnız payları burada ölçülür:

- Emtia: kendine özel, öteki emtia ve dolar. Bağ önceki 250 günden ölçülür (`influence.sensitivity`), günün kendisi hesaba girmez.
- ABD'nin geniş endeksleri: o gün ya da dönemde en çok oynayan üç sektör fonu; bunlar toplama girmez, kendi hareketleridir.
- Öteki ülkelerin endeksleri: dünya borsaları (S&P 500; Avrupa'da bir önceki günü de, çünkü ABD Avrupa'dan sonra kapanır) ve ülkeye özel.
- Sektör endeksleri (SOX, BIST Banka): sektör ve borsa.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from vela.causal import blocks, five_years, news_effects, sharp_moves
from vela.causal.influence import CAUSES, WINDOW, moves, real_closes, sensitivity

REASONS_FILE = Path(__file__).parents[1] / "web" / "static" / "emtia-sebepleri.json"
DOLLAR, WORLD = "DX-Y.NYB", "^GSPC"
COMMODITIES = {  # emtia → bağının ölçüldüğü öteki emtialar; aynı malın öbür kontratı (Brent ve WTI) girmez
    "GC=F": ("SI=F", "HG=F"), "SI=F": ("GC=F", "HG=F"), "PL=F": ("GC=F", "SI=F"), "HG=F": ("SI=F", "BZ=F"), "BZ=F": ("HG=F", "SI=F"),
    "CL=F": ("HG=F", "SI=F"), "NG=F": ("BZ=F", "HG=F"), "ZW=F": ("ZC=F", "BZ=F"), "ZC=F": ("ZW=F", "BZ=F")}
INDEXES = {  # endeks → (borsası, sektörü); `market_names` adlarıyla
    "^GSPC": ("US", None), "^NDX": ("US", None), "^IXIC": ("US", None), "^DJI": ("US", None), "^RUT": ("US", None), "^SOX": ("US", "Yarı iletken"),
    "XU100.IS": ("TR", None), "XU030.IS": ("TR", None), "XBANK.IS": ("TR", "Banka"), "^GDAXI": ("DE", None), "^MDAXI": ("DE", None),
    "^TECDAX": ("DE", None), "^SDAXI": ("DE", None), "^FTSE": ("UK", None), "^FTMC": ("UK", None), "^N225": ("JP", None)}
SYMBOLS = (*INDEXES, *COMMODITIES)
MAIN = {"US": "^GSPC", "TR": "XU100.IS"}  # sektör endeksinin borsası
FUNDS = {"XLK": "Teknoloji", "XLF": "Finans", "XLE": "Enerji", "XLV": "Sağlık", "XLI": "Sanayi", "XLY": "Tüketim", "XLP": "Temel tüketim",
         "XLU": "Elektrik hizmetleri", "XLB": "Hammadde", "XLC": "İletişim"}
MOST = 3  # ABD endeksinde gösterilen sektör


@lru_cache(maxsize=1)
def _reasons() -> list[dict]:
    return json.loads(REASONS_FILE.read_text(encoding="utf-8"))


def reasons(symbol: str) -> list[dict]:
    """Emtianın okunmuş sebepleri, `company_reasons.of` alanlarıyla; hareketin 26.12.2026'ya kadar olanları okundu."""
    return [row for row in _reasons() if row["symbol"] == symbol]


def _by_sector(symbol: str) -> bool:
    return INDEXES.get(symbol) == ("US", None)


def symbols_needed(symbol: str) -> list[str]:
    if symbol in COMMODITIES:
        return [symbol, DOLLAR, *COMMODITIES[symbol]]
    market, sector = INDEXES[symbol]
    return [symbol, *(FUNDS if _by_sector(symbol) else [MAIN[market] if sector else WORLD])]


def required(symbol: str) -> list[str]:
    """Bunlardan birinin fiyatı yoksa ölçülemez; sektör fonlarından biri eksik olabilir."""
    return [symbol] if _by_sector(symbol) else symbols_needed(symbol)


def _parts(symbol: str, close: pd.Series, closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Günlük hareketin payları; toplamı günün hareketidir."""
    days = close.index

    def change(name: str, late: int = 0) -> pd.Series:
        other = real_closes(closes[name])
        return moves(days, other.set_axis(other.index + pd.Timedelta(days=late))).fillna(0.0)

    move = moves(days, close)
    if symbol in COMMODITIES:
        others = pd.concat([change(name) for name in COMMODITIES[symbol]], axis=1).mean(axis=1)
        dollar, others = _in_turn(move, change(DOLLAR), others)
        return pd.DataFrame({"Kendine özel": move - dollar - others, "Öteki emtia": others, "Dolar": dollar})
    market, sector = INDEXES[symbol]
    if sector:
        base = change(MAIN[market])
        outside = sensitivity(move, base)[0] * base
        return pd.DataFrame({"Sektör": move - outside, "Borsa": outside})
    before = change(WORLD, late=1)
    outside = sensitivity(move, before)[0] * before if market == "JP" else sum(_in_turn(move, before, change(WORLD)))
    return pd.DataFrame({"Dünya borsaları": outside, "Ülkeye özel": move - outside})


def _in_turn(move: pd.Series, first: pd.Series, second: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(ilkinin payı, ikincinin payı): ikincinin yalnız ilkine bağlı olmayan hareketi sayılır."""
    one = sensitivity(move, first)[0] * first
    rest = second - sensitivity(second, first)[0] * first
    return one, sensitivity(move - one, rest)[0] * rest


def _shares(symbol: str, close: pd.Series, closes: dict[str, pd.Series]):
    """(ilk gün, son gün) → o dönemin payları; ölçülemeyen dönemde boş."""
    if _by_sector(symbol):
        table = pd.DataFrame({name: moves(close.index, closes[fund]) for fund, name in FUNDS.items() if fund in closes})

        def of(first: str, last: str) -> dict[str, float]:
            found = ((1 + table.loc[first:last].dropna(axis=1) / 100).prod() - 1) * 100
            return {name: float(found[name]) for name in found.abs().nlargest(MOST).index}
        return of
    table, move = _parts(symbol, close, closes), moves(close.index, close)

    def of(first: str, last: str) -> dict[str, float]:
        rows = table.loc[first:last]
        if rows.isna().any(axis=None):
            return {}
        return dict(zip(rows, blocks.together(move.loc[first:last].to_numpy(), rows.to_numpy())[1].tolist(), strict=True))
    return of


def answer(symbol: str, closes: dict[str, pd.Series], *, layers: dict[str, list[dict]] | None = None, reasons: dict[str, dict] | None = None,
           areas: dict[str, list[dict]] | None = None, read: list[dict] | None = None) -> dict:
    """`five_years.answer` biçiminde, bloksuz; `asset`: "emtia" ya da "endeks". `read`: emtianın okunmuş sebepleri; `layers`, `reasons` ve `areas`:
    `news_effects.events` (emtianın günlük haberi "company", endeksin haberi "market" katmanındadır)."""
    commodity = symbol in COMMODITIES
    close = real_closes(closes[symbol])
    move = moves(close.index, close).dropna().loc[five_years.HISTORY:]
    if len(move) < WINDOW:
        raise five_years.TooShort(symbol)
    # olay seçimi hissenin tablosunu okur: emtia yalnız "şirket", endeks yalnız "borsa" payıdır
    days = pd.DataFrame(0.0, move.index, ["own", *CAUSES, "rest"]).assign(move=move, by_sector=False)
    days["own" if commodity else "market"] = move
    since = five_years.begins(days.index[-1])
    events = news_effects.events(close.index, symbol, days, layers or {}, company=commodity, reasons=reasons, areas=areas,
                                 sharp=sharp_moves.find(days, since), read=(read or []) if commodity else None)
    shares = _shares(symbol, close, closes)
    kept = [{**event, "layer": "commodity" if commodity else "market", "shares": shares(event.get("from", event["day"]), event.get("until", event["day"]))}
            for event in events if event["day"] >= since]
    return {"symbol": symbol, "asset": "emtia" if commodity else "endeks", "country": None, "sector": None, "parts": [], "blocks": [], "events": kept,
            **five_years.history(days["move"].loc[since:], close)}

