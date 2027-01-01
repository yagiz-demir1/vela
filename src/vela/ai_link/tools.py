"""Yardımcının araçları (G-1553). Her araç programın var olan bir yolunu çağırır; kendi hesabı yoktur.

Bilerek olmayanlar: final dönemi (hiçbir aracın dönem ya da sınır alanı yok, yazılırsa istek reddedilir; `strategy_exam` biten
strateji testinin finalinden yalnız hükmü ve puanı verir), silme, üstüne yazma,
kâğıt işlem, alarm, yedek ve hesap işleri. Mumlar da verilmez: veriye elle bakıp
kural seçmek deneme sayılmadan veriyi tüketirdi.
"""

from __future__ import annotations

import ast
import asyncio
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Awaitable, Callable, Literal

from pydantic import ConfigDict, Field, model_validator

from vela.ai_link import access, causes, guide, pages, shape
from vela.ai_link.calls import WAIT, Api, Args, Jobs, ToolError
from vela.indicators.formula import SERIES_FUNCTIONS, _number, parse_formula
from vela.research.exam_comment import MAX_PART
from vela.scan import presets
from vela.scan.check import check_formula
from vela.ui.saved_strategies import MAX_CODE
from vela.validation.holdout import holdout_start
from vela.web.assumptions import Assumptions
from vela.web.portfolio_api import Sleeve
from vela.web.research_api import MAX_IDEAS, MAX_PICKED, ParamRange
from vela.web.risk_settings import RiskSettings
from vela.web.tax_settings import TaxSettings
from vela.web.ui_settings_api import add_favorite, favorite_lists

# Ekranın varsayılanları (`js/assumptions.js` DEFAULTS): yardımcının testi, kullanıcının aynı testi ekranda yapmasıyla aynı
# sonucu verir. API'nin kendi varsayılanı daha eski ve faizsizdir.
SCREEN_DEFAULTS = {"execution": "close", "borrow_bps": 0, "currency": "local", "cash": "rate", "costs": "market",
                   "shorts": "market", "limits": "market"}
SCAN_DAYS = 260  # taramada en uzun geriye bakış (yaklaşık bir yıl)
RECENT = 26  # mum: taramadaki bir olay en çok bu kadar eski olabilir (Ichimoku bulutunun kayması)
EVENTS = {"crosses_above", "crosses_below", "bars_since", "boga_mum", "ayi_mum", "trend_kirilimi", "oto_trend_kirilimi", "pozitif_uyumsuzluk",
          "td_sayim", "piyasa_yapisi", "rsi_uyumsuzluk", "macd_uyumsuzluk", "likidite_avi", "dar_mum", "seri", "elder_impulse"}
# Süresi belli olmayan eski bir olayın fiyatını taşıyan göstergeler (G-1752): bugünün fiyatıyla karşılaştırmak o günden beri
# olan getiriyi, `value_when` gibi, süresiz gösterir.
HELD_LEVELS = {"fibonacci", "emir_blogu", "halftrend"}
RETURNS = {"roc", "momentum", "momentum_12_1", "endeks_fark", "sektor_getiri_fark", "goreli_guc", "sharpe_kayan", "clenow", "vwap_gun",
           "cmo", "coppock", "kst", "onceki_donem", "camarilla", "cpr", "vwap_bant", "pivot", "vwap"}
PASSES = {"abs", "log", "max", "min", "iff", "crosses_above", "crosses_below"}  # bugünün değerini olduğu gibi geçiren işlevler
SETTINGS = {"assumptions", "risk", "tax"}  # açıklaması rehberde olan alanlar
SETTING_MODELS = {"Assumptions", "RiskSettings", "TaxSettings"}
MAX_TESTS = 24  # tek çağrıdaki test
KEPT_DETAILS = 60  # ayrıntısı bellekte tutulan test
POLL = 1.0  # saniye: süren aramanın sorulma aralığı


class NoArgs(Args):
    pass


Code = Field(min_length=1, max_length=MAX_CODE, description="Strategy code; see guide topic 'code'")
Candle = Literal["1h", "2h", "4h", "1d", "1w"]
CANDLE = Field(default=None, description="Candle size, daily if omitted; hours only for crypto")
COST = Field(default=10.0, ge=0, le=500, description="Basis points per trade; only with assumptions.costs 'fixed'")


class Conditions(Args):
    """Test koşulları; yazılmayan varsayım ekranın varsayılanıdır."""
    assumptions: Assumptions | None = Field(default=None, description="Omitted fields use the app's defaults")
    cost_bps: float = COST

    def common(self) -> dict:
        chosen = self.assumptions.model_dump(exclude_unset=True) if self.assumptions else {}
        return {"assumptions": {**SCREEN_DEFAULTS, **chosen}, "cost_bps": self.cost_bps}


class RiskConditions(Conditions):
    risk: RiskSettings | None = Field(default=None)

    def common(self) -> dict:
        return {**super().common(), **({"risk": self.risk.model_dump(exclude_unset=True)} if self.risk else {})}


class GuideArgs(Args):
    topic: Literal[guide.TOPICS]
    find: str = Field(default="", max_length=100, description="For indicators and examples; empty lists the names")


class SymbolArgs(Args):
    text: str = Field(default="", max_length=60, description="Part of the symbol or name, e.g. 'dax', 'gold', 'AAPL'")
    asset_class: str | None = Field(default=None, description="hisse (stock), endeks (index), emtia (commodity), doviz (fx), tahvil (bond), kripto (crypto)")
    limit: int = Field(default=25, ge=1, le=200)


class CoverageArgs(Args):
    symbols: list[str] = Field(min_length=1, max_length=20)


class TestArgs(RiskConditions):
    code: str = Code
    symbols: list[str] = Field(min_length=1, max_length=12)
    variants: list[dict[str, int | float]] = Field(default_factory=lambda: [{}], min_length=1, max_length=12, description=(
        "Parameter sets, each replacing values in parametreler={...}, e.g. [{\"window\": 50}]. Every symbol runs with every set: "
        "one combination gives a full answer, several give a table"))
    timeframe: Candle | None = CANDLE
    start: date | None = None
    end: date | None = None
    tax: TaxSettings | None = None
    benchmark: Literal["hold", "index", "cash"] = "hold"
    trades: int = Field(default=0, ge=0, le=200, description="How many of the last trades to list (single test)")

    @model_validator(mode="after")
    def _not_too_many(self):
        if len(self.symbols) * len(self.variants) > MAX_TESTS:
            raise ValueError(f"at most {MAX_TESTS} tests per call; for more settings use start_search with mode 'grid'")
        return self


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
    timeframe: Literal["1d", "1w"] | None = Field(default=None, description="Candle size")
    exclude: list[str] = Field(default_factory=list, max_length=5000,
                               description="Symbols the idea was found on; they do not count in the cross test")
    origin: str | None = Field(default=None, description="Id of the result this strategy came from (list_results); its symbols are excluded too")
    rows: int = Field(default=15, ge=0, le=200, description="How many symbols to list, best first")


class MixArgs(RiskConditions):
    sleeves: list[MixSleeve] = Field(min_length=2, max_length=8, description="Each with code, one universe or symbol, and an optional weight. "
                                                                                 "To change parameters, change them in the code")


class SearchArgs(Conditions):
    mode: Literal["own", "ideas", "grid", "templates"] = Field(description="own: this code as it is. ideas: different strategies in `codes`. "
                                                                  "grid: every combination of `ranges`, each one a trial. "
                                                                  "templates: the app's ready-made strategies")
    code: str = Field(default="", max_length=MAX_CODE)
    codes: list[Annotated[str, Field(min_length=1, max_length=MAX_CODE)]] = Field(default_factory=list, max_length=MAX_IDEAS)
    ranges: dict[str, StrictRange] = Field(default_factory=dict, max_length=20, description="For grid: parameter name to start, stop, step")
    symbols: list[str] = Field(default_factory=list, max_length=MAX_PICKED, description="One or more symbols; or give universe or asset_type")
    universe: str = ""
    on_index: bool = Field(default=False, description="Test the universe's index itself instead of its stocks")
    asset_type: Literal["", "endeksler", "emtialar", "vadeliler"] = Field(default="", description="Fixed basket: indexes, commodities or futures")
    timeframe: Candle | None = CANDLE
    start: date | None = None
    budget: int = Field(default=20, ge=1, le=100, description="For templates: how many to try")
    note: str = Field(default="", max_length=500, description="The idea, or what the user asked for")
    origin: str | None = Field(default=None, description="Id of the result this strategy came from")

    @model_validator(mode="after")
    def _ideas_are_complete(self):
        if (self.mode == "ideas") != bool(self.codes):
            raise ValueError("mode 'ideas' needs `codes`; the other modes use `code`")
        if self.mode == "ideas" and not self.note.strip():
            raise ValueError("mode 'ideas' needs `note`: what the user asked for")
        return self


class SearchResultArgs(Args):
    session_id: int
    limit: int = Field(default=10, ge=1, le=100)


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
    limit: int = Field(default=20, ge=1, le=200)


class ResultArgs(Args):
    id: str = Field(max_length=40, description="Id from list_results: '12', 'atolye-7' or 'arama-3'")
    with_code: bool = True
    detail: bool = Field(default=False, description="Full notes, regimes, Monte Carlo, yearly returns (some only for tests run since the app started)")
    rows: int = Field(default=15, ge=0, le=200, description="For a list test: how many symbols to list")


class ExamArgs(Args):
    id: int = Field(ge=1, description="Number in the user's request")


class ExamCommentArgs(ExamArgs):
    version: str = Field(max_length=20, description="From strategy_exam")
    logic: str = Field(max_length=MAX_PART)
    periods: str = Field(max_length=MAX_PART)
    steps: str = Field(max_length=MAX_PART)
    risks: str = Field(max_length=MAX_PART)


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
    universe: str = Field(default="", description="Name of a list from overview")
    sector: str = ""
    limit: int = Field(default=30, ge=1, le=300)
    check_only: bool = Field(default=False, description="Only check a formula the user will run in the app")

    @model_validator(mode="after")
    def _universe_is_given(self):
        if not (self.universe or self.check_only):
            raise ValueError("`universe` is needed")
        return self


class PresetArgs(Args):
    find: str = Field(default="", max_length=100, description="Words from a name or id; empty lists the names")


@dataclass
class Context:
    """Araçların ortak nesneleri. `searches`: bu bağlantıdan başlatılan aramalar (yalnız onlar durdurulabilir)."""
    api: Api
    jobs: Jobs
    searches: set[int]
    details: dict[int, dict] = field(default_factory=dict)  # geçmiş numarası → testin tam cevabı: ayrıntı için yeniden test edilmez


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
    text = guide.topic_text(args.topic, SCREEN_DEFAULTS, args.find)
    if args.topic == "scan":
        return text + ", ".join((await context.api.get("/api/scan/sectors"))["sectors"])
    return text + pages.own_indicators(await context.api.get("/api/custom-indicators")) if args.topic == "conditions" else text


async def _find_symbols(context: Context, args: SymbolArgs) -> dict:
    wanted = args.text.casefold().strip()
    found = [row for row in await context.api.get("/api/symbols")
             if (wanted in row["symbol"].casefold() or wanted in row["name"].casefold())
             and args.asset_class in (None, row["asset_class"])]
    return {"total": len(found), "symbols": [{key: row[key] for key in ("symbol", "name", "asset_class", "currency")} for row in found[: args.limit]]}


async def _coverage(context: Context, args: CoverageArgs) -> dict:
    """Testten önce: sembolün geliştirme döneminde hangi günlerin verisi var (G-1557). Fiyat göstermez."""
    known = {row["symbol"]: row for row in await context.api.get("/api/symbols")}

    async def one(symbol: str) -> dict:
        try:
            span = (await context.api.get("/api/strategy/periods", symbol=symbol))["development"] or {}
        except ToolError as error:
            return {"symbol": symbol, "error": str(error)}
        info = known.get(symbol, {})
        return {"symbol": symbol, "name": info.get("name"), "asset_class": info.get("asset_class"), "currency": info.get("currency"),
                "test_from": span.get("start"), "test_to": span.get("end"), "hourly": info.get("asset_class") == "kripto" or None}

    rows = [await one(symbol) for symbol in args.symbols]
    return shape.table(rows, ("symbol", "name", "asset_class", "currency", "test_from", "test_to", "hourly", "error"))


def _candle(timeframe: str | None) -> dict:
    """Mum boyu yalnız seçildiyse gönderilir: seçilmeyen test, kodun kendi mumuyla (yoksa günlük) çalışır."""
    return {"timeframe": timeframe} if timeframe else {}


async def _run_test(context: Context, args: TestArgs) -> dict:
    body = {**args.common(), "code": args.code, **_candle(args.timeframe),
            "benchmark": args.benchmark, "start": args.start and args.start.isoformat(), "end": args.end and args.end.isoformat()}
    if args.tax:
        body["tax"] = args.tax.model_dump()

    async def one(symbol: str, params: dict) -> dict:
        answer = shape.single_test(await context.api.post("/api/strategy/test", {**body, "symbol": symbol, "params": params}), args.trades)
        if (number := answer.get("history_id")) is not None:
            context.details[number] = {**answer, "symbol": symbol}
            for old in list(context.details)[:-KEPT_DETAILS]:
                del context.details[old]
        return answer

    pairs = [(symbol, params) for symbol in args.symbols for params in args.variants]
    if len(pairs) == 1:
        return shape.brief(await one(*pairs[0]))
    done, key = [], access.link_key()
    for symbol, params in pairs:  # sırayla: ekrandaki kullanıcı beklemesin, geçmiş de bu sırada olsun
        if access.link_key() != key:  # kullanıcı bağlantıyı kapattı: kalanlar denenmez
            done.append({"symbol": symbol, "params": params, "error": "Not run: the user switched the connection off."})
            continue
        try:
            done.append({"symbol": symbol, "params": params, "answer": await one(symbol, params)})
        except ToolError as error:
            done.append({"symbol": symbol, "params": params, "error": str(error)})
    ids = [row["answer"]["chance"]["id"] for row in done if (row.get("answer", {}).get("chance") or {}).get("id") is not None]
    if ids:  # G-960: ilk satırlar da son denemeye kadarki aileyle ölçülsün
        latest = await context.api.get("/api/strategy/chances", ids=ids)
        for row in done:
            if (chance := row.get("answer", {}).get("chance")) and str(chance["id"]) in latest:
                chance.update(latest[str(chance["id"])])
    return shape.many_tests(done)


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
    body = {**args.common(), "code": args.code, "universe": args.universe, "params": args.params or None, "cross": True, **_candle(args.timeframe),
            "discovery": args.exclude, "origin": await _origin(context, args.origin)}
    return shape.list_test(await context.api.post("/api/strategy/batch", body), args.rows)


async def _mix(context: Context, args: MixArgs) -> dict:
    body = {**args.common(), "sleeves": [sleeve.model_dump() for sleeve in args.sleeves]}
    return shape.mix(await context.api.post("/api/strategy/portfolio", body))


async def _start_search(context: Context, args: SearchArgs) -> dict:
    body = {**args.common(), "source": {"own": "kendi", "ideas": "yapay", "grid": "parametre", "templates": "sablon"}[args.mode], "request": args.note,
            "code": args.code, "codes": args.codes, "ranges": {key: value.model_dump() for key, value in args.ranges.items()}, "symbols": args.symbols,
            "universe": args.universe, "on_index": args.on_index, "asset_type": args.asset_type, "budget": args.budget, **_candle(args.timeframe),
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
            value = row.get(name)
            return value is None, -(value or 0.0)

        rows.sort(key=rank)
    return shape.history_table(rows, args.limit)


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
        if args.detail and "hidden" not in answer:
            kept = context.details.get(int(number))
            if kept and shape.same_test(record, kept):
                # Bellekteki şans testi test günündendir; kayıttaki bütün denemelerle yeniden hesaplanır (G-2147).
                answer = {**answer, **{key: value for key, value in kept.items() if key != "chance"}}
    if not args.detail:
        answer = shape.brief(answer)
    return {**answer, "code": code} if args.with_code else answer


async def _compare_results(context: Context, args: CompareResultsArgs) -> dict:
    hidden = {row["id"] for row in await _rows(context) if "hidden" in row}
    if any(str(number) in hidden for number in args.ids):
        raise ToolError(shape.HIDDEN)
    return shape.saved_tests(await context.api.post("/api/history/compare", {"ids": args.ids}))


async def _strategy_exam(context: Context, args: ExamArgs) -> dict:
    return await context.api.get(f"/api/strategy-exam/{args.id}/comment")


async def _save_exam_comment(context: Context, args: ExamCommentArgs) -> dict:
    await context.api.post(f"/api/strategy-exam/{args.id}/comment", args.model_dump(exclude={"id"}))
    return {"saved": args.id, "note": "Shown in the app's report of this strategy, next to the score, which it does not change."}


async def _list_favorites(context: Context, args: NoArgs) -> dict:
    rows = await _rows(context)
    names = [entry["name"] or "Favoriler" for entry in favorite_lists()]
    kept = [row for row in rows if "favorite_lists" in row]
    return {"lists": {name: [row["id"] for row in kept if name in row["favorite_lists"]] for name in names}, **shape.history_table(kept, len(kept))}


async def _add_favorite(context: Context, args: FavoriteArgs) -> dict:
    if args.id not in {row["id"] for row in await _rows(context)}:
        raise ToolError("Unknown id. Use an id from list_results.")
    try:
        name = await asyncio.to_thread(add_favorite, args.id, args.list_name)
    except ValueError as error:
        raise ToolError(str(error)) from None
    return {"added": args.id, "list": name, "note": "Visible when the user opens Result history (again)."}


async def _list_strategies(context: Context, args: NoArgs) -> dict:
    return {"strategies": [{key: row[key] for key in ("file", "name", "timeframe", "updated_at")} for row in await context.api.get("/api/strategies")]}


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
    return inner + sum(_number(value) or 0 for value in values)


def _has_event(node: ast.AST) -> bool:
    """İçinde doğru/yanlış bir koşul ya da 0/1 veren bir gösterge var mı?"""
    return any(isinstance(part, (ast.Compare, ast.BoolOp, ast.Not)) or (isinstance(part, ast.Call) and part.func.id in EVENTS)
               for part in ast.walk(node))


def _period(node: ast.Call) -> float:
    """`shift`, `sum`, `highest` gibi işlevlerin süresi; yazılmadıysa 1."""
    index = SERIES_FUNCTIONS[node.func.id][2][0]
    return (_number(node.args[index]) or 0) if index < len(node.args) else 1


def _is_price(node: ast.AST) -> bool:
    """Yalnız fiyat sütunları ve onların hesabı mı (hacim fiyat değildir)?"""
    names = {part.id for part in ast.walk(node) if isinstance(part, ast.Name)}
    return bool(names - {"volume"}) and not any(isinstance(part, ast.Call) for part in ast.walk(node)) and not _has_event(node)


def event_age(node: ast.AST, asserted: bool = True) -> float:
    """Formülün baktığı en eski olay ya da geçmiş gösterge değeri kaç mum önce (G-1558). Fiyat ortalamaları ve fiyatın n günlük
    değişimi sayılmaz (`price_references`); üst sınırı olmayan `bars_since` ve `value_when` sonsuzdur. `asserted`: koşul olduğu gibi
    aranıyor (yalnız `and`/`or` içinde); değilse `bars_since(...) <= n` daha eski bir olayı da anlatabilir: en az 2 sayılır."""
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        left, right = node.left, node.comparators[0]
        if isinstance(node.ops[0], (ast.Gt, ast.GtE)):
            left, right = right, left
        if isinstance(left, ast.Call) and left.func.id == "bars_since" and (limit := _number(right)) is not None:
            return (limit if asserted else max(limit, 2)) + event_age(left.args[0], False)
    asserted = asserted and isinstance(node, (ast.Expression, ast.BoolOp))
    inner = max((event_age(child, asserted) for child in ast.iter_child_nodes(node)), default=0)
    if not isinstance(node, ast.Call):
        return inner
    name = node.func.id
    if name in ("bars_since", "value_when") or name in HELD_LEVELS:
        return float("inf")
    if name not in SERIES_FUNCTIONS or not SERIES_FUNCTIONS[name][2]:
        return inner
    series = node.args[0]
    if _has_event(series):
        return inner + _period(node)
    if name in ("shift", "change"):
        return inner if _is_price(series) else inner + _period(node)
    if name in ("sum", "highest", "lowest") and any(isinstance(part, ast.Call) for part in ast.walk(series)):
        return inner + min(_period(node), RECENT)  # göstergenin bugünkü yeri; eski fiyatla birlikte yine reddedilir
    return inner


def price_references(node: ast.AST) -> set[str]:
    """Bugünün karşılaştırıldığı eski fiyatlar ve getiri göstergeleri (önceki mum sayılmaz)."""
    found = set()
    for part in ast.walk(node):
        if not isinstance(part, ast.Call):
            continue
        if part.func.id in RETURNS:
            chosen = [item for item in part.keywords if item.arg != "column"]  # aynı dönemin iki seviyesi tek karşılaştırmadır
            found.add(ast.unparse(ast.Call(part.func, part.args, chosen)))
        elif part.func.id in ("shift", "change") and _is_price(part.args[0]) and _period(part) > 1:
            found.add(f"{ast.unparse(part.args[0])} {_period(part):g}")
        elif part.func.id in ("sum", "sma", "ema") and any(isinstance(inner, ast.Call) and inner.func.id in ("shift", "change") for inner in ast.walk(part.args[0])):
            found.add(ast.unparse(part))  # günlük değişimlerin toplamı, dönemin getirisidir
    return found


def _shifted_inside(node: ast.AST) -> bool:
    """Eski fiyat başka bir işlevin içinde mi (ör. 40 gün önceki ortalama)?"""
    return any(isinstance(inner, ast.Call) and inner.func.id in ("shift", "change") and _period(inner) > 1 and _is_price(inner.args[0])
               for part in ast.walk(node) if isinstance(part, ast.Call) and part.func.id not in PASSES for argument in part.args
               for inner in ast.walk(argument))


def describes_today(tree: ast.AST) -> bool:
    age, references = event_age(tree), price_references(tree)
    return age <= RECENT and len(references) <= 1 and not (age > 1 and references) and not _shifted_inside(tree)


def _is_preset(tree: ast.AST) -> bool:
    """Programın hazır taramalarından biri (varsayılan sayılarıyla) mı? Onlar olduğu gibi çalışır."""
    wanted = ast.dump(tree)
    return any(wanted == ast.dump(parse_formula(presets.render(item["id"], [spec["default"] for spec in item["params"]])).tree)
               for group in presets.catalog() for item in group["items"])


async def _scan(context: Context, args: ScanArgs) -> dict:
    if args.check_only:  # G-1781: kullanıcı formülü Tarayıcı'da kendisi çalıştırır; orada geriye bakış sınırı yoktur
        try:
            await asyncio.to_thread(check_formula, args.condition)
        except ValueError as error:
            raise ToolError(str(error)) from None
        return {"ok": True, "next": "Give the user the formula to paste into the Screener's formula box."}
    try:
        tree = parse_formula(args.condition).tree
    except ValueError as error:
        raise ToolError(str(error)) from None
    days = lookback(tree)
    if not describes_today(tree) and not _is_preset(tree):
        raise ToolError(f"A scan describes today: a signal or indicator value in it may be at most {RECENT} candles old (bars_since(...) <= {RECENT}; "
                        "no value_when, " + ", ".join(sorted(HELD_LEVELS)) + "), and it may compare the price with only one older day, not together with a past signal. "
                        "Test a rule with run_test instead.")
    if days > SCAN_DAYS:
        raise ToolError(f"A scan may look back at most {SCAN_DAYS} candles (this one: {days:g}): longer ones would show returns of the "
                        "reserved final period.")
    answer = await context.api.get("/api/scan", condition=args.condition, universe=args.universe, sector=args.sector)
    rows = answer["results"][: args.limit]
    return {"count": answer["count"], "total": answer["total"], "errors": len(answer["errors"]), **shape.table(rows, tuple(rows[0]) if rows else ()),
            "note": "Today's values, not a backtest. It sees recent prices inside the reserved period: never use it to judge or choose a trading rule or its symbols."}


async def _scan_presets(context: Context, args: PresetArgs) -> dict:
    """Ad listesi ya da aranan koşulların formülleri (varsayılan sayılarıyla)."""
    groups = (await context.api.get("/api/scan/presets"))["groups"]
    words = args.find.casefold().split()
    if not words:
        return {"names": {group["name"]: [item["id"] for item in group["items"]] for group in groups}, "next": "Use `find` for the formulas."}
    found = [item for group in groups for item in group["items"] if any(word in f"{item['id']} {item['label']} {item['hint']} {item['term']}".casefold() for word in words)]
    return shape.table([{**item, "formula": presets.render(item["id"], [spec["default"] for spec in item["params"]])} for item in found],
                       ("id", "label", "hint", "formula", "note"))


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
    Tool("data_coverage", "Before testing: which days of a symbol can be tested, its currency, whether hourly data exists. No prices.",
         CoverageArgs, _coverage, slow=True),
    Tool("run_test", "Backtest one strategy (also futures, hedges, options, stops, intraday) on one or more symbols and parameter sets. Every "
                     "combination counts as a trial and is saved in the app's Result history.", TestArgs, _run_test, slow=True, writes=True),
    Tool("compare_strategies", "Backtest 2 to 8 strategies side by side on one symbol. Each counts as a trial and is saved.",
         CompareArgs, _compare, slow=True, writes=True),
    Tool("run_list_test", "Cross test: one strategy on every symbol of a list, against buy and hold, corrected for similar symbols. Each symbol counts "
                          "as a trial; saved in Result history. Works for layered (futures, option) code too.",
         ListTestArgs, _list_test, slow=True, writes=True),
    Tool("run_mix", "Portfolio of 2 to 8 strategies: joint return, drawdown and correlation. Counts as trials. As in the app, a mix is not saved in "
                    "Result history, so report its numbers to the user.", MixArgs, _mix, slow=True, writes=True),
    Tool("start_search", "Search in the workshop, with the luck test over all trials so far. "
                         "Every candidate counts as a trial and is saved. One search at a time.", SearchArgs, _start_search, writes=True),
    Tool("search_result", "Progress or result of a search, best candidates first.", SearchResultArgs, _search_result),
    Tool("stop_search", "Stop a search started from here; finished candidates stay.", SessionArgs, _stop_search, writes=True),
    Tool("job_result", "Result of a test that was still running when its tool answered.", JobArgs, _job_result),
    Tool("list_results", "The app's Result history, including the user's own tests. Check it before testing an idea again.", ResultsArgs, _list_results),
    Tool("get_result", "One saved result with its code, notes and details.", ResultArgs, _get_result),
    Tool("compare_results", "Saved tests side by side, with deflated Sharpe.", CompareResultsArgs, _compare_results),
    Tool("strategy_exam", "Finished strategy test: score, steps, years. Read guide 'exam' first.", ExamArgs, _strategy_exam),
    Tool("save_exam_comment", "Write your comment on it into the app's report.", ExamCommentArgs, _save_exam_comment, writes=True),
    Tool("list_favorites", "The user's favorites lists and their results.", NoArgs, _list_favorites),
    Tool("add_favorite", "Add a saved result to a favorites list. Only for results worth the user's time.", FavoriteArgs, _add_favorite, writes=True),
    Tool("list_strategies", "Strategies saved in the app.", NoArgs, _list_strategies),
    Tool("get_strategy", "Code of a saved strategy.", FileArgs, _get_strategy),
    Tool("save_strategy", "Save strategy code under a new name; an existing one is never overwritten.", SaveArgs, _save_strategy, writes=True),
    Tool("scan", "Which symbols of a list meet a formula today. Language: guide topic 'scan'.", ScanArgs, _scan, slow=True),
    Tool("position_today", "Whether a saved daily or weekly test on one symbol would hold a position now: side, layer, entry day if recent.",
         pages.PositionArgs, pages.position_today, slow=True),
    Tool("world_events", "World events and elections since 2000; market moves after one (`id`) or all of a `type`, before the reserved period.",
         pages.EventArgs, pages.show_events, slow=True),
    Tool("news_today", "Short list of the last days' market news from the user's archive: important, at least 3 organisations, related market moved.",
         pages.NewsArgs, pages.news_today, slow=True),
    Tool("index_info", "An index: rules, members, weights, recent changes; volatility and drawdown before the reserved period.",
         pages.IndexArgs, pages.show_index, slow=True),
    Tool("conditions_to_code", "Turn indicator conditions into strategy code. Tests nothing.",
         pages.ConditionArgs, pages.conditions_to_code),
    Tool("stock_blocks", "Sharp moves of a stock in 5 years and their known news sources. Read guide 'causes' first.",
         causes.BlockArgs, causes.stock_blocks, slow=True),
    Tool("save_block_note", "Write what you found about a block into it, only with links of the pages you read.",
         causes.NoteArgs, causes.save_block_note, slow=True, writes=True),
    Tool("measure_cause", "What a series did when another one moved, before the reserved period.",
         causes.CauseArgs, causes.measure_cause, slow=True),
    Tool("scan_presets", "Ready-made scan formulas; they also show the formula language.", PresetArgs, _scan_presets),
)}


def _plain_schema(value):
    """Şemayı kısaltır: başlıklar, ortak modellerin Türkçe açıklamaları, "ya da boş" seçenekleri, metin uzunluğu sınırları ve boş
    varsayılanlar çıkar; sınırlar yine denetlenir."""
    if isinstance(value, list):
        return [_plain_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    if len(options := value.get("anyOf", [])) == 2 and options[1] == {"type": "null"}:
        value = {**options[0], **{key: item for key, item in value.items() if key != "anyOf" and item is not None}}
    if options == [{"type": "integer"}, {"type": "number"}]:
        return {"type": "number"}
    model = value.get("type") == "object" and "properties" in value
    return {key: ({name: _plain_schema(field) for name, field in item.items()} if key in ("properties", "$defs") else _plain_schema(item))
            for key, item in value.items()
            if not (key in ("title", "maxLength", "minLength") or (key == "default" and item == "") or (key == "description" and model))}


def _input_schema(args: type[Args]) -> dict:
    """Ayar nesnelerinin alanları burada yazılmaz, rehberin "settings" konusundadır: altı araçta yinelenirdi (G-1555). Yanlış alan
    ve değer yine reddedilir."""
    schema = {"properties": {}, **_plain_schema(args.model_json_schema())}
    for name in SETTINGS & schema["properties"].keys():
        schema["properties"][name] = {"type": "object", "description": "See guide topic 'settings'"}
    for name in ("entry", "exit") if args is pages.ConditionArgs else ():
        schema["properties"][name] |= {"items": {"type": "object"}}
        schema["$defs"] = {}
    if "$defs" in schema:
        schema["$defs"] = {name: item for name, item in schema["$defs"].items() if name not in SETTING_MODELS}
        if not schema["$defs"]:
            del schema["$defs"]
    return schema


def listing() -> list[dict]:
    """`tools/list` cevabı."""
    return [{"name": tool.name, "description": tool.description, "inputSchema": _input_schema(tool.args),
             "annotations": {"readOnlyHint": True} if not tool.writes else {"destructiveHint": False, "openWorldHint": False}}
            for tool in TOOLS.values()]


async def call(context: Context, name: str, arguments: dict) -> dict | str:
    """Aracı çalıştırır. Geçersiz alanda pydantic `ValidationError`, programın reddinde `ToolError`."""
    tool = TOOLS[name]
    args = tool.args.model_validate(arguments)
    if tool.slow:
        return await context.jobs.run(lambda: tool.run(context, args))
    return await tool.run(context, args)
