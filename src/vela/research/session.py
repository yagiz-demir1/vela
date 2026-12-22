"""Araştırma döngüsü, özet ve final testi (G-097).

Döngü: dil modeli (`Proposer`) aday kodları önerir → kod ayrı süreçte bütün evrende çalışır → aday değerlendirilir
ve kaydedilir → deneme olarak sayılır → özet sonraki öneriye verilir. Bütçe dolunca, model öneri vermeyince ya da
durdurulunca biter. Adaylar sadece geliştirme döneminde denenir; final dönemi her aday için bir kez açılır.
"""

import threading
from typing import Callable, Protocol

import numpy as np
import pandas as pd

from vela.research import store
from vela.research.evaluate import evaluate_candidate
from vela.results.db import log_trial
from vela.strategies.sandbox import run_strategy_code_many
from vela.validation.dsr import expected_max_sharpe, probabilistic_sharpe

DSR_THRESHOLD = 0.95
ATTEMPT_FACTOR = 2  # hatalı adaylar dahil deneme sınırı = bütçe × 2
LIGHT_ABOVE = 200  # G-906: bundan çok adaylı oturumun özeti eğrisiz ve ayrıntısız döner (aday tek tek okunur)
BATCH = 10  # istek başına aday (G-811: 5'ten 10'a; araştırma formunda 5–10)
DECISIONS = ("hata", "geleceğe bakıyor", "final testine hazır", "zayıf")


class Proposer(Protocol):
    """Aday kod öneren dil modeli. `history`: önceki adayların özetleri (`candidate_brief`)."""

    def propose(self, request: str, history: list[dict], count: int) -> list[str]: ...


def candidate_brief(candidate: dict) -> dict:
    """Modele verilen geçmiş satırı: ad, kod, hata ya da ana sonuçlar."""
    brief = {"name": candidate["name"], "code": candidate["code"], "error": candidate["error"]}
    result = candidate["result"]
    if result:
        windows = result["windows"]
        brief.update({
            "sharpe": result["metrics"]["sharpe"],
            "total_return": result["metrics"]["total_return"],
            "benchmark_return": result["benchmark"]["total_return"],
            "trades": result["metrics"]["trades"],
            "windows_beaten": f"{sum(w['beat'] for w in windows)}/{len(windows)}",
            "lookahead": bool(result["lookahead"]),
        })
    return brief


def _measure(evaluator: Callable, frames: dict, run: dict, positions: dict, cost_bps, history: dict) -> dict:
    """Adayın hesabı; açılışla işlem yapan stratejide (G-970) işlem zamanı ve kesilmemiş mumlar (`history`) da verilir."""
    timing = run.get("timing", "kapanis")
    if timing == "kapanis":
        return evaluator(frames, positions, cost_bps)
    return {**evaluator(frames, positions, cost_bps, timing=timing, history=history), "timing": timing}


def _evaluate_code(code: str, frames: dict, cost_bps: float, runner: Callable,
                   evaluator: Callable = evaluate_candidate) -> tuple[str, dict]:
    run = runner(code, frames)
    result = _measure(evaluator, frames, run, run["positions"], cost_bps, frames)
    lookahead = sorted({pd.Timestamp(day).date().isoformat() for days in run["lookahead"].values() for day in days})
    # conversion_errors (G-123): ölçüm para birimine çevrilemeyen semboller; kodun hata verdikleriyle birlikte gösterilir.
    result.update({"params": run["params"], "direction": run["direction"], "lookahead": lookahead,
                   "symbol_errors": {**run["errors"], **result.pop("conversion_errors", {})}})
    return run["name"], result


def _record_usage(db_path: str, session_id: int, proposer) -> None:
    """G-808: model istekleri ve tahmini maliyet her öneriden sonra oturum kaydına (hata olsa da) yazılır."""
    summary = getattr(proposer, "cost_summary", None)
    if callable(summary):
        store.set_usage(db_path, session_id, summary())


# Deneme kaydında kendi adıyla sayılan aday kaynakları (G-809 şablon, G-828 kendi kodu, G-829 parametre arama);
# Gemini "arastirma" sayılır.
OWN_TRIAL_SOURCES = ("sablon", "kendi", "parametre")


def final_source(session_source: str | None) -> str:
    """Final denemesinin kaynağı: geliştirme denemesiyle aynı ad."""
    return session_source if session_source in OWN_TRIAL_SOURCES else "arastirma"


def run_session(db_path: str, session_id: int, proposer: Proposer, frames: dict[str, pd.DataFrame],
                stop: threading.Event | None = None, runner: Callable = run_strategy_code_many,
                batch: int = BATCH, evaluator: Callable = evaluate_candidate) -> None:
    """Oturumu bütçe dolana kadar yürütür ve durumunu yazar. `frames`: evrenin geliştirme dönemi verisi.

    `evaluator(frames, positions, cost_bps)`: adayın sonucunu hesaplar; verilmezse eski hesap (`evaluate_candidate`).
    Web uygulaması oturumun test varsayımlarını uygulayan hesabı verir (G-123).
    """
    session = store.get_session(db_path, session_id)
    budget, cost_bps = session["budget"], session["cost_bps"]
    history = [candidate_brief(c) for c in store.list_candidates(db_path, session_id)]
    # G-809: deneme kaydının kaynağı; şablon taraması "sablon", dil modeli "arastirma" (eski ad korunur)
    trial_source = getattr(proposer, "source", None) or "arastirma"
    evaluated = sum(1 for c in history if not c["error"])
    attempts = len(history)
    message = ""
    try:
        while evaluated < budget and attempts < ATTEMPT_FACTOR * budget:
            if stop is not None and stop.is_set():
                store.update_session(db_path, session_id, "durduruldu", "Kullanıcı durdurdu.")
                return
            try:
                codes = proposer.propose(session["request"], history, min(batch, budget - evaluated))
            finally:
                _record_usage(db_path, session_id, proposer)
            if not codes:
                message = getattr(proposer, "empty_message", None) or "Model yeni öneri vermedi."
                break
            for code in codes:
                if stop is not None and stop.is_set():
                    store.update_session(db_path, session_id, "durduruldu", "Kullanıcı durdurdu.")
                    return
                attempts += 1
                try:
                    name, result = _evaluate_code(code, frames, cost_bps, runner, evaluator)
                except ValueError as exc:  # derleme, kural ya da çalışma hatası: kaydedilir, sayılmaz
                    store.add_candidate(db_path, session_id, None, code, error=str(exc))
                    history.append(candidate_brief({"name": None, "code": code, "error": str(exc), "result": None}))
                else:
                    store.add_candidate(db_path, session_id, name, code, result=result)
                    log_trial(db_path, {
                        "ticker": session["universe_name"], "strategy": f"python:{name}", "params": result["params"],
                        "start": result["first_date"], "end": result["last_date"],
                        "period": "gelistirme", "source": trial_source,
                    })
                    evaluated += 1
                    history.append(candidate_brief({"name": name, "code": code, "error": None, "result": result}))
                if evaluated >= budget or attempts >= ATTEMPT_FACTOR * budget:
                    break
        if not message and evaluated < budget:
            message = f"Çok fazla hatalı aday: {attempts} denemede {evaluated} aday değerlendirilebildi."
    except Exception as exc:  # model bağlantısı, kota vb.: oturum hata ile biter, sonuçlar kalır
        store.update_session(db_path, session_id, "hata", str(exc))
        return
    store.update_session(db_path, session_id, "bitti", message or f"{evaluated} aday değerlendirildi.")


def _deflated(stats: dict, n_trials: int, variance: float) -> float:
    return float(probabilistic_sharpe(stats["ex_sr_daily"], expected_max_sharpe(n_trials, variance),
                                      stats["n_days"], stats["ex_skew"], stats["ex_kurt"]))


def decide(result: dict | None, error: str | None, deflated_sharpe: float | None) -> str:
    """Adayın kararı (DECISIONS)."""
    if error or result is None:
        return "hata"
    if result["lookahead"]:
        return "geleceğe bakıyor"
    windows = result["windows"]
    beaten = sum(window["beat"] for window in windows)
    if deflated_sharpe is not None and deflated_sharpe >= DSR_THRESHOLD and windows and 2 * beaten >= len(windows):
        return "final testine hazır"
    return "zayıf"


def session_summary(db_path: str, session_id: int) -> dict:
    """Oturum ve adayları; deflated Sharpe bütün araştırma oturumlarındaki değerlendirilmiş adaylarla hesaplanır.

    `LIGHT_ABOVE`'dan çok adayda sonuçlar kısaltılır (`store.brief_candidates`, `result["partial"]`)."""
    session = store.get_session(db_path, session_id)
    every = store.daily_sharpes(db_path)
    sharpes = [main for main, _ in every]
    n_trials = len(sharpes)
    variance = float(np.var(sharpes, ddof=1)) if n_trials > 1 else 0.0
    # G-123: karşılaştırma hesabı (faizli ↔ faizsiz) için aynı düzeltme; varyansı kendi Sharpe'larından (yeterli değilse
    # asıl hesabınkinden). Karşılaştırma ayrı deneme sayılmaz: aynı strateji, başka ölçüm.
    alt_sharpes = [alt for _, alt in every if alt is not None]
    alt_variance = float(np.var(alt_sharpes, ddof=1)) if len(alt_sharpes) > 1 else variance
    candidates = []
    light = store.progress(db_path, session_id)["done"] > LIGHT_ABOVE
    for candidate in (store.brief_candidates if light else store.list_candidates)(db_path, session_id):
        result = candidate["result"]
        dsr = _deflated(result["stats"], n_trials, variance) if result else None
        alt = result.get("alt") if result else None
        alt_dsr = _deflated(alt["stats"], n_trials, alt_variance) if alt else None
        alt_decision = decide({**result, "windows": alt["windows"]}, candidate["error"], alt_dsr) if alt else None
        candidates.append({**candidate, "deflated_sharpe": dsr,
                           "decision": decide(result, candidate["error"], dsr),
                           "alt_deflated_sharpe": alt_dsr, "alt_decision": alt_decision})
    return {"session": session, "candidates": candidates, "trials": n_trials,
            "evaluated": sum(1 for c in candidates if c["result"])}


def final_test(db_path: str, candidate_id: int, frames: dict[str, pd.DataFrame], cutoff: str,
               runner: Callable = run_strategy_code_many, evaluator: Callable = evaluate_candidate) -> dict:
    """Adayı final döneminde bir kez test eder (G-045).

    Kod bütün veride çalışır (göstergeler ısınsın), pozisyonlar ve fiyatlar final günlerine (cutoff ve sonrası)
    kesilir. Sonuç kaydedilir ve `period="final"` denemesi sayılır. İkinci çağrı → ValueError.
    """
    candidate = store.get_candidate(db_path, candidate_id)
    if candidate["final"] is not None:
        raise ValueError("Final dönemi bu aday için zaten açıldı; her aday için bir kez açılır.")
    if candidate["result"] is None:
        raise ValueError("Hatalı aday final testine gönderilemez.")
    boundary = pd.Timestamp(cutoff)
    run = runner(candidate["code"], frames)
    final_frames = {s: df[df.index >= boundary] for s, df in frames.items() if (df.index >= boundary).any()}
    if not final_frames:
        raise ValueError(f"Final döneminde ({cutoff} ve sonrası) veri yok.")
    positions = {s: run["positions"][s].loc[final_frames[s].index] for s in final_frames if s in run["positions"]}
    session = store.get_session(db_path, candidate["session_id"])
    result = _measure(evaluator, final_frames, run, positions, session["cost_bps"], frames)  # geliştirme dönemiyle aynı varsayımlar (G-123)
    result["symbol_errors"] = {**run["errors"], **result.pop("conversion_errors", {})}
    result["cutoff"] = boundary.date().isoformat()
    store.set_final(db_path, candidate_id, result)
    log_trial(db_path, {
        "ticker": session["universe_name"], "strategy": f"python:{candidate['name']}", "params": run["params"],
        "start": result["first_date"], "end": result["last_date"], "period": "final",
        "source": final_source(session.get("source")),
    })
    return result
