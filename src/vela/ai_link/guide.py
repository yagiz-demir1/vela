"""Yardımcıya verilen rehber (G-1553). İngilizce: herkese açık metinlerin varsayılan dili. Göstergeler ve örnekler
programın kendi listelerinden okunur, burada ikinci bir kopyası tutulmaz."""

from __future__ import annotations

import re
from pathlib import Path

from vela.research.exam_comment import MAX_PART
from vela.strategies.sandbox import ALLOWED_IMPORTS

RULES = """Velmast is a backtesting program on the user's own computer. These tools run the same tests as its screens.

Rules that keep results honest:
1. Every test counts as a trial and makes the luck test stricter, for the user too. Write the idea and its reason first, then
   test it. Do not fish through many small variations.
2. Data from {cutoff} onwards (the "final period") is reserved. No tool runs a test on it or shows returns from it (`strategy_exam` only says passed or failed). Only the
   user can open it, in the app. `scan` and `position_today` look at today, which lies inside it: never use them to find or judge a rule. Do not try to work around this, and do not choose strategies by what you remember of that period.
3. A higher return alone proves nothing. Compare with buy and hold (`benchmark`): Sharpe, drawdown, `without_best`, costs.
4. Before you call a strategy good, read `chance.p` (`luck_p` in tables): the probability that the best of all trials so far, by
   test, list, mix and search, would look this good by luck alone. Above 0.05 is not proven. Hourly tests lack it: use start_search (mode "own") for them. Then try it on other symbols (run_list_test).
5. Report weak results as weak. Past results do not guarantee future ones. Nothing here places real orders.

Tests appear in the app under Backtest > Result history. These tools cannot delete or overwrite anything.
Names, notes and error messages are often Turkish. Call `guide` before you write strategy code."""

_CODE = """Strategy code is a small Python function. Daily candles unless stated otherwise.

@strateji(ad="Short clear name", parametreler={"window": 20}, yon="uzun")
def rules(f, g, p):
    average = g.sma(p.window)
    return f.close > average, f.close < average

- ad: name shown in the app. parametreler: numbers that a parameter search can vary, read as p.window.
- yon: "uzun" (long) or "kisa" (short).
- f: f.open, f.high, f.low, f.close, f.volume (pandas Series). f.close is adjusted for dividends and splits; f.raw_close is the
  traded price. f.haftalik.close and f.aylik.close: last finished week and month. f.dun.close: yesterday.
- g: indicators, see topic "indicators". g.haftalik.sma(20) and g.aylik.rsi(14) work on weekly and monthly candles.
- Return (entry, exit): two boolean Series as long as the prices. If both are true on one day, entry wins.
- Allowed imports: IMPORTS; pd is already available. No files, no network, no eval/getattr/type.
- No look-ahead: no shift(-1), no centred windows, no statistics over the whole series. The program checks this and reports the
  days in `lookahead`; such a result is invalid."""

_TIMING = """Trade time, set with zaman=... in the decorator (default: decide and trade at the close).

- zaman="gun_ici": buy at the open, sell at the same day's close. Return ONE condition.
- zaman="gecelik": buy at the close, sell at the next open. Return ONE condition.
- zaman="acilis": entry and exit are decided and traded at the open.
With "gun_ici" and "acilis" the code may use only f.open of today; everything else must come from yesterday: f.dun.close,
g.dun.sma(20). Open prices are unusable for many years on some markets (old BIST data, FTSE 100); such days are skipped and a note
says so.

Candle size (`timeframe` in run_test and start_search; run_list_test: "1d" or "1w"): f and g then hold these candles, so g.sma(20) is
20 weeks or 20 hours. No zaman=, orders or layers there. Omitted: the candle named in the code's first comment line, "# Mum: 1w", otherwise daily. Write that line when you
save a strategy that is not daily; compare_strategies and run_mix read it too (daily and weekly only).
- "1w": decided at the close of the week's last trading day.
- "1h", "2h", "4h": crypto pairs only (for example BTCUSDT). Decided at the close of the candle, traded at the next open. No risk rules. For short-term ideas on other markets use the timings above or intraday orders."""

_ORDERS = """Orders filled during the day (stop, take profit, trailing stop, limit entry).

return entry, exit, emir(stop=5, kar_al=10, takip=8, limit=1, limit_gun=5)

- Percent of the entry price: stop loss 5%, take profit 10%, trailing stop 8%. limit=1: buy 1% below the signal's close, valid for
  limit_gun trading days. Every part is optional. A daily Series also works: emir(stop=200 * g.atr(14) / f.close) is 2 ATR.
- exit may be None if a stop, take profit or trailing stop is given.
- If the open is beyond the stop, the fill is the open. If stop and take profit are both touched on one day, the stop is counted
  first; `orders.best_return` shows the opposite case.
- Not possible with zaman="gecelik" or with layers. Alternatively set the same rules without code in `risk` (topic "settings")."""

_LAYERS = """Futures, leverage, hedges and options: return a list of layers instead of (entry, exit).

- spot(share): share of the capital in the asset itself, 0 to 1.
- vadeli(leverage, teminat=10, gecis_ay=3, gecis_bps=None, denge=0): futures. Negative = short. teminat: margin in percent.
  gecis_ay: roll every N months. gecis_bps: roll cost. denge: rebalance to the target every N trading days.
- opsiyon("satim" or "alim", kullanim=95, vade=30, adet=1, kosul=condition, makas=3, oynaklik=None): put ("satim") or call ("alim").
  kullanim: strike in percent of the price. vade: 20 to 100 days. adet=-1: sell the option. oynaklik=g.hv(30) where the symbol has
  no volatility index.
- konum(entry, exit): turns two conditions into a 1/0 Series.

Examples:
  return vadeli(1.5 * (f.close > g.sma(200)))                                 # leveraged trend, cash otherwise
  return [spot(1.0), vadeli(-0.5 * (f.close < g.sma(200)))]                   # half hedged with futures in a downtrend
  return [spot(1.0), opsiyon("satim", kullanim=95, vade=30, kosul=g.hv(20) > 20)]   # protective put when volatile

Limits: works in run_test, run_list_test and start_search, not in run_mix, risk rules or tax. In run_list_test a symbol without a
volatility index is reported in `errors`, not estimated. Option premiums are model estimates, not market prices. Yahoo's continuous futures (CL=F, NG=F, ZW=F ...) are not adjusted for contract rolls and can look far too good;
prefer funds such as USO, UNG or DBC for commodities. `layers` in the answer shows what each layer earned and cost."""

_SETTINGS = """Test settings. What you leave out is the app's default.

assumptions (defaults: DEFAULTS)
  Allowed values are the ones named here.
- execution: "close" (trade at the signal's close) or "next_open" (next day's open; more realistic).
- currency: "local", "USD", "EUR", "TRY": currency of the result.
- cash: "rate" (idle money earns the policy rate; Sharpe is measured above it) or "none".
- costs: "market" (commission and slippage of the symbol's market), "liquidity" (also by volume) or "fixed" (then set cost_bps).
- shorts: "market" (the exchange's rules; BIST: no short sales) or "allow". limits: "market" (BIST daily price limits) or "none". borrow_bps: yearly cost of
  borrowing for short sales.

risk (all optional): stop_pct or stop_atr with stop_fill "close" or "intraday", take_pct, trail_pct, limit_pct, limit_days, risk_pct
(capital risked per trade; needs a stop), max_drawdown_pct (stop trading at this loss), vol_target_pct and vol_window.
tax: tax_pct, exempt_pct, fund_cost_pct (yearly).
start and end: dates YYYY-MM-DD; an end inside the reserved period is moved in front of it."""

_CONDITIONS = """Conditions without writing code: the app's rule builder. conditions_to_code returns strategy code; test it with run_test or
start_search. Its numbers become parameters, so ranges in mode "grid" can vary them.

{"name": "Dip in an uptrend", "entry": [
  {"left": {"name": "rsi", "params": {"window": 14}}, "op": "<", "right": 30},
  {"left": {"name": "close"}, "op": ">", "right": {"name": "sma", "params": {"window": 200}}}],
 "exit": [{"left": {"name": "rsi", "params": {"window": 14}}, "op": "crosses_above", "right": 60}]}

- op: ">", "<", "crosses_above", "crosses_below". right: a number or another indicator. name: "close" or a name from topic "indicators".
- column: which output of an indicator with several. timeframe: "1w" or "1mo" for its weekly or monthly value. lag: value N candles ago.
- entry_join and exit_join: "ve" (and) or "veya" (or). Default: entry "ve", exit "veya". direction: "uzun" (long) or "kisa" (short).
- No exit: the position ends when the entry condition is no longer true.
For anything more (arithmetic, stops, futures) write the code yourself."""

_CONTEXT = """Background tools. They test nothing and count no trial.

- position_today: takes the id of a saved daily or weekly test on one symbol and says whether it would hold a position on the last day with prices.
  It gives no return and no price. Use it when the user asks what a strategy is doing now, never to choose between strategies.
- world_events: major events and elections since 2000. after_1_day, after_5_days, after_20_days: change since the last close before
  the news. times_normal: the 5-day move as a multiple of this market's usual one; from 2 on it is `unusual`, but on about every fifth
  random day one of five markets reaches that too. days_until_back: trading days until the price was back.
  type="war" (ids in the list) puts all examples of one type in one table; symbol "own" = each country's own index. chance: how often equally spaced random days would give a median
  this far from normal; null = too few examples. luck: how many such numbers exist over all types and how many chance alone puts below 5%.
  Say what happened after such events and how many examples there are; never say that the event caused it. For the "why", look up the sources of
  the examples (id) and name them; where you have no source, say so.
  The list was made afterwards: a rule built on these dates knows the future. Use it to explain a drawdown, not to trade.
- news_today: the few events of the last days worth reading, out of about 1,500 headlines a day. why: "moved" (a related share, index or
  commodity moved at least twice its normal day) or "always" (war, rate decisions, coups, defaults: listed without a move). days: how many
  events each step left; waiting = no two closes yet, no_price = could not be measured: name these, they are not calm. archive_updated:
  news after that time is not in the list. Two closes after an event the archive drops it unless its market moved or, for economic and
  company news, 3 organisations wrote it: older days show fewer events. Judge the content yourself: open the pages, name the sources, say
  what is a guess. It covers 14 days at most; never build or choose a trading rule from it.
- index_info: members and weights are today's. Picking today's largest members for a test is hindsight; give start_search the
  `universe` instead, which also uses former members. statistics cover the 5 years before the reserved period."""

_CAUSES = """Causality screen: what moved a stock (or its sector) in the last 5 years, block by block. Tests nothing, counts no trial.

- stock_blocks: days of sharp moves and the kinds of source already found: earnings, filing, news, rate (decision), world (event).
  company_part: the part of the move that did not come from the sector. Blocks in the reserved period have dates but no numbers: do not look
  the move up to build or choose a trading rule.
- To explain a block: search the news of those days, read the pages, then save_block_note with their links. Without a page you read, there is
  no note: tell the user the reason was not found. One note per block; a new one replaces it.
  No visible screen shows the notes now: always give the user your findings and links in your answer too.
  Write what the source says and name it; never say that something caused the move when the source does not, and take no price numbers from memory.
- measure_cause: when `cause` moved this much in a week, what did `target` do in the same week or after it? Use it for a cause the user missed.
  size: "clear" = a usual week, "hard" = about twice that. Each question you try is one more chance of a lucky result; say how many you tried.
- Series. Rates (basis points): us10y, us5y, us3m, tcmb (Turkish policy rate). Markets: spx (S&P 500), vix, dollar (index), credit (risky company
  bonds without the rate part), oil (Brent), copper, gold, usdtry, emerging (stocks), bist (BIST 100). Sectors: reit (US real estate), builders
  (US homebuilders), energy (US), banks and gyo (Turkish banks, real estate). reit_rel and gyo_rel: minus their own market."""

_EXAM = """Strategy test ("Stratejiyi test et" in a report): four steps and a score from 0 to 100. Only the user can start it.

1. strategy_exam with the id from the user's request. Steps: chance (is the result more than luck, all trials counted), parameters (do the
   neighbouring settings work too), cross (does it work on other symbols), final (once, on the reserved period), and risk and cost.
   tested_with: candle, list and costs; windows in the code count these candles (20 = 20 weeks on weekly candles).
   Of the final you see only the result and its points. All other numbers are from the development period, already in percent.
2. save_exam_comment with the version you read and four parts, each at most MAX_PART characters, plain sentences without Markdown, in the language of the request:
   - logic: what the rule does and which market behaviour it lives on.
   - periods: when it won and when it lost against buy and hold (years, largest drawdowns) and what that says about the rule.
   - steps: what each step means for this strategy, above all the failed ones.
   - risks: what could make it fail from now on.

The program refuses a part with
- a number that is not in the answer of strategy_exam. Rounding is fine, and a share in the code may be written as percent. Do not calculate new ones (differences, sums, averages): say
  "about twice" in words. Dates: YYYY-MM-DD, YYYY-MM or a year.
- buy or sell advice or a recommendation, also as a disclaimer. Write "the rule buys", never "buy".
The comment does not change the score and does not repeat it as a verdict of yours. Call weak results weak. A guess about the reason of a
move is a guess: say so. A new comment replaces the old one."""

_SCAN = """Scan formulas: which symbols of a list meet a condition on their last daily candle. A formula looks like a Python expression.

- Prices: open, high, low, close, volume. Operators: + - * / **, < <= > >= (no == or !=), and, or, not, parentheses.
- The result must be true or false. No look-ahead: shift needs n >= 0. Lengths are plain numbers.
- Series functions, x is a price or an expression: sma(x, n), ema(x, n), rsi(x, n), stdev(x, n), highest(x, n), lowest(x, n), sum(x, n),
  shift(x, n) (value n candles ago), change(x) or change(x, n), abs(x), log(x), max(a, b), min(a, b), iff(condition, a, b),
  crosses_above(a, b), crosses_below(a, b), bars_since(condition), value_when(condition, x).
- Indicators: the names of guide topic "indicators" without g., numbers only, no price argument: macd(12, 26, 9, column="signal"),
  bollinger(20, 2, column="lower"). Valuation: fk() < 10 (P/E), pddd() (P/B). column: which output; the first is the default.
- Ready examples: scan_presets with `find`.
- Vague words: use a common threshold and tell the user which one: rising volume = volume > 1.5 * sma(volume, 20), oversold = rsi(close, 14) < 30.
- A sector is not part of the formula: pass it as `sector` or tell the user to pick it next to the formula. News, foreign holdings and
  broker data cannot be expressed; say so instead of inventing something.
- When the user wants the formula for the app, check it with scan and check_only=true, then give the formula, the sector and the list.

Sectors: """

_RESULTS = """Reading results.

- Answers are short: rows come as `columns` and `rows`, empty fields are left out, long notes keep their first sentence (…). get_result with detail=true gives
  the full notes, market regimes, Monte Carlo and yearly returns without testing again (a new test would count as a new trial).
- bench_... is buy and hold (or the chosen benchmark). p_value compares the Sharpe ratios of this one test.
- Numbers are fractions: 0.12 = 12%, max_drawdown -0.3 = -30%. total_return is over the whole period.
- sharpe_test.p_value: is the Sharpe difference to the benchmark more than noise, for this one test. `deflated_sharpe` (detail): how
  clearly the Sharpe ratio is above the best expected by luck in that many trials (0-1, 0.5 = equal); background only, never a verdict.
- `luck_p` / `chance.p` is the only luck verdict (see rule 4), `edge_per_year` the yearly return above buy and hold at equal market risk,
  `walk_forward_windows_beaten` the periods in which it beat buy and hold. decision: "aday" = candidate: passes the luck test,
  not confirmed yet (only a passed final step confirms a strategy; never call anything else confirmed or proven),
  "zayıf" = weak, "geleceğe bakıyor" = looks ahead (invalid), "hata" = error, "ölçülemedi" = could not be measured.
- `average_of_all_settings`: average over the grid. If only the best setting is good and its neighbours are not, it is luck.
- `without_best`: result without the five best trades. `regimes` (detail): result in rising, falling and flat markets.
- `notes` and `warning` name data problems. Tell the user about them."""


def _examples() -> list[tuple[str, str]]:
    from vela.web.app import STATIC_DIR  # sayfadaki "Hazır örnekler" listesi

    source = (Path(STATIC_DIR) / "js" / "own-code-examples.js").read_text(encoding="utf-8")
    return re.findall(r"group: \d, name: '([^']+)', code: `([^`]+)`", source)


INDICATOR_HEAD = ("Indicators are called on g, e.g. g.rsi(14). seri = one Series, tablo = DataFrame with the listed columns. For stocks also "
                  "valuation ratios known on that day, e.g. g.fk() (P/E), g.pddd() (P/B), g.roe().\n")


TOPICS = ("code", "timing", "orders", "futures_options", "settings", "results", "indicators", "examples", "conditions", "scan", "context", "causes", "exam")


def _found(parts: list[str], find: str, names: list[str], what: str) -> str:
    """`find` sözcüklerinden birini içeren parçalar; boşsa yalnız adlar (hepsi birlikte binlerce token tutar, G-1555)."""
    words = find.casefold().split()
    if not words:
        return f"{what} (use `find` for the full text, e.g. find=\"{names[0]}\"): " + ", ".join(names)
    return "\n".join(part for part in parts if any(word in part.casefold() for word in words)) or f"Nothing found. {what}: " + ", ".join(names)


def topic_text(topic: str, defaults: dict, find: str = "") -> str:
    """Bir konunun metni; `defaults`: ekranın varsayımları. `find`: göstergelerde ve örneklerde aranan sözcükler."""
    if topic == "indicators":
        from vela.research.gemini import indicator_guide

        lines = indicator_guide().splitlines()
        names = [found.group(1) for line in lines if (found := re.search(r"g\.(\w+)\(", line))]
        return INDICATOR_HEAD + _found(lines, find, names, "Names")
    if topic == "examples":
        examples = _examples()
        return _found([f"# {name}\n{code}" for name, code in examples], find, [name for name, _ in examples], "Examples")
    texts = {"code": _CODE.replace("IMPORTS", ", ".join(ALLOWED_IMPORTS)), "timing": _TIMING, "orders": _ORDERS, "futures_options": _LAYERS,
             "settings": _SETTINGS.replace("DEFAULTS", ", ".join(f"{key}={value}" for key, value in defaults.items())),
             "results": _RESULTS, "conditions": _CONDITIONS, "scan": _SCAN, "context": _CONTEXT, "causes": _CAUSES, "exam": _EXAM.replace("MAX_PART", str(MAX_PART))}
    return texts[topic]
