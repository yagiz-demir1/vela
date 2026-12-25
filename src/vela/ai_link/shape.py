"""Yardımcıya giden cevaplar (G-1552): eğriler atılır, sayılar yuvarlanır, final dönemini gören kayıt kapatılır."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from math import isfinite

from vela.validation.holdout import holdout_start

HIDDEN = ("This result saw the reserved final period. It is hidden from AI tools, because a strategy chosen with it could no "
          "longer be tested on unseen data. The user can see it in the app.")
CORE = ("total_return", "annual_return", "sharpe", "max_drawdown", "trades")  # her cevapta olan ölçüler
NOTE = 160  # kısa cevapta bir notun en uzun hâli
# Kısa cevapta olmayanlar; `detail` ile gelir
_DETAILS = ("regimes", "monte_carlo", "yearly_return_strategy_vs_benchmark", "assumptions", "benchmark_label", "direction", "timing", "period",
            "cutoff", "dsr_trials", "windows", "deflated_sharpe", "created_at", "code_used")
RESULT_COLUMNS = ("id", "date", "kind", "strategy", "target", "params", "settings_tried", *CORE, "bench_total_return", "bench_sharpe",
                  "favorite_lists", "origin", "hidden")
CANDIDATE_COLUMNS = ("candidate_id", "name", "params", "decision", "luck_p", "edge_per_year", *CORE, "bench_total_return", "bench_sharpe",
                     "bench_max_drawdown", "walk_forward_windows_beaten", "looks_ahead", "final_period_opened", "error")
TEST_COLUMNS = ("symbol", "params", "history_id", *CORE, "bench_total_return", "bench_sharpe", "bench_max_drawdown", "p_value", "looks_ahead", "error")
LIST_COLUMNS = ("symbol", "name", "total_return", "sharpe", "max_drawdown", "trades", "bench_total_return", "bench_sharpe", "beat", "error")
SAVED_COLUMNS = ("id", "strategy", "target", "params", "start", "end", *CORE, "bench_total_return", "bench_sharpe", "deflated_sharpe", "beat")
NAMED = 10  # adı yazılan eksik sembol
# Tek testin cevabından atılanlar: günlük eğriler ve tekrar eden ayarlar (işlemler ayrıca istenir)
_TEST_DROPPED = ("equity", "benchmark_equity", "trades", "range", "cutoff", "benchmark_annual")


def compact(value):
    """Kesirli sayılar dört anlamlı haneyle (tam sayıysa kesirsiz); sözlüklerin boş alanları çıkar."""
    if isinstance(value, float):
        return value if not isfinite(value) else int(value) if value.is_integer() else float(f"{value:.4g}")
    if isinstance(value, dict):
        return {key: compact(item) for key, item in value.items() if item is not None}
    if isinstance(value, (list, tuple)):
        return [compact(item) for item in value]
    return value


def table(rows: list[dict], columns: tuple[str, ...]) -> dict:
    """Aynı alanlı satırlar, alan adları bir kez yazılarak; bütün satırlarda boş olan sütun çıkar (G-1555)."""
    used = [name for name in columns if any(row.get(name) not in (None, "", [], {}) for row in rows)]
    return {"columns": used, "rows": [[row.get(name) for name in used] for row in rows]}


def _measures(answer: dict) -> dict:
    """Tablo satırının ölçüleri: strateji, `bench_` ile karşılaştırma."""
    own, bench = answer.get("metrics") or {}, answer.get("benchmark") or {}
    return {**{name: own.get(name) for name in CORE}, **{f"bench_{name}": bench.get(name) for name in CORE[:4]}}


def first_sentences(notes: list[str]) -> list[str]:
    """Notların ilk cümlesi; tamamı ayrıntıda."""
    return list(dict.fromkeys(note if len(note) <= NOTE else f"{first}…" for note in notes
                              for first in [re.split(r"(?<=[^\d])[.;:] ", note)[0][:NOTE]]))


def brief(answer: dict) -> dict:
    """Ayrıntılı cevabın kısası: karar için gerekenler, bütün uyarılar ve notların başı (G-1555)."""
    short = {key: value for key, value in answer.items() if key not in _DETAILS}
    for name in ("metrics", "benchmark", "portfolio"):
        if short.get(name):
            short[name] = {key: value for key, value in short[name].items() if key in CORE}
    if short.get("without_best"):
        short["without_best"] = {key: short["without_best"].get(key) for key in ("count", "total_return")}
    if short.get("notes"):
        short["notes"] = first_sentences(short["notes"])
    if short.get("layers"):
        layers = short["layers"]
        short["layers"] = {**table(layers["rows"], ("kind", "contribution", "cost", "trades")),
                           **{key: layers.get(key) or None for key in ("margin_calls", "ruined", "peak_leverage", "waiting_days")}}
    if short.get("orders"):
        short["orders"] = {key: value for key, value in short["orders"].items() if value}
    return _filled(short)


def _filled(answer: dict) -> dict:
    """Boş alanlar (None, boş liste ve sözlük) yazılmaz."""
    return {key: value for key, value in answer.items() if value is not None and value != [] and value != {}}


def saw_final(record: dict) -> bool:
    """Kayıt final dönemini gördü mü: dönemi final ya da (kullanıcı sınırı taşıdıysa) bitişi sabit sınırdan sonra."""
    cutoff = holdout_start()
    return record.get("period") == "final" or bool(cutoff and (record.get("end") or "")[:10] >= cutoff)


def yearly(equity: list[dict], benchmark: list[dict]) -> dict[str, list[float]]:
    """Takvim yılı → [strateji, karşılaştırma] getirisi; eğri noktalarından."""
    ends: dict[str, list[float]] = {}
    for column, points in enumerate((equity, benchmark)):
        for point in points:
            year = str(datetime.fromtimestamp(point["time"], UTC).year)
            ends.setdefault(year, [0.0, 0.0])[column] = point["value"]
    if not equity or not benchmark:
        return {}
    before, rows = [equity[0]["value"], benchmark[0]["value"]], {}
    for year, last in ends.items():
        rows[year] = [now / then - 1 if then > 0 else 0.0 for now, then in zip(last, before)]
        before = last
    return rows


def single_test(answer: dict, trades: int) -> dict:
    """Tek testin cevabı; `trades`: listenin sonundan kaç işlem yazılacağı."""
    short = {key: value for key, value in answer.items() if key not in _TEST_DROPPED}
    short["yearly_return_strategy_vs_benchmark"] = yearly(answer["equity"], answer["benchmark_equity"])
    if trades:
        short["last_trades"] = answer["trades"][-trades:]
    return _filled(short)


def comparison(answer: dict) -> dict:
    rows = [{**row, **_measures(row), "p_value": (row.get("sharpe_test") or {}).get("p_value"), "looks_ahead": row.get("lookahead")}
            for row in answer["rows"]]
    columns = ("name", "params", "history_id", *CORE, "p_value", "deflated_sharpe", "verdict", "looks_ahead", "error")
    return brief({key: value for key, value in answer.items() if key not in ("benchmark_equity", "rows")} | table(rows, columns))


def many_tests(done: list[dict]) -> dict:
    """Birden çok sembol ya da ayarın tablosu (G-1556): `done` satırlarında `symbol`, `params` ve `answer` ya da `error`."""
    answers = [row["answer"] for row in done if "answer" in row]
    rows = [{**row, **_measures(row.get("answer") or {}), "history_id": (row.get("answer") or {}).get("history_id"),
             "p_value": ((row.get("answer") or {}).get("sharpe_test") or {}).get("p_value"),
             "looks_ahead": (row.get("answer") or {}).get("lookahead")} for row in done]
    return _filled({**table(rows, TEST_COLUMNS), "trials": max((answer["trials"] for answer in answers), default=None),
                    "warnings": list(dict.fromkeys(answer["warning"] for answer in answers if answer.get("warning"))),
                    "notes": first_sentences([note for answer in answers for note in answer.get("notes") or []])})


def list_test(answer: dict, rows: int) -> dict:
    """Toplu ve çapraz test: en iyi satırlar; sayıları `summary`dadır."""
    short = {key: value for key, value in answer.items() if key not in ("failed", "discovery", "data_warnings", "rows")} | _missing(answer)
    return brief({**short, **table(answer["rows"][:rows], LIST_COLUMNS), "rows_total": len(answer["rows"])})


def _missing(answer: dict) -> dict:
    """Hesaba girmeyen ve verisi sorunlu semboller: sayısı ve ilk `NAMED` tanesi; eksik sonuç tam görünmesin."""
    short = {}
    for name in ("failed", "data_warnings"):
        if listed := answer.get(name):
            first = dict(list(listed.items())[:NAMED]) if isinstance(listed, dict) else listed[:NAMED]
            short |= {name: first, f"{name}_total": len(listed)}
    return short


def mix(answer: dict) -> dict:
    short = {key: value for key, value in answer.items() if key not in ("curves", "failed", "data_warnings", "diversification")}
    sleeves = [{**sleeve, **_measures(sleeve)} for sleeve in answer.get("sleeves") or []]
    return brief({**short, "sleeves": table(sleeves, ("name", "target", "weight", "symbols", *CORE, "bench_total_return", "bench_sharpe")),
                  **_missing(answer)})


def record_key(row: dict) -> str:
    """Favorilerdeki anahtar; sayfadaki `recordKey` (`js/history-lists.js`) ile aynı."""
    return f"arama-{row['session_id']}" if row["kind"] == "parametre" else str(row["id"])


def history_row(row: dict, lists: list[dict]) -> dict:
    """Sonuç geçmişinin bir satırı ve bulunduğu favori listeleri."""
    key = record_key(row)
    short = {"id": key, "date": row["created_at"][:10], **{name: row.get(name) for name in ("kind", "strategy", "target", "origin")}}
    short["favorite_lists"] = [entry["name"] or "Favoriler" for entry in lists if key in entry["items"]]
    if saw_final(row):
        return _filled({**short, "hidden": True})
    return _filled({**short, "params": row["params"], **_measures(row), "settings_tried": count if (count := row.get("count") or 1) > 1 else None})


def history_table(rows: list[dict], limit: int) -> dict:
    """`history_row` satırlarının tablosu; gizli satır varsa nedeni bir kez yazılır."""
    shown = rows[:limit]
    return _filled({"total": len(rows), **table(shown, RESULT_COLUMNS), "why_hidden": HIDDEN if any("hidden" in row for row in shown) else None})


def history_record(record: dict, rows: int) -> dict:
    """Tek kaydın ayrıntısı, eğriler ve ham istatistik olmadan; toplu testte en çok `rows` sembol."""
    if saw_final(record):
        return {**{key: record[key] for key in ("id", "strategy", "target", "period", "start", "end")}, "hidden": HIDDEN}
    detail = {key: value for key, value in (record.get("detail") or {}).items() if key not in ("curves", "discovery", "failed", "data_warnings")}
    detail |= _missing(record.get("detail") or {})
    if isinstance(detail.get("rows"), list):
        detail |= {**table(detail["rows"][:rows], LIST_COLUMNS), "rows_total": len(detail["rows"])}
    short = {key: value for key, value in record.items() if key not in ("detail", "stats", "code", "seen_symbols")}
    return _filled({**short, **detail})


def _candidate(row: dict) -> dict:
    result = row["result"] or {}
    short = {"candidate_id": row["id"], "name": row["name"], "error": row["error"], "decision": row.get("decision"),
             "luck_p": row.get("chance_p"), "edge_per_year": row.get("edge"), "params": row.get("code_params") or result.get("params"),
             "metrics": result.get("metrics"), "benchmark": result.get("benchmark"), **_measures(result), "looks_ahead": result.get("lookahead"),
             "final_period_opened": True if row["final"] else None}
    if windows := result.get("windows"):
        short["walk_forward_windows_beaten"] = f"{sum(bool(window['beat']) for window in windows)}/{len(windows)}"
    return _filled(short)


def search(summary: dict, limit: int) -> dict:
    """Atölye oturumu: şans testine göre (p küçük önce), sonra Sharpe'a göre en iyi adaylar."""
    def rank(row: dict) -> tuple:
        sharpe = ((row["result"] or {}).get("metrics") or {}).get("sharpe")
        return row["chance_p"] is None, row["chance_p"] or 0.0, sharpe is None, -(sharpe or 0.0)

    session = summary["session"]
    return _filled({
        "session_id": session["id"], "status": session["status"], "message": session.get("message"), "request": session["request"],
        "universe": session["universe_name"], "period": summary["period"], "evaluated": summary["evaluated"],
        "total_trials_in_luck_test": summary["trials"], "average_of_all_settings": summary.get("param_average"),
        "candidates_total": len(summary["candidates"]),
        "candidates": table([_candidate(row) for row in sorted(summary["candidates"], key=rank)[:limit]], CANDIDATE_COLUMNS),
    })


def candidate(row: dict) -> dict:
    """Tek aday: tablodaki özet, kodu ve eğriler dışındaki ayrıntı."""
    summary = {key: value for key, value in _candidate(row).items() if key not in CORE and not key.startswith("bench_")}
    details = {key: value for key, value in (row["result"] or {}).items()
               if key not in ("curves", "equity", "benchmark_equity", "alt", "stats", "metrics", "benchmark", "params")}
    return _filled({**details, **summary, "session_id": row["session_id"], "code": row["code"]})
