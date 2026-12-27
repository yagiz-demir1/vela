"""Yardımcının sayfa araçları: açık pozisyon (G-1761), Olaylar (G-1762) ve olay türü tablosu (G-1609), endeks sayfası (G-1763), günün haberleri (G-1611), kendi koşulları (G-1764).

Ekran bugünü gösterir; buradaki sayılar ayrılmış dönemden önce biter (`before`). Tek istisna `position_today`: son güne bakar,
ama yalnız kayıtlı (sayılmış) bir testin yönünü söyler; getiri, fiyat ve büyüklük vermez.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Literal

import pandas as pd
from pydantic import ConfigDict, Field

from vela.ai_link import shape
from vela.ai_link.calls import Args, ToolError
from vela.validation.holdout import holdout_start
from vela.web.assumptions import Assumptions
from vela.web.builder_api import MAX_RULES, IndicatorPart, RulePart, RulesRequest
from vela.web.risk_settings import RiskSettings
from vela.web.world_events_api import event_types, world_events

if TYPE_CHECKING:
    from vela.ai_link.tools import Context


def before_reserved() -> str:
    """Gösterilen sayıların bittiği gün: ayrılmış dönemin başı; sabit sınır yoksa iki yıl öncesi."""
    return holdout_start() or (pd.Timestamp.now() - pd.DateOffset(years=2)).date().isoformat()


class PositionArgs(Args):
    id: str = Field(max_length=40, description="Saved single-symbol test or candidate (list_results)")


class EventArgs(Args):
    id: str = Field(default="", max_length=80, description="One event: text, sources, market moves")
    find: str = Field(default="", max_length=100, description="Words to find")
    kind: Literal["event", "election"] | None = None
    type: str = Field(default="", max_length=40, description="All examples of a type")
    symbol: str = Field(default="", max_length=20, description="With type: market")


class NewsArgs(Args):
    days: int = Field(default=5, ge=1, le=14, description="Days back")
    day: str = Field(default="", max_length=10, description="Only YYYY-MM-DD")
    id: str = Field(default="", max_length=90, description="One event")


class IndexArgs(Args):
    symbol: str = Field(max_length=40, description="Index symbol, e.g. ^GDAXI")
    members: int = Field(default=20, ge=0, le=600, description="Members to list, largest first")


class StrictPart(IndicatorPart):
    model_config = ConfigDict(extra="forbid")


class StrictRule(RulePart):
    model_config = ConfigDict(extra="forbid")
    left: StrictPart
    right: StrictPart | float


class ConditionArgs(Args, RulesRequest):
    entry: list[StrictRule] = Field(min_length=1, max_length=MAX_RULES, description="Conditions; see guide topic 'conditions'")
    exit: list[StrictRule] | None = Field(default=None, min_length=1, max_length=MAX_RULES, description="Omitted: exit when the entry condition ends")


async def _saved_test(context: Context, key: str) -> dict:
    """Kaydın aynı ayarlarla yeniden sorulacak hâli: `strategy` ve `/api/strategy/today` isteği. Parametre aramasında (`arama-3`)
    en iyi ayar, `atolye-7` ile her ayar sorulabilir."""
    kind, _, number = key.rpartition("-")
    if kind not in ("", "atolye", "arama") or not (number.isascii() and number.isdigit()):
        raise ToolError("Unknown id. Use the id of a single test or search candidate from list_results.")
    if kind == "arama":
        best = next((row for row in await context.api.get("/api/history", kind="parametre") if shape.record_key(row) == key), None)
        if best is None:
            raise ToolError("Unknown id. Use an id from list_results.")
        number = best["candidate_id"]
    if kind:
        candidate = await context.api.get(f"/api/research/candidates/{number}")
        session = (await context.api.get(f"/api/research/{candidate['session_id']}"))["session"]
        name, symbols, code, params, start = candidate["name"], session["universe"], candidate["code"], {}, session["start_date"]
        stored, cost_bps = {**(session["assumptions"] or {}), "timeframe": session.get("timeframe")}, session["cost_bps"]
        if not candidate["result"]:
            raise ToolError("This candidate has no result.")
    else:
        record = await context.api.get(f"/api/history/{number}")
        if shape.saw_final(record):
            raise ToolError(shape.HIDDEN)
        name, code, params, start = (record[field] for field in ("strategy", "code_used", "params", "start"))
        symbols, stored, cost_bps = [record["target"]] if record["kind"] == "tek" else [], record["assumptions"] or {}, record["cost_bps"]
    timeframe = stored.get("timeframe") or "1d"
    if timeframe not in ("1d", "1w"):
        raise ToolError("Only for daily and weekly tests: hourly tests have no position of today.")
    if len(symbols) != 1 or not code:
        raise ToolError("Only for a test on one symbol.")
    return {"strategy": name, "request": {
        "code": code, "timeframe": timeframe, "symbol": symbols[0], "params": params, "cost_bps": cost_bps, "start": start,
        "assumptions": {name: value for name, value in stored.items() if name in Assumptions.model_fields},
        "risk": {name: value for name, value in (stored.get("risk") or {}).items() if name in RiskSettings.model_fields}}}


async def position_today(context: Context, args: PositionArgs) -> dict:
    saved = await _saved_test(context, args.id)
    answer = await context.api.post("/api/strategy/today", saved["request"])
    return {"strategy": saved["strategy"], "symbol": saved["request"]["symbol"], **shape.position(answer, saved["request"]["assumptions"].get("execution") == "next_open"),
            "note": "Not a trial and not a result: do not judge or choose a strategy by it. Entry price and return are in the app."}


async def show_events(context: Context, args: EventArgs) -> dict:
    if args.id:
        return await _event(context, args.id)
    if args.type:
        return await _event_type(context, args.type, args.symbol)
    words = args.find.casefold().split()
    found = [row for row in world_events() if args.kind in (None, row["kind"])
             and all(word in f"{row['id']} {row['title']['en']} {row['text']['en']}".casefold() for word in words)]
    rows = [{**row, "title": row["title"]["en"]} for row in found]
    counts = Counter(row["type"] for row in found)
    return {"total": len(rows), **shape.table(rows, ("id", "date", "end", "kind", "title")),
            "types": {row["id"]: counts[row["id"]] for row in event_types() if counts[row["id"]]},
            "next": "Give one id for its text and market moves, or one type for all its examples."}


async def _event(context: Context, key: str) -> dict:
    event = next((row for row in world_events() if row["id"] == key), None)
    if event is None:
        raise ToolError("Unknown event. Call world_events without id for the list.")
    before = before_reserved()
    measured = await context.api.get("/api/world-events/effects", before=before)
    return shape.world_event(event, measured["effects"][key], measured["missing"], before)


async def _event_type(context: Context, key: str, symbol: str) -> dict:
    known = [row["id"] for row in event_types()]
    if key not in known:
        raise ToolError(f"Unknown type. Use one of: {', '.join(known)}.")
    before = before_reserved()
    answer = await context.api.get(f"/api/world-events/types/{key}", before=before)
    symbols = [market["symbol"] for market in answer["markets"]]
    if not symbols or symbol in answer["missing"]:
        raise ToolError(f"Prices could not be loaded: {', '.join(answer['missing'])}. This is temporary; try again.")
    if symbol and symbol not in symbols:
        raise ToolError(f"No table for this symbol. Use one of: {', '.join(symbols)}.")
    return shape.event_type(answer, symbol, before)


async def news_today(context: Context, args: NewsArgs) -> dict:
    days = args.days
    if args.day:
        try:
            asked = date.fromisoformat(args.day)
            days = (datetime.now(UTC).date() - asked).days + 1 if asked.isoformat() == args.day else 0
        except ValueError:
            days = 0
        if not 1 <= days <= 14:
            raise ToolError("day must be one of the last 14 days, written YYYY-MM-DD.")
    answer = await context.api.get("/api/news/candidates", days=days)
    if answer["missing"] == "yenileniyor":
        raise ToolError("The news archive is being updated right now. This is temporary; try again in a minute.")
    if answer["missing"]:
        raise ToolError("The news archive is not on this computer. The user has to sign in under Settings > Account and let the data load.")
    if args.day:
        answer |= {name: [row for row in answer[name] if row["date"] == args.day] for name in ("events", "days")}
    if not args.id:
        return shape.news_list(answer, whole=bool(args.day))
    event = next((row for row in answer["events"] if row["id"] == args.id), None)
    if event is None:
        raise ToolError("Unknown event. Call news_today without id, with the same days or day, for the list.")
    return shape.news_event(event)


async def show_index(context: Context, args: IndexArgs) -> dict:
    page = await context.api.get("/api/index", symbol=args.symbol)
    weights = await context.api.get("/api/index/weights", symbol=args.symbol)
    try:
        stats = await context.api.get("/api/index/stats", symbol=args.symbol, before=before_reserved())
    except ToolError:  # oynaklık ölçüsü ya da kısa geçmiş: ötekiler yine gösterilir
        stats = None
    return shape.index_page(page, weights, stats, args.members)


async def conditions_to_code(context: Context, args: ConditionArgs) -> dict:
    return {**await context.api.post("/api/strategy/rules-code", args.model_dump()), "next": "Nothing was tested. Use the code in run_test or start_search."}


def own_indicators(rows: list[dict]) -> str:
    """Rehberin "conditions" konusuna eklenen satırlar: kullanıcının kendi göstergeleri."""
    lines = [f"- ozel:{row['file']}({', '.join(f'{name}={value}' for name, value in row['params'].items())}): {row['name']}" for row in rows]
    return "\n\nThe user's own indicators:\n" + ("\n".join(lines) or "none saved")
