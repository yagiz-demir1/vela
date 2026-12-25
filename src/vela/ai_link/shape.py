"""Yardımcıya giden cevaplar (G-1552): eğriler atılır, sayılar yuvarlanır, final dönemini gören kayıt kapatılır."""

from __future__ import annotations

from datetime import UTC, datetime

from vela.validation.holdout import holdout_start

HIDDEN = ("This result saw the reserved final period. It is hidden from AI tools, because a strategy chosen with it could no "
          "longer be tested on unseen data. The user can see it in the app.")
NAMED = 10  # adı yazılan eksik sembol
# Tek testin cevabından atılanlar: günlük eğriler ve tekrar eden ayarlar (işlemler ayrıca istenir)
_TEST_DROPPED = ("equity", "benchmark_equity", "trades", "range", "cutoff", "benchmark_annual")


def rounded(value):
    """Kesirli sayılar beş haneyle; gerisi aynı."""
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(item) for item in value]
    return value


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
    short = {key: value for key, value in answer.items() if key != "benchmark_equity"}
    return _filled({**short, "rows": [{key: value for key, value in row.items() if key != "equity"} for row in answer["rows"]]})


def list_test(answer: dict, rows: int) -> dict:
    """Toplu ve çapraz test: en iyi satırlar; sayıları `summary`dadır."""
    short = {key: value for key, value in answer.items() if key not in ("failed", "discovery", "data_warnings")} | _missing(answer)
    return _filled({**short, "rows": answer["rows"][:rows], "rows_total": len(answer["rows"])})


def _missing(answer: dict) -> dict:
    """Hesaba girmeyen ve verisi sorunlu semboller: sayısı ve ilk `NAMED` tanesi; eksik sonuç tam görünmesin."""
    short = {}
    for name in ("failed", "data_warnings"):
        if listed := answer.get(name):
            first = dict(list(listed.items())[:NAMED]) if isinstance(listed, dict) else listed[:NAMED]
            short |= {name: first, f"{name}_total": len(listed)}
    return short


def mix(answer: dict) -> dict:
    return _filled({key: value for key, value in answer.items() if key not in ("curves", "failed", "data_warnings")} | _missing(answer))


def record_key(row: dict) -> str:
    """Favorilerdeki anahtar; sayfadaki `recordKey` (`js/history-lists.js`) ile aynı."""
    return f"arama-{row['session_id']}" if row["kind"] == "parametre" else str(row["id"])


def history_row(row: dict, lists: list[dict]) -> dict:
    """Sonuç geçmişinin bir satırı ve bulunduğu favori listeleri."""
    key = record_key(row)
    short = {"id": key, **{name: row.get(name) for name in ("created_at", "kind", "strategy", "target", "period", "start", "end", "origin")}}
    short["favorite_lists"] = [entry["name"] or "Favoriler" for entry in lists if key in entry["items"]]
    if saw_final(row):
        return _filled({**short, "hidden": HIDDEN})
    return _filled({**short, "params": row["params"], "metrics": row["metrics"], "benchmark": row["benchmark"],
                    "settings_tried": row.get("count")})


def history_record(record: dict, rows: int) -> dict:
    """Tek kaydın ayrıntısı, eğriler ve ham istatistik olmadan; toplu testte en çok `rows` sembol."""
    if saw_final(record):
        return {**{key: record[key] for key in ("id", "strategy", "target", "period", "start", "end")}, "hidden": HIDDEN}
    detail = {key: value for key, value in (record.get("detail") or {}).items() if key not in ("curves", "discovery", "failed", "data_warnings")}
    detail |= _missing(record.get("detail") or {})
    if isinstance(detail.get("rows"), list):
        detail |= {"rows": detail["rows"][:rows], "rows_total": len(detail["rows"])}
    short = {key: value for key, value in record.items() if key not in ("detail", "stats", "code", "seen_symbols")}
    return _filled({**short, **detail})


def _candidate(row: dict) -> dict:
    result = row["result"] or {}
    short = {"candidate_id": row["id"], "name": row["name"], "error": row["error"], "decision": row.get("decision"),
             "luck_p": row.get("chance_p"), "edge_per_year": row.get("edge"), "params": row.get("code_params") or result.get("params"),
             "metrics": result.get("metrics"), "benchmark": result.get("benchmark"), "looks_ahead": result.get("lookahead"),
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
        "candidates": [_candidate(row) for row in sorted(summary["candidates"], key=rank)[:limit]],
    })


def candidate(row: dict) -> dict:
    """Tek aday: tablodaki özet, kodu ve eğriler dışındaki ayrıntı."""
    details = {key: value for key, value in (row["result"] or {}).items()
               if key not in ("curves", "equity", "benchmark_equity", "alt", "stats") and key not in ("metrics", "benchmark", "params")}
    return {**_candidate(row), "session_id": row["session_id"], "code": row["code"], "details": _filled(details)}
