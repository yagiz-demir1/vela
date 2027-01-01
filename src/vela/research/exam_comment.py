"""Yapay zekânın strateji yorumu (G-2024): neyi görür, yazdığı neden reddedilir. Saf hesap; saklama `exam_store`da.

Yorum puanı ve programın raporunu değiştirmez, yanlarında durur. İki kural koddadır: gördüğü sonuçta olmayan sayı yazamaz ve
al/sat tavsiyesi veremez. Final döneminden yalnız hükmü ve puanı görür: strateji de arayabildiği için o dönemin sayılarını öğrenmez.
"""

import hashlib
import json
import re
import unicodedata

from vela.research.exam_report import report

PARTS = ("logic", "periods", "steps", "risks")
MAX_PART = 900
MAX_SYMBOLS = 10
RESULTS = {"gecti": "passed", "kaldi": "failed", "orta": "borderline", "yok": "not measured", "acilmadi": "not opened"}
STEP_NAMES = {"sans": "chance", "parametre": "parameters", "capraz": "cross", "final": "final", "risk": "risk_and_cost"}
CANDLES = {None: "daily", "1d": "daily", "1w": "weekly"}
CONDITIONS = ("currency", "execution", "costs", "cash")
RULE_NUMBERS = (100, 5)  # puanın üstü ve şans sınırı (%5)


# --- Gördüğü ---

def _filled(**fields) -> dict:
    return {key: value for key, value in fields.items() if value is not None}


def _percent(value: float | None) -> float | int | None:
    """Okunduğu gibi: bir ondalık, büyükse tam sayı. Yolda `shape.compact` bunları kısaltmaz."""
    if value is None:
        return None
    percent = 100 * value
    return round(percent) if abs(percent) >= 100 else round(percent, 1)


def _ratio(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _measures(metrics: dict | None) -> dict:
    metrics = metrics or {}
    return _filled(total_return_percent=_percent(metrics.get("total_return")), annual_return_percent=_percent(metrics.get("annual_return")),
                   sharpe=_ratio(metrics.get("sharpe")), max_drawdown_percent=_percent(metrics.get("max_drawdown")), trades=metrics.get("trades"))


def _steps(steps: dict[str, dict], score: dict) -> dict:
    points = {part["key"]: {"points": part["points"], "max_points": part["max"]} for part in score["parts"]}
    sans, param, cross, final = (steps[name] for name in ("sans", "parametre", "capraz", "final"))
    summary = cross.get("summary") or {}
    neighbours = [[item["params"], _ratio(item["sharpe"])] for item in param.get("neighbours") or []]
    return {
        "chance": _filled(result=RESULTS[sans["status"]], **points["sans"], luck_percent=_percent(sans.get("p")), trials_counted=sans.get("trials"),
                          looks_ahead=bool(sans.get("lookahead")) or None),
        "parameters": _filled(result=RESULTS[param["status"]], **points["parametre"], kept_by_neighbours_percent=param.get("score"),
                              neighbours_beating_hold=(param.get("beats") or {}).get("near"),
                              own_setting=param.get("params"), own_sharpe=_ratio(param.get("sharpe")),
                              neighbours={"columns": ["params", "sharpe"], "rows": neighbours} if neighbours else None),
        "cross": _filled(result=RESULTS[cross["status"]], **points["capraz"], symbols_tested=summary.get("tested"), symbols_beating_hold=summary.get("beat"),
                         median_difference_percent=_percent(summary.get("median_excess_return")), pooled_yearly_difference_percent=_percent(summary.get("edge")), luck_percent=_percent(summary.get("chance")),
                         lists=[[item["list"], item["beat"], item["tested"]] for item in cross.get("lists") or []] or None),
        "final": _filled(result=RESULTS[final["status"]], **points["final"],
                         because_of=[STEP_NAMES[name] for name in final["reason"]] if final["status"] == "acilmadi" else None),
        "risk_and_cost": {**points["risk"], "checks": _checks(score)},
    }


def _checks(score: dict) -> dict:
    checks = next(part["checks"] for part in score["parts"] if part["key"] == "risk")
    names = {"cost": "beats_hold_at_double_cost", "drawdown": "smaller_drawdown_than_hold", "best": "profitable_without_best_trades"}
    return _filled(**{names[key]: passed for key, passed in checks.items()})


def given(code: str, steps: dict[str, dict], result: dict, score: dict, session: dict) -> dict:
    """Yapay zekânın okuduğu sonuç; yorumun sayıları da bununla denetlenir. Yüzdeler yüzde olarak yazılır. `session`: testin oturumu."""
    details, best, cap = result.get("details") or {}, result.get("without_best") or {}, score["cap"]
    symbols = details.get("symbols") or []
    years = [[row["year"], _percent(row["strategy"]), _percent(row["benchmark"])] for row in details.get("yearly") or []]
    falls = [[_percent(row["depth"]), row["peak"], row["trough"], row["recovered"]] for row in details.get("drawdowns") or []]
    return _filled(
        code=code, tested_with=_filled(
            candle=CANDLES.get(session["timeframe"], session["timeframe"]), list=session["universe_name"] or None, symbols=len(session["universe"]),
            cost_bps=session["cost_bps"], **{name: (session["assumptions"] or {}).get(name) for name in CONDITIONS}),
        development_period=[result.get("first_date"), result.get("last_date")],
        score=_filled(total=score["total"], out_of=100, provisional=score["provisional"] or None,
                      capped=cap and {"at": cap["limit"], "before": score["raw"], "because_of": STEP_NAMES[cap["step"]]}),
        steps=_steps(steps, score),
        program_report=[line["text"] for part in report(code, steps, result, score, with_final=False) for line in part["lines"]],
        notes=result.get("notes") or None,
        strategy=_filled(**_measures(result["metrics"]), days_in_position_percent=_percent(details.get("exposure")),
                         winning_trades_percent=_percent(details.get("win_rate")), average_holding_days=_ratio(details.get("avg_hold_days"))),
        buy_and_hold=_measures(result.get("benchmark")),
        without_best_trades=_filled(trades_removed=best.get("count"), total_return_percent=_percent(best.get("total_return"))),
        years={"columns": ["year", "strategy_percent", "buy_and_hold_percent"], "rows": years} if years else None,
        largest_drawdowns={"columns": ["depth_percent", "peak", "trough", "recovered"], "rows": falls} if falls else None,
        symbols={"columns": ["symbol", "trades", "strategy_percent", "buy_and_hold_percent"],
                 "rows": [[row["symbol"], row["trades"], _percent(row["strategy"]), _percent(row["buy_hold"])] for row in symbols]}
        if 0 < len(symbols) <= MAX_SYMBOLS else None)


# --- Sayılar ---

_DATE = re.compile(r"(?<!\d)(?:(\d{4})-(\d{2})(?:-(\d{2}))?|(\d{1,2})\.(\d{1,2})\.(\d{4}))(?!\d)")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _dates(text: str) -> tuple[list[tuple[str, str]], str]:
    """Metindeki günler `(yazıldığı gibi, YYYY-AA-GG ya da YYYY-AA)` ve onlar çıkınca kalan metin."""
    found = []
    for match in _DATE.finditer(text):
        year, month, day, own_day, own_month, own_year = match.groups()
        parts = [year, month, day] if year else [own_year, own_month.zfill(2), own_day.zfill(2)]
        found.append((match.group(), "-".join(filter(None, parts))))
    return found, _DATE.sub(" ", text)


def _read(token: str) -> list[tuple[float, int]]:
    """Yazılı sayının okunuşları `(değer, ondalık hane)`: 12,4 · 1.234,5 · 1,234.5. Türkçe ve İngilizce ayraç aynı metinde olabilir."""
    if token.isdecimal():
        return [(float(token), 0)]
    readings = []
    for point, group in ((".", ","), (",", ".")):
        whole, _, rest = token.partition(point)
        groups = whole.split(group)
        if (rest and not rest.isdecimal()) or any(len(part) != 3 for part in groups[1:]) or (len(groups) > 1 and not 1 <= len(groups[0]) <= 3):
            continue
        readings.append((float("".join(groups) + "." + (rest or "0")), len(rest)))
    return readings


def _known(value, numbers: set[float], dates: set[str]) -> None:
    """Sonuçtaki bütün sayıları ve günleri toplar; metinlerin içindekileri de."""
    if isinstance(value, dict):
        for item in value.values():
            _known(item, numbers, dates)
    elif isinstance(value, list):
        for item in value:
            _known(item, numbers, dates)
    elif isinstance(value, str):
        found, rest = _dates(value)
        for _, day in found:
            dates.update((day, day[:7]))
            numbers.add(float(day[:4]))
        numbers.update(number for token in _NUMBER.findall(rest) for number, _ in _read(token))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        numbers.add(abs(float(value)))


def _shares(seen: dict) -> set[float]:
    """Koddaki ve ayarlardaki oranların yüzde yazımı: 0.025 → 2,5."""
    own, param = set(), seen["steps"]["parameters"]
    _known([seen["code"], param.get("own_setting"), [row[0] for row in param.get("neighbours", {}).get("rows", [])]], own, set())
    return {100 * number for number in own if 0 < number < 1}


def _unknown_numbers(text: str, numbers: set[float], dates: set[str]) -> list[str]:
    """Metinde olup sonuçta olmayan sayılar. Yuvarlanmış yazım (24,8 yerine 25) kabul edilir."""
    found, rest = _dates(text)
    unknown = [written for written, day in found if day not in dates]
    for token in _NUMBER.findall(rest):
        if not any(abs(number - value) <= 0.5 * 10 ** -places + 1e-9 for value, places in _read(token) for number in numbers):
            unknown.append(token)
    return unknown


# --- Al/sat tavsiyesi ---

_NOT_ADVICE = re.compile(r"\bal[- ]?(?:ve )?tut\w*|\bal-sat\b|\bbuy[- ](?:and|&)[- ]hold\b|\bkaufen und halten\b"
                         r"|\b(?:al|sat) sinyal\w*|\b(?:buy|sell) signals?\b|\b(?:al|sat)man[ıi]n\b")
_ADVICE = re.compile("|".join((
    # Türkçe: emir, gereklilik, öneri
    r"\b(?:al|alın|alınız|satınız)\b", r"\bsat\b(?! (?:in|out|on|at|idle|still|through)\b)", r"\bsatın\b(?! al)", r"\b(?:al|alın|sat|satıl|yatır|yatırıl)(?:malı|man[ıi])\w*",
    r"\b(?:alın|satıl)ması(?:nda (?:yarar|fayda)| gerek| lazım)", r"\byatırım yap(?:ın|ınız|ıl?malı\w*|malı\w*)?\b",
    r"\b(?:alım|satım|satış) (?:yap(?:ın|ınız|malı\w*)?\b|fırsat)", r"\btavsiye", r"\böneri",
    # İngilizce
    r"\b(?:you|investors?|one) (?:should|could|can|must|may|might)\b[^.!?]*\b(?:buy|sell|hold|invest|trade)\b", r"\bshould (?:buy|sell|invest)\b",
    r"\b(?:strong|good|great|clear) (?:buy|sell)\b", r"\brecommend", r"(?:^|[.!?:;]\s*)(?:please |now )?(?:buy|sell|invest)\b", r"\b(?:buy|sell) (?:now|it|this)\b",
    r"\b(?:consider|worth) (?:buying|selling|investing)\b",
    # Almanca
    r"\bsoll(?:te|test|ten|st|t)?\b[^.!?]*\b(?:ver)?kaufen\b", r"\b(?:ver)?kaufen sie\b", r"kauf(?:s)?empfehlung", r"\bempf(?:ehl|iehl)")))


def _is_advice(text: str) -> bool:
    lowered = (text.lower(), text.replace("I", "ı").replace("İ", "i").lower())  # büyük harfli Türkçe
    return any(_ADVICE.search(_NOT_ADVICE.sub("—", form)) for form in lowered)


def version(seen: dict) -> str:
    """Okunan sonucun kimliği: arada yeniden ölçülen teste eski sonucun yorumu yazılmasın."""
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:12]


def problem(parts: dict[str, str], seen: dict) -> str | None:
    """Yorumun kabul edilmeme nedeni (yapay zekâya İngilizce) ya da None. `seen`: `given`in cevabı."""
    numbers, dates = set(map(float, RULE_NUMBERS)), set()
    _known(seen, numbers, dates)
    numbers |= _shares(seen)
    said = []
    for name in PARTS:
        text = unicodedata.normalize("NFKC", parts[name])
        if unknown := _unknown_numbers(text, numbers, dates):
            said.append(f"{name}: not in the result: {', '.join(dict.fromkeys(unknown))}. Use only its numbers (rounding is fine) and its dates "
                        "as YYYY-MM-DD, YYYY-MM or a year.")
        if _is_advice(text):
            said.append(f"{name}: reads as buy or sell advice. Describe what the rule does and what the tests show; leave disclaimers out too.")
    return " ".join(said) or None
