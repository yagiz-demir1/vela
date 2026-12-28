"""Tek sembolde strateji karşılaştırması (07.12, Yağız isteği): birkaç strateji ve al-tut aynı dönemde yan yana.

- `POST /api/strategy/compare` `{"symbol", "strategies": [{"code", "params"}], "period", "cost_bps", "assumptions",
  "risk"}`: her strateji tek testle (`/api/strategy/test`) aynı yoldan test edilir: aynı veri, dönem, maliyet,
  varsayımlar ve risk kuralları. Böylece tablodaki sayı, stratejiyi tek başına test edince çıkan sayıyla aynıdır.
  Her strateji bir deneme sayılır ve Geçmiş'e yazılır (tek testin yaptığı gibi).
- Sonuç: `al-tut` satırı (bütün stratejilerde ortak) ve Sharpe'a göre sıralı strateji satırları. Al-tut'un
  Sharpe'ını geçemeyen strateji `elendi`; geleceğe bakan strateji `gecersiz`; kodu hata veren `hata`.

Kod çalıştıran istek sadece kendi sayfamızdan kabul edilir (`check_own_page`, KARARLAR 29.11).
"""

from datetime import UTC, datetime
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from vela.strategies import sandbox
from vela.research import bars
from vela.research.chance import latest_chances
from vela.ui.saved_strategies import MAX_CODE
from vela.validation.cross_symbol import beats
from vela.web.assumptions import Assumptions
from vela.web.risk_settings import RiskSettings

MIN_STRATEGIES = 2
MAX_STRATEGIES = 8
# Tablo ve grafik için tek testin yanıtından alınan alanlar.
ROW_KEYS = ("name", "params", "timeframe", "direction", "metrics", "equity", "sharpe_test", "lookahead", "history_id", "real",
            "risk", "deflated_sharpe", "dsr_trials", "chance")


class CompareItem(BaseModel):
    code: str = Field(min_length=1, max_length=MAX_CODE)
    params: dict[str, Any] = {}


class StrategyCompare(BaseModel):
    """Karşılaştırma isteği. JSON olmalı: başka sitenin formu JSON gönderemez."""
    symbol: str
    strategies: list[CompareItem] = Field(min_length=MIN_STRATEGIES, max_length=MAX_STRATEGIES)
    timeframe: str | None = None  # G-1772: boşsa her strateji kendi mumunda çalışır
    period: str = "gelistirme"
    cost_bps: float = 10.0
    assumptions: Assumptions = Assumptions()
    risk: RiskSettings = RiskSettings()


def verdict(metrics: dict, benchmark: dict, lookahead: list) -> str:
    """Strateji al-tut'u geçti mi: Sharpe'ı al-tut'unkinden büyükse `gecti`, değilse `elendi`.

    Geleceğe bakan stratejinin sonucu geçersizdir. Al-tut'un Sharpe'ı hesaplanamadıysa (ör. çok kısa dönem)
    `belirsiz`. Eşitlik geçmek sayılmaz: maliyet ve zahmet karşılığında al-tut'tan iyi olmalı.
    """
    if lookahead:
        return "gecersiz"
    bench = benchmark.get("sharpe")
    if bench is None:
        return "belirsiz"
    own = metrics.get("sharpe")
    return "gecti" if beats(own, bench) else "elendi"


def iso_day(unix_seconds: int) -> str:
    """Grafik noktasının zamanı (Unix saniye) → "YYYY-AA-GG"."""
    return datetime.fromtimestamp(unix_seconds, UTC).date().isoformat()


def rank_rows(rows: list[dict]) -> list[dict]:
    """Sharpe'a göre büyükten küçüğe; Sharpe'ı olmayanlar sonra, hata verenler en sonda (sıra bozulmaz)."""
    def key(row: dict) -> tuple:
        if row.get("error"):
            return (2, 0.0)
        sharpe = row["metrics"].get("sharpe")
        return (1, 0.0) if sharpe is None else (0, -sharpe)
    return sorted(rows, key=key)


def register_compare_routes(app: FastAPI, *, run_single: Callable[[Request, dict], dict], results_db: str,
                            check_own_page: Callable[[Request], None]) -> None:
    """`run_single(request, istek)`: tek test (`/api/strategy/test`'in kendisi); 400 hatası o satıra yazılır."""

    @app.post("/api/strategy/compare")
    def strategy_compare(request: Request, body: StrategyCompare) -> dict:  # async değil: testler sunucuyu bekletmesin
        check_own_page(request)  # önce: reddedilen istekte hiçbir şey çalışmaz
        common = {"symbol": body.symbol, "period": body.period, "cost_bps": body.cost_bps,
                  "assumptions": body.assumptions, "risk": body.risk}
        results, rows, errors = [], [], []
        try:
            for done, item in enumerate(body.strategies):
                # Her strateji ayrı (tek kullanımlık) süreçte çalışır; kalanların süreçleri şimdiden açılır (G-246).
                sandbox.prewarm(len(body.strategies) - done)
                try:
                    try:
                        timeframe = bars.daily_or_weekly(body.timeframe, item.code)
                    except ValueError as exc:
                        raise HTTPException(400, str(exc)) from None
                    result = run_single(request, {**common, "timeframe": timeframe, "code": item.code, "params": item.params})
                except HTTPException as exc:
                    if exc.status_code != 400:  # sembol yok, veri yok: bütün stratejiler için aynı, karşılaştırma durur
                        raise
                    errors.append(str(exc.detail))
                    rows.append({"name": f"Strateji {len(rows) + 1}", "params": item.params,
                                 "error": str(exc.detail), "verdict": "hata"})
                    continue
                results.append(result)
        finally:
            sandbox.release_extra()
        if not results:
            raise HTTPException(400, errors[0] if len(set(errors)) == 1 else "Hiçbir strateji test edilemedi: "
                                + " · ".join(errors))
        first, last = results[0], results[-1]
        benchmark = first["benchmark"]
        for result in results:
            row = {key: result.get(key) for key in ROW_KEYS}
            row["verdict"] = verdict(result["metrics"], benchmark, result["lookahead"])
            rows.append(row)
        measured = [row["chance"]["id"] for row in rows if (row.get("chance") or {}).get("id") is not None]
        latest = latest_chances(results_db, measured) if measured else {}  # G-960: ilk satır da son denemeyle ölçülsün
        for row in rows:
            if row.get("chance"):
                row["chance"] = latest.get(row["chance"]["id"], row["chance"])
        rows = rank_rows(rows)
        equity = first["benchmark_equity"]
        # İşlem zamanı koddan gelen strateji ötekilerle aynı anda işlem yapmıyorsa ortak başlığa onunki yazılmaz (G-1365)
        assumptions = dict(first["assumptions"])
        if any(result["assumptions"].get("execution_label") != assumptions.get("execution_label") for result in results):
            assumptions.pop("execution_label", None)
        notes = list(dict.fromkeys(note for result in results for note in result["notes"]))  # tekrarsız, sıralı
        return {
            "symbol": body.symbol,
            "period": body.period,
            "start": iso_day(equity[0]["time"]) if equity else None,
            "end": iso_day(equity[-1]["time"]) if equity else None,
            "cutoff": first["cutoff"],
            "cost_bps": first["cost_bps"],
            "assumptions": assumptions,
            "warning": first["warning"],
            "benchmark": benchmark,
            "benchmark_equity": equity,
            "rows": rows,
            "passed": sum(row["verdict"] == "gecti" for row in rows),
            "trials": last["trials"],
            "notes": notes,
        }
