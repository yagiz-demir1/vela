"""Yardımcının Nedensellik araçları (G-1618): blokları okur, bloka kaynaklı not yazar, bir nedeni ölçer.

Ekran geçmişi açıklar ve ayrılmış dönemi de gösterir. Yardımcı ise strateji de arayabildiği için o dönemin yalnız günlerini ve haber
kaynaklarını görür: hareketin yönü, boyu ve payları verilmez, ölçüm dönemden önce biter.
"""

from __future__ import annotations

import asyncio
from datetime import date
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from vela.ai_link import shape
from vela.ai_link.calls import Args, ToolError
from vela.ai_link.pages import before_reserved
from vela.causal import weekly
from vela.ui import block_notes

if TYPE_CHECKING:
    from vela.ai_link.tools import Context

SHOWN_WEEKS = 30
SECTOR = Field(default=False, description="Its sector instead")


class BlockArgs(Args):
    symbol: str = Field(max_length=20)
    sector: bool = SECTOR


class Source(Args):
    title: str = Field(min_length=1, max_length=160)
    url: str = Field(max_length=600, description="The page you read")


class NoteArgs(BlockArgs):
    day: date = Field(description="A day of the block")
    text: str = Field(min_length=1, max_length=700, description="What the sources say, in the user's language")
    other_cause: str = Field(default="", max_length=300, description="Another possible cause")
    sources: list[Source] = Field(min_length=1, max_length=5)


class CauseArgs(Args):
    cause: str = Field(max_length=20, description="Series id, see guide topic 'causes'")
    target: str = Field(max_length=20)
    size: Literal["any", "clear", "hard"] = "clear"
    direction: Literal["up", "down"] = "up"
    weeks_after: Literal[0, 1, 4] = Field(default=0, description="0: same week")


async def _answer(context: Context, args: BlockArgs) -> dict:
    return await context.api.get(f"/api/causality/{args.symbol}", sector=args.sector)


async def stock_blocks(context: Context, args: BlockArgs) -> dict:
    answer, before = await _answer(context, args), before_reserved()
    if "asset" in answer:
        raise ToolError("Blocks are for stocks and sectors. For an index or a commodity read its news and use measure_cause.")
    noted = [note["day"] for note in answer["notes"]]
    rows = []
    for block in answer["blocks"]:
        open_ = block["end"] < before
        rows.append({"start": block["start"], "end": block["end"], "move": block["move"] if open_ else None,
                     "company_part": block["shares"].get("own") if open_ else None,
                     "sources": ", ".join(dict.fromkeys(source["kind"] for source in block["sources"])),
                     "note": any(block["start"] <= day <= block["end"] for day in noted)})
    return shape.stock_blocks(answer, rows, before, args.sector)


async def save_block_note(context: Context, args: NoteArgs) -> dict:
    day = args.day.isoformat()
    block = next((one for one in (await _answer(context, args))["blocks"] if one["start"] <= day <= one["end"]), None)
    if block is None:
        raise ToolError("No block on this day. Call stock_blocks for the list.")
    try:
        await asyncio.to_thread(block_notes.save, args.symbol, start=block["start"], end=block["end"], day=block["peak"], sector=args.sector,
                                text=args.text, other=args.other_cause, sources=[source.model_dump() for source in args.sources])
    except (ValueError, OSError) as error:
        raise ToolError(str(error)) from None
    return {"saved": args.symbol, "block": [block["start"], block["end"]], "note": "Kept with this block. No visible screen shows block notes now: tell the user what you found, with the links."}


async def measure_cause(context: Context, args: CauseArgs) -> dict:
    if unknown := [name for name in (args.cause, args.target) if name not in weekly.SERIES]:
        raise ToolError(f"Unknown series: {', '.join(unknown)}. Use one of: {', '.join(weekly.SERIES)}.")
    before = before_reserved()
    answer = await context.api.get("/api/questions/ask", cause=args.cause, target=args.target, size=args.size, direction=args.direction,
                                   ahead=args.weeks_after, before=before)
    return shape.measured_cause(answer, before, SHOWN_WEEKS)
