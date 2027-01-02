"""Araştırma döngüsü, özet ve final testi (G-097).

Döngü: dil modeli (`Proposer`) aday kodları önerir → kod ayrı süreçte bütün evrende çalışır → aday değerlendirilir
ve kaydedilir → deneme olarak sayılır → özet sonraki öneriye verilir. Bütçe dolunca, model öneri vermeyince ya da
durdurulunca biter. Adaylar sadece geliştirme döneminde denenir; final dönemi her aday için bir kez açılır.
"""

import threading
from typing import Callable, Protocol

import pandas as pd

from vela.indicators.coverage import flat_notes, late_notes, roll_notes
from vela.indicators.external_series import refuse_smoothed, smoothed_series_in
from vela.research import store
from vela.research.chance import OldCash, chances
from vela.research.evaluate import evaluate_candidate
from vela.results.db import log_trial, screen_timing_mark
from vela.strategies.sandbox import run_strategy_code_many
from vela.validation.luck import ALPHA, refuse_short

ATTEMPT_FACTOR = 2  # hatalı adaylar dahil deneme sınırı = bütçe × 2
LIGHT_ABOVE = 200  # G-906: bundan çok adaylı oturumun özeti eğrisiz ve ayrıntısız döner (aday tek tek okunur)
BATCH = 10  # kaynaktan bir seferde istenen aday (G-811)
DECISIONS = ("hata", "geleceğe bakıyor", "aday", "zayıf", "ölçülüyor", "ölçülemedi")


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
    """Adayın hesabı; açılışla işlem yapan stratejide (G-970) işlem zamanı, katmanlı stratejide (G-1220) katmanlar ve
    ikisinde de kesilmemiş mumlar (`history`) verilir."""
    timing = run.get("timing", "kapanis")
    if run.get("hours"):  # saatlik mumda çalışan strateji (G-1711)
        return evaluator(frames, positions, cost_bps, hours=run["hours"], history=history)
    if run.get("orders"):  # gün içi emirler (G-1411)
        result = evaluator(frames, positions, cost_bps, timing=timing, history=history, orders=run["orders"], fresh=run["fresh"])
        return result if timing == "kapanis" else {**result, "timing": timing}
    if run.get("legs"):
        return evaluator(frames, positions, cost_bps, legs=run["legs"], history=history)
    if timing == "kapanis":
        return evaluator(frames, positions, cost_bps)
    return {**evaluator(frames, positions, cost_bps, timing=timing, history=history), "timing": timing}


def _since(frames: dict[str, pd.DataFrame], positions: dict[str, pd.Series], day: str) -> tuple[dict, dict]:
    """`day` ve sonrasının fiyatları ve pozisyonları; o günden sonra verisi olmayan sembol düşer."""
    first = pd.Timestamp(day)
    kept = {s: df[df.index >= first] for s, df in frames.items() if (df.index >= first).any()}
    return kept, {s: positions[s].loc[kept[s].index] for s in kept if s in positions}


def _evaluate_code(code: str, frames: dict, cost_bps: float, runner: Callable,
                   evaluator: Callable = evaluate_candidate, start: str | None = None) -> tuple[str, dict]:
    """Kod bütün `frames`'te çalışır; `start` (G-1037) verilirse sonuç o günden ölçülür, öncesi göstergeleri ısıtır."""
    run = runner(code, frames)
    if start is None:
        result = _measure(evaluator, frames, run, run["positions"], cost_bps, frames)
    else:
        measured, positions = _since(frames, run["positions"], start)
        result = _measure(evaluator, measured, run, positions, cost_bps, frames)
        result["warm_from"] = min(df.index[0] for df in frames.values()).date().isoformat()
    lookahead = sorted({pd.Timestamp(day).date().isoformat() for days in run["lookahead"].values() for day in days})
    # conversion_errors (G-123): ölçüm para birimine çevrilemeyen semboller; kodun hata verdikleriyle birlikte gösterilir.
    if missing := (late_notes(run.get("late_series"), result["first_date"]) + flat_notes(frames, result["first_date"])
                   + roll_notes(frames)):
        result["missing"] = missing
    result.update({"params": run["params"], "direction": run["direction"], "lookahead": lookahead,
                   "symbol_errors": {**run["errors"], **result.pop("conversion_errors", {})}})
    return run["name"], result


def _record_usage(db_path: str, session_id: int, proposer) -> None:
    """G-808: model istekleri ve tahmini maliyet her öneriden sonra oturum kaydına (hata olsa da) yazılır."""
    summary = getattr(proposer, "cost_summary", None)
    if callable(summary):
        store.set_usage(db_path, session_id, summary())


# Deneme kaydında kendi adıyla sayılan aday kaynakları (G-809 şablon, G-828 kendi kodu, G-829 parametre arama, G-2020 strateji testi);
# bağlı yapay zekânın fikirleri (G-1781) ve eski Gemini oturumları "arastirma" sayılır.
OWN_TRIAL_SOURCES = ("sablon", "kendi", "parametre", "sinav")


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
    # G-809: deneme kaydının kaynağı; şablon taraması "sablon", yapay zekâ "arastirma" (eski ad korunur)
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
                    name, result = _evaluate_code(code, frames, cost_bps, runner, evaluator, session["start_date"])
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


def decide(result: dict | None, error: str | None, chance: float | None, running: bool = False,
           waiting: bool = False, smoothed: bool = False) -> str:
    """Adayın kararı (DECISIONS). `chance`: şans testinin p-değeri (ölçülecek fark yoksa None); `running`: oturum sürüyor;
    `waiting`: eski adayın faiz ya da kur verisi şu an alınamadı, sonraki açılışta yeniden denenir;
    `smoothed`: kod, geçmiş değerleri sonradan değişen bir seri kullanıyor (G-1030, eski adaylar).
    Şans testini geçen "aday"dır, doğrulanmış değildir: aynı veride çok fikir denemek bu testi yanıltabilir (G-2192)."""
    if error or result is None:
        return "hata"
    if result["lookahead"] or smoothed:
        return "geleceğe bakıyor"
    if running:
        return "ölçülüyor"
    if waiting:
        return "ölçülemedi"
    return "aday" if chance is not None and chance <= ALPHA else "zayıf"


def session_summary(db_path: str, session_id: int, old_cash: OldCash | None = None) -> dict:
    """Oturum ve adayları; şans testi (G-885) bütün araştırma oturumlarındaki adaylarla birlikte yapılır.

    `chance_p`: hiçbir adayın avantajı olmasaydı bu kadar iyi sonucun şansla çıkma olasılığı; `edge`: aynı piyasa
    riskindeki al-tut'un üstünde yıllık getiri. Karar bütün adaylara bağlı olduğu için oturum bitince verilir.
    Öteki nakit hesabının (`result["alt"]`) ayrı kararı yoktur: açığa satışta nakit faizi sonucu değiştirir.
    `LIGHT_ABOVE`'dan çok adayda sonuçlar kısaltılır (`store.brief_candidates`, `result["partial"]`)."""
    session = store.get_session(db_path, session_id)
    running = session["status"] == "calisiyor"
    measured = {} if running else chances(db_path, old_cash)
    waiting = set() if running else set(store.missing_timing(db_path))
    candidates = []
    light = store.progress(db_path, session_id)["done"] > LIGHT_ABOVE
    for candidate in (store.brief_candidates if light else store.list_candidates)(db_path, session_id):
        result = candidate["result"]
        chance = measured.get(candidate["id"], {"p": None, "edge": None})
        smoothed = smoothed_series_in(candidate["code"])
        decision = decide(result, candidate["error"], chance["p"], running, candidate["id"] in waiting, bool(smoothed))
        candidates.append({**candidate, "chance_p": chance["p"], "edge": chance["edge"], "decision": decision,
                           "smoothed": smoothed})
    return {"session": session, "candidates": candidates, "trials": store.trial_count(db_path) + screen_timing_mark(db_path)[0],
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
    refuse_smoothed(candidate["code"])
    boundary = pd.Timestamp(cutoff)
    run = runner(candidate["code"], frames)
    final_frames, positions = _since(frames, run["positions"], cutoff)
    if not final_frames:
        raise ValueError(f"Final döneminde ({cutoff} ve sonrası) veri yok.")
    session = store.get_session(db_path, candidate["session_id"])
    result = _measure(evaluator, final_frames, run, positions, session["cost_bps"], frames)  # geliştirme dönemiyle aynı varsayımlar (G-123)
    result["symbol_errors"] = {**run["errors"], **result.pop("conversion_errors", {})}
    if curves := result.get("curves"):  # kaydedilmeden önce: hüküm verilemeyen final açılmış sayılmaz
        refuse_short(curves["equity"], curves["benchmark_equity"])
    result["cutoff"] = boundary.date().isoformat()
    store.set_final(db_path, candidate_id, result)
    log_trial(db_path, {
        "ticker": session["universe_name"], "strategy": f"python:{candidate['name']}", "params": run["params"],
        "start": result["first_date"], "end": result["last_date"], "period": "final",
        "source": final_source(session.get("source")),
    })
    return result
