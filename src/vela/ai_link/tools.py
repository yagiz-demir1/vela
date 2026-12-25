"""Yardımcının araçları (G-1553). Her araç programın var olan bir yolunu çağırır; kendi hesabı yoktur.

Bilerek olmayanlar: final dönemi (hiçbir aracın dönem ya da sınır alanı yok, yazılırsa istek reddedilir), silme, üstüne yazma,
kâğıt işlem, alarm, anahtarlar, yedek, hesap ve Gemini'ye giden (ücretli olabilen) işler. Mumlar da verilmez: veriye elle bakıp
kural seçmek deneme sayılmadan veriyi tüketirdi.
"""

from __future__ import annotations

import ast
import asyncio
import time
from dataclasses import dataclass
from datetime import date
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field

from vela.ai_link import guide, shape
from vela.ai_link.calls import WAIT, Api, Jobs, ToolError
from vela.indicators.formula import SERIES_FUNCTIONS, parse_formula
from vela.ui.saved_strategies import MAX_CODE
from vela.validation.holdout import holdout_start
from vela.web.assumptions import Assumptions
from vela.web.portfolio_api import Sleeve
from vela.web.research_api import MAX_PICKED, ParamRange
from vela.web.risk_settings import RiskSettings
from vela.web.tax_settings import TaxSettings
from vela.web.ui_settings_api import add_favorite, favorite_lists

# Ekranın varsayılanları (`js/assumptions.js` DEFAULTS): yardımcının testi, kullanıcının aynı testi ekranda yapmasıyla aynı
# sonucu verir. API'nin kendi varsayılanı daha eski ve faizsizdir.
SCREEN_DEFAULTS = {"execution": "close", "borrow_bps": 0, "currency": "local", "cash": "rate", "costs": "market",
                   "shorts": "market", "limits": "market"}
SCAN_DAYS = 260  # taramada en uzun geriye bakış (yaklaşık bir yıl)
POLL = 1.0  # saniye: süren aramanın sorulma aralığı


class Args(BaseModel):
    """Araç alanları; tanınmayan alan hatadır (ör. dönem ya da final sınırı istenirse sessizce yutulmaz)."""
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


Code = Field(min_length=1, max_length=MAX_CODE, description="Strategy code; see guide topic 'code'")
COST = Field(default=10.0, ge=0, le=500, description="Cost per trade in basis points; used only with assumptions.costs = 'fixed'")


class Conditions(Args):
    """Test koşulları; yazılmayan varsayım ekranın varsayılanıdır."""
    assumptions: Assumptions | None = Field(default=None, description="See guide topic 'settings'; omitted fields use the app's defaults")
    cost_bps: float = COST

    def common(self) -> dict:
        chosen = self.assumptions.model_dump(exclude_unset=True) if self.assumptions else {}
        return {"assumptions": {**SCREEN_DEFAULTS, **chosen}, "cost_bps": self.cost_bps}


class RiskConditions(Conditions):
    risk: RiskSettings | None = Field(default=None, description="Stops, position size, drawdown limit; see guide topic 'settings'")

    def common(self) -> dict:
        return {**super().common(), **({"risk": self.risk.model_dump(exclude_unset=True)} if self.risk else {})}


class GuideArgs(Args):
    topic: Literal[guide.TOPICS]


class SymbolArgs(Args):
    text: str = Field(default="", max_length=60, description="Part of the symbol or name, e.g. 'dax', 'gold', 'AAPL'")
    asset_class: str | None = Field(default=None, description="hisse (stock), endeks (index), emtia (commodity), doviz (fx), tahvil (bond), kripto (crypto)")
    limit: int = Field(default=40, ge=1, le=200)


class TestArgs(RiskConditions):
    code: str = Code
    symbol: str = Field(max_length=40)
    params: dict[str, int | float] = Field(default_factory=dict, description="Values that replace those in parametreler={...}")
    timeframe: Literal["1d", "1h"] = "1d"
    start: date | None = None
    end: date | None = None
    tax: TaxSettings | None = None
    benchmark: Literal["hold", "index", "cash"] = "hold"
    trades: int = Field(default=0, ge=0, le=200, description="How many of the last trades to list")


class MixSleeve(Sleeve):
    model_config = ConfigDict(extra="forbid")


class StrictRange(ParamRange):
    model_config = ConfigDict(extra="forbid")


class CompareItem(Args):
    code: str = Code
    params: dict[str, int | float] = {}


class CompareArgs(RiskConditions):
    symbol: str = Field(max_length=40)
    strategies: list[CompareItem] = Field(min_length=2, max_length=8)


class ListTestArgs(RiskConditions):
    code: str = Code
    universe: str = Field(description="Name of a list from overview")
    params: dict[str, int | float] = {}
    exclude: list[str] = Field(default_factory=list, max_length=5000,
                               description="Symbols the idea was found on; they do not count in the cross test")
    origin: str | None = Field(default=None, description="Id of the result this strategy came from (list_results); its symbols are excluded too")
    rows: int = Field(default=25, ge=0, le=200, description="How many symbols to list, best first")


class MixArgs(RiskConditions):
    sleeves: list[MixSleeve] = Field(min_length=2, max_length=8, description="Each with code, one universe or symbol, and an optional weight. "
                                                                                 "To change parameters, change them in the code")


class SearchArgs(Conditions):
    mode: Literal["own", "grid", "templates"] = Field(description="own: this code as it is. grid: every combination of `ranges`, each one a trial. "
                                                                  "templates: the app's ready-made strategies")
    code: str = Field(default="", max_length=MAX_CODE)
    ranges: dict[str, StrictRange] = Field(default_factory=dict, max_length=20, description="For grid: parameter name to start, stop, step")
    symbols: list[str] = Field(default_factory=list, max_length=MAX_PICKED, description="One or more symbols; or give universe or asset_type")
    universe: str = ""
    on_index: bool = Field(default=False, description="Test the universe's index itself instead of its stocks")
    asset_type: Literal["", "endeksler", "emtialar", "vadeliler"] = Field(default="", description="Fixed basket: indexes, commodities or futures")
    start: date | None = None
    budget: int = Field(default=20, ge=1, le=100, description="For templates: how many to try")
    note: str = Field(default="", max_length=500, description="The idea in one sentence; shown in the app")
    origin: str | None = Field(default=None, description="Id of the result this strategy came from")


class SearchResultArgs(Args):
    session_id: int
    limit: int = Field(default=15, ge=1, le=100)


class SessionArgs(Args):
    session_id: int


class JobArgs(Args):
    job_id: str


class ResultsArgs(Args):
    kind: Literal["tek", "toplu", "tarama", "capraz", "atolye", "parametre"] | None = Field(
        default=None, description="tek: single, toplu: list, capraz: cross test, atolye: search candidate, parametre: parameter search")
    text: str = Field(default="", max_length=100, description="Part of the strategy name or target")
    favorites_only: bool = False
    sort: Literal["newest", "sharpe", "return"] = "newest"
    limit: int = Field(default=30, ge=1, le=200)


class ResultArgs(Args):
    id: str = Field(max_length=40, description="Id from list_results: '12', 'atolye-7' or 'arama-3'")
    with_code: bool = True
    rows: int = Field(default=25, ge=0, le=200, description="For a list test: how many symbols to list")


class CompareResultsArgs(Args):
    ids: list[int] = Field(min_length=1, max_length=20, description="Numeric ids from list_results")


class FavoriteArgs(Args):
    id: str = Field(max_length=40, description="Id from list_results")
    list_name: str = Field(default="", max_length=40, description="Favorites list; created if missing. Empty: the main list")


class FileArgs(Args):
    file: str = Field(max_length=200)


class SaveArgs(Args):
    code: str = Code
    name: str | None = Field(default=None, max_length=80)


class ScanArgs(Args):
    condition: str = Field(min_length=1, max_length=5000, description="Formula, e.g. 'rsi(close, 14) < 30 and close > sma(close, 200)'")
    universe: str = Field(description="Name of a list from overview")
    sector: str = ""
    limit: int = Field(default=50, ge=1, le=300)


@dataclass
class Context:
    """Araçların ortak nesneleri. `searches`: bu bağlantıdan başlatılan aramalar (yalnız onlar durdurulabilir)."""
    api: Api
    jobs: Jobs
    searches: set[int]


async def _overview(context: Context, args: NoArgs) -> dict:
    version, universes, baskets, active, looks = await asyncio.gather(
        context.api.get("/api/surum"), context.api.get("/api/research/universes"), context.api.get("/api/research/asset-types"),
        context.api.get("/api/research/active"), context.api.get("/api/strategy/final-looks"))
    return {"version": {"date": version.get("date"), "sha": version.get("sha")}, "reserved_from": holdout_start(),
            "times_the_user_opened_the_final_period": looks["count"], "running_search": active,
            "universes": [{key: row[key] for key in ("name", "count", "index", "history_since")} for row in universes],
            "asset_types": [{key: row[key] for key in ("key", "symbols")} for row in baskets],
            "default_assumptions": SCREEN_DEFAULTS, "guide_topics": guide.TOPICS}


async def _guide(context: Context, args: GuideArgs) -> str:
    return guide.topic_text(args.topic, SCREEN_DEFAULTS)


async def _find_symbols(context: Context, args: SymbolArgs) -> dict:
    wanted = args.text.casefold().strip()
    found = [row for row in await context.api.get("/api/symbols")
             if (wanted in row["symbol"].casefold() or wanted in row["name"].casefold())
             and args.asset_class in (None, row["asset_class"])]
    return {"total": len(found), "symbols": [{key: row[key] for key in ("symbol", "name", "asset_class", "currency")} for row in found[: args.limit]]}


async def _run_test(context: Context, args: TestArgs) -> dict:
    body = {**args.common(), "code": args.code, "symbol": args.symbol, "params": args.params, "timeframe": args.timeframe,
            "benchmark": args.benchmark, "start": args.start and args.start.isoformat(), "end": args.end and args.end.isoformat()}
    if args.tax:
        body["tax"] = args.tax.model_dump()
    return shape.single_test(await context.api.post("/api/strategy/test", body), args.trades)


async def _compare(context: Context, args: CompareArgs) -> dict:
    body = {**args.common(), "symbol": args.symbol, "strategies": [item.model_dump() for item in args.strategies]}
    return shape.comparison(await context.api.post("/api/strategy/compare", body))


async def _origin(context: Context, key: str | None) -> str | None:
    """Kaynağın programdaki biçimi: parametre araması (`arama-3`) o anki en iyi adayıyla yazılır (`arama-3.17`)."""
    if key is None or not key.startswith("arama-") or "." in key:
        return key
    row = next((row for row in await context.api.get("/api/history", kind="parametre") if shape.record_key(row) == key), None)
    if row is None:
        raise ToolError("Unknown origin. Use an id from list_results.")
    return f"{key}.{row['candidate_id']}"


async def _list_test(context: Context, args: ListTestArgs) -> dict:
    body = {**args.common(), "code": args.code, "universe": args.universe, "params": args.params or None, "cross": True,
            "discovery": args.exclude, "origin": await _origin(context, args.origin)}
    return shape.list_test(await context.api.post("/api/strategy/batch", body), args.rows)


async def _mix(context: Context, args: MixArgs) -> dict:
    body = {**args.common(), "sleeves": [sleeve.model_dump() for sleeve in args.sleeves]}
    return shape.mix(await context.api.post("/api/strategy/portfolio", body))


async def _start_search(context: Context, args: SearchArgs) -> dict:
    body = {**args.common(), "source": {"own": "kendi", "grid": "parametre", "templates": "sablon"}[args.mode], "request": args.note,
            "code": args.code, "ranges": {key: value.model_dump() for key, value in args.ranges.items()}, "symbols": args.symbols,
            "universe": args.universe, "on_index": args.on_index, "asset_type": args.asset_type, "budget": args.budget,
            "start": args.start and args.start.isoformat(), "origin": await _origin(context, args.origin)}
    session_id = (await context.api.post("/api/research/start", body))["session_id"]
    context.searches.add(session_id)
    return await _search_result(context, SearchResultArgs(session_id=session_id))


async def _search_result(context: Context, args: SearchResultArgs) -> dict:
    """Sürüyorsa en çok `WAIT` saniye bitmesini bekler; bitmezse ilerlemeyi söyler (sonuçları her soruşta okumadan)."""
    end = time.monotonic() + WAIT
    while (active := await context.api.get("/api/research/active")) and active["session_id"] == args.session_id:
        if time.monotonic() >= end:
            return {"status": "running", **active, "next": "Call search_result with this session_id."}
        await asyncio.sleep(POLL)
    return shape.search(await context.api.get(f"/api/research/{args.session_id}"), args.limit)


async def _stop_search(context: Context, args: SessionArgs) -> dict:
    if args.session_id not in context.searches:
        raise ToolError("Only a search started from here can be stopped. The user can stop the others in the app.")
    return await context.api.post(f"/api/research/{args.session_id}/stop", {})


async def _job_result(context: Context, args: JobArgs) -> dict:
    return await context.jobs.result(args.job_id)


async def _rows(context: Context, kind: str | None = None) -> list[dict]:
    lists = favorite_lists()
    return [shape.history_row(row, lists) for row in await context.api.get("/api/history", kind=kind)]


async def _list_results(context: Context, args: ResultsArgs) -> dict:
    wanted = args.text.casefold().strip()
    rows = [row for row in await _rows(context, args.kind)
            if wanted in f"{row['strategy']} {row['target']}".casefold() and (not args.favorites_only or "favorite_lists" in row)]
    if args.sort != "newest":
        name = {"sharpe": "sharpe", "return": "total_return"}[args.sort]

        def rank(row: dict) -> tuple:
            value = row.get("metrics", {}).get(name)
            return value is None, -(value or 0.0)

        rows.sort(key=rank)
    return {"total": len(rows), "results": rows[: args.limit]}


async def _get_result(context: Context, args: ResultArgs) -> dict:
    kind, _, number = args.id.rpartition("-")
    if not number.isascii() or not number.isdigit() or kind not in ("", "atolye", "arama"):
        raise ToolError("Unknown id. Use an id from list_results.")
    if kind == "arama":
        return shape.search(await context.api.get(f"/api/research/{number}"), 15)
    if kind == "atolye":
        answer = shape.candidate(await context.api.get(f"/api/research/candidates/{number}"))
        code = answer.pop("code")
    else:
        record = await context.api.get(f"/api/history/{number}")
        answer, code = shape.history_record(record, args.rows), record.get("code_used")
    return {**answer, "code": code} if args.with_code else answer


async def _compare_results(context: Context, args: CompareResultsArgs) -> dict:
    hidden = {row["id"] for row in await _rows(context) if "hidden" in row}
    if any(str(number) in hidden for number in args.ids):
        raise ToolError(shape.HIDDEN)
    return {"rows": await context.api.post("/api/history/compare", {"ids": args.ids})}


async def _list_favorites(context: Context, args: NoArgs) -> dict:
    rows = await _rows(context)
    names = [entry["name"] or "Favoriler" for entry in favorite_lists()]
    return {"lists": {name: [row for row in rows if name in row.get("favorite_lists", ())] for name in names}}


async def _add_favorite(context: Context, args: FavoriteArgs) -> dict:
    if args.id not in {row["id"] for row in await _rows(context)}:
        raise ToolError("Unknown id. Use an id from list_results.")
    try:
        name = await asyncio.to_thread(add_favorite, args.id, args.list_name)
    except ValueError as error:
        raise ToolError(str(error)) from None
    return {"added": args.id, "list": name, "note": "Visible when the user opens Result history (again)."}


async def _list_strategies(context: Context, args: NoArgs) -> dict:
    return {"strategies": [{key: row[key] for key in ("file", "name", "updated_at")} for row in await context.api.get("/api/strategies")]}


async def _get_strategy(context: Context, args: FileArgs) -> dict:
    if args.file not in {row["file"] for row in await context.api.get("/api/strategies")}:
        raise ToolError("Unknown file. Use a file from list_strategies.")
    return await context.api.get(f"/api/strategies/{args.file}")


async def _save_strategy(context: Context, args: SaveArgs) -> dict:
    return await context.api.post("/api/strategies", {"code": args.code, "name": args.name, "overwrite": False})


def lookback(node: ast.AST) -> float:
    """Formülün en çok kaç mum geriye baktığı: iç içe çağrıların süreleri toplanır. `bars_since` ve `value_when` süresizdir,
    sayılmaz."""
    inner = max((lookback(child) for child in ast.iter_child_nodes(node)), default=0)
    if not isinstance(node, ast.Call):
        return inner
    numeric = SERIES_FUNCTIONS[node.func.id][2] if node.func.id in SERIES_FUNCTIONS else range(len(node.args))
    values = [node.args[index] for index in numeric if index < len(node.args)] + [item.value for item in node.keywords]
    return inner + sum(value.value for value in values if isinstance(value, ast.Constant) and isinstance(value.value, (int, float)))


async def _scan(context: Context, args: ScanArgs) -> dict:
    try:
        days = lookback(parse_formula(args.condition).tree)
    except ValueError as error:
        raise ToolError(str(error)) from None
    if days > SCAN_DAYS:
        raise ToolError(f"A scan may look back at most {SCAN_DAYS} candles (this one: {days:g}): longer ones would show returns of the "
                        "reserved final period.")
    answer = await context.api.get("/api/scan", condition=args.condition, universe=args.universe, sector=args.sector)
    return {**answer, "results": answer["results"][: args.limit], "errors": len(answer["errors"]),
            "note": "Today's values, not a backtest. It sees recent prices inside the reserved period: never use it to judge or choose a trading rule or its symbols."}


async def _scan_presets(context: Context, args: NoArgs) -> dict:
    return await context.api.get("/api/scan/presets")


@dataclass(frozen=True)
class Tool:
    """`slow`: iş olarak çalışır (uzarsa numara döner). `writes`: programda kayıt oluşturur."""
    name: str
    description: str
    args: type[Args]
    run: Callable[[Context, Any], Awaitable[dict | str]]
    slow: bool = False
    writes: bool = False


TOOLS = {tool.name: tool for tool in (
    Tool("overview", "Start here: lists of symbols, fixed baskets, default settings, the reserved period, whether a search is running.",
         NoArgs, _overview),
    Tool("guide", "How to write strategy code, use futures, options, stops and limits, and read results. Read 'code' and 'results' before testing.",
         GuideArgs, _guide),
    Tool("find_symbols", "Find symbols by name or code.", SymbolArgs, _find_symbols),
    Tool("run_test", "Backtest one strategy on one symbol (also futures, hedges, options, stops, intraday). Counts as a trial and is saved in "
                     "the app's Result history.", TestArgs, _run_test, slow=True, writes=True),
    Tool("compare_strategies", "Backtest 2 to 8 strategies side by side on one symbol. Each counts as a trial and is saved.",
         CompareArgs, _compare, slow=True, writes=True),
    Tool("run_list_test", "Cross test: one strategy on every symbol of a list, against buy and hold, corrected for similar symbols. Each symbol counts "
                          "as a trial; saved in Result history. Not for layered (futures, option) code.",
         ListTestArgs, _list_test, slow=True, writes=True),
    Tool("run_mix", "Portfolio of 2 to 8 strategies: joint return, drawdown and correlation. Counts as trials. As in the app, a mix is not saved in "
                    "Result history, so report its numbers to the user.", MixArgs, _mix, slow=True, writes=True),
    Tool("start_search", "Run a strategy, a parameter grid or the ready-made templates in the workshop, with the luck test over all trials so far. "
                         "Every candidate counts as a trial and is saved. One search at a time.", SearchArgs, _start_search, writes=True),
    Tool("search_result", "Progress or result of a search, best candidates first.", SearchResultArgs, _search_result),
    Tool("stop_search", "Stop a search started from here; finished candidates stay.", SessionArgs, _stop_search, writes=True),
    Tool("job_result", "Result of a test that was still running when its tool answered.", JobArgs, _job_result),
    Tool("list_results", "The app's Result history, including the user's own tests. Check it before testing an idea again.", ResultsArgs, _list_results),
    Tool("get_result", "One saved result with its code, notes and details.", ResultArgs, _get_result),
    Tool("compare_results", "Saved tests side by side, with deflated Sharpe.", CompareResultsArgs, _compare_results),
    Tool("list_favorites", "The user's favorites lists and their results.", NoArgs, _list_favorites),
    Tool("add_favorite", "Add a saved result to a favorites list. Only for results worth the user's time.", FavoriteArgs, _add_favorite, writes=True),
    Tool("list_strategies", "Strategies saved in the app.", NoArgs, _list_strategies),
    Tool("get_strategy", "Code of a saved strategy.", FileArgs, _get_strategy),
    Tool("save_strategy", "Save strategy code under a new name; an existing one is never overwritten.", SaveArgs, _save_strategy, writes=True),
    Tool("scan", "Which symbols of a list meet a formula today.", ScanArgs, _scan, slow=True),
    Tool("scan_presets", "Ready-made scan formulas; they also show the formula language.", NoArgs, _scan_presets),
)}


def _plain_schema(value):
    """Şemayı kısaltır: yer tutan başlıklar, ortak modellerin Türkçe açıklamaları ve "ya da boş" seçenekleri çıkar."""
    if isinstance(value, list):
        return [_plain_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    if len(options := value.get("anyOf", [])) == 2 and options[1] == {"type": "null"}:
        value = {**options[0], **{key: item for key, item in value.items() if key != "anyOf" and item is not None}}
    model = value.get("type") == "object" and "properties" in value
    return {key: ({name: _plain_schema(field) for name, field in item.items()} if key in ("properties", "$defs") else _plain_schema(item))
            for key, item in value.items() if not (key == "title" or (key == "description" and model))}


def _input_schema(args: type[Args]) -> dict:
    schema = {"properties": {}, **_plain_schema(args.model_json_schema())}
    for name, field in schema.get("$defs", {}).get("Assumptions", {}).get("properties", {}).items():
        field["default"] = SCREEN_DEFAULTS[name]  # modelin kendi varsayılanı değil, burada kullanılan
    return schema


def listing() -> list[dict]:
    """`tools/list` cevabı."""
    return [{"name": tool.name, "description": tool.description, "inputSchema": _input_schema(tool.args),
             "annotations": {"readOnlyHint": not tool.writes, "destructiveHint": False, "openWorldHint": False}}
            for tool in TOOLS.values()]


async def call(context: Context, name: str, arguments: dict) -> dict | str:
    """Aracı çalıştırır. Geçersiz alanda pydantic `ValidationError`, programın reddinde `ToolError`."""
    tool = TOOLS[name]
    args = tool.args.model_validate(arguments)
    if tool.slow:
        return await context.jobs.run(lambda: tool.run(context, args))
    return await tool.run(context, args)
